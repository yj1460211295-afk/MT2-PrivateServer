"""符石购买体力（C2S_RUNESTONEPURCHASE 305 -> 306）与用户体力购买状态同步测试."""
import base64
import copy
import datetime
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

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


def _build_purchase_req(ptype: int = 0, param: int = 0) -> bytes:
    w = codec.FastBufWriter()
    w.i64(10001).i32(123456).i32(156)
    w.i32(ptype).i32(param)
    return w.getvalue()


class RuneStonePurchaseTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save_path = battle_data._SAVE_PATH
        self._tmpdir = tempfile.TemporaryDirectory()
        battle_data._SAVE_PATH = os.path.join(self._tmpdir.name, 'progress.json')
        battle_data.PROGRESS_STATE = {
            'normalProgress': 0,
            'passed': {},
            'level': 10,
            'exp': 0,
            'gold': 100000,
            'stone': 2000,
            'phyForce': 100,
            'vipExp': 0,
            'name': 'mt2crack1',
            'headEntry': 1,
            'headFrameEntry': 0,
            'signature': '',
            'titleEntry': 0,
            'cards': [],
            'items': {},
        }
        self._schema = _load_schema()

    def tearDown(self):
        battle_data.PROGRESS_STATE = self._orig_state
        battle_data._SAVE_PATH = self._orig_save_path
        self._tmpdir.cleanup()

    def test_buy_phyforce_increments_and_hits_vip_limit(self):
        """VIP0 上限 5 次，每次消耗 50 符石补充 120 体力，满 5 次后返回 1301."""
        for i in range(1, 6):
            raw = user_profile_data.handle_user_profile_packet(305, _build_purchase_req(0, 0))
            self.assertIsNotNone(raw)
            f = codec.parse_frame(raw)
            self.assertEqual(f.opcode, 306)
            msg = _decode_class(codec.FastBufReader(f.payload), 'S2C_RunestonePurchase', self._schema)
            self.assertEqual(msg['result'], 0)
            self.assertEqual(msg['type'], 0)
            self.assertEqual(msg['stone'], 2000 - 50 * i)
            self.assertEqual(msg['phyForce'], 100 + 120 * i)
            self.assertEqual(msg['phyforce_buy_times'], i)
            self.assertEqual(msg['max_phy_buy_times'], 5)
            self.assertEqual(msg['buy_phy_cost'], 50)

        # 第 6 次超出 VIP0 上限
        raw_over = user_profile_data.handle_user_profile_packet(305, _build_purchase_req(0, 0))
        msg_over = _decode_class(codec.FastBufReader(codec.parse_frame(raw_over).payload), 'S2C_RunestonePurchase', self._schema)
        self.assertEqual(msg_over['result'], 1301)
        self.assertEqual(msg_over['stone'], 1750)
        self.assertEqual(msg_over['phyForce'], 700)
        self.assertEqual(msg_over['phyforce_buy_times'], 5)

        # 验证持久化
        with open(battle_data._SAVE_PATH, 'r', encoding='utf-8') as f:
            saved = json.load(f)
        self.assertEqual(saved['phyForceBuyTimes'], 5)
        self.assertEqual(saved['phyForceBuyDate'], datetime.date.today().isoformat())

    def test_buy_phyforce_price_tier_escalation(self):
        """VIP5 上限 20 次：第 1~7 次 50 符石，第 8~11 次 100 符石，第 12 次 150 符石."""
        battle_data.PROGRESS_STATE['vipExp'] = 1000  # VIP 5 -> max 20
        battle_data.PROGRESS_STATE['stone'] = 5000
        for _ in range(7):
            user_profile_data.handle_user_profile_packet(305, _build_purchase_req(0, 0))
        status_after_7 = battle_data.get_phyforce_buy_status()
        self.assertEqual(status_after_7['phyforce_buy_times'], 7)
        self.assertEqual(status_after_7['max_phy_buy_times'], 20)
        self.assertEqual(status_after_7['buy_phy_cost'], 100)

        # 第 8 次购买应扣 100 符石
        raw_8 = user_profile_data.handle_user_profile_packet(305, _build_purchase_req(0, 0))
        msg_8 = _decode_class(codec.FastBufReader(codec.parse_frame(raw_8).payload), 'S2C_RunestonePurchase', self._schema)
        self.assertEqual(msg_8['result'], 0)
        self.assertEqual(msg_8['stone'], 5000 - 7 * 50 - 100)
        self.assertEqual(msg_8['phyforce_buy_times'], 8)
        self.assertEqual(msg_8['buy_phy_cost'], 100)

    def test_buy_phyforce_not_enough_stone(self):
        """符石不足时返回 111，不扣符石、不加体力、不增加次数."""
        battle_data.PROGRESS_STATE['stone'] = 30
        raw = user_profile_data.handle_user_profile_packet(305, _build_purchase_req(0, 0))
        msg = _decode_class(codec.FastBufReader(codec.parse_frame(raw).payload), 'S2C_RunestonePurchase', self._schema)
        self.assertEqual(msg['result'], 111)
        self.assertEqual(msg['stone'], 30)
        self.assertEqual(msg['phyForce'], 100)
        self.assertEqual(msg['phyforce_buy_times'], 0)
        self.assertEqual(msg['buy_phy_cost'], 50)

    def test_daily_reset_on_new_day(self):
        """跨天自动重置今日购买次数与价格."""
        yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        battle_data.PROGRESS_STATE['phyForceBuyDate'] = yesterday
        battle_data.PROGRESS_STATE['phyForceBuyTimes'] = 5

        status = battle_data.get_phyforce_buy_status()
        self.assertEqual(status['phyforce_buy_times'], 0)
        self.assertEqual(status['buy_phy_cost'], 50)

    def test_http_purchase_reflected_in_get_user_info(self):
        """端到端 HTTP 验证：购买体力后，S2C_GetUserInfo 的 User 与 VipLevel 均同步更新."""
        srv = stub_server.make_server(0, '127.0.0.1')
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def post_frame(frame_bytes: bytes) -> codec.Frame:
                body = base64.b64encode(frame_bytes)
                req = urllib.request.Request(
                    f'http://127.0.0.1:{port}/ransmit.cgi?serverId=1&userid=10001',
                    data=body,
                    method='POST',
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    raw = base64.b64decode(resp.read())
                return codec.parse_frame(raw)

            # 购买前先查 S2C_GetUserInfo
            ses = codec.FastBufWriter().i64(10001).i32(123456).i32(80).getvalue()
            f0 = post_frame(codec.Frame(opcode=codec.OP_C2S_GETUSERINFO, payload=ses).pack())
            info0 = _decode_class(codec.FastBufReader(f0.payload), 'S2C_GetUserInfo', self._schema)['userInfo']
            self.assertEqual(info0['phyforce_buy_times'], 0)
            self.assertEqual(info0['max_phy_buy_times'], 5)
            self.assertEqual(info0['buy_phy_cost'], 50)

            # 购买 1 次体力
            f_buy = post_frame(codec.Frame(opcode=305, payload=_build_purchase_req(0, 0)).pack())
            self.assertEqual(f_buy.opcode, 306)
            buy_msg = _decode_class(codec.FastBufReader(f_buy.payload), 'S2C_RunestonePurchase', self._schema)
            self.assertEqual(buy_msg['result'], 0)
            self.assertEqual(buy_msg['phyforce_buy_times'], 1)

            # 购买后再查 S2C_GetUserInfo
            f1 = post_frame(codec.Frame(opcode=codec.OP_C2S_GETUSERINFO, payload=ses).pack())
            info1 = _decode_class(codec.FastBufReader(f1.payload), 'S2C_GetUserInfo', self._schema)['userInfo']
            self.assertEqual(info1['stone'], 1950)
            self.assertEqual(info1['phyForce'], 220)
            self.assertEqual(info1['phyforce_buy_times'], 1)
            self.assertEqual(info1['max_phy_buy_times'], 5)
            self.assertEqual(info1['buy_phy_cost'], 50)
            self.assertEqual(info1['vip_level']['phyforce_buy_times'], 1)
            self.assertEqual(info1['vip_level']['max_phy_buy_times'], 5)
            self.assertEqual(info1['vip_level']['buy_phy_cost'], 50)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
