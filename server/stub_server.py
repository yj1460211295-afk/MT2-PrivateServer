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
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import battle_data
import codec
import fastbuf_auto
from opcodes import OPCODE_NAMES

LAST_DUP_DATA = {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': 0, 'grade': 0}
LAST_COMBAT_CARDS = [1001, 1002, 1003, 1004]

WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
LOG_FILE = None


def log(line):
    line = '%s %s' % (time.strftime('%H:%M:%S'), line)
    print(line, flush=True)
    if LOG_FILE:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')


def server_list_payload(host='192.168.1.13', port=8080):
    return {
        'GameConfigInfo': {
            'GameId': 67,
            'GameName': 'MT2',
            'PatchUrl': '',
            'UpdateUrl': '',
            'ShareUrl': '',
            'PlayerInfoUrl': '',
            'CommunityUrl': '',
            'ChatUrl': '',
            'NoticeUrl': 'http://%s:%d/notice.json' % (host, port),
            'ConfigUrl': '',
            'ServerInfoUrl': '',
            'HorseRaceUrl': '',
            'KongJianUrl': '',
            'JingLingUrl': '',
            'MoreGameUrl': 'true|true',
            'MoreGameVersion': '',
            'MoreGameSwitch': '',
            'IsAuth': 0,
            'ServerMaxIndex': 1,
            'HttpetHost': 'http://%s:%d/ransmit.cgi' % (host, port),
            'otherMit': '',
        },
        'GameServerInfo': [
            {
                'I': 1,
                'D': '1',
                'N': 'Local-1',
                'P': host,
                'T': str(port),
                'S': 2,
                'B': host,
                'A': '一区',
                'C': '1',
                'white': '',
            }
        ],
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
        if path in ('/', '/serverlist', '/serverlist/') or re.match(r'^/\d+/[^/]+/\d+/?$', path):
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
        if path == '/notice.json':
            return self._json({'code': 0, 'data': []})
        if path in ('/health', '/ping'):
            return self._json({'ok': True})
        log('HTTP GET %s -> 404' % self.path)
        self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        try:
            raw = base64.b64decode(body.strip(), validate=True)
            frame = codec.parse_frame(raw)
            op_name = OPCODE_NAMES.get(frame.opcode, 'UNKNOWN')
            log('HTTP POST %s opcode=%d(%s) len=%d raw_hex=%s' % (
                self.path, frame.opcode, op_name, len(raw), raw.hex(' ')))
            resp = None
            if frame.opcode == codec.OP_C2S_LOGIN:
                req = codec.decode_c2s_login(frame.payload)
                log('  -> C2S_Login account=%s mac=%s server_id=%d' % (
                    req['account_name'], req['mac'], req['server_id']))
                resp = codec.encode_s2c_login(
                    userid=10001,
                    key=123456,
                    protocol_key=0,
                    server_time=int(time.time()),
                    time_zone=8,
                    newbie=0,
                    account_name=req['account_name'],
                    version='2.10.1',
                    result=0,
                )
            elif frame.opcode == codec.OP_C2S_GETUSERINFO:
                st = battle_data.PROGRESS_STATE
                lv = int(st.get('level', 1))
                payload = fastbuf_auto.encode_class('S2C_GetUserInfo', {
                    'userInfo': {
                        'name': 'mt2crack1',
                        'face': 1,
                        'headEntry': 1,
                        'level': lv,
                        'exp': int(st.get('exp', 0)),
                        'phyForce': int(st.get('phyForce', 60)),
                        'maxPhyForce': battle_data.get_max_phy_force(lv),
                        'battlePower': 1000 + (lv - 1) * 200,
                        'gold': int(st.get('gold', 100000)),
                        'stone': int(st.get('stone', 10000)),
                        'normalProgress': int(st.get('normalProgress', 0)),
                        'newbie_step': 10034,
                        'guide_dot_step': 10034,
                    }
                })
                resp = codec.Frame(opcode=codec.OP_S2C_GETUSERINFO, payload=payload).pack()
            elif frame.opcode == 67:  # C2S_GETDUPLICATEPROGRESS
                resp = battle_data.build_s2c_duplicate_progress()
            elif frame.opcode == 69:  # C2S_GETDUPLICATEREMAIN
                r_rem = codec.FastBufReader(frame.payload)
                r_rem.i64(); r_rem.i32(); r_rem.i32()
                resp = battle_data.build_s2c_duplicate_remain(r_rem.i32(), r_rem.i32())
            elif frame.opcode == 787:  # C2S_PICKDUPLICATEREWARD
                resp = battle_data.build_s2c_pick_duplicate_reward(frame.payload)
            elif frame.opcode == 915:  # C2S_GETSKILLPOINT
                resp = battle_data.build_s2c_get_skill_point()
            elif frame.opcode == codec.OP_C2S_GETGUILDDUPINFO:
                resp = codec.encode_s2c_get_guild_dup_info()
            elif frame.opcode == codec.OP_C2S_GETCARDBAG:
                payload = battle_data.build_card_bag_payload_v2()
                resp = codec.Frame(opcode=codec.OP_S2C_GETCARDBAG, payload=payload).pack()
            elif frame.opcode == 277:  # C2S_DRAWLOTTERYCARD
                resp = battle_data.build_s2c_draw_lottery_card(frame.payload)
            elif frame.opcode == 873:  # C2S_GETITEMLIST
                resp = battle_data.build_s2c_get_item_list()
            elif frame.opcode == 65:  # C2S_DUPLICATECOMBAT
                req = battle_data.decode_c2s_duplicate_combat(frame.payload)
                LAST_DUP_DATA.update(req['dupData'])
                if req['cardPosList']:
                    LAST_COMBAT_CARDS[:] = req['cardPosList']
                log('  -> C2S_DuplicateCombat dup=%s cards=%s' % (req['dupData'], req['cardPosList']))
                resp = battle_data.build_s2c_duplicate_combat(req)
            elif frame.opcode == 353:  # C2S_DUPLICATEENDREQ
                end_req = battle_data.decode_c2s_duplicate_end(frame.payload)
                log('  -> C2S_DuplicateEndReq result=%s dmg=%d deaths=%d time=%d' % (
                    end_req['result'], end_req['damage_amount'], end_req['deaths'], end_req['time']))
                resp = battle_data.build_s2c_duplicate_end(LAST_DUP_DATA, passed=True, combat_cards=LAST_COMBAT_CARDS)
            elif frame.opcode == codec.OP_C2S_GETEQUIPMENTBAG:
                resp = codec.encode_s2c_get_equipment_bag()
            elif frame.opcode == 873:  # C2S_GETITEMLIST
                resp = battle_data.build_s2c_get_item_list()
            elif frame.opcode == 2420:  # C2S_GETBAGITEMALTER
                resp = battle_data.build_s2c_get_bag_item_alter()
            elif frame.opcode == 881:  # C2S_USEITEM
                resp = battle_data.build_s2c_use_item(frame.payload)
            elif frame.opcode == 883:  # C2S_SELLITEM
                resp = battle_data.build_s2c_sell_item(frame.payload)
            elif frame.opcode == 897:  # C2S_ITEMMACHINING
                resp = battle_data.build_s2c_item_machining(frame.payload)
            elif frame.opcode == 25:  # C2S_REQCARDEVOLVE
                resp = battle_data.build_s2c_req_card_evolve(frame.payload)
            elif frame.opcode == 569:  # C2S_REQPAYORDERID
                resp = battle_data.build_s2c_req_pay_order_id(frame.payload)
            elif frame.opcode == 577:  # C2S_REQQUERYORDERID
                resp = battle_data.build_s2c_req_query_order_id(frame.payload)
            elif frame.opcode == codec.OP_C2S_GETCOURAGESHOPINFO:
                resp = codec.encode_s2c_get_courage_shop_info()
            elif frame.opcode == 1061:  # C2S_QUERYTXBALANCE
                st = battle_data.PROGRESS_STATE
                payload = fastbuf_auto.encode_class('S2C_QueryTxBalance', {
                    'balance': int(st.get('stone', 10000)),
                    'phyForce': int(st.get('phyForce', 120)),
                    'gold': int(st.get('gold', 100000)),
                })
                resp = codec.Frame(opcode=1062, payload=payload).pack()
            elif frame.opcode == 1593:  # C2S_SYNCCHANGEDATA
                st = battle_data.PROGRESS_STATE
                payload = fastbuf_auto.encode_class('S2C_SyncChangeData', {
                    'time': int(time.time()),
                    'timeZone': 8,
                    'phyForce': int(st.get('phyForce', 120)),
                })
                resp = codec.Frame(opcode=1600, payload=payload).pack()
            else:
                resp = fastbuf_auto.encode_auto_response(frame.opcode)
                if resp is not None:
                    log('  [AUTO] generated %s response' % op_name)

            if resp is not None:
                b64_resp = base64.b64encode(resp)
                resp_frame = codec.parse_frame(resp)
                resp_name = OPCODE_NAMES.get(resp_frame.opcode, 'UNKNOWN')
                log('  <- %s(%d) len=%d b64_len=%d' % (resp_name, resp_frame.opcode, len(resp), len(b64_resp)))
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(b64_resp)))
                self.end_headers()
                self.wfile.write(b64_resp)
                return
        except Exception as e:
            log('HTTP POST %s %d bytes parse_err=%s raw=%s' % (
                self.path, len(body), e, hexdump(body, 256)))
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
