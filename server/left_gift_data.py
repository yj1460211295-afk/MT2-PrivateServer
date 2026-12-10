"""主城左侧栏四个礼包入口（新服庆典、限时礼包、在线礼包、超限绝版）数据与协议处理模块。

完全独立于 activity_data.py 与 battle_data.py，通过 handle_left_gift_packet()
与 build_user_left_gift_fields() 接入 stub_server.py。
"""
import datetime
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR

# LimitGiftState 枚举值 (il2cpp/dump.cs)
LIMIT_GIFT_BASE = 0
LIMIT_GIFT_GOT = 1
LIMIT_GIFT_WAIT = 2
LIMIT_GIFT_BUY_FINISH = 3

# 表缓存
_NEWSERVER_GIFT_CACHE: Optional[Dict[int, Dict[str, Any]]] = None
_NEWSERVER_ROOKIE_CACHE: Optional[Dict[int, List[Tuple[int, int, int]]]] = None
_NEWSERVER_GROWUP_CACHE: Optional[Dict[int, List[Tuple[int, int, int]]]] = None
_LIMIT_GIFT_CACHE: Optional[Dict[int, Dict[str, Any]]] = None
_ONLINE_GIFT_CACHE: Optional[List[Dict[str, Any]]] = None
_SUPER_LIMIT_GIFT_CACHE: Optional[Dict[int, Dict[str, Any]]] = None


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def _read_tsv_rows(filename: str) -> List[List[str]]:
    """读取官方 TSV 配置表的数据行（跳过表头与空行）。"""
    path = os.path.join(_TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[List[str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            cols = line.split('\t')
            if cols and cols[0].strip().lstrip('-').isdigit():
                rows.append(cols)
    return rows


def _parse_reward_triples(spec: str) -> List[Tuple[int, int, int]]:
    """解析 'IconResItemType|entry|count#...' 格式奖励字符串。"""
    out: List[Tuple[int, int, int]] = []
    if not spec or spec.strip() in ('', '-1'):
        return out
    for seg in spec.split('#'):
        parts = seg.strip().split('|')
        if len(parts) >= 3:
            rtype = _to_int(parts[0], -1)
            rid = _to_int(parts[1], -1)
            rcnt = _to_int(parts[2], 0)
            if rtype >= 0 and rcnt > 0:
                out.append((rtype, rid, rcnt))
    return out


def _empty_battle_reward() -> Dict[str, Any]:
    return {
        'gold': 0,
        'exp': 0,
        'courage': 0,
        'monster_drop': [],
        'cards': [],
        'equips': [],
        'gems': [],
        'freetoy': 0,
        'paytoy': 0,
        'purpletoy': 0,
        'orangetoy': 0,
        'skillbook': 0,
        'superskillbook': 0,
        'wine': 0,
        'gold_key': 0,
        'silver_key': 0,
        'copper_key': 0,
        'need_add_drop_item': False,
        'stone': 0,
        'badge': 0,
        'dropMaterialList': [],
        'dropScrollList': [],
        'phyforce': 0,
        'present': [],
        'components': [],
        'eq': 0,
        'discovery_card': [],
        'items': [],
        'card_exp': 0,
        'outland_coin': 0,
        'add_flame_battle_coin': 0,
        'add_arena_ladder_score': 0,
        'add_contribution': 0,
        'add_lol_arena_score': 0,
        'exp_pool': 0,
        'cross_arena_score': 0,
        'add_championship_badge': 0,
        'pets': [],
        'addfmstone': 0,
        'addjjstone': 0,
        'soulmarks': [],
        'campwar_stone': 0,
        'guild_token': 0,
        'guild_golds': 0,
    }


def _grant_icon_rewards(
    rewards: List[Tuple[int, int, int]],
    vip_exp_add: int = 0,
    save: bool = True,
) -> Dict[str, Any]:
    """按 IconResItemType 枚举 (dump.cs TypeDefIndex 1610) 发放奖励并同步最新总量。

    IconResItemType:
      0=Card, 1=Phyforce, 2=Gold, 3=Stone, 4=Item, 5=Exp, 7=FM_Stone, 8=JJ_Stone
    """
    st = battle_data.PROGRESS_STATE
    add_gold = 0
    add_stone = 0
    add_phy = 0
    add_exp = 0
    add_fm = 0
    add_jj = 0
    item_diffs: Dict[int, int] = {}
    item_latest: Dict[int, int] = {}

    for rtype, rid, rcnt in rewards:
        if rcnt <= 0:
            continue
        if rtype == 1:
            add_phy += rcnt
        elif rtype == 2 or (rtype == 0 and rid == 3294):
            add_gold += rcnt
        elif rtype == 3 or (rtype == 0 and rid == 3293):
            add_stone += rcnt
        elif rtype == 5:
            add_exp += rcnt
        elif rtype == 7:
            add_fm += rcnt
        elif rtype == 8:
            add_jj += rcnt
        elif rid > 0:
            new_num = battle_data.add_item(rid, rcnt, save=False)
            item_diffs[rid] = item_diffs.get(rid, 0) + rcnt
            item_latest[rid] = new_num

    if add_gold:
        st['gold'] = int(st.get('gold', 100000)) + add_gold
    if add_stone:
        st['stone'] = int(st.get('stone', 10000)) + add_stone
    if add_phy:
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
    if add_exp:
        st['exp'] = int(st.get('exp', 0)) + add_exp
    if add_fm:
        st['fmstone'] = int(st.get('fmstone', 0)) + add_fm
    if add_jj:
        st['jjstone'] = int(st.get('jjstone', 0)) + add_jj
    if vip_exp_add > 0:
        st['vipExp'] = int(st.get('vipExp', 0)) + vip_exp_add

    items_out = [
        {'entry': rid, 'num': item_latest[rid], 'diff': item_diffs[rid]}
        for rid in item_latest
    ]

    br = _empty_battle_reward()
    br['gold'] = add_gold
    br['stone'] = add_stone
    br['phyforce'] = add_phy
    br['exp'] = add_exp
    br['addfmstone'] = add_fm
    br['addjjstone'] = add_jj
    br['items'] = list(items_out)

    if save:
        battle_data.save_progress(st)

    return {
        'gold': add_gold,
        'stone': add_stone,
        'phyForce': add_phy,
        'exp': add_exp,
        'fmstone': add_fm,
        'jjstone': add_jj,
        'items': items_out,
        'battle_reward': br,
    }


def _ensure_server_timestamps() -> Tuple[int, int]:
    """确保创角时间与开服时间已持久化，默认处于开服第 1 天。"""
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    changed = False
    if int(st.get('createTime', 0)) <= 0:
        st['createTime'] = now - 3600
        changed = True
    if int(st.get('serverStartTime', 0)) <= 0:
        st['serverStartTime'] = now - 3600
        changed = True
    if changed:
        battle_data.save_progress(st)
    return int(st['createTime']), int(st['serverStartTime'])


# ---------------------------------------------------------------------------
# 1. 新服庆典 (NewServerCelebrationBtn / NewServerCelebrationPanel)
# ---------------------------------------------------------------------------
def _get_newserver_gift_configs() -> Dict[int, Dict[str, Any]]:
    global _NEWSERVER_GIFT_CACHE
    if _NEWSERVER_GIFT_CACHE is None:
        cache: Dict[int, Dict[str, Any]] = {}
        for cols in _read_tsv_rows('newserver_gift_config.tsv.bytes'):
            if len(cols) < 21:
                continue
            day = _to_int(cols[0], -1)
            if day < 0:
                continue
            cache[day] = {
                'entry': day,
                'interval_days': _to_int(cols[1], day),
                'dailylogin_rewards': _parse_reward_triples(cols[3]),
                'charge_tiers': [
                    (_to_int(cols[5], 0), _parse_reward_triples(cols[6])),
                    (_to_int(cols[8], 0), _parse_reward_triples(cols[9])),
                    (_to_int(cols[11], 0), _parse_reward_triples(cols[12])),
                ],
                'gift_bags': [
                    (_to_int(cols[13], 0), _parse_reward_triples(cols[14])),
                    (_to_int(cols[15], 0), _parse_reward_triples(cols[16])),
                    (_to_int(cols[17], 0), _parse_reward_triples(cols[18])),
                ],
                'rookietask_ids': [_to_int(x, -1) for x in cols[19].split('#') if x.strip()],
                'growuptask_ids': [_to_int(x, -1) for x in cols[20].split('#') if x.strip()],
            }
        _NEWSERVER_GIFT_CACHE = cache
    return _NEWSERVER_GIFT_CACHE


def _get_newserver_rookie_tasks() -> Dict[int, List[Tuple[int, int, int]]]:
    global _NEWSERVER_ROOKIE_CACHE
    if _NEWSERVER_ROOKIE_CACHE is None:
        cache: Dict[int, List[Tuple[int, int, int]]] = {}
        for cols in _read_tsv_rows('newserver_rookietask_config.tsv.bytes'):
            if len(cols) >= 5:
                eid = _to_int(cols[0], -1)
                if eid >= 0:
                    cache[eid] = _parse_reward_triples(cols[4])
        _NEWSERVER_ROOKIE_CACHE = cache
    return _NEWSERVER_ROOKIE_CACHE


def _get_newserver_growup_tasks() -> Dict[int, List[Tuple[int, int, int]]]:
    global _NEWSERVER_GROWUP_CACHE
    if _NEWSERVER_GROWUP_CACHE is None:
        cache: Dict[int, List[Tuple[int, int, int]]] = {}
        for cols in _read_tsv_rows('newserver_growuptask_config.tsv.bytes'):
            if len(cols) >= 4:
                eid = _to_int(cols[0], -1)
                if eid >= 0:
                    cache[eid] = _parse_reward_triples(cols[3])
        _NEWSERVER_GROWUP_CACHE = cache
    return _NEWSERVER_GROWUP_CACHE


def _build_new_server_gift_dict() -> Dict[str, Any]:
    _create_t, server_start = _ensure_server_timestamps()
    st = battle_data.PROGRESS_STATE
    return {
        'dailylogin_boottime': server_start,
        'dailylogin_giftmark': int(st.get('newServerDailyLoginMark', 0)),
        'dailycharge_value': [int(st.get('totalRechargeYuan', 0))] * 7,
        'dailycharge_giftmark': int(st.get('newServerDailyChargeMark', 0)),
        'dailycharge_accutime': server_start,
        'dailygiftbag_sellmark': int(st.get('newServerGiftBagMark', 0)),
        'newserver_missionreward': int(st.get('newServerMissionMark', 0)),
        'newserver_growupreward': int(st.get('newServerGrowupMark', 0)),
    }


def build_s2c_get_new_server_gift_info() -> bytes:
    """构造 S2C_GetNewServerGiftInfo(4869) 应答。"""
    payload = fastbuf_auto.encode_class('S2C_GetNewServerGiftInfo', {
        'result': 0,
        **_build_new_server_gift_dict(),
    })
    return codec.Frame(opcode=4869, payload=payload).pack()


def build_s2c_get_new_daily_reward(payload: bytes) -> bytes:
    """处理 C2S_GetNewDailyReward(4870)：支持每日登录/累充/新服任务/成长计划/每日特惠购买。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    rtype = r.i32()
    day = max(0, r.i32())
    index = max(0, r.i32())

    st = battle_data.PROGRESS_STATE
    cfgs = _get_newserver_gift_configs()
    day_cfg = cfgs.get(day) or cfgs.get(0) or {}
    bit_pos = day * 3 + index

    def _fail(cur_val: int) -> bytes:
        out = fastbuf_auto.encode_class('S2C_GetNewDailyReward', {
            'result': 1,
            'type': rtype,
            'day': day,
            'index': index,
            'value': cur_val,
            'reward': _empty_battle_reward(),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
        })
        return codec.Frame(opcode=4871, payload=out).pack()

    rewards: List[Tuple[int, int, int]] = []
    if rtype == 0:  # DayReward
        key = 'newServerDailyLoginMark'
        bit = 1 << day
        cur = int(st.get(key, 0))
        if cur & bit:
            return _fail(cur)
        rewards = list(day_cfg.get('dailylogin_rewards', []))
        val = cur | bit
        st[key] = val
    elif rtype == 1:  # RechargeGift
        key = 'newServerDailyChargeMark'
        bit = 1 << min(30, bit_pos)
        cur = int(st.get(key, 0))
        if cur & bit:
            return _fail(cur)
        tiers = day_cfg.get('charge_tiers', [])
        if 0 <= index < len(tiers):
            rewards = list(tiers[index][1])
        val = cur | bit
        st[key] = val
    elif rtype == 2:  # OpenServerTask
        key = 'newServerMissionMark'
        bit = 1 << min(60, bit_pos)
        cur = int(st.get(key, 0))
        if cur & bit:
            return _fail(cur)
        tids = day_cfg.get('rookietask_ids', [])
        if 0 <= index < len(tids):
            rewards = list(_get_newserver_rookie_tasks().get(tids[index], []))
        val = cur | bit
        st[key] = val
    elif rtype == 3:  # UpgradeReward
        key = 'newServerGrowupMark'
        bit = 1 << min(60, bit_pos)
        cur = int(st.get(key, 0))
        if cur & bit:
            return _fail(cur)
        tids = day_cfg.get('growuptask_ids', [])
        if 0 <= index < len(tids):
            rewards = list(_get_newserver_growup_tasks().get(tids[index], []))
        val = cur | bit
        st[key] = val
    else:  # type == 4 CelebrationReward (每日特惠礼包购买)
        key = 'newServerGiftBagMark'
        bit = 1 << min(30, bit_pos)
        cur = int(st.get(key, 0))
        if cur & bit:
            return _fail(cur)
        bags = day_cfg.get('gift_bags', [])
        cost_stone = 0
        if 0 <= index < len(bags):
            cost_stone = max(0, int(bags[index][0]))
            rewards = list(bags[index][1])
        cur_stone = int(st.get('stone', 10000))
        if cur_stone < cost_stone:
            return _fail(cur)
        if cost_stone > 0:
            st['stone'] = cur_stone - cost_stone
        val = cur | bit
        st[key] = val

    if not rewards:
        rewards = [(2, -1, 2000), (3, -1, 100)]

    granted = _grant_icon_rewards(rewards, save=True)
    out = fastbuf_auto.encode_class('S2C_GetNewDailyReward', {
        'result': 0,
        'type': rtype,
        'day': day,
        'index': index,
        'value': val,
        'reward': granted['battle_reward'],
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
    })
    return codec.Frame(opcode=4871, payload=out).pack()


# ---------------------------------------------------------------------------
# 2. 限时礼包 (TimeLimitBtnObj / TimelimitGiftPanel / TimeLimitGiftMgr)
# ---------------------------------------------------------------------------
def _get_limit_gift_configs() -> Dict[int, Dict[str, Any]]:
    global _LIMIT_GIFT_CACHE
    if _LIMIT_GIFT_CACHE is None:
        cache: Dict[int, Dict[str, Any]] = {}
        for cols in _read_tsv_rows('limit_gift_config.tsv.bytes'):
            if len(cols) < 26:
                continue
            eid = _to_int(cols[0], -1)
            if eid < 0:
                continue
            rewards: List[Tuple[int, int, int]] = []
            for slot in range(5):
                base = 11 + slot * 3
                rt = _to_int(cols[base], -1)
                ri = _to_int(cols[base + 1], -1)
                rc = _to_int(cols[base + 2], 0)
                if rt >= 0 and rc > 0:
                    rewards.append((rt, ri, rc))
            cache[eid] = {
                'entry': eid,
                'gift_type': _to_int(cols[2], 108),
                'gift_type_parm': _to_int(cols[3], 0),
                'gift_type_count': _to_int(cols[4], 1),
                'limit_time': max(3600, _to_int(cols[5], 43200)),
                'push_index': _to_int(cols[7], 1),
                'recharge_num': _to_int(cols[8], 6),
                'vip_exp': _to_int(cols[9], 60),
                'productid': cols[10],
                'rewards': rewards,
            }
        _LIMIT_GIFT_CACHE = cache
    return _LIMIT_GIFT_CACHE


def _ensure_active_limit_gifts() -> Dict[str, Dict[str, int]]:
    """确保至少有一批未领完的限时礼包处于激活状态，支持持久化与到期续推。"""
    st = battle_data.PROGRESS_STATE
    states: Dict[str, Dict[str, int]] = st.setdefault('limitGiftStates', {})
    cfgs = _get_limit_gift_configs()
    now = int(time.time())
    changed = False

    # 检查现有激活礼包是否过期，过期则续期
    has_active = False
    for gid_str, info in list(states.items()):
        gstate = int(info.get('giftState', LIMIT_GIFT_WAIT))
        if gstate != LIMIT_GIFT_GOT:
            has_active = True
            start_t = int(info.get('startTime', 0))
            cont_t = int(info.get('continueTime', 43200))
            if start_t <= 0 or start_t + cont_t <= now:
                info['startTime'] = now - 60
                changed = True

    if not has_active and cfgs:
        # 按主要类型各推 1 个未领取的代表条目（通关108 / 等级100 / 英雄星级34）
        preferred_entries = []
        for target_type in (108, 100, 34):
            for eid in sorted(cfgs):
                if cfgs[eid]['gift_type'] == target_type and str(eid) not in states:
                    preferred_entries.append(eid)
                    break
        if not preferred_entries:
            for eid in sorted(cfgs):
                if str(eid) not in states:
                    preferred_entries.append(eid)
                    if len(preferred_entries) >= 3:
                        break
        for eid in preferred_entries:
            cfg = cfgs[eid]
            states[str(eid)] = {
                'startTime': now - 60,
                'continueTime': cfg['limit_time'],
                'isBuyGift': 1,
                'giftState': LIMIT_GIFT_WAIT,
                'process': max(1, cfg['gift_type_count']),
            }
            changed = True

    if changed:
        battle_data.save_progress(st)
    return states


def _build_limit_gift_state_items() -> List[Dict[str, Any]]:
    states = _ensure_active_limit_gifts()
    items: List[Dict[str, Any]] = []
    for gid_str in sorted(states, key=lambda x: _to_int(x, 0)):
        info = states[gid_str]
        items.append({
            'giftId': _to_int(gid_str, 0),
            'isBuyGift': int(info.get('isBuyGift', 1)),
            'giftState': int(info.get('giftState', LIMIT_GIFT_WAIT)),
            'startTime': int(info.get('startTime', 0)),
            'continueTime': int(info.get('continueTime', 43200)),
            'process': int(info.get('process', 1)),
        })
    return items


def build_s2c_get_limit_gift_state() -> bytes:
    """构造 S2C_GetLimitGiftState(4737) 应答。"""
    payload = fastbuf_auto.encode_class('S2C_GetLimitGiftState', {
        'result': 0,
        'items': _build_limit_gift_state_items(),
    })
    return codec.Frame(opcode=4737, payload=payload).pack()


def build_s2c_get_limit_gift_rewards(payload: bytes) -> bytes:
    """处理 C2S_GetLimitGiftRewards(4738) 购买/领取限时礼包奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    gift_id = r.i32()

    st = battle_data.PROGRESS_STATE
    states = _ensure_active_limit_gifts()
    cfgs = _get_limit_gift_configs()
    cfg = cfgs.get(gift_id)

    cur_info = states.get(str(gift_id), {})
    if int(cur_info.get('giftState', LIMIT_GIFT_WAIT)) == LIMIT_GIFT_GOT or cfg is None:
        out = fastbuf_auto.encode_class('S2C_GetLimitGiftRewards', {
            'result': 1,
            'giftId': gift_id,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'fmstone': int(st.get('fmstone', 0)),
            'jjstone': int(st.get('jjstone', 0)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
        })
        return codec.Frame(opcode=4739, payload=out).pack()

    rewards = list(cfg['rewards']) or [(4, 3057, 5)]
    granted = _grant_icon_rewards(rewards, vip_exp_add=int(cfg.get('vip_exp', 0)), save=False)
    states[str(gift_id)] = {
        'startTime': int(cur_info.get('startTime', int(time.time()) - 60)),
        'continueTime': int(cfg['limit_time']),
        'isBuyGift': 1,
        'giftState': LIMIT_GIFT_GOT,
        'process': int(cur_info.get('process', 1)),
    }
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_GetLimitGiftRewards', {
        'result': 0,
        'giftId': gift_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'fmstone': int(st.get('fmstone', 0)),
        'jjstone': int(st.get('jjstone', 0)),
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4739, payload=out).pack()


# ---------------------------------------------------------------------------
# 3. 在线礼包 (OnlineGiftBtn / OnlineGiftPanel / OnlineGiftMgr)
# ---------------------------------------------------------------------------
def _get_online_gift_configs() -> List[Dict[str, Any]]:
    global _ONLINE_GIFT_CACHE
    if _ONLINE_GIFT_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('online_reward_config.tsv.bytes'):
            if len(cols) >= 5:
                rows.append({
                    'entry': _to_int(cols[0], 0),
                    'online_time': max(60, _to_int(cols[1], 300)),
                    'rewards': [(_to_int(cols[2], 4), _to_int(cols[3], -1), _to_int(cols[4], 1))],
                })
        rows.sort(key=lambda x: x['entry'])
        _ONLINE_GIFT_CACHE = rows
    return _ONLINE_GIFT_CACHE


def build_s2c_get_online_gift_state() -> bytes:
    """构造 S2C_GetOnlineGiftState(4745) 应答。"""
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    configs = _get_online_gift_configs()
    idx = max(0, int(st.get('onlineGiftIndex', 0)))
    if configs and idx >= len(configs):
        idx = len(configs) - 1
        state = 2
        cont_time = 0
    else:
        state = 1
        cont_time = configs[idx]['online_time'] if idx < len(configs) else 300

    start_t = int(st.get('onlineGiftStartTime', 0))
    if start_t <= 0:
        start_t = now - cont_time
        st['onlineGiftStartTime'] = start_t
        battle_data.save_progress(st)

    payload = fastbuf_auto.encode_class('S2C_GetOnlineGiftState', {
        'result': 0,
        'startTime': start_t,
        'continueTime': cont_time,
        'currentIndex': idx,
        'currentState': state,
    })
    return codec.Frame(opcode=4745, payload=payload).pack()


def build_s2c_get_online_gift_rewards(payload: bytes) -> bytes:
    """处理 C2S_GetOnlineGiftRewards(4752) 领取在线礼包。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    gift_id = r.i32()

    st = battle_data.PROGRESS_STATE
    configs = _get_online_gift_configs()
    cur_idx = max(0, int(st.get('onlineGiftIndex', 0)))

    if gift_id < cur_idx or gift_id >= len(configs) or gift_id < 0:
        out = fastbuf_auto.encode_class('S2C_GetOnlineGiftRewards', {
            'result': 1,
            'giftId': gift_id,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
        })
        return codec.Frame(opcode=4753, payload=out).pack()

    rewards = list(configs[gift_id]['rewards']) or [(4, 1227, 1)]
    st['onlineGiftIndex'] = gift_id + 1
    st['onlineGiftStartTime'] = int(time.time())
    granted = _grant_icon_rewards(rewards, save=True)

    out = fastbuf_auto.encode_class('S2C_GetOnlineGiftRewards', {
        'result': 0,
        'giftId': gift_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4753, payload=out).pack()


# ---------------------------------------------------------------------------
# 4. 超限绝版 (TimeLimitBtnObjSuper / TimelimitGiftPanelSuper / TimeLimitGiftMgrSuper)
# ---------------------------------------------------------------------------
def _parse_super_start_ts(spec: str) -> int:
    """解析 '2026|12|8|4|0' 格式绝对时间为 unix 时间戳，失败返回 0。"""
    parts = [p.strip() for p in spec.split('|')]
    if len(parts) < 5:
        return 0
    try:
        dt = datetime.datetime(
            int(parts[0]), int(parts[1]), int(parts[2]),
            int(parts[3]), int(parts[4]), 0,
        )
        return int(dt.timestamp())
    except ValueError:
        return 0


def _get_super_limit_gift_configs() -> Dict[int, Dict[str, Any]]:
    global _SUPER_LIMIT_GIFT_CACHE
    if _SUPER_LIMIT_GIFT_CACHE is None:
        cache: Dict[int, Dict[str, Any]] = {}
        for cols in _read_tsv_rows('time_limit_gift_config.tsv.bytes'):
            if len(cols) < 15:
                continue
            eid = _to_int(cols[0], -1)
            if eid < 0:
                continue
            cache[eid] = {
                'entry': eid,
                'start_time_str': cols[1],
                'start_ts': _parse_super_start_ts(cols[1]),
                'limit_time': max(3600, _to_int(cols[2], 345600)),
                'level_limit': _to_int(cols[3], 5),
                'push_index': _to_int(cols[4], 2),
                'recharge_num': _to_int(cols[5], 60),
                'vip_exp': _to_int(cols[6], 600),
                'productid': cols[7],
                'gift_reward_str': cols[8],
                'rewards': _parse_reward_triples(cols[8]),
                'show_percentage': _to_int(cols[9], 6888),
                'picture_resource': cols[10],
                'picture_position': cols[11],
                'picture_rotation': cols[12],
                'picture_scale': _to_float(cols[13], 1.0),
                'gift_desc': cols[14],
            }
        _SUPER_LIMIT_GIFT_CACHE = cache
    return _SUPER_LIMIT_GIFT_CACHE


def _ensure_active_super_gifts() -> Dict[str, Dict[str, int]]:
    """确保超限绝版至少有一组活跃礼包供主城左侧栏显示与购买。"""
    st = battle_data.PROGRESS_STATE
    states: Dict[str, Dict[str, int]] = st.setdefault('superLimitGiftStates', {})
    cfgs = _get_super_limit_gift_configs()
    now = int(time.time())
    changed = False

    has_active = False
    for gid_str, info in list(states.items()):
        if int(info.get('giftState', LIMIT_GIFT_WAIT)) != LIMIT_GIFT_GOT:
            has_active = True
            start_t = int(info.get('startTime', 0))
            cont_t = int(info.get('continueTime', 345600))
            if start_t <= 0 or start_t + cont_t <= now:
                info['startTime'] = now - 60
                changed = True

    if not has_active and cfgs:
        # 优先选择当前时间窗口内、按 push_index 去重的代表档位（60/98/128/328/648 等）
        picked_by_push: Dict[int, int] = {}
        for eid in sorted(cfgs):
            cfg = cfgs[eid]
            if str(eid) in states:
                continue
            pidx = cfg['push_index']
            sts = cfg['start_ts']
            if sts > 0 and sts <= now < sts + cfg['limit_time']:
                if pidx not in picked_by_push:
                    picked_by_push[pidx] = eid
        if not picked_by_push:
            for eid in sorted(cfgs):
                if str(eid) in states:
                    continue
                pidx = cfgs[eid]['push_index']
                if pidx not in picked_by_push:
                    picked_by_push[pidx] = eid
        for pidx in sorted(picked_by_push)[:4]:
            eid = picked_by_push[pidx]
            cfg = cfgs[eid]
            states[str(eid)] = {
                'startTime': now - 60,
                'continueTime': cfg['limit_time'],
                'isBuyGift': 1,
                'giftState': LIMIT_GIFT_WAIT,
                'process': 1,
            }
            changed = True

    if changed:
        battle_data.save_progress(st)
    return states


def build_s2c_get_time_limit_gift_info() -> bytes:
    """构造 S2C_GetTimeLimitGiftInfo(5240) 超限绝版列表应答。"""
    states = _ensure_active_super_gifts()
    items = [
        {
            'giftId': _to_int(gid_str, 0),
            'isBuyGift': int(info.get('isBuyGift', 1)),
            'giftState': int(info.get('giftState', LIMIT_GIFT_WAIT)),
            'startTime': int(info.get('startTime', 0)),
            'continueTime': int(info.get('continueTime', 345600)),
            'process': int(info.get('process', 1)),
        }
        for gid_str, info in sorted(states.items(), key=lambda kv: _to_int(kv[0], 0))
    ]
    payload = fastbuf_auto.encode_class('S2C_GetTimeLimitGiftInfo', {
        'result': 0,
        'items': items,
    })
    return codec.Frame(opcode=5240, payload=payload).pack()


def _build_super_table_row(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """将 time_limit_gift_config 条目编码为 FastBuf TableRow。"""
    def _fi(v: int) -> Dict[str, Any]:
        return {'type': 0, 'svalue': str(v), 'ivalue': int(v), 'fvalue': float(v)}

    def _fs(v: str) -> Dict[str, Any]:
        return {'type': 1, 'svalue': str(v), 'ivalue': 0, 'fvalue': 0.0}

    def _ff(v: float) -> Dict[str, Any]:
        return {'type': 2, 'svalue': str(v), 'ivalue': int(v), 'fvalue': float(v)}

    return {
        'entry': cfg['entry'],
        'fields': [
            _fi(cfg['entry']),
            _fs(cfg['start_time_str']),
            _fi(cfg['limit_time']),
            _fi(cfg['level_limit']),
            _fi(cfg['push_index']),
            _fi(cfg['recharge_num']),
            _fi(cfg['vip_exp']),
            _fs(cfg['productid']),
            _fs(cfg['gift_reward_str']),
            _fi(cfg['show_percentage']),
            _fs(cfg['picture_resource']),
            _fs(cfg['picture_position']),
            _fs(cfg['picture_rotation']),
            _ff(cfg['picture_scale']),
            _fs(cfg['gift_desc']),
        ],
    }


def build_s2c_sync_time_limit_gift_config(payload: bytes) -> bytes:
    """处理 C2S_SyncTimeLimitGiftConfig(279) 同步超限绝版配置。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    count = r.i16() if (len(r.data) - r.pos) >= 2 else 0
    req_entrys = [r.i32() for _ in range(max(0, count)) if (len(r.data) - r.pos) >= 4]

    cfgs = _get_super_limit_gift_configs()
    if not req_entrys:
        states = _ensure_active_super_gifts()
        req_entrys = [_to_int(k, 0) for k in sorted(states, key=lambda x: _to_int(x, 0))]

    rows = [_build_super_table_row(cfgs[eid]) for eid in req_entrys if eid in cfgs]
    out = fastbuf_auto.encode_class('S2C_SyncTimeLimitGiftConfig', {
        'result': 0,
        'rows': rows,
    })
    return codec.Frame(opcode=280, payload=out).pack()


def build_s2c_time_limit_gift_rewards(payload: bytes) -> bytes:
    """处理 C2S_TimeLimitGiftRewards(5241) 购买/领取超限绝版奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    gift_id = r.i32()

    st = battle_data.PROGRESS_STATE
    states = _ensure_active_super_gifts()
    cfgs = _get_super_limit_gift_configs()
    cfg = cfgs.get(gift_id)

    cur_info = states.get(str(gift_id), {})
    if int(cur_info.get('giftState', LIMIT_GIFT_WAIT)) == LIMIT_GIFT_GOT or cfg is None:
        out = fastbuf_auto.encode_class('S2C_TimeLimitGiftRewards', {
            'result': 1,
            'giftId': gift_id,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'fmstone': int(st.get('fmstone', 0)),
            'jjstone': int(st.get('jjstone', 0)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
        })
        return codec.Frame(opcode=5248, payload=out).pack()

    rewards = list(cfg['rewards']) or [(3, -1, 1200)]
    granted = _grant_icon_rewards(rewards, vip_exp_add=int(cfg.get('vip_exp', 0)), save=False)
    states[str(gift_id)] = {
        'startTime': int(cur_info.get('startTime', int(time.time()) - 60)),
        'continueTime': int(cfg['limit_time']),
        'isBuyGift': 1,
        'giftState': LIMIT_GIFT_GOT,
        'process': int(cur_info.get('process', 1)),
    }
    battle_data.save_progress(st)

    out = fastbuf_auto.encode_class('S2C_TimeLimitGiftRewards', {
        'result': 0,
        'giftId': gift_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'fmstone': int(st.get('fmstone', 0)),
        'jjstone': int(st.get('jjstone', 0)),
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=5248, payload=out).pack()


# ---------------------------------------------------------------------------
# 对外集成接口（S2C_GetUserInfo 合入 + opcode 路由）
# ---------------------------------------------------------------------------
def build_user_left_gift_fields() -> Dict[str, Any]:
    """生成 S2C_GetUserInfo.userInfo 中主城左侧栏所需的最新入口字段。"""
    create_t, server_start = _ensure_server_timestamps()
    return {
        'createTime': create_t,
        'server_start_time': server_start,
        'new_server_gift': _build_new_server_gift_dict(),
        'limit_gift_state': {'items': _build_limit_gift_state_items()},
    }


def handle_left_gift_packet(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发主城左侧栏四个礼包相关的 C2S 协议；未命中返回 None。"""
    if opcode == 4868:    # C2S_GETNEWSERVERGIFTINFO
        return build_s2c_get_new_server_gift_info()
    if opcode == 4870:    # C2S_GETNEWDAILYREWARD
        return build_s2c_get_new_daily_reward(payload)
    if opcode == 4736:    # C2S_GETLIMITGIFTSTATE
        return build_s2c_get_limit_gift_state()
    if opcode == 4738:    # C2S_GETLIMITGIFTREWARDS
        return build_s2c_get_limit_gift_rewards(payload)
    if opcode == 4744:    # C2S_GETONLINEGIFTSTATE
        return build_s2c_get_online_gift_state()
    if opcode == 4752:    # C2S_GETONLINEGIFTREWARDS
        return build_s2c_get_online_gift_rewards(payload)
    if opcode == 5239:    # C2S_GETTIMELIMITGIFTINFO
        return build_s2c_get_time_limit_gift_info()
    if opcode == 5241:    # C2S_TIMELIMITGIFTREWARDS
        return build_s2c_time_limit_gift_rewards(payload)
    if opcode == 279:     # C2S_SYNCTIMELIMITGIFTCONFIG
        return build_s2c_sync_time_limit_gift_config(payload)
    return None


def on_pay_limit_gift_settled(goods_id: str, _buy_count: int = 1) -> None:
    """当直购商品匹配限时弹窗礼包或限时特惠礼包时，同步标记为已购买(LIMIT_GIFT_GOT)。"""
    if 'limitgift' in goods_id:
        cfgs = _get_limit_gift_configs()
        states = _ensure_active_limit_gifts()
        for eid, cfg in cfgs.items():
            if cfg.get('productid') == goods_id:
                info = states.setdefault(str(eid), {'giftState': LIMIT_GIFT_GOT, 'endTime': int(time.time()) + 43200})
                info['giftState'] = LIMIT_GIFT_GOT
                break
    elif 'Slimit' in goods_id:
        cfgs = _get_super_limit_gift_configs()
        states = _ensure_active_super_limit_gifts()
        for eid, cfg in cfgs.items():
            if cfg.get('productid') == goods_id:
                info = states.setdefault(str(eid), {'giftState': LIMIT_GIFT_GOT, 'endTime': int(time.time()) + 86400})
                info['giftState'] = LIMIT_GIFT_GOT
                break


battle_data.set_pay_settled_callback(on_pay_limit_gift_settled)
