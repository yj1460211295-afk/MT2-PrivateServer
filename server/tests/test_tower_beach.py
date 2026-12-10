"""Unit tests for Throne Tower, Endless Tower, and Ancient Beach (tower_beach_data.py)."""
import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import tower_beach_data


def _session_bytes(userid: int = 10001) -> bytes:
    w = codec.FastBufWriter()
    w.i64(userid)
    w.i32(1)
    w.i32(1)
    return w.getvalue()


def _unpack_single_frame(raw: bytes) -> codec.Frame:
    frames = codec.split_stream(raw)
    assert len(frames) == 1, f'Expected 1 frame, got {len(frames)}'
    assert len(frames[0].pack()) == len(raw), 'Trailing bytes in frame'
    return frames[0]


def _encode_throne_formation(boss_entry: int = 0, index: int = 0, card_entries=None) -> bytes:
    w = codec.FastBufWriter()
    w.buf += _session_bytes()
    w.i16(0)           # throne_entry
    w.i16(boss_entry)  # boss_entry
    w.i16(0)           # type
    w.i16(index)       # index
    w.i32(-1)          # pet_entry
    cards = card_entries if card_entries is not None else [1001, 1002, 1003, 1004]
    w.i16(len(cards))
    for c in cards:
        w.i32(c)
    w.u32(1700000000)
    return w.getvalue()


def _encode_battle_back(is_win: bool = True, dmg: int = 25000) -> bytes:
    w = codec.FastBufWriter()
    w.bool(is_win)
    w.buf += int(dmg).to_bytes(8, 'little', signed=False)
    w.i32(0)   # deaths
    w.i32(15)  # time
    return w.getvalue()


class TestTowerBeach(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update({
            'normalProgress': 10,
            'passed': {},
            'level': 30,
            'exp': 0,
            'gold': 2000000,
            'stone': 10000,
            'phyForce': 120,
            'name': 'test_hero',
            'headEntry': 1,
            'headFrameEntry': 0,
            'cards': {
                '1001': {'level': 30, 'curExp': 0},
                '1002': {'level': 30, 'curExp': 0},
                '1003': {'level': 30, 'curExp': 0},
                '1004': {'level': 30, 'curExp': 0},
            },
            'items': {'2761': 10},
        })
        self._save_patcher = mock.patch.object(battle_data, 'save_progress')
        self._mock_save = self._save_patcher.start()

    def tearDown(self):
        self._save_patcher.stop()
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_handled_opcodes_count_and_skip_ranklist(self):
        self.assertEqual(len(tower_beach_data.THRONE_OPCODES), 21)
        self.assertEqual(len(tower_beach_data.ENDLESS_OPCODES), 6)
        self.assertEqual(len(tower_beach_data.ANCIENT_BEACH_OPCODES), 17)
        self.assertEqual(len(tower_beach_data.HANDLED_OPCODES), 44)
        self.assertNotIn(4646, tower_beach_data.HANDLED_OPCODES)
        self.assertIsNone(tower_beach_data.handle_tower_beach_opcode(4646, _session_bytes()))
        self.assertIsNone(tower_beach_data.handle_tower_beach_opcode(99999, _session_bytes()))

    def test_all_44_opcodes_return_valid_s2c_frames(self):
        expected_s2c = {
            # Throne
            5255: 5256, 5257: 5264, 5265: 5266, 5267: 5268, 5269: 5270,
            5271: 5272, 5273: 5376, 5377: 5378, 5379: 5380, 5381: 5382,
            5383: 5384, 5385: 5392, 5393: 5394, 5395: 5396, 5397: 5398,
            5399: 5400, 5401: 5408, 5409: 5410, 5411: 5412, 5413: 5414,
            5415: 5416,
            # Endless
            4640: 4641, 4642: 4643, 4644: 4645, 4648: 4649, 4656: 4657, 4674: 4675,
            # AncientBeach
            4454: 4455, 4456: 4457, 4464: 4465,
            4466: 4467, 4468: 4469, 4470: 4471, 4472: 4473,
            4480: 4481, 4482: 4483, 4484: 4485, 4486: 4487,
            4488: 4489, 4500: 4501, 4502: 4503, 4504: 4505,
            4608: 4609, 4610: 4611,
        }
        sess = _session_bytes()
        for c2s_op, s2c_op in expected_s2c.items():
            raw = tower_beach_data.handle_tower_beach_opcode(c2s_op, sess)
            self.assertIsNotNone(raw, f'Opcode {c2s_op} returned None')
            frame = _unpack_single_frame(raw)
            self.assertEqual(frame.opcode, s2c_op, f'Mismatch for C2S {c2s_op}')
            r = codec.FastBufReader(frame.payload)
            self.assertEqual(r.i32(), 0, f'OpResult != 0 for C2S {c2s_op}')

    def test_throne_flow_and_persistence(self):
        # Choose target guard boss = 2
        w = codec.FastBufWriter()
        w.buf += _session_bytes()
        w.i16(2)
        f = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(5265, w.getvalue()))
        self.assertEqual(f.opcode, 5266)
        self.assertEqual(battle_data.PROGRESS_STATE['throne']['chosen_guard_boss'], 2)

        # Set guard formation for boss 2
        tower_beach_data.handle_tower_beach_opcode(5267, _encode_throne_formation(boss_entry=2, index=1, card_entries=[1001, 1002]))
        self.assertEqual(len(battle_data.PROGRESS_STATE['throne']['guard_formations']['2']), 1)

        # Guard combat begin + end (not practice)
        w_begin = codec.FastBufWriter()
        w_begin.buf += _encode_throne_formation(boss_entry=2, index=1)[16:]  # reuse helper? easier to build directly
        w_b = codec.FastBufWriter()
        w_b.buf += _encode_throne_formation(boss_entry=2, index=1)
        w_b.bool(False)
        f_begin = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(5271, w_b.getvalue()))
        self.assertEqual(f_begin.opcode, 5272)

        w_end = codec.FastBufWriter()
        w_end.buf += _session_bytes()
        w_end.bool(False)  # is_practice
        w_end.i16(1)       # formation_index
        w_end.i16(2)       # boss_entry
        w_end.buf += _encode_battle_back(True, 33333)
        f_end = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(5273, w_end.getvalue()))
        self.assertEqual(f_end.opcode, 5376)
        self.assertEqual(battle_data.PROGRESS_STATE['throne']['guard_hurt']['2'], 33333)

        # Throne combat end decrements left_times
        w_tend = codec.FastBufWriter()
        w_tend.buf += _session_bytes()
        w_tend.bool(False)
        w_tend.i16(0)
        w_tend.i16(6)
        w_tend.buf += _encode_battle_back(True, 44444)
        f_tend = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(5385, w_tend.getvalue()))
        self.assertEqual(f_tend.opcode, 5392)
        self.assertEqual(battle_data.PROGRESS_STATE['throne']['throne_left_times']['6'], 2)
        self.assertEqual(battle_data.PROGRESS_STATE['throne']['throne_hurt']['6'], 44444)

        # Guess deducts gold
        gold_before = battle_data.PROGRESS_STATE['gold']
        w_guess = codec.FastBufWriter()
        w_guess.buf += _session_bytes()
        w_guess.i16(6)
        w_guess.i64(1001)
        w_guess.i16(1)
        f_guess = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(5409, w_guess.getvalue()))
        self.assertEqual(f_guess.opcode, 5410)
        self.assertLess(battle_data.PROGRESS_STATE['gold'], gold_before)
        self.assertEqual(len(battle_data.PROGRESS_STATE['throne']['guesses']), 1)
        self.assertTrue(self._mock_save.called)

    def test_endless_flow_and_persistence(self):
        # Buff level up
        w_buff = codec.FastBufWriter()
        w_buff.buf += _session_bytes()
        w_buff.i32(1)  # attack buff
        f_buff = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4656, w_buff.getvalue()))
        self.assertEqual(f_buff.opcode, 4657)
        atk_val = battle_data.PROGRESS_STATE['endless']['buffList'][1]['value']
        self.assertGreater(atk_val, 0)

        # Combat start
        w_start = codec.FastBufWriter()
        w_start.buf += _session_bytes()
        w_start.i16(2)
        w_start.i64(1001)
        w_start.i64(1002)
        f_start = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4642, w_start.getvalue()))
        self.assertEqual(f_start.opcode, 4643)
        self.assertTrue(battle_data.PROGRESS_STATE['endless']['isStarted'])

        # Combat end (win) -> floor 1 -> 2
        gold_before = battle_data.PROGRESS_STATE['gold']
        w_win = codec.FastBufWriter()
        w_win.buf += _session_bytes()
        w_win.buf += _encode_battle_back(True, 12000)
        f_win = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4644, w_win.getvalue()))
        self.assertEqual(f_win.opcode, 4645)
        self.assertEqual(battle_data.PROGRESS_STATE['endless']['floor'], 2)
        self.assertGreater(battle_data.PROGRESS_STATE['gold'], gold_before)

        # Combat end (lose) -> remainTimes 3 -> 2
        w_lose = codec.FastBufWriter()
        w_lose.buf += _session_bytes()
        w_lose.buf += _encode_battle_back(False, 3000)
        tower_beach_data.handle_tower_beach_opcode(4644, w_lose.getvalue())
        self.assertEqual(battle_data.PROGRESS_STATE['endless']['remainTimes'], 2)

        # Reward pick & smash
        f_pick = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4648, _session_bytes()))
        self.assertEqual(f_pick.opcode, 4649)
        f_smash = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4674, _session_bytes()))
        self.assertEqual(f_smash.opcode, 4675)
        self.assertEqual(battle_data.PROGRESS_STATE['endless']['smashIndex'], 1)

    def test_ancient_beach_flow_and_persistence(self):
        # Apply
        w_apply = codec.FastBufWriter()
        w_apply.buf += _session_bytes()
        w_apply.i16(3)
        for cid in (1001, 1002, 1003):
            w_apply.i64(cid)
        f_apply = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4454, w_apply.getvalue()))
        self.assertEqual(f_apply.opcode, 4455)
        ab = battle_data.PROGRESS_STATE['ancient_beach']
        self.assertTrue(ab['hasApply'])
        self.assertEqual(ab['state'], tower_beach_data.AB_STATE_MATCH1)
        self.assertEqual(ab['selfFormation'], [1001, 1002, 1003])

        # Match1 AttackerCombat + End -> Match2
        w_m1 = codec.FastBufWriter()
        w_m1.buf += _session_bytes()
        w_m1.i32(0)
        w_m1.i16(2)
        w_m1.i64(1001)
        w_m1.i64(1002)
        f_m1 = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4466, w_m1.getvalue()))
        self.assertEqual(f_m1.opcode, 4467)

        w_m1_end = codec.FastBufWriter()
        w_m1_end.buf += _session_bytes()
        w_m1_end.buf += _encode_battle_back(True, 20000)
        f_m1_end = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4480, w_m1_end.getvalue()))
        self.assertEqual(f_m1_end.opcode, 4481)
        self.assertEqual(ab['state'], tower_beach_data.AB_STATE_MATCH2)

        # Match2 + Match3 End -> Finish
        tower_beach_data.handle_tower_beach_opcode(4484, w_m1_end.getvalue())
        self.assertEqual(ab['state'], tower_beach_data.AB_STATE_MATCH3)
        tower_beach_data.handle_tower_beach_opcode(4504, w_m1_end.getvalue())
        self.assertEqual(ab['state'], tower_beach_data.AB_STATE_FINISH)
        self.assertTrue(len(ab['rewardList']) > 0)

        # PickReward clears rewardList
        f_pick = _unpack_single_frame(tower_beach_data.handle_tower_beach_opcode(4488, _session_bytes()))
        self.assertEqual(f_pick.opcode, 4489)
        self.assertEqual(ab['rewardList'], [])


if __name__ == '__main__':
    unittest.main()
