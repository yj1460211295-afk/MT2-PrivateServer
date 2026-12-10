import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import battle_data
import codec


class TestItemMachining(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        self._orig_save = battle_data.save_progress
        battle_data.save_progress = lambda state: None

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)
        battle_data.save_progress = self._orig_save

    def _build_req(self, mtype: int, entry: int, count: int = 1) -> bytes:
        w = codec.FastBufWriter()
        w.i64(10001).i32(1).i32(0)  # Session (16B)
        w.i32(mtype).i32(entry).i32(count)
        return bytes(w.buf)

    def test_compose_unowned_hero_returns_new_card_and_deducts_shards(self):
        # Pick an unowned hero from CARD_COMBINE_RULES (e.g. entry=8)
        owned = {
            battle_data.STARTER_HEROES[int(k)]['entry']
            if int(k) in battle_data.STARTER_HEROES
            else int(v.get('entry', 0))
            for k, v in battle_data.PROGRESS_STATE.get('cards', {}).items()
        }
        target_entry = next(e for e in battle_data.CARD_COMBINE_RULES if e not in owned)
        rule = battle_data.CARD_COMBINE_RULES[target_entry]
        shard_entry = rule['item_entry']
        need_num = rule['need_num']

        battle_data.PROGRESS_STATE.setdefault('items', {})[str(shard_entry)] = need_num + 5

        raw = battle_data.build_s2c_item_machining(self._build_req(0, target_entry, 1))
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 898)

        # Verify binary layout matching S2C_ItemMachining.Deserialize (0x15DD240)
        r = codec.FastBufReader(frame.payload)
        result = r.i32()
        gold = r.i64()
        new_card_len = r.i16()
        self.assertEqual(result, 0)
        self.assertGreaterEqual(gold, 0)
        self.assertEqual(new_card_len, 1)

        # NewCard.Deserialize (0x15556FC): List<Card> newCard, List<Item> newItem
        nc_cards_len = r.i16()
        self.assertEqual(nc_cards_len, 1)
        card_id = r.i64()
        card_entry = r.i32()
        card_lv = r.i32()
        card_exp = r.i32()
        self.assertGreater(card_id, 1004)
        self.assertEqual(card_entry, target_entry)
        self.assertEqual(card_lv, 1)
        self.assertEqual(card_exp, 0)

        # Remaining item count in state
        self.assertEqual(battle_data.PROGRESS_STATE['items'][str(shard_entry)], 5)

    def test_compose_owned_hero_falls_back_to_shards(self):
        # entry=0 (哀木涕) is owned by starter card 1001
        raw = battle_data.build_s2c_item_machining(self._build_req(0, 0, 1))
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 898)

        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        _gold = r.i64()
        new_card_len = r.i16()
        self.assertEqual(new_card_len, 1)
        nc_cards_len = r.i16()
        self.assertEqual(nc_cards_len, 0)
        nc_items_len = r.i16()
        self.assertEqual(nc_items_len, 1)


if __name__ == '__main__':
    unittest.main()
