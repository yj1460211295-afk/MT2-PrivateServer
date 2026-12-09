import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import home_data


def _session_writer() -> codec.FastBufWriter:
    return codec.FastBufWriter().i64(10001).i32(123456).i32(1)


def _skip_fort_base_data(r: codec.FastBufReader) -> dict:
    build_entry = r.i32()
    start_time = r.i32()
    duration_time = r.i32()
    cell_cnt = r.i16()
    cells = []
    for _ in range(cell_cnt):
        cells.append({
            'entry': r.i32(),
            'index': r.i32(),
            'cell_type': r.i32(),
            'user_id': r.i64(),
            'start_time': r.i32(),
            'duration_times': r.i32(),
            'scheme_entry': r.i32(),
            'head_frame_entry': r.i32(),
            'lock_type': r.i32(),
            'furture_cell_level': r.i32(),
        })
    buf_id = r.i32()
    buf_start = r.i32()
    return {
        'build_entry': build_entry,
        'start_time': start_time,
        'duration_time': duration_time,
        'cells': cells,
        'buffer_id': buf_id,
        'buffer_starttime': buf_start,
    }


def _read_money_info(r: codec.FastBufReader) -> dict:
    return {
        'gold': r.i64(),
        'ore': r.i32(),
        'wood': r.i32(),
        'enery_core': r.i32(),
        'relic_chip': r.i32(),
    }


class HomeSystemTest(unittest.TestCase):
    def setUp(self):
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        battle_data.PROGRESS_STATE.pop('home', None)
        battle_data.PROGRESS_STATE['gold'] = 5000000
        battle_data.PROGRESS_STATE['stone'] = 1000
        battle_data.PROGRESS_STATE['items'] = {'786': 5, '949': 4}
        battle_data.PROGRESS_STATE['cards'] = {
            '1001': {'level': 7, 'curExp': 90},
            '1002': {'level': 7, 'curExp': 90},
            '1003': {'level': 7, 'curExp': 90},
        }

    def tearDown(self):
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_ensure_home_state_and_user_resources(self):
        """旧存档无 home 字段时应自动初始化，并输出 4 个家园资源字段。"""
        res = home_data.get_user_home_resources()
        self.assertEqual(res, {'ore': 20000, 'wood': 20000, 'energy_core': 10000, 'relic_chip': 5000})
        self.assertIn('home', battle_data.PROGRESS_STATE)
        self.assertEqual(len(battle_data.PROGRESS_STATE['home']['buildings']), 6)

    def test_fort_simple_list_and_build_init(self):
        """2358 C2S_FortSimpleList 与 2360 C2S_FortBuildInit 应返回 6 个建筑与矿洞工作位。"""
        with mock.patch.object(battle_data, 'save_progress'):
            resp = home_data.handle_home_packet(2358, _session_writer().getvalue())
            frame = codec.parse_frame(resp)
            self.assertEqual(frame.opcode, 2359)
            r = codec.FastBufReader(frame.payload)
            self.assertEqual(r.i32(), 0)  # result
            cnt = r.i16()
            self.assertEqual(cnt, 6)
            simples = []
            for _ in range(cnt):
                simples.append({
                    'type': r.i32(),
                    'level': r.i32(),
                    'state': r.i32(),
                    'endtime': r.i32(),
                    'data': _skip_fort_base_data(r),
                })
            b_pick = r.bool()
            money = _read_money_info(r)
            self.assertFalse(b_pick)
            self.assertEqual(money['ore'], 20000)
            self.assertEqual(simples[0]['level'], 1)
            self.assertEqual(simples[1]['level'], 1)
            self.assertGreaterEqual(len(simples[1]['data']['cells']), 2)

            # 2360 C2S_FortBuildInit(type=1 矿洞)
            req_init = _session_writer().i32(home_data.FORT_ORE).getvalue()
            resp_init = home_data.handle_home_packet(2360, req_init)
            f_init = codec.parse_frame(resp_init)
            self.assertEqual(f_init.opcode, 2361)
            ri = codec.FastBufReader(f_init.payload)
            self.assertEqual(ri.i32(), 0)
            self.assertEqual(ri.i32(), home_data.FORT_ORE)
            bdata = _skip_fort_base_data(ri)
            self.assertGreaterEqual(len(bdata['cells']), 2)

    def test_fort_level_up_and_clear_cd(self):
        """大厅升级与秒 CD 应扣减资源并提升等级；矿洞升 2 级受大厅 2 级前置约束。"""
        with mock.patch.object(battle_data, 'save_progress'):
            # 大厅 1 级时，矿洞不能升 2 级
            req_ore_lvup = _session_writer().i32(home_data.FORT_ORE).getvalue()
            r_fail = codec.FastBufReader(codec.parse_frame(home_data.handle_home_packet(2376, req_ore_lvup)).payload)
            self.assertEqual(r_fail.i32(), 1)

            # 升级大厅 (1 -> 2)
            req_hall_lvup = _session_writer().i32(home_data.FORT_HALL).getvalue()
            resp_up = home_data.handle_home_packet(2376, req_hall_lvup)
            f_up = codec.parse_frame(resp_up)
            self.assertEqual(f_up.opcode, 2377)
            ru = codec.FastBufReader(f_up.payload)
            self.assertEqual(ru.i32(), 0)
            self.assertEqual(ru.i32(), home_data.FORT_HALL)
            _skip_fort_base_data(ru)
            money = _read_money_info(ru)
            self.assertEqual(money['ore'], 10000)

            # 秒 CD 完成大厅 2 级
            req_cd = _session_writer().i32(home_data.FORT_HALL).getvalue()
            resp_cd = home_data.handle_home_packet(2384, req_cd)
            f_cd = codec.parse_frame(resp_cd)
            self.assertEqual(f_cd.opcode, 2385)
            rc = codec.FastBufReader(f_cd.payload)
            self.assertEqual(rc.i32(), 0)
            self.assertEqual(rc.i32(), home_data.FORT_HALL)
            _skip_fort_base_data(rc)
            stone_left = rc.i32()
            cost_stone = rc.i32()
            self.assertGreater(cost_stone, 0)
            self.assertEqual(stone_left, 1000 - cost_stone)
            self.assertEqual(battle_data.PROGRESS_STATE['home']['buildings']['0']['level'], 2)

    def test_hand_up_profit_and_end_hand_up(self):
        """挂机派遣、一键派遣、收益预览及结算应正确产出资源并重置槽位。"""
        with mock.patch.object(battle_data, 'save_progress'):
            # C2S_FortGetCard
            r_card = codec.FastBufReader(codec.parse_frame(
                home_data.handle_home_packet(2368, _session_writer().i32(home_data.FORT_ORE).getvalue())
            ).payload)
            self.assertEqual(r_card.i32(), 0)
            self.assertEqual(r_card.i16(), 3)

            # C2S_FortGetFriend
            f_fri = codec.parse_frame(home_data.handle_home_packet(2386, _session_writer().getvalue()))
            self.assertEqual(f_fri.opcode, 2387)
            self.assertEqual(codec.FastBufReader(f_fri.payload).i32(), 0)

            # C2S_FortHandUp: 矿洞槽位 0 派遣卡牌 entry=0, scheme=0
            req_hu = _session_writer().i32(home_data.FORT_ORE).i32(0).i64(-1).i32(0).i32(0).getvalue()
            f_hu = codec.parse_frame(home_data.handle_home_packet(2370, req_hu))
            self.assertEqual(f_hu.opcode, 2371)
            r_hu = codec.FastBufReader(f_hu.payload)
            self.assertEqual(r_hu.i32(), 0)
            self.assertEqual(r_hu.i32(), home_data.FORT_ORE)
            bdata = _skip_fort_base_data(r_hu)
            self.assertEqual(bdata['cells'][0]['entry'], 0)

            # C2S_FortProfitInfo
            req_pf = _session_writer().i32(home_data.FORT_ORE).i32(-1).getvalue()
            r_pf = codec.FastBufReader(codec.parse_frame(home_data.handle_home_packet(2418, req_pf)).payload)
            self.assertEqual(r_pf.i32(), 0)
            self.assertEqual(r_pf.i32(), home_data.FORT_ORE)
            self.assertEqual(r_pf.i32(), -1)
            self.assertGreater(r_pf.i16(), 0)

            # C2S_FortEndHandUp
            before_ore = battle_data.PROGRESS_STATE['home']['ore']
            req_end = _session_writer().i32(home_data.FORT_ORE).i32(0).getvalue()
            f_end = codec.parse_frame(home_data.handle_home_packet(2404, req_end))
            self.assertEqual(f_end.opcode, 2405)
            self.assertGreater(battle_data.PROGRESS_STATE['home']['ore'], before_ore)

            # C2S_FortQuickHandUp + C2S_FortQuickEndHandUp
            f_qh = codec.parse_frame(home_data.handle_home_packet(2372, _session_writer().i32(home_data.FORT_WOOD).getvalue()))
            self.assertEqual(f_qh.opcode, 2373)
            before_wood = battle_data.PROGRESS_STATE['home']['wood']
            f_qe = codec.parse_frame(home_data.handle_home_packet(2374, _session_writer().i32(home_data.FORT_WOOD).getvalue()))
            self.assertEqual(f_qe.opcode, 2375)
            self.assertGreater(battle_data.PROGRESS_STATE['home']['wood'], before_wood)

    def test_refinery_holy_and_forging(self):
        """炼金熔炼、圣物圣印解锁、铁匠铺锻造全流程验证。"""
        with mock.patch.object(battle_data, 'save_progress'):
            # 装备熔炼 (949 * 2)
            req_eq = _session_writer().i16(1).i32(949).i32(2).i32(2).getvalue()
            f_eq = codec.parse_frame(home_data.handle_home_packet(2390, req_eq))
            self.assertEqual(f_eq.opcode, 2391)
            re_r = codec.FastBufReader(f_eq.payload)
            self.assertEqual(re_r.i32(), 0)
            self.assertEqual(re_r.i32(), 400)  # ore
            self.assertEqual(battle_data.PROGRESS_STATE['items']['949'], 2)

            # 宝石熔炼 (786 * 2)
            req_gem = _session_writer().i16(1).i32(786).i32(2).i32(3).getvalue()
            f_gem = codec.parse_frame(home_data.handle_home_packet(2388, req_gem))
            self.assertEqual(f_gem.opcode, 2389)
            self.assertEqual(codec.FastBufReader(f_gem.payload).i32(), 0)

            # 圣物列表 + 圣印解锁 + 获取全部已解锁圣印
            f_hi = codec.parse_frame(home_data.handle_home_packet(2402, _session_writer().getvalue()))
            self.assertEqual(f_hi.opcode, 2403)
            f_h = codec.parse_frame(home_data.handle_home_packet(2400, _session_writer().i32(0).getvalue()))
            self.assertEqual(f_h.opcode, 2401)
            f_uh = codec.parse_frame(home_data.handle_home_packet(2392, _session_writer().i32(0).i32(0).getvalue()))
            self.assertEqual(f_uh.opcode, 2393)
            self.assertEqual(codec.FastBufReader(f_uh.payload).i32(), 0)
            f_all = codec.parse_frame(home_data.handle_home_packet(2416, _session_writer().getvalue()))
            self.assertEqual(f_all.opcode, 2417)
            ra = codec.FastBufReader(f_all.payload)
            self.assertEqual(ra.i32(), 0)
            self.assertEqual(ra.i16(), 1)
            self.assertEqual(ra.i16(), 0)

            # 铁匠铺锻造详情 -> 开始锻造 -> 清 CD -> 领取
            f_fd = codec.parse_frame(home_data.handle_home_packet(4102, _session_writer().getvalue()))
            self.assertEqual(f_fd.opcode, 4103)
            f_fi = codec.parse_frame(home_data.handle_home_packet(4104, _session_writer().i32(5001).getvalue()))
            self.assertEqual(f_fi.opcode, 4105)
            self.assertEqual(codec.FastBufReader(f_fi.payload).i32(), 0)
            f_fc = codec.parse_frame(home_data.handle_home_packet(4118, _session_writer().i32(5001).getvalue()))
            self.assertEqual(f_fc.opcode, 4119)
            f_fp = codec.parse_frame(home_data.handle_home_packet(4100, _session_writer().i32(5001).getvalue()))
            self.assertEqual(f_fp.opcode, 4101)
            self.assertEqual(battle_data.PROGRESS_STATE['items'].get('5001'), 1)

            # 取消锻造
            f_fx = codec.parse_frame(home_data.handle_home_packet(4098, _session_writer().i32(5002).getvalue()))
            self.assertEqual(f_fx.opcode, 4099)
            self.assertEqual(battle_data.PROGRESS_STATE['home']['forge']['id'], -1)


if __name__ == '__main__':
    unittest.main()
