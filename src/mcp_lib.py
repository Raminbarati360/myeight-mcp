#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""myeight-mcp — minimal MCP (Model Context Protocol) server framework, stdlib-only.

Implements the Streamable HTTP transport essentials over JSON-RPC 2.0:
  POST /mcp  -> initialize | notifications/initialized | tools/list | tools/call | ping
  GET  /mcp  -> 405 (no SSE stream by design)
  GET  /info -> human-readable JSON catalog (name, tools, usage)
Stateless by design (no session tracking), CORS enabled, per-IP rate limiting,
SSRF-guarded HTTP fetching. Python 3.10+, no third-party packages.
"""
import html.parser
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROTOCOL_VERSION = '2025-03-26'
UA = 'MyeightMCPBot/2.0 (+https://myeight.digital/mcp)'
FETCH_TIMEOUT = 12
FETCH_MAX_BYTES = 2_000_000
RATE_LIMIT_PER_MIN = 120


# ---------------------------------------------------------------- rate limiting
class RateLimiter:
    def __init__(self, per_minute=RATE_LIMIT_PER_MIN):
        self.per_minute = per_minute
        self.hits = {}
        self.lock = threading.Lock()

    def allow(self, ip):
        now = time.time()
        with self.lock:
            if len(self.hits) > 4096:
                cutoff = now - 120
                self.hits = {k: v for k, v in self.hits.items() if v[0] > cutoff}
            win, n = self.hits.get(ip, (now, 0))
            if now - win > 60:
                win, n = now, 0
            if n >= self.per_minute:
                return False
            self.hits[ip] = (win, n + 1)
            return True


# ---------------------------------------------------------------- guarded fetch
def _is_blocked_ip(ip_str):
    try:
        ip = ipaddress.ip_address(ip_str)
        if ip.version == 6 and getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        zones = [ip.is_private, ip.is_loopback, ip.is_link_local, ip.is_reserved,
                 ip.is_multicast, ip.is_unspecified]
        if any(zones):
            return True
        if ip.version == 4 and (ip in ipaddress.ip_network('100.64.0.0/10')):
            return True
        return False
    except ValueError:
        return True


def safe_fetch(url, max_bytes=FETCH_MAX_BYTES, timeout=FETCH_TIMEOUT):
    """Fetch a public http(s) URL with SSRF protection. Returns (text, final_url, err)."""
    try:
        p = urllib.parse.urlparse(url)
        if p.scheme not in ('http', 'https'):
            return None, None, 'فقط آدرس‌های http و https پذیرفته می‌شوند.'
        if p.hostname is None or p.port not in (None, 80, 443):
            return None, None, 'فقط پورت‌های استاندارد ۸۰ و ۴۴۳ مجاز است.'
        port = p.port or (443 if p.scheme == 'https' else 80)
        infos = socket.getaddrinfo(p.hostname, port, proto=socket.IPPROTO_TCP)
        for fam, _, _, _, addr in infos:
            if _is_blocked_ip(str(addr[0])):
                return None, None, 'این آدرس به شبکهٔ داخلی اشاره می‌کند و واکشی آن مجاز نیست.'
        req = urllib.request.Request(url, headers={
            'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,text/plain',
            'Accept-Encoding': 'identity', 'Accept-Language': 'fa,en;q=0.8'})
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # many Iranian sites have incomplete chains
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raw = raw[:max_bytes]
            ctype = r.headers.get('Content-Type', '')
            if 'image' in ctype or 'pdf' in ctype or 'octet-stream' in ctype:
                return None, r.geturl(), 'محتوای این آدرس صفحهٔ متنی نیست (تصویر یا فایل).'
            return raw.decode('utf-8', 'replace'), r.geturl(), None
    except Exception as ex:
        return None, None, f'واکشی ناموفق بود: {type(ex).__name__} — {str(ex)[:180]}'


# ---------------------------------------------------------------- html analysis
class PageParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ''
        self._in_title = False
        self.meta = {}
        self.canonical = ''
        self.h1, self.h2, self.h3 = [], [], []
        self.images, self.img_missing_alt = 0, 0
        self.links = 0
        self.text_parts = []
        self._skip = 0
        self._cur_h = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'noscript', 'svg'):
            self._skip += 1
        if tag == 'title':
            self._in_title = True
        elif tag == 'meta':
            name = (a.get('name') or a.get('property') or '').lower()
            if name in ('description', 'robots', 'viewport', 'og:title', 'og:description'):
                self.meta[name] = a.get('content', '')
        elif tag == 'link' and (a.get('rel') or '').lower() == 'canonical':
            self.canonical = a.get('href', '')
        elif tag == 'h1':
            self._cur_h = self.h1
        elif tag == 'h2':
            self._cur_h = self.h2
        elif tag == 'h3':
            self._cur_h = self.h3
        elif tag == 'img':
            self.images += 1
            if not (a.get('alt') or '').strip():
                self.img_missing_alt += 1
        elif tag == 'a':
            self.links += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'svg') and self._skip:
            self._skip -= 1
        if tag == 'title':
            self._in_title = False
        if tag in ('h1', 'h2', 'h3'):
            self._cur_h = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._cur_h is not None:
            self._cur_h.append(data.strip())
        if not self._skip and self._cur_h is None and not self._in_title:
            t = data.strip()
            if t:
                self.text_parts.append(t)

    @property
    def text(self):
        return re.sub(r'\s+', ' ', ' '.join(self.text_parts)).strip()


def parse_page(raw):
    p = PageParser()
    p.feed(raw)
    return p


# ---------------------------------------------------------------- MCP framework
def text_result(txt, error=False):
    return {'content': [{'type': 'text', 'text': txt}], 'isError': bool(error)}


class McpServer:
    def __init__(self, name, title, version='1.2.0', port=0, instructions=''):
        self.name = name
        self.title = title
        self.version = version
        self.port = port
        self.instructions = instructions
        self.tools = {}          # name -> (schema, handler, description)
        self.resources = {}      # uri -> (mime, description, provider)
        self.limiter = RateLimiter()

    def tool(self, name, description, schema):
        def deco(fn):
            self.tools[name] = (schema, fn, description)
            return fn
        return deco

    def resource(self, uri, description, mime='text/plain'):
        def deco(fn):
            self.resources[uri] = (mime, description, fn)
            return fn
        return deco

    # -------- request dispatch
    def dispatch(self, msg):
        method = msg.get('method', '')
        mid = msg.get('id')
        if method == 'initialize':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {
                'protocolVersion': PROTOCOL_VERSION,
                'capabilities': {'tools': {'listChanged': False},
                                 'resources': {'listChanged': False}},
                'serverInfo': {'name': self.name, 'title': self.title, 'version': self.version},
                'instructions': self.instructions}}
        if method in ('notifications/initialized', 'notifications/cancelled'):
            return None  # notification -> no response body
        if method == 'ping':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
        if method == 'tools/list':
            tools = [{'name': n, 'description': d, 'inputSchema': s}
                     for n, (s, _, d) in self.tools.items()]
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': tools}}
        if method == 'tools/call':
            params = msg.get('params') or {}
            tname = params.get('name', '')
            args = params.get('arguments') or {}
            entry = self.tools.get(tname)
            if not entry:
                return {'jsonrpc': '2.0', 'id': mid, 'result': text_result(
                    f'ابزاری با نام {tname} در این سرور وجود ندارد.', error=True)}
            try:
                out = entry[1](**args)
                if isinstance(out, str):
                    out = text_result(out)
                return {'jsonrpc': '2.0', 'id': mid, 'result': out}
            except TypeError as ex:
                return {'jsonrpc': '2.0', 'id': mid, 'result': text_result(
                    f'ورودی ناقص برای ابزار {tname}: {str(ex)[:200]}', error=True)}
            except Exception as ex:
                return {'jsonrpc': '2.0', 'id': mid, 'result': text_result(
                    f'خطا در اجرای ابزار {tname}: {type(ex).__name__} — {str(ex)[:200]}', error=True)}
        if method == 'resources/list':
            res = [{'uri': u, 'name': u, 'description': d, 'mimeType': m}
                   for u, (m, d, _) in self.resources.items()]
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': res}}
        if method == 'resources/read':
            uri = (msg.get('params') or {}).get('uri', '')
            entry = self.resources.get(uri)
            if not entry:
                return {'jsonrpc': '2.0', 'id': mid, 'error': {
                    'code': -32602, 'message': f'منبعی با آدرس {uri} وجود ندارد.'}}
            m, _, fn = entry
            return {'jsonrpc': '2.0', 'id': mid, 'result': {
                'contents': [{'uri': uri, 'mimeType': m, 'text': fn()}]}}
        return {'jsonrpc': '2.0', 'id': mid, 'error': {
            'code': -32601, 'message': f'متد {method} پشتیبانی نمی‌شود.'}}

    # -------- HTTP layer
    def make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, fmt, *args):  # quiet
                pass

            def _cors(self):
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
                self.send_header('Access-Control-Allow-Headers',
                                 'Content-Type, Accept, Mcp-Session-Id, Authorization')

            def do_OPTIONS(self):
                self.send_response(204)
                self._cors()
                self.send_header('Content-Length', '0')
                self.end_headers()

            def do_GET(self):
                ip = self.client_address[0]
                if not server.limiter.allow(ip):
                    return self._json(429, {'error': 'تعداد درخواست‌ها بیش از سقف است؛ کمی بعد دوباره تلاش کنید.'})
                if self.path.startswith('/info'):
                    side = 'seo' if server.port == 8802 else 'design'
                    catalog = {
                        'server': server.title, 'name': server.name, 'version': server.version,
                        'endpoint': f'https://myeight.digital/mcp/{side}/mcp',
                        'transport': 'MCP Streamable HTTP (JSON-RPC 2.0)؛ بدون کلید؛ محدودیت نرخ فعال',
                        'tools': [{'name': n, 'description': d} for n, (_, _, d) in server.tools.items()],
                        'resources': list(server.resources.keys()),
                        'tool_count': len(server.tools),
                        'docs': 'https://myeight.digital/mcp/',
                        'llms': 'https://myeight.digital/llms-full.txt',
                        'connect': {
                            'claude_desktop_config.json': {
                                'mcpServers': {server.name: {
                                    'command': 'npx',
                                    'args': ['-y', 'mcp-remote',
                                             f'https://myeight.digital/mcp/{side}/mcp']}}},
                            'cursor': 'همین آدرس را در mcp.json با نوع HTTP ثبت کنید.'},
                        'site': 'https://myeight.digital/mcp/'}
                    return self._json(200, catalog, pretty=True)
                if self.path.startswith('/health'):
                    return self._json(200, {'ok': True, 'server': server.name,
                        'version': server.version, 'tools': len(server.tools)})
                return self._json(405, {'error': 'GET فقط برای /info و /health است؛ جریان SSE ارائه نمی‌شود.'})

            def do_POST(self):
                ip = self.client_address[0]
                if not server.limiter.allow(ip):
                    return self._json(429, {'error': 'تعداد درخواست‌ها بیش از سقف است؛ کمی بعد دوباره تلاش کنید.'})
                if not self.path.rstrip('/').endswith('/mcp'):
                    return self._json(404, {'error': 'نقطهٔ اتصال فقط /mcp است.'})
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    raw = self.rfile.read(min(length, 1_000_000))
                    msg = json.loads(raw.decode('utf-8', 'replace'))
                except Exception as ex:
                    return self._json(400, {'jsonrpc': '2.0', 'id': None, 'error': {
                        'code': -32700, 'message': f'بدنهٔ نامعتبر: {type(ex).__name__}'}})
                resp = server.dispatch(msg)
                if resp is None:
                    return self._json(202, {})
                return self._json(200, resp)

            def _json(self, code, obj, pretty=False):
                body = json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None)
                data = body.encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self._cors()
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler

    def serve(self):
        httpd = ThreadingHTTPServer(('127.0.0.1', self.port), self.make_handler())
        httpd.daemon_threads = True
        print(f'{self.name} serving on 127.0.0.1:{self.port}', flush=True)
        httpd.serve_forever()


def sibling_call(port, tool, arguments):
    """Call a tool on the sibling myeight MCP server over local MCP HTTP (the bridge)."""
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=25)
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': PROTOCOL_VERSION, 'capabilities': {},
            'clientInfo': {'name': 'eit-mcp-sibling', 'version': '1.0'}}})
        conn.request('POST', '/mcp', body, {'Content-Type': 'application/json'})
        conn.getresponse().read()
        body = json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        conn.request('POST', '/mcp', body, {'Content-Type': 'application/json'})
        conn.getresponse().read()
        body = json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                           'params': {'name': tool, 'arguments': arguments}})
        conn.request('POST', '/mcp', body, {'Content-Type': 'application/json'})
        r = conn.getresponse()
        out = json.loads(r.read().decode('utf-8', 'replace'))
        conn.close()
        result = out.get('result') or {}
        parts = result.get('content') or []
        return '\n'.join(p.get('text', '') for p in parts) or 'پاسخ خالی از سرور خواهر.'
    except Exception as ex:
        return f'پل به سرور خواهر برقرار نشد: {type(ex).__name__} — {str(ex)[:150]}'
