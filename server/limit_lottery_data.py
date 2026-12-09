"""酒馆限时抽奖（RecruitLimitTime / lotterycard_limit_config）服务端逻辑模块。

涵盖协议：
- 275/276: C2S_GETLOTTERYCARDINFO / S2C_GETLOTTERYCARDINFO（返回卡池与 limitInfo 开启状态）
- 277/278: C2S_DRAWLOTTERYCARD / S2C_DRAWLOTTERYCARD（lotteryEntry == 999 限时抽奖单抽/十连）
- 4884/4885: C2S_REQLOTTERLIMITREWARD / S2C_REQLOTTERLIMITREWARD（累计积分宝箱领奖）
"""
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = r'D:\MT2\singleplayer\Assets\StreamingAssets\ConfigTables'

LIMIT_LOTTERY_ENTRY_VIRTUAL = 999
DEFAULT_LIMIT_POOL_ENTRY = 2  # 王者降临 (type=2, show_hero=288, call_num=500, call_raward=1979)
OP_RESULT_OK = 0
OP_RESULT_PROG_ERR = 12485  # OpResult_LotteryLimitTime_ProgErr


def _parse_pair(raw: str, default: Tuple[int, int]) -> Tuple[int, int]:
    parts = [p.strip() for p in (raw or '').split('|') if p.strip()]
    if len(parts) >= 2 and parts[0].lstrip('-').isdigit() and parts[1].lstrip('-').isdigit():
        return int(parts[0]), int(parts[1])
    if len(parts) == 1 and parts[0].lstrip('-').isdigit():
        val = int(parts[0])
        return val, val * 10
    return default


def _load_limit_configs() -> Dict[int, Dict[str, Any]]:
    """加载 lotterycard_limit_config.tsv.bytes 限时抽奖配置。"""
    path = os.path.join(_TSV_DIR, 'lotterycard_limit_config.tsv.bytes')
    configs: Dict[int, Dict[str, Any]] = {}
    if not os.path.exists(path):
        return configs
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            cols = line.rstrip('\r\n').split('\t')
            if len(cols) < 12 or not cols[0].isdigit():
                continue
            entry = int(cols[0])
            configs[entry] = {
                'entry': entry,
                'type': int(cols[1]) if cols[1].lstrip('-').isdigit() else 2,
                'limit_star_type': int(cols[2]) if cols[2].lstrip('-').isdigit() else 1,
                'limit_continued_time': int(cols[4]) if cols[4].lstrip('-').isdigit() else 10079,
                'need_stone': _parse_pair(cols[5], (480, 4800)),
                'need_item': _parse_pair(cols[6], (3182, 3183)),
                'drop_id': int(cols[7]) if cols[7].lstrip('-').isdigit() else 1975,
                'call_num': int(cols[8]) if cols[8].lstrip('-').isdigit() else -1,
                'call_raward': int(cols[9]) if cols[9].lstrip('-').isdigit() else -1,
                'show_hero': int(cols[11]) if cols[11].lstrip('-').isdigit() else 288,
            }
    return configs


LIMIT_CONFIGS: Dict[int, Dict[str, Any]] = _load_limit_configs()


def _get_limit_cfg(entry: Optional[int] = None) -> Dict[str, Any]:
    if entry is not None and entry in LIMIT_CONFIGS:
        return LIMIT_CONFIGS[entry]
    if DEFAULT_LIMIT_POOL_ENTRY in LIMIT_CONFIGS:
        return LIMIT_CONFIGS[DEFAULT_LIMIT_POOL_ENTRY]
    if LIMIT_CONFIGS:
        return next(iter(LIMIT_CONFIGS.values()))
    return {
        'entry': DEFAULT_LIMIT_POOL_ENTRY,
        'type': 2,
        'limit_star_type': 1,
        'limit_continued_time': 10079,
        'need_stone': (480, 4800),
        'need_item': (3182, 3183),
        'drop_id': 1975,
        'call_num': 500,
        'call_raward': 1979,
        'show_hero': 288,
    }


def _ensure_limit_state(now: Optional[int] = None) -> Dict[str, Any]:
    """读取并确保 limit_lottery 持久化状态处于有效开启期内。"""
    ts = int(time.time()) if now is None else int(now)
    st = battle_data.PROGRESS_STATE.setdefault('limit_lottery', {})
    changed = False

    entry = int(st.get('entry', DEFAULT_LIMIT_POOL_ENTRY))
    if LIMIT_CONFIGS and entry not in LIMIT_CONFIGS:
        entry = _get_limit_cfg()['entry']
        st['entry'] = entry
        changed = True
    elif 'entry' not in st:
        st['entry'] = entry
        changed = True

    cfg = _get_limit_cfg(entry)
    duration_sec = max(3600, int(cfg.get('limit_continued_time', 10079)) * 60)
    end_time = int(st.get('end_time', 0))
    if end_time <= ts:
        st['end_time'] = ts + duration_sec
        changed = True

    if 'progress' not in st:
        st['progress'] = 0
        changed = True

    if changed:
        battle_data.save_progress(battle_data.PROGRESS_STATE)
    return st


def _owned_hero_entries() -> set:
    cards_state = battle_data.PROGRESS_STATE.setdefault('cards', {})
    return {
        int(v.get('entry', battle_data.STARTER_HEROES[int(k)]['entry'] if int(k) in battle_data.STARTER_HEROES else -1))
        for k, v in cards_state.items()
    }


def _grant_hero_or_shard(eid: int, now: int, owned_entries: set, shard_num: int = 7) -> Tuple[Optional[dict], Optional[dict]]:
    """发放英雄卡；若已拥有则按 card_ex_config (HERO_SHARDS) 转为碎片。"""
    cards_state = battle_data.PROGRESS_STATE.setdefault('cards', {})
    if eid not in owned_entries:
        new_cid = max([int(k) for k in cards_state.keys()] + [1004]) + 1
        cards_state[str(new_cid)] = {'entry': eid, 'level': 1, 'curExp': 0, 'skills': [1, 1, 1, 1]}
        owned_entries.add(eid)
        cdict = battle_data._build_card_dict(new_cid, battle_data.HERO_POOL.get(eid, battle_data.STARTER_HEROES[1001]), now)
        return cdict, None

    shard_id = battle_data.HERO_SHARDS.get(eid, 704)
    battle_data._add_item(shard_id, shard_num)
    return None, {'entry': shard_id, 'num': shard_num, 'diff': 0}


def _roll_drop_scheme(scheme_id: int, fallback_hero: int) -> Tuple[int, int, int]:
    """从 drop_scheme_config 抽取一个掉落项 (dtype, entry, num)。"""
    gids = [g for g in battle_data.DROP_SCHEMES.get(scheme_id, []) if g in battle_data.DROP_GROUPS]
    valid_gids = [
        g for g in gids
        if any(p in battle_data.DROP_POOLS for p in battle_data.DROP_GROUPS[g][1])
    ]
    if valid_gids:
        weights = [battle_data.DROP_GROUPS[g][0] for g in valid_gids]
        chosen_gid = random.choices(valid_gids, weights=weights, k=1)[0]
        pids = [p for p in battle_data.DROP_GROUPS[chosen_gid][1] if p in battle_data.DROP_POOLS]
        if pids:
            dtype, entries, num = battle_data.DROP_POOLS[random.choice(pids)]
            if entries:
                return dtype, random.choice(entries), num
    return 1, fallback_hero, 1


def is_limit_lottery_draw(payload: bytes) -> bool:
    """判断 C2S_DrawLotteryCard 是否为酒馆限时抽奖请求（lotteryEntry == 999）。"""
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    lottery_entry = r.i32()
    return lottery_entry == LIMIT_LOTTERY_ENTRY_VIRTUAL


def build_s2c_get_lottery_card_info() -> bytes:
    """构造 S2C_GetLotteryCardInfo (276)，包含常规/限定卡池与限时抽奖 limitInfo。"""
    st = _ensure_limit_state()
    payload = fastbuf_auto.encode_class('S2C_GetLotteryCardInfo', {
        'result': OP_RESULT_OK,
        'lotteryList': [
            {'entry': 0, 'remain': 0},
            {'entry': 1, 'remain': 0},
            {'entry': 2, 'remain': 0},
            {'entry': 3, 'remain': 0},
        ],
        'discountList': [
            {'entry': 0, 'end_time': 0, 'free_cd': 0, 'free_count': 1, 'used_free': False},
            {'entry': 1, 'end_time': 0, 'free_cd': 0, 'free_count': 5, 'used_free': False},
        ],
        'limitInfo': {
            'entry': int(st['entry']),
            'end_time': int(st['end_time']),
            'progress': int(st['progress']),
        },
        'gold_week_num': 0,
    })
    return codec.Frame(opcode=276, payload=payload).pack()


def build_s2c_draw_limit_lottery(payload: bytes) -> bytes:
    """处理酒馆限时抽奖单抽/十连 (C2S_DrawLotteryCard lotteryEntry == 999 -> S2C_DrawLotteryCard 278)。"""
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    lottery_entry = r.i32()
    option_entry = r.i32()
    is_cost_niudan = r.bool()
    is_free = r.bool()
    use_ticket = r.bool()
    step = r.i32()

    now = int(time.time())
    st = _ensure_limit_state(now)
    cfg = _get_limit_cfg(option_entry if option_entry in LIMIT_CONFIGS else int(st['entry']))
    count = 10 if is_cost_niudan else 1

    ticket_resp = {'entry': -1, 'num': 0, 'diff': 0}
    if use_ticket:
        ticket_id = cfg['need_item'][1 if is_cost_niudan else 0]
        items = battle_data.PROGRESS_STATE.setdefault('items', {})
        cur_num = int(items.get(str(ticket_id), 0))
        if cur_num > 0:
            items[str(ticket_id)] = cur_num - 1
        ticket_resp = {'entry': ticket_id, 'num': int(items.get(str(ticket_id), 0)), 'diff': 0}
    elif not is_free:
        stone_cost = cfg['need_stone'][1 if is_cost_niudan else 0]
        if stone_cost > 0:
            battle_data.PROGRESS_STATE['stone'] = max(0, int(battle_data.PROGRESS_STATE.get('stone', 10000)) - stone_cost)

    owned_entries = _owned_hero_entries()
    reward_list: List[Dict[str, Any]] = []
    for _ in range(count):
        dtype, picked, num = _roll_drop_scheme(cfg['drop_id'], cfg['show_hero'])
        if dtype == 1:
            cdict, shard_item = _grant_hero_or_shard(picked, now, owned_entries)
            if cdict is not None:
                reward_list.append({
                    'card': {'newCard': [cdict], 'newItem': []},
                    'item': {'entry': -1, 'num': 0, 'diff': 0},
                    'stone': 0,
                })
            else:
                # 客户端 BoostRecruit.ShowRecruitResultAsync 仅按 card_list.Count + item_list.Count
                # 分配 tex_list/frame_list/chip_list，未计入 morph_list.Count；
                # 若将英雄碎片放在 card.newItem 会进入 morph_list 导致 IndexOutOfRangeException，
                # 故此处统一走 reward.item（进入 item_list）展示碎片及数量。
                reward_list.append({
                    'card': {'newCard': [], 'newItem': []},
                    'item': shard_item,
                    'stone': 0,
                })
        else:
            battle_data._add_item(picked, num)
            reward_list.append({
                'card': {'newCard': [], 'newItem': []},
                'item': {'entry': picked, 'num': num, 'diff': 0},
                'stone': 0,
            })

    st['progress'] = int(st.get('progress', 0)) + count
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    out = fastbuf_auto.encode_class('S2C_DrawLotteryCard', {
        'result': OP_RESULT_OK,
        'lotteryEntry': lottery_entry,
        'optionEntry': option_entry,
        'isCostNiudan': is_cost_niudan,
        'rewardList': reward_list,
        'gold': int(battle_data.PROGRESS_STATE.get('gold', 100000)),
        'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
        'isFree': is_free,
        'freeCd': 0,
        'itemList': [],
        'free_count': 0,
        'ticket': ticket_resp,
        'step': step,
        'progress': int(st['progress']),
        'gold_week_num': 0,
    })
    return codec.Frame(opcode=278, payload=out).pack()


def build_s2c_req_lottery_limit_reward(payload: bytes) -> bytes:
    """处理酒馆限时抽奖累计积分宝箱领奖 (C2S_ReqLotteryLimitReward 4884 -> S2C_ReqLotteryLimitReward 4885)。"""
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    card_id = r.i32()

    now = int(time.time())
    st = _ensure_limit_state(now)
    cfg = _get_limit_cfg(int(st['entry']))
    call_num = int(cfg.get('call_num', -1))
    cur_progress = int(st.get('progress', 0))

    if call_num <= 0 or cur_progress < call_num:
        out = fastbuf_auto.encode_class('S2C_ReqLotteryLimitReward', {
            'result': OP_RESULT_PROG_ERR,
            'card_id': card_id,
            'progress': cur_progress,
            'reward': {},
        })
        return codec.Frame(opcode=4885, payload=out).pack()

    st['progress'] = cur_progress - call_num
    reward_scheme = int(cfg.get('call_raward', -1))
    fallback_hero = card_id if card_id > 0 else int(cfg.get('show_hero', 288))
    dtype, picked, num = _roll_drop_scheme(reward_scheme, fallback_hero)

    owned_entries = _owned_hero_entries()
    cards_reward: List[Dict[str, Any]] = []
    items_reward: List[Dict[str, Any]] = []
    if dtype == 1:
        cdict, shard_item = _grant_hero_or_shard(picked, now, owned_entries)
        if cdict is not None:
            cards_reward.append({'newCard': [cdict], 'newItem': []})
        elif shard_item is not None:
            cards_reward.append({'newCard': [], 'newItem': [shard_item]})
    else:
        battle_data._add_item(picked, num)
        items_reward.append({'entry': picked, 'num': num, 'diff': 0})

    battle_data.save_progress(battle_data.PROGRESS_STATE)

    out = fastbuf_auto.encode_class('S2C_ReqLotteryLimitReward', {
        'result': OP_RESULT_OK,
        'card_id': card_id,
        'progress': int(st['progress']),
        'reward': {
            'cards': cards_reward,
            'items': items_reward,
        },
    })
    return codec.Frame(opcode=4885, payload=out).pack()
