"""主城顶部「活动」页（ActivePanel / ActivityClassType 0~5）完整协议与配置模块。

依据 il2cpp/dump.cs (ActivityClassType, ActivityType, ActivePanel, TxActivityData)
与官方配置表 tencent_activity_config.tsv.bytes 等构建，独立于 activity_data.py /
battle_data.py / welfare_data.py。
"""
import os
import random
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
FLAG_TODAY_HAVE_DRAW = 4
FLAG_ACTIVITY_END = 5
FLAG_COUNT_ZERO = 6

# 默认展示的主城活动列表（对应 tencent_activity_config.tsv.bytes 中的真实 entry）
COMMON_ACTIVITY_ENTRIES: List[int] = [
    6818,  # 累计登录送大礼 (type=0)
    6827,  # 单日充值送好礼 (type=3)
    6830,  # 累计充值送好礼 (type=3)
    4114,  # 符石累计消耗 (type=9)
    6825,  # 节日装备特卖礼包 (type=4)
    6824,  # 节日商人 (type=4)
    6822,  # 节日兑换活动 (type=12)
    6832,  # 太古水晶兑换活动 (type=12)
    6833,  # 万用徽章兑换活动 (type=12)
    4145,  # 英雄碎片老虎机 (type=25)
    4011,  # 聚宝盆 / 招财猫 (type=26)
    6841,  # 金币积分转盘 (type=27)
    6840,  # 嘉年华转盘 (type=33)
    6843,  # 节日购买体力送大礼 (type=23)
    3721,  # 新卡牌培养送大礼 (type=1)
    6804,  # 副本金币翻4倍 (type=2)
    6807,  # 精英副本英雄碎片掉落翻倍 (type=2)
    6812,  # 地下城掉落翻倍 (type=2)
    3526,  # 体力购买8折 (type=17)
    3671,  # 体力购买次数+4 (type=8)
    6817,  # 活动公告 (type=11)
]

SPECIAL_ACTIVITY_ENTRIES: List[int] = [
    4144,  # 【新服】累计充值送豪礼 (type=3)
    4138,  # 【新服】冲级送大礼 (type=23)
    4145,  # 英雄碎片老虎机 (type=25)
    6840,  # 嘉年华转盘 (type=33)
]

PLAYER_BACK_ENTRIES: List[int] = [3160, 3161, 3162]
ZNQ_ENTRIES: List[int] = [4003, 4012, 4042, 4013, 4046]

_CACHE: Dict[str, Any] = {}


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def _split_pipe_ints(spec: str) -> List[int]:
    if not spec or spec.strip() in ('', '-1'):
        return []
    out: List[int] = []
    for part in spec.split('|'):
        part = part.strip()
        if part and part.lstrip('-').isdigit():
            v = int(part)
            if v >= 0:
                out.append(v)
    return out


def _read_tsv_dict(filename: str) -> Dict[int, List[str]]:
    """读取 TSV 配置表并按首列 entry(int) 建立缓存索引。"""
    if filename in _CACHE:
        return _CACHE[filename]
    path = os.path.join(_TSV_DIR, filename)
    table: Dict[int, List[str]] = {}
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.readline()
            for line in f:
                line = line.rstrip('\r\n')
                if not line:
                    continue
                cols = line.split('\t')
                if cols and cols[0].strip().lstrip('-').isdigit():
                    table[int(cols[0].strip())] = cols
    _CACHE[filename] = table
    return table


def _get_col(cols: List[str], idx: int, default: str = '') -> str:
    return cols[idx].strip() if idx < len(cols) else default


def _parse_tips_rewards(spec: str) -> List[Tuple[int, int, int]]:
    """从 tips_describe 回退解析 'affixType|entry|count#...' 奖励。"""
    out: List[Tuple[int, int, int]] = []
    if not spec or spec.strip() in ('', '-1'):
        return out
    for seg in spec.split('#'):
        parts = seg.strip().split('|')
        if len(parts) >= 3 and parts[0].strip().lstrip('-').isdigit():
            atype = _to_int(parts[0], -1)
            rid = _to_int(parts[1], -1)
            rcnt = _to_int(parts[2], 0)
            if atype in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14) and rcnt > 0:
                out.append((atype, rid, rcnt))
    return out


def _resolve_schema_rewards(schema_entry: int) -> List[Tuple[int, int, int]]:
    """依据 tencent_reward_schema_config -> tencent_reward_pool_config 解析真实奖励。"""
    schemas = _read_tsv_dict('tencent_reward_schema_config.tsv.bytes')
    pools = _read_tsv_dict('tencent_reward_pool_config.tsv.bytes')
    sc = schemas.get(schema_entry)
    if not sc:
        return []

    out: List[Tuple[int, int, int]] = []
    pool_ids = _split_pipe_ints(_get_col(sc, 3))
    for pid in pool_ids:
        p = pools.get(pid)
        if not p:
            continue
        rtype = _to_int(_get_col(p, 1, '-1'), -1)
        rid = _to_int(_get_col(p, 2, '-1').split('|')[0], -1)
        rcnt = _to_int(_get_col(p, 3, '0').split('|')[0], 0)
        if rtype >= 0 and rcnt > 0:
            out.append((rtype, rid, rcnt))

    if not out:
        out = _parse_tips_rewards(_get_col(sc, 6))
    return out


def _get_schema_meta(schema_entry: int, fallback_name: str = '') -> Tuple[str, str, str]:
    """返回奖励方案的 (name, describe, tips_describe)。"""
    schemas = _read_tsv_dict('tencent_reward_schema_config.tsv.bytes')
    sc = schemas.get(schema_entry)
    if not sc:
        return (fallback_name or f'奖励{schema_entry}', '', '3|-1|50000')
    name = _get_col(sc, 4) or fallback_name or f'奖励{schema_entry}'
    desc = _get_col(sc, 5)
    tips = _get_col(sc, 6) or '3|-1|50000'
    return (name, desc, tips)


def _grant_affix_rewards(
    rewards: List[Tuple[int, int, int]],
    multiplier: int = 1,
    save: bool = True,
) -> Dict[str, Any]:
    """将 (AffixType, entry, count) 奖励发放到 PROGRESS_STATE 并返回最新数值。"""
    st = battle_data.PROGRESS_STATE
    mult = max(1, int(multiplier))
    add_gold = 0
    add_stone = 0
    add_phy = 0
    add_exp = 0
    add_courage = 0
    items_added: List[Dict[str, int]] = []

    for atype, rid, raw_cnt in rewards:
        cnt = int(raw_cnt) * mult
        if cnt <= 0:
            continue
        # AffixType: 3=Gold, 4/7/8=Stone, 5=Courage, 6=Eq/Exp, 9=PhyForce, 0/14=Card/Item
        if atype == 3 or (atype in (0, 14) and rid == 3294):
            add_gold += cnt
        elif atype in (4, 7, 8) or (atype in (0, 14) and rid == 3295):
            add_stone += cnt
        elif atype == 9:
            add_phy += cnt
        elif atype == 5:
            add_courage += cnt
        elif atype == 6:
            add_exp += cnt
        elif rid > 0:
            new_num = battle_data.add_item(rid, cnt, save=False)
            items_added.append({'entry': rid, 'num': new_num, 'diff': cnt})

    if add_gold:
        st['gold'] = int(st.get('gold', 100000)) + add_gold
    if add_stone:
        st['stone'] = int(st.get('stone', 10000)) + add_stone
    if add_phy:
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
    if add_courage:
        st['courage'] = int(st.get('courage', 0)) + add_courage
    if add_exp:
        st['exp'] = int(st.get('exp', 0)) + add_exp
    if save:
        battle_data.save_progress(st)

    return {
        'addGold': add_gold,
        'addStone': add_stone,
        'addPhyForce': add_phy,
        'addExp': add_exp,
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'exp': int(st.get('exp', 0)),
        'courage': int(st.get('courage', 0)),
        'items': items_added,
    }


def _to_universial_reward(granted: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'newCardList': [],
        'item': granted['items'],
        'gold': granted['gold'],
        'addGold': granted['addGold'],
        'stone': granted['stone'],
        'addStone': granted['addStone'],
        'phyForce': granted['phyForce'],
        'addPhyForce': granted['addPhyForce'],
        'courage': granted['courage'],
        'exp': granted['exp'],
        'addExp': granted['addExp'],
        'nlevel': int(battle_data.PROGRESS_STATE.get('level', 1)),
    }


def _to_final_reward(granted: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'newCardList': [],
        'item': granted['items'],
        'gold': granted['gold'],
        'stone': granted['stone'],
        'phyForce': granted['phyForce'],
        'courage': granted['courage'],
    }


def _build_sub_reward_cfg(
    sub_entry: int,
    act_type: int,
    name: str,
    describe: str,
    tips: str,
    flag: int,
    param1: int = 0,
    param2: int = 0,
    can_draw_count: int = 1,
    remain_num: int = 1,
    exchange_needs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        'entry': sub_entry,
        'type': act_type,
        'flag': flag,
        'exchangeNeedConfig': exchange_needs or [],
        'name': name,
        'describe': describe,
        'tips_describe': tips,
        'subTimeEnable': False,
        'start_time': 0,
        'duration': 0,
        'cd_time': 0,
        'can_draw_count': can_draw_count if flag == FLAG_CAN_DRAW else 0,
        'draw_level_limit': 1,
        'is_lv_up_activity': False,
        'param1': param1,
        'param2': param2,
        'baccumulation': False,
        'drivertype': -1,
        'remainNum': remain_num if flag == FLAG_CAN_DRAW else 0,
    }


def _today_str() -> str:
    return time.strftime('%Y-%m-%d')


def _get_daily_recharge_yuan(st: Dict[str, Any]) -> int:
    """获取今日累计充值金额（元）；跨天自动归零。"""
    today = _today_str()
    if st.get('dailyRechargeDate') == today:
        return int(st.get('dailyRechargeYuan', 0))
    total = 0
    # 兼容仅有 rechargeHistory 而无 dailyRechargeYuan 的存档
    for rec in st.get('rechargeHistory', []):
        ts = int(rec.get('time', 0))
        if ts > 0 and time.strftime('%Y-%m-%d', time.localtime(ts)) == today:
            total += int(rec.get('yuan', 0))
    return total


def _get_daily_stone_consumed(st: Dict[str, Any]) -> int:
    if st.get('dailyStoneConsumedDate') == _today_str():
        return int(st.get('dailyStoneConsumed', 0))
    return 0


def _record_stone_consumed(st: Dict[str, Any], amount: int) -> None:
    if amount <= 0:
        return
    st['totalStoneConsumed'] = int(st.get('totalStoneConsumed', 0)) + amount
    today = _today_str()
    if st.get('dailyStoneConsumedDate') != today:
        st['dailyStoneConsumedDate'] = today
        st['dailyStoneConsumed'] = amount
    else:
        st['dailyStoneConsumed'] = int(st.get('dailyStoneConsumed', 0)) + amount


def _build_sub_rewards_for_activity(act_entry: int, act_type: int, sub_ids: List[int]) -> Tuple[List[Dict[str, Any]], int, int]:
    """根据活动类型与 sub_activity 列表构造 subActRewards 与 (parameter, dayParameter)。"""
    st = battle_data.PROGRESS_STATE
    claimed = st.get('txActClaimed', {})
    subs: List[Dict[str, Any]] = []
    main_param = 0
    day_param = max(1, int(st.get('sevenDayLoginDays', 1)))

    if act_type == 0:  # 累计登录
        login_tbl = _read_tsv_dict('tencent_login_config.tsv.bytes')
        days = max(1, int(st.get('sevenDayLoginDays', 1)))
        main_param = days
        day_param = days
        for sid in sub_ids:
            row = login_tbl.get(sid)
            if not row:
                continue
            req_day = max(1, _to_int(_get_col(row, 20), 1))
            schema_id = _to_int(_get_col(row, 24), sid)
            name, desc, tips = _get_schema_meta(schema_id, f'累计登录{req_day}天')
            is_claimed = bool(claimed.get(f'{act_entry}_{sid}'))
            flag = FLAG_HAVE_DRAW if is_claimed else (FLAG_CAN_DRAW if days >= req_day else FLAG_NOT_FINISH)
            subs.append(_build_sub_reward_cfg(sid, act_type, name, desc, tips, flag, param1=req_day))

    elif act_type in (3, 9):  # 充值 / 消耗
        cc_tbl = _read_tsv_dict('tencent_charge_consume_config.tsv.bytes')
        total_yuan = int(st.get('totalRechargeYuan', 0))
        daily_yuan = _get_daily_recharge_yuan(st)
        stone_consumed = int(st.get('totalStoneConsumed', 0))
        daily_stone = _get_daily_stone_consumed(st)
        main_param = total_yuan if act_type == 3 else stone_consumed
        day_param = daily_yuan if act_type == 3 else daily_stone
        for sid in sub_ids:
            row = cc_tbl.get(sid)
            if not row:
                continue
            counting_type = _to_int(_get_col(row, 15), 4)
            req_val = max(1, _to_int(_get_col(row, 16), 1))
            schema_id = _to_int(_get_col(row, 20), sid)
            name, desc, tips = _get_schema_meta(schema_id, f'达标{req_val}')
            is_claimed = bool(claimed.get(f'{act_entry}_{sid}'))
            if act_type == 3:
                cur_val = daily_yuan if counting_type == 1 else total_yuan
                reached = cur_val >= req_val
            else:
                cur_val = daily_stone if counting_type == 1 else stone_consumed
                reached = cur_val >= req_val or act_entry == 4114
            flag = FLAG_HAVE_DRAW if is_claimed else (FLAG_CAN_DRAW if reached else FLAG_NOT_FINISH)
            subs.append(_build_sub_reward_cfg(sid, act_type, name, desc, tips, flag, param1=req_val))

    elif act_type == 1:  # 条件培养奖励
        cond_tbl = _read_tsv_dict('tencent_condition_reward_config.tsv.bytes')
        for sid in sub_ids:
            row = cond_tbl.get(sid)
            if not row:
                continue
            param1 = _to_int(_get_col(row, 15), 1)
            schema_id = _to_int(_get_col(row, 19), sid) if len(row) > 19 else sid
            name, desc, tips = _get_schema_meta(schema_id, f'培养目标{sid}')
            is_claimed = bool(claimed.get(f'{act_entry}_{sid}'))
            flag = FLAG_HAVE_DRAW if is_claimed else FLAG_CAN_DRAW
            subs.append(_build_sub_reward_cfg(sid, act_type, name, desc, tips, flag, param1=param1))

    elif act_type == 12:  # 收集兑换
        ex_tbl = _read_tsv_dict('tencent_collect_exchange_config.tsv.bytes')
        ex_counts = st.get('txExchangeCount', {})
        items_bag = st.get('items', {})
        for sid in sub_ids:
            row = ex_tbl.get(sid)
            if not row:
                continue
            needs: List[Dict[str, Any]] = []
            can_exchange = True
            max_times = 999
            for base_idx in (14, 18, 22):
                ctype = _to_int(_get_col(row, base_idx, '-1'), -1)
                cid = _to_int(_get_col(row, base_idx + 1, '-1'), -1)
                ccnt = _to_int(_get_col(row, base_idx + 2, '0'), 0)
                cdel = _get_col(row, base_idx + 3, '1') in ('1', 'true', 'True')
                if ctype >= 0 and ccnt > 0:
                    needs.append({
                        'affixType': ctype,
                        'collectId': cid,
                        'collectCount': ccnt,
                        'exchageDel': cdel,
                    })
                    owned = _get_owned_count(ctype, cid, st, items_bag)
                    if owned < ccnt:
                        can_exchange = False
                    max_times = min(max_times, owned // ccnt)

            schema_id = _to_int(_get_col(row, 26), sid)
            total_limit = _to_int(_get_col(row, 28), -1)
            used = int(ex_counts.get(f'{act_entry}_{sid}', 0))
            remain = (total_limit - used) if total_limit > 0 else 99
            if total_limit > 0 and remain <= 0:
                flag = FLAG_HAVE_DRAW
                remain = 0
            elif can_exchange:
                flag = FLAG_CAN_DRAW
                remain = min(remain, max(1, max_times))
            else:
                flag = FLAG_NOT_FINISH
                remain = max(0, remain)

            name, desc, tips = _get_schema_meta(schema_id, f'兑换{sid}')
            subs.append(_build_sub_reward_cfg(
                sid, act_type, name, desc, tips, flag,
                can_draw_count=max(0, remain), remain_num=max(0, remain),
                exchange_needs=needs,
            ))

    elif act_type == 23:  # 全服/体力购买/冲级类活动
        all_tbl = _read_tsv_dict('tencent_allserver_active_config.tsv.bytes')
        lv = int(st.get('level', 1))
        for sid in sub_ids:
            row = all_tbl.get(sid)
            if not row:
                continue
            cond_type = _to_int(_get_col(row, 1), 0)
            param1 = max(1, _to_int(_get_col(row, 4), 1))
            schema_id = _to_int(_get_col(row, 22), sid) if len(row) > 22 else sid
            name, desc, tips = _get_schema_meta(schema_id, f'目标{param1}')
            is_claimed = bool(claimed.get(f'{act_entry}_{sid}'))
            reached = (lv >= param1) if cond_type == 1 else True
            flag = FLAG_HAVE_DRAW if is_claimed else (FLAG_CAN_DRAW if reached else FLAG_NOT_FINISH)
            subs.append(_build_sub_reward_cfg(sid, act_type, name, desc, tips, flag, param1=param1))

    return subs, main_param, day_param


def _get_owned_count(affix_type: int, item_id: int, st: Dict[str, Any], items_bag: Dict[str, Any]) -> int:
    if affix_type == 3:
        return int(st.get('gold', 0))
    if affix_type in (4, 7, 8):
        return int(st.get('stone', 0))
    if affix_type == 9:
        return int(st.get('phyForce', 0))
    if item_id > 0:
        return int(items_bag.get(str(item_id), 0))
    return 0


def _build_commodity(cid: int) -> Optional[Dict[str, Any]]:
    """根据 tencent_store_config.tsv.bytes 构造 TencentStoreCommodity。

    注意：客户端 Act_Pres_Reward::ChickNum / SetPresentBuyStateInfo 将
    purchaseCountOfDay / purchaseCount / serverPurCntOfDay / serverPurCnt
    视为「剩余可购买次数」（-1 表示不限购，0 表示已售罄/已达上限）。
    """
    store_tbl = _read_tsv_dict('tencent_store_config.tsv.bytes')
    row = store_tbl.get(cid)
    if not row:
        return None

    cost_gold = max(0, _to_int(_get_col(row, 1), 0))
    price_str = _get_col(row, 2, '0')
    cost_stone = max(0, _to_int(price_str.split('|')[0], 0))
    old_stone = max(cost_stone, _to_int(_get_col(row, 3), cost_stone))
    day_limit = _to_int(_get_col(row, 18), -1)
    total_limit = _to_int(_get_col(row, 19), -1)
    srv_total_limit = _to_int(_get_col(row, 20), -1)
    srv_day_limit = _to_int(_get_col(row, 21), -1)
    schema_id = _to_int(_get_col(row, 22), cid)

    bought_map = battle_data.PROGRESS_STATE.get('txStoreBought', {})
    rec = bought_map.get(str(cid), {})
    bought_total = int(rec.get('total', 0))
    bought_day = int(rec.get('day', 0)) if rec.get('dayDate', _today_str()) == _today_str() else 0

    remain_day = max(0, day_limit - bought_day) if day_limit > 0 else -1
    remain_total = max(0, total_limit - bought_total) if total_limit > 0 else -1
    remain_srv_day = srv_day_limit if srv_day_limit > 0 else -1
    remain_srv_total = srv_total_limit if srv_total_limit > 0 else -1

    sold_out = (total_limit > 0 and remain_total <= 0) or (day_limit > 0 and remain_day <= 0)
    flag = FLAG_HAVE_DRAW if sold_out else FLAG_CAN_DRAW
    name, desc, tips = _get_schema_meta(schema_id, f'特卖礼包{cid}')

    return {
        'commodityId': cid,
        'flag': flag,
        'costStone': cost_stone,
        'costGold': cost_gold,
        'oldStonePrice': old_stone,
        'purchaseCountOfDay': remain_day,
        'purchaseCount': remain_total,
        'serverPurCntOfDay': remain_srv_day,
        'serverPurCnt': remain_srv_total,
        'name': name,
        'describe': desc,
        'tips_describe': tips,
        'subTimeEnable': False,
        'start_time': 0,
        'duration': 0,
        'cd_time': 0,
        'offlineexp': 0,
        'stone_price_config': price_str if '|' in price_str else '',
    }


def _get_roulette_slots_with_weights(act_type: int, sub_ids: List[int]) -> List[Tuple[Dict[str, Any], int]]:
    """返回转盘活动（type=20/24/27/33）的 (TcActRoulette, weight) 列表。"""
    slots: List[Tuple[Dict[str, Any], int]] = []
    if act_type == 33:
        gift_tbl = _read_tsv_dict('tencent_rotate_gift_config.tsv.bytes')
        gid = sub_ids[0] if sub_ids else 0
        row = gift_tbl.get(gid) or gift_tbl.get(0)
        if row:
            for idx in range(2, min(len(row), 14)):
                parts = row[idx].split('|')
                if len(parts) >= 3:
                    weight = max(1, _to_int(parts[3], 100) if len(parts) >= 4 else 100)
                    slots.append(({
                        'affixType': _to_int(parts[0], 14),
                        'parameter1': _to_int(parts[1], -1),
                        'parameter2': _to_int(parts[2], 1),
                    }, weight))
    else:
        roul_tbl = _read_tsv_dict('tencent_roulette_config.tsv.bytes')
        rid = sub_ids[0] if sub_ids else 0
        if act_type == 27:
            rel_tbl = _read_tsv_dict('tencent_score_roul_rel_config.tsv.bytes')
            rel = rel_tbl.get(rid)
            if rel:
                sub_rids = _split_pipe_ints(_get_col(rel, 1))
                if sub_rids:
                    rid = sub_rids[0]
        elif act_type in (20, 24):
            rel_tbl = _read_tsv_dict('tencent_roulette_rel_config.tsv.bytes')
            rel = rel_tbl.get(rid)
            if rel:
                sub_rids = _split_pipe_ints(_get_col(rel, 1))
                if sub_rids:
                    rid = sub_rids[0]
        row = roul_tbl.get(rid) or roul_tbl.get(0)
        if row:
            for slot in range(8):
                base = 1 + slot * 4
                if base + 2 < len(row):
                    weight = max(0, _to_int(row[base + 3], 100) if base + 3 < len(row) else 100)
                    slots.append(({
                        'affixType': _to_int(row[base], 14),
                        'parameter1': _to_int(row[base + 1], -1),
                        'parameter2': _to_int(row[base + 2], 1),
                    }, weight))
    return slots


def _build_roulette_cfgs(act_type: int, sub_ids: List[int]) -> List[Dict[str, Any]]:
    """为转盘活动（type=20/24/27/33）构造 TcActRoulette 展示列表。"""
    return [cfg for cfg, _w in _get_roulette_slots_with_weights(act_type, sub_ids)]


def _pick_weighted_roulette_slot(act_type: int, sub_ids: List[int]) -> Dict[str, Any]:
    """按配置表权重随机抽取一个转盘格子。"""
    slots = _get_roulette_slots_with_weights(act_type, sub_ids)
    if not slots:
        return {'affixType': 3, 'parameter1': -1, 'parameter2': 100000}
    cfgs = [c for c, _w in slots]
    weights = [w if w > 0 else 1 for _c, w in slots]
    if sum(w for _c, w in slots) > 0:
        weights = [max(0, w) for _c, w in slots]
    return random.choices(cfgs, weights=weights, k=1)[0]


def _make_tx_activity_from_row(row: List[str]) -> Dict[str, Any]:
    """将 tencent_activity_config.tsv.bytes 一行转换为 TxActivityData 字典。"""
    entry = _to_int(_get_col(row, 0), 0)
    unid = _to_int(_get_col(row, 1), entry)
    act_type = _to_int(_get_col(row, 4), 0)
    sub_ids = _split_pipe_ints(_get_col(row, 18))
    is_new = _get_col(row, 19, '0') in ('1', 'true', 'True')
    bg_img = _get_col(row, 20) or 'Ui__Active_Bg_left_2'
    if bg_img == '-1':
        bg_img = 'Ui__Active_Bg_left_2'
    detial_img = _get_col(row, 21)
    if detial_img == '-1':
        detial_img = ''
    show_use_pic = _get_col(row, 22, '0') in ('1', 'true', 'True')
    sort_priority = _to_int(_get_col(row, 23), 1)
    name = _get_col(row, 24) or f'活动{entry}'
    brief = _get_col(row, 25) or name
    describes = [
        _get_col(row, idx)
        for idx in (26, 27, 28, 29)
        if _get_col(row, idx) not in ('', '-1')
    ]

    sub_rewards: List[Dict[str, Any]] = []
    commodies: List[Dict[str, Any]] = []
    roulette_cfgs: List[Dict[str, Any]] = []
    main_param = 0
    day_param = max(1, int(battle_data.PROGRESS_STATE.get('sevenDayLoginDays', 1)))

    if act_type == 4:
        for cid in sub_ids:
            c = _build_commodity(cid)
            if c is not None:
                commodies.append(c)
    elif act_type in (20, 24, 27, 33):
        roulette_cfgs = _build_roulette_cfgs(act_type, sub_ids)
    else:
        sub_rewards, main_param, day_param = _build_sub_rewards_for_activity(entry, act_type, sub_ids)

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
        'show_use_pic': show_use_pic,
        'background_img': bg_img,
        'detial_img': detial_img,
        'activity_describe': describes or [brief],
        'sort_priority': sort_priority,
        'is_new': is_new,
        'dayParameter': day_param,
        'parameter': main_param,
        'subActRewards': sub_rewards,
        'commodies': commodies,
        'roulette_cfgs': roulette_cfgs,
        'targetRewards': [],
        'fundPrice': 0,
        'fundStatus': 0,
        'show_lucky': False,
        'url': '',
        'chargeidentity': '',
        'chargeremain': 0,
    }


def _make_main_entry_activities() -> List[Dict[str, Any]]:
    """actClassType=5 主城入口活动（首充/新服目标/超值返利）。"""
    now = int(time.time())
    specs = [
        (4119, 2104221470, 36, '首充', '首充送超强英雄', '首充任意金额即可领取超值豪华大礼！', 5),
        (4117, 2104221468, 35, '新服目标', '完成新服目标领好礼', '完成指定成长目标即可领取大量资源！', 4),
        (4118, 2104221469, 34, '超值返利', '连续充值返利', '连续充值每日领取丰厚返利！', 3),
    ]
    return [
        {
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
            'activity_describe': [desc],
            'sort_priority': prio,
            'is_new': True,
            'dayParameter': 0,
            'parameter': 0,
            'subActRewards': [],
            'commodies': [],
            'roulette_cfgs': [],
            'targetRewards': [],
            'fundPrice': 0,
            'fundStatus': 0,
            'show_lucky': False,
            'url': '',
            'chargeidentity': '',
            'chargeremain': 0,
        }
        for entry, unid, act_type, name, brief, desc, prio in specs
    ]


# ---------------------------------------------------------------------------
# 核心协议处理器
# ---------------------------------------------------------------------------
def build_s2c_get_activity_data(act_class_type: int) -> bytes:
    """构造 S2C_GetActivityData(1088)；覆盖 ActivityClassType 0~5。"""
    if act_class_type == 4:
        return battle_data.build_s2c_get_activity_data(4)

    if act_class_type == 5:
        datas = _make_main_entry_activities()
    else:
        entry_map = {
            0: COMMON_ACTIVITY_ENTRIES,
            1: SPECIAL_ACTIVITY_ENTRIES,
            2: PLAYER_BACK_ENTRIES,
            3: ZNQ_ENTRIES,
        }
        act_tbl = _read_tsv_dict('tencent_activity_config.tsv.bytes')
        datas = []
        for entry in entry_map.get(act_class_type, []):
            row = act_tbl.get(entry)
            if row:
                datas.append(_make_tx_activity_from_row(row))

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
    count = max(1, r.i32())

    act_tbl = _read_tsv_dict('tencent_activity_config.tsv.bytes')
    act_row = act_tbl.get(act_entry)
    act_type = _to_int(_get_col(act_row, 4), 0) if act_row else 0

    schema_id = sub_entry
    if act_type == 0:
        row = _read_tsv_dict('tencent_login_config.tsv.bytes').get(sub_entry)
        if row:
            schema_id = _to_int(_get_col(row, 24), sub_entry)
    elif act_type in (3, 9):
        row = _read_tsv_dict('tencent_charge_consume_config.tsv.bytes').get(sub_entry)
        if row:
            schema_id = _to_int(_get_col(row, 20), sub_entry)
    elif act_type == 1:
        row = _read_tsv_dict('tencent_condition_reward_config.tsv.bytes').get(sub_entry)
        if row and len(row) > 19:
            schema_id = _to_int(_get_col(row, 19), sub_entry)
    elif act_type == 23:
        row = _read_tsv_dict('tencent_allserver_active_config.tsv.bytes').get(sub_entry)
        if row and len(row) > 22:
            schema_id = _to_int(_get_col(row, 22), sub_entry)

    st = battle_data.PROGRESS_STATE
    claimed = st.setdefault('txActClaimed', {})
    if claimed.get(f'{act_entry}_{sub_entry}'):
        out = fastbuf_auto.encode_class('S2C_DrawActivityPrize', {
            'result': 1,
            'activity_type': act_type,
            'activity_entry': act_entry,
            'subEntry': sub_entry,
            'phyForce': int(st.get('phyForce', 120)),
            'flag': FLAG_HAVE_DRAW,
            'rewards': [],
            'final_rewards': _to_final_reward({
                'gold': int(st.get('gold', 100000)),
                'stone': int(st.get('stone', 10000)),
                'phyForce': int(st.get('phyForce', 120)),
                'courage': int(st.get('courage', 0)),
                'items': [],
            }),
            'can_draw_count': 0,
        })
        return codec.Frame(opcode=1136, payload=out).pack()
    claimed[f'{act_entry}_{sub_entry}'] = True

    rewards = _resolve_schema_rewards(schema_id) or [(3, -1, 50000)]
    granted = _grant_affix_rewards(rewards, multiplier=count, save=True)

    out = fastbuf_auto.encode_class('S2C_DrawActivityPrize', {
        'result': 0,
        'activity_type': act_type,
        'activity_entry': act_entry,
        'subEntry': sub_entry,
        'phyForce': granted['phyForce'],
        'flag': FLAG_HAVE_DRAW,
        'rewards': [_to_universial_reward(granted)],
        'final_rewards': _to_final_reward(granted),
        'can_draw_count': 0,
    })
    return codec.Frame(opcode=1136, payload=out).pack()


def build_s2c_collect_exchange(payload: bytes) -> bytes:
    """处理 C2S_CollectExchange(1555) 收集兑换活动道具兑换。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()
    sub_entry = r.i32()
    ex_num = max(1, r.i32())

    ex_row = _read_tsv_dict('tencent_collect_exchange_config.tsv.bytes').get(sub_entry)
    if not ex_row:
        out = fastbuf_auto.encode_class('S2C_CollectExchange', {'result': 1})
        return codec.Frame(opcode=1556, payload=out).pack()

    st = battle_data.PROGRESS_STATE
    ex_counts = st.setdefault('txExchangeCount', {})
    prev_used = int(ex_counts.get(f'{act_entry}_{sub_entry}', 0))
    total_limit = _to_int(_get_col(ex_row, 28), -1)
    if total_limit > 0 and prev_used + ex_num > total_limit:
        out = fastbuf_auto.encode_class('S2C_CollectExchange', {'result': 1})
        return codec.Frame(opcode=1556, payload=out).pack()

    items_bag = st.get('items', {})
    needs: List[Tuple[int, int, int, bool]] = []
    for base_idx in (14, 18, 22):
        ctype = _to_int(_get_col(ex_row, base_idx, '-1'), -1)
        cid = _to_int(_get_col(ex_row, base_idx + 1, '-1'), -1)
        ccnt = _to_int(_get_col(ex_row, base_idx + 2, '0'), 0) * ex_num
        cdel = _get_col(ex_row, base_idx + 3, '1') in ('1', 'true', 'True')
        if ctype >= 0 and ccnt > 0:
            if _get_owned_count(ctype, cid, st, items_bag) < ccnt:
                out = fastbuf_auto.encode_class('S2C_CollectExchange', {'result': 1})
                return codec.Frame(opcode=1556, payload=out).pack()
            needs.append((ctype, cid, ccnt, cdel))

    dec_items: List[Dict[str, int]] = []
    for ctype, cid, ccnt, cdel in needs:
        if not cdel:
            continue
        if ctype == 3:
            st['gold'] = max(0, int(st.get('gold', 0)) - ccnt)
        elif ctype in (4, 7, 8):
            st['stone'] = max(0, int(st.get('stone', 0)) - ccnt)
        elif ctype == 9:
            st['phyForce'] = max(0, int(st.get('phyForce', 0)) - ccnt)
        elif cid > 0:
            rem = battle_data.consume_item(cid, ccnt, save=False)
            dec_items.append({'entry': cid, 'num': rem, 'diff': -ccnt})

    ex_counts = st.setdefault('txExchangeCount', {})
    used = int(ex_counts.get(f'{act_entry}_{sub_entry}', 0)) + ex_num
    ex_counts[f'{act_entry}_{sub_entry}'] = used

    total_limit = _to_int(_get_col(ex_row, 28), -1)
    flag = FLAG_HAVE_DRAW if (total_limit > 0 and used >= total_limit) else FLAG_CAN_DRAW

    schema_id = _to_int(_get_col(ex_row, 26), sub_entry)
    rewards = _resolve_schema_rewards(schema_id) or [(3, -1, 10000)]
    granted = _grant_affix_rewards(rewards, multiplier=ex_num, save=True)

    out = fastbuf_auto.encode_class('S2C_CollectExchange', {
        'result': 0,
        'activity_type': 12,
        'activity_entry': act_entry,
        'subEntry': sub_entry,
        'phyForce': granted['phyForce'],
        'flag': flag,
        'param1': used,
        'param2': max(0, total_limit - used) if total_limit > 0 else 99,
        'exchangeDecItems': dec_items,
        'rewards': _to_universial_reward(granted),
    })
    return codec.Frame(opcode=1556, payload=out).pack()


def build_s2c_tx_buy_store_item(payload: bytes) -> bytes:
    """处理 C2S_TXBuyStoreItem(1077)：VIP 礼包委托 battle_data，其余查 tencent_store_config。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    cid = r.i32()
    count = max(1, r.i32())
    _cost_type = r.i32()

    # 若属于 battle_data 管理的 VIP 礼包，直接委托保持完全兼容
    if hasattr(battle_data, '_VIP_GIFT_BY_ID') and cid in battle_data._VIP_GIFT_BY_ID:
        return battle_data.build_s2c_tx_buy_store_item(payload)

    store_tbl = _read_tsv_dict('tencent_store_config.tsv.bytes')
    row = store_tbl.get(cid)
    if not row:
        out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})
        return codec.Frame(opcode=1078, payload=out).pack()

    cost_gold = max(0, _to_int(_get_col(row, 1), 0)) * count
    cost_stone = max(0, _to_int(_get_col(row, 2, '0').split('|')[0], 0)) * count
    day_limit = _to_int(_get_col(row, 18), -1)
    total_limit = _to_int(_get_col(row, 19), -1)

    st = battle_data.PROGRESS_STATE
    bought_map = st.setdefault('txStoreBought', {})
    rec = bought_map.setdefault(str(cid), {'total': 0, 'day': 0, 'dayDate': _today_str()})
    if rec.get('dayDate') != _today_str():
        rec['day'] = 0
        rec['dayDate'] = _today_str()
    if total_limit > 0 and int(rec.get('total', 0)) + count > total_limit:
        out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})
        return codec.Frame(opcode=1078, payload=out).pack()
    if day_limit > 0 and int(rec.get('day', 0)) + count > day_limit:
        out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})
        return codec.Frame(opcode=1078, payload=out).pack()

    if int(st.get('stone', 10000)) < cost_stone or int(st.get('gold', 100000)) < cost_gold:
        out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {'result': 1})
        return codec.Frame(opcode=1078, payload=out).pack()

    st['stone'] = int(st.get('stone', 10000)) - cost_stone
    st['gold'] = int(st.get('gold', 100000)) - cost_gold
    _record_stone_consumed(st, cost_stone)
    rec['total'] = int(rec.get('total', 0)) + count
    rec['day'] = int(rec.get('day', 0)) + count

    schema_id = _to_int(_get_col(row, 22), cid)
    rewards = _resolve_schema_rewards(schema_id) or [(3, -1, 50000)]
    granted = _grant_affix_rewards(rewards, multiplier=count, save=True)
    commodity_info = _build_commodity(cid) or {'commodityId': cid, 'flag': FLAG_HAVE_DRAW}

    out = fastbuf_auto.encode_class('S2C_TXBuyStoreItem', {
        'result': 0,
        'commodityInfo': commodity_info,
        'rewards': [_to_universial_reward(granted)],
        'final_rewards': _to_final_reward(granted),
    })
    return codec.Frame(opcode=1078, payload=out).pack()


# ---------------------------------------------------------------------------
# 老虎机 (type=25) / 招财猫 (type=26) / 积分转盘 (type=27) / 嘉年华转盘 (type=33)
# ---------------------------------------------------------------------------
def _tiger_lottery_items_with_weights() -> List[Tuple[Dict[str, Any], int]]:
    tbl = _read_tsv_dict('tencent_tiger_item_config.tsv.bytes')
    items: List[Tuple[Dict[str, Any], int]] = []
    for eid in sorted(tbl.keys())[:9]:
        row = tbl[eid]
        rtype = _to_int(_get_col(row, 1, '14').split('|')[0], 14)
        rentry = _to_int(_get_col(row, 2, '0').split('|')[0], 0)
        rnum = max(1, _to_int(_get_col(row, 3, '1').split('|')[0], 1))
        prob = max(0, _to_int(_get_col(row, 4, '100'), 100))
        items.append(({'type': rtype, 'num': rnum, 'entry': rentry}, prob))
    return items


def _tiger_lottery_items() -> List[Dict[str, Any]]:
    return [item for item, _p in _tiger_lottery_items_with_weights()]


def _ensure_tiger_state(act_entry: int) -> Dict[str, Any]:
    st = battle_data.PROGRESS_STATE
    tiger_all = st.setdefault('txTigerState', {})
    key = str(act_entry)
    if key not in tiger_all:
        pool = _tiger_lottery_items()
        tiger_all[key] = {
            'change_num': 5,
            'get_num': 3,
            'ticket_num': 5,
            'act_idx': 0,
            'lotterys': pool[:3] if len(pool) >= 3 else pool,
        }
        battle_data.save_progress(st)
    return tiger_all[key]


def build_s2c_get_tiger_lottery_info(payload: bytes) -> bytes:
    """处理 C2S_GetTigerLotteryInfo(4128)。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    pool = _tiger_lottery_items()
    tstate = _ensure_tiger_state(act_entry)
    act_item = pool[tstate['act_idx'] % len(pool)] if pool else {'type': 14, 'num': 1, 'entry': 3353}

    out = fastbuf_auto.encode_class('S2C_GetTigerLotteryInfo', {
        'result': 0,
        'activity_entry': act_entry,
        'change_num': tstate['change_num'],
        'get_num': tstate['get_num'],
        'ticket_num': tstate['ticket_num'],
        'actLottery': act_item,
        'lotterys': tstate['lotterys'],
        'lottery_actives': pool,
    })
    return codec.Frame(opcode=4129, payload=out).pack()


def build_s2c_change_tiger_active_lottery(payload: bytes) -> bytes:
    """处理 C2S_ChangeTigerActiveLottery(4130) 老虎机换一批/改抽。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    pool = _tiger_lottery_items()
    tstate = _ensure_tiger_state(act_entry)
    if int(tstate.get('change_num', 0)) <= 0:
        act_item = pool[tstate['act_idx'] % len(pool)] if pool else {'type': 14, 'num': 1, 'entry': 3353}
        out = fastbuf_auto.encode_class('S2C_ChangeTigerActiveLottery', {
            'result': 1,
            'activity_entry': act_entry,
            'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
            'change_num': 0,
            'get_num': tstate['get_num'],
            'ticket_num': tstate['ticket_num'],
            'actLottery': act_item,
            'item': {'entry': 0, 'num': 0, 'diff': 0},
        })
        return codec.Frame(opcode=4131, payload=out).pack()

    tstate['act_idx'] = (int(tstate.get('act_idx', 0)) + 1) % max(1, len(pool))
    tstate['change_num'] = max(0, int(tstate.get('change_num', 5)) - 1)
    act_item = pool[tstate['act_idx']] if pool else {'type': 14, 'num': 1, 'entry': 3353}
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    out = fastbuf_auto.encode_class('S2C_ChangeTigerActiveLottery', {
        'result': 0,
        'activity_entry': act_entry,
        'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
        'change_num': tstate['change_num'],
        'get_num': tstate['get_num'],
        'ticket_num': tstate['ticket_num'],
        'actLottery': act_item,
        'item': {'entry': 0, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=4131, payload=out).pack()


def build_s2c_gain_tiger_lottery(payload: bytes) -> bytes:
    """处理 C2S_GainTigerLottery(4132) 老虎机抽奖并入库奖励。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    weighted_pool = _tiger_lottery_items_with_weights()
    pool = [item for item, _p in weighted_pool]
    tstate = _ensure_tiger_state(act_entry)
    if int(tstate.get('get_num', 0)) <= 0:
        out = fastbuf_auto.encode_class('S2C_GainTigerLottery', {
            'result': 1,
            'activity_entry': act_entry,
            'stone': int(battle_data.PROGRESS_STATE.get('stone', 10000)),
            'gold': int(battle_data.PROGRESS_STATE.get('gold', 100000)),
            'lotterys': tstate.get('lotterys', []),
            'change_num': tstate['change_num'],
            'ticket_num': tstate['ticket_num'],
            'get_num': 0,
            'item': {'entry': 0, 'num': 0, 'diff': 0},
        })
        return codec.Frame(opcode=4133, payload=out).pack()

    if weighted_pool:
        weights = [p if p > 0 else 1 for _item, p in weighted_pool]
        if sum(p for _item, p in weighted_pool) > 0:
            weights = [max(0, p) for _item, p in weighted_pool]
        chosen = random.choices(pool, weights=weights, k=1)[0]
    else:
        chosen = {'type': 14, 'num': 3, 'entry': 3353}

    tstate['get_num'] = max(0, int(tstate.get('get_num', 3)) - 1)
    granted = _grant_affix_rewards([(chosen['type'], chosen['entry'], chosen['num'])], save=True)
    lotterys = [chosen, chosen, chosen]
    tstate['lotterys'] = lotterys
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    out = fastbuf_auto.encode_class('S2C_GainTigerLottery', {
        'result': 0,
        'activity_entry': act_entry,
        'rewards': _to_universial_reward(granted),
        'stone': granted['stone'],
        'gold': granted['gold'],
        'lotterys': lotterys,
        'change_num': tstate['change_num'],
        'ticket_num': tstate['ticket_num'],
        'get_num': tstate['get_num'],
        'item': {'entry': 0, 'num': 0, 'diff': 0},
    })
    return codec.Frame(opcode=4133, payload=out).pack()


def build_s2c_cornucopia_gain(payload: bytes) -> bytes:
    """处理 C2S_CornucopiaGain(4194) 聚宝盆/招财猫。

    客户端 FortuneCatPanel.updateAllMessage 约定：
    - stone_gain < 0 (如 -1) 表示仅查询/刷新面板信息（解锁按钮、刷新 NeedStone/LastStone/MaxStone 与广播列表）；
    - stone_gain >= 0 表示本次摇奖获得的符石数量，客户端会锁定按钮并播放 3 秒数字滚动动画。
    """
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    bgetinfo = r.bool()
    act_entry = r.i32()

    tbl = _read_tsv_dict('tencent_cornucopia_config.tsv.bytes')
    max_step = max(tbl.keys()) if tbl else -1
    st = battle_data.PROGRESS_STATE
    steps = st.setdefault('txCornucopiaStep', {})
    step = int(steps.get(str(act_entry), 0))
    msgs = st.setdefault('txCornucopiaMsgs', [])

    def _row_cost_and_range(row_data: Optional[List[str]]) -> Tuple[int, int, int]:
        if not row_data:
            return 0, 0, 0
        cost = _to_int(_get_col(row_data, 23), 88)
        rng = _get_col(row_data, 27, '97|101').split('|')
        r_min = _to_int(rng[0], cost)
        r_max = _to_int(rng[-1], r_min)
        return cost, r_min, r_max

    row = tbl.get(step) if step <= max_step else None
    stone_need, g_min, g_max = _row_cost_and_range(row)
    stone_gain = -1

    if not bgetinfo:
        if row is None or stone_need <= 0 or g_max <= 0:
            stone_need = 0
            g_max = 0
        else:
            cur_stone = int(st.get('stone', 10000))
            if cur_stone < stone_need:
                out = fastbuf_auto.encode_class('S2C_CornucopiaGain', {
                    'result': 1,
                    'activity_entry': act_entry,
                    'stone': cur_stone,
                    'stone_gain': -1,
                    'stone_need': stone_need,
                    'stone_max': g_max,
                    'cornucopiamsgs': list(msgs),
                    'parm1': step,
                })
                return codec.Frame(opcode=4195, payload=out).pack()

            stone_gain = random.randint(min(g_min, g_max), max(g_min, g_max))
            st['stone'] = cur_stone - stone_need + stone_gain
            next_step = step + 1
            steps[str(act_entry)] = next_step
            msgs.insert(0, {'name': str(st.get('name', '玩家')), 'stone': stone_gain})
            del msgs[5:]
            battle_data.save_progress(st)

            next_row = tbl.get(next_step) if next_step <= max_step else None
            stone_need, _, g_max = _row_cost_and_range(next_row)

    display_msgs = list(msgs)
    if not display_msgs and g_max > 0:
        display_msgs = [{'name': str(st.get('name', '玩家')), 'stone': g_max}]

    cur_step = int(steps.get(str(act_entry), 0))
    parm1 = 0 if g_max <= 0 else cur_step
    out = fastbuf_auto.encode_class('S2C_CornucopiaGain', {
        'result': 0,
        'activity_entry': act_entry,
        'stone': int(st.get('stone', 10000)),
        'stone_gain': stone_gain,
        'stone_need': stone_need,
        'stone_max': g_max,
        'cornucopiamsgs': display_msgs,
        'parm1': parm1,
    })
    return codec.Frame(opcode=4195, payload=out).pack()


def build_s2c_tc_act_roulette(payload: bytes) -> bytes:
    """处理 C2S_TcActRoulette(2320) 幸运转盘抽奖。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    act_row = _read_tsv_dict('tencent_activity_config.tsv.bytes').get(act_entry)
    act_type = _to_int(_get_col(act_row, 4), 20) if act_row else 20
    sub_ids = _split_pipe_ints(_get_col(act_row, 18)) if act_row else []
    cfgs = _build_roulette_cfgs(act_type, sub_ids)
    chosen = _pick_weighted_roulette_slot(act_type, sub_ids)

    granted = _grant_affix_rewards([(chosen['affixType'], chosen['parameter1'], chosen['parameter2'])], save=True)
    out = fastbuf_auto.encode_class('S2C_TcActRoulette', {
        'result': 0,
        'rewardTcActRou': chosen,
        'rewards': _to_universial_reward(granted),
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
        'stone': granted['stone'],
        'remainDayNum': 10,
        'disCriteNum': 0,
        'activityType': act_type,
        'roulette_cfgs': cfgs,
    })
    return codec.Frame(opcode=2321, payload=out).pack()


def _score_roulette_boxes(
    rel_row: Optional[List[str]],
    claimed_scores: List[int],
    cur_score: int = 0,
) -> List[Dict[str, Any]]:
    boxes: List[Dict[str, Any]] = []
    if not rel_row:
        return boxes
    spec = _get_col(rel_row, 5)
    for seg in spec.split('|'):
        parts = seg.split(',')
        if len(parts) >= 2:
            rid = _to_int(parts[0], 0)
            score = _to_int(parts[1], 10)
            _name, _desc, tips = _get_schema_meta(rid)
            if score in claimed_scores:
                state = FLAG_HAVE_DRAW
            elif cur_score >= score:
                state = FLAG_CAN_DRAW
            else:
                state = FLAG_NOT_FINISH
            boxes.append({
                'score': score,
                'reward_entry': rid,
                'reward_state': state,
                'tips_describe': tips,
            })
    return boxes


def _score_roulette_cost(rel_row: Optional[List[str]]) -> Tuple[int, int, int]:
    """解析 tencent_score_roul_rel_config 每次转动消耗: (ticket_type, ticket_entry, ticket_count)。"""
    if not rel_row:
        return 4, -1, 399
    t_type = _to_int(_get_col(rel_row, 8, '4').split('|')[0], 4)
    t_entry = _to_int(_get_col(rel_row, 9, '-1').split('|')[0], -1)
    t_cnt = max(0, _to_int(_get_col(rel_row, 10, '399').split('|')[0], 399))
    return t_type, t_entry, t_cnt


def build_s2c_tc_act_score_roulette_get(payload: bytes) -> bytes:
    """处理 C2S_TcActScoreRouletteGet(4356) 获取积分转盘信息。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    act_row = _read_tsv_dict('tencent_activity_config.tsv.bytes').get(act_entry)
    sub_ids = _split_pipe_ints(_get_col(act_row, 18)) if act_row else []
    rel_row = _read_tsv_dict('tencent_score_roul_rel_config.tsv.bytes').get(sub_ids[0] if sub_ids else 0)
    perscore = _to_int(_get_col(rel_row, 7), 5) if rel_row else 5

    st = battle_data.PROGRESS_STATE
    sr = st.get('txScoreRoulette', {}).get(str(act_entry), {})
    cur_score = int(sr.get('score', 0))
    claimed_scores = sr.get('claimed', [])
    day_draws = int(sr.get('dayDraws', 0)) if sr.get('dayDate', _today_str()) == _today_str() else 0
    remain_day = max(0, 10 - day_draws)
    user_score = {'name': str(st.get('name', 'mt2crack1')), 'score': cur_score, 'order': 1}

    out = fastbuf_auto.encode_class('S2C_TcActScoreRouletteGet', {
        'result': 0,
        'stone': int(st.get('stone', 10000)),
        'remainDayNum': remain_day,
        'disCriteNum': 0,
        'activityType': 27,
        'roulette_cfgs': _build_roulette_cfgs(27, sub_ids),
        'userscorearr': [user_score],
        'userScore': user_score,
        'score_items': _score_roulette_boxes(rel_row, claimed_scores, cur_score),
        'perscore': perscore,
    })
    return codec.Frame(opcode=4357, payload=out).pack()


def build_s2c_tc_act_score_roulette(payload: bytes) -> bytes:
    """处理 C2S_TcActScoreRoulette(4358) 积分转盘抽奖。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    act_row = _read_tsv_dict('tencent_activity_config.tsv.bytes').get(act_entry)
    sub_ids = _split_pipe_ints(_get_col(act_row, 18)) if act_row else []
    rel_row = _read_tsv_dict('tencent_score_roul_rel_config.tsv.bytes').get(sub_ids[0] if sub_ids else 0)
    perscore = _to_int(_get_col(rel_row, 7), 5) if rel_row else 5
    cost_type, cost_entry, cost_cnt = _score_roulette_cost(rel_row)

    cfgs = _build_roulette_cfgs(27, sub_ids)
    st = battle_data.PROGRESS_STATE
    sr_all = st.setdefault('txScoreRoulette', {})
    sr = sr_all.setdefault(str(act_entry), {'score': 0, 'claimed': [], 'dayDraws': 0, 'dayDate': _today_str()})
    if sr.get('dayDate') != _today_str():
        sr['dayDraws'] = 0
        sr['dayDate'] = _today_str()

    cur_stone = int(st.get('stone', 10000))
    cur_score = int(sr.get('score', 0))
    user_score = {'name': str(st.get('name', 'mt2crack1')), 'score': cur_score, 'order': 1}
    remain_day = max(0, 10 - int(sr.get('dayDraws', 0)))

    # 校验并扣除消耗（通常为 4|-1|399 即 399 符石）
    ticket_info = {'entry': 0, 'num': 0, 'diff': 0}
    if cost_cnt > 0:
        if cost_type in (4, 7, 8):
            if cur_stone < cost_cnt:
                out = fastbuf_auto.encode_class('S2C_TcActScoreRoulette', {
                    'result': 1,
                    'rewardTcActRou': cfgs[0] if cfgs else {'affixType': 3, 'parameter1': -1, 'parameter2': 0},
                    'stone': cur_stone,
                    'remainDayNum': remain_day,
                    'activityType': 27,
                    'roulette_cfgs': cfgs,
                    'userscorearr': [user_score],
                    'userScore': user_score,
                    'score_items': _score_roulette_boxes(rel_row, sr.get('claimed', []), cur_score),
                })
                return codec.Frame(opcode=4359, payload=out).pack()
            st['stone'] = cur_stone - cost_cnt
            _record_stone_consumed(st, cost_cnt)
        elif cost_entry > 0:
            owned = int(st.get('items', {}).get(str(cost_entry), 0))
            if owned < cost_cnt:
                out = fastbuf_auto.encode_class('S2C_TcActScoreRoulette', {
                    'result': 1,
                    'rewardTcActRou': cfgs[0] if cfgs else {'affixType': 3, 'parameter1': -1, 'parameter2': 0},
                    'stone': cur_stone,
                    'remainDayNum': remain_day,
                    'activityType': 27,
                    'roulette_cfgs': cfgs,
                    'userscorearr': [user_score],
                    'userScore': user_score,
                    'score_items': _score_roulette_boxes(rel_row, sr.get('claimed', []), cur_score),
                })
                return codec.Frame(opcode=4359, payload=out).pack()
            new_num = battle_data.add_item(cost_entry, -cost_cnt, save=False)
            ticket_info = {'entry': cost_entry, 'num': new_num, 'diff': -cost_cnt}

    chosen = _pick_weighted_roulette_slot(27, sub_ids)
    sr['score'] = cur_score + perscore
    sr['dayDraws'] = int(sr.get('dayDraws', 0)) + 1
    remain_day = max(0, 10 - sr['dayDraws'])

    granted = _grant_affix_rewards([(chosen['affixType'], chosen['parameter1'], chosen['parameter2'])], save=True)
    user_score = {'name': str(st.get('name', 'mt2crack1')), 'score': sr['score'], 'order': 1}

    out = fastbuf_auto.encode_class('S2C_TcActScoreRoulette', {
        'result': 0,
        'rewardTcActRou': chosen,
        'rewards': _to_universial_reward(granted),
        'ticket': ticket_info,
        'stone': granted['stone'],
        'remainDayNum': remain_day,
        'disCriteNum': 0,
        'activityType': 27,
        'roulette_cfgs': cfgs,
        'itemnum': ticket_info['num'],
        'userscorearr': [user_score],
        'userScore': user_score,
        'score_items': _score_roulette_boxes(rel_row, sr.get('claimed', []), sr['score']),
    })
    return codec.Frame(opcode=4359, payload=out).pack()


def build_s2c_fresh_tc_act_score_roulette(payload: bytes) -> bytes:
    """处理 C2S_FreshTcActScoreRoulette(4360) 刷新积分排行榜。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()
    st = battle_data.PROGRESS_STATE
    sr = st.get('txScoreRoulette', {}).get(str(act_entry), {})
    cur_score = int(sr.get('score', 0))
    out = fastbuf_auto.encode_class('S2C_FreshTcActScoreRoulette', {
        'result': 0,
        'userscorearr': [{'name': str(st.get('name', 'mt2crack1')), 'score': cur_score, 'order': 1}],
    })
    return codec.Frame(opcode=4361, payload=out).pack()


def build_s2c_obtain_tc_act_score_item(payload: bytes) -> bytes:
    """处理 C2S_ObtainTcActScoreItem(4368) 领取积分宝箱。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()
    score = r.i32()

    act_row = _read_tsv_dict('tencent_activity_config.tsv.bytes').get(act_entry)
    sub_ids = _split_pipe_ints(_get_col(act_row, 18)) if act_row else []
    rel_row = _read_tsv_dict('tencent_score_roul_rel_config.tsv.bytes').get(sub_ids[0] if sub_ids else 0)

    st = battle_data.PROGRESS_STATE
    sr_all = st.setdefault('txScoreRoulette', {})
    sr = sr_all.setdefault(str(act_entry), {'score': 0, 'claimed': []})
    cur_score = int(sr.get('score', 0))
    claimed_scores = sr.setdefault('claimed', [])
    boxes = _score_roulette_boxes(rel_row, claimed_scores, cur_score)
    target_box = next((b for b in boxes if b['score'] == score), None)

    if target_box is None or cur_score < score or score in claimed_scores:
        out = fastbuf_auto.encode_class('S2C_ObtainTcActScoreItem', {
            'result': 1,
            'universialRewards': _to_universial_reward({
                'addGold': 0, 'addStone': 0, 'addPhyForce': 0, 'addExp': 0,
                'gold': int(st.get('gold', 100000)), 'stone': int(st.get('stone', 10000)),
                'phyForce': int(st.get('phyForce', 120)), 'exp': int(st.get('exp', 0)),
                'courage': int(st.get('courage', 0)), 'items': [],
            }),
            'score_items': boxes,
        })
        return codec.Frame(opcode=4369, payload=out).pack()

    claimed_scores.append(score)
    boxes = _score_roulette_boxes(rel_row, claimed_scores, cur_score)
    schema_id = target_box['reward_entry']
    rewards = _resolve_schema_rewards(schema_id) or [(3, -1, 50000)]
    granted = _grant_affix_rewards(rewards, save=True)

    out = fastbuf_auto.encode_class('S2C_ObtainTcActScoreItem', {
        'result': 0,
        'universialRewards': _to_universial_reward(granted),
        'score_items': boxes,
    })
    return codec.Frame(opcode=4369, payload=out).pack()


def build_s2c_user_roulette_state(payload: bytes) -> bytes:
    """处理 C2S_UserRouletteState(4708) 获取嘉年华转盘状态。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    unid = r.i32()

    got = battle_data.PROGRESS_STATE.get('txUserRoulette', {}).get(str(unid), [0] * 12)
    now = int(time.time())
    fields: Dict[str, Any] = {
        'result': 0,
        'activity_unid': unid,
        'start_time': max(0, now - 3600),
        'duration_time': 14 * 86400,
    }
    for i in range(12):
        fields[f'got_reward_{i}'] = int(got[i]) if i < len(got) else 0
    out = fastbuf_auto.encode_class('S2C_UserRouletteState', fields)
    return codec.Frame(opcode=4709, payload=out).pack()


def _resolve_user_roulette_sub_ids(unid: int) -> List[int]:
    for row in _read_tsv_dict('tencent_activity_config.tsv.bytes').values():
        if _to_int(_get_col(row, 1), -1) == unid:
            parsed = _split_pipe_ints(_get_col(row, 18))
            if parsed:
                return parsed
            break
    return [0]


def build_s2c_get_new_user_roulette(payload: bytes) -> bytes:
    """处理 C2S_GetNewUserRoulette(4710) 嘉年华转盘抽奖。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    unid = r.i32()

    st = battle_data.PROGRESS_STATE
    ur = st.setdefault('txUserRoulette', {})
    got = ur.setdefault(str(unid), [0] * 12)
    if len(got) < 12:
        got.extend([0] * (12 - len(got)))

    available = [i for i in range(12) if int(got[i]) == 0]
    if not available:
        out = fastbuf_auto.encode_class('S2C_GetNewUserRoulette', {
            'result': 1,
            'activity_unid': unid,
            'stone': int(st.get('stone', 10000)),
            'gold': int(st.get('gold', 100000)),
            'index': 0,
            'rewardItems': [],
        })
        return codec.Frame(opcode=4711, payload=out).pack()

    sub_ids = _resolve_user_roulette_sub_ids(unid)
    sub_id = sub_ids[0]

    # 按 tencent_rotate_price_config 校验并扣除本次抽奖消耗
    draw_step = sum(1 for v in got[:12] if int(v) != 0)
    price_tbl = _read_tsv_dict('tencent_rotate_price_config.tsv.bytes')
    price_row = price_tbl.get(sub_id) or price_tbl.get(0)
    if price_row:
        buy_type = _to_int(_get_col(price_row, 2), 1)
        buy_id = _to_int(_get_col(price_row, 3), 0)
        price = max(0, _to_int(_get_col(price_row, 4 + min(draw_step, 11)), 0))
        if price > 0:
            if buy_type == 1:
                cur_stone = int(st.get('stone', 10000))
                if cur_stone < price:
                    out = fastbuf_auto.encode_class('S2C_GetNewUserRoulette', {
                        'result': 1,
                        'activity_unid': unid,
                        'stone': cur_stone,
                        'gold': int(st.get('gold', 100000)),
                        'index': 0,
                        'rewardItems': [],
                    })
                    return codec.Frame(opcode=4711, payload=out).pack()
                st['stone'] = cur_stone - price
                _record_stone_consumed(st, price)
            elif buy_type == 3 and buy_id > 0:
                owned = int(st.get('items', {}).get(str(buy_id), 0))
                if owned < price:
                    out = fastbuf_auto.encode_class('S2C_GetNewUserRoulette', {
                        'result': 1,
                        'activity_unid': unid,
                        'stone': int(st.get('stone', 10000)),
                        'gold': int(st.get('gold', 100000)),
                        'index': 0,
                        'rewardItems': [],
                    })
                    return codec.Frame(opcode=4711, payload=out).pack()
                battle_data.add_item(buy_id, -price, save=False)

    # 按 tencent_rotate_gift_config 权重从剩余未中奖格子中随机抽取
    slots_with_w = _get_roulette_slots_with_weights(33, sub_ids)
    weights = [
        max(1, slots_with_w[i][1]) if i < len(slots_with_w) else 1
        for i in available
    ]
    idx = random.choices(available, weights=weights, k=1)[0]
    got[idx] = 1

    chosen = slots_with_w[idx][0] if idx < len(slots_with_w) else {'affixType': 2, 'parameter1': 1, 'parameter2': 50000}
    raw_type, raw_id, raw_cnt = chosen['affixType'], chosen['parameter1'], chosen['parameter2']
    # tencent_rotate_gift_config: 2=Gold, 3=Item, 4=Stone -> 转换为 _grant_affix_rewards 的 AffixType
    if raw_type == 2:
        grant_tuple = (3, -1, raw_cnt)
    elif raw_type == 3 and raw_id > 0:
        grant_tuple = (14, raw_id, raw_cnt)
    else:
        grant_tuple = (raw_type, raw_id, raw_cnt)
    granted = _grant_affix_rewards([grant_tuple], save=True)

    out = fastbuf_auto.encode_class('S2C_GetNewUserRoulette', {
        'result': 0,
        'activity_unid': unid,
        'stone': granted['stone'],
        'gold': granted['gold'],
        'index': idx,
        'rewardItems': granted['items'],
    })
    return codec.Frame(opcode=4711, payload=out).pack()


def build_s2c_click_ten_active(_payload: bytes) -> bytes:
    """处理 C2S_ClickTenActive(4216) 活动点击记录。"""
    out = fastbuf_auto.encode_class('S2C_ClickTenActive', {'result': 0})
    return codec.Frame(opcode=4217, payload=out).pack()


def build_s2c_tc_act_buy_fund(payload: bytes) -> bytes:
    """处理 C2S_TcActBuyFund(2322) 购买活动基金。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()

    st = battle_data.PROGRESS_STATE
    act_row = _read_tsv_dict('tencent_activity_config.tsv.bytes').get(act_entry)
    data = _make_tx_activity_from_row(act_row) if act_row else {'activity_entry': act_entry, 'fundStatus': 1}
    data['fundStatus'] = 1
    out = fastbuf_auto.encode_class('S2C_TcActBuyFund', {
        'result': 0,
        'stone': int(st.get('stone', 10000)),
        'actClassType': 0,
        'refreshData': data,
    })
    return codec.Frame(opcode=2323, payload=out).pack()


def build_s2c_get_tc_act_box_id(payload: bytes) -> bytes:
    """处理 C2S_GetTcActBoxId(2182)。"""
    r = codec.FastBufReader(payload)
    r.i64(); r.i32(); r.i32()
    act_entry = r.i32()
    sub_entry = r.i32()

    out = fastbuf_auto.encode_class('S2C_GetTcActBoxId', {
        'result': 0,
        'activity_entry': act_entry,
        'subEntry': sub_entry,
        'tc_actid': act_entry,
        'boxId': '',
        'url': '',
    })
    return codec.Frame(opcode=2183, payload=out).pack()
