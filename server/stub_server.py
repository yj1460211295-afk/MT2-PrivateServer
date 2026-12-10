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
import copy
import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import activity_data
import battle_data
import codec
import flame_battle_data
import formation_data
import guild_data
import misc_play_data
import nurture_data
import pve_extra_data
import pvp_data
import quest_data
import social_data
import tower_beach_data
import user_profile_data
import fastbuf_auto
import home_data
import huodong_data
import left_gift_data
import limit_lottery_data
import rank_data
import shop_data
import welfare_data
from opcodes import OPCODE_NAMES

_DEFAULT_DUP_DATA = {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': 0, 'grade': 0}
_DEFAULT_COMBAT_CARDS = [1001, 1002, 1003, 1004]
_BATTLE_CONTEXTS = {}
MAX_POST_BYTES = 4 * 1024 * 1024
POST_READ_TIMEOUT = 10.0

WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
LOG_FILE = None
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET_ROOTS = [
    os.path.join(_BASE_DIR, 'out', 'assets'),
    r'D:\MT2\downloaded-resources\files\LocalCache',
]


class RequestBodyError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def resolve_asset_path(req_path: str):
    """将 /assets/... 或 CDN 资源路径安全映射到本地缓存目录中的文件。"""
    prefixes = (
        '/assets/',
        '/MT2_S/StableRes/',
        '/MT2_S/data/StreamingAssets/',
        '/mt2_small/guanfang/dataAndroid2.9.15_Trunk3/StreamingAssets/',
    )
    rel = None
    for p in prefixes:
        if req_path.startswith(p):
            rel = req_path[len(p):]
            break
    if rel is None:
        return None
    rel = urllib.parse.unquote(rel).lstrip('/\\')
    if not rel:
        return None
    for root in ASSET_ROOTS:
        if not os.path.isdir(root):
            continue
        root_real = os.path.realpath(root)
        cand = os.path.realpath(os.path.join(root_real, rel))
        if (cand == root_real or cand.startswith(root_real + os.sep)) and os.path.isfile(cand):
            return cand
    return None


def log(line):
    line = '%s %s' % (time.strftime('%H:%M:%S'), line)
    print(line, flush=True)
    if LOG_FILE:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')


def _battle_context_key(payload: bytes) -> bytes:
    """Identify a player session; protocolKey changes between requests.

    Evidence: out/stub_server_live.log:415,420 (0x50 -> 0x52), and
    il2cpp/dump.cs:438382-438387 for the Session field order.
    """
    if len(payload) < 16:
        raise ValueError('game payload is shorter than its 16-byte session prefix')
    return bytes(payload[:12])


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
            'NoticeUrl': '',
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
            req_host = (self.headers.get('Host') or '').split(':')[0] or '192.168.1.13'
            log('HTTP GET %s -> server list (host=%s:%d)' % (self.path, req_host, self.server.server_port))
            return self._json(server_list_payload(host=req_host, port=self.server.server_port))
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
        asset_file = resolve_asset_path(path)
        if asset_file:
            with open(asset_file, 'rb') as f:
                data = f.read()
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            log('HTTP GET %s -> asset %s (%dB)' % (self.path, os.path.basename(asset_file), len(data)))
            return
        log('HTTP GET %s -> 404' % self.path)
        self.send_error(404)

    def do_POST(self):
        body = b''
        frame = None
        op_name = 'UNKNOWN'
        try:
            body = self._read_post_body()
        except (TimeoutError, socket.timeout):
            self.close_connection = True
            return self.send_error(408, 'request body timed out')
        except RequestBodyError as exc:
            self.close_connection = True
            return self.send_error(exc.status, str(exc))
        try:
            raw = base64.b64decode(body.strip(), validate=True)
            frame = codec.parse_frame(raw)
            op_name = OPCODE_NAMES.get(frame.opcode, 'UNKNOWN')
            log('HTTP POST %s opcode=%d(%s) len=%d raw_hex=%s' % (
                self.path, frame.opcode, op_name, len(raw), raw.hex(' ')))
            resp = self._process_game_frame(frame)
        except Exception as exc:
            log('HTTP POST %s opcode=%s(%s) handler_err=%s: %s raw=%s\n%s' % (
                self.path, frame.opcode if frame is not None else 'unknown',
                op_name, type(exc).__name__, exc, hexdump(body, 256),
                traceback.format_exc()))
            resp = None
        if resp is None:
            return self._json({'code': 0, 'data': {}, 'message': ''})
        # State is committed before network I/O. A disconnected reader must not
        # roll back an operation which has already reached the database.
        resp_frame = codec.parse_frame(resp)
        b64_resp = base64.b64encode(resp)
        log('  <- %s(%d) len=%d b64_len=%d' % (
            OPCODE_NAMES.get(resp_frame.opcode, 'UNKNOWN'), resp_frame.opcode,
            len(resp), len(b64_resp)))
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(b64_resp)))
        self.end_headers()
        self.wfile.write(b64_resp)

    def _read_post_body(self):
        length = self.headers.get('Content-Length', '0')
        if self.headers.get('Transfer-Encoding') or not length.isascii() or not length.isdigit():
            raise RequestBodyError(400, 'invalid request body length')
        length = length.lstrip('0') or '0'
        if len(length) > 10:
            raise RequestBodyError(413, 'request body too large')
        n = int(length)
        if n > MAX_POST_BYTES:
            raise RequestBodyError(413, 'request body too large')
        previous_timeout = self.connection.gettimeout()
        self.connection.settimeout(POST_READ_TIMEOUT)
        try:
            body = self.rfile.read(n)
        finally:
            self.connection.settimeout(previous_timeout)
        if len(body) != n:
            raise RequestBodyError(400, 'truncated request body')
        return body

    def _process_game_frame(self, frame):
        # Only state mutation and persistence are serialized. Roll back battle
        # context as well as player data when encoding or persistence fails.
        with battle_data.STATE_LOCK:
            state_before = copy.deepcopy(battle_data.PROGRESS_STATE)
            contexts_before = copy.deepcopy(_BATTLE_CONTEXTS)
            battle_data.begin_progress_batch()
            try:
                resp = self._do_POST_locked(frame)
                if resp is not None:
                    codec.parse_frame(resp)
                    battle_data.commit_progress_batch()
                    return resp
            except Exception:
                self._restore_request_state(state_before, contexts_before)
                raise
            finally:
                battle_data.end_progress_batch()
            self._restore_request_state(state_before, contexts_before)
            return None

    @staticmethod
    def _restore_request_state(state, contexts):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(state)
        _BATTLE_CONTEXTS.clear()
        _BATTLE_CONTEXTS.update(contexts)
        battle_data.discard_progress_batch()

    def _do_POST_locked(self, frame):
        op_name = OPCODE_NAMES.get(frame.opcode, 'UNKNOWN')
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
            vip_exp = int(st.get('vipExp', 0))
            vip_lv = battle_data._get_vip_level(vip_exp)
            reg_cnt, reg_reward = welfare_data.get_registration_info()
            payload = fastbuf_auto.encode_class('S2C_GetUserInfo', {
                'userInfo': {
                    'name': str(st.get('name', 'mt2crack1')),
                    'face': 1,
                    'titleEntry': int(st.get('titleEntry', 0)),
                    'headEntry': int(st.get('headEntry', 1)),
                    'headFrameEntry': int(st.get('headFrameEntry', 0)),
                    'signature': str(st.get('signature', '')),
                    'level': lv,
                    'exp': int(st.get('exp', 0)),
                    'phyForce': int(st.get('phyForce', 60)),
                    'maxPhyForce': battle_data.get_max_phy_force(lv),
                    'battlePower': 1000 + (lv - 1) * 200,
                    'gold': int(st.get('gold', 100000)),
                    'stone': int(st.get('stone', 10000)),
                    'normalProgress': int(st.get('normalProgress', 0)),
                    'eliteProgress': int(st.get('eliteProgress', 0)),
                    'newbie_step': 10034,
                    'guide_dot_step': 10034,
                    'vip_data': {'vip_lv': vip_lv, 'vip_1_time': 0, 'vip_2_time': 0},
                    'vip_level': battle_data._build_vip_level_dict(vip_exp, vip_lv),
                    **battle_data.get_phyforce_buy_status(st, vip_lv=vip_lv),
                    **battle_data.get_exp_pool_status(st),
                    'registrationCount': reg_cnt,
                    'registrationReward': reg_reward,
                    **home_data.get_user_home_resources(),
                    **activity_data.build_user_activity_fields(),
                    **left_gift_data.build_user_left_gift_fields(),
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
        elif frame.opcode == codec.OP_C2S_GETCARDBAG:
            payload = battle_data.build_card_bag_payload_v2()
            resp = codec.Frame(opcode=codec.OP_S2C_GETCARDBAG, payload=payload).pack()
        elif frame.opcode == 275:  # C2S_GETLOTTERYCARDINFO
            resp = limit_lottery_data.build_s2c_get_lottery_card_info()
        elif frame.opcode == 277:  # C2S_DRAWLOTTERYCARD
            if limit_lottery_data.is_limit_lottery_draw(frame.payload):
                resp = limit_lottery_data.build_s2c_draw_limit_lottery(frame.payload)
            else:
                resp = battle_data.build_s2c_draw_lottery_card(frame.payload)
        elif frame.opcode == 4884:  # C2S_REQLOTTERLIMITREWARD
            resp = limit_lottery_data.build_s2c_req_lottery_limit_reward(frame.payload)
        elif frame.opcode == 873:  # C2S_GETITEMLIST
            resp = battle_data.build_s2c_get_item_list()
        elif frame.opcode == 65:  # C2S_DUPLICATECOMBAT
            req = battle_data.decode_c2s_duplicate_combat(frame.payload)
            context_key = _battle_context_key(frame.payload)
            start_request = hashlib.sha256(frame.payload).digest()
            context = _BATTLE_CONTEXTS.get(context_key)
            if context is not None and context.get('start_request') == start_request:
                resp = context['start_response']
            else:
                log('  -> C2S_DuplicateCombat dup=%s cards=%s' % (req['dupData'], req['cardPosList']))
                resp = battle_data.build_s2c_duplicate_combat(req)
                _BATTLE_CONTEXTS[context_key] = {
                    'dupData': dict(req['dupData']),
                    'cardPosList': list(req['cardPosList'] or _DEFAULT_COMBAT_CARDS),
                    'start_request': start_request,
                    'start_response': resp,
                }
        elif frame.opcode == 353:  # C2S_DUPLICATEENDREQ
            end_req = battle_data.decode_c2s_duplicate_end(frame.payload)
            log('  -> C2S_DuplicateEndReq result=%s dmg=%d deaths=%d time=%d' % (
                end_req['result'], end_req['damage_amount'], end_req['deaths'], end_req['time']))
            context_key = _battle_context_key(frame.payload)
            context = _BATTLE_CONTEXTS.get(context_key)
            end_request = hashlib.sha256(frame.payload[16:]).digest()
            if context is not None and context.get('end_request') == end_request:
                resp = context['end_response']
            elif context is None or 'end_response' in context:
                # OpResult_Duplicate_Invalid_State: il2cpp/dump.cs:433333.
                resp = battle_data.build_s2c_duplicate_end(
                    _DEFAULT_DUP_DATA, passed=False, result=608)
            else:
                resp = battle_data.build_s2c_duplicate_end(
                    context['dupData'], passed=end_req['result'],
                    combat_cards=context['cardPosList'])
                context['end_request'] = end_request
                context['end_response'] = resp
        elif frame.opcode == codec.OP_C2S_GETEQUIPMENTBAG:
            resp = codec.encode_s2c_get_equipment_bag()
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
        elif frame.opcode == 885:  # C2S_EQUIPBREAK
            resp = battle_data.build_s2c_equip_break(frame.payload)
        elif frame.opcode == 887:  # C2S_EQUIPLVUP
            resp = battle_data.build_s2c_equip_lv_up(frame.payload)
        elif frame.opcode == 1059:  # C2S_ONEKEYEQUIPLVUP
            resp = battle_data.build_s2c_one_key_equip_lv_up(frame.payload)
        elif frame.opcode == 1653:  # C2S_EQUIPBREAKQUICK
            resp = battle_data.build_s2c_equip_break_quick(frame.payload)
        elif frame.opcode == 4612:  # C2S_EQUIPSLOTUP
            resp = battle_data.build_s2c_equip_slot_up(frame.payload)
        elif frame.opcode == 569:  # C2S_REQPAYORDERID
            resp = battle_data.build_s2c_req_pay_order_id(frame.payload)
        elif frame.opcode == 577:  # C2S_REQQUERYORDERID
            resp = battle_data.build_s2c_req_query_order_id(frame.payload)
        elif frame.opcode == 1061:  # C2S_QUERYTXBALANCE
            resp = battle_data.build_s2c_query_tx_balance(frame.payload)
        elif frame.opcode == 1081:  # C2S_GETACTIVITYDATA
            r_act = codec.FastBufReader(frame.payload)
            r_act.i64(); r_act.i32(); r_act.i32()
            act_class_type = r_act.i32()
            resp = huodong_data.build_s2c_get_activity_data(act_class_type)
        elif frame.opcode == 1129:  # C2S_DRAWACTIVITYPRIZE
            resp = huodong_data.build_s2c_draw_activity_prize(frame.payload)
        elif frame.opcode == 1137:  # C2S_GETNEWREWARDFLAG
            resp = activity_data.build_s2c_get_new_reward_flag()
        elif frame.opcode == 1077:  # C2S_TXBUYSTOREITEM
            resp = huodong_data.build_s2c_tx_buy_store_item(frame.payload)
        elif frame.opcode == 1555:  # C2S_COLLECTEXCHANGE
            resp = huodong_data.build_s2c_collect_exchange(frame.payload)
        elif frame.opcode == 2182:  # C2S_GETTCACTBOXID
            resp = huodong_data.build_s2c_get_tc_act_box_id(frame.payload)
        elif frame.opcode == 2320:  # C2S_TCACTROULETTE
            resp = huodong_data.build_s2c_tc_act_roulette(frame.payload)
        elif frame.opcode == 2322:  # C2S_TCACTBUYFUND
            resp = huodong_data.build_s2c_tc_act_buy_fund(frame.payload)
        elif frame.opcode == 4128:  # C2S_GETTIGERLOTTERYINFO
            resp = huodong_data.build_s2c_get_tiger_lottery_info(frame.payload)
        elif frame.opcode == 4130:  # C2S_CHANGETIGERACTIVELOTTERY
            resp = huodong_data.build_s2c_change_tiger_active_lottery(frame.payload)
        elif frame.opcode == 4132:  # C2S_GAINTIGERLOTTERY
            resp = huodong_data.build_s2c_gain_tiger_lottery(frame.payload)
        elif frame.opcode == 4194:  # C2S_CORNUCOPIAGAIN
            resp = huodong_data.build_s2c_cornucopia_gain(frame.payload)
        elif frame.opcode == 4216:  # C2S_CLICKTENACTIVE
            resp = huodong_data.build_s2c_click_ten_active(frame.payload)
        elif frame.opcode == 4356:  # C2S_TCACTSCOREROULETTEGET
            resp = huodong_data.build_s2c_tc_act_score_roulette_get(frame.payload)
        elif frame.opcode == 4358:  # C2S_TCACTSCOREROULETTE
            resp = huodong_data.build_s2c_tc_act_score_roulette(frame.payload)
        elif frame.opcode == 4360:  # C2S_FRESHTCACTSCOREROULETTE
            resp = huodong_data.build_s2c_fresh_tc_act_score_roulette(frame.payload)
        elif frame.opcode == 4368:  # C2S_OBTAINTCACTSCOREITEM
            resp = huodong_data.build_s2c_obtain_tc_act_score_item(frame.payload)
        elif frame.opcode == 4708:  # C2S_USERROULETTESTATE
            resp = huodong_data.build_s2c_user_roulette_state(frame.payload)
        elif frame.opcode == 4710:  # C2S_GETNEWUSERROULETTE
            resp = huodong_data.build_s2c_get_new_user_roulette(frame.payload)
        elif frame.opcode == 1593:  # C2S_SYNCCHANGEDATA
            st = battle_data.PROGRESS_STATE
            payload = fastbuf_auto.encode_class('S2C_SyncChangeData', {
                'time': int(time.time()),
                'timeZone': 8,
                'phyForce': int(st.get('phyForce', 120)),
            })
            resp = codec.Frame(opcode=1600, payload=payload).pack()
        elif frame.opcode == 1656:  # C2S_RANKLISTINFO
            resp = rank_data.build_s2c_rank_list_info(frame.payload)
        elif frame.opcode == 2064:  # C2S_RANKLISTINFO_CROSS_VOIDTOWER
            resp = rank_data.build_s2c_cross_void_tower_rank(frame.payload)
        elif frame.opcode == 2066:  # C2S_RANKLISTINFO_CROSS_VOIDTOWER_BEYOND
            resp = rank_data.build_s2c_cross_void_tower_beyond(frame.payload)
        elif frame.opcode == 4646:  # C2S_GETENDLESSHISTORYRANKLIST
            resp = rank_data.build_s2c_endless_history_rank_list(frame.payload)
        elif frame.opcode == 1814:  # C2S_GETARENAALLRANK
            resp = rank_data.build_s2c_get_arena_all_rank(frame.payload)
        elif frame.opcode == 4178:  # C2S_POLEBOSSRANKLIST
            resp = rank_data.build_s2c_pole_boss_rank_list(frame.payload)
        elif frame.opcode == 4180:  # C2S_POLEBOSSWORSHIP
            resp = rank_data.build_s2c_pole_boss_worship(frame.payload)
        elif frame.opcode == 4182:  # C2S_GETPOLEBOSSWORSHIPINFO
            resp = rank_data.build_s2c_get_pole_boss_worship_info(frame.payload)
        elif frame.opcode == 5205:  # C2S_GETCAMPWARRANKLIST
            resp = rank_data.build_s2c_get_camp_war_rank_list(frame.payload)
        elif frame.opcode == 385:  # C2S_REGISTRATION
            resp = welfare_data.build_s2c_registration()
        elif frame.opcode == 1065:  # C2S_REQMONTHCARDDATA
            resp = welfare_data.build_s2c_req_month_card_data()
        elif frame.opcode == 4866:  # C2S_REQMONTHCARDDIALYREWARD
            resp = welfare_data.build_s2c_req_month_card_daily_reward(frame.payload)
        elif frame.opcode == 4726:  # C2S_GETFUNDSTATE
            resp = welfare_data.build_s2c_get_fund_state()
        elif frame.opcode == 4728:  # C2S_GETFUNDREWARDS
            resp = welfare_data.build_s2c_get_fund_rewards(frame.payload)
        elif frame.opcode == 4864:  # C2S_GETFUNDBUYREWARDS
            resp = welfare_data.build_s2c_get_fund_buy_rewards(frame.payload)
        elif frame.opcode == 4936:  # C2S_REQONEKEYFUNDREWARDS
            resp = welfare_data.build_s2c_get_one_key_fund_rewards(frame.payload)
        elif frame.opcode == 4882:  # C2S_USERDAILYGIFTINFO
            resp = welfare_data.build_s2c_user_daily_gift_info()
        elif frame.opcode == 4880:  # C2S_REQUSERDAILYGIFT
            resp = welfare_data.build_s2c_req_user_daily_gift(frame.payload)
        elif frame.opcode == 4930:  # C2S_REQUSERCHARGEHEAP
            resp = welfare_data.build_s2c_req_user_charge_heap()
        elif frame.opcode == 4932:  # C2S_REQUSERLOGINFUNDINFO
            resp = welfare_data.build_s2c_req_user_login_fund_info()
        elif frame.opcode == 4934:  # C2S_REQUSERLOGINFUNDREWARD
            resp = welfare_data.build_s2c_req_user_login_fund_reward(frame.payload)
        elif frame.opcode == 4946:  # C2S_REQCUSTOMIZING_GIFTINFO
            resp = welfare_data.build_s2c_req_customizing_gift_info()
        elif frame.opcode == 4948:  # C2S_REQCUSTOMIZING_SELECT
            resp = welfare_data.build_s2c_req_customizing_select(frame.payload)
        elif frame.opcode == 4950:  # C2S_REQCUSTOMIZING_REWARD
            resp = welfare_data.build_s2c_req_customizing_reward(frame.payload)
        elif frame.opcode == 4952:  # C2S_REQHERO_STAR_INFO
            resp = welfare_data.build_s2c_req_hero_star_info()
        elif frame.opcode == 4960:  # C2S_REQHERO_STAR_REWARD
            resp = welfare_data.build_s2c_req_hero_star_reward(frame.payload)
        elif frame.opcode == 4962:  # C2S_REQHERO_QUAL_INFO
            resp = welfare_data.build_s2c_req_hero_qual_info()
        elif frame.opcode == 4964:  # C2S_REQHERO_QUAL_REWARD
            resp = welfare_data.build_s2c_req_hero_qual_reward(frame.payload)
        elif frame.opcode == 5017:  # C2S_REQLOTTERYGIFTINFO
            resp = welfare_data.build_s2c_req_lottery_gift_info()
        elif frame.opcode == 5121:  # C2S_REQLOTTERYGIFTREWARD
            resp = welfare_data.build_s2c_req_lottery_gift_reward(frame.payload)
        elif frame.opcode == 4758:  # C2S_GETNEWFIRSTCHARGESTATE
            resp = activity_data.build_s2c_get_new_first_charge_state()
        elif frame.opcode == 4760:  # C2S_GETNEWFIRSTCHARGEREWARDS
            resp = activity_data.build_s2c_get_new_first_charge_rewards(frame.payload)
        elif frame.opcode == 4888:  # C2S_REQ7DAYLOGINGIFTINFO
            resp = activity_data.build_s2c_req_7day_login_gift_info()
        elif frame.opcode == 4896:  # C2S_REQ7DAYLOGINGIFT
            resp = activity_data.build_s2c_req_7day_login_gift(frame.payload)
        elif (left_resp := left_gift_data.handle_left_gift_packet(frame.opcode, frame.payload)) is not None:
            resp = left_resp
        elif frame.opcode == 4722:  # C2S_GETNEWTARGETACTIVITYDATA
            resp = activity_data.build_s2c_get_new_target_activity_data()
        elif frame.opcode == 4724:  # C2S_GETNEWTARGETREWARDS
            resp = activity_data.build_s2c_get_new_target_rewards(frame.payload)
        elif frame.opcode == 4676:  # C2S_WARORDERSTATE
            resp = activity_data.build_s2c_war_order_state()
        elif frame.opcode == 4912:  # C2S_REQWARORDERCONFIGS
            resp = activity_data.build_s2c_req_war_order_configs()
        elif frame.opcode == 4678:  # C2S_GETWARORDERREWARDS
            resp = activity_data.build_s2c_get_war_order_rewards()
        elif frame.opcode == 4704:  # C2S_GETONEWARORDERREWARD
            resp = activity_data.build_s2c_get_one_war_order_reward(frame.payload)
        elif frame.opcode == 4706:  # C2S_GETALLWARORDERREWARDS
            resp = activity_data.build_s2c_get_all_war_order_rewards()
        elif frame.opcode == 1800:  # C2S_CAN_PAY_FLAG
            resp = battle_data.build_s2c_can_pay_flag()
        elif frame.opcode == 4664:  # C2S_GETBUYGOODSLIST
            resp = battle_data.build_s2c_get_buy_goods_list()
        elif frame.opcode == 4754:  # C2S_GETCONTINUECHARGESTATE
            resp = activity_data.build_s2c_get_continue_charge_state(frame.payload)
        elif frame.opcode == 4756:  # C2S_GETCONTINUECHARGEREWARDS
            resp = activity_data.build_s2c_get_continue_charge_rewards(frame.payload)
        elif frame.opcode == 4886:  # C2S_LOCOJOYACTIVITYINFO
            resp = activity_data.build_s2c_locojoy_activity_info()
        elif (home_resp := home_data.handle_home_packet(frame.opcode, frame.payload)) is not None:
            resp = home_resp
        elif (profile_resp := user_profile_data.handle_user_profile_packet(frame.opcode, frame.payload)) is not None:
            resp = profile_resp
        elif (quest_resp := quest_data.handle_quest_opcode(frame.opcode, frame.payload)) is not None:
            resp = quest_resp
        elif (social_resp := social_data.handle_social_opcode(frame.opcode, frame.payload)) is not None:
            resp = social_resp
        elif (guild_resp := guild_data.handle_guild_opcode(frame.opcode, frame.payload)) is not None:
            resp = guild_resp
        elif (formation_resp := formation_data.handle_formation_opcode(frame.opcode, frame.payload)) is not None:
            resp = formation_resp
        elif (nurture_resp := nurture_data.handle_nurture_opcode(frame.opcode, frame.payload)) is not None:
            resp = nurture_resp
        elif (pve_extra_resp := pve_extra_data.handle_pve_extra_opcode(frame.opcode, frame.payload)) is not None:
            resp = pve_extra_resp
        elif (tower_resp := tower_beach_data.handle_tower_beach_opcode(frame.opcode, frame.payload)) is not None:
            resp = tower_resp
        elif (pvp_resp := pvp_data.handle_pvp_opcode(frame.opcode, frame.payload)) is not None:
            resp = pvp_resp
        elif (flame_resp := flame_battle_data.handle_flame_battle_opcode(frame.opcode, frame.payload)) is not None:
            resp = flame_resp
        elif (misc_resp := misc_play_data.handle_misc_play_opcode(frame.opcode, frame.payload)) is not None:
            resp = misc_resp
        elif (shop_resp := shop_data.handle_shop_opcode(frame.opcode, frame.payload)) is not None:
            resp = shop_resp
        else:
            resp = fastbuf_auto.encode_auto_response(frame.opcode)
            if resp is not None:
                log('  [AUTO] generated %s response' % op_name)
            else:
                log('  [UNHANDLED] opcode=%d(%s) has no business handler or schema response' % (
                    frame.opcode, op_name))

        return resp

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
