"""每日任务、主线/支线任务与成就系统协议处理及持久化。"""
import datetime
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

_TSV_DIR = battle_data._TSV_DIR

# UniversialRewardDrawFlag 枚举值 (il2cpp/dump.cs)
FLAG_NOT_START = 0
FLAG_NOT_FINISH = 1
FLAG_CAN_DRAW = 2
FLAG_HAVE_DRAW = 3

# DailyQuestActivityState 枚举值 (il2cpp/dump.cs)
ACTIVITY_STATE_BASE = 0
ACTIVITY_STATE_GOT = 1
ACTIVITY_STATE_FINISH = 2

# 无需前置战斗即可直接领取的每日任务类型（体力餐、每日登录）
_AUTO_READY_DAILY_TYPES = {0, 15}


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _today_str() -> str:
    return datetime.date.today().isoformat()


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    """跳过 16 字节 Session 头（userid: i64, key: i32, protocolKey: i32）。"""
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


def _pack_auto(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def _read_tsv_rows(filename: str) -> List[List[str]]:
    path = os.path.join(_TSV_DIR, filename)
    if not os.path.exists(path):
        return []
    rows: List[List[str]] = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()  # header
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            cols = line.split('\t')
            if cols and cols[0].lstrip('-').isdigit():
                rows.append(cols)
    return rows


# ---------------------------------------------------------------------------
# TSV 配置加载
# ---------------------------------------------------------------------------

def _load_daily_quest_rewards() -> Dict[int, Tuple[int, int, int]]:
    """加载 daily_quest_reward_config.tsv.bytes -> {entry: (affixType, param1, param2)}。"""
    out: Dict[int, Tuple[int, int, int]] = {}
    for cols in _read_tsv_rows('daily_quest_reward_config.tsv.bytes'):
        if len(cols) >= 4:
            eid = _to_int(cols[0], -1)
            rtype = _to_int(cols[1], -1)
            p1 = _to_int(cols[2], -1)
            p2 = _to_int(cols[3], 0)
            if eid >= 0 and rtype >= 0:
                out[eid] = (rtype, p1, p2)
    return out


def _load_daily_quests() -> Dict[int, Dict[str, Any]]:
    """加载 daily_quest_config.tsv.bytes（仅保留 enable=1 的条目）。"""
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('daily_quest_config.tsv.bytes'):
        if len(cols) < 16:
            continue
        eid = _to_int(cols[0], -1)
        enable = _to_int(cols[1], 0) == 1
        if eid < 0 or not enable:
            continue
        out[eid] = {
            'entry': eid,
            'name': cols[2],
            'desc': cols[3],
            'type': _to_int(cols[4], 0),
            'parameters': _to_int(cols[7], -1),
            'reward_id': _to_int(cols[11], -1),
            'user_lv_limit': _to_int(cols[12], 0),
            'reward_exp': max(0, _to_int(cols[13], -1)),
            'user_lv_limitmax': _to_int(cols[15], -1),
            'reward_activity': max(0, _to_int(cols[16], 0)) if len(cols) > 16 else 0,
        }
    return out


def _load_activity_rewards() -> Dict[int, Dict[str, Any]]:
    """加载 activity_reward_config.tsv.bytes（每日活跃度宝箱）。"""
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('activity_reward_config.tsv.bytes'):
        if len(cols) < 6:
            continue
        eid = _to_int(cols[0], -1)
        liveness = _to_int(cols[1], 0)
        if eid < 0:
            continue
        triples: List[Tuple[int, int, int]] = []
        for idx in range(3, len(cols) - 2, 3):
            rt = _to_int(cols[idx], -1)
            re = _to_int(cols[idx + 1], -1)
            rc = _to_int(cols[idx + 2], -1)
            if rt > 0 and rc > 0:
                triples.append((rt, re, rc))
        out[eid] = {
            'entry': eid,
            'liveness': liveness,
            'rewards': triples,
        }
    return out


def _load_quests() -> Dict[int, Dict[str, Any]]:
    """加载 quest_config.tsv.bytes（主线/支线任务）。"""
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('quest_config.tsv.bytes'):
        if len(cols) < 26:
            continue
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        rewards: List[Tuple[int, int, int]] = []
        for base in (17, 20, 23):
            rt = _to_int(cols[base], -1)
            re = _to_int(cols[base + 1], -1)
            rc = _to_int(cols[base + 2], -1)
            if rt > 0 and (rc > 0 or rt == 6):
                rewards.append((rt, re, max(1, rc) if rt == 6 else rc))
        out[eid] = {
            'entry': eid,
            'type': _to_int(cols[1], 1),
            'name': cols[3],
            'desc': cols[4],
            'need_quest': _to_int(cols[5], -1),
            'need_level': _to_int(cols[6], 1),
            'finish_type1': _to_int(cols[10], -1),
            'finish_target1': cols[11],
            'finish_count1': max(0, _to_int(cols[12], 0)),
            'finish_type2': _to_int(cols[13], -1),
            'finish_target2': cols[14],
            'finish_count2': max(0, _to_int(cols[15], 0)),
            'rewards': rewards,
        }
    return out


def _load_achievements() -> Dict[int, Dict[str, Any]]:
    """加载 achievement_config.tsv.bytes。"""
    out: Dict[int, Dict[str, Any]] = {}
    for cols in _read_tsv_rows('achievement_config.tsv.bytes'):
        if len(cols) < 16:
            continue
        eid = _to_int(cols[0], -1)
        if eid < 0:
            continue
        out[eid] = {
            'entry': eid,
            'name': cols[2],
            'next_step': _to_int(cols[4], -1),
            'reward_type': _to_int(cols[8], -1),
            'reward_param_1': _to_int(cols[9], -1),
            'reward_param_2': _to_int(cols[10], -1),
            'is_start': _to_int(cols[11], 0),
            'a_sub_type': _to_int(cols[13], -1),
            'a_param_1': _to_int(cols[14], -1),
            'a_param_2': _to_int(cols[15], 0),
        }
    return out


DAILY_QUEST_REWARDS: Dict[int, Tuple[int, int, int]] = _load_daily_quest_rewards()
DAILY_QUEST_CONFIGS: Dict[int, Dict[str, Any]] = _load_daily_quests()
ACTIVITY_REWARD_CONFIGS: Dict[int, Dict[str, Any]] = _load_activity_rewards()
QUEST_CONFIGS: Dict[int, Dict[str, Any]] = _load_quests()
ACHIEVEMENT_CONFIGS: Dict[int, Dict[str, Any]] = _load_achievements()


# ---------------------------------------------------------------------------
# 状态管理与奖励发放辅助
# ---------------------------------------------------------------------------

def _ensure_daily_state(st: Dict[str, Any]) -> Dict[str, Any]:
    today = _today_str()
    dq = st.get('dailyQuests')
    if not isinstance(dq, dict) or dq.get('date') != today:
        dq = {
            'date': today,
            'claimed': [],
            'progress': {},
            'activityScore': 0,
            'activityClaimed': [],
        }
        st['dailyQuests'] = dq
    dq.setdefault('claimed', [])
    dq.setdefault('progress', {})
    dq.setdefault('activityScore', 0)
    dq.setdefault('activityClaimed', [])
    return dq


def _ensure_quest_state(st: Dict[str, Any]) -> Dict[str, Any]:
    qs = st.get('quests')
    if not isinstance(qs, dict):
        qs = {'claimed': [], 'progress': {}}
        st['quests'] = qs
    qs.setdefault('claimed', [])
    qs.setdefault('progress', {})
    return qs


def _ensure_achievement_state(st: Dict[str, Any]) -> Dict[str, Any]:
    ach = st.get('achievements')
    if not isinstance(ach, dict):
        ach = {'progress': {}, 'claimed': []}
        st['achievements'] = ach
    ach.setdefault('progress', {})
    ach.setdefault('claimed', [])
    return ach


def _add_user_exp(st: Dict[str, Any], add_exp: int) -> int:
    """累加战队经验并按 USER_LV_EXP 处理升级，返回新增经验。"""
    if add_exp <= 0:
        return 0
    lv = int(st.get('level', 1))
    exp = int(st.get('exp', 0)) + add_exp
    while True:
        need = battle_data.USER_LV_EXP.get(lv, 0)
        if need <= 0 or exp < need:
            break
        exp -= need
        lv += 1
        phy_add = battle_data.USER_PHY_TABLE.get(lv, {}).get('add', 0)
        if phy_add > 0:
            st['phyForce'] = int(st.get('phyForce', 120)) + phy_add
    st['level'] = lv
    st['exp'] = exp
    return add_exp


def _grant_affix_rewards(
    triples: List[Tuple[int, int, int]],
    st: Dict[str, Any],
    extra_exp: int = 0,
) -> Dict[str, Any]:
    """按 AffixType 枚举发放每日任务奖励。"""
    add_gold = 0
    add_stone = 0
    add_phy = 0
    add_exp = max(0, int(extra_exp))
    items_added: List[Dict[str, int]] = []

    for atype, rid, cnt in triples:
        if cnt <= 0:
            continue
        if atype == 3:  # AffixType_Gold
            add_gold += cnt
        elif atype in (4, 7, 8):  # AffixType_Stone / RealStone / DonateStone
            add_stone += cnt
        elif atype == 9:  # AffixType_PhyForce
            add_phy += cnt
        elif atype == 6 and rid <= 0:  # Exp
            add_exp += cnt
        elif rid > 0:  # AffixType_Item 等道具
            new_num = battle_data.add_item(rid, cnt, save=False)
            items_added.append({'entry': rid, 'num': new_num, 'diff': cnt})

    if add_gold:
        st['gold'] = int(st.get('gold', 100000)) + add_gold
    if add_stone:
        st['stone'] = int(st.get('stone', 10000)) + add_stone
    if add_phy:
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
    if add_exp:
        _add_user_exp(st, add_exp)

    return {
        'addGold': add_gold,
        'addStone': add_stone,
        'addPhyForce': add_phy,
        'addExp': add_exp,
        'items': items_added,
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'exp': int(st.get('exp', 0)),
        'level': int(st.get('level', 1)),
    }


def _grant_common_rewards(
    triples: List[Tuple[int, int, int]],
    st: Dict[str, Any],
) -> Dict[str, Any]:
    """按通用奖励类型（1=体力, 2=金币, 3=符石, 4=道具, 5=勇气, 6=称号）发放奖励。"""
    add_gold = 0
    add_stone = 0
    add_phy = 0
    add_courage = 0
    items_added: List[Dict[str, int]] = []
    new_titles: List[Dict[str, int]] = []
    now = int(time.time())

    for rtype, rid, cnt in triples:
        if rtype == 1 and cnt > 0:
            add_phy += cnt
        elif rtype == 2 and cnt > 0:
            add_gold += cnt
        elif rtype == 3 and cnt > 0:
            add_stone += cnt
        elif rtype == 4 and rid > 0 and cnt > 0:
            new_num = battle_data.add_item(rid, cnt, save=False)
            items_added.append({'entry': rid, 'num': new_num, 'diff': cnt})
        elif rtype == 5 and cnt > 0:
            add_courage += cnt
        elif rtype == 6 and rid >= 0:
            titles = st.setdefault('titles', [])
            if rid not in titles:
                titles.append(rid)
            new_titles.append({'title_entry': rid, 'start_time': now, 'end_time': 0})

    if add_gold:
        st['gold'] = int(st.get('gold', 100000)) + add_gold
    if add_stone:
        st['stone'] = int(st.get('stone', 10000)) + add_stone
    if add_phy:
        st['phyForce'] = int(st.get('phyForce', 120)) + add_phy
    if add_courage:
        st['courage'] = int(st.get('courage', 0)) + add_courage

    return {
        'gold': int(st.get('gold', 100000)),
        'stone': int(st.get('stone', 10000)),
        'phyForce': int(st.get('phyForce', 120)),
        'exp': int(st.get('exp', 0)),
        'level': int(st.get('level', 1)),
        'items': items_added,
        'newTitle': new_titles,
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
        'curexp': granted['exp'],
        'nlevel': granted['level'],
        'exp': granted['exp'],
        'addExp': granted['addExp'],
    }


# ---------------------------------------------------------------------------
# 进度推进接口（供其他模块或测试调用）
# ---------------------------------------------------------------------------

def advance_daily_quest(quest_type: int, delta: int = 1, save: bool = True) -> None:
    """按 DailyQuestType 推进对应每日任务进度。"""
    st = battle_data.PROGRESS_STATE
    dq = _ensure_daily_state(st)
    prog = dq['progress']
    for eid, cfg in DAILY_QUEST_CONFIGS.items():
        if cfg['type'] == quest_type:
            key = str(eid)
            prog[key] = int(prog.get(key, 0)) + max(1, delta)
    if save:
        battle_data.save_progress(st)


def advance_quest_progress(quest_entry: int, index: int = 0, delta: int = 1, save: bool = True) -> None:
    """推进指定主线/支线任务的条件计数。"""
    st = battle_data.PROGRESS_STATE
    qs = _ensure_quest_state(st)
    key = str(quest_entry)
    arr = list(qs['progress'].get(key, [0, 0]))
    while len(arr) <= index:
        arr.append(0)
    arr[index] = int(arr[index]) + max(0, delta)
    qs['progress'][key] = arr
    if save:
        battle_data.save_progress(st)


def set_achievement_progress(ach_key: int, value: int, save: bool = True) -> None:
    """设置成就条件计数。"""
    st = battle_data.PROGRESS_STATE
    ach = _ensure_achievement_state(st)
    ach['progress'][str(ach_key)] = int(value)
    if save:
        battle_data.save_progress(st)


# ---------------------------------------------------------------------------
# 每日任务协议 (1159->1160, 1157->1158, 4740->4741, 4742->4743)
# ---------------------------------------------------------------------------

def _daily_quest_status(cfg: Dict[str, Any], dq: Dict[str, Any]) -> Tuple[int, int, int]:
    """返回 (flag, current_progress, target)。"""
    eid = cfg['entry']
    target = max(1, cfg['parameters']) if cfg['parameters'] > 0 else 1
    claimed = set(dq.get('claimed', []))
    if eid in claimed:
        return FLAG_HAVE_DRAW, target, target
    cur = int(dq.get('progress', {}).get(str(eid), 0))
    if cfg['type'] in _AUTO_READY_DAILY_TYPES and cur < target:
        cur = target
    flag = FLAG_CAN_DRAW if cur >= target else FLAG_NOT_FINISH
    return flag, cur, target


def build_s2c_get_daily_quest(payload: bytes = b'') -> bytes:
    """处理 C2S_GETDAILYQUEST(1159) -> S2C_GETDAILYQUEST(1160)。"""
    st = battle_data.PROGRESS_STATE
    dq = _ensure_daily_state(st)
    user_lv = int(st.get('level', 1))

    reward_configs: List[Dict[str, Any]] = []
    has_claimed_any = bool(dq.get('claimed'))

    for eid in sorted(DAILY_QUEST_CONFIGS):
        cfg = DAILY_QUEST_CONFIGS[eid]
        if cfg['user_lv_limit'] > 0 and user_lv < cfg['user_lv_limit']:
            continue
        if cfg['user_lv_limitmax'] > 0 and user_lv > cfg['user_lv_limitmax']:
            continue

        flag, cur, target = _daily_quest_status(cfg, dq)
        affix_list: List[Dict[str, int]] = []
        rid = cfg['reward_id']
        if rid >= 0 and rid in DAILY_QUEST_REWARDS:
            rt, p1, p2 = DAILY_QUEST_REWARDS[rid]
            affix_list.append({'affixType': rt, 'parameter1': p1, 'parameter2': p2})

        reward_configs.append({
            'entry': eid,
            'type': cfg['type'],
            'parameter': cur,
            'parameter2': target,
            'flag': flag,
            'rewardConfig': affix_list,
            'name': cfg['name'],
            'describe': cfg['desc'],
            'tips_describe': '',
        })

    return _pack_auto(1160, 'S2C_GetDailyQuest', {
        'result': 0,
        'rewardConfigs': reward_configs,
        'haveReceiveReward': has_claimed_any,
    })


def build_s2c_commit_daily_quest(payload: bytes) -> bytes:
    """处理 C2S_COMMITDAILYQUEST(1157) -> S2C_COMMITDAILYQUEST(1158)。"""
    st = battle_data.PROGRESS_STATE
    dq = _ensure_daily_state(st)

    quest_entry = -1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        quest_entry = r.i32()

    cfg = DAILY_QUEST_CONFIGS.get(quest_entry)
    if cfg is None:
        empty_rw = _to_universial_reward(_grant_affix_rewards([], st, 0))
        return _pack_auto(1158, 'S2C_CommitDailyQuest', {
            'result': 1,
            'rewards': empty_rw,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'phyForce': int(st.get('phyForce', 120)),
            'temple_badge': 0,
            'surplus_temple_badge': 0,
        })

    claimed: List[int] = dq['claimed']
    if quest_entry in claimed:
        empty_rw = _to_universial_reward(_grant_affix_rewards([], st, 0))
        return _pack_auto(1158, 'S2C_CommitDailyQuest', {
            'result': 0,
            'rewards': empty_rw,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'phyForce': int(st.get('phyForce', 120)),
            'temple_badge': 0,
            'surplus_temple_badge': 0,
        })

    triples: List[Tuple[int, int, int]] = []
    rid = cfg['reward_id']
    if rid >= 0 and rid in DAILY_QUEST_REWARDS:
        triples.append(DAILY_QUEST_REWARDS[rid])

    granted = _grant_affix_rewards(triples, st, extra_exp=cfg['reward_exp'])
    dq['activityScore'] = int(dq.get('activityScore', 0)) + cfg['reward_activity']
    claimed.append(quest_entry)
    battle_data.save_progress(st)

    return _pack_auto(1158, 'S2C_CommitDailyQuest', {
        'result': 0,
        'rewards': _to_universial_reward(granted),
        'level': granted['level'],
        'exp': granted['exp'],
        'phyForce': granted['phyForce'],
        'temple_badge': 0,
        'surplus_temple_badge': 0,
    })


def build_s2c_get_daily_quest_activity_state(payload: bytes = b'') -> bytes:
    """处理 C2S_GETDAILYQEUSTACTIVITYSTATE(4740) -> S2C_GETDAILYQEUSTACTIVITYSTATE(4741)。"""
    st = battle_data.PROGRESS_STATE
    dq = _ensure_daily_state(st)
    cur_score = int(dq.get('activityScore', 0))
    claimed = set(dq.get('activityClaimed', []))

    act_list: List[Dict[str, int]] = []
    for eid in sorted(ACTIVITY_REWARD_CONFIGS):
        cfg = ACTIVITY_REWARD_CONFIGS[eid]
        need = cfg['liveness']
        if eid in claimed:
            state = ACTIVITY_STATE_GOT
        elif cur_score >= need:
            state = ACTIVITY_STATE_FINISH
        else:
            state = ACTIVITY_STATE_BASE
        act_list.append({
            'activityId': eid,
            'currentLiveness': cur_score,
            'liveness': need,
            'activityState': state,
        })

    return _pack_auto(4741, 'S2C_GetDailyQuestActivityState', {
        'result': 0,
        'activityList': act_list,
    })


def build_s2c_get_daily_quest_activity_rewards(payload: bytes) -> bytes:
    """处理 C2S_GETDAILYQEUSTACTIVITYREWARDS(4742) -> S2C_GETDAILYQEUSTACTIVITYREWARDS(4743)。"""
    st = battle_data.PROGRESS_STATE
    dq = _ensure_daily_state(st)

    activity_id = -1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        activity_id = r.i32()

    cfg = ACTIVITY_REWARD_CONFIGS.get(activity_id)
    cur_score = int(dq.get('activityScore', 0))
    claimed: List[int] = dq['activityClaimed']

    if cfg is None or (activity_id not in claimed and cur_score < cfg['liveness']):
        return _pack_auto(4743, 'S2C_GetDailyQuestActivityRewards', {
            'result': 1,
            'activityId': activity_id,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
        })

    if activity_id in claimed:
        return _pack_auto(4743, 'S2C_GetDailyQuestActivityRewards', {
            'result': 0,
            'activityId': activity_id,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
        })

    granted = _grant_common_rewards(cfg['rewards'], st)
    claimed.append(activity_id)
    battle_data.save_progress(st)

    return _pack_auto(4743, 'S2C_GetDailyQuestActivityRewards', {
        'result': 0,
        'activityId': activity_id,
        'level': granted['level'],
        'exp': granted['exp'],
        'gold': granted['gold'],
        'stone': granted['stone'],
        'phyForce': granted['phyForce'],
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': granted['newTitle'],
    })


# ---------------------------------------------------------------------------
# 主线/支线任务协议 (135->136, 137->144)
# ---------------------------------------------------------------------------

def _eval_quest_entry(cfg: Dict[str, Any], st: Dict[str, Any], qs: Dict[str, Any]) -> Dict[str, Any]:
    """计算单个任务的 countList 与 is_finish 状态。"""
    eid = cfg['entry']
    saved = qs.get('progress', {}).get(str(eid), [])
    lv = int(st.get('level', 1))

    c1 = int(saved[0]) if len(saved) > 0 else 0
    if cfg['finish_type1'] == 100:  # 战队等级
        c1 = max(c1, lv)
    need1 = cfg['finish_count1']
    done1 = (need1 <= 0) or (c1 >= need1)

    counts = [c1]
    done2 = True
    if cfg['finish_type2'] >= 0:
        c2 = int(saved[1]) if len(saved) > 1 else 0
        need2 = cfg['finish_count2']
        done2 = (need2 <= 0) or (c2 >= need2)
        counts.append(c2)

    return {
        'entry': eid,
        'countList': counts,
        'is_finish': bool(done1 and done2),
    }


def _collect_active_quests(st: Dict[str, Any], qs: Dict[str, Any]) -> List[Dict[str, Any]]:
    claimed = set(qs.get('claimed', []))
    user_lv = int(st.get('level', 1))
    out: List[Dict[str, Any]] = []
    for eid in sorted(QUEST_CONFIGS):
        if eid in claimed:
            continue
        cfg = QUEST_CONFIGS[eid]
        if cfg['need_quest'] >= 0 and cfg['need_quest'] not in claimed:
            continue
        if cfg['need_level'] > 0 and user_lv < cfg['need_level']:
            continue
        out.append(_eval_quest_entry(cfg, st, qs))
    return out


def build_s2c_get_quest_list(payload: bytes = b'') -> bytes:
    """处理 C2S_GETQUESTLIST(135) -> S2C_GETQUESTLIST(136)。"""
    st = battle_data.PROGRESS_STATE
    qs = _ensure_quest_state(st)
    quest_list = _collect_active_quests(st, qs)
    return _pack_auto(136, 'S2C_GetQuestList', {
        'result': 0,
        'questList': quest_list,
    })


def build_s2c_commit_quest(payload: bytes) -> bytes:
    """处理 C2S_COMMITQUEST(137) -> S2C_COMMITQUEST(144)。"""
    st = battle_data.PROGRESS_STATE
    qs = _ensure_quest_state(st)

    quest_entry = -1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        quest_entry = r.i32()

    cfg = QUEST_CONFIGS.get(quest_entry)
    claimed: List[int] = qs['claimed']

    if cfg is None:
        return _pack_auto(144, 'S2C_CommitQuest', {
            'result': 1,
            'questEntry': quest_entry,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
            'questList': _collect_active_quests(st, qs),
            'temple_badge': 0,
            'surplus_temple_badge': 0,
        })

    if quest_entry in claimed:
        return _pack_auto(144, 'S2C_CommitQuest', {
            'result': 0,
            'questEntry': quest_entry,
            'level': int(st.get('level', 1)),
            'exp': int(st.get('exp', 0)),
            'gold': int(st.get('gold', 100000)),
            'stone': int(st.get('stone', 10000)),
            'phyForce': int(st.get('phyForce', 120)),
            'cardList': [],
            'itemList': [],
            'newTitle': [],
            'questList': _collect_active_quests(st, qs),
            'temple_badge': 0,
            'surplus_temple_badge': 0,
        })

    granted = _grant_common_rewards(cfg['rewards'], st)
    claimed.append(quest_entry)
    battle_data.save_progress(st)

    return _pack_auto(144, 'S2C_CommitQuest', {
        'result': 0,
        'questEntry': quest_entry,
        'level': granted['level'],
        'exp': granted['exp'],
        'gold': granted['gold'],
        'stone': granted['stone'],
        'phyForce': granted['phyForce'],
        'cardList': [],
        'itemList': granted['items'],
        'newTitle': granted['newTitle'],
        'questList': _collect_active_quests(st, qs),
        'temple_badge': 0,
        'surplus_temple_badge': 0,
    })


# ---------------------------------------------------------------------------
# 成就系统协议 (265->272, 263->264, 273->274)
# ---------------------------------------------------------------------------

def _sync_achievement_keys(st: Dict[str, Any], ach: Dict[str, Any]) -> Tuple[List[int], List[int]]:
    """从 PROGRESS_STATE 同步基础成就条件计数并返回 (keys, values)。"""
    prog: Dict[str, int] = dict(ach.get('progress', {}))
    lv = int(st.get('level', 1))
    # 条件 33：战队等级；条件 35：通关副本数
    prog['33'] = max(int(prog.get('33', 0)), lv)
    passed_cnt = len(st.get('passed', {}) or {})
    if passed_cnt > 0:
        prog['35'] = max(int(prog.get('35', 0)), passed_cnt)

    keys: List[int] = []
    values: List[int] = []
    for k_str in sorted(prog, key=lambda x: _to_int(x, 0)):
        keys.append(_to_int(k_str, 0))
        values.append(int(prog[k_str]))
    return keys, values


def build_s2c_get_achievement_info(payload: bytes = b'') -> bytes:
    """处理 C2S_GETACHIEVEMENTINFO(265) -> S2C_GETACHIEVEMENTINFO(272)。"""
    st = battle_data.PROGRESS_STATE
    ach = _ensure_achievement_state(st)
    keys, values = _sync_achievement_keys(st, ach)
    return _pack_auto(272, 'S2C_GetAchievementInfo', {
        'result': 0,
        'keys': keys,
        'value': values,
    })


def build_s2c_query_can_gain_achievement(payload: bytes = b'') -> bytes:
    """处理 C2S_QUERYCANGAINACHIEVEMENT(263) -> S2C_QUERYCANGAINACHIEVEMENT(264)。"""
    st = battle_data.PROGRESS_STATE
    ach = _ensure_achievement_state(st)
    keys, values = _sync_achievement_keys(st, ach)
    prog_map = dict(zip(keys, values))
    claimed = set(ach.get('claimed', []))

    can_gain: List[int] = []
    for eid in sorted(ACHIEVEMENT_CONFIGS):
        if eid in claimed:
            continue
        cfg = ACHIEVEMENT_CONFIGS[eid]
        sub_type = cfg['a_sub_type']
        need = cfg['a_param_2']
        if sub_type >= 0 and prog_map.get(sub_type, 0) >= need:
            can_gain.append(eid)

    w = codec.FastBufWriter()
    w.i32(0)  # OpResult = 0
    w.i32(len(can_gain))
    for eid in can_gain:
        w.i32(eid)
    return codec.Frame(opcode=264, payload=w.getvalue()).pack()


def build_s2c_gain_achievement(payload: bytes) -> bytes:
    """处理 C2S_GAINACHIEVEMENT(273) -> S2C_GAINACHIEVEMENT(274)。"""
    st = battle_data.PROGRESS_STATE
    ach = _ensure_achievement_state(st)

    ach_entry = -1
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        ach_entry = r.i32()

    cfg = ACHIEVEMENT_CONFIGS.get(ach_entry)
    claimed: List[int] = ach['claimed']
    result = 0

    if cfg is None:
        result = 1
    elif ach_entry not in claimed:
        rt = cfg['reward_type']
        p1 = cfg['reward_param_1']
        p2 = cfg['reward_param_2']
        if rt == 5 or rt == 6:  # 金币
            st['gold'] = int(st.get('gold', 100000)) + max(0, p1)
        elif rt == 10:  # 勇气
            st['courage'] = int(st.get('courage', 0)) + max(0, p1)
        elif rt in (4, 8) and p1 > 0:  # 道具/宝石
            battle_data.add_item(p1, max(1, p2) if p2 > 0 else 1, save=False)
        claimed.append(ach_entry)
        battle_data.save_progress(st)

    w = codec.FastBufWriter()
    w.i32(result)
    w.i32(ach_entry)
    return codec.Frame(opcode=274, payload=w.getvalue()).pack()


# ---------------------------------------------------------------------------
# 统一分发入口
# ---------------------------------------------------------------------------

QUEST_OPCODE_HANDLERS: Dict[int, Callable[[bytes], bytes]] = {
    135: build_s2c_get_quest_list,
    137: build_s2c_commit_quest,
    263: build_s2c_query_can_gain_achievement,
    265: build_s2c_get_achievement_info,
    273: build_s2c_gain_achievement,
    1157: build_s2c_commit_daily_quest,
    1159: build_s2c_get_daily_quest,
    4740: build_s2c_get_daily_quest_activity_state,
    4742: build_s2c_get_daily_quest_activity_rewards,
}


def handle_quest_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发每日任务、主线/支线任务与成就相关请求，未命中返回 None。"""
    handler = QUEST_OPCODE_HANDLERS.get(opcode)
    if handler is None:
        return None
    return handler(payload)
