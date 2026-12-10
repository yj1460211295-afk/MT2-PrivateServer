"""主城中间区域活动、首充、7日好礼、开服庆典、新服目标、在线好礼与战令协议构造模块。"""
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR

# UniversialRewardDrawFlag 枚举值 (il2cpp/dump.cs)
FLAG_NOT_START = 0
FLAG_NOT_FINISH = 1
FLAG_CAN_DRAW = 2
FLAG_HAVE_DRAW = 3


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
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


def _parse_tips_rewards(spec: str) -> List[Tuple[int, int, int]]:
    """解析 'affixType|entry|count#...' 格式奖励字符串。"""
    out: List[Tuple[int, int, int]] = []
    if not spec or spec.strip() in ('', '-1'):
        return out
    for seg in spec.split('#'):
        parts = seg.strip().split('|')
        if len(parts) >= 3:
            atype = _to_int(parts[0], -1)
            rid = _to_int(parts[1], -1)
            rcnt = _to_int(parts[2], 0)
            if atype >= 0 and rcnt > 0:
                out.append((atype, rid, rcnt))
    return out


def _grant_card(card_entry: int) -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[int, int, int]]]:
    """发放整卡英雄；若已拥有则折算为对应碎片 (entry, new_total, diff)。"""
    if card_entry <= 0:
        return None, None
    st = battle_data.PROGRESS_STATE
    cards = st.setdefault('cards', {})
    for c in cards.values():
        if int(c.get('entry', -1)) == card_entry:
            shard_id = battle_data.HERO_SHARDS.get(card_entry, 704)
            shard_num = 7
            new_num = battle_data.add_item(shard_id, shard_num, save=False)
            return None, (shard_id, new_num, shard_num)

    new_cid = max([int(k) for k in cards.keys() if str(k).lstrip('-').isdigit()] + [1004]) + 1
    cards[str(new_cid)] = {'entry': card_entry, 'level': 1, 'curExp': 0, 'skills': [1, 1, 1, 1]}
    spec = battle_data.HERO_POOL.get(card_entry, {'entry': card_entry, 'equips': [100, 100, 100, 100, 100, 100]})
    cdict = battle_data._build_card_dict(new_cid, spec, int(time.time()))
    return cdict, None


def _grant_affix_rewards(rewards: List[Tuple[int, int, int]], save: bool = True) -> Dict[str, Any]:
    """将 IconResItemType 格式的 (type, entry, count) 奖励发放至 PROGRESS_STATE 并返回汇总。"""
    st = battle_data.PROGRESS_STATE
    add_gold = 0
    add_stone = 0
    add_phy = 0
    add_exp = 0
    items_by_entry: Dict[int, Dict[str, int]] = {}
    cards_added: List[Dict[str, Any]] = []

    def _record_item(eid: int, new_total: int, delta: int) -> None:
        if eid in items_by_entry:
            items_by_entry[eid]['num'] = new_total
            items_by_entry[eid]['diff'] += delta
        else:
            items_by_entry[eid] = {'entry': eid, 'num': new_total, 'diff': delta}

    for atype, rid, rcnt in rewards:
        if rcnt <= 0:
            continue
        # 客户端 IconResItemType: 0=Card, 1=Phyforce, 2=Gold, 3=Stone, 4=Item, 5=Exp
        if atype == 0:
            if rid > 0:
                cdict, shard = _grant_card(rid)
                if cdict is not None:
                    cards_added.append(cdict)
                elif shard is not None:
                    _record_item(shard[0], shard[1], shard[2])
        elif atype == 1:
            add_phy += rcnt
        elif atype == 2:
            add_gold += rcnt
        elif atype == 3:
            add_stone += rcnt
        elif atype == 4 and rid > 0:
            new_num = battle_data.add_item(rid, rcnt, save=False)
            _record_item(rid, new_num, rcnt)
        elif atype == 5:
            add_exp += rcnt
        elif rid > 0:
            new_num = battle_data.add_item(rid, rcnt, save=False)
            _record_item(rid, new_num, rcnt)

    if add_gold:
        st['gold'] = int(st.get('gold', 100000)) + add_gold
    if add_stone:
        st['stone'] = int(st.get('stone', 10000)) + add_stone
    if add_phy:
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
    if add_exp:
        st['exp'] = int(st.get('exp', 0)) + add_exp
    if save:
        battle_data.save_progress(st)

    return {
        'gold': add_gold,
        'stone': add_stone,
        'phyForce': add_phy,
        'exp': add_exp,
        'items': list(items_by_entry.values()),
        'cards': cards_added,
    }


def _battle_reward_from_granted(granted: Dict[str, Any]) -> Dict[str, Any]:
    """将 _grant_affix_rewards 返回的汇总转换为 BattleReward 字典并设置 need_add_drop_item。"""
    br = _empty_battle_reward()
    br['gold'] = granted['gold']
    br['stone'] = granted['stone']
    br['phyforce'] = granted['phyForce']
    br['exp'] = granted['exp']
    br['items'] = granted['items']
    br['cards'] = granted['cards']
    br['need_add_drop_item'] = bool(
        br['items'] or br['cards'] or br['gold'] or br['stone'] or br['phyforce'] or br['exp']
    )
    return br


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
    if int(st.get('sevenDayLoginDays', 0)) <= 0:
        st['sevenDayLoginDays'] = 1
        changed = True
    if changed:
        battle_data.save_progress(st)
    return int(st['createTime']), int(st['serverStartTime'])


# ---------------------------------------------------------------------------
# 静态配置表缓存（按需懒加载）
# ---------------------------------------------------------------------------
_REWARD_SCHEMA_CACHE: Optional[Dict[int, Dict[str, str]]] = None
_FIRST_CHARGE_CACHE: Optional[List[Dict[str, Any]]] = None
_SEVEN_DAY_CACHE: Optional[Dict[int, List[Tuple[int, int, int]]]] = None
_ONLINE_GIFT_CACHE: Optional[List[Dict[str, Any]]] = None
_NEW_TARGET_CACHE: Optional[List[Dict[str, Any]]] = None
_WAR_ORDER_CFG_CACHE: Optional[List[Dict[str, Any]]] = None
_WAR_ORDER_EXTRA_CFG_CACHE: Optional[List[Dict[str, Any]]] = None
_WAR_ORDER_CONV_CFG_CACHE: Optional[List[Dict[str, Any]]] = None
_WAR_ORDER_VAR_CACHE: Optional[Dict[str, int]] = None
_NEW_SERVER_GIFT_CACHE: Optional[Dict[int, Dict[str, Any]]] = None
_NEW_SERVER_ROOKIE_CACHE: Optional[Dict[int, List[Tuple[int, int, int]]]] = None
_NEW_SERVER_GROWUP_CACHE: Optional[Dict[int, List[Tuple[int, int, int]]]] = None


def _get_reward_schemas() -> Dict[int, Dict[str, str]]:
    global _REWARD_SCHEMA_CACHE
    if _REWARD_SCHEMA_CACHE is None:
        cache: Dict[int, Dict[str, str]] = {}
        for cols in _read_tsv_rows('tencent_reward_schema_config.tsv.bytes'):
            eid = _to_int(cols[0], -1)
            if eid >= 0:
                cache[eid] = {
                    'name': cols[4] if len(cols) > 4 else f'奖励{eid}',
                    'describe': cols[5] if len(cols) > 5 else '',
                    'tips': cols[6] if len(cols) > 6 else '',
                }
        _REWARD_SCHEMA_CACHE = cache
    return _REWARD_SCHEMA_CACHE


def _get_first_charge_configs() -> List[Dict[str, Any]]:
    """读取 tencent_new_first_charge_config.tsv.bytes 中的 4 档首充配置。"""
    global _FIRST_CHARGE_CACHE
    if _FIRST_CHARGE_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('tencent_new_first_charge_config.tsv.bytes'):
            if len(cols) < 7:
                continue
            entry = _to_int(cols[0], -1)
            price = _to_int(cols[3], 1)
            day_rewards: List[List[Tuple[int, int, int]]] = [[], [], []]
            # 第1/2/3天各有2组 (type, id, count)，起始列为4，每组6列
            for day_idx in range(3):
                base = 4 + day_idx * 6
                for slot in range(2):
                    idx = base + slot * 3
                    if idx + 2 < len(cols):
                        rt = _to_int(cols[idx], -1)
                        ri = _to_int(cols[idx + 1], -1)
                        rc = _to_int(cols[idx + 2], 0)
                        if rt >= 0 and ri > 0 and rc > 0:
                            day_rewards[day_idx].append((rt, ri, rc))
            if entry >= 0:
                rows.append({
                    'entry': entry,
                    'activityId': _to_int(cols[1], 2104221470),
                    'price': price,
                    'day_rewards': day_rewards,
                })
        _FIRST_CHARGE_CACHE = rows
    return _FIRST_CHARGE_CACHE


def _get_seven_day_configs() -> Dict[int, List[Tuple[int, int, int]]]:
    """读取 login_active_config.tsv.bytes 中的 7 日登录好礼配置。"""
    global _SEVEN_DAY_CACHE
    if _SEVEN_DAY_CACHE is None:
        cache: Dict[int, List[Tuple[int, int, int]]] = {}
        for cols in _read_tsv_rows('login_active_config.tsv.bytes'):
            if len(cols) >= 5:
                day_idx = _to_int(cols[0], -1)
                rt = _to_int(cols[2], 4)
                ri = _to_int(cols[3], -1)
                rc = _to_int(cols[4], 1)
                if day_idx >= 0 and ri > 0 and rc > 0:
                    cache.setdefault(day_idx, []).append((rt, ri, rc))
        _SEVEN_DAY_CACHE = cache
    return _SEVEN_DAY_CACHE


def _get_online_gift_configs() -> List[Dict[str, Any]]:
    """读取 online_reward_config.tsv.bytes 中的在线好礼配置。"""
    global _ONLINE_GIFT_CACHE
    if _ONLINE_GIFT_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('online_reward_config.tsv.bytes'):
            if len(cols) >= 5:
                entry = _to_int(cols[0], -1)
                online_time = _to_int(cols[1], 300)
                rewards: List[Tuple[int, int, int]] = []
                for base in (2, 5):
                    if base + 2 < len(cols):
                        rt = _to_int(cols[base], -1)
                        ri = _to_int(cols[base + 1], -1)
                        rc = _to_int(cols[base + 2], 0)
                        if rt >= 0 and ri > 0 and rc > 0:
                            rewards.append((rt, ri, rc))
                if entry >= 0:
                    rows.append({
                        'entry': entry,
                        'online_time': online_time,
                        'rewards': rewards,
                    })
        _ONLINE_GIFT_CACHE = rows
    return _ONLINE_GIFT_CACHE


def _get_new_target_configs() -> List[Dict[str, Any]]:
    """读取 tencent_new_target_config.tsv.bytes 新服目标配置。"""
    global _NEW_TARGET_CACHE
    if _NEW_TARGET_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('tencent_new_target_config.tsv.bytes'):
            if len(cols) < 15:
                continue
            eid = _to_int(cols[0], -1)
            need_val = _to_int(cols[10], 1)
            rewards: List[Tuple[int, int, int]] = []
            for base in (12, 15, 18):
                if base + 2 < len(cols):
                    rt = _to_int(cols[base], -1)
                    ri = _to_int(cols[base + 1], -1)
                    rc = _to_int(cols[base + 2], 0)
                    if rt >= 0 and rc > 0:
                        rewards.append((rt, ri, rc))
            if eid >= 0:
                rows.append({
                    'questId': eid,
                    'need': max(1, need_val),
                    'rewards': rewards,
                })
        _NEW_TARGET_CACHE = rows
    return _NEW_TARGET_CACHE


def _get_war_order_configs() -> List[Dict[str, Any]]:
    """读取 battle_pass_reward_config.tsv.bytes 第 0 期战令奖励配置。"""
    global _WAR_ORDER_CFG_CACHE
    if _WAR_ORDER_CFG_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_reward_config.tsv.bytes'):
            if len(cols) >= 13 and _to_int(cols[1], -1) == 0:
                rows.append({
                    'entry': _to_int(cols[0], 0),
                    'round': _to_int(cols[1], 0),
                    'level': _to_int(cols[2], 1),
                    'com_type': _to_int(cols[3], 2),
                    'com_entry': _to_int(cols[4], 2422),
                    'com_count': _to_int(cols[5], 1),
                    'adv1_type': _to_int(cols[6], 2),
                    'adv1_entry': _to_int(cols[7], 2424),
                    'adv1_count': _to_int(cols[8], 1),
                    'adv2_type': _to_int(cols[9], 2),
                    'adv2_entry': _to_int(cols[10], 2496),
                    'adv2_count': _to_int(cols[11], 1),
                    'show': _to_int(cols[12], 10),
                })
        _WAR_ORDER_CFG_CACHE = rows
    return _WAR_ORDER_CFG_CACHE


def _get_war_order_extra_configs() -> List[Dict[str, Any]]:
    """读取 battle_pass_extra_config.tsv.bytes 第 0 期战令额外奖励配置。"""
    global _WAR_ORDER_EXTRA_CFG_CACHE
    if _WAR_ORDER_EXTRA_CFG_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_extra_config.tsv.bytes'):
            if len(cols) >= 7 and _to_int(cols[1], -1) == 0:
                rows.append({
                    'entry': _to_int(cols[0], 0),
                    'round': _to_int(cols[1], 0),
                    'level': _to_int(cols[2], 105),
                    'item_type': _to_int(cols[3], 2),
                    'item_entry': _to_int(cols[4], 2421),
                    'item_count': _to_int(cols[5], 1),
                    'interval_lvl': _to_int(cols[6], 5),
                })
        _WAR_ORDER_EXTRA_CFG_CACHE = rows
    return _WAR_ORDER_EXTRA_CFG_CACHE


def _get_war_order_conversion_configs() -> List[Dict[str, Any]]:
    """读取 battle_pass_conversion_config.tsv.bytes 第 0 期战令兑换商店配置。"""
    global _WAR_ORDER_CONV_CFG_CACHE
    if _WAR_ORDER_CONV_CFG_CACHE is None:
        rows: List[Dict[str, Any]] = []
        for cols in _read_tsv_rows('battle_pass_conversion_config.tsv.bytes'):
            if len(cols) >= 9 and _to_int(cols[1], -1) == 0:
                rows.append({
                    'entry': _to_int(cols[0], 0),
                    'round': _to_int(cols[1], 0),
                    'item_type': _to_int(cols[2], 4),
                    'item_entry': _to_int(cols[3], 3188),
                    'item_count': _to_int(cols[4], 10),
                    'reward_entry': _to_int(cols[6], 2619),
                    'reward_count': _to_int(cols[7], 1),
                    'counts_limit': _to_int(cols[8], 1),
                })
        _WAR_ORDER_CONV_CFG_CACHE = rows
    return _WAR_ORDER_CONV_CFG_CACHE


def _get_war_order_variables() -> Dict[str, int]:
    """读取 battle_pass_variable_config.tsv.bytes 战令全局参数（duration 单位为分钟）。"""
    global _WAR_ORDER_VAR_CACHE
    if _WAR_ORDER_VAR_CACHE is None:
        var = {
            'enable': 1,
            'duration': 43200,
            'pay_time1': 10,
            'pay_time2': 6,
            'pay_time3': 6,
        }
        for cols in _read_tsv_rows('battle_pass_variable_config.tsv.bytes'):
            if len(cols) >= 6:
                var = {
                    'enable': _to_int(cols[1], 1),
                    'duration': max(60, _to_int(cols[2], 43200)),
                    'pay_time1': max(0, _to_int(cols[3], 10)),
                    'pay_time2': max(0, _to_int(cols[4], 6)),
                    'pay_time3': max(0, _to_int(cols[5], 6)),
                }
                break
        _WAR_ORDER_VAR_CACHE = var
    return _WAR_ORDER_VAR_CACHE


def _get_war_order_level(score: int) -> int:
    """根据战令积分计算当前等级（battle_pass_level_config 每级 100 经验）。"""
    return max(0, int(score) // 100)


def _get_new_server_gift_configs() -> Dict[int, Dict[str, Any]]:
    """读取 newserver_gift_config.tsv.bytes（开服庆典每日登录/累充/礼包/任务索引）。"""
    global _NEW_SERVER_GIFT_CACHE
    if _NEW_SERVER_GIFT_CACHE is None:
        cache: Dict[int, Dict[str, Any]] = {}
        for cols in _read_tsv_rows('newserver_gift_config.tsv.bytes'):
            if len(cols) < 19:
                continue
            day = _to_int(cols[0], -1)
            if day < 0:
                continue
            rookie_ids = [_to_int(x, -1) for x in cols[19].split('#') if x.strip()] if len(cols) > 19 else []
            growup_ids = [_to_int(x, -1) for x in cols[20].split('#') if x.strip()] if len(cols) > 20 else []
            cache[day] = {
                'login_rewards': _parse_tips_rewards(cols[3]),
                'charge_rewards': [
                    _parse_tips_rewards(cols[6]),
                    _parse_tips_rewards(cols[9]),
                    _parse_tips_rewards(cols[12]),
                ],
                'gift_packs': [
                    {'cost_stone': _to_int(cols[13], 0), 'rewards': _parse_tips_rewards(cols[14])},
                    {'cost_stone': _to_int(cols[15], 0), 'rewards': _parse_tips_rewards(cols[16])},
                    {'cost_stone': _to_int(cols[17], 0), 'rewards': _parse_tips_rewards(cols[18])},
                ],
                'rookie_ids': rookie_ids,
                'growup_ids': growup_ids,
            }
        _NEW_SERVER_GIFT_CACHE = cache
    return _NEW_SERVER_GIFT_CACHE


def _get_new_server_rookie_configs() -> Dict[int, List[Tuple[int, int, int]]]:
    """读取 newserver_rookietask_config.tsv.bytes（新服任务奖励）。"""
    global _NEW_SERVER_ROOKIE_CACHE
    if _NEW_SERVER_ROOKIE_CACHE is None:
        cache: Dict[int, List[Tuple[int, int, int]]] = {}
        for cols in _read_tsv_rows('newserver_rookietask_config.tsv.bytes'):
            if len(cols) > 4:
                eid = _to_int(cols[0], -1)
                if eid >= 0:
                    cache[eid] = _parse_tips_rewards(cols[4])
        _NEW_SERVER_ROOKIE_CACHE = cache
    return _NEW_SERVER_ROOKIE_CACHE


def _get_new_server_growup_configs() -> Dict[int, List[Tuple[int, int, int]]]:
    """读取 newserver_growuptask_config.tsv.bytes（成长计划奖励）。"""
    global _NEW_SERVER_GROWUP_CACHE
    if _NEW_SERVER_GROWUP_CACHE is None:
        cache: Dict[int, List[Tuple[int, int, int]]] = {}
        for cols in _read_tsv_rows('newserver_growuptask_config.tsv.bytes'):
            if len(cols) > 3:
                eid = _to_int(cols[0], -1)
                if eid >= 0:
                    cache[eid] = _parse_tips_rewards(cols[3])
        _NEW_SERVER_GROWUP_CACHE = cache
    return _NEW_SERVER_GROWUP_CACHE


# ---------------------------------------------------------------------------
# 首充状态与领奖
# ---------------------------------------------------------------------------
def _build_first_charge_state_dict() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    total_yuan = int(st.get('totalRechargeYuan', 0))
    claimed = st.get('firstChargeClaimed', {})  # { "tier_day": True }
    fc_time = int(st.get('firstChargeTime', 0))
    if total_yuan > 0 and fc_time <= 0:
        fc_time = int(time.time()) - 60
        st['firstChargeTime'] = fc_time
        battle_data.save_progress(st)

    configs = _get_first_charge_configs() or [
        {'entry': 0, 'price': 1},
        {'entry': 1, 'price': 30},
        {'entry': 2, 'price': 98},
        {'entry': 3, 'price': 198},
    ]
    charge_flags: List[int] = []
    reward_masks: List[int] = []
    for idx, cfg in enumerate(configs):
        price = int(cfg['price'])
        mask = 0
        for day_idx in range(3):
            if claimed.get(f'{idx}_{day_idx}'):
                mask |= (1 << day_idx)
        reward_masks.append(mask)
        if mask == 0b111:
            charge_flags.append(FLAG_HAVE_DRAW)
        elif total_yuan >= price:
            charge_flags.append(FLAG_CAN_DRAW)
        else:
            charge_flags.append(FLAG_NOT_FINISH)

    return {
        'chargeState': charge_flags,
        'firstChargeTime': fc_time,
        'firstChargePrice': total_yuan,
        'firstChargeReward': reward_masks,
    }


def build_s2c_get_new_first_charge_state() -> bytes:
    """构造 S2C_GetNewFirstChargeState(4759) 应答。"""
    fc = _build_first_charge_state_dict()
    payload = fastbuf_auto.encode_class('S2C_GetNewFirstChargeState', {
        'result': 0,
        **fc,
    })
    return codec.Frame(opcode=4759, payload=payload).pack()


def build_s2c_get_new_first_charge_rewards(payload: bytes) -> bytes:
    """处理 C2S_GetNewFirstChargeRewards(4760) 领取首充奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _activity_id = r.i32()
    index_id = r.i32()
    gift_index = r.i32()

    st = battle_data.PROGRESS_STATE
    configs = _get_first_charge_configs()
    rewards: List[Tuple[int, int, int]] = []
    if 0 <= index_id < len(configs) and 0 <= gift_index < 3:
        rewards = configs[index_id]['day_rewards'][gift_index]
    if not rewards:
        rewards = [(4, 2422, 1), (4, 1228, 5)]

    claimed = st.setdefault('firstChargeClaimed', {})
    claimed[f'{index_id}_{gift_index}'] = True
    granted = _grant_affix_rewards(rewards, save=True)

    out = fastbuf_auto.encode_class('S2C_GetNewFirstChargeRewards', {
        'result': 0,
        'indexId': index_id,
        'giftindex': gift_index,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'cardList': granted['cards'],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4761, payload=out).pack()


# ---------------------------------------------------------------------------
# 7 日好礼
# ---------------------------------------------------------------------------
def build_s2c_req_7day_login_gift_info() -> bytes:
    """构造 S2C_Req7DayLoginGiftInfo(4889) 应答。"""
    _ensure_server_timestamps()
    st = battle_data.PROGRESS_STATE
    days = max(1, min(7, int(st.get('sevenDayLoginDays', 1))))
    mark = int(st.get('sevenDayLoginMark', 0))
    payload = fastbuf_auto.encode_class('S2C_Req7DayLoginGiftInfo', {
        'result': 0,
        'progress': days,
        'giftmark': mark,
    })
    return codec.Frame(opcode=4889, payload=payload).pack()


def build_s2c_req_7day_login_gift(payload: bytes) -> bytes:
    """处理 C2S_Req7DayLoginGift(4896) 领取 7 日好礼指定天数奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    index = r.i32()

    st = battle_data.PROGRESS_STATE
    days = max(1, min(7, int(st.get('sevenDayLoginDays', 1))))
    mark = int(st.get('sevenDayLoginMark', 0))

    if index < 0 or index >= 7 or (index + 1) > days or (mark & (1 << index)):
        out = fastbuf_auto.encode_class('S2C_Req7DayLoginGift', {
            'result': 1,
            'progress': days,
            'giftmark': mark,
            'rewards': _empty_battle_reward(),
        })
        return codec.Frame(opcode=4897, payload=out).pack()

    cfg = _get_seven_day_configs()
    rewards = cfg.get(index) or [(4, 3223, 1)]
    granted = _grant_affix_rewards(rewards, save=False)
    mark |= (1 << index)
    st['sevenDayLoginMark'] = mark
    battle_data.save_progress(st)

    br = _battle_reward_from_granted(granted)

    out = fastbuf_auto.encode_class('S2C_Req7DayLoginGift', {
        'result': 0,
        'progress': days,
        'giftmark': mark,
        'rewards': br,
    })
    return codec.Frame(opcode=4897, payload=out).pack()


# ---------------------------------------------------------------------------
# 新服庆典 / 开服活动 (NewServerCelebration)
# ---------------------------------------------------------------------------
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
    info = _build_new_server_gift_dict()
    payload = fastbuf_auto.encode_class('S2C_GetNewServerGiftInfo', {
        'result': 0,
        **info,
    })
    return codec.Frame(opcode=4869, payload=payload).pack()


def build_s2c_get_new_daily_reward(payload: bytes) -> bytes:
    """处理 C2S_GetNewDailyReward(4870) 开服庆典领奖与礼包购买。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    rtype = r.i32()
    day = r.i32()
    index = r.i32()

    st = battle_data.PROGRESS_STATE
    day_cfg = _get_new_server_gift_configs().get(day, {})
    bit = 1 << max(0, min(60, day * 8 + index))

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
    if rtype == 0:  # DayReward 每日登录
        mark_key = 'newServerDailyLoginMark'
        bit = 1 << max(0, day)
        rewards = list(day_cfg.get('login_rewards', []))
    elif rtype == 1:  # RechargeGift 每日累充
        mark_key = 'newServerDailyChargeMark'
        charge_list = day_cfg.get('charge_rewards', [])
        if 0 <= index < len(charge_list):
            rewards = list(charge_list[index])
    elif rtype == 2:  # OpenServerTask 新服任务
        mark_key = 'newServerMissionMark'
        rookie_ids = day_cfg.get('rookie_ids', [])
        if 0 <= index < len(rookie_ids):
            rewards = list(_get_new_server_rookie_configs().get(rookie_ids[index], []))
    elif rtype == 3:  # UpgradeReward 成长计划
        mark_key = 'newServerGrowupMark'
        growup_ids = day_cfg.get('growup_ids', [])
        if 0 <= index < len(growup_ids):
            rewards = list(_get_new_server_growup_configs().get(growup_ids[index], []))
    else:  # rtype == 4: CelebrationReward 每日特惠礼包购买
        mark_key = 'newServerGiftBagMark'
        packs = day_cfg.get('gift_packs', [])
        if 0 <= index < len(packs):
            pack = packs[index]
            cur_val = int(st.get(mark_key, 0))
            if cur_val & bit:
                return _fail(cur_val)
            cost_stone = int(pack.get('cost_stone', 0))
            cur_stone = int(st.get('stone', 10000))
            if cur_stone < cost_stone:
                return _fail(cur_val)
            if cost_stone > 0:
                st['stone'] = cur_stone - cost_stone
            rewards = list(pack.get('rewards', []))

    cur_mark = int(st.get(mark_key, 0))
    if rtype in (0, 1, 2, 3) and (cur_mark & bit):
        return _fail(cur_mark)
    if not rewards:
        rewards = [(3, -1, 2000), (2, -1, 100)]

    val = cur_mark | bit
    st[mark_key] = val
    granted = _grant_affix_rewards(rewards, save=True)
    br = _battle_reward_from_granted(granted)

    out = fastbuf_auto.encode_class('S2C_GetNewDailyReward', {
        'result': 0,
        'type': rtype,
        'day': day,
        'index': index,
        'value': val,
        'reward': br,
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
    })
    return codec.Frame(opcode=4871, payload=out).pack()


# ---------------------------------------------------------------------------
# 新服目标
# ---------------------------------------------------------------------------
def build_s2c_get_new_target_activity_data() -> bytes:
    """构造 S2C_GetNewTargetActivityData(4723) 应答。"""
    st = battle_data.PROGRESS_STATE
    claimed = st.get('newTargetClaimed', {})
    lv = int(st.get('level', 1))
    normal_prog = int(st.get('normalProgress', 0))
    cards_cnt = len(st.get('cards', {})) or 6

    targets: List[Dict[str, Any]] = []
    for cfg in _get_new_target_configs():
        qid = cfg['questId']
        need = cfg['need']
        prog = max(lv, normal_prog, cards_cnt)
        if claimed.get(str(qid)):
            flag = FLAG_HAVE_DRAW
        elif prog >= need:
            flag = FLAG_CAN_DRAW
        else:
            flag = FLAG_NOT_FINISH
        targets.append({
            'questId': qid,
            'currentProgress': prog,
            'flag': flag,
        })

    payload = fastbuf_auto.encode_class('S2C_GetNewTargetActivityData', {
        'result': 0,
        'targetRewards': targets,
    })
    return codec.Frame(opcode=4723, payload=payload).pack()


def build_s2c_get_new_target_rewards(payload: bytes) -> bytes:
    """处理 C2S_GetNewTargetRewards(4724) 领取新服目标奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    quest_id = r.i32()

    st = battle_data.PROGRESS_STATE
    claimed = st.setdefault('newTargetClaimed', {})
    rewards: List[Tuple[int, int, int]] = []
    for cfg in _get_new_target_configs():
        if cfg['questId'] == quest_id:
            rewards = cfg['rewards']
            break
    if not rewards:
        rewards = [(4, 702, 5)]

    claimed[str(quest_id)] = True
    granted = _grant_affix_rewards(rewards, save=True)
    out = fastbuf_auto.encode_class('S2C_GetNewTargetRewards', {
        'result': 0,
        'questId': quest_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'cardList': granted['cards'],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4725, payload=out).pack()


# ---------------------------------------------------------------------------
# 在线好礼
# ---------------------------------------------------------------------------
def build_s2c_get_online_gift_state() -> bytes:
    """构造 S2C_GetOnlineGiftState(4745) 应答。"""
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    configs = _get_online_gift_configs()
    idx = int(st.get('onlineGiftIndex', 0))
    if configs and idx >= len(configs):
        idx = len(configs) - 1
        state = 2  # 已全部领取
        cont_time = 0
    else:
        state = 1
        cont_time = configs[idx]['online_time'] if idx < len(configs) else 300

    start_t = int(st.get('onlineGiftStartTime', 0))
    if start_t <= 0:
        start_t = now - cont_time  # 首次直接可领，方便体验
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
    """处理 C2S_GetOnlineGiftRewards(4752) 领取在线好礼。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    gift_id = r.i32()

    st = battle_data.PROGRESS_STATE
    configs = _get_online_gift_configs()
    rewards: List[Tuple[int, int, int]] = []
    if 0 <= gift_id < len(configs):
        rewards = configs[gift_id]['rewards']
    if not rewards:
        rewards = [(4, 1227, 1)]

    st['onlineGiftIndex'] = max(int(st.get('onlineGiftIndex', 0)), gift_id + 1)
    st['onlineGiftStartTime'] = int(time.time())
    granted = _grant_affix_rewards(rewards, save=True)

    out = fastbuf_auto.encode_class('S2C_GetOnlineGiftRewards', {
        'result': 0,
        'giftId': gift_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'cardList': granted['cards'],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4753, payload=out).pack()


# ---------------------------------------------------------------------------
# 战令 (PassSystem / WarOrder)
# ---------------------------------------------------------------------------
def build_s2c_war_order_state() -> bytes:
    """构造 S2C_WarOrderState(4677) 应答。"""
    _create_t, server_start = _ensure_server_timestamps()
    st = battle_data.PROGRESS_STATE
    var = _get_war_order_variables()
    counts = st.get('warOrderBuyLevelCounts', {})
    payload = fastbuf_auto.encode_class('S2C_WarOrderState', {
        'result': 0,
        'number': 0,
        'startTime': server_start,
        'durationTime': var['duration'],
        'totalScore': int(st.get('warOrderScore', 500)),
        'stoneState': int(st.get('warOrderStoneState', 0)),
        'payState': int(st.get('warOrderPayState', 0)),
        'firstTimes': max(0, var['pay_time1'] - int(counts.get('first', 0))),
        'secondTimes': max(0, var['pay_time2'] - int(counts.get('second', 0))),
        'thirdTimes': max(0, var['pay_time3'] - int(counts.get('third', 0))),
    })
    return codec.Frame(opcode=4677, payload=payload).pack()


def build_s2c_req_war_order_configs() -> bytes:
    """构造 S2C_ReqWarOrderConfigs(4913) 应答。"""
    cfgs = _get_war_order_configs()
    normal_list = [
        {
            'war_order_reward_entry': c['entry'],
            'war_order_round_number': c['round'],
            'war_order_reward_level': c['level'],
            'war_order_comitem_type': c['com_type'],
            'war_order_comitem_entry': c['com_entry'],
            'war_order_comitem_count': c['com_count'],
            'war_order_advitem1_type': c['adv1_type'],
            'war_order_advitem1_entry': c['adv1_entry'],
            'war_order_advitem1_count': c['adv1_count'],
            'war_order_advitem2_type': c['adv2_type'],
            'war_order_advitem2_entry': c['adv2_entry'],
            'war_order_advitem2_count': c['adv2_count'],
            'war_order_reward_show': c['show'],
        }
        for c in cfgs
    ]
    extras_list = [
        {
            'war_order_exreward_entry': c['entry'],
            'war_order_exround_number': c['round'],
            'war_order_exreward_level': c['level'],
            'war_order_exitem_type': c['item_type'],
            'war_order_exitem_entry': c['item_entry'],
            'war_order_exitem_count': c['item_count'],
            'war_order_exinterval_lvl': c['interval_lvl'],
        }
        for c in _get_war_order_extra_configs()
    ]
    conversions_list = [
        {
            'war_conversion_entry': c['entry'],
            'war_conversion_round': c['round'],
            'war_conversion_item_type': c['item_type'],
            'war_conversion_item_entry': c['item_entry'],
            'war_conversion_item_count': c['item_count'],
            'war_conversion_reward_entry': c['reward_entry'],
            'war_conversion_reward_count': c['reward_count'],
            'war_conversion_counts_limit': c['counts_limit'],
        }
        for c in _get_war_order_conversion_configs()
    ]
    payload = fastbuf_auto.encode_class('S2C_ReqWarOrderConfigs', {
        'result': 0,
        'normal_reward_configs': normal_list,
        'extras_reward_configs': extras_list,
        'conversions_configs': conversions_list,
    })
    return codec.Frame(opcode=4913, payload=payload).pack()


def build_s2c_get_war_order_rewards() -> bytes:
    """构造 S2C_GetWarOrderRewards(4679) 应答。"""
    st = battle_data.PROGRESS_STATE
    claimed = st.get('warOrderClaimed', {})
    cfgs = _get_war_order_configs()
    extra_cfgs = _get_war_order_extra_configs()
    stone_rewards = [
        {
            'rewardType': 0,
            'rewardLevel': c['level'],
            'isGot': 1 if claimed.get(f"0_{c['level']}") else 0,
        }
        for c in cfgs
    ]
    pay_rewards = [
        {
            'rewardType': 1,
            'rewardLevel': c['level'],
            'isGot': 1 if claimed.get(f"1_{c['level']}") else 0,
        }
        for c in cfgs
    ]
    extra_rewards = [
        {
            'rewardType': 2,
            'rewardLevel': c['level'],
            'isGot': 1 if claimed.get(f"2_{c['level']}") else 0,
        }
        for c in extra_cfgs
    ]
    payload = fastbuf_auto.encode_class('S2C_GetWarOrderRewards', {
        'result': 0,
        'stoneState': int(st.get('warOrderStoneState', 0)),
        'payState': int(st.get('warOrderPayState', 0)),
        'number': 0,
        'stoneRewards': stone_rewards,
        'payRewards': pay_rewards,
        'extraRewards': extra_rewards,
        'warOrderScore': int(st.get('warOrderScore', 500)),
    })
    return codec.Frame(opcode=4679, payload=payload).pack()


def _norm_wo_reward(rtype: int, rentry: int, rcnt: int) -> Optional[Tuple[int, int, int]]:
    if rcnt <= 0:
        return None
    # battle_pass_reward_config / battle_pass_extra_config: 0=Gold, 1=Stone, 2=Item
    if rtype == 0:
        return (2, -1, rcnt)
    if rtype == 1:
        return (3, -1, rcnt)
    if rtype == 2:
        return (4, rentry, rcnt)
    return (rtype, rentry, rcnt)


def build_s2c_get_one_war_order_reward(payload: bytes) -> bytes:
    """处理 C2S_GetOneWarOrderReward(4704) 领取单个战令奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    wo_level = r.i32()
    reward_type = r.i32()

    st = battle_data.PROGRESS_STATE
    cur_level = _get_war_order_level(int(st.get('warOrderScore', 500)))
    if wo_level > cur_level:
        out = fastbuf_auto.encode_class('S2C_GetOneWarOrderReward', {
            'result': 12399,  # OpResult_WarOrder_LevelReward_LevelLess
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'rewardItems': [],
        })
        return codec.Frame(opcode=4705, payload=out).pack()

    claimed = st.setdefault('warOrderClaimed', {})
    key = f'{reward_type}_{wo_level}'
    if claimed.get(key):
        out = fastbuf_auto.encode_class('S2C_GetOneWarOrderReward', {
            'result': 12400,  # OpResult_WarOrder_LevelReward_Already_Got
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'rewardItems': [],
        })
        return codec.Frame(opcode=4705, payload=out).pack()

    rewards: List[Tuple[int, int, int]] = []
    if reward_type == 2:
        for c in _get_war_order_extra_configs():
            if c['level'] == wo_level:
                item = _norm_wo_reward(c['item_type'], c['item_entry'], c['item_count'])
                if item:
                    rewards.append(item)
                break
    else:
        for c in _get_war_order_configs():
            if c['level'] == wo_level:
                if reward_type == 0:
                    item = _norm_wo_reward(c['com_type'], c['com_entry'], c['com_count'])
                    if item:
                        rewards.append(item)
                else:
                    for it in (
                        _norm_wo_reward(c['adv1_type'], c['adv1_entry'], c['adv1_count']),
                        _norm_wo_reward(c['adv2_type'], c['adv2_entry'], c['adv2_count']),
                    ):
                        if it:
                            rewards.append(it)
                break
    claimed[key] = True
    if not rewards:
        rewards = [(4, 2422, 1)]
    granted = _grant_affix_rewards(rewards, save=True)

    out = fastbuf_auto.encode_class('S2C_GetOneWarOrderReward', {
        'result': 0,
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'rewardItems': granted['items'],
    })
    return codec.Frame(opcode=4705, payload=out).pack()


def build_s2c_get_all_war_order_rewards() -> bytes:
    """处理 C2S_GetAllWarOrderRewards(4706) 一键领取战令奖励。"""
    st = battle_data.PROGRESS_STATE
    claimed = st.setdefault('warOrderClaimed', {})
    cur_level = _get_war_order_level(int(st.get('warOrderScore', 500)))
    stone_unlocked = int(st.get('warOrderStoneState', 0)) == 1
    pay_unlocked = int(st.get('warOrderPayState', 0)) == 1
    rewards: List[Tuple[int, int, int]] = []

    for c in _get_war_order_configs():
        lv = c['level']
        if lv > cur_level:
            continue
        k0 = f"0_{lv}"
        if not claimed.get(k0):
            claimed[k0] = True
            it = _norm_wo_reward(c['com_type'], c['com_entry'], c['com_count'])
            if it:
                rewards.append(it)
        if stone_unlocked or pay_unlocked:
            k1 = f"1_{lv}"
            if not claimed.get(k1):
                claimed[k1] = True
                for it in (
                    _norm_wo_reward(c['adv1_type'], c['adv1_entry'], c['adv1_count']),
                    _norm_wo_reward(c['adv2_type'], c['adv2_entry'], c['adv2_count']),
                ):
                    if it:
                        rewards.append(it)

    if stone_unlocked and pay_unlocked:
        for c in _get_war_order_extra_configs():
            lv = c['level']
            if lv > cur_level:
                continue
            k2 = f"2_{lv}"
            if not claimed.get(k2):
                claimed[k2] = True
                it = _norm_wo_reward(c['item_type'], c['item_entry'], c['item_count'])
                if it:
                    rewards.append(it)

    granted = _grant_affix_rewards(rewards, save=True)
    out = fastbuf_auto.encode_class('S2C_GetAllWarOrderRewards', {
        'result': 0,
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'rewardItems': granted['items'],
    })
    return codec.Frame(opcode=4707, payload=out).pack()


# ---------------------------------------------------------------------------
# 主城活动列表 (S2C_GetActivityData) & 领奖 (S2C_DrawActivityPrize)
# ---------------------------------------------------------------------------
def _build_sub_reward_cfg(
    sub_entry: int,
    act_type: int,
    name: str,
    tips: str,
    flag: int,
    param1: int = 0,
) -> Dict[str, Any]:
    return {
        'entry': sub_entry,
        'type': act_type,
        'flag': flag,
        'exchangeNeedConfig': [],
        'name': name,
        'describe': '',
        'tips_describe': tips,
        'subTimeEnable': False,
        'start_time': 0,
        'duration': 0,
        'cd_time': 0,
        'can_draw_count': 1 if flag == FLAG_CAN_DRAW else 0,
        'draw_level_limit': 1,
        'is_lv_up_activity': False,
        'param1': param1,
        'param2': 0,
        'baccumulation': False,
        'drivertype': -1,
        'remainNum': 1 if flag == FLAG_CAN_DRAW else 0,
    }


def _make_tx_activity(
    entry: int,
    unid: int,
    act_type: int,
    name: str,
    brief: str,
    describe: str,
    sort_priority: int = 1,
    sub_rewards: Optional[List[Dict[str, Any]]] = None,
    target_rewards: Optional[List[Dict[str, Any]]] = None,
    parameter: int = 0,
) -> Dict[str, Any]:
    now = int(time.time())
    return {
        'activity_type': act_type,
        'activity_entry': entry,
        'activity_unid': unid,
        'start_time': max(0, now - 3600),
        'duration': 30 * 86400,
        'cd_time': 0,
        'activity_name': name,
        'activity_brief': brief,
        'show_use_pic': False,
        'background_img': 'Ui__Active_Bg_left_2',
        'detial_img': '',
        'activity_describe': [describe] if describe else [],
        'sort_priority': sort_priority,
        'is_new': True,
        'dayParameter': 0,
        'parameter': parameter,
        'subActRewards': sub_rewards or [],
        'commodies': [],
        'roulette_cfgs': [],
        'targetRewards': target_rewards or [],
        'fundPrice': 0,
        'fundStatus': 0,
        'show_lucky': False,
        'url': '',
        'chargeidentity': '',
        'chargeremain': 0,
    }


def build_s2c_get_activity_data(act_class_type: int) -> bytes:
    """构造 S2C_GetActivityData(1088)；actClassType=4 委托给 battle_data 保持原 VIP 礼包。"""
    if act_class_type == 4:
        return battle_data.build_s2c_get_activity_data(4)

    st = battle_data.PROGRESS_STATE
    claimed = st.get('txActClaimed', {})
    schemas = _get_reward_schemas()
    datas: List[Dict[str, Any]] = []

    if act_class_type == 0:
        # 1. 累计登录送大礼 (type=0)
        login_subs = []
        for idx, sid in enumerate([0, 1, 2, 3, 4], start=1):
            sc = schemas.get(sid, {'name': f'累计登录{idx}天', 'tips': '3|-1|50000'})
            key = f'4115_{sid}'
            flag = FLAG_HAVE_DRAW if claimed.get(key) else (FLAG_CAN_DRAW if idx <= int(st.get('sevenDayLoginDays', 1)) else FLAG_NOT_FINISH)
            login_subs.append(_build_sub_reward_cfg(sid, 0, sc['name'], sc['tips'], flag, param1=idx))
        datas.append(_make_tx_activity(
            entry=4115,
            unid=2104221466,
            act_type=0,
            name='累计登录送大礼',
            brief='每日登录领取豪华奖励',
            describe='活动期间累计登录即可领取丰厚金币、道具奖励！',
            sort_priority=10,
            sub_rewards=login_subs,
        ))

        # 2. 累计充值送好礼 (type=3)
        total_yuan = int(st.get('totalRechargeYuan', 0))
        charge_subs = []
        for sid, req_yuan in [(6082, 6), (6083, 30), (6084, 98), (6085, 198)]:
            sc = schemas.get(sid, {'name': f'累计充值{req_yuan}元', 'tips': '2|-1|200'})
            key = f'4113_{sid}'
            flag = FLAG_HAVE_DRAW if claimed.get(key) else (FLAG_CAN_DRAW if total_yuan >= req_yuan else FLAG_NOT_FINISH)
            charge_subs.append(_build_sub_reward_cfg(sid, 3, sc['name'], sc['tips'], flag, param1=req_yuan))
        datas.append(_make_tx_activity(
            entry=4113,
            unid=2104221464,
            act_type=3,
            name='累计充值送好礼',
            brief='累计充值达标领好礼',
            describe='活动期间累计充值达到指定额度即可领取对应豪礼！',
            sort_priority=9,
            sub_rewards=charge_subs,
            parameter=total_yuan,
        ))

        # 3. 符石累计消耗 (type=9)
        consume_subs = []
        for sid, req_stone in [(5863, 1000), (5864, 5000), (5865, 15000)]:
            sc = schemas.get(sid, {'name': f'累计消耗{req_stone}符石', 'tips': '3|-1|100000'})
            key = f'4114_{sid}'
            flag = FLAG_HAVE_DRAW if claimed.get(key) else FLAG_CAN_DRAW
            consume_subs.append(_build_sub_reward_cfg(sid, 9, sc['name'], sc['tips'], flag, param1=req_stone))
        datas.append(_make_tx_activity(
            entry=4114,
            unid=2104221465,
            act_type=9,
            name='符石累计消耗',
            brief='消耗符石返还超值道具',
            describe='活动期间累计消耗符石达到指定数量即可领取超值返利！',
            sort_priority=8,
            sub_rewards=consume_subs,
        ))

    elif act_class_type == 5:
        # 主城核心入口活动：首充(4119, type=36)、新服目标(4117, type=35)、超值返利(4118, type=34)
        datas.append(_make_tx_activity(
            entry=4119,
            unid=2104221470,
            act_type=36,
            name='首充',
            brief='首充送超强英雄',
            describe='首充任意金额即可领取超值豪华大礼！',
            sort_priority=5,
        ))
        datas.append(_make_tx_activity(
            entry=4117,
            unid=2104221468,
            act_type=35,
            name='新服目标',
            brief='完成新服目标领好礼',
            describe='完成指定成长目标即可领取大量资源！',
            sort_priority=4,
        ))
        datas.append(_make_tx_activity(
            entry=4118,
            unid=2104221469,
            act_type=34,
            name='超值返利',
            brief='连续充值返利',
            describe='连续充值每日领取丰厚返利！',
            sort_priority=3,
        ))

    out = fastbuf_auto.encode_class('S2C_GetActivityData', {
        'result': 0,
        'actClassType': act_class_type,
        'datas': datas,
    })
    return codec.Frame(opcode=1088, payload=out).pack()


def build_s2c_draw_activity_prize(payload: bytes) -> bytes:
    """处理 C2S_DrawActivityPrize(1129) 领取活动子项奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()
    sub_entry = r.i32()
    _count = r.i32()

    st = battle_data.PROGRESS_STATE
    claimed = st.setdefault('txActClaimed', {})
    claimed[f'{act_entry}_{sub_entry}'] = True

    sc = _get_reward_schemas().get(sub_entry, {})
    raw_rewards = _parse_tips_rewards(sc.get('tips', '')) or [(2, -1, 50000)]
    rewards: List[Tuple[int, int, int]] = []
    for t, e, c in raw_rewards:
        if t == 0 and e == 3294:
            rewards.append((2, -1, c))
        elif t in (0, 3) and e > 0:
            rewards.append((4, e, c))
        else:
            rewards.append((t, e, c))
    granted = _grant_affix_rewards(rewards, save=True)

    uni_rewards = [
        {'type': t, 'entry': e, 'count': c}
        for t, e, c in raw_rewards
    ]
    act_type = 0
    if act_entry == 4113:
        act_type = 3
    elif act_entry == 4114:
        act_type = 9

    out = fastbuf_auto.encode_class('S2C_DrawActivityPrize', {
        'result': 0,
        'activity_type': act_type,
        'activity_entry': act_entry,
        'subEntry': sub_entry,
        'phyForce': int(st.get('phyForce', 120)),
        'flag': FLAG_HAVE_DRAW,
        'rewards': uni_rewards,
        'final_rewards': {
            'newCardList': granted['cards'],
            'item': granted['items'],
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
        },
        'can_draw_count': 0,
    })
    return codec.Frame(opcode=1136, payload=out).pack()


_CONTINUE_CHARGE_TIERS = 7


def _ensure_continue_charge_state() -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    cc = st.setdefault('continueCharge', {'count': 0, 'claimed': []})
    if not isinstance(cc, dict):
        cc = {'count': 0, 'claimed': []}
        st['continueCharge'] = cc
    cc.setdefault('count', 0)
    cc.setdefault('claimed', [])
    return cc


def build_s2c_get_continue_charge_state(payload: bytes) -> bytes:
    """处理 C2S_GetContinueChargeState(4754 -> 4755) 查询超值连充各档状态。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _act_id = r.i32()

    cc = _ensure_continue_charge_state()
    count = int(cc.get('count', 0))
    claimed = set(int(x) for x in cc.get('claimed', []))
    flags: List[int] = []
    for idx in range(_CONTINUE_CHARGE_TIERS):
        if idx in claimed:
            flags.append(3)  # E_UNIREWARD_FLAG_HAVE_DRAW
        elif idx < count:
            flags.append(2)  # E_UNIREWARD_FLAG_CAN_DRAW
        else:
            flags.append(1)  # E_UNIREWARD_FLAG_NOT_FINISH

    out = fastbuf_auto.encode_class('S2C_GetContinueChargeState', {
        'result': 0,
        'chargeState': flags,
    })
    return codec.Frame(opcode=4755, payload=out).pack()


def build_s2c_get_continue_charge_rewards(payload: bytes) -> bytes:
    """处理 C2S_GetContinueChargeRewards(4756) 领取超值返利奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    _act_id = r.i32()
    index_id = r.i32()

    cc = _ensure_continue_charge_state()
    claimed = cc.setdefault('claimed', [])
    if index_id not in claimed:
        claimed.append(index_id)

    st = battle_data.PROGRESS_STATE
    granted = _grant_affix_rewards([(2, -1, 100), (4, 2422, 1)], save=True)
    out = fastbuf_auto.encode_class('S2C_GetContinueChargeRewards', {
        'result': 0,
        'indexId': index_id,
        'level': int(st.get('level', 1)),
        'exp': int(st.get('exp', 0)),
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': [],
    })
    return codec.Frame(opcode=4757, payload=out).pack()


def on_pay_continue_charge_settled(goods_id: str, buy_count: int = 1) -> None:
    """连充直购(locojoy.wechat.charge.continue.sys.*)结算后递增连充次数。"""
    if 'charge.continue.sys.' in goods_id:
        cc = _ensure_continue_charge_state()
        cc['count'] = min(_CONTINUE_CHARGE_TIERS, int(cc.get('count', 0)) + max(1, int(buy_count)))


battle_data.set_pay_settled_callback(on_pay_continue_charge_settled)


# ---------------------------------------------------------------------------
# 乐动活动、限时礼包与红点
# ---------------------------------------------------------------------------
def _build_locojoy_activity_items() -> List[Dict[str, Any]]:
    """构造乐动活动列表（对应 locojoy_active_config.tsv.bytes 中福利相关活动）。"""
    _create_t, server_start = _ensure_server_timestamps()
    specs = [
        (0, 2, '-1'),    # 累充返利 (ChargeRebatePanel)
        (5, 0, '0'),     # 签到基金 (SignInFundsPanel)
        (6, 0, '8|16'),  # 私人订制 (PrivateCustomizePanel)
        (7, 0, '0|3'),   # 英雄星级 (HeroGiftPanel)
        (8, 0, '0|5'),   # 英雄品质 (HeroGiftPanel)
        (9, 0, '0|5'),   # 超值召唤礼包 (SuperSummoningGift)
    ]
    return [
        {
            'entry': entry,
            'enable': True,
            'type': act_type,
            'notice_time': server_start,
            'notice_duration': 0,
            'start_time': server_start,
            'duration': 30 * 86400,
            'stop_showtime': 0,
            'sub_entry': sub_entry,
            'activity_describe': '',
        }
        for entry, act_type, sub_entry in specs
    ]


def build_s2c_locojoy_activity_info() -> bytes:
    """构造 S2C_LocojoyActivityInfo(4887) 应答。"""
    payload = fastbuf_auto.encode_class('S2C_LocojoyActivityInfo', {
        'result': 0,
        'items': _build_locojoy_activity_items(),
    })
    return codec.Frame(opcode=4887, payload=payload).pack()


def build_s2c_get_time_limit_gift_info() -> bytes:
    """构造 S2C_GetTimeLimitGiftInfo(5240) 应答。"""
    payload = fastbuf_auto.encode_class('S2C_GetTimeLimitGiftInfo', {
        'result': 0,
        'items': [],
    })
    return codec.Frame(opcode=5240, payload=payload).pack()


def build_s2c_get_limit_gift_state() -> bytes:
    """构造 S2C_GetLimitGiftState(4737) 应答。"""
    payload = fastbuf_auto.encode_class('S2C_GetLimitGiftState', {
        'result': 0,
        'items': [],
    })
    return codec.Frame(opcode=4737, payload=payload).pack()


def build_s2c_get_new_reward_flag() -> bytes:
    """构造 S2C_GetNewRewardFlag(1138) 红点状态应答。"""
    payload = fastbuf_auto.encode_class('S2C_GetNewRewardFlag', {
        'result': 0,
        'flag': 1,
    })
    return codec.Frame(opcode=1138, payload=payload).pack()


def build_user_activity_fields() -> Dict[str, Any]:
    """生成 S2C_GetUserInfo.userInfo 所需的全部主城入口状态字段。"""
    create_t, server_start = _ensure_server_timestamps()
    st = battle_data.PROGRESS_STATE
    fc_state = _build_first_charge_state_dict()
    days = max(1, min(7, int(st.get('sevenDayLoginDays', 1))))
    mark = int(st.get('sevenDayLoginMark', 0))

    return {
        'createTime': create_t,
        'server_start_time': server_start,
        'fristChargeTime': int(fc_state['firstChargeTime']),
        'first_charge_state': fc_state,
        'login_gift_daynum': days,
        'login_gift_mark': mark,
        'new_server_gift': _build_new_server_gift_dict(),
        'war_order_open_mark': True,
        'limit_gift_state': {'items': []},
        'items': _build_locojoy_activity_items(),
    }
