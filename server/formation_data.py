"""阵型保存、战力计算与助战玩家列表协议处理模块。

覆盖协议：
- C2S_GETASSISTUSERLIST (71) -> S2C_GETASSISTUSERLIST (72)
- C2S_GETBATTLEFORMATION (89) -> S2C_GETBATTLEFORMATION (96)
- C2S_SETBATTLECOMMANDER (101) -> S2C_SETBATTLECOMMANDER (102)
- C2S_SETBATTLEMEMBER (103) -> S2C_SETBATTLEMEMBER (104)
- C2S_CALPOWER (1041) -> S2C_CALPOWER (1042)
"""
import time
from typing import Any, Dict, List, Optional

import battle_data
import codec
import fastbuf_auto

OP_C2S_GETASSISTUSERLIST = 71
OP_S2C_GETASSISTUSERLIST = 72
OP_C2S_GETBATTLEFORMATION = 89
OP_S2C_GETBATTLEFORMATION = 96
OP_C2S_SETBATTLECOMMANDER = 101
OP_S2C_SETBATTLECOMMANDER = 102
OP_C2S_SETBATTLEMEMBER = 103
OP_S2C_SETBATTLEMEMBER = 104
OP_C2S_CALPOWER = 1041
OP_S2C_CALPOWER = 1042

HANDLED_OPCODES = (
    OP_C2S_GETASSISTUSERLIST,
    OP_C2S_GETBATTLEFORMATION,
    OP_C2S_SETBATTLECOMMANDER,
    OP_C2S_SETBATTLEMEMBER,
    OP_C2S_CALPOWER,
)

# 预设助战 NPC 模板（id, 昵称, 签名, 阵营, 英雄entry, 头像entry, 公会id, 公会名, 是否好友）
_ASSIST_NPCS = [
    {
        'id': 90001,
        'name': '菊爆大队·哀木涕',
        'signature': '银鳞胸甲，蓝色品质，五金一件！',
        'faction': 1,
        'hero_entry': 0,
        'head_entry': 1,
        'guild_id': 8001,
        'guild_name': '菊爆大队',
        'is_friend': True,
        'reward_eq': 1,
    },
    {
        'id': 90002,
        'name': '暴走傻馒',
        'signature': '闭嘴！再说话电死你！',
        'faction': 1,
        'hero_entry': 1,
        'head_entry': 2,
        'guild_id': 8001,
        'guild_name': '菊爆大队',
        'is_friend': True,
        'reward_eq': 1,
    },
    {
        'id': 90003,
        'name': '神箭手劣人',
        'signature': '我的宠物可是很凶的。',
        'faction': 1,
        'hero_entry': 2,
        'head_entry': 3,
        'guild_id': 8002,
        'guild_name': '迪奥布斯',
        'is_friend': False,
        'reward_eq': 0,
    },
    {
        'id': 90004,
        'name': '圣光大小姐',
        'signature': '圣光会保佑每一个认真刷本的人。',
        'faction': 0,
        'hero_entry': 3,
        'head_entry': 4,
        'guild_id': 8003,
        'guild_name': '联盟之光',
        'is_friend': False,
        'reward_eq': 0,
    },
]


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    """跳过 16 字节 Session 头（userid: i64, key: i32, protocolKey: i32）。"""
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


def _pack_s2c(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    """使用 fastbuf_auto 序列化并打包为 codec.Frame 字节流。"""
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def calculate_card_power(card_id: int) -> int:
    """根据 PROGRESS_STATE 中英雄的等级、星级、品质、技能与装备计算单卡战力。"""
    if card_id <= 0:
        return 0
    cards_state = battle_data.PROGRESS_STATE.get('cards', {})
    cstate = cards_state.get(str(card_id))
    if cstate is None:
        return 0

    lv = max(1, int(cstate.get('level', 1)))
    star_lv = max(1, int(cstate.get('starLv', 1)))
    quality = max(1, int(cstate.get('quality', 1)))
    skills = cstate.get('skills', [1, 1, 1, 1])
    skill_sum = sum(max(1, int(s)) for s in skills) if isinstance(skills, list) else 4

    spec = battle_data._get_card_spec(card_id)
    equips = battle_data._get_card_equips(cstate, spec)
    equip_power = 0
    for eq in equips:
        eq_lv = max(1, int(eq.get('level', 1)))
        eq_q = max(1, int(eq.get('quality', 1)))
        equip_power += eq_lv * 15 + eq_q * 40

    slots = cstate.get('equipSlots', [])
    slot_power = 0
    if isinstance(slots, list):
        for slot in slots:
            if isinstance(slot, dict):
                slot_power += max(0, int(slot.get('level', 0))) * 20

    base_power = 200 + lv * 120 + (quality - 1) * 150 + skill_sum * 25 + equip_power + slot_power
    star_mult = 1.0 + (star_lv - 1) * 0.25
    return max(100, int(round(base_power * star_mult)))


def _default_formation_cards(limit: int = 5) -> List[int]:
    """按战力降序选取玩家背包前 N 张卡牌 ID。"""
    cards_state = battle_data.PROGRESS_STATE.get('cards', {})
    if not cards_state:
        return [1001, 1002, 1003, 1004]
    cids = []
    for k in cards_state:
        try:
            cids.append(int(k))
        except (TypeError, ValueError):
            continue
    cids.sort(key=lambda cid: (-calculate_card_power(cid), cid))
    return cids[:limit]


def get_or_init_formation(formation_type: int) -> Dict[str, Any]:
    """获取指定类型的阵型；若尚未设置则用最强前 5 卡初始化并持久化。"""
    formations = battle_data.PROGRESS_STATE.setdefault('formations', {})
    key = str(formation_type)
    existing = formations.get(key)
    cards_state = battle_data.PROGRESS_STATE.get('cards', {})

    if isinstance(existing, dict) and isinstance(existing.get('card_id'), list):
        valid_ids = [int(c) for c in existing['card_id'] if int(c) > 0 and str(int(c)) in cards_state]
        if valid_ids:
            captain = int(existing.get('captain_id', 0))
            if captain <= 0 or captain not in valid_ids:
                captain = valid_ids[0]
            return {
                'type': formation_type,
                'card_id': [int(c) for c in existing['card_id']],
                'captain_id': captain,
            }

    default_cards = _default_formation_cards(5)
    captain_id = default_cards[0] if default_cards else 0
    formation = {
        'type': formation_type,
        'card_id': default_cards,
        'captain_id': captain_id,
    }
    formations[key] = formation
    battle_data.save_progress(battle_data.PROGRESS_STATE)
    return dict(formation)


def build_s2c_cal_power(payload: bytes) -> bytes:
    """处理 C2S_CALPOWER(1041)，计算并返回卡牌与队伍战力。"""
    need_team_power = True
    formation_type = 0
    card_id_list: List[int] = []
    pet_uid = 0

    r = _skip_session(payload)
    if r is not None:
        try:
            if len(payload) - r.pos >= 1:
                need_team_power = r.bool()
            if len(payload) - r.pos >= 4:
                formation_type = r.i32()
            if len(payload) - r.pos >= 2:
                cnt = r.i16()
                for _ in range(max(0, cnt)):
                    if len(payload) - r.pos < 8:
                        break
                    card_id_list.append(r.i64())
            if len(payload) - r.pos >= 8:
                pet_uid = r.i64()
        except ValueError:
            pass

    if not card_id_list:
        card_id_list = list(get_or_init_formation(formation_type).get('card_id', []))

    card_power_list = [calculate_card_power(cid) for cid in card_id_list]
    team_power = sum(card_power_list)
    if pet_uid > 0 and team_power > 0:
        team_power += 300

    return _pack_s2c(OP_S2C_CALPOWER, 'S2C_CalPower', {
        'result': 0,
        'needTeamPower': need_team_power,
        'formationType': formation_type,
        'cardIdList': card_id_list,
        'teamPower': team_power,
        'cardPowerList': card_power_list,
        'petUid': pet_uid,
    })


def build_s2c_get_battle_formation(payload: bytes) -> bytes:
    """处理 C2S_GETBATTLEFORMATION(89)，返回指定阵型。"""
    formation_type = 0
    r = _skip_session(payload)
    if r is not None and len(payload) - r.pos >= 4:
        try:
            formation_type = r.i32()
        except ValueError:
            pass

    formation = get_or_init_formation(formation_type)
    return _pack_s2c(OP_S2C_GETBATTLEFORMATION, 'S2C_GetBattleFormation', {
        'result': 0,
        'formation': formation,
    })


def build_s2c_set_battle_commander(payload: bytes) -> bytes:
    """处理 C2S_SETBATTLECOMMANDER(101)，设置队长并持久化。"""
    formation_type = 0
    commander_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            if len(payload) - r.pos >= 4:
                formation_type = r.i32()
            if len(payload) - r.pos >= 8:
                commander_id = r.i64()
        except ValueError:
            pass

    formation = get_or_init_formation(formation_type)
    formation['captain_id'] = commander_id
    formations = battle_data.PROGRESS_STATE.setdefault('formations', {})
    formations[str(formation_type)] = formation
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_s2c(OP_S2C_SETBATTLECOMMANDER, 'S2C_SetBattleCommander', {
        'result': 0,
        'formation': formation,
    })


def build_s2c_set_battle_member(payload: bytes) -> bytes:
    """处理 C2S_SETBATTLEMEMBER(103)，保存阵型成员列表并持久化。"""
    formation_type = 0
    member_ids: List[int] = []
    r = _skip_session(payload)
    if r is not None:
        try:
            if len(payload) - r.pos >= 4:
                formation_type = r.i32()
            if len(payload) - r.pos >= 2:
                cnt = r.i16()
                for _ in range(max(0, cnt)):
                    if len(payload) - r.pos < 8:
                        break
                    member_ids.append(r.i64())
        except ValueError:
            pass

    formation = get_or_init_formation(formation_type)
    formation['card_id'] = member_ids
    non_zero = [cid for cid in member_ids if cid > 0]
    if non_zero:
        if formation.get('captain_id', 0) not in non_zero:
            formation['captain_id'] = non_zero[0]
    else:
        formation['captain_id'] = 0

    formations = battle_data.PROGRESS_STATE.setdefault('formations', {})
    formations[str(formation_type)] = formation
    battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack_s2c(OP_S2C_SETBATTLEMEMBER, 'S2C_SetBattleMember', {
        'result': 0,
        'formation': formation,
    })


def _build_npc_leader_card(npc: Dict[str, Any], lv: int, now: int) -> Dict[str, Any]:
    """构造 NPC 助战队长卡牌结构（符合 Card schema）。"""
    hero_entry = npc['hero_entry']
    equips = [
        {'part': p, 'entry': p, 'level': lv, 'quality': 2, 'exp': 0, 'gem': []}
        for p in range(6)
    ]
    suffixes = [{'part': p, 'dayTimes': 0, 'Exp': 0, 'attrInfo': []} for p in range(6)]
    skills = [{'skillPos': idx, 'skillLevel': lv} for idx in range(4)]
    return {
        'card_id': npc['id'] * 10 + 1,
        'cardInfo': {
            'entry': hero_entry,
            'level': lv,
            'curExp': 0,
            'skillInfo': skills,
            'quality': 2,
            'starLv': 2,
            'createTime': now,
        },
        'equipInfo': equips,
        'equipSuffix': suffixes,
    }


def build_s2c_get_assist_user_list(payload: bytes) -> bytes:
    """处理 C2S_GETASSISTUSERLIST(71)，返回 4 个预设 NPC 助战玩家。"""
    _ = payload
    now = int(time.time())
    player_lv = max(1, int(battle_data.PROGRESS_STATE.get('level', 1)))
    user_list: List[Dict[str, Any]] = []

    for idx, npc in enumerate(_ASSIST_NPCS):
        npc_lv = max(5, player_lv + 3 - idx)
        power = 1200 + npc_lv * 260 + (len(_ASSIST_NPCS) - idx) * 180
        user_list.append({
            'userInfo': {
                'id': npc['id'],
                'name': npc['name'],
                'level': npc_lv,
                'faction': npc['faction'],
                'signature': npc['signature'],
                'leaderInfo': _build_npc_leader_card(npc, npc_lv, now),
                'lastOnlineTime': now - idx * 120,
                'titleEntry': 0,
                'head_entry': npc['head_entry'],
                'head_frame_entry': 0,
                'qq_vip_type': 0,
            },
            'isFriend': npc['is_friend'],
            'reward_eq': npc['reward_eq'],
            'power': power,
            'guild_id': npc['guild_id'],
            'guild_name': npc['guild_name'],
        })

    return _pack_s2c(OP_S2C_GETASSISTUSERLIST, 'S2C_GetAssistUserList', {
        'result': 0,
        'userList': user_list,
    })


def handle_formation_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分派阵型、战力与助战协议，返回打包后的 codec.Frame 字节或 None。"""
    if opcode == OP_C2S_GETASSISTUSERLIST:
        return build_s2c_get_assist_user_list(payload)
    if opcode == OP_C2S_GETBATTLEFORMATION:
        return build_s2c_get_battle_formation(payload)
    if opcode == OP_C2S_SETBATTLECOMMANDER:
        return build_s2c_set_battle_commander(payload)
    if opcode == OP_C2S_SETBATTLEMEMBER:
        return build_s2c_set_battle_member(payload)
    if opcode == OP_C2S_CALPOWER:
        return build_s2c_cal_power(payload)
    return None
