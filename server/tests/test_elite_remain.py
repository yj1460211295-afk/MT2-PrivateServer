"""精英副本剩余次数、通关/扫荡扣减、购买重置与跨天重置单元测试。"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import battle_data
import codec
import misc_play_data


def _decode_remain_resp(raw_frame: bytes):
    f = codec.parse_frame(raw_frame)
    assert f.opcode == 70
    r = codec.FastBufReader(f.payload)
    res = r.i32()
    dup_type = r.i32()
    dup_entry = r.i32()
    cnt = r.i16()
    items = []
    for _ in range(cnt):
        items.append({
            'entry': r.i32(),
            'remain': r.i32(),
            'grade': r.i32(),
            'buy_times': r.i32(),
        })
    return res, dup_type, dup_entry, items


class EliteRemainTest(unittest.TestCase):
    def _base_state(self):
        return {
            'normalProgress': 18,
            'passed': {'0': 3, '1': 3},
            'eliteProgress': 0,
            'elitePassed': {},
            'eliteUsedToday': {},
            'eliteDailyDate': time.strftime('%Y-%m-%d'),
            'dupBuyTimes': {},
            'level': 10,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'cards': {'1001': {'level': 1, 'curExp': 0}},
            'items': {'1200': 10},
        }

    def test_elite_remain_not_99_even_when_normal_passed(self):
        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            raw = battle_data.build_s2c_duplicate_remain(1, 0)
            res, dtype, dentry, items = _decode_remain_resp(raw)
            self.assertEqual(res, 0)
            self.assertEqual(dtype, 1)
            self.assertEqual(dentry, 0)
            by_entry = {x['entry']: x for x in items}
            self.assertIn(0, by_entry)
            self.assertEqual(by_entry[0]['remain'], 3)
            self.assertEqual(by_entry[0]['grade'], 0)
            self.assertEqual(by_entry[0]['buy_times'], 0)

    def test_normal_remain_is_unlimited(self):
        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            raw = battle_data.build_s2c_duplicate_remain(0, 0)
            res, dtype, dentry, items = _decode_remain_resp(raw)
            self.assertEqual(res, 0)
            self.assertEqual(dtype, 0)
            by_entry = {x['entry']: x for x in items}
            self.assertEqual(by_entry[0]['remain'], -1)
            self.assertNotEqual(by_entry[0]['remain'], 99)

    def test_elite_combat_end_smash_buy_and_daily_reset(self):
        st = self._base_state()
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, st, clear=True):
            # 1) 通关 1 次精英大囧龟 (dupType=1, trenchEntry=0)
            dup_data = {
                'dupEntry': 0,
                'dupType': 1,
                'trenchEntry': 0,
                'battleEntry': 0,
                'stage': 0,
                'grade': 0,
            }
            battle_data.build_s2c_duplicate_end(dup_data, passed=True, combat_cards=[1001])
            self.assertEqual(battle_data.PROGRESS_STATE['eliteProgress'], 1)
            self.assertEqual(battle_data.PROGRESS_STATE['normalProgress'], 18)
            self.assertEqual(battle_data.PROGRESS_STATE['elitePassed'].get('0'), 3)

            _, _, _, items = _decode_remain_resp(battle_data.build_s2c_duplicate_remain(1, 0))
            by_entry = {x['entry']: x for x in items}
            self.assertEqual(by_entry[0]['remain'], 2)
            self.assertEqual(by_entry[0]['grade'], 3)

            # 2) 扫荡 2 次精英大囧龟 -> 剩余 0 次
            req_smash = (
                codec.FastBufWriter()
                .i64(10001).i32(1).i32(1)
                .i32(0).i32(1).i32(0).i32(0).u8(0).u8(0)
                .i32(2).bool(True).bool(False)
                .getvalue()
            )
            f896 = codec.parse_frame(misc_play_data.build_s2c_duplicate_smash(req_smash))
            self.assertEqual(f896.opcode, 896)
            _, _, _, items = _decode_remain_resp(battle_data.build_s2c_duplicate_remain(1, 0))
            by_entry = {x['entry']: x for x in items}
            self.assertEqual(by_entry[0]['remain'], 0)

            # 3) 购买 1 次重置 -> buy_times=1, remain=3
            req_buy = (
                codec.FastBufWriter()
                .i64(10001).i32(1).i32(1)
                .i32(0).i32(1).i32(0).i32(0).u8(0).u8(0)
                .i32(1).bool(False)
                .getvalue()
            )
            f1056 = codec.parse_frame(misc_play_data.build_s2c_duplicate_buy_times_req(req_buy))
            self.assertEqual(f1056.opcode, 1056)
            _, _, _, items = _decode_remain_resp(battle_data.build_s2c_duplicate_remain(1, 0))
            by_entry = {x['entry']: x for x in items}
            self.assertEqual(by_entry[0]['buy_times'], 1)
            self.assertEqual(by_entry[0]['remain'], 3)

            # 4) 模拟跨天 -> 重置已用与购买次数，remain=3, buy_times=0
            battle_data.PROGRESS_STATE['eliteDailyDate'] = '1999-01-01'
            _, _, _, items = _decode_remain_resp(battle_data.build_s2c_duplicate_remain(1, 0))
            by_entry = {x['entry']: x for x in items}
            self.assertEqual(by_entry[0]['buy_times'], 0)
            self.assertEqual(by_entry[0]['remain'], 3)

            # 5) 进度包同时包含 normalProgress 和 eliteProgress
            f68 = codec.parse_frame(battle_data.build_s2c_duplicate_progress())
            r68 = codec.FastBufReader(f68.payload)
            self.assertEqual(r68.i32(), 0)
            self.assertEqual(r68.i32(), 18)
            self.assertEqual(r68.i32(), 1)


if __name__ == '__main__':
    unittest.main()
