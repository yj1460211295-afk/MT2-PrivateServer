"""好友与邮件系统（Friend & Mail）及周边社交空应答处理模块。

通过 handle_social_opcode(opcode, payload) 统一分发并返回打包后的 codec.Frame。
状态持久化在 battle_data.PROGRESS_STATE 中（mails / friends / friendReqs 等字段）。
"""
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

# AffixType 枚举值（il2cpp/dump.cs）
AFFIX_GOLD = 3
AFFIX_STONE = 4
AFFIX_PHYFORCE = 9
AFFIX_ITEM = 14

# SysMailType 枚举值（il2cpp/dump.cs）
SYS_MAIL_DEFAULT = 0
SYS_MAIL_REWARD = 2

# 好友体力领取参数
PHY_FORCE_PER_FRIEND = 2
DAILY_PHY_FORCE_ACCEPT_LIMIT = 20

# 预设 NPC 好友池（用于初始好友、好友申请、搜索/推荐/摇一摇）
_NPC_PROFILES: Dict[int, Dict[str, Any]] = {
    20001: {
        'id': 20001,
        'name': '哀木涕老铁',
        'level': 28,
        'faction': 2,
        'signature': '我可是要成为MT的牛！',
        'head_entry': 0,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 0,
        'card_level': 28,
        'card_quality': 2,
        'card_star': 3,
    },
    20002: {
        'id': 20002,
        'name': '傻馒大祭司',
        'level': 26,
        'faction': 2,
        'signature': '治疗跟上，别OT！',
        'head_entry': 1,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 1,
        'card_level': 26,
        'card_quality': 2,
        'card_star': 2,
    },
    20003: {
        'id': 20003,
        'name': '劣人神射手',
        'level': 24,
        'faction': 2,
        'signature': '百发百中，箭无虚发。',
        'head_entry': 3,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 3,
        'card_level': 24,
        'card_quality': 2,
        'card_star': 2,
    },
    20004: {
        'id': 20004,
        'name': '沐丝小天使',
        'level': 30,
        'faction': 1,
        'signature': '圣光会保佑每一位勇士。',
        'head_entry': 6,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 6,
        'card_level': 30,
        'card_quality': 3,
        'card_star': 3,
    },
    20011: {
        'id': 20011,
        'name': '呆贼潜行者',
        'level': 22,
        'faction': 2,
        'signature': '嘿嘿，背后偷袭最拿手了。',
        'head_entry': 2,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 2,
        'card_level': 22,
        'card_quality': 1,
        'card_star': 2,
    },
    20012: {
        'id': 20012,
        'name': '大小姐',
        'level': 27,
        'faction': 1,
        'signature': '本小姐的圣骑士团缺个副手！',
        'head_entry': 7,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 7,
        'card_level': 27,
        'card_quality': 2,
        'card_star': 3,
    },
    20013: {
        'id': 20013,
        'name': '方砖大法师',
        'level': 31,
        'faction': 1,
        'signature': '奥术飞弹准备就绪。',
        'head_entry': 4,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 4,
        'card_level': 31,
        'card_quality': 3,
        'card_star': 3,
    },
    20014: {
        'id': 20014,
        'name': '暗夜男',
        'level': 25,
        'faction': 1,
        'signature': '为了联盟的荣耀！',
        'head_entry': 5,
        'head_frame_entry': 0,
        'titleEntry': 0,
        'card_entry': 5,
        'card_level': 25,
        'card_quality': 2,
        'card_star': 2,
    },
}


def _skip_session(payload: bytes) -> Optional[codec.FastBufReader]:
    """跳过 16 字节 Session 头（userid: i64, key: i32, protocolKey: i32）。"""
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return r


def _pack(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


# ------------------------------------------------------------------ 邮件系统


def _seed_starter_mails(now: int) -> List[Dict[str, Any]]:
    return [
        {
            'is_sys': True,
            'mail_id': 100001,
            'sender': {
                'id': 0,
                'name': 'MT2系统',
                'head_entry': 1,
                'head_frame_entry': 0,
            },
            'content': '欢迎来到我叫MT2私服！送上新人启动礼包：金币50000、符石500、扫荡券20张，祝您冒险愉快！',
            'send_time': now - 3600,
            'is_readed': False,
            'already_pick': False,
            'sysMailType': SYS_MAIL_REWARD,
            'combat_record_id': 0,
            'valid_time': 30,
            'is_whole': True,
            'affixList': [
                {'type': AFFIX_GOLD, 'value': 0, 'count': 50000, 'level': 1, 'arg': 0},
                {'type': AFFIX_STONE, 'value': 0, 'count': 500, 'level': 1, 'arg': 0},
                {'type': AFFIX_ITEM, 'value': 936, 'count': 20, 'level': 1, 'arg': 0},
            ],
        },
        {
            'is_sys': True,
            'mail_id': 100002,
            'sender': {
                'id': 0,
                'name': '旅馆老板娘',
                'head_entry': 6,
                'head_frame_entry': 0,
            },
            'content': '冒险途中记得补充体力，为您准备了60点体力与3张小体力卡！',
            'send_time': now - 1800,
            'is_readed': False,
            'already_pick': False,
            'sysMailType': SYS_MAIL_REWARD,
            'combat_record_id': 0,
            'valid_time': 30,
            'is_whole': True,
            'affixList': [
                {'type': AFFIX_PHYFORCE, 'value': 0, 'count': 60, 'level': 1, 'arg': 0},
                {'type': AFFIX_ITEM, 'value': 2422, 'count': 3, 'level': 1, 'arg': 0},
            ],
        },
        {
            'is_sys': True,
            'mail_id': 100003,
            'sender': {
                'id': 0,
                'name': '艾泽拉斯议会',
                'head_entry': 4,
                'head_frame_entry': 0,
            },
            'content': '服务器日常维护顺利完成，当前所有副本、抽卡、好友与邮件功能均可正常体验。',
            'send_time': now - 600,
            'is_readed': False,
            'already_pick': True,
            'sysMailType': SYS_MAIL_DEFAULT,
            'combat_record_id': 0,
            'valid_time': 30,
            'is_whole': True,
            'affixList': [],
        },
    ]


def ensure_mails_seeded() -> List[Dict[str, Any]]:
    """确保邮件列表已初始化（仅在首次未初始化时写入初始欢迎邮件）。"""
    st = battle_data.PROGRESS_STATE
    if 'mails' not in st or st['mails'] is None:
        st['mails'] = _seed_starter_mails(int(time.time()))
        battle_data.save_progress(st)
    return st['mails']


def _grant_mail_affixes(affixes: List[Dict[str, Any]]) -> Tuple[int, int, int, List[Dict[str, int]]]:
    """将邮件附件发放到 PROGRESS_STATE，返回 (add_gold, add_stone, add_phy, item_list)。"""
    st = battle_data.PROGRESS_STATE
    add_gold = 0
    add_stone = 0
    add_phy = 0
    item_list: List[Dict[str, int]] = []

    for af in affixes:
        atype = int(af.get('type', -1))
        val = int(af.get('value', 0))
        cnt = int(af.get('count', 0))
        if cnt <= 0:
            continue
        if atype == AFFIX_GOLD:
            add_gold += cnt
            st['gold'] = int(st.get('gold', 0)) + cnt
        elif atype == AFFIX_STONE:
            add_stone += cnt
            st['stone'] = int(st.get('stone', 0)) + cnt
        elif atype == AFFIX_PHYFORCE:
            add_phy += cnt
            st['phyForce'] = int(st.get('phyForce', 0)) + cnt
        elif atype == AFFIX_ITEM and val >= 0:
            items = st.setdefault('items', {})
            items[str(val)] = int(items.get(str(val), 0)) + cnt
            item_list.append({'entry': val, 'num': cnt, 'diff': 0})

    return add_gold, add_stone, add_phy, item_list


def build_s2c_get_mail_list() -> bytes:
    mails = ensure_mails_seeded()
    return _pack(114, 'S2C_GetMailList', {
        'result': 0,
        'mailList': mails,
    })


def build_s2c_read_mail(payload: bytes) -> bytes:
    is_sys = True
    mail_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            is_sys = r.bool()
            mail_id = r.i64()
        except ValueError:
            pass

    mails = ensure_mails_seeded()
    changed = False
    for m in mails:
        if int(m.get('mail_id', 0)) == mail_id:
            if not m.get('is_readed', False):
                m['is_readed'] = True
                changed = True
            break
    if changed:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(130, 'S2C_ReadMail', {
        'result': 0,
        'isSys': is_sys,
        'mailId': mail_id,
    })


def build_s2c_get_whole_mail(payload: bytes) -> bytes:
    is_sys = True
    mail_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            is_sys = r.bool()
            mail_id = r.i64()
        except ValueError:
            pass

    mails = ensure_mails_seeded()
    content = ''
    for m in mails:
        if int(m.get('mail_id', 0)) == mail_id:
            content = str(m.get('content', ''))
            break

    return _pack(1652, 'S2C_GetWholeMail', {
        'result': 0,
        'isSys': is_sys,
        'mailId': mail_id,
        'content': content,
    })


def build_s2c_pick_mail_affix(payload: bytes) -> bytes:
    sys_mail_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            sys_mail_id = r.i64()
        except ValueError:
            pass

    mails = ensure_mails_seeded()
    st = battle_data.PROGRESS_STATE
    add_phy = 0
    item_list: List[Dict[str, int]] = []
    changed = False

    for m in mails:
        if int(m.get('mail_id', 0)) == sys_mail_id:
            if not m.get('already_pick', False):
                _, _, add_phy, item_list = _grant_mail_affixes(m.get('affixList', []))
                m['already_pick'] = True
                m['is_readed'] = True
                changed = True
            break

    if changed:
        battle_data.save_progress(st)

    return _pack(128, 'S2C_PickMailAffix', {
        'result': 0,
        'sysMailId': sys_mail_id,
        'gold': int(st.get('gold', 0)),
        'stone': int(st.get('stone', 0)),
        'phyForce': int(st.get('phyForce', 0)),
        'addPhyForce': add_phy,
        'itemList': item_list,
    })


def build_s2c_get_all_mail_affix() -> bytes:
    mails = ensure_mails_seeded()
    st = battle_data.PROGRESS_STATE
    total_phy = 0
    all_items: List[Dict[str, int]] = []
    claimed_sys_ids: List[int] = []

    for m in mails:
        affixes = m.get('affixList', [])
        if affixes and not m.get('already_pick', False):
            _, _, add_phy, items = _grant_mail_affixes(affixes)
            total_phy += add_phy
            all_items.extend(items)
            m['already_pick'] = True
            m['is_readed'] = True
            claimed_sys_ids.append(int(m.get('mail_id', 0)))

    if claimed_sys_ids:
        battle_data.save_progress(st)

    return _pack(4713, 'S2C_GetAllMailAffix', {
        'result': 0,
        'gold': int(st.get('gold', 0)),
        'stone': int(st.get('stone', 0)),
        'phyForce': int(st.get('phyForce', 0)),
        'addPhyForce': total_phy,
        'itemList': all_items,
        'mailIdList': [],
        'sysMailIdList': claimed_sys_ids,
    })


def build_s2c_delete_mail(payload: bytes) -> bytes:
    mail_ids: List[int] = []
    sys_mail_ids: List[int] = []
    r = _skip_session(payload)
    if r is not None:
        try:
            cnt1 = r.i16()
            for _ in range(max(0, cnt1)):
                mail_ids.append(r.i64())
            cnt2 = r.i16()
            for _ in range(max(0, cnt2)):
                sys_mail_ids.append(r.i64())
        except ValueError:
            pass

    to_delete = set(mail_ids) | set(sys_mail_ids)
    mails = ensure_mails_seeded()
    if to_delete:
        before = len(mails)
        battle_data.PROGRESS_STATE['mails'] = [
            m for m in mails if int(m.get('mail_id', 0)) not in to_delete
        ]
        if len(battle_data.PROGRESS_STATE['mails']) != before:
            battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(146, 'S2C_DeleteMail', {
        'result': 0,
        'mailIdList': mail_ids,
        'sysMailIdList': sys_mail_ids,
    })


def build_s2c_send_mail(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
            _ = r.string()
        except ValueError:
            pass
    return _pack(118, 'S2C_SendMail', {
        'result': 0,
        'targetId': target_id,
    })


# ------------------------------------------------------------------ 好友系统


def _make_leader_card(profile: Dict[str, Any], now: int) -> Dict[str, Any]:
    lv = int(profile.get('card_level', profile.get('level', 20)))
    entry = int(profile.get('card_entry', 0))
    quality = int(profile.get('card_quality', 2))
    star = int(profile.get('card_star', 2))
    skills = [{'skillPos': idx, 'skillLevel': lv} for idx in range(4)]
    return {
        'card_id': int(profile['id']) * 10 + 1,
        'cardInfo': {
            'entry': entry,
            'level': lv,
            'curExp': 0,
            'skillInfo': skills,
            'quality': quality,
            'starLv': star,
            'createTime': now - 86400,
        },
        'equipInfo': [],
        'equipSuffix': [],
    }


def _build_brief_user(uid: int, now: int) -> Dict[str, Any]:
    prof = _NPC_PROFILES.get(uid)
    if prof is None:
        prof = {
            'id': uid,
            'name': f'冒险者{uid}',
            'level': 20,
            'faction': 1,
            'signature': '一起刷副本吧！',
            'head_entry': 0,
            'head_frame_entry': 0,
            'titleEntry': 0,
            'card_entry': 0,
            'card_level': 20,
            'card_quality': 2,
            'card_star': 2,
        }
    return {
        'id': int(prof['id']),
        'name': str(prof['name']),
        'level': int(prof['level']),
        'faction': int(prof['faction']),
        'signature': str(prof['signature']),
        'leaderInfo': _make_leader_card(prof, now),
        'lastOnlineTime': now - 120,
        'titleEntry': int(prof['titleEntry']),
        'head_entry': int(prof['head_entry']),
        'head_frame_entry': int(prof['head_frame_entry']),
        'qq_vip_type': 0,
    }


def _make_friend_record(uid: int, now: int) -> Dict[str, Any]:
    return {
        'id': uid,
        'isGivePhyForceNow': True,
        'givePhyForceTime': 0,
        'acceptMinePhyForceTime': 0,
        'alreadyGivePhyForceToday': False,
        'friend_type': 1,
        'addedTime': now - 3600,
    }


def _to_wire_friend(rec: Dict[str, Any], now: int) -> Dict[str, Any]:
    uid = int(rec.get('id', 20001))
    return {
        'userInfo': _build_brief_user(uid, now),
        'isGivePhyForceNow': bool(rec.get('isGivePhyForceNow', False)),
        'givePhyForceTime': int(rec.get('givePhyForceTime', 0)),
        'acceptMinePhyForceTime': int(rec.get('acceptMinePhyForceTime', 0)),
        'alreadyGivePhyForceToday': bool(rec.get('alreadyGivePhyForceToday', False)),
        'canRecvLifeSkillAction': False,
        'canSendLifeSkillAction': False,
        'newlifeskill_phy_state': 0,
        'newlifeskill_work_endtime': 0,
        'newlifeskill_give_time': 0,
        'newlifeskill_employ_time': 0,
        'friend_type': int(rec.get('friend_type', 1)),
        'redpackage_num': 0,
        'redpackage_isdraw': False,
    }


def ensure_friends_seeded() -> Tuple[List[Dict[str, Any]], List[int]]:
    """确保好友列表与好友申请列表已初始化。"""
    st = battle_data.PROGRESS_STATE
    now = int(time.time())
    changed = False
    if 'friends' not in st or st['friends'] is None:
        st['friends'] = [
            _make_friend_record(uid, now)
            for uid in (20001, 20002, 20003, 20004)
        ]
        changed = True
    if 'friendReqs' not in st or st['friendReqs'] is None:
        st['friendReqs'] = [20011, 20012]
        changed = True
    if 'remainPhyForceAccept' not in st:
        st['remainPhyForceAccept'] = DAILY_PHY_FORCE_ACCEPT_LIMIT
        changed = True
    if changed:
        battle_data.save_progress(st)
    return st['friends'], st['friendReqs']


def _wire_friend_list() -> List[Dict[str, Any]]:
    friends, _ = ensure_friends_seeded()
    now = int(time.time())
    return [_to_wire_friend(f, now) for f in friends]


def build_s2c_get_friend_list() -> bytes:
    return _pack(20, 'S2C_GetFriendList', {
        'result': 0,
        'friendList': _wire_friend_list(),
        'userList': [],
    })


def build_s2c_get_friend_req_list() -> bytes:
    _, reqs = ensure_friends_seeded()
    now = int(time.time())
    return _pack(40, 'S2C_GetFriendReqList', {
        'result': 0,
        'friendList': [],
        'userList': [_build_brief_user(uid, now) for uid in reqs],
    })


def build_s2c_search_friend(payload: bytes) -> bytes:
    by_id_or_name = True
    target_id = 0
    target_name = ''
    r = _skip_session(payload)
    if r is not None:
        try:
            by_id_or_name = r.bool()
            target_id = r.i64()
            target_name = r.string()
        except ValueError:
            pass

    now = int(time.time())
    results: List[Dict[str, Any]] = []
    if by_id_or_name and target_id > 0:
        results.append(_build_brief_user(target_id, now))
    elif target_name:
        for uid, prof in _NPC_PROFILES.items():
            if target_name in prof['name']:
                results.append(_build_brief_user(uid, now))
        if not results:
            results.append(_build_brief_user(20013, now))
    else:
        results.append(_build_brief_user(20013, now))

    return _pack(36, 'S2C_SearchFriend', {
        'result': 0,
        'userList': results,
    })


def build_s2c_add_friend(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
        except ValueError:
            pass

    friends, reqs = ensure_friends_seeded()
    if target_id > 0 and all(int(f['id']) != target_id for f in friends):
        now = int(time.time())
        friends.append(_make_friend_record(target_id, now))
        if target_id in reqs:
            reqs.remove(target_id)
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(38, 'S2C_AddFriend', {'result': 0})


def build_s2c_agree_friend(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
        except ValueError:
            pass

    friends, reqs = ensure_friends_seeded()
    now = int(time.time())
    changed = False
    if target_id in reqs:
        reqs.remove(target_id)
        changed = True
    if target_id > 0 and all(int(f['id']) != target_id for f in friends):
        friends.append(_make_friend_record(target_id, now))
        changed = True
    if changed:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(48, 'S2C_AgreeFriend', {
        'result': 0,
        'friendList': _wire_friend_list(),
        'targetId': target_id,
    })


def build_s2c_agree_all_friend() -> bytes:
    friends, reqs = ensure_friends_seeded()
    now = int(time.time())
    if reqs:
        existing = {int(f['id']) for f in friends}
        for uid in reqs:
            if uid not in existing:
                friends.append(_make_friend_record(uid, now))
                existing.add(uid)
        reqs.clear()
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(288, 'S2C_AgreeAllFriend', {
        'result': 0,
        'friendList': _wire_friend_list(),
        'friendReqList': [],
    })


def build_s2c_refuse_friend(payload: bytes) -> bytes:
    target_id = 0
    refuse_all = False
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
            refuse_all = r.bool()
        except ValueError:
            pass

    _, reqs = ensure_friends_seeded()
    changed = False
    if refuse_all and reqs:
        reqs.clear()
        changed = True
    elif target_id in reqs:
        reqs.remove(target_id)
        changed = True
    if changed:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(50, 'S2C_RefuseFriend', {
        'result': 0,
        'targetId': target_id,
        'refuseAll': refuse_all,
    })


def build_s2c_delete_friend(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
        except ValueError:
            pass

    friends, _ = ensure_friends_seeded()
    before = len(friends)
    battle_data.PROGRESS_STATE['friends'] = [
        f for f in friends if int(f.get('id', 0)) != target_id
    ]
    if len(battle_data.PROGRESS_STATE['friends']) != before:
        battle_data.save_progress(battle_data.PROGRESS_STATE)

    return _pack(52, 'S2C_DeleteFriend', {
        'result': 0,
        'friendList': _wire_friend_list(),
        'targetId': target_id,
    })


def build_s2c_shake_friend() -> bytes:
    friends, _ = ensure_friends_seeded()
    existing = {int(f['id']) for f in friends}
    now = int(time.time())
    cands = [
        _build_brief_user(uid, now)
        for uid in _NPC_PROFILES
        if uid not in existing
    ] or [_build_brief_user(20013, now), _build_brief_user(20014, now)]
    return _pack(54, 'S2C_ShakeFriend', {
        'result': 0,
        'rndUserList': cands[:4],
    })


def build_s2c_get_recommend_friends_list() -> bytes:
    friends, _ = ensure_friends_seeded()
    existing = {int(f['id']) for f in friends}
    now = int(time.time())
    cands = [
        _build_brief_user(uid, now)
        for uid in _NPC_PROFILES
        if uid not in existing
    ]
    return _pack(4721, 'S2C_GetRecommendFriendsList', {
        'result': 0,
        'userList': cands,
    })


def build_s2c_give_friend_phy_force(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
        except ValueError:
            pass

    friends, _ = ensure_friends_seeded()
    now = int(time.time())
    for f in friends:
        if int(f.get('id', 0)) == target_id:
            f['alreadyGivePhyForceToday'] = True
            f['givePhyForceTime'] = now
            battle_data.save_progress(battle_data.PROGRESS_STATE)
            break

    return _pack(56, 'S2C_GiveFriendPhyForce', {
        'result': 0,
        'targetId': target_id,
    })


def build_s2c_accept_friend_phy_force(payload: bytes) -> bytes:
    target_id = 0
    r = _skip_session(payload)
    if r is not None:
        try:
            target_id = r.i64()
        except ValueError:
            pass

    friends, _ = ensure_friends_seeded()
    st = battle_data.PROGRESS_STATE
    remain = int(st.get('remainPhyForceAccept', DAILY_PHY_FORCE_ACCEPT_LIMIT))
    now = int(time.time())

    for f in friends:
        if int(f.get('id', 0)) == target_id:
            if f.get('isGivePhyForceNow', False) and remain > 0:
                st['phyForce'] = int(st.get('phyForce', 0)) + PHY_FORCE_PER_FRIEND
                f['isGivePhyForceNow'] = False
                f['acceptMinePhyForceTime'] = now
                remain = max(0, remain - 1)
                st['remainPhyForceAccept'] = remain
                battle_data.save_progress(st)
            break

    return _pack(64, 'S2C_AcceptFriendPhyForce', {
        'result': 0,
        'targetId': target_id,
        'phyForce': int(st.get('phyForce', 0)),
        'remainPhyForceAccept': remain,
    })


def build_s2c_accept_all_friend_phy_force() -> bytes:
    friends, _ = ensure_friends_seeded()
    st = battle_data.PROGRESS_STATE
    remain = int(st.get('remainPhyForceAccept', DAILY_PHY_FORCE_ACCEPT_LIMIT))
    now = int(time.time())
    changed = False

    for f in friends:
        if remain <= 0:
            break
        if f.get('isGivePhyForceNow', False):
            st['phyForce'] = int(st.get('phyForce', 0)) + PHY_FORCE_PER_FRIEND
            f['isGivePhyForceNow'] = False
            f['acceptMinePhyForceTime'] = now
            remain -= 1
            changed = True

    if changed:
        st['remainPhyForceAccept'] = remain
        battle_data.save_progress(st)

    return _pack(290, 'S2C_AcceptAllFriendPhyForce', {
        'result': 0,
        'friendList': _wire_friend_list(),
        'phyForce': int(st.get('phyForce', 0)),
        'remainPhyForceAccept': remain,
    })


# ------------------------------------------------------------------ 周边社交空应答


def build_s2c_qq_friends_in_game_fresh() -> bytes:
    return _pack(1400, 'S2C_QQFriendsInGame_Fresh', {
        'result': 0,
        'userList': [],
    })


def build_s2c_get_recall_details() -> bytes:
    return _pack(4135, 'S2C_GetRecallDetails', {
        'result': 0,
        'bFinished': False,
        'bBindEnable': False,
        'friends': [],
        'recallscore': 0,
    })


# ------------------------------------------------------------------ 统一分发入口


def handle_social_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    """统一分发好友、邮件及关联社交协议请求，未命中返回 None。"""
    # Mail
    if opcode == 113:  # C2S_GETMAILLIST
        return build_s2c_get_mail_list()
    if opcode == 117:  # C2S_SENDMAIL
        return build_s2c_send_mail(payload)
    if opcode == 121:  # C2S_PICKMAILAFFIX
        return build_s2c_pick_mail_affix(payload)
    if opcode == 129:  # C2S_READMAIL
        return build_s2c_read_mail(payload)
    if opcode == 145:  # C2S_DELETEMAIL
        return build_s2c_delete_mail(payload)
    if opcode == 1651:  # C2S_GETWHOLEMAILCONTENT
        return build_s2c_get_whole_mail(payload)
    if opcode == 4712:  # C2S_GETALLMAILAFFIX
        return build_s2c_get_all_mail_affix()

    # Friend
    if opcode == 19:  # C2S_GETFRIENDLIST
        return build_s2c_get_friend_list()
    if opcode == 35:  # C2S_SEARCHFRIEND
        return build_s2c_search_friend(payload)
    if opcode == 37:  # C2S_ADDFRIEND
        return build_s2c_add_friend(payload)
    if opcode == 39:  # C2S_GETFRIENDREQLIST
        return build_s2c_get_friend_req_list()
    if opcode == 41:  # C2S_AGREEFRIEND
        return build_s2c_agree_friend(payload)
    if opcode == 49:  # C2S_REFUSEFRIEND
        return build_s2c_refuse_friend(payload)
    if opcode == 51:  # C2S_DELETEFRIEND
        return build_s2c_delete_friend(payload)
    if opcode == 53:  # C2S_SHAKEFRIEND
        return build_s2c_shake_friend()
    if opcode == 55:  # C2S_GIVEFRIENDPHYFORCE
        return build_s2c_give_friend_phy_force(payload)
    if opcode == 57:  # C2S_ACCEPTFRIENDPHYFORCE
        return build_s2c_accept_friend_phy_force(payload)
    if opcode == 281:  # C2S_AGREEALLFRIEND
        return build_s2c_agree_all_friend()
    if opcode == 289:  # C2S_ACCEPTALLFRIENDPHYFORCE
        return build_s2c_accept_all_friend_phy_force()
    if opcode == 4720:  # C2S_GETRECOMMENDFRIENDSLIST
        return build_s2c_get_recommend_friends_list()

    # QQ Friends / Recall
    if opcode == 1399:  # C2S_QQFRIENDSINGAME_FRESH
        return build_s2c_qq_friends_in_game_fresh()
    if opcode == 4134:  # C2S_GETRECALLDETAILS
        return build_s2c_get_recall_details()

    return None
