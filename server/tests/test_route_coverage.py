import ast
import glob
import os
import re
import sys
import unittest

SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import formation_data
import guild_data
import home_data
import left_gift_data
import misc_play_data
import nurture_data
import opcodes
import pve_extra_data
import pvp_data
import quest_data
import shop_data
import social_data
import tower_beach_data
import user_profile_data


MODULE_HANDLERS = [
    left_gift_data.handle_left_gift_packet,
    home_data.handle_home_packet,
    user_profile_data.handle_user_profile_packet,
    quest_data.handle_quest_opcode,
    social_data.handle_social_opcode,
    guild_data.handle_guild_opcode,
    formation_data.handle_formation_opcode,
    nurture_data.handle_nurture_opcode,
    pve_extra_data.handle_pve_extra_opcode,
    tower_beach_data.handle_tower_beach_opcode,
    pvp_data.handle_pvp_opcode,
    misc_play_data.handle_misc_play_opcode,
    shop_data.handle_shop_opcode,
]


class RouteCoverageTest(unittest.TestCase):
    def test_no_dangling_build_s2c_or_handle_functions(self):
        """确保 server/*_data.py 中所有 build_s2c_* 与 handle_* 函数均被 stub_server 或同模块引用。"""
        all_srcs = {}
        for path in sorted(glob.glob(os.path.join(SERVER_DIR, '*.py'))):
            with open(path, 'r', encoding='utf-8') as f:
                all_srcs[path] = f.read()

        dangling = []
        for path in sorted(glob.glob(os.path.join(SERVER_DIR, '*_data.py'))):
            src = all_srcs[path]
            other_src = '\n'.join(s for p, s in all_srcs.items() if p != path)
            tree = ast.parse(src, filename=path)
            for node in tree.body:
                if not isinstance(node, ast.FunctionDef):
                    continue
                if not node.name.startswith(('build_s2c_', 'handle_')):
                    continue
                in_other = bool(re.search(r'\b' + re.escape(node.name) + r'\b', other_src))
                self_refs = len(re.findall(r'\b' + re.escape(node.name) + r'\b', src))
                if not in_other and self_refs <= 1:
                    dangling.append(f'{os.path.basename(path)}:{node.lineno} {node.name}')

        self.assertEqual(dangling, [], f'发现悬空处理器: {dangling}')

    def test_critical_shop_and_list_opcodes_routed(self):
        """确保已实现的核心商店/列表类 C2S opcode 不会意外掉回 [AUTO] 空回包。"""
        with open(os.path.join(SERVER_DIR, 'stub_server.py'), 'r', encoding='utf-8') as f:
            stub_src = f.read()

        critical_c2s = [
            'C2S_GETGOBLINSHOPINFO',     # 1351 杂货铺 (Bug 4)
            'C2S_GOBLINSHOPBUY',         # 1353
            'C2S_GOBLINSHOPREFRESH',     # 1361
            'C2S_GETCOURAGESHOPINFO',    # 307  勇气商店
            'C2S_COURAGESHOPBUY',        # 309
            'C2S_COURAGESHOPREFRESH',    # 789
            'C2S_GETSECRETSHOPINFO',     # 1363 神秘商店
            'C2S_SECRETSHOPBUY',         # 1365
            'C2S_SECRETSHOPREFRESH',     # 1367
            'C2S_GETGUILDDUPINFO',       # 1573 公会副本（去遮蔽后走 guild_data）
            'C2S_GETARENALADDERSHOPINFO',# 1289 竞技场商店
            'C2S_GETLOLARENASHOPINFO',   # 1840 巅峰竞技场商店
            'C2S_GETCROSSARENASHOPINFO', # 2118 跨服竞技场商店
            'C2S_GETCHAMSHIPSHOPINFO',   # 4390 冠军赛商店
            'C2S_GETCAMPWARSHOPINFO',    # 5207 阵营战商店
            'C2S_OUTLANDSHOPINFO',       # 1379 外域商店
            'C2S_GUILDCOINSHOPINFO',     # 21   公会币商店
            'C2S_GETCURRENCYSHOPINFO',   # 2130 币种商店
            'C2S_REQWARORDERSHOPINFO',   # 4916 战令商店
            'C2S_VIPSHOPDATAREP',        # 4150 VIP 商店
            'C2S_VIPSHOPBUY',            # 4152 VIP 商店购买
            'C2S_GETMAILLIST',           # 113  邮件列表
            'C2S_GETFRIENDLIST',         # 19   好友列表
            'C2S_GETFRIENDREQLIST',      # 39   好友申请列表
            'C2S_GUILDLISTREQ',          # 871  公会列表
            'C2S_GUILDDATAREQ',          # 821  公会详情
            'C2S_RANKLISTINFO',          # 1656 排行榜
            'C2S_GETBATTLEFORMATION',    # 89   阵容
            'C2S_GETDAILYQUEST',         # 1159 每日任务
            'C2S_GETQUESTLIST',          # 135  主线/支线任务
            'C2S_GETACHIEVEMENTINFO',    # 265  成就
        ]
        name_to_id = {v: k for k, v in opcodes.OPCODE_NAMES.items()}
        unrouted = []
        for name in critical_c2s:
            op = name_to_id[name]
            in_stub = bool(
                re.search(r'\b' + re.escape(name) + r'\b', stub_src)
                or re.search(r'\bOP_' + re.escape(name) + r'\b', stub_src)
                or re.search(r'frame\.opcode\s*==\s*' + str(op) + r'\b', stub_src)
            )
            if in_stub:
                continue
            handled = False
            for hfn in MODULE_HANDLERS:
                try:
                    if hfn(op, b'') is not None:
                        handled = True
                        break
                except Exception:
                    # 解包空 payload 抛异常说明该模块已经认领了该 opcode
                    handled = True
                    break
            if not handled:
                unrouted.append(f'{name}({op})')

        self.assertEqual(unrouted, [], f'以下核心入口未接路由，将落入 [AUTO]: {unrouted}')

    def test_no_legacy_stub_shadowing_in_stub_server(self):
        """确保 stub_server.py 不再使用旧空列表桩遮蔽公会副本和勇气商店。"""
        with open(os.path.join(SERVER_DIR, 'stub_server.py'), 'r', encoding='utf-8') as f:
            stub_src = f.read()
        self.assertNotIn('encode_s2c_get_guild_dup_info', stub_src)
        self.assertNotIn('encode_s2c_get_courage_shop_info', stub_src)


if __name__ == '__main__':
    unittest.main()
