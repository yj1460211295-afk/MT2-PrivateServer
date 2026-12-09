import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import fastbuf_auto


class VarintTest(unittest.TestCase):
    def test_roundtrip(self):
        for v in (0, 1, 127, 128, 300, 16384, 2 ** 31 - 1, 2 ** 40):
            buf = bytearray()
            codec.put_uvarint(buf, v)
            got, pos = codec.get_uvarint(bytes(buf))
            self.assertEqual(got, v)
            self.assertEqual(pos, len(buf))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            codec.put_uvarint(bytearray(), -1)

    def test_truncated(self):
        with self.assertRaises(ValueError):
            codec.get_uvarint(bytes([0x80, 0x80]))


class FastBufTest(unittest.TestCase):
    def test_roundtrip(self):
        w = codec.FastBufWriter()
        w.u8(7).bool(True).i32(-1234).u32(4000000000).i64(-5)
        w.varint(300).string('hello').bytes(b'\x01\x02')
        r = codec.FastBufReader(w.getvalue())
        self.assertEqual(r.u8(), 7)
        self.assertTrue(r.bool())
        self.assertEqual(r.i32(), -1234)
        self.assertEqual(r.u32(), 4000000000)
        self.assertEqual(r.i64(), -5)
        self.assertEqual(r.varint(), 300)
        self.assertEqual(r.string(), 'hello')
        self.assertEqual(r.bytes(), b'\x01\x02')

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            codec.FastBufWriter().u8(256)


class FrameTest(unittest.TestCase):
    def test_roundtrip(self):
        for opcode in (0, 1, 1001, 0xFFFF):
            f = codec.Frame(opcode=opcode, payload=b'\x01\x02\x03', version=0x00020A01)
            raw = f.pack()
            self.assertEqual(len(raw), 11 + 3)
            g = codec.parse_frame(raw)
            self.assertEqual(g.opcode, opcode)
            self.assertEqual(g.version, 0x00020A01)
            self.assertEqual(g.payload, b'\x01\x02\x03')

    def test_real_c2s_login_frame(self):
        # Captured from ws_frames.log:33 (POST /ransmit.cgi?serverId=1&userid=0)
        raw = bytes.fromhex(
            '00 01 0a 02 00 8a 00 00 00 01 00 00 00 00 00 00 00 00 00 09 00 '
            '6d 74 32 63 72 61 63 6b 31 24 00 64 35 66 34 36 63 63 65 2d 62 '
            '34 30 31 2d 39 66 33 61 2d 37 30 32 32 2d 65 38 34 36 31 65 37 '
            '31 31 66 38 31 01 00 00 00 00 00 01 00 30 00 00 00 00 00 00 00 '
            '00 00 00 00 00 00 00 00 0a 00 32 30 36 37 30 30 37 30 30 31 01 '
            '00 00 00 00 00 00 00 02 00 00 00 00 00 00 00 00 00 00 00 00 00 '
            '00 00 00 00 00 00 00 00 00 00 00 00'
        )
        f = codec.parse_frame(raw)
        self.assertEqual(f.option, 0)
        self.assertEqual(f.version, 0x00020A01)
        self.assertEqual(f.opcode, 1)
        self.assertEqual(len(f.payload), 138 - 11)
        msg = codec.decode_c2s_login(f.payload)
        self.assertEqual(msg['account_id'], 0)
        self.assertEqual(msg['account_name'], 'mt2crack1')
        self.assertEqual(msg['mac'], 'd5f46cce-b401-9f3a-7022-e8461e711f81')
        self.assertEqual(msg['platform'], 1)
        self.assertEqual(msg['sessionId'], '0')
        self.assertEqual(msg['channel_id'], '2067007001')
        self.assertEqual(msg['server_id'], 1)
        self.assertEqual(msg['status'], 2)

    def test_encode_s2c_login(self):
        raw = codec.encode_s2c_login(
            userid=10001,
            key=123456,
            protocol_key=0,
            server_time=1700000000,
            time_zone=8,
            newbie=0,
            account_name='mt2crack1',
            version='2.10.1',
            result=0,
        )
        f = codec.parse_frame(raw)
        self.assertEqual(f.opcode, codec.OP_S2C_LOGIN)
        self.assertEqual(f.version, codec.VERSION_DEFAULT)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i64(), 10001)
        self.assertEqual(r.i32(), 123456)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.u32(), 1700000000)
        self.assertEqual(r.i32(), 8)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.string(), 'mt2crack1')
        self.assertEqual(r.string(), '2.10.1')
        self.assertEqual(r.pos, len(f.payload))

    def test_encode_s2c_get_user_info(self):
        raw = codec.encode_s2c_get_user_info(name='mt2crack1', level=5, gold=88888, stone=999)
        f = codec.parse_frame(raw)
        self.assertEqual(f.opcode, codec.OP_S2C_GETUSERINFO)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)
        self.assertFalse(r.bool())
        self.assertEqual(r.string(), 'mt2crack1')
        self.assertEqual(r.i32(), 1)
        self.assertEqual(r.i32(), 5)

    def test_encode_empty_sync_responses(self):
        for fn, expected_op in (
            (codec.encode_s2c_get_guild_dup_info, codec.OP_S2C_GETGUILDDUPINFO),
            (codec.encode_s2c_get_card_bag, codec.OP_S2C_GETCARDBAG),
            (codec.encode_s2c_get_equipment_bag, codec.OP_S2C_GETEQUIPMENTBAG),
            (codec.encode_s2c_get_courage_shop_info, codec.OP_S2C_GETCOURAGESHOPINFO),
        ):
            f = codec.parse_frame(fn())
            self.assertEqual(f.opcode, expected_op)
            self.assertEqual(codec.FastBufReader(f.payload).i32(), 0)

    def test_fastbuf_auto_matches_s2c_get_user_info(self):
        manual = codec.encode_s2c_get_user_info(
            name='mt2crack1', level=1, gold=100000, stone=10000,
            phy_force=120, max_phy_force=120, battle_power=1000,
        )
        auto_payload = fastbuf_auto.encode_class('S2C_GetUserInfo', {
            'userInfo': {
                'name': 'mt2crack1',
                'face': 1,
                'level': 1,
                'phyForce': 120,
                'maxPhyForce': 120,
                'battlePower': 1000,
                'gold': 100000,
                'stone': 10000,
            }
        })
        auto_frame = codec.Frame(opcode=codec.OP_S2C_GETUSERINFO, payload=auto_payload).pack()
        self.assertEqual(auto_frame, manual)

    def test_fastbuf_auto_skillpoint(self):
        resp = fastbuf_auto.encode_auto_response(915)
        self.assertIsNotNone(resp)
        f = codec.parse_frame(resp)
        self.assertEqual(f.opcode, 916)
        self.assertEqual(codec.FastBufReader(f.payload).i32(), 0)

    def test_starter_card_bag_encoding(self):
        cards = [
            {'card_id': 1000 + i, 'cardInfo': {'entry': entry, 'level': 1, 'quality': 1, 'starLv': 1}}
            for i, entry in enumerate((0, 1, 3, 6), 1)
        ]
        payload = fastbuf_auto.encode_class('S2C_GetCardBag', {'cardList': cards})
        r = codec.FastBufReader(payload)
        self.assertEqual(r.i32(), 0)   # result = OpResult_Ok
        self.assertEqual(r.i16(), 4)   # 4 starter cards
        self.assertEqual(r.i64(), 1001)
        self.assertEqual(r.u32(), 0)   # entry 0 (哀木涕)
        self.assertEqual(r.i32(), 1)   # level 1

    def test_tx_balance_and_sync_change_data(self):
        bal_payload = fastbuf_auto.encode_class('S2C_QueryTxBalance', {
            'balance': 10000, 'phyForce': 120, 'gold': 100000,
        })
        r = codec.FastBufReader(bal_payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i32(), 10000)

        sync_payload = fastbuf_auto.encode_class('S2C_SyncChangeData', {
            'time': 1700000000, 'timeZone': 8, 'phyForce': 120,
        })
        r2 = codec.FastBufReader(sync_payload)
        self.assertEqual(r2.i32(), 0)
        self.assertEqual(r2.u32(), 1700000000)
        self.assertEqual(r2.i32(), 8)
        self.assertEqual(r2.i32(), 120)

    def test_battle_data_builders(self):
        bag = battle_data.build_card_bag_payload()
        r = codec.FastBufReader(bag)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i16(), 4)

        raw65 = bytes.fromhex(
            '00 01 0a 02 00 5f 00 00 00 41 00 11 27 00 00 00 00 00 00 40 e2 01 '
            '00 4d 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 '
            '00 04 00 e9 03 00 00 00 00 00 00 eb 03 00 00 00 00 00 00 ec 03 00 '
            '00 00 00 00 00 ea 03 00 00 00 00 00 00 ff ff ff ff ff ff ff ff 7c '
            '17 19 6b 00 00 00 00'
        )
        req = battle_data.decode_c2s_duplicate_combat(codec.parse_frame(raw65).payload)
        self.assertEqual(req['cardPosList'], [1001, 1003, 1004, 1002])
        resp66 = battle_data.build_s2c_duplicate_combat(req)
        self.assertEqual(codec.parse_frame(resp66).opcode, 66)
        with mock.patch.object(battle_data, 'save_progress'), \
             mock.patch.dict(battle_data.PROGRESS_STATE, {
                 'normalProgress': 0,
                 'passed': {},
                 'level': 1,
                 'exp': 0,
                 'gold': 100000,
                 'stone': 10000,
                 'phyForce': 60,
                 'cards': {'1001': {'level': 1, 'curExp': 0}},
             }):
            resp354 = battle_data.build_s2c_duplicate_end(req['dupData'], passed=True)
            self.assertEqual(codec.parse_frame(resp354).opcode, 354)
            self.assertEqual(codec.parse_frame(battle_data.build_s2c_duplicate_progress()).opcode, 68)
            self.assertEqual(codec.parse_frame(battle_data.build_s2c_duplicate_remain()).opcode, 70)
            self.assertIsNotNone(fastbuf_auto.encode_auto_response(4740))

            # Stage 2 (trenchEntry=1, 大囧龟) dynamic monster wave
            req_t1 = {'dupData': {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 1, 'battleEntry': 0, 'stage': 0, 'grade': 0}, 'cardPosList': [1001, 1002], 'step': 0}
            self.assertEqual(codec.parse_frame(battle_data.build_s2c_duplicate_combat(req_t1)).opcode, 66)

            battle_data.build_s2c_duplicate_end(req_t1['dupData'], passed=True, combat_cards=[1001])
            self.assertGreater(battle_data.PROGRESS_STATE['level'], 1)
            self.assertGreater(battle_data.PROGRESS_STATE['cards']['1001']['level'], 1)
            if 4 in battle_data.TRENCH_MONSTERS:
                self.assertEqual(battle_data.TRENCH_MONSTERS[4]['waves'], 1)

            req787 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(0).i32(0).i32(10).getvalue()
            resp788 = battle_data.build_s2c_pick_duplicate_reward(req787)
            self.assertEqual(codec.parse_frame(resp788).opcode, 788)

            battle_data.PROGRESS_STATE['passed']['0'] = 3
            rem_ch1 = codec.parse_frame(battle_data.build_s2c_duplicate_remain(0, 1)).payload
            r_ch1 = codec.FastBufReader(rem_ch1)
            r_ch1.i32(); r_ch1.i32(); r_ch1.i32()
            cnt_ch1 = r_ch1.i16()
            entries_ch1 = []
            for _ in range(cnt_ch1):
                entries_ch1.append(r_ch1.i32())
                r_ch1.i32(); r_ch1.i32(); r_ch1.i32()
            self.assertNotIn(0, entries_ch1)

            sp = codec.parse_frame(battle_data.build_s2c_get_skill_point()).payload
            r_sp = codec.FastBufReader(sp)
            self.assertEqual(r_sp.i32(), 0)
            self.assertEqual(r_sp.i32(), 10)  # totalPoint
            self.assertEqual(r_sp.i32(), 0)   # passTime
            self.assertEqual(r_sp.i32(), 10)  # maxPoint

            # Lottery 10-pull check (both stone option 1 and gold option 3) + item bag
            for opt in (1, 3):
                req277 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(0).i32(opt).bool(False).bool(False).bool(False).i32(10034).getvalue()
                resp278 = battle_data.build_s2c_draw_lottery_card(req277)
                self.assertEqual(codec.parse_frame(resp278).opcode, 278)
            self.assertEqual(codec.parse_frame(battle_data.build_s2c_get_item_list()).opcode, 880)

            # Bag item list / alter / use / sell
            battle_data.PROGRESS_STATE['items'] = dict(battle_data.DEFAULT_ITEMS)
            resp880 = battle_data.build_s2c_get_item_list()
            f880 = codec.parse_frame(resp880)
            self.assertEqual(f880.opcode, 880)
            r880 = codec.FastBufReader(f880.payload)
            self.assertEqual(r880.i32(), 0)
            self.assertEqual(r880.i16(), len(battle_data.DEFAULT_ITEMS))

            f2421 = codec.parse_frame(battle_data.build_s2c_get_bag_item_alter())
            self.assertEqual(f2421.opcode, 2421)

            req881 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(769).i32(2).i64(0).i32(0).i32(0).getvalue()
            f882 = codec.parse_frame(battle_data.build_s2c_use_item(req881))
            self.assertEqual(f882.opcode, 882)
            self.assertEqual(battle_data.PROGRESS_STATE['items']['769'], 8)

            req883 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i16(1).i32(769).i32(3).i32(0).getvalue()
            f884 = codec.parse_frame(battle_data.build_s2c_sell_item(req883))
            self.assertEqual(f884.opcode, 884)
            self.assertEqual(battle_data.PROGRESS_STATE['items']['769'], 5)

            # Shard synthesis (type=0, entry=2 呆呆 -> shard 706 x10)
            battle_data.PROGRESS_STATE['items']['706'] = 15
            req897 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(0).i32(2).i32(1).getvalue()
            f898 = codec.parse_frame(battle_data.build_s2c_item_machining(req897))
            self.assertEqual(f898.opcode, 898)
            self.assertEqual(battle_data.PROGRESS_STATE['items']['706'], 5)
            r898 = codec.FastBufReader(f898.payload)
            self.assertEqual(r898.i32(), 0)   # result
            r898.i64()                        # gold
            self.assertEqual(r898.i16(), 1)   # newCard list count == 1

            # Card evolve (card_id=1001 哀木涕 star 1->2 -> shard 704 x20)
            battle_data.PROGRESS_STATE['items']['704'] = 25
            req25 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i64(1001).getvalue()
            f32 = codec.parse_frame(battle_data.build_s2c_req_card_evolve(req25))
            self.assertEqual(f32.opcode, 32)
            self.assertEqual(battle_data.PROGRESS_STATE['cards']['1001']['starLv'], 2)
            self.assertEqual(battle_data.PROGRESS_STATE['items']['704'], 5)

            # Recharge order + query order
            req569 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(0).string('locojoy.immt.d.chs.2').i32(1).i32(0).string('dev1').i32(7).getvalue()
            f576 = codec.parse_frame(battle_data.build_s2c_req_pay_order_id(req569))
            self.assertEqual(f576.opcode, 576)
            r576 = codec.FastBufReader(f576.payload)
            self.assertEqual(r576.i32(), 0)
            oid = r576.string()
            req577 = codec.FastBufWriter().i64(10001).i32(123456).i32(1).i32(0).string(oid).i32(300).getvalue()
            before_stone = battle_data.PROGRESS_STATE['stone']
            f578 = codec.parse_frame(battle_data.build_s2c_req_query_order_id(req577))
            self.assertEqual(f578.opcode, 578)
            self.assertGreater(battle_data.PROGRESS_STATE['stone'], before_stone)

    def test_short_frame(self):
        with self.assertRaises(ValueError):
            codec.parse_frame(b'\x01\x02')

    def test_split_stream(self):
        blob = codec.Frame(1, b'aa').pack() + codec.Frame(2, b'bbbb').pack()
        frames = codec.split_stream(blob)
        self.assertEqual([f.opcode for f in frames], [1, 2])
        self.assertEqual(frames[1].payload, b'bbbb')


if __name__ == '__main__':
    unittest.main(verbosity=2)
