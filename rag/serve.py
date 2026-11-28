#!/usr/bin/env python3
"""Loopback-only visual proof panel for the local RAG store.

Serves one static page and a tiny same-origin proxy:
  GET  /api/knowledge -> AI /v1/knowledge + local file hash comparison
  GET  /api/cards     -> CRM /v1/crm/requests, filtered to corpus references
  POST /api/search    -> AI /v1/search (local TF-IDF, no cloud call)

The AI token is read server-side and never sent to the browser.
"""
import argparse
import hashlib
import json
import os
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
AI_URL = os.getenv('SKYNET_AI_URL', 'http://127.0.0.1:8001')
CRM_URL = os.getenv('SKYNET_CRM_URL', 'http://127.0.0.1:8080')
CORPUS = Path(os.getenv('SKYNET_CORPUS', '/home/kate/skynet-ai-v01/data/knowledge.json'))
ENV_FILE = Path('/home/kate/skynet-ai-v01/.env')
MAX_BODY = 4096

STATIC = {'/', '/index.html', '/style.css', '/app.js'}


def read_token():
    token = os.getenv('AI_TOKEN', '').strip()
    if token:
        return token
    try:
        for line in ENV_FILE.read_text().splitlines():
            if line.startswith('AI_TOKEN='):
                return line.split('=', 1)[1].strip()
    except OSError:
        pass
    return ''


def call(url, token='', payload=None, timeout=6):
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        headers['Content-Type'] = 'application/json'
    request = Request(url, data=body, headers=headers,
                      method='POST' if body is not None else 'GET')
    with urlopen(request, timeout=timeout) as response:
        return response.status, response.read()


class Handler(SimpleHTTPRequestHandler):
    server_version = 'SkyNetRAGPanel/1.0'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):
        print('%s - %s' % (self.address_string(), fmt % args), flush=True)

    def host_ok(self):
        port = self.server.server_port
        return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

    def send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def static_ok(self, path):
        if path in STATIC:
            return True
        if path.startswith('/fonts/') and path.endswith('.woff2'):
            target = (ROOT / path.lstrip('/')).resolve()
            return target.is_relative_to(ROOT) and target.is_file()
        return False

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith('/api/'):
            if not self.host_ok():
                return self.send_json(403, {'detail': 'Invalid host'})
            return self.api_get(path)
        if not self.static_ok(path):
            return self.send_error(404)
        super().do_GET()

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path.startswith('/api/') or not self.static_ok(path):
            return self.send_error(404)
        super().do_HEAD()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path != '/api/search':
            return self.send_json(404, {'detail': 'Unsupported API path'})
        if not self.host_ok():
            return self.send_json(403, {'detail': 'Invalid host'})
        origin = self.headers.get('Origin')
        port = self.server.server_port
        if origin and origin not in (f'http://127.0.0.1:{port}', f'http://localhost:{port}'):
            return self.send_json(403, {'detail': 'Invalid origin'})
        if self.headers.get_content_type() != 'application/json':
            return self.send_json(415, {'detail': 'JSON required'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.send_json(400, {'detail': 'Invalid Content-Length'})
        if not 0 < size <= MAX_BODY:
            return self.send_json(413, {'detail': 'Invalid request size'})
        try:
            payload = json.loads(self.rfile.read(size))
            text = str(payload.get('text', '')).strip()
        except (ValueError, AttributeError):
            return self.send_json(400, {'detail': 'Invalid JSON'})
        if not 1 <= len(text) <= 500:
            return self.send_json(422, {'detail': 'Query must be 1..500 characters'})
        started = time.perf_counter()
        try:
            _, body = call(AI_URL + '/v1/search', read_token(), {'text': text})
        except HTTPError as exc:
            return self.send_json(502, {'detail': f'AI returned {exc.code}'})
        except (URLError, TimeoutError, OSError):
            return self.send_json(502, {'detail': 'AI service unavailable'})
        result = json.loads(body)
        result['latency_ms'] = round((time.perf_counter() - started) * 1000)
        result['at'] = time.strftime('%H:%M:%S')
        return self.send_json(200, result)

    def api_get(self, path):
        if path == '/api/knowledge':
            try:
                _, body = call(AI_URL + '/v1/knowledge', read_token())
            except HTTPError as exc:
                return self.send_json(502, {'detail': f'AI returned {exc.code}'})
            except (URLError, TimeoutError, OSError):
                return self.send_json(502, {'detail': 'AI service unavailable'})
            data = json.loads(body)
            try:
                raw = CORPUS.read_bytes()
            except OSError:
                raw = b''
            local_hash = hashlib.sha256(raw).hexdigest() if raw else ''
            data['integrity'] = {
                'file': str(CORPUS),
                'local_sha256': local_hash,
                'local_bytes': len(raw),
                'container_sha256': data['stats']['sha256'],
                'container_bytes': data['stats']['bytes'],
                'match': bool(local_hash) and local_hash == data['stats']['sha256'],
                'checked_at': time.strftime('%d.%m.%Y %H:%M:%S'),
            }
            return self.send_json(200, data)
        if path == '/api/cards':
            try:
                _, body = call(CRM_URL + '/v1/crm/requests')
            except (URLError, TimeoutError, OSError, HTTPError):
                return self.send_json(502, {'detail': 'CRM unavailable'})
            cards = json.loads(body)
            linked = []
            for card in cards:
                diagnostics = card.get('diagnostics') or {}
                if card.get('knowledge_refs') or diagnostics.get('guide_id'):
                    linked.append({
                        'id': card.get('id', ''),
                        'category': card.get('category', ''),
                        'status': card.get('status', ''),
                        'sources': card.get('sources') or [],
                        'knowledge_refs': card.get('knowledge_refs') or [],
                        'guide_id': diagnostics.get('guide_id'),
                        'outcome': diagnostics.get('outcome'),
                    })
            return self.send_json(200, {'total': len(cards), 'linked': linked})
        return self.send_json(404, {'detail': 'Unsupported API path'})


def main():
    parser = argparse.ArgumentParser(description='SkyNet RAG visual proof panel')
    parser.add_argument('--port', type=int, default=8090)
    args = parser.parse_args()
    print(f'RAG panel: http://127.0.0.1:{args.port}/', flush=True)
    print(f'AI: {AI_URL} · CRM: {CRM_URL} · corpus: {CORPUS}', flush=True)
    if not read_token():
        print('warning: AI_TOKEN is empty; AI calls will be unauthenticated', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
