"""Two local HTTP services with distributed OpenTelemetry tracing."""
import http.client
import json
import os
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)
role = os.environ['APP_ROLE']


def call_tool(fault):
    host = os.environ['TOOL_HOST']
    for attempt in range(3):
        if attempt:
            time.sleep(random.uniform(0, min(0.4, 0.1 * 2 ** (attempt - 1))))
        attributes = {'http.request.method': 'POST', 'url.full': f'http://{host}:8000/weather'}
        if attempt:
            attributes['http.request.resend_count'] = attempt
        with tracer.start_as_current_span('POST /weather', kind=SpanKind.CLIENT,
                                         attributes=attributes) as span:
            headers = {'content-type': 'application/json'}
            propagate.inject(headers)
            connection = http.client.HTTPConnection(host, 8000, timeout=0.6)
            try:
                connection.request('POST', '/weather', json.dumps({'fault': fault}), headers)
                response = connection.getresponse()
                data = json.loads(response.read())
                span.set_attribute('http.response.status_code', response.status)
                if response.status < 500:
                    return response.status, data
                span.set_status(Status(StatusCode.ERROR, 'tool unavailable'))
            except TimeoutError as error:
                span.record_exception(error)
                span.set_status(Status(StatusCode.ERROR, 'tool timeout'))
                return 504, {'error': 'tool timeout'}
            finally:
                connection.close()
    return 503, {'error': 'tool unavailable after three attempts'}


def generate_reply(query, weather, fault):
    attributes = {'gen_ai.operation.name': 'chat', 'gen_ai.provider.name': 'mock',
                  'gen_ai.request.model': 'mock-weather',
                  'gen_ai.usage.input_tokens': len(query.split()),
                  'gen_ai.usage.output_tokens': 0}
    with tracer.start_as_current_span('chat mock-weather', attributes=attributes) as span:
        if fault == 'llm_error':
            raise RuntimeError('mock LLM unavailable')
        time.sleep(0.05)
        answer = f"Hà Nội: {weather['temperature']}°C, {weather['condition']}."
        span.set_attribute('gen_ai.usage.output_tokens', len(answer.split()))
        return answer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('content-type', 'application/json; charset=utf-8')
        self.send_header('content-length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.reply(200 if self.path == '/health' else 404, {'ok': self.path == '/health'})

    def do_POST(self):
        expected = '/chat' if role == 'agent' else '/weather'
        if self.path != expected:
            self.reply(404, {'error': 'not found'})
            return
        body = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or b'{}')
        attributes = {'http.request.method': 'POST', 'url.path': self.path}
        with tracer.start_as_current_span(f'POST {self.path}', kind=SpanKind.SERVER,
                                         context=propagate.extract(self.headers),
                                         attributes=attributes) as span:
            fault = body.get('fault')
            if role == 'tool':
                if fault == 'tool_timeout':
                    time.sleep(1.2)
                status = 500 if fault == 'tool_error' else 200
                result = {'error': 'tool unavailable'} if status == 500 else {
                    'temperature': 28, 'condition': 'trời nắng'}
            else:
                status, result = call_tool(fault)
                if status == 200:
                    try:
                        result = {'answer': generate_reply(body.get('query', ''), result, fault)}
                    except RuntimeError:
                        status, result = 502, {'error': 'mock LLM unavailable'}
            span.set_attribute('http.response.status_code', status)
            if status >= 500:
                span.set_status(Status(StatusCode.ERROR))
            try:
                self.reply(status, result)
            except BrokenPipeError:
                # A timed-out client has already closed its connection.
                pass


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8000), Handler).serve_forever()
