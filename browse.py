"""Read-only HTTP API and corpus browser for a run or its pools directory."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

KINDS = ('passages', 'paragraphs', 'sentences')
SEARCH_FIELDS = ('sample_id', 'candidate_id', 'option_id', 'id', 'scholar_id',
                 'document_id', 'chapter_id', 'unit_id', 'chapter_title', 'text')


def matches(row, query):
    return any(query in str(row.get(field, '')).casefold() for field in SEARCH_FIELDS)


def make_handler(folder, prompt_catalog=None):
    data = {}
    for kind in KINDS:
        path = folder / (kind + '.jsonl')
        if not path.is_file():
            raise ValueError(f'Missing {path}. Select a completed run or its pools directory.')
        with path.open(encoding='utf-8') as stream:
            data[kind] = [json.loads(line) for line in stream if line.strip()]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            query = params.get('q', [''])[0].strip().casefold()
            if url.path == '/':
                body = Path(__file__).with_name('browser.html').read_bytes()
                mime = 'text/html'
            elif url.path == '/ui_language.js':
                body = Path(__file__).with_name('ui_language.js').read_bytes()
                mime = 'text/javascript'
            elif url.path == '/prompts' and prompt_catalog is not None:
                body = prompt_catalog.read_bytes()
                mime = 'text/html'
            elif url.path == '/api/features':
                body = json.dumps({'prompts': prompt_catalog is not None}).encode()
                mime = 'application/json'
            elif url.path == '/api/summary':
                counts = {k: sum(matches(row, query) for row in rows) if query else len(rows)
                          for k, rows in data.items()}
                body = json.dumps(counts).encode()
                mime = 'application/json'
            elif url.path in {'/api/' + k for k in KINDS}:
                kind = url.path.split('/')[-1]
                try:
                    offset = int(params.get('offset', [0])[0])
                    limit = int(params.get('limit', [20])[0])
                    if offset < 0 or not 1 <= limit <= 100:
                        raise ValueError
                except ValueError:
                    self.send_error(400, 'Invalid offset or limit')
                    return
                rows = [row for row in data[kind] if matches(row, query)] if query else data[kind]
                body = json.dumps(rows[offset:offset + limit], ensure_ascii=False).encode()
                mime = 'application/json'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return Handler


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--prompt-catalog', type=Path, help='HTML prompt catalog to serve at /prompts')
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), make_handler(args.data, args.prompt_catalog)) as server:
        print(f'http://{args.host}:{server.server_port}/', flush=True)
        server.serve_forever()
