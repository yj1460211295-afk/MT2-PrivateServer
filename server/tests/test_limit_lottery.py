"""酒馆限时抽奖（server/limit_lottery_data.py）单元测试。"""
import copy
import os
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import battle_data
import codec
import limit_lottery_data


def _read_value(r: codec.FastBufReader, ftype: str, schema: dict):
    enums = set(schema['enums'])
    classes = schema['classes']
    if ftype in ('int', 'Int32'):
        return r.i32()
    if ftype in ('uint', 'UInt32'):
        return r.u32()
    if ftype in ('long', 'Int64'):
        return r.i64()
    if ftype in ('ulong', 'UInt64'):
        val = int.from_bytes(r.data[r.pos:r.pos + 8], 'little', signed=False)
        r.pos += 8
        return val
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
        val = struct.unpack_from('<f', r.data, r.pos)[0]
        r.pos += 4
        return val
    if ftype in ('string', 'String'):
        return r.string()
    if ftype.startswith('List<') and ftype.endswith('>'):
        cnt = r.i16()
        inner = ftype[5:-1].strip()
        return [_read_value(r, inner, schema) for _ in range(cnt)]
    if ftype.endswith('[]'):
        cnt = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner, schema) for _ in range(cnt)]
    if ftype in classes or ftype.split('.')[-1] in classes:
        cname = ftype if ftype in classes else ftype.split('.')[-1]
        return {sub_name: _read_value(r, sub_type, schema) for sub_type, sub_name in classes[cname]}
    if ftype in enums or ftype.split('.')[-1] in enums:
        return r.i32()
    raise ValueError(f'Unsupported FastBuf type: {ftype}')


def _decode_class(cls_name: str, payload: bytes) -> dict:
    import fastbuf_auto
    schema = fastbuf_auto._load_schema()
    r = codec.FastBufReader(payload)
    return {fname: _read_value(r, ftype, schema) for ftype, fname in schema['classes'][cls_name]}


def _make_draw_req(lottery_entry: int, option_entry: int, is_niudan: bool, is_free: bool = False, use_ticket: bool = False, step: int = 0) -> bytes:
    return (
        codec.FastBufWriter()
        .i64(10001).i32(1).i32(1)
        .i32(lottery_entry)
        .i32(option_entry)
        .bool(is_niudan)
        .bool(is_free)
        .bool(use_ticket)
        .i32(step)
        .getvalue()
    )


class LimitLotteryTests(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        battle_data.save_progress = lambda _st: None
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update({
            'level': 30,
            'exp': 0,
            'gold': 100000,
            'stone': 20000,
            'phyForce': 60,
            'vipExp': 0,
            'normalProgress': 5,
            'eliteProgress': 2,
            'items': {'3182': 2, '3183': 1},
            'cards': {
                '1001': {'entry': 0, 'level': 1, 'curExp': 0, 'skills': [1, 1, 1, 1]},
            },
        })

    def tearDown(self):
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_get_lottery_card_info_returns_active_limit_info(self):
        raw = limit_lottery_data.build_s2c_get_lottery_card_info()
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 276)
        msg = _decode_class('S2C_GetLotteryCardInfo', frame.payload)
        self.assertEqual(msg['result'], 0)
        self.assertEqual(len(msg['lotteryList']), 4)
        self.assertEqual(msg['limitInfo']['entry'], 2)
        self.assertGreater(msg['limitInfo']['end_time'], int(time.time()))
        self.assertEqual(msg['limitInfo']['progress'], 0)

    def test_is_limit_lottery_draw_routing(self):
        self.assertTrue(limit_lottery_data.is_limit_lottery_draw(_make_draw_req(999, 2, False)))
        self.assertFalse(limit_lottery_data.is_limit_lottery_draw(_make_draw_req(0, 0, False)))

    def test_single_and_ten_draw_deduct_stone_and_add_progress(self):
        req1 = _make_draw_req(999, 2, is_niudan=False, use_ticket=False)
        resp1 = codec.parse_frame(limit_lottery_data.build_s2c_draw_limit_lottery(req1))
        self.assertEqual(resp1.opcode, 278)
        msg1 = _decode_class('S2C_DrawLotteryCard', resp1.payload)
        self.assertEqual(msg1['result'], 0)
        self.assertEqual(msg1['lotteryEntry'], 999)
        self.assertEqual(msg1['optionEntry'], 2)
        self.assertEqual(len(msg1['rewardList']), 1)
        self.assertEqual(msg1['stone'], 20000 - 480)
        self.assertEqual(msg1['progress'], 1)

        req10 = _make_draw_req(999, 2, is_niudan=True, use_ticket=False)
        resp10 = codec.parse_frame(limit_lottery_data.build_s2c_draw_limit_lottery(req10))
        msg10 = _decode_class('S2C_DrawLotteryCard', resp10.payload)
        self.assertEqual(len(msg10['rewardList']), 10)
        self.assertEqual(msg10['stone'], 20000 - 480 - 4800)
        self.assertEqual(msg10['progress'], 11)

    def test_ticket_draw_deducts_ticket_not_stone(self):
        req = _make_draw_req(999, 2, is_niudan=False, use_ticket=True)
        resp = codec.parse_frame(limit_lottery_data.build_s2c_draw_limit_lottery(req))
        msg = _decode_class('S2C_DrawLotteryCard', resp.payload)
        self.assertEqual(msg['stone'], 20000)
        self.assertEqual(msg['ticket']['entry'], 3182)
        self.assertEqual(msg['ticket']['num'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['3182'], 1)

    def test_duplicate_hero_converts_to_shard_per_card_ex_config(self):
        expected_shard = battle_data.HERO_SHARDS[0]
        req = _make_draw_req(999, 2, is_niudan=False, use_ticket=False)
        with patch.object(limit_lottery_data, '_roll_drop_scheme', return_value=(1, 0, 1)):
            resp = codec.parse_frame(limit_lottery_data.build_s2c_draw_limit_lottery(req))
        msg = _decode_class('S2C_DrawLotteryCard', resp.payload)
        rew = msg['rewardList'][0]
        self.assertEqual(rew['card']['newCard'], [])
        self.assertEqual(rew['card']['newItem'], [])
        self.assertEqual(rew['item']['entry'], expected_shard)
        self.assertEqual(rew['item']['num'], 7)
        self.assertGreater(battle_data.PROGRESS_STATE['items'].get(str(expected_shard), 0), 0)

    def test_req_lottery_limit_reward_requires_progress_and_grants_hero(self):
        req = codec.FastBufWriter().i64(10001).i32(1).i32(1).i32(288).getvalue()
        # 积分不足时返回错误码 12485
        err_resp = codec.parse_frame(limit_lottery_data.build_s2c_req_lottery_limit_reward(req))
        self.assertEqual(err_resp.opcode, 4885)
        err_msg = _decode_class('S2C_ReqLotteryLimitReward', err_resp.payload)
        self.assertEqual(err_msg['result'], 12485)

        # 积分达到 500 后可领取，并扣减 500 积分
        battle_data.PROGRESS_STATE['limit_lottery'] = {
            'entry': 2,
            'end_time': int(time.time()) + 3600,
            'progress': 520,
        }
        ok_resp = codec.parse_frame(limit_lottery_data.build_s2c_req_lottery_limit_reward(req))
        self.assertEqual(ok_resp.opcode, 4885)
        ok_msg = _decode_class('S2C_ReqLotteryLimitReward', ok_resp.payload)
        self.assertEqual(ok_msg['result'], 0)
        self.assertEqual(ok_msg['card_id'], 288)
        self.assertEqual(ok_msg['progress'], 20)
        self.assertEqual(len(ok_msg['reward']['cards']), 1)
        self.assertEqual(ok_msg['reward']['cards'][0]['newCard'][0]['cardInfo']['entry'], 288)


if __name__ == '__main__':
    unittest.main()
