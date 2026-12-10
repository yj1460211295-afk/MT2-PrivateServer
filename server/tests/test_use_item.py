import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
from tests.test_runestone_purchase import _decode_class, _load_schema

_SCHEMA = _load_schema()


def _pack_c2s_use_item(item_entry: int, use_num: int = 1, select_index: int = 0) -> bytes:
    w = codec.FastBufWriter()
    w.i64(10001).i32(123456).i32(1)
    w.i32(item_entry).i32(use_num).i64(-1).i32(-1).i32(select_index)
    return w.getvalue()


def _decode_s2c_use_item(frame_bytes: bytes) -> dict:
    frame = codec.parse_frame(frame_bytes)
    assert frame.opcode == 882
    return _decode_class(codec.FastBufReader(frame.payload), 'S2C_UseItem', _SCHEMA)


class UseItemSelfSelectGiftTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_use_self_select_blue_plus_one_material_pack(self):
        """使用 3073 自选全系蓝+1材料包，选中第 0 项(786)和第 7 项(949)应正确入库并写入 S2C_UseItem.reward。"""
        battle_data.PROGRESS_STATE['items'] = {'3073': 3, '949': 2}
        with mock.patch.object(battle_data, 'save_progress'):
            # 选中下标 0 -> 786 * 1
            resp0 = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 1, 0))
            dec0 = _decode_s2c_use_item(resp0)
            self.assertEqual(dec0['result'], 0)
            self.assertEqual(dec0['useItem'], {'entry': 3073, 'num': 2, 'diff': -1})
            self.assertTrue(dec0['reward']['need_add_drop_item'])
            self.assertEqual(dec0['reward']['items'], [{'entry': 786, 'num': 1, 'diff': 1}])
            self.assertEqual(battle_data.PROGRESS_STATE['items']['786'], 1)

            # 再使用 2 个，选中下标 7 -> 949 * 2（原本已有 2 个，新总量应为 4）
            resp1 = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 2, 7))
            dec1 = _decode_s2c_use_item(resp1)
            self.assertEqual(dec1['useItem'], {'entry': 3073, 'num': 0, 'diff': -2})
            self.assertTrue(dec1['reward']['need_add_drop_item'])
            self.assertEqual(dec1['reward']['items'], [{'entry': 949, 'num': 4, 'diff': 2}])
            self.assertEqual(battle_data.PROGRESS_STATE['items']['949'], 4)

    def test_use_self_select_currency_gift(self):
        """使用 3354 温馨货币自选包，选金币(0)或符石(1)应正确累加并同步。"""
        battle_data.PROGRESS_STATE['items'] = {'3354': 2}
        battle_data.PROGRESS_STATE['gold'] = 1000
        battle_data.PROGRESS_STATE['stone'] = 500
        with mock.patch.object(battle_data, 'save_progress'):
            resp_gold = battle_data.build_s2c_use_item(_pack_c2s_use_item(3354, 1, 0))
            dec_gold = _decode_s2c_use_item(resp_gold)
            self.assertEqual(dec_gold['gold'], 1000 + 588888)
            self.assertEqual(dec_gold['reward']['gold'], 588888)
            self.assertTrue(dec_gold['reward']['need_add_drop_item'])

            resp_stone = battle_data.build_s2c_use_item(_pack_c2s_use_item(3354, 1, 1))
            dec_stone = _decode_s2c_use_item(resp_stone)
            self.assertEqual(dec_stone['reward']['stone'], 188)
            self.assertEqual(battle_data.PROGRESS_STATE['stone'], 500 + 188)

    def test_use_self_select_invalid_index_no_reward(self):
        """下标越界时不应发放奖励，仅返回空 reward。"""
        battle_data.PROGRESS_STATE['items'] = {'3073': 1}
        with mock.patch.object(battle_data, 'save_progress'):
            resp = battle_data.build_s2c_use_item(_pack_c2s_use_item(3073, 1, 999))
            dec = _decode_s2c_use_item(resp)
            self.assertEqual(dec['useItem'], {'entry': 3073, 'num': 0, 'diff': -1})
            self.assertFalse(dec['reward']['need_add_drop_item'])
            self.assertEqual(dec['reward']['items'], [])

    def test_use_exp_potion_adds_exp_pool(self):
        """使用 701 魔法药剂(type=4, param0=400)应增加英雄经验池并写入 reward.exp_pool."""
        battle_data.PROGRESS_STATE['items'] = {'701': 5}
        battle_data.PROGRESS_STATE['expPool'] = 1000
        with mock.patch.object(battle_data, 'save_progress'):
            resp = battle_data.build_s2c_use_item(_pack_c2s_use_item(701, 2, 0))
            dec = _decode_s2c_use_item(resp)
            self.assertEqual(dec['result'], 0)
            self.assertEqual(dec['useItem'], {'entry': 701, 'num': 3, 'diff': -2})
            self.assertEqual(dec['reward']['exp_pool'], 800)
            self.assertTrue(dec['reward']['need_add_drop_item'])
            self.assertEqual(battle_data.PROGRESS_STATE['expPool'], 1800)

    def test_use_exp_potion_blocked_at_limit(self):
        """经验池已达 MAX_USER_EXP_POOL_LIMIT 时，使用魔法药剂返回错误且不消耗道具."""
        battle_data.PROGRESS_STATE['items'] = {'701': 5}
        battle_data.PROGRESS_STATE['expPool'] = battle_data.MAX_USER_EXP_POOL_LIMIT
        with mock.patch.object(battle_data, 'save_progress'):
            resp = battle_data.build_s2c_use_item(_pack_c2s_use_item(701, 1, 0))
            dec = _decode_s2c_use_item(resp)
            self.assertNotEqual(dec['result'], 0)
            self.assertEqual(dec['useItem'], {'entry': 701, 'num': 5, 'diff': 0})
            self.assertEqual(battle_data.PROGRESS_STATE['items']['701'], 5)
            self.assertEqual(battle_data.PROGRESS_STATE['expPool'], battle_data.MAX_USER_EXP_POOL_LIMIT)

    def test_http_get_user_info_syncs_exp_pool_and_limit(self):
        """端到端 HTTP 验证：S2C_GetUserInfo 下发 exp_pool 与 exp_pool_limit."""
        import base64
        import threading
        import urllib.request
        import stub_server

        battle_data.PROGRESS_STATE['expPool'] = 12345
        srv = stub_server.make_server(0, '127.0.0.1')
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            ses = codec.FastBufWriter().i64(10001).i32(123456).i32(80).getvalue()
            body = base64.b64encode(codec.Frame(opcode=codec.OP_C2S_GETUSERINFO, payload=ses).pack())
            req = urllib.request.Request(
                f'http://127.0.0.1:{port}/ransmit.cgi?serverId=1&userid=10001',
                data=body,
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = base64.b64decode(resp.read())
            f = codec.parse_frame(raw)
            self.assertEqual(f.opcode, codec.OP_S2C_GETUSERINFO)
            info = _decode_class(codec.FastBufReader(f.payload), 'S2C_GetUserInfo', _SCHEMA)['userInfo']
            self.assertEqual(info['exp_pool'], 12345)
            self.assertEqual(info['exp_pool_limit'], battle_data.MAX_USER_EXP_POOL_LIMIT)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
