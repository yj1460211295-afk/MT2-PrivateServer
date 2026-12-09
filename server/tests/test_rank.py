import base64
import copy
import os
import sys
import threading
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import rank_data
import stub_server


def _build_session_payload(userid: int = 10001, key: int = 123456, pkey: int = 0) -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(userid).i32(key).i32(pkey)
    return w


def _read_card_brief(r: codec.FastBufReader) -> dict:
    return {
        'entry': r.i16(),
        'level': r.u16(),
        'quality': r.u8(),
        'starLv': r.u8(),
        'arousalStarLv': r.u8(),
        'reserve': int.from_bytes(r._take(8), 'little', signed=False),
    }


def _read_rank_player_info_ex(r: codec.FastBufReader) -> dict:
    user_id = r.i64()
    name = r.string()
    head_entry = r.i32()
    level = r.i32()
    guildname = r.string()
    card_count = r.i16()
    cards = [_read_card_brief(r) for _ in range(card_count)]
    five_power = r.i32()
    all_power = r.i32()
    order = r.i32()
    tower_num = r.i16()
    head_frame_entry = r.i16()
    wins_num = r.i32()
    return {
        'userId': user_id,
        'name': name,
        'headEntry': head_entry,
        'level': level,
        'guildname': guildname,
        'cardinfo': cards,
        'five_power': five_power,
        'all_power': all_power,
        'order': order,
        'tower_num': tower_num,
        'head_frame_entry': head_frame_entry,
        'wins_num': wins_num,
    }


def _decode_s2c_rank_list_info(payload: bytes) -> dict:
    r = codec.FastBufReader(payload)
    result = r.i32()
    rank_type = r.i32()
    cnt = r.i16()
    players = [_read_rank_player_info_ex(r) for _ in range(cnt)]
    my_order = r.i32()
    myinfo = _read_rank_player_info_ex(r)
    return {
        'result': result,
        'type': rank_type,
        'playerinfo': players,
        'my_order': my_order,
        'myinfo': myinfo,
        'eof': r.pos == len(r.data),
    }


class RankDataTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_all_rank_list_types_roundtrip(self):
        for rtype in range(0, 12):
            w = _build_session_payload(10001)
            w.i32(rtype)
            raw = rank_data.build_s2c_rank_list_info(w.getvalue())
            frame = codec.parse_frame(raw)
            self.assertEqual(frame.opcode, 1657)
            decoded = _decode_s2c_rank_list_info(frame.payload)
            self.assertTrue(decoded['eof'], f'rank_type={rtype} 未完整读取')
            self.assertEqual(decoded['result'], 0)
            self.assertEqual(decoded['type'], rtype)
            players = decoded['playerinfo']
            self.assertGreaterEqual(len(players), 13)
            self.assertEqual([p['order'] for p in players], list(range(1, len(players) + 1)))
            self.assertEqual(decoded['my_order'], decoded['myinfo']['order'])
            self.assertEqual(decoded['myinfo']['userId'], 10001)
            self.assertGreater(len(decoded['myinfo']['cardinfo']), 0)

    def test_rank_order_reflects_player_progression(self):
        battle_data.PROGRESS_STATE['level'] = 1
        battle_data.PROGRESS_STATE['normalProgress'] = 1
        _, low_lv_order, _ = rank_data.get_ranked_player_list(rank_data.EN_RANKLIST_LEVEL, 10001)

        battle_data.PROGRESS_STATE['level'] = 99
        battle_data.PROGRESS_STATE['normalProgress'] = 120
        for cid, cstate in battle_data.PROGRESS_STATE['cards'].items():
            cstate['level'] = 99
            cstate['quality'] = 5
            cstate['starLv'] = 5
        _, high_lv_order, high_info = rank_data.get_ranked_player_list(rank_data.EN_RANKLIST_LEVEL, 10001)
        _, high_pow_order, _ = rank_data.get_ranked_player_list(rank_data.EN_RANKLIST_TOP_FIVE_CARD, 10001)
        _, high_tower_order, _ = rank_data.get_ranked_player_list(rank_data.EN_RANKLIST_TOWER, 10001)

        self.assertLess(high_lv_order, low_lv_order)
        self.assertEqual(high_lv_order, 1)
        self.assertEqual(high_pow_order, 1)
        self.assertEqual(high_tower_order, 1)
        self.assertEqual(high_info['level'], 99)

    def test_unknown_rank_type_fallback(self):
        w = _build_session_payload(10001)
        w.i32(99)
        frame = codec.parse_frame(rank_data.build_s2c_rank_list_info(w.getvalue()))
        self.assertEqual(frame.opcode, 1657)
        decoded = _decode_s2c_rank_list_info(frame.payload)
        self.assertTrue(decoded['eof'])
        self.assertEqual(decoded['result'], 0)

    def test_paginate_entries(self):
        entries, _, _ = rank_data.get_ranked_player_list(rank_data.EN_RANKLIST_LEVEL, 10001)
        p0 = rank_data.paginate_entries(entries, page=0, page_size=5)
        p1 = rank_data.paginate_entries(entries, page=1, page_size=5)
        self.assertEqual(len(p0), 5)
        self.assertEqual(p0[0]['order'], 1)
        self.assertEqual(p1[0]['order'], 6)
        self.assertEqual(rank_data.paginate_entries(entries, page=-1, page_size=5), [])

    def test_cross_void_tower_and_beyond(self):
        sess = _build_session_payload(10001).getvalue()
        f1 = codec.parse_frame(rank_data.build_s2c_cross_void_tower_rank(sess))
        self.assertEqual(f1.opcode, 2065)
        r1 = codec.FastBufReader(f1.payload)
        self.assertEqual(r1.i32(), 0)
        cnt = r1.i16()
        self.assertGreaterEqual(cnt, 13)
        for _ in range(cnt):
            _read_rank_player_info_ex(r1)
        my_order = r1.i32()
        myinfo = _read_rank_player_info_ex(r1)
        self.assertEqual(my_order, myinfo['order'])
        self.assertEqual(r1.pos, len(r1.data))

        f2 = codec.parse_frame(rank_data.build_s2c_cross_void_tower_beyond(sess))
        self.assertEqual(f2.opcode, 2067)
        r2 = codec.FastBufReader(f2.payload)
        self.assertEqual(r2.i32(), 0)
        _tower_nums = r2.i32()
        target = _read_rank_player_info_ex(r2)
        self.assertGreater(target['tower_num'], 0)
        self.assertEqual(r2.pos, len(r2.data))

    def test_endless_history_and_arena_all_rank(self):
        sess = _build_session_payload(10001).getvalue()
        f_endless = codec.parse_frame(rank_data.build_s2c_endless_history_rank_list(sess))
        self.assertEqual(f_endless.opcode, 4647)
        re_buf = codec.FastBufReader(f_endless.payload)
        self.assertEqual(re_buf.i32(), 0)
        h_cnt = re_buf.i16()
        self.assertGreaterEqual(h_cnt, 13)

        f_arena = codec.parse_frame(rank_data.build_s2c_get_arena_all_rank(sess))
        self.assertEqual(f_arena.opcode, 1815)
        ra = codec.FastBufReader(f_arena.payload)
        self.assertEqual(ra.i32(), 0)
        self.assertGreater(ra.i32(), 0)
        self.assertGreater(ra.i32(), 0)
        self.assertEqual(ra.pos, len(ra.data))

    def test_pole_boss_rank_and_worship(self):
        sess = _build_session_payload(10001).getvalue()
        with mock.patch.object(battle_data, 'save_progress'):
            f_rank = codec.parse_frame(rank_data.build_s2c_pole_boss_rank_list(sess))
            self.assertEqual(f_rank.opcode, 4179)

            f_info = codec.parse_frame(rank_data.build_s2c_get_pole_boss_worship_info(sess))
            self.assertEqual(f_info.opcode, 4183)

            w_req = _build_session_payload(10001)
            w_req.i64(20001)
            f_w1 = codec.parse_frame(rank_data.build_s2c_pole_boss_worship(w_req.getvalue()))
            self.assertEqual(f_w1.opcode, 4181)
            self.assertIn(20001, battle_data.PROGRESS_STATE.get('worshippedUsers', []))

            # 重复膜拜同一玩家不应重复加体力
            phy_after_first = battle_data.PROGRESS_STATE['phyForce']
            rank_data.build_s2c_pole_boss_worship(w_req.getvalue())
            self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], phy_after_first)

    def test_camp_war_rank_list(self):
        sess = _build_session_payload(10001).getvalue()
        f = codec.parse_frame(rank_data.build_s2c_get_camp_war_rank_list(sess))
        self.assertEqual(f.opcode, 5206)
        r = codec.FastBufReader(f.payload)
        self.assertEqual(r.i32(), 0)  # result

    def test_http_stub_server_rank_list_route(self):
        srv = stub_server.make_server(0, '127.0.0.1')
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            w = _build_session_payload(10001)
            w.i32(rank_data.EN_RANKLIST_TOP_FIVE_CARD)
            req_frame = codec.Frame(opcode=1656, payload=w.getvalue()).pack()
            b64_req = base64.b64encode(req_frame)
            req = urllib.request.Request(
                f'http://127.0.0.1:{port}/ransmit.cgi?serverId=1&userid=10001',
                data=b64_req,
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                raw_resp = base64.b64decode(resp.read())
            s2c_frame = codec.parse_frame(raw_resp)
            self.assertEqual(s2c_frame.opcode, 1657)
            decoded = _decode_s2c_rank_list_info(s2c_frame.payload)
            self.assertTrue(decoded['eof'])
            self.assertEqual(decoded['type'], rank_data.EN_RANKLIST_TOP_FIVE_CARD)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
