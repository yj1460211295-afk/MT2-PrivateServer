"""排行榜模块：支持主城全榜、爬塔榜、无尽塔、极地Boss及膜拜、竞技场总览、阵营战排行。"""
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

# EN_RankListType 枚举（il2cpp/dump.cs:435465）
EN_RANKLIST_LEVEL = 0
EN_RANKLIST_TOP_FIVE_CARD = 1
EN_RANKLIST_ALL_CARD = 2
EN_RANKLIST_TOWER = 3
EN_RANKLIST_AREAN = 4
EN_RANKLIST_LOL = 5
EN_RANKLIST_GUILD_POWER_USER = 6
EN_RANKLIST_GUILD_RESOURCE = 7
EN_RANKLIST_GUILD_WIN_TIMES = 8
EN_RANKLIST_GUILD_ACTIVE = 9
EN_RANKLIST_ESCORT = 10
EN_RANKLIST_INTERCEPT = 11

DEFAULT_USER_ID = 10001
DEFAULT_PLAYER_NAME = 'mt2crack1'
DEFAULT_GUILD_NAME = 'MT2开荒团'

# 预设榜上玩家模板（确保使用真实存在的卡牌 entry，并呈现合理梯度）
_NPC_PROFILES: List[Dict[str, Any]] = [
    {
        'userId': 20001, 'name': '哀木涕本尊', 'headEntry': 0, 'head_frame_entry': 3,
        'level': 60, 'guildname': '菊爆大队', 'five_power': 68500, 'all_power': 142000,
        'tower_num': 95, 'wins_num': 320, 'hurt_count': 9850000, 'score': 4800,
        'cards': [(0, 60, 4, 5, 2), (1, 60, 4, 5, 2), (3, 60, 4, 4, 1), (6, 60, 4, 4, 1), (2, 58, 4, 4, 1)],
    },
    {
        'userId': 20002, 'name': '傻馒闪电链', 'headEntry': 1, 'head_frame_entry': 2,
        'level': 58, 'guildname': '菊爆大队', 'five_power': 64200, 'all_power': 131500,
        'tower_num': 90, 'wins_num': 295, 'hurt_count': 8720000, 'score': 4550,
        'cards': [(1, 58, 4, 5, 2), (0, 58, 4, 4, 1), (6, 58, 4, 4, 1), (4, 57, 3, 4, 1), (5, 56, 3, 4, 0)],
    },
    {
        'userId': 20003, 'name': '劣人精准射', 'headEntry': 3, 'head_frame_entry': 2,
        'level': 55, 'guildname': '迪奥布斯', 'five_power': 59800, 'all_power': 118400,
        'tower_num': 84, 'wins_num': 260, 'hurt_count': 7640000, 'score': 4200,
        'cards': [(3, 55, 4, 4, 1), (0, 55, 4, 4, 1), (6, 54, 3, 4, 1), (1, 54, 3, 3, 0), (7, 53, 3, 3, 0)],
    },
    {
        'userId': 20004, 'name': '沐丝小天使', 'headEntry': 6, 'head_frame_entry': 1,
        'level': 52, 'guildname': '银色黎明', 'five_power': 53400, 'all_power': 104200,
        'tower_num': 78, 'wins_num': 235, 'hurt_count': 6510000, 'score': 3900,
        'cards': [(6, 52, 4, 4, 1), (0, 52, 3, 4, 0), (1, 51, 3, 3, 0), (3, 50, 3, 3, 0), (2, 50, 3, 3, 0)],
    },
    {
        'userId': 20005, 'name': '大小姐驾到', 'headEntry': 2, 'head_frame_entry': 1,
        'level': 49, 'guildname': '银色黎明', 'five_power': 47800, 'all_power': 92000,
        'tower_num': 70, 'wins_num': 210, 'hurt_count': 5420000, 'score': 3600,
        'cards': [(2, 49, 3, 4, 0), (0, 49, 3, 3, 0), (1, 48, 3, 3, 0), (6, 48, 3, 3, 0), (3, 47, 3, 3, 0)],
    },
    {
        'userId': 20006, 'name': '方砖叔奥爆', 'headEntry': 4, 'head_frame_entry': 1,
        'level': 45, 'guildname': '肯瑞托', 'five_power': 42100, 'all_power': 81000,
        'tower_num': 62, 'wins_num': 185, 'hurt_count': 4350000, 'score': 3300,
        'cards': [(4, 45, 3, 3, 0), (0, 45, 3, 3, 0), (1, 44, 3, 3, 0), (3, 44, 2, 3, 0), (6, 43, 2, 2, 0)],
    },
    {
        'userId': 20007, 'name': '暗夜男冲锋', 'headEntry': 5, 'head_frame_entry': 0,
        'level': 40, 'guildname': '迪奥布斯', 'five_power': 36500, 'all_power': 69500,
        'tower_num': 54, 'wins_num': 150, 'hurt_count': 3480000, 'score': 2950,
        'cards': [(5, 40, 3, 3, 0), (0, 40, 2, 3, 0), (1, 39, 2, 2, 0), (3, 38, 2, 2, 0), (6, 38, 2, 2, 0)],
    },
    {
        'userId': 20008, 'name': '呆贼潜行中', 'headEntry': 7, 'head_frame_entry': 0,
        'level': 35, 'guildname': '军情七处', 'five_power': 29800, 'all_power': 56000,
        'tower_num': 45, 'wins_num': 120, 'hurt_count': 2650000, 'score': 2600,
        'cards': [(7, 35, 2, 3, 0), (0, 35, 2, 2, 0), (1, 34, 2, 2, 0), (3, 34, 2, 2, 0), (6, 33, 2, 2, 0)],
    },
    {
        'userId': 20009, 'name': '神棍德变熊', 'headEntry': 0, 'head_frame_entry': 0,
        'level': 28, 'guildname': '塞纳里奥', 'five_power': 21400, 'all_power': 39200,
        'tower_num': 32, 'wins_num': 88, 'hurt_count': 1720000, 'score': 2200,
        'cards': [(0, 28, 2, 2, 0), (1, 28, 2, 2, 0), (3, 27, 2, 2, 0), (6, 27, 2, 1, 0)],
    },
    {
        'userId': 20010, 'name': '牛头人新手', 'headEntry': 1, 'head_frame_entry': 0,
        'level': 18, 'guildname': '雷霆崖', 'five_power': 12600, 'all_power': 22400,
        'tower_num': 18, 'wins_num': 42, 'hurt_count': 860000, 'score': 1650,
        'cards': [(0, 18, 1, 2, 0), (1, 18, 1, 1, 0), (3, 17, 1, 1, 0), (6, 17, 1, 1, 0)],
    },
    {
        'userId': 20011, 'name': '部落小战士', 'headEntry': 3, 'head_frame_entry': 0,
        'level': 10, 'guildname': '奥格瑞玛', 'five_power': 6400, 'all_power': 10800,
        'tower_num': 8, 'wins_num': 15, 'hurt_count': 320000, 'score': 1200,
        'cards': [(0, 10, 1, 1, 0), (1, 10, 1, 1, 0), (3, 10, 1, 1, 0), (6, 10, 1, 1, 0)],
    },
    {
        'userId': 20012, 'name': '艾泽拉斯旅人', 'headEntry': 6, 'head_frame_entry': 0,
        'level': 5, 'guildname': '暴风城', 'five_power': 2800, 'all_power': 4200,
        'tower_num': 3, 'wins_num': 4, 'hurt_count': 95000, 'score': 1000,
        'cards': [(0, 5, 1, 1, 0), (1, 5, 1, 1, 0), (3, 5, 1, 1, 0), (6, 5, 1, 1, 0)],
    },
]


def _make_card_brief(entry: int, level: int, quality: int, star_lv: int, arousal: int = 0) -> Dict[str, Any]:
    return {
        'entry': int(entry),
        'level': int(level),
        'quality': int(quality),
        'starLv': int(star_lv),
        'arousalStarLv': int(arousal),
        'reserve': 0,
    }


def _calc_card_power(level: int, quality: int, star_lv: int, arousal: int = 0) -> int:
    return 220 + level * 140 + quality * 180 + star_lv * 260 + arousal * 350


def _decode_session_userid(payload: bytes, default_userid: int = DEFAULT_USER_ID) -> int:
    if len(payload) >= 8:
        r = codec.FastBufReader(payload)
        uid = r.i64()
        if uid > 0:
            return uid
    return default_userid


def build_self_rank_info(userid: int = DEFAULT_USER_ID) -> Dict[str, Any]:
    """从 PROGRESS_STATE 实时构造当前玩家的排行榜条目。"""
    st = battle_data.PROGRESS_STATE
    lv = int(st.get('level', 1))
    cards_state = st.get('cards', {})
    card_items: List[Tuple[int, Dict[str, Any]]] = []
    for cid_str, cstate in cards_state.items():
        cid = int(cid_str)
        spec = battle_data._get_card_spec(cid)
        c_lv = int(cstate.get('level', 1))
        c_qual = int(cstate.get('quality', 1))
        c_star = int(cstate.get('starLv', 1))
        c_arousal = int(cstate.get('arousalStarLv', 0))
        power = _calc_card_power(c_lv, c_qual, c_star, c_arousal)
        card_items.append((power, _make_card_brief(spec['entry'], c_lv, c_qual, c_star, c_arousal)))

    card_items.sort(key=lambda x: x[0], reverse=True)
    all_power = sum(p for p, _ in card_items) if card_items else (1000 + (lv - 1) * 200)
    five_power = sum(p for p, _ in card_items[:5]) if card_items else all_power
    top_cards = [c for _, c in card_items[:5]]
    head_entry = int(st.get('headEntry', top_cards[0]['entry'] if top_cards else 1))
    normal_progress = int(st.get('normalProgress', 0))
    tower_num = int(st.get('towerNum', max(1, normal_progress)))
    wins_num = int(st.get('arenaWins', len(st.get('passed', {}))))

    return {
        'userId': int(userid or DEFAULT_USER_ID),
        'name': str(st.get('name', DEFAULT_PLAYER_NAME)),
        'headEntry': head_entry,
        'level': lv,
        'guildname': str(st.get('guildName', DEFAULT_GUILD_NAME)),
        'cardinfo': top_cards,
        'five_power': int(five_power),
        'all_power': int(all_power),
        'order': 0,
        'tower_num': int(tower_num),
        'head_frame_entry': int(st.get('headFrameEntry', 0)),
        'wins_num': int(wins_num),
    }


def _npc_to_rank_info(prof: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'userId': prof['userId'],
        'name': prof['name'],
        'headEntry': prof['headEntry'],
        'level': prof['level'],
        'guildname': prof['guildname'],
        'cardinfo': [_make_card_brief(*c) for c in prof['cards'][:5]],
        'five_power': prof['five_power'],
        'all_power': prof['all_power'],
        'order': 0,
        'tower_num': prof['tower_num'],
        'head_frame_entry': prof['head_frame_entry'],
        'wins_num': prof['wins_num'],
    }


def _sort_key_for_rank_type(rank_type: int):
    if rank_type in (EN_RANKLIST_LEVEL, EN_RANKLIST_GUILD_ACTIVE):
        return lambda x: (x['level'], x['five_power'], -x['userId'])
    if rank_type in (EN_RANKLIST_ALL_CARD, EN_RANKLIST_GUILD_RESOURCE):
        return lambda x: (x['all_power'], x['five_power'], -x['userId'])
    if rank_type == EN_RANKLIST_TOWER:
        return lambda x: (x['tower_num'], x['five_power'], -x['userId'])
    if rank_type in (
        EN_RANKLIST_AREAN, EN_RANKLIST_LOL, EN_RANKLIST_GUILD_WIN_TIMES,
        EN_RANKLIST_ESCORT, EN_RANKLIST_INTERCEPT,
    ):
        return lambda x: (x['wins_num'], x['five_power'], -x['userId'])
    return lambda x: (x['five_power'], x['level'], -x['userId'])


def get_ranked_player_list(rank_type: int, userid: int = DEFAULT_USER_ID) -> Tuple[List[Dict[str, Any]], int, Dict[str, Any]]:
    """生成指定榜单的完整排序列表，并返回 (playerinfo, my_order, myinfo)。"""
    self_info = build_self_rank_info(userid=userid)
    entries = [_npc_to_rank_info(p) for p in _NPC_PROFILES]
    entries.append(self_info)
    entries.sort(key=_sort_key_for_rank_type(rank_type), reverse=True)

    my_order = len(entries)
    for idx, item in enumerate(entries, start=1):
        item['order'] = idx
        if item['userId'] == self_info['userId']:
            my_order = idx
            self_info = item

    return entries, my_order, dict(self_info)


def paginate_entries(entries: List[Dict[str, Any]], page: int = 0, page_size: int = 50) -> List[Dict[str, Any]]:
    """按页切片榜单条目（供内部或分页扩展调用）。"""
    if page < 0 or page_size <= 0:
        return []
    start = page * page_size
    return entries[start:start + page_size]


def build_s2c_rank_list_info(payload: bytes) -> bytes:
    """处理 C2S_RankListInfo (1656) -> S2C_RankListInfo (1657)。"""
    r = codec.FastBufReader(payload)
    userid = r.i64() if len(payload) >= 8 else DEFAULT_USER_ID
    if len(payload) >= 20:
        r.i32()  # key
        r.i32()  # protocolKey
        rank_type = r.i32()
    else:
        rank_type = EN_RANKLIST_TOP_FIVE_CARD

    entries, my_order, my_info = get_ranked_player_list(rank_type, userid=userid or DEFAULT_USER_ID)
    resp_payload = fastbuf_auto.encode_class('S2C_RankListInfo', {
        'result': 0,
        'type': rank_type,
        'playerinfo': entries,
        'my_order': my_order,
        'myinfo': my_info,
    })
    return codec.Frame(opcode=1657, payload=resp_payload).pack()


def build_s2c_cross_void_tower_rank(payload: bytes) -> bytes:
    """处理 C2S_RankListInfo_Cross_VoidTower (2064) -> S2C_RankListInfo_Cross_VoidTower (2065)。"""
    userid = _decode_session_userid(payload)
    entries, my_order, my_info = get_ranked_player_list(EN_RANKLIST_TOWER, userid=userid)
    resp_payload = fastbuf_auto.encode_class('S2C_RankListInfo_Cross_VoidTower', {
        'result': 0,
        'playerinfo': entries,
        'my_order': my_order,
        'myinfo': my_info,
    })
    return codec.Frame(opcode=2065, payload=resp_payload).pack()


def build_s2c_cross_void_tower_beyond(payload: bytes) -> bytes:
    """处理 C2S_RankListInfo_Cross_VoidTower_Beyond (2066) -> S2C_RankListInfo_Cross_VoidTower_Beyond (2067)。"""
    userid = _decode_session_userid(payload)
    entries, my_order, my_info = get_ranked_player_list(EN_RANKLIST_TOWER, userid=userid)
    target = entries[max(0, my_order - 2)] if my_order > 1 else entries[0]
    resp_payload = fastbuf_auto.encode_class('S2C_RankListInfo_Cross_VoidTower_Beyond', {
        'result': 0,
        'tower_nums': int(my_info['tower_num']),
        'target_info': target,
    })
    return codec.Frame(opcode=2067, payload=resp_payload).pack()


def build_s2c_endless_history_rank_list(payload: bytes) -> bytes:
    """处理 C2S_GetEndlessHistoryRankList (4646) -> S2C_GetEndlessHistoryRankList (4647)。"""
    userid = _decode_session_userid(payload)
    entries, my_order, my_info = get_ranked_player_list(EN_RANKLIST_TOWER, userid=userid)

    def _to_endless_user(item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            'rank': item['order'],
            'userId': item['userId'],
            'floor': int(item['tower_num']),
            'name': item['name'],
            'headEntry': int(item['headEntry']),
            'headFrameEntry': int(item['head_frame_entry']),
            'level': int(item['level']),
            'guildname': item['guildname'],
        }

    endless_list = [_to_endless_user(e) for e in entries]
    self_endless = _to_endless_user(my_info)
    resp_payload = fastbuf_auto.encode_class('S2C_GetEndlessHistoryRankList', {
        'result': 0,
        'historyRankList': endless_list,
        'dailyRankList': endless_list,
        'selfInfo': self_endless,
        'dailyRank': my_order,
    })
    return codec.Frame(opcode=4647, payload=resp_payload).pack()


def build_s2c_get_arena_all_rank(payload: bytes) -> bytes:
    """处理 C2S_GetArenaAllRank (1814) -> S2C_GetArenaAllRank (1815)。"""
    userid = _decode_session_userid(payload)
    _, arena_order, _ = get_ranked_player_list(EN_RANKLIST_AREAN, userid=userid)
    _, lol_order, _ = get_ranked_player_list(EN_RANKLIST_LOL, userid=userid)
    resp_payload = fastbuf_auto.encode_class('S2C_GetArenaAllRank', {
        'result': 0,
        'arenaladderank': arena_order,
        'lolarenarank': lol_order,
    })
    return codec.Frame(opcode=1815, payload=resp_payload).pack()


def _build_pole_boss_entries(userid: int) -> Tuple[List[Dict[str, Any]], int, int]:
    st = battle_data.PROGRESS_STATE
    worship_counts: Dict[str, int] = st.get('poleBossWorshipCounts', {})
    self_info = build_self_rank_info(userid=userid)
    self_hurt = int(st.get('poleBossHurt', max(100000, self_info['five_power'] * 40)))

    raw_rows: List[Dict[str, Any]] = []
    for p in _NPC_PROFILES:
        uid_str = str(p['userId'])
        raw_rows.append({
            'targetId': p['userId'],
            'team_power': p['five_power'],
            'level': p['level'],
            'head_entry': p['headEntry'],
            'head_frame_entry': p['head_frame_entry'],
            'win_count': p['wins_num'],
            'name': p['name'],
            'guild_name': p['guildname'],
            'worship_count': 10 + int(worship_counts.get(uid_str, 0)),
            'hurt_count': p['hurt_count'],
            'max_hurt': int(p['hurt_count'] * 0.45),
            'max_hurt_index': 0,
            'worship_other_max': [],
            'allCardList': [{
                'hurt_count': p['hurt_count'],
                'cardList': [
                    {'entry': c[0], 'level': c[1], 'quality': c[2], 'starLv': c[3], 'arousalstarLv': c[4]}
                    for c in p['cards'][:5]
                ],
            }],
        })

    raw_rows.append({
        'targetId': self_info['userId'],
        'team_power': self_info['five_power'],
        'level': self_info['level'],
        'head_entry': self_info['headEntry'],
        'head_frame_entry': self_info['head_frame_entry'],
        'win_count': self_info['wins_num'],
        'name': self_info['name'],
        'guild_name': self_info['guildname'],
        'worship_count': int(worship_counts.get(str(self_info['userId']), 0)),
        'hurt_count': self_hurt,
        'max_hurt': int(self_hurt * 0.45),
        'max_hurt_index': 0,
        'worship_other_max': [],
        'allCardList': [{
            'hurt_count': self_hurt,
            'cardList': [
                {
                    'entry': c['entry'],
                    'level': c['level'],
                    'quality': c['quality'],
                    'starLv': c['starLv'],
                    'arousalstarLv': c['arousalStarLv'],
                }
                for c in self_info['cardinfo']
            ],
        }],
    })
    raw_rows.sort(key=lambda x: (x['hurt_count'], x['team_power'], -x['targetId']), reverse=True)

    self_order = len(raw_rows)
    for idx, row in enumerate(raw_rows, start=1):
        row['order'] = idx
        if row['targetId'] == self_info['userId']:
            self_order = idx
    return raw_rows, self_order, self_hurt


def build_s2c_pole_boss_rank_list(payload: bytes) -> bytes:
    """处理 C2S_PoleBossRankList (4178) -> S2C_PoleBossRankList (4179)。"""
    userid = _decode_session_userid(payload)
    rows, self_order, self_hurt = _build_pole_boss_entries(userid)
    resp_payload = fastbuf_auto.encode_class('S2C_PoleBossRankList', {
        'result': 0,
        'poleBossRankList': rows,
        'nSelfOrder': self_order,
        'nSelfHurt': self_hurt,
    })
    return codec.Frame(opcode=4179, payload=resp_payload).pack()


def _build_worship_info_entry(row: Dict[str, Any], worshipped_ids: List[int]) -> Dict[str, Any]:
    return {
        'user_id': row['targetId'],
        'order': row['order'],
        'hurt_count': row['hurt_count'],
        'hasWorship': row['targetId'] in worshipped_ids,
        'name': row['name'],
        'guild_name': row['guild_name'],
        'leader_card': {
            'cardInfo': {
                'entry': row['head_entry'],
                'level': row['level'],
                'quality': 4,
                'starLv': 5,
            }
        },
    }


def build_s2c_get_pole_boss_worship_info(payload: bytes) -> bytes:
    """处理 C2S_GetPoleBossWorshipInfo (4182) -> S2C_GetPoleBossWorshipInfo (4183)。"""
    userid = _decode_session_userid(payload)
    rows, self_order, self_hurt = _build_pole_boss_entries(userid)
    worshipped_ids = [int(x) for x in battle_data.PROGRESS_STATE.get('worshippedUsers', [])]
    top_worship = [_build_worship_info_entry(r, worshipped_ids) for r in rows[:3]]
    resp_payload = fastbuf_auto.encode_class('S2C_GetPoleBossWorshipInfo', {
        'result': 0,
        'PolseBossWorshipInfoList': top_worship,
        'selfHurt': self_hurt,
        'bossOpenLeftTime': 3600,
        'nSelfOrder': self_order,
    })
    return codec.Frame(opcode=4183, payload=resp_payload).pack()


def build_s2c_pole_boss_worship(payload: bytes) -> bytes:
    """处理 C2S_PoleBossWorship (4180) -> S2C_PoleBossWorship (4181)。"""
    r = codec.FastBufReader(payload)
    userid = r.i64() if len(payload) >= 8 else DEFAULT_USER_ID
    if len(payload) >= 24:
        r.i32()
        r.i32()
        target_id = r.i64()
    else:
        target_id = _NPC_PROFILES[0]['userId']

    st = battle_data.PROGRESS_STATE
    worshipped: List[int] = [int(x) for x in st.setdefault('worshippedUsers', [])]
    add_phy = 0
    if target_id not in worshipped:
        worshipped.append(target_id)
        st['worshippedUsers'] = worshipped
        counts = st.setdefault('poleBossWorshipCounts', {})
        counts[str(target_id)] = int(counts.get(str(target_id), 0)) + 1
        add_phy = 2
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
        battle_data.save_progress(st)

    rows, _, _ = _build_pole_boss_entries(userid or DEFAULT_USER_ID)
    target_row = next((x for x in rows if x['targetId'] == target_id), rows[0])
    resp_payload = fastbuf_auto.encode_class('S2C_PoleBossWorship', {
        'result': 0,
        'poleBossRanker': _build_worship_info_entry(target_row, worshipped),
        'worshipOtherAward': [],
        'phyForce': int(st.get('phyForce', 120)),
        'addPhyForce': add_phy,
    })
    return codec.Frame(opcode=4181, payload=resp_payload).pack()


def build_s2c_get_camp_war_rank_list(payload: bytes) -> bytes:
    """处理 C2S_GetCampWarRankList (5205) -> S2C_GetCampWarRankList (5206)。"""
    userid = _decode_session_userid(payload)
    self_info = build_self_rank_info(userid=userid)
    st = battle_data.PROGRESS_STATE
    self_score = int(st.get('campWarScore', 1500 + self_info['wins_num'] * 25))

    rows: List[Dict[str, Any]] = []
    for p in _NPC_PROFILES:
        rows.append({
            'user_id': p['userId'],
            'order': 0,
            'score': p['score'],
            'type': 0,
            'power': p['five_power'],
            'level': p['level'],
            'head_entry': p['headEntry'],
            'head_frame': p['head_frame_entry'],
            'server_id': 1,
            'name': p['name'],
            'guild_name': p['guildname'],
            'defender': [{
                'teamPower': p['five_power'],
                'cardInfos': [_make_card_brief(*c) for c in p['cards'][:5]],
            }],
        })

    self_row = {
        'user_id': self_info['userId'],
        'order': 0,
        'score': self_score,
        'type': 0,
        'power': self_info['five_power'],
        'level': self_info['level'],
        'head_entry': self_info['headEntry'],
        'head_frame': self_info['head_frame_entry'],
        'server_id': 1,
        'name': self_info['name'],
        'guild_name': self_info['guildname'],
        'defender': [{
            'teamPower': self_info['five_power'],
            'cardInfos': self_info['cardinfo'],
        }],
    }
    rows.append(self_row)
    rows.sort(key=lambda x: (x['score'], x['power'], -x['user_id']), reverse=True)
    for idx, row in enumerate(rows, start=1):
        row['order'] = idx
        if row['user_id'] == self_info['userId']:
            self_row = row

    resp_payload = fastbuf_auto.encode_class('S2C_GetCampWarRankList', {
        'result': 0,
        'self_rank': self_row,
        'ranks': rows,
    })
    return codec.Frame(opcode=5206, payload=resp_payload).pack()
