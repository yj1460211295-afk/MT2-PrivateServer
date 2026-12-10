"""Unit tests for Outland, Dungeons, and Void PVE handlers in pve_extra_data.py."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import battle_data
import codec
import pve_extra_data


def _session_bytes(uid: int = 10001) -> bytes:
    w = codec.FastBufWriter()
    w.i64(uid).i32(1).i32(1)
    return w.getvalue()


def _unpack_single(raw: bytes) -> codec.Frame:
    return codec.parse_frame(raw)


class TestPveExtraData(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        self.save_calls = []

        def _mock_save(state):
            self.save_calls.append(state)

        battle_data.save_progress = _mock_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(copy.deepcopy(self._orig_state))
        battle_data.PROGRESS_STATE['gold'] = 100000
        battle_data.PROGRESS_STATE['stone'] = 10000
        battle_data.PROGRESS_STATE['level'] = 10
        battle_data.PROGRESS_STATE['exp'] = 0
        battle_data.PROGRESS_STATE.setdefault('items', {})

    def tearDown(self):
        battle_data.save_progress = self._orig_save
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_handled_opcodes_count_and_skips(self):
        self.assertEqual(len(pve_extra_data.HANDLED_OPCODES), 53)
        # 2064 and 2066 are handled by rank_data in stub_server.py
        self.assertNotIn(2064, pve_extra_data.HANDLED_OPCODES)
        self.assertNotIn(2066, pve_extra_data.HANDLED_OPCODES)
        self.assertIsNone(pve_extra_data.handle_pve_extra_opcode(2064, _session_bytes()))
        self.assertIsNone(pve_extra_data.handle_pve_extra_opcode(2066, _session_bytes()))
        self.assertIsNone(pve_extra_data.handle_pve_extra_opcode(999999, _session_bytes()))

    def test_all_53_opcodes_roundtrip(self):
        expected_s2c = {
            # Outland (26)
            1089: 1090, 1091: 1092, 1093: 1094, 1095: 1096, 1097: 1104,
            1139: 1140, 1141: 1142, 1145: 1152, 1153: 1154, 1301: 1302,
            1303: 1304, 1313: 1314, 1379: 1380, 1381: 1382, 1383: 1384,
            1625: 1632, 1633: 1634, 1641: 1648, 1924: 1925, 2068: 2069,
            4616: 4617, 4624: 4625, 4628: 4629, 4630: 4631, 4632: 4633,
            5417: 5424,
            # Dungeons (15)
            595: 596, 597: 598, 599: 600, 601: 608, 611: 612,
            791: 792, 793: 800, 801: 802, 803: 804, 903: 904,
            905: 912, 1043: 1044, 1045: 1046, 1047: 1048, 1894: 1895,
            # Void (12)
            409: 512, 513: 514, 515: 516, 517: 518, 519: 520,
            771: 772, 773: 774, 919: 920, 1926: 1927, 1928: 1929,
            1936: 1937, 1938: 1939,
        }
        self.assertEqual(set(expected_s2c.keys()), pve_extra_data.HANDLED_OPCODES)
        base = _session_bytes()
        for c2s, s2c in expected_s2c.items():
            raw = pve_extra_data.handle_pve_extra_opcode(c2s, base)
            self.assertIsNotNone(raw, f'Opcode {c2s} returned None')
            frame = _unpack_single(raw)
            self.assertEqual(frame.opcode, s2c, f'Opcode {c2s} expected S2C {s2c}, got {frame.opcode}')
            self.assertGreater(len(frame.payload), 0)

    def test_outland_combat_shop_sweep_persistence(self):
        # Enter outland 0
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).bool(False)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1091, w.getvalue()))
        self.assertEqual(f.opcode, 1092)

        # Combat end win
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).i32(20).bool(True)
        w.buf += (25000).to_bytes(8, 'little')
        w.i32(0).i32(12)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1141, w.getvalue()))
        self.assertEqual(f.opcode, 1142)
        self.assertTrue(battle_data.PROGRESS_STATE['outland']['floors']['0']['is_pass'])
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 101500)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10020)

        # Shop buy slot 0
        coin_before = battle_data.PROGRESS_STATE.get('outland_coin', 5000)
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).i32(0).i32(200)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1381, w.getvalue()))
        self.assertEqual(f.opcode, 1382)
        self.assertLess(battle_data.PROGRESS_STATE['outland_coin'], coin_before)
        self.assertEqual(battle_data.PROGRESS_STATE['outland']['shop_items'][0]['buyCount'], 1)

        # Sweep
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).bool(False)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1641, w.getvalue()))
        self.assertEqual(f.opcode, 1648)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 104000)
        self.assertGreater(len(self.save_calls), 0)

    def test_dungeons_new_combat_smash_buy(self):
        # Buy times for dupEntry=0
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).i32(0).i32(0).i32(0).u8(0).u8(0)  # DupCommonData
        w.i32(2)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1047, w.getvalue()))
        self.assertEqual(f.opcode, 1048)
        self.assertEqual(battle_data.PROGRESS_STATE['dungeons']['dungeons_1_times'], 4)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 9900)

        # New dungeons combat end win
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).i32(0).i32(0).i32(0).u8(0).u8(0)
        w.bool(True)
        w.buf += (18000).to_bytes(8, 'little')
        w.i32(0).i32(10)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1045, w.getvalue()))
        self.assertEqual(f.opcode, 1046)
        self.assertEqual(battle_data.PROGRESS_STATE['dungeons']['dungeons_1_times'], 3)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 102200)
        self.assertEqual(battle_data.PROGRESS_STATE['dungeons']['grades']['0'], 3)

        # New dungeons smash
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(0).i32(0).i32(0).i32(0).u8(0).u8(0)
        w.i32(2)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1894, w.getvalue()))
        self.assertEqual(f.opcode, 1895)
        self.assertEqual(battle_data.PROGRESS_STATE['dungeons']['dungeons_1_times'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 106200)

    def test_void_tower_and_rush_persistence(self):
        # Forward 1 floor
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(515, _session_bytes()))
        self.assertEqual(f.opcode, 516)
        self.assertEqual(battle_data.PROGRESS_STATE['void']['trench_entry'], 1)
        self.assertEqual(battle_data.PROGRESS_STATE['void']['record'], 1)
        self.assertGreater(battle_data.PROGRESS_STATE['gold'], 100000)

        # Combat end win -> floor 2
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.bool(True)
        w.buf += (20000).to_bytes(8, 'little')
        w.i32(0).i32(14)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(919, w.getvalue()))
        self.assertEqual(f.opcode, 920)
        self.assertEqual(battle_data.PROGRESS_STATE['void']['trench_entry'], 2)
        self.assertEqual(battle_data.PROGRESS_STATE['void']['record'], 2)

        # Revive with stone (type=1)
        stone_before = battle_data.PROGRESS_STATE['stone']
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i32(1)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(517, w.getvalue()))
        self.assertEqual(f.opcode, 518)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], stone_before - 50)
        self.assertEqual(battle_data.PROGRESS_STATE['void']['revive_stone_times'], 1)

        # Void rush combat + end
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i16(2).i64(1001).i64(1002).u32(100).i32(0)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1928, w.getvalue()))
        self.assertEqual(f.opcode, 1929)

        gold_before = battle_data.PROGRESS_STATE['gold']
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.bool(True)
        w.buf += (30000).to_bytes(8, 'little')
        w.i32(0).i32(15)
        f = _unpack_single(pve_extra_data.handle_pve_extra_opcode(1936, w.getvalue()))
        self.assertEqual(f.opcode, 1937)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], gold_before + 4000)


if __name__ == '__main__':
    unittest.main()
