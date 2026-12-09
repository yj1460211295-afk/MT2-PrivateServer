"""头像更换与玩家基础信息修改协议测试."""
import base64
import copy
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import battle_data
import codec
import stub_server
import user_profile_data


def _load_schema():
    path = os.path.join(SERVER_DIR, 'fastbuf_schema.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _decode_class(r: codec.FastBufReader, class_name: str, schema: dict) -> dict:
    enums = set(schema['enums'])
    classes = schema['classes']
    out = {}
    for ftype, fname in classes[class_name]:
        out[fname] = _read_value(r, ftype, schema, enums, classes)
    return out


def _read_value(r: codec.FastBufReader, ftype: str, schema: dict, enums: set, classes: dict):
    if ftype in ('int', 'Int32'):
        return r.i32()
    if ftype in ('uint', 'UInt32'):
        return r.u32()
    if ftype in ('long', 'Int64'):
        return r.i64()
    if ftype in ('ulong', 'UInt64'):
        return int.from_bytes(r._take(8), 'little', signed=False)
    if ftype in ('short', 'Int16'):
        return r.i16()
    if ftype in ('ushort', 'UInt16'):
        return r.u16()
    if ftype in ('byte', 'Byte'):
        return r.u8()
    if ftype in ('bool', 'Boolean'):
        return r.bool()
    if ftype in ('float', 'Single'):
        import struct
        return struct.unpack('<f', r._take(4))[0]
    if ftype in ('string', 'String'):
        return r.string()
    if ftype.startswith('List<') and ftype.endswith('>'):
        cnt = r.i16()
        inner = ftype[5:-1].strip()
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    if ftype.endswith('[]'):
        cnt = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    cname = ftype if ftype in classes else ftype.split('.')[-1]
    if cname in classes:
        return _decode_class(r, cname, schema)
    ename = ftype if ftype in enums else ftype.split('.')[-1]
    if ename in enums:
        return r.i32()
    raise ValueError('Unsupported type: %s' % ftype)


def _session_prefix(userid=10001, key=123456, seq=80) -> bytes:
    w = codec.FastBufWriter()
    w.i64(userid).i32(key).i32(seq)
    return w.getvalue()


class AvatarAndProfileTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save_path = battle_data._SAVE_PATH
        self._tmpdir = tempfile.TemporaryDirectory()
        battle_data._SAVE_PATH = os.path.join(self._tmpdir.name, 'progress.json')
        battle_data.PROGRESS_STATE = {
            'normalProgress': 0,
            'passed': {},
            'level': 1,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'name': 'mt2crack1',
            'headEntry': 1,
            'headFrameEntry': 0,
            'signature': '',
            'titleEntry': 0,
            'cards': {'1001': {'level': 1, 'curExp': 0}},
            'items': dict(battle_data.DEFAULT_ITEMS),
        }
        self._schema = _load_schema()

    def tearDown(self):
        battle_data.PROGRESS_STATE = self._orig_state
        battle_data._SAVE_PATH = self._orig_save_path
        self._tmpdir.cleanup()

    def test_real_capture_set_head_23_and_28(self):
        """使用 ws_frames_mymt.log 中抓到的真实 C2S_SETHEAD 帧验证回传与持久化."""
        raw_23 = bytes.fromhex(
            '00 01 0a 02 00 1f 00 00 00 03 04 11 27 00 00 00 00 00 00 40 e2 01 00 50 00 00 00 17 00 00 00'
        )
        frame_23 = codec.parse_frame(raw_23)
        self.assertEqual(frame_23.opcode, 1027)

        resp_23 = user_profile_data.handle_user_profile_packet(frame_23.opcode, frame_23.payload)
        self.assertIsNotNone(resp_23)
        out_23 = codec.parse_frame(resp_23)
        self.assertEqual(out_23.opcode, 1028)
        r = codec.FastBufReader(out_23.payload)
        self.assertEqual(r.i32(), 0)   # result == OK
        self.assertEqual(r.i32(), 23)  # headEntry == 23
        self.assertEqual(battle_data.PROGRESS_STATE['headEntry'], 23)

        raw_28 = bytes.fromhex(
            '00 01 0a 02 00 1f 00 00 00 03 04 11 27 00 00 00 00 00 00 40 e2 01 00 51 00 00 00 1c 00 00 00'
        )
        frame_28 = codec.parse_frame(raw_28)
        resp_28 = user_profile_data.handle_user_profile_packet(frame_28.opcode, frame_28.payload)
        out_28 = codec.parse_frame(resp_28)
        r2 = codec.FastBufReader(out_28.payload)
        self.assertEqual(r2.i32(), 0)
        self.assertEqual(r2.i32(), 28)
        self.assertEqual(battle_data.PROGRESS_STATE['headEntry'], 28)

        # 验证已落盘并可被 load_progress 读回
        reloaded = battle_data.load_progress()
        self.assertEqual(reloaded['headEntry'], 28)

    def test_legacy_save_compat(self):
        """旧存档缺少 headEntry 等字段时，load_progress 应补全默认值."""
        with open(battle_data._SAVE_PATH, 'w', encoding='utf-8') as f:
            json.dump({'level': 5, 'gold': 888}, f)
        loaded = battle_data.load_progress()
        self.assertEqual(loaded['headEntry'], 1)
        self.assertEqual(loaded['headFrameEntry'], 0)
        self.assertEqual(loaded['name'], 'mt2crack1')
        self.assertEqual(loaded['signature'], '')
        self.assertEqual(loaded['titleEntry'], 0)

    def test_other_profile_modifiers(self):
        """验证头像框、头像框列表、昵称、签名、称号协议解析与持久化."""
        # 1. C2S_CHANGEHEADFRAME (1639)
        w_hf = codec.FastBufWriter()
        w_hf.buf += _session_prefix()
        w_hf.i16(12)
        resp_hf = codec.parse_frame(
            user_profile_data.handle_user_profile_packet(1639, w_hf.getvalue())
        )
        self.assertEqual(resp_hf.opcode, 1640)
        r_hf = codec.FastBufReader(resp_hf.payload)
        self.assertEqual(r_hf.i32(), 0)
        self.assertEqual(r_hf.i16(), 12)
        self.assertEqual(battle_data.PROGRESS_STATE['headFrameEntry'], 12)

        # 2. C2S_REQHEADFRAMELIST (1637)
        resp_hfl = codec.parse_frame(
            user_profile_data.handle_user_profile_packet(1637, _session_prefix())
        )
        self.assertEqual(resp_hfl.opcode, 1638)
        decoded_hfl = _decode_class(codec.FastBufReader(resp_hfl.payload), 'S2C_GetHeadFrameList', self._schema)
        self.assertEqual(decoded_hfl['result'], 0)
        self.assertEqual(len(decoded_hfl['headFrame']), 1)
        self.assertEqual(decoded_hfl['headFrame'][0]['headFrameEntry'], 12)

        # 3. C2S_MODIFYNICKNAME (295)
        w_nick = codec.FastBufWriter()
        w_nick.buf += _session_prefix()
        w_nick.string('大酋长').i32(2)
        resp_nick = codec.parse_frame(
            user_profile_data.handle_user_profile_packet(295, w_nick.getvalue())
        )
        self.assertEqual(resp_nick.opcode, 296)
        decoded_nick = _decode_class(codec.FastBufReader(resp_nick.payload), 'S2C_ModifyNickName', self._schema)
        self.assertEqual(decoded_nick['result'], 0)
        self.assertEqual(decoded_nick['name'], '大酋长')
        self.assertEqual(decoded_nick['stone'], 10000)
        self.assertEqual(decoded_nick['step'], 2)
        self.assertEqual(battle_data.PROGRESS_STATE['name'], '大酋长')

        # 4. C2S_SETSIGNATURE (291)
        w_sig = codec.FastBufWriter()
        w_sig.buf += _session_prefix()
        w_sig.string('为了部落')
        resp_sig = codec.parse_frame(
            user_profile_data.handle_user_profile_packet(291, w_sig.getvalue())
        )
        self.assertEqual(resp_sig.opcode, 292)
        r_sig = codec.FastBufReader(resp_sig.payload)
        self.assertEqual(r_sig.i32(), 0)
        self.assertEqual(r_sig.string(), '为了部落')
        self.assertEqual(battle_data.PROGRESS_STATE['signature'], '为了部落')

        # 5. C2S_SETUSERTITLE (313)
        w_title = codec.FastBufWriter()
        w_title.buf += _session_prefix()
        w_title.i32(55)
        resp_title = codec.parse_frame(
            user_profile_data.handle_user_profile_packet(313, w_title.getvalue())
        )
        self.assertEqual(resp_title.opcode, 320)
        r_title = codec.FastBufReader(resp_title.payload)
        self.assertEqual(r_title.i32(), 0)
        self.assertEqual(r_title.i32(), 55)
        self.assertEqual(battle_data.PROGRESS_STATE['titleEntry'], 55)

    def test_http_set_head_reflected_in_get_user_info(self):
        """端到端 HTTP 验证：更换头像后，S2C_GetUserInfo 返回新的 headEntry."""
        srv = stub_server.make_server(0, '127.0.0.1')
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def post_frame(raw_frame: bytes) -> codec.Frame:
                body = base64.b64encode(raw_frame)
                req = urllib.request.Request(
                    f'http://127.0.0.1:{port}/ransmit.cgi?serverId=1&userid=10001',
                    data=body,
                    method='POST',
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    raw = base64.b64decode(resp.read())
                return codec.parse_frame(raw)

            # 1) 更换头像为 28
            raw_set = bytes.fromhex(
                '00 01 0a 02 00 1f 00 00 00 03 04 11 27 00 00 00 00 00 00 40 e2 01 00 51 00 00 00 1c 00 00 00'
            )
            f_set = post_frame(raw_set)
            self.assertEqual(f_set.opcode, 1028)
            r_set = codec.FastBufReader(f_set.payload)
            self.assertEqual(r_set.i32(), 0)
            self.assertEqual(r_set.i32(), 28)

            # 2) 重新请求 C2S_GETUSERINFO
            f_info = post_frame(codec.Frame(opcode=codec.OP_C2S_GETUSERINFO, payload=_session_prefix()).pack())
            self.assertEqual(f_info.opcode, codec.OP_S2C_GETUSERINFO)
            decoded = _decode_class(codec.FastBufReader(f_info.payload), 'S2C_GetUserInfo', self._schema)
            self.assertEqual(decoded['userInfo']['headEntry'], 28)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
