#!/usr/bin/env python3
"""MT2 private-server stub: the four endpoints a cracked client talks to.

  GET  /              server list        (Settings.txt: ServerListURL)
  GET  /plt/67/users/ role list          (Settings.txt: RoleServerURL)
  POST /ransmit.cgi   HTTP game channel  (Settings.txt: HttpHost / HttpHostNew)
  WS   /proxy         game long connection (Settings.txt: WebSocketHost)

What it does today: answers the three HTTP calls and accepts the WebSocket,
logging every binary frame (opcode, length, hex, LEB128 of the first field) so
the real frame layout can be derived. What it does not do: speak the game
protocol back. That is the next stage - each C2S_/S2C_ pair in
protocol_messages.txt gets a handler as it is seen in the log.

Run:
  python server/stub_server.py --port 8080
  python server/stub_server.py --port 8080 --selftest

Then point the client at it:
  python tools/set_server.py --serverlist http://<pc-ip>:8080 \
      --role 'http://<pc-ip>:8080/plt/67/users/?open_id={0}&channel_id={1}' \
      --ws 'ws://<pc-ip>:8080/proxy' \
      --http 'http://<pc-ip>:8080/ransmit.cgi?serverId={0}&userid={1}'
  powershell -File tools/build_crack.ps1
"""
import argparse
import base64
import hashlib
import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
LOG_FILE = None


def log(line):
    line = '%s %s' % (time.strftime('%H:%M:%S'), line)
    print(line, flush=True)
    if LOG_FILE:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')


def server_list_payload():
    # Format guessed from the rest of the backend ({"code":..,"data":..,"message":..}).
    # Adjust the field names once the client's ParseServerList is traced.
    return {
        'code': 0,
        'data': {
            'server_list': [
                {'server_id': 1, 'server_name': 'Local-1', 'server_ip': '127.0.0.1',
                 'server_port': 8080, 'status': 0, 'recommend': 1},
            ]
        },
        'message': '',
    }


def role_list_payload(open_id, channel_id):
    return {
        'code': 0,
        'data': {'open_id': open_id, 'channel_id': channel_id, 'users': []},
        'message': '',
    }


def leb128(data, limit=5):
    value = shift = 0
    for i, b in enumerate(data[:limit]):
        value |= (b & 0x7f) << shift
        shift += 7
        if not b & 0x80:
            return value, i + 1
    return None, 0


def hexdump(data, n=64):
    return data[:n].hex(' ')


def read_exact(f, n):
    buf = b''
    while len(buf) < n:
        chunk = f.read(n - len(buf))
        if not chunk:
            raise ConnectionError('eof')
        buf += chunk
    return buf


def ws_frame(opcode, payload):
    header = bytes([0x80 | opcode])
    ln = len(payload)
    if ln < 126:
        header += bytes([ln])
    elif ln < 65536:
        header += bytes([126]) + ln.to_bytes(2, 'big')
    else:
        header += bytes([127]) + ln.to_bytes(8, 'big')
    return header + payload


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Upgrade', '').lower() == 'websocket':
            return self._websocket()
        path = self.path.split('?', 1)[0]
        if path in ('/', '/serverlist', '/serverlist/'):
            log('HTTP GET %s -> server list' % self.path)
            return self._json(server_list_payload())
        if path.startswith('/plt/'):
            open_id = channel_id = ''
            if '?' in self.path:
                for kv in self.path.split('?', 1)[1].split('&'):
                    k, _, v = kv.partition('=')
                    if k == 'open_id':
                        open_id = v
                    elif k == 'channel_id':
                        channel_id = v
            log('HTTP GET %s -> role list open_id=%s channel_id=%s' % (self.path, open_id, channel_id))
            return self._json(role_list_payload(open_id, channel_id))
        if path in ('/health', '/ping'):
            return self._json({'ok': True})
        log('HTTP GET %s -> 404' % self.path)
        self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        log('HTTP POST %s %d bytes: %s' % (self.path, len(body), hexdump(body, 96)))
        self._json({'code': 0, 'data': {}, 'message': ''})

    def _websocket(self):
        key = self.headers.get('Sec-WebSocket-Key', '')
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        self.wfile.write((
            'HTTP/1.1 101 Switching Protocols\r\n'
            'Upgrade: websocket\r\n'
            'Connection: Upgrade\r\n'
            'Sec-WebSocket-Accept: %s\r\n\r\n' % accept).encode())
        self.wfile.flush()
        log('WS open from %s' % (self.client_address,))
        frames = 0
        try:
            while True:
                b1, b2 = read_exact(self.rfile, 2)
                opcode = b1 & 0x0f
                masked = b2 >> 7
                ln = b2 & 0x7f
                if ln == 126:
                    ln = int.from_bytes(read_exact(self.rfile, 2), 'big')
                elif ln == 127:
                    ln = int.from_bytes(read_exact(self.rfile, 8), 'big')
                mask = read_exact(self.rfile, 4) if masked else b'\x00' * 4
                payload = bytearray(read_exact(self.rfile, ln))
                for i in range(ln):
                    payload[i] ^= mask[i & 3]
                payload = bytes(payload)

                if opcode == 0x8:
                    log('WS close (frames=%d)' % frames)
                    self.wfile.write(ws_frame(0x8, b''))
                    self.wfile.flush()
                    break
                if opcode == 0x9:
                    self.wfile.write(ws_frame(0xA, payload))
                    self.wfile.flush()
                    log('WS ping -> pong (%d bytes)' % ln)
                    continue
                if opcode == 0xA:
                    continue

                frames += 1
                vid, vlen = leb128(payload)
                kind = 'text' if opcode == 0x1 else 'binary'
                extra = ''
                if kind == 'text':
                    extra = ' "%s"' % payload[:80].decode('utf-8', 'replace')
                log('WS << %s frames=%d len=%d field0=%s(%dB) hex=%s%s'
                    % (kind, frames, ln, vid, vlen, hexdump(payload), extra))
        except (ConnectionError, OSError):
            log('WS closed (frames=%d)' % frames)


def make_server(port, host='0.0.0.0'):
    return ThreadingHTTPServer((host, port), Handler)


def selftest(port):
    srv = make_server(port, '127.0.0.1')
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.2)

    import urllib.request
    with urllib.request.urlopen('http://127.0.0.1:%d/serverlist' % port, timeout=5) as r:
        print('selftest HTTP /serverlist ->', r.status, r.read()[:120])

    s = socket.create_connection(('127.0.0.1', port), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall(('GET /proxy HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\n'
               'Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
               'Sec-WebSocket-Version: 13\r\n\r\n' % key).encode())
    print('selftest WS handshake ->', s.recv(4096).split(b'\r\n')[0].decode())

    payload = bytes.fromhex('0a 0b 0c 0d')
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    s.sendall(bytes([0x82, 0x80 | len(payload)]) + mask + masked)
    time.sleep(0.3)
    s.close()
    srv.shutdown()
    print('selftest done')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--host', default='0.0.0.0')
    ap.add_argument('--log', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ws_frames.log'))
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()

    global LOG_FILE
    LOG_FILE = args.log
    if args.selftest:
        selftest(args.port)
        return

    srv = make_server(args.port, args.host)
    log('listening on %s:%d  (log: %s)' % (args.host, args.port, LOG_FILE))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log('stopping')


if __name__ == '__main__':
    main()
