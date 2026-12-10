"""宠物、宝石、史诗/橙武/觉醒武器与卡牌核心养成协议处理模块。

覆盖协议（共 66 对 C2S -> S2C）：
1. 宠物系统（13 对）：
   - C2S_GETPETSLIST (4418) -> S2C_GETPETSLIST (4419)
   - C2S_PETCOMPOSE (4420) -> S2C_PETCOMPOSE (4421)
   - C2S_PETLVUP (4422) -> S2C_PETLVUP (4423)
   - C2S_PETSKILLLVUP (4424) -> S2C_PETSKILLLVUP (4425)
   - C2S_PETUPGRADEQUALITY (4432) -> S2C_PETUPGRADEQUALITY (4433)
   - C2S_PETSELECTCOMBAT (4434) -> S2C_PETSELECTCOMBAT (4435)
   - C2S_GET_PET_FETTERS (4438) -> S2C_GET_PET_FETTERS (4439)
   - C2S_PET_FETTERS (4440) -> S2C_PET_FETTERS (4441)
   - C2S_GET_PET_GENIUS (4448) -> S2C_GET_PET_GENIUS (4449)
   - C2S_PET_GENIUS_START (4450) -> S2C_PET_GENIUS_START (4451)
   - C2S_PET_GENIUS_LEVUP (4452) -> S2C_PET_GENIUS_LEVUP (4453)
   - C2S_GETPETCOMBAT (4614) -> S2C_GETPETCOMBAT (4615)
   - C2S_PETENHANCEUNLOCK (5477) -> S2C_PETENHANCEUNLOCK (5478)
2. 宝石与卡槽镶嵌系统（8 对）：
   - C2S_GETGEMBAG (81) -> S2C_GETGEMBAG (82)
   - C2S_EQUIPINLAYGEM (85) -> S2C_EQUIPINLAYGEM (86)
   - C2S_ENCHASECARDGEM (1607) -> S2C_ENCHASECARDGEM (1608)
   - C2S_REMOVECARDGEM (1609) -> S2C_REMOVECARDGEM (1616)
   - C2S_BATCHCOMPOSECARDGEM (2150) -> S2C_BATCHCOMPOSECARDGEM (2151)
   - C2S_BATCHREMOVECARDGEM (2152) -> S2C_BATCHREMOVECARDGEM (2153)
   - C2S_BATCHENCHASECARDGEM (2160) -> S2C_BATCHENCHASECARDGEM (2161)
   - C2S_FORTGEMREFINERY (2388) -> S2C_FORTGEMREFINERY (2389)
3. 史诗/橙武/觉醒武器系统（24 对）：
   - C2S_EPICWEAPONCOMPOSE (1940) -> S2C_EPICWEAPONCOMPOSE (1941)
   - C2S_EPICWEAPONCULTIVATE (1942) -> S2C_EPICWEAPONCULTIVATE (1943)
   - C2S_EPICWEAPONEQUIP (1944) -> S2C_EPICWEAPONEQUIP (1945)
   - C2S_EPICWEAPONUNEQUIP (2048) -> S2C_EPICWEAPONUNEQUIP (2049)
   - C2S_EPICWEAPONSELL (2050) -> S2C_EPICWEAPONSELL (2051)
   - C2S_GETEPICWEAPONDATA (2052) -> S2C_GETEPICWEAPONDATA (2053)
   - C2S_GETEPICWEAPONROBLIST (2054) -> S2C_GETEPICWEAPONROBLIST (2055)
   - C2S_EPICWEAPONROBBEGIN (2056) -> S2C_EPICWEAPONROBBEGIN (2057)
   - C2S_EPICWEAPONROBEND (2082) -> S2C_EPICWEAPONROBEND (2083)
   - C2S_ORANGEQUESTACTIVE (2114) -> S2C_ORANGEQUESTACTIVE (2115)
   - C2S_ORANGEQUESTINFO (2116) -> S2C_ORANGEQUESTINFO (2117)
   - C2S_ORANGEDUPCOMBATREQ (2146) -> S2C_ORANGEDUPCOMBATREQ (2147)
   - C2S_ORANGEDUPCOMBATENDREQ (2148) -> S2C_ORANGEDUPCOMBATENDREQ (2149)
   - C2S_COMPOSEORANGEEPICWEAPON (2162) -> S2C_COMPOSEORANGEEPICWEAPON (2163)
   - C2S_BUYEPICWEAPONPROTECT (2176) -> S2C_BUYEPICWEAPONPROTECT (2177)
   - C2S_EPICWEAPONSMASH (2178) -> S2C_EPICWEAPONSMASH (2179)
   - C2S_EPICWEAPONBREAKPROTECT (2192) -> S2C_EPICWEAPONBREAKPROTECT (2193)
   - C2S_ORANGEWEAPONREFRESHPROP (2328) -> S2C_ORANGEWEAPONREFRESHPROP (2329)
   - C2S_ORANGEWEAPONPROPSAVE (2344) -> S2C_ORANGEWEAPONPROPSAVE (2345)
   - C2S_ORANGEWEAPONLOCK (2354) -> S2C_ORANGEWEAPONLOCK (2355)
   - C2S_EPICWEAPONAWAKE (5155) -> S2C_EPICWEAPONAWAKE (5156)
   - C2S_AWAKENWEAPONSWALLOW (5157) -> S2C_AWAKENWEAPONSWALLOW (5158)
   - C2S_AWAKENWEAPONEVOLVE (5159) -> S2C_AWAKENWEAPONEVOLVE (5160)
   - C2S_EPICWEAPONONEKEYLEVELUP (5161) -> S2C_EPICWEAPONONEKEYLEVELUP (5168)
4. 卡牌核心养成与魂印/祝福/邪能/技能点系统（22 对）：
   - C2S_REQCARDBREAK (33) -> S2C_REQCARDBREAK (34)
   - C2S_REQCARDSKILLLVLUP (133) -> S2C_REQCARDSKILLLVLUP (134)
   - C2S_INLAYFETTERCARD (615) -> S2C_INLAYFETTERCARD (616)
   - C2S_BUYSKILLPOINT (1031) -> S2C_BUYSKILLPOINT (1032)
   - C2S_CARDENGRAVE (1888) -> S2C_CARDENGRAVE (1889)
   - C2S_CARDLVUP (2136) -> S2C_CARDLVUP (2137)
   - C2S_CHANGECARDSKIN (4116) -> S2C_CHANGECARDSKIN (4117)
   - C2S_CARDENHANCE (4160) -> S2C_CARDENHANCE (4161)
   - C2S_HANDLECARDENHANCERESULT (4162) -> S2C_HANDLECARDENHANCERESULT (4163)
   - C2S_GETCARDSKINBAG (4184) -> S2C_GETCARDSKINBAG (4185)
   - C2S_CARDAROUSALLVUP (4210) -> S2C_CARDAROUSALLVUP (4211)
   - C2S_CARDAROUSALENHANCELVUP (4212) -> S2C_CARDAROUSALENHANCELVUP (4213)
   - C2S_ACTIVECARDFEL (4658) -> S2C_ACTIVECARDFEL (4659)
   - C2S_GETCARDBLESSINFO (5009) -> S2C_GETCARDBLESSINFO (5010)
   - C2S_ACTIVATECARDBLESS (5011) -> S2C_ACTIVATECARDBLESS (5012)
   - C2S_CARDBLESSADD (5015) -> S2C_CARDBLESSADD (5016)
   - C2S_USERSOULMARKINFO (5185) -> S2C_USERSOULMARKINFO (5186)
   - C2S_USERBUILDSOULMARK (5187) -> S2C_USERBUILDSOULMARK (5188)
   - C2S_USERMERGESOULMARK (5189) -> S2C_USERMERGESOULMARK (5190)
   - C2S_USERWASHSOULMARK (5191) -> S2C_USERWASHSOULMARK (5192)
   - C2S_USEREQUIPSOULMARK (5193) -> S2C_USEREQUIPSOULMARK (5200)
   - C2S_USERSOULMARKLOCK (5201) -> S2C_USERSOULMARKLOCK (5202)
"""
import time
from typing import Any, Dict, List, Optional, Tuple

import battle_data
import codec
import fastbuf_auto

# ---- Pet opcodes ----
OP_C2S_GETPETSLIST = 4418
OP_S2C_GETPETSLIST = 4419
OP_C2S_PETCOMPOSE = 4420
OP_S2C_PETCOMPOSE = 4421
OP_C2S_PETLVUP = 4422
OP_S2C_PETLVUP = 4423
OP_C2S_PETSKILLLVUP = 4424
OP_S2C_PETSKILLLVUP = 4425
OP_C2S_PETUPGRADEQUALITY = 4432
OP_S2C_PETUPGRADEQUALITY = 4433
OP_C2S_PETSELECTCOMBAT = 4434
OP_S2C_PETSELECTCOMBAT = 4435
OP_C2S_GET_PET_FETTERS = 4438
OP_S2C_GET_PET_FETTERS = 4439
OP_C2S_PET_FETTERS = 4440
OP_S2C_PET_FETTERS = 4441
OP_C2S_GET_PET_GENIUS = 4448
OP_S2C_GET_PET_GENIUS = 4449
OP_C2S_PET_GENIUS_START = 4450
OP_S2C_PET_GENIUS_START = 4451
OP_C2S_PET_GENIUS_LEVUP = 4452
OP_S2C_PET_GENIUS_LEVUP = 4453
OP_C2S_GETPETCOMBAT = 4614
OP_S2C_GETPETCOMBAT = 4615
OP_C2S_PETENHANCEUNLOCK = 5477
OP_S2C_PETENHANCEUNLOCK = 5478

# ---- Gem opcodes ----
OP_C2S_GETGEMBAG = 81
OP_S2C_GETGEMBAG = 82
OP_C2S_EQUIPINLAYGEM = 85
OP_S2C_EQUIPINLAYGEM = 86
OP_C2S_ENCHASECARDGEM = 1607
OP_S2C_ENCHASECARDGEM = 1608
OP_C2S_REMOVECARDGEM = 1609
OP_S2C_REMOVECARDGEM = 1616
OP_C2S_BATCHCOMPOSECARDGEM = 2150
OP_S2C_BATCHCOMPOSECARDGEM = 2151
OP_C2S_BATCHREMOVECARDGEM = 2152
OP_S2C_BATCHREMOVECARDGEM = 2153
OP_C2S_BATCHENCHASECARDGEM = 2160
OP_S2C_BATCHENCHASECARDGEM = 2161
OP_C2S_FORTGEMREFINERY = 2388
OP_S2C_FORTGEMREFINERY = 2389

# ---- EpicWeapon / OrangeWeapon / AwakenWeapon opcodes ----
OP_C2S_EPICWEAPONCOMPOSE = 1940
OP_S2C_EPICWEAPONCOMPOSE = 1941
OP_C2S_EPICWEAPONCULTIVATE = 1942
OP_S2C_EPICWEAPONCULTIVATE = 1943
OP_C2S_EPICWEAPONEQUIP = 1944
OP_S2C_EPICWEAPONEQUIP = 1945
OP_C2S_EPICWEAPONUNEQUIP = 2048
OP_S2C_EPICWEAPONUNEQUIP = 2049
OP_C2S_EPICWEAPONSELL = 2050
OP_S2C_EPICWEAPONSELL = 2051
OP_C2S_GETEPICWEAPONDATA = 2052
OP_S2C_GETEPICWEAPONDATA = 2053
OP_C2S_GETEPICWEAPONROBLIST = 2054
OP_S2C_GETEPICWEAPONROBLIST = 2055
OP_C2S_EPICWEAPONROBBEGIN = 2056
OP_S2C_EPICWEAPONROBBEGIN = 2057
OP_C2S_EPICWEAPONROBEND = 2082
OP_S2C_EPICWEAPONROBEND = 2083
OP_C2S_ORANGEQUESTACTIVE = 2114
OP_S2C_ORANGEQUESTACTIVE = 2115
OP_C2S_ORANGEQUESTINFO = 2116
OP_S2C_ORANGEQUESTINFO = 2117
OP_C2S_ORANGEDUPCOMBATREQ = 2146
OP_S2C_ORANGEDUPCOMBATREQ = 2147
OP_C2S_ORANGEDUPCOMBATENDREQ = 2148
OP_S2C_ORANGEDUPCOMBATENDREQ = 2149
OP_C2S_COMPOSEORANGEEPICWEAPON = 2162
OP_S2C_COMPOSEORANGEEPICWEAPON = 2163
OP_C2S_BUYEPICWEAPONPROTECT = 2176
OP_S2C_BUYEPICWEAPONPROTECT = 2177
OP_C2S_EPICWEAPONSMASH = 2178
OP_S2C_EPICWEAPONSMASH = 2179
OP_C2S_EPICWEAPONBREAKPROTECT = 2192
OP_S2C_EPICWEAPONBREAKPROTECT = 2193
OP_C2S_ORANGEWEAPONREFRESHPROP = 2328
OP_S2C_ORANGEWEAPONREFRESHPROP = 2329
OP_C2S_ORANGEWEAPONPROPSAVE = 2344
OP_S2C_ORANGEWEAPONPROPSAVE = 2345
OP_C2S_ORANGEWEAPONLOCK = 2354
OP_S2C_ORANGEWEAPONLOCK = 2355
OP_C2S_EPICWEAPONAWAKE = 5155
OP_S2C_EPICWEAPONAWAKE = 5156
OP_C2S_AWAKENWEAPONSWALLOW = 5157
OP_S2C_AWAKENWEAPONSWALLOW = 5158
OP_C2S_AWAKENWEAPONEVOLVE = 5159
OP_S2C_AWAKENWEAPONEVOLVE = 5160
OP_C2S_EPICWEAPONONEKEYLEVELUP = 5161
OP_S2C_EPICWEAPONONEKEYLEVELUP = 5168

# ---- Core card nurture & SoulMark / Bless / Fel / SkillPoint opcodes ----
OP_C2S_REQCARDBREAK = 33
OP_S2C_REQCARDBREAK = 34
OP_C2S_REQCARDSKILLLVLUP = 133
OP_S2C_REQCARDSKILLLVLUP = 134
OP_C2S_INLAYFETTERCARD = 615
OP_S2C_INLAYFETTERCARD = 616
OP_C2S_BUYSKILLPOINT = 1031
OP_S2C_BUYSKILLPOINT = 1032
OP_C2S_CARDENGRAVE = 1888
OP_S2C_CARDENGRAVE = 1889
OP_C2S_CARDLVUP = 2136
OP_S2C_CARDLVUP = 2137
OP_C2S_CHANGECARDSKIN = 4116
OP_S2C_CHANGECARDSKIN = 4117
OP_C2S_CARDENHANCE = 4160
OP_S2C_CARDENHANCE = 4161
OP_C2S_HANDLECARDENHANCERESULT = 4162
OP_S2C_HANDLECARDENHANCERESULT = 4163
OP_C2S_GETCARDSKINBAG = 4184
OP_S2C_GETCARDSKINBAG = 4185
OP_C2S_CARDAROUSALLVUP = 4210
OP_S2C_CARDAROUSALLVUP = 4211
OP_C2S_CARDAROUSALENHANCELVUP = 4212
OP_S2C_CARDAROUSALENHANCELVUP = 4213
OP_C2S_ACTIVECARDFEL = 4658
OP_S2C_ACTIVECARDFEL = 4659
OP_C2S_GETCARDBLESSINFO = 5009
OP_S2C_GETCARDBLESSINFO = 5010
OP_C2S_ACTIVATECARDBLESS = 5011
OP_S2C_ACTIVATECARDBLESS = 5012
OP_C2S_CARDBLESSADD = 5015
OP_S2C_CARDBLESSADD = 5016
OP_C2S_USERSOULMARKINFO = 5185
OP_S2C_USERSOULMARKINFO = 5186
OP_C2S_USERBUILDSOULMARK = 5187
OP_S2C_USERBUILDSOULMARK = 5188
OP_C2S_USERMERGESOULMARK = 5189
OP_S2C_USERMERGESOULMARK = 5190
OP_C2S_USERWASHSOULMARK = 5191
OP_S2C_USERWASHSOULMARK = 5192
OP_C2S_USEREQUIPSOULMARK = 5193
OP_S2C_USEREQUIPSOULMARK = 5200
OP_C2S_USERSOULMARKLOCK = 5201
OP_S2C_USERSOULMARKLOCK = 5202


# ---------------------------------------------------------------------------
# Helpers: Session, FastBuf packing, Item/Currency, Card builder
# ---------------------------------------------------------------------------

class _SafeReader:
    def __init__(self, reader: codec.FastBufReader) -> None:
        self._r = reader

    def i16(self, default: int = 0) -> int:
        try:
            return self._r.i16()
        except ValueError:
            return default

    def i32(self, default: int = 0) -> int:
        try:
            return self._r.i32()
        except ValueError:
            return default

    def i64(self, default: int = 0) -> int:
        try:
            return self._r.i64()
        except ValueError:
            return default

    def bool(self, default: bool = False) -> bool:
        try:
            return self._r.bool()
        except ValueError:
            return default


def _skip_session(payload: bytes) -> Optional[_SafeReader]:
    if len(payload) < 16:
        return None
    r = codec.FastBufReader(payload)
    r.i64()
    r.i32()
    r.i32()
    return _SafeReader(r)


def _pack_s2c(s2c_opcode: int, class_name: str, overrides: Dict[str, Any]) -> bytes:
    payload = fastbuf_auto.encode_class(class_name, overrides=overrides)
    return codec.Frame(opcode=s2c_opcode, payload=payload).pack()


def _state() -> Dict[str, Any]:
    return battle_data.PROGRESS_STATE


def _save() -> None:
    battle_data.save_progress(_state())


def _get_gold() -> int:
    return int(_state().get('gold', 100000))


def _spend_gold(amount: int) -> int:
    cur = _get_gold()
    new_val = max(0, cur - max(0, int(amount)))
    _state()['gold'] = new_val
    return new_val


def _get_stone() -> int:
    return int(_state().get('stone', 10000))


def _spend_stone(amount: int) -> int:
    cur = _get_stone()
    new_val = max(0, cur - max(0, int(amount)))
    _state()['stone'] = new_val
    return new_val


def _get_item_count(entry: int) -> int:
    return int(_state().get('items', {}).get(str(entry), 0))


def _change_item(entry: int, delta: int) -> Dict[str, int]:
    items = _state().setdefault('items', {})
    cur = int(items.get(str(entry), 0))
    new_num = max(0, cur + int(delta))
    if new_num > 0:
        items[str(entry)] = new_num
    else:
        items.pop(str(entry), None)
    return {'entry': int(entry), 'num': new_num, 'diff': int(new_num - cur)}


def _ensure_card_state(card_id: int) -> Dict[str, Any]:
    cards = _state().setdefault('cards', {})
    cstate = cards.get(str(card_id))
    if cstate is None:
        cstate = {'level': 1, 'curExp': 0, 'starLv': 1, 'quality': 1, 'skills': [1, 1, 1, 1]}
        cards[str(card_id)] = cstate
    return cstate


def _find_card_id_by_entry(card_entry: int) -> Optional[int]:
    cards = _state().get('cards', {})
    for cid_str in cards:
        cid = int(cid_str)
        spec = battle_data._get_card_spec(cid)
        if int(spec.get('entry', -1)) == int(card_entry):
            return cid
    return None


def _build_card_dict(card_id: int) -> Dict[str, Any]:
    spec = battle_data._get_card_spec(card_id)
    base = battle_data._build_card_dict(card_id, spec, int(time.time()))
    cstate = _ensure_card_state(card_id)

    # Overlay nurture fields stored on cstate
    gem_slots = cstate.get('cardGemInfo')
    if not isinstance(gem_slots, list) or len(gem_slots) < 6:
        gem_slots = [{'part': p, 'isOpen': 1, 'entry': 0} for p in range(6)]
    base['cardGemInfo'] = gem_slots
    base['engraveData'] = int(cstate.get('engraveData', 0))
    base['epicWeaponId'] = int(cstate.get('epicWeaponId', 0))
    base['cur_skin'] = int(cstate.get('cur_skin', 0))
    if 'cardEnhanceAttr' in cstate:
        base['cardEnhanceAttr'] = cstate['cardEnhanceAttr']
    if 'cardEnhanceAward' in cstate:
        base['cardEnhanceAward'] = cstate['cardEnhanceAward']
    if 'cardArousal' in cstate:
        base['cardArousal'] = cstate['cardArousal']
    if 'cardBlessAward' in cstate:
        base['cardBlessAward'] = cstate['cardBlessAward']
    if 'cardFel' in cstate:
        base['cardFel'] = cstate['cardFel']
    if 'engrave_level' in cstate:
        base['engrave_level'] = list(cstate['engrave_level'])
    return base


# ---------------------------------------------------------------------------
# 1. Pet system
# ---------------------------------------------------------------------------

def _ensure_pets_state() -> Dict[str, Dict[str, Any]]:
    return _state().setdefault('pets', {})


def _next_pet_unid() -> int:
    nxt = int(_state().get('nextPetUnid', 100001))
    _state()['nextPetUnid'] = nxt + 1
    return nxt


def _default_pet(entry: int, unid: Optional[int] = None) -> Dict[str, Any]:
    return {
        'unid': int(unid if unid is not None else _next_pet_unid()),
        'entry': int(entry),
        'level': 1,
        'exp': 0,
        'quality': 1,
        'day_levupcount': 0,
        'skills': [
            {'entry': int(entry) * 10 + 1, 'level': 1},
            {'entry': int(entry) * 10 + 2, 'level': 1},
        ],
        'enhance_lev': 0,
        'enhance_skill': 0,
    }


def _find_pet_by_unid(unid: int) -> Optional[Dict[str, Any]]:
    pets = _ensure_pets_state()
    if str(unid) in pets:
        return pets[str(unid)]
    for p in pets.values():
        if int(p.get('unid', 0)) == int(unid):
            return p
    return None


def _find_pet_by_entry(entry: int) -> Optional[Dict[str, Any]]:
    pets = _ensure_pets_state()
    for p in pets.values():
        if int(p.get('entry', 0)) == int(entry):
            return p
    return None


def _pet_wire(p: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'unid': int(p.get('unid', 0)),
        'entry': int(p.get('entry', 0)),
        'level': int(p.get('level', 1)),
        'exp': int(p.get('exp', 0)),
        'quality': int(p.get('quality', 1)),
        'day_levupcount': int(p.get('day_levupcount', 0)),
        'skills': list(p.get('skills', [])),
        'enhance_lev': int(p.get('enhance_lev', 0)),
        'enhance_skill': int(p.get('enhance_skill', 0)),
    }


def _handle_get_pets_list(_payload: bytes) -> bytes:
    pets = _ensure_pets_state()
    combat = [int(x) for x in _state().get('combatPets', [])]
    return _pack_s2c(OP_S2C_GETPETSLIST, 'S2C_GetPetsList', {
        'result': 0,
        'petsList': [_pet_wire(p) for p in pets.values()],
        'combatPets': combat,
    })


def _handle_pet_compose(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_entry = r.i16() if r else 1
    pets = _ensure_pets_state()
    existing = _find_pet_by_entry(pet_entry)
    if existing is None:
        pet = _default_pet(pet_entry)
        pets[str(pet['unid'])] = pet
    else:
        pet = existing
    item_change = _change_item(pet_entry, -10) if _get_item_count(pet_entry) >= 10 else {'entry': pet_entry, 'num': _get_item_count(pet_entry), 'diff': 0}
    _save()
    return _pack_s2c(OP_S2C_PETCOMPOSE, 'S2C_PetCompose', {
        'result': 0,
        'itemChange': item_change,
        'newPet': _pet_wire(pet),
    })


def _handle_pet_lv_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_entry = r.i32() if r else 1
    cost_gold = r.i32() if r else 1000
    pet = _find_pet_by_entry(pet_entry) or _find_pet_by_unid(pet_entry)
    if pet is None:
        pet = _default_pet(pet_entry)
        _ensure_pets_state()[str(pet['unid'])] = pet
    pet['level'] = int(pet.get('level', 1)) + 1
    pet['day_levupcount'] = int(pet.get('day_levupcount', 0)) + 1
    rem_gold = _spend_gold(max(100, cost_gold))
    _save()
    return _pack_s2c(OP_S2C_PETLVUP, 'S2C_PetLvUp', {
        'result': 0,
        'pet': _pet_wire(pet),
        'gold': rem_gold,
    })


def _handle_pet_skill_lv_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_unid = r.i64() if r else 0
    skill_entry = r.i16() if r else 0
    pet = _find_pet_by_unid(pet_unid)
    if pet is None:
        pet = _default_pet(max(1, pet_unid & 0xFFFF), unid=pet_unid or _next_pet_unid())
        _ensure_pets_state()[str(pet['unid'])] = pet
    skills = pet.setdefault('skills', [])
    found = False
    for sk in skills:
        if int(sk.get('entry', 0)) == int(skill_entry):
            sk['level'] = int(sk.get('level', 1)) + 1
            found = True
            break
    if not found:
        skills.append({'entry': int(skill_entry), 'level': 2})
    _spend_gold(500)
    _save()
    return _pack_s2c(OP_S2C_PETSKILLLVUP, 'S2C_PetSkillLvUp', {
        'result': 0,
        'pet': _pet_wire(pet),
        'itemChange': {'entry': 0, 'num': 0, 'diff': 0},
    })


def _handle_pet_upgrade_quality(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_entry = r.i32() if r else 1
    pet = _find_pet_by_entry(pet_entry) or _find_pet_by_unid(pet_entry)
    if pet is None:
        pet = _default_pet(pet_entry)
        _ensure_pets_state()[str(pet['unid'])] = pet
    pet['quality'] = min(10, int(pet.get('quality', 1)) + 1)
    _save()
    return _pack_s2c(OP_S2C_PETUPGRADEQUALITY, 'S2C_PetUpgradeQuality', {
        'result': 0,
        'itemChange': {'entry': 0, 'num': 0, 'diff': 0},
        'pet': _pet_wire(pet),
    })


def _handle_pet_select_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    combat_pets: List[int] = []
    if r:
        cnt = r.i16()
        combat_pets = [r.i64() for _ in range(max(0, cnt))]
    _state()['combatPets'] = combat_pets
    _save()
    return _pack_s2c(OP_S2C_PETSELECTCOMBAT, 'S2C_PetSelectCombat', {
        'result': 0,
        'combatPets': combat_pets,
    })


def _handle_get_pet_fetters(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_id = r.i64() if r else 0
    fetters = _state().get('petFetters', {}).get(str(pet_id), [])
    return _pack_s2c(OP_S2C_GET_PET_FETTERS, 'S2C_Get_Pet_Fetters', {
        'result': 0,
        'pet_fetter': {'pet_id': pet_id, 'pet_fetters': [int(x) for x in fetters]},
    })


def _handle_pet_fetters(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_id0 = r.i64() if r else 0
    pet_id1 = r.i64() if r else 0
    bfetter = r.bool() if r else True
    all_fetters = _state().setdefault('petFetters', {})
    lst = [int(x) for x in all_fetters.get(str(pet_id0), [])]
    if bfetter:
        if pet_id1 not in lst:
            lst.append(pet_id1)
    else:
        lst = [x for x in lst if x != pet_id1]
    all_fetters[str(pet_id0)] = lst
    _save()
    return _pack_s2c(OP_S2C_PET_FETTERS, 'S2C_Pet_Fetters', {
        'result': 0,
        'pet_fetter': {'pet_id': pet_id0, 'pet_fetters': lst},
    })


def _get_pet_genius_record(pet_id: int) -> Dict[str, Any]:
    all_g = _state().setdefault('petGenius', {})
    rec = all_g.get(str(pet_id))
    if rec is None:
        pet = _find_pet_by_unid(pet_id)
        rec = {
            'pet_id': int(pet_id),
            'pet_entry': int(pet.get('entry', 1)) if pet else 1,
            'genius': [],
        }
        all_g[str(pet_id)] = rec
    return rec


def _handle_get_pet_genius(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_id = r.i64() if r else 0
    rec = _get_pet_genius_record(pet_id)
    return _pack_s2c(OP_S2C_GET_PET_GENIUS, 'S2C_Get_Pet_Genius', {
        'result': 0,
        'pet_genius': rec,
    })


def _handle_pet_genius_start(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_id = r.i64() if r else 0
    genius_entry = r.i32() if r else 1
    rec = _get_pet_genius_record(pet_id)
    glist = rec.setdefault('genius', [])
    if not any(int(g.get('geniusEntry', 0)) == genius_entry for g in glist):
        glist.append({'geniusEntry': genius_entry, 'lev': 1})
    _save()
    return _pack_s2c(OP_S2C_PET_GENIUS_START, 'S2C_Pet_Genius_Start', {
        'result': 0,
        'pet_genius': rec,
    })


def _handle_pet_genius_levup(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_id = r.i64() if r else 0
    genius_entry = r.i32() if r else 1
    _req_lev = r.i32() if r else 1
    rec = _get_pet_genius_record(pet_id)
    glist = rec.setdefault('genius', [])
    found = False
    for g in glist:
        if int(g.get('geniusEntry', 0)) == genius_entry:
            g['lev'] = int(g.get('lev', 1)) + 1
            found = True
            break
    if not found:
        glist.append({'geniusEntry': genius_entry, 'lev': max(2, _req_lev + 1)})
    rem_gold = _spend_gold(1000)
    rem_stone = _get_stone()
    _save()
    return _pack_s2c(OP_S2C_PET_GENIUS_LEVUP, 'S2C_Pet_Genius_LevUp', {
        'result': 0,
        'item': {'entry': 0, 'num': 0, 'diff': 0},
        'gold': rem_gold,
        'stone': rem_stone,
        'pet_genius': rec,
    })


def _handle_get_pet_combat(payload: bytes) -> bytes:
    r = _skip_session(payload)
    uids: List[int] = []
    if r:
        cnt = r.i16()
        uids = [r.i64() for _ in range(max(0, cnt))]
    pets = _ensure_pets_state()
    combat_ids = [int(x) for x in _state().get('combatPets', [])]
    first_pet = None
    if combat_ids:
        first_pet = _find_pet_by_unid(combat_ids[0])
    if first_pet is None and pets:
        first_pet = next(iter(pets.values()))
    pet_info = []
    for uid in uids:
        pet_info.append({
            'otherUid': uid,
            'entry': int(first_pet.get('entry', 1)) if first_pet else 1,
            'level': int(first_pet.get('level', 1)) if first_pet else 1,
            'quality': int(first_pet.get('quality', 1)) if first_pet else 1,
        })
    return _pack_s2c(OP_S2C_GETPETCOMBAT, 'S2C_GetPetCombat', {
        'result': 0,
        'type': 0,
        'petInfo': pet_info,
    })


def _handle_pet_enhance_unlock(payload: bytes) -> bytes:
    r = _skip_session(payload)
    pet_unid = r.i64() if r else 0
    unlock_type = r.i32() if r else 0
    pet = _find_pet_by_unid(pet_unid)
    if pet is None:
        pet = _default_pet(max(1, pet_unid & 0xFFFF), unid=pet_unid or _next_pet_unid())
        _ensure_pets_state()[str(pet['unid'])] = pet
    if unlock_type == 0:
        pet['enhance_lev'] = int(pet.get('enhance_lev', 0)) + 1
    else:
        pet['enhance_skill'] = int(pet.get('enhance_skill', 0)) + 1
    _save()
    return _pack_s2c(OP_S2C_PETENHANCEUNLOCK, 'S2C_PetEnhanceUnlock', {
        'result': 0,
        'pet': _pet_wire(pet),
        'itemChange': [],
        'unlock_type': unlock_type,
    })


# ---------------------------------------------------------------------------
# 2. Gem & CardGem system
# ---------------------------------------------------------------------------

def _ensure_gems_state() -> Dict[str, int]:
    return _state().setdefault('gems', {})


def _handle_get_gem_bag(_payload: bytes) -> bytes:
    gems = _ensure_gems_state()
    gem_list = [{'entry': int(k), 'num': int(v)} for k, v in gems.items() if int(v) > 0]
    return _pack_s2c(OP_S2C_GETGEMBAG, 'S2C_GetGemBag', {
        'result': 0,
        'gemList': gem_list,
    })


def _handle_equip_inlay_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    equip_id = r.i64() if r else 0
    inlay_info: List[Dict[str, int]] = []
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            inlay_info.append({'gem_entry': r.i32(), 'hold': r.i32()})
    equip_gems = _state().setdefault('equipGems', {})
    equip_gems[str(equip_id)] = inlay_info
    gem_entries = [x['gem_entry'] for x in inlay_info]
    _save()
    return _pack_s2c(OP_S2C_EQUIPINLAYGEM, 'S2C_EquipInlayGem', {
        'result': 0,
        'equip_info': {
            'id': equip_id,
            'entry': 0,
            'gemEntryList': gem_entries,
            'card_id': 0,
            'Type': 0,
            'createTime': int(time.time()),
            'enchantScrollEntry': 0,
        },
        'inlayInfo': inlay_info,
    })


def _get_card_gem_slots(cstate: Dict[str, Any]) -> List[Dict[str, int]]:
    slots = cstate.get('cardGemInfo')
    if not isinstance(slots, list) or len(slots) < 6:
        slots = [{'part': p, 'isOpen': 1, 'entry': 0} for p in range(6)]
        cstate['cardGemInfo'] = slots
    return slots


def _handle_enchase_card_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    hole_idx = r.i32() if r else 0
    gem_entry = r.i32() if r else 0
    cstate = _ensure_card_state(card_id)
    slots = _get_card_gem_slots(cstate)
    idx = max(0, min(len(slots) - 1, hole_idx))
    old_entry = int(slots[idx].get('entry', 0))
    if old_entry > 0:
        _change_item(old_entry, 1)
    slots[idx] = {'part': idx, 'isOpen': 1, 'entry': gem_entry}
    change = _change_item(gem_entry, -1) if _get_item_count(gem_entry) > 0 else {'entry': gem_entry, 'num': 0, 'diff': 0}
    gems = _ensure_gems_state()
    if int(gems.get(str(gem_entry), 0)) > 0:
        gems[str(gem_entry)] = int(gems[str(gem_entry)]) - 1
    _save()
    return _pack_s2c(OP_S2C_ENCHASECARDGEM, 'S2C_EnchaseCardGem', {
        'result': 0,
        'CardInfo': _build_card_dict(card_id),
        'changeitem': change,
    })


def _handle_remove_card_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    hole_idx = r.i32() if r else 0
    cstate = _ensure_card_state(card_id)
    slots = _get_card_gem_slots(cstate)
    idx = max(0, min(len(slots) - 1, hole_idx))
    old_entry = int(slots[idx].get('entry', 0))
    slots[idx] = {'part': idx, 'isOpen': 1, 'entry': 0}
    if old_entry > 0:
        change = _change_item(old_entry, 1)
        gems = _ensure_gems_state()
        gems[str(old_entry)] = int(gems.get(str(old_entry), 0)) + 1
    else:
        change = {'entry': 0, 'num': 0, 'diff': 0}
    _save()
    return _pack_s2c(OP_S2C_REMOVECARDGEM, 'S2C_RemoveCardGem', {
        'result': 0,
        'CardInfo': _build_card_dict(card_id),
        'changeitem': change,
    })


def _handle_batch_compose_card_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    item_entry = r.i32() if r else 0
    cur_cnt = _get_item_count(item_entry)
    compose_cnt = max(1, cur_cnt // 3) if cur_cnt >= 3 else 1
    changes: List[Dict[str, int]] = []
    if cur_cnt >= 3:
        changes.append(_change_item(item_entry, -(compose_cnt * 3)))
    target_entry = item_entry + 1
    changes.append(_change_item(target_entry, compose_cnt))
    gems = _ensure_gems_state()
    gems[str(target_entry)] = int(gems.get(str(target_entry), 0)) + compose_cnt
    rem_gold = _spend_gold(1000 * compose_cnt)
    _save()
    return _pack_s2c(OP_S2C_BATCHCOMPOSECARDGEM, 'S2C_BatchComposeCardGem', {
        'result': 0,
        'change_items': changes,
        'gold': rem_gold,
    })


def _handle_batch_remove_card_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    cstate = _ensure_card_state(card_id)
    slots = _get_card_gem_slots(cstate)
    changes: List[Dict[str, int]] = []
    gems = _ensure_gems_state()
    for idx, slot in enumerate(slots):
        old_entry = int(slot.get('entry', 0))
        if old_entry > 0:
            changes.append(_change_item(old_entry, 1))
            gems[str(old_entry)] = int(gems.get(str(old_entry), 0)) + 1
            slots[idx] = {'part': idx, 'isOpen': 1, 'entry': 0}
    _save()
    return _pack_s2c(OP_S2C_BATCHREMOVECARDGEM, 'S2C_BatchRemoveCardGem', {
        'result': 0,
        'cardInfo': _build_card_dict(card_id),
        'change_items': changes,
    })


def _handle_batch_enchase_card_gem(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    cstate = _ensure_card_state(card_id)
    slots = _get_card_gem_slots(cstate)
    gems = _ensure_gems_state()
    changes: List[Dict[str, int]] = []
    avail = [int(k) for k, v in gems.items() if int(v) > 0]
    for idx, slot in enumerate(slots):
        if int(slot.get('entry', 0)) == 0 and avail:
            g_entry = avail[0]
            slots[idx] = {'part': idx, 'isOpen': 1, 'entry': g_entry}
            gems[str(g_entry)] = max(0, int(gems.get(str(g_entry), 0)) - 1)
            if gems[str(g_entry)] == 0:
                avail.pop(0)
            changes.append(_change_item(g_entry, -1))
    _save()
    return _pack_s2c(OP_S2C_BATCHENCHASECARDGEM, 'S2C_BatchEnchaseCardGem', {
        'result': 0,
        'cardInfo': _build_card_dict(card_id),
        'change_items': changes,
    })


def _handle_fort_gem_refinery(payload: bytes) -> bytes:
    r = _skip_session(payload)
    des_items: List[Dict[str, int]] = []
    out_items: List[Dict[str, int]] = []
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            entry = r.i32()
            num = r.i32()
            _rem = r.i32()
            if num > 0:
                des_items.append(_change_item(entry, -num))
                out_items.append(_change_item(entry + 1, max(1, num // 2)))
    _save()
    return _pack_s2c(OP_S2C_FORTGEMREFINERY, 'S2C_FortGemRefinery', {
        'result': 0,
        'items': out_items,
        'desItems': des_items,
    })


# ---------------------------------------------------------------------------
# 3. EpicWeapon / OrangeWeapon / AwakenWeapon system
# ---------------------------------------------------------------------------

def _ensure_weapons_state() -> Dict[str, Dict[str, Any]]:
    return _state().setdefault('weapons', {})


def _next_weapon_id() -> int:
    nxt = int(_state().get('nextWeaponId', 1))
    _state()['nextWeaponId'] = nxt + 1
    return nxt


def _default_weapon(entry: int, wid: Optional[int] = None) -> Dict[str, Any]:
    return {
        'id': int(wid if wid is not None else _next_weapon_id()),
        'entry': int(entry),
        'lv': 1,
        'useCardEntry': 0,
        'bindCardEntry': 0,
        'exp': 0,
        'propVal': [
            {'propEnum': 1, 'propVal': 100, 'propQuality': 1, 'block': False},
            {'propEnum': 2, 'propVal': 50, 'propQuality': 1, 'block': False},
        ],
    }


def _weapon_wire(w: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'id': int(w.get('id', 0)),
        'entry': int(w.get('entry', 0)),
        'lv': int(w.get('lv', 1)),
        'useCardEntry': int(w.get('useCardEntry', 0)),
        'bindCardEntry': int(w.get('bindCardEntry', 0)),
        'exp': int(w.get('exp', 0)),
        'propVal': list(w.get('propVal', [])),
    }


def _get_or_create_weapon(wid: int, default_entry: int = 1001) -> Dict[str, Any]:
    weapons = _ensure_weapons_state()
    w = weapons.get(str(wid))
    if w is None:
        w = _default_weapon(default_entry, wid=wid)
        weapons[str(wid)] = w
    return w


def _handle_get_epic_weapon_data(_payload: bytes) -> bytes:
    weapons = _ensure_weapons_state()
    return _pack_s2c(OP_S2C_GETEPICWEAPONDATA, 'S2C_GetEpicWeaponData', {
        'result': 0,
        'epicWeaponDataList': [_weapon_wire(w) for w in weapons.values()],
    })


def _handle_epic_weapon_compose(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = r.i32() if r else 1001
    w = _default_weapon(entry)
    _ensure_weapons_state()[str(w['id'])] = w
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONCOMPOSE, 'S2C_EpicWeaponCompose', {
        'result': 0,
        'itemChange': [],
        'newWeapon': _weapon_wire(w),
    })


def _handle_epic_weapon_cultivate(payload: bytes) -> bytes:
    r = _skip_session(payload)
    used: List[Tuple[int, int]] = []
    wid = 1
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            used.append((r.i32(), r.i32()))
        wid = r.i32()
    w = _get_or_create_weapon(wid)
    changes: List[Dict[str, int]] = []
    gain_exp = 0
    for u_entry, u_num in used:
        if u_num > 0:
            changes.append(_change_item(u_entry, -u_num))
            gain_exp += u_num * 100
    w['exp'] = int(w.get('exp', 0)) + max(100, gain_exp)
    w['lv'] = int(w.get('lv', 1)) + max(1, gain_exp // 200)
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONCULTIVATE, 'S2C_EpicWeaponCultivate', {
        'result': 0,
        'itemChange': changes,
        'epicWeaponData': _weapon_wire(w),
    })


def _handle_epic_weapon_equip(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    card_id = r.i64() if r else 1001
    cstate = _ensure_card_state(card_id)
    spec = battle_data._get_card_spec(card_id)
    card_entry = int(spec.get('entry', 0))

    changed_weapons: List[Dict[str, Any]] = []
    prev_wid = int(cstate.get('epicWeaponId', 0))
    if prev_wid and prev_wid != wid:
        prev_w = _ensure_weapons_state().get(str(prev_wid))
        if prev_w is not None:
            prev_w['useCardEntry'] = 0
            changed_weapons.append(_weapon_wire(prev_w))

    w = _get_or_create_weapon(wid)
    w['useCardEntry'] = card_entry
    cstate['epicWeaponId'] = wid
    changed_weapons.append(_weapon_wire(w))
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONEQUIP, 'S2C_EpicWeaponEquip', {
        'result': 0,
        'changeCardInfo': _build_card_dict(card_id),
        'epicWeaponData': changed_weapons,
    })


def _handle_epic_weapon_unequip(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    card_id = r.i64() if r else 1001
    cstate = _ensure_card_state(card_id)
    if int(cstate.get('epicWeaponId', 0)) == wid:
        cstate['epicWeaponId'] = 0
    w = _get_or_create_weapon(wid)
    w['useCardEntry'] = 0
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONUNEQUIP, 'S2C_EpicWeaponUnequip', {
        'result': 0,
        'changeCardInfo': _build_card_dict(card_id),
        'epicWeaponData': _weapon_wire(w),
    })


def _handle_epic_weapon_sell(_payload: bytes) -> bytes:
    return _pack_s2c(OP_S2C_EPICWEAPONSELL, 'S2C_EpicWeaponSell', {'result': 0})


def _handle_get_epic_weapon_rob_list(_payload: bytes) -> bytes:
    rob_list = [
        {
            'headEntry': 1,
            'head_frame_entry': 0,
            'lvl': 30,
            'name': '菊爆大队·哀木涕',
            'robIndex': 0,
            'cardList': [],
            'teamPower': 18500,
            'highDropRate': True,
            'guildName': '菊爆大队',
        },
        {
            'headEntry': 2,
            'head_frame_entry': 0,
            'lvl': 28,
            'name': '暴走傻馒',
            'robIndex': 1,
            'cardList': [],
            'teamPower': 16200,
            'highDropRate': False,
            'guildName': '迪奥布斯',
        },
    ]
    return _pack_s2c(OP_S2C_GETEPICWEAPONROBLIST, 'S2C_GetEpicWeaponRobList', {
        'result': 0,
        'robInfoList': rob_list,
    })


def _handle_epic_weapon_rob_begin(payload: bytes) -> bytes:
    r = _skip_session(payload)
    rob_index = r.i16() if r else 0
    chip_entry = r.i16() if r else 0
    _start_time = r.i32() if r else 0
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            r.i64()
    use_ticket = r.bool() if r else False
    _state()['lastRobChipEntry'] = chip_entry
    can_rob = max(0, int(_state().get('epicWeaponCanRobTimes', 10)) - 1)
    _state()['epicWeaponCanRobTimes'] = can_rob
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONROBBEGIN, 'S2C_EpicWeaponRobBegin', {
        'result': 0,
        'robIndex': rob_index,
        'use_ticket': use_ticket,
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
        'epicweapon_can_rob_times': can_rob,
        'epic_weapon_protect_end': int(_state().get('epicWeaponProtectEnd', 0)),
    })


def _handle_epic_weapon_rob_end(_payload: bytes) -> bytes:
    chip_entry = int(_state().get('lastRobChipEntry', 0))
    rob_chips = _change_item(chip_entry, 1) if chip_entry > 0 else {'entry': 0, 'num': 0, 'diff': 0}
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONROBEND, 'S2C_EpicWeaponRobEnd', {
        'result': 0,
        'isWin': True,
        'robChips': rob_chips,
        'canSmash': True,
    })


def _handle_compose_orange_epic_weapon(payload: bytes) -> bytes:
    r = _skip_session(payload)
    entry = r.i32() if r else 2001
    wid = r.i16() if r else 0
    w = _get_or_create_weapon(wid) if wid > 0 else _default_weapon(entry)
    w['entry'] = entry
    _ensure_weapons_state()[str(w['id'])] = w
    rem_gold = _spend_gold(10000)
    _save()
    return _pack_s2c(OP_S2C_COMPOSEORANGEEPICWEAPON, 'S2C_ComposeOrangeEpicWeapon', {
        'result': 0,
        'itemChange': [],
        'newWeapon': _weapon_wire(w),
        'gold': rem_gold,
    })


def _handle_buy_epic_weapon_protect(_payload: bytes) -> bytes:
    end_ts = int(time.time()) + 3600 * 4
    times = int(_state().get('epicWeaponProtectTimes', 0)) + 1
    _state()['epicWeaponProtectEnd'] = end_ts
    _state()['epicWeaponProtectTimes'] = times
    rem_stone = _spend_stone(50)
    _save()
    return _pack_s2c(OP_S2C_BUYEPICWEAPONPROTECT, 'S2C_BuyEpicWeaponProtect', {
        'result': 0,
        'epic_weapon_protect_end': end_ts,
        'epic_weapon_buy_protect_times': times,
        'epic_weapon_buy_protect_price': 50,
        'stone': rem_stone,
    })


def _handle_epic_weapon_smash(payload: bytes) -> bytes:
    r = _skip_session(payload)
    _use_ticket = r.bool() if r else False
    chip_entry = int(_state().get('lastRobChipEntry', 0))
    rob_chips = _change_item(chip_entry, 1) if chip_entry > 0 else {'entry': 0, 'num': 0, 'diff': 0}
    can_rob = max(0, int(_state().get('epicWeaponCanRobTimes', 10)) - 1)
    _state()['epicWeaponCanRobTimes'] = can_rob
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONSMASH, 'S2C_EpicWeaponSmash', {
        'result': 0,
        'robChips': rob_chips,
        'canSmash': True,
        'ticket': {'entry': 0, 'num': 0, 'diff': 0},
        'epicweapon_can_rob_times': can_rob,
    })


def _handle_epic_weapon_break_protect(_payload: bytes) -> bytes:
    _state()['epicWeaponProtectEnd'] = 0
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONBREAKPROTECT, 'S2C_EpicWeaponBreakProtect', {
        'result': 0,
        'epic_weapon_protect_end': 0,
    })


def _handle_epic_weapon_awake(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    w = _get_or_create_weapon(wid)
    before_entry = int(w.get('entry', 1001))
    w['lv'] = int(w.get('lv', 1)) + 1
    rem_gold = _spend_gold(5000)
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONAWAKE, 'S2C_EpicWeaponAwake', {
        'result': 0,
        'awaken_weapon_id': int(w['id']),
        'weapon_before_entry': before_entry,
        'cur_gold': rem_gold,
        'epicDatas': [_weapon_wire(w)],
    })


def _handle_epic_weapon_one_key_level_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    w = _get_or_create_weapon(wid)
    before_entry = int(w.get('entry', 1001))
    w['lv'] = int(w.get('lv', 1)) + 5
    w['exp'] = int(w.get('exp', 0)) + 500
    _save()
    return _pack_s2c(OP_S2C_EPICWEAPONONEKEYLEVELUP, 'S2C_EpicWeaponOneKeyLevelUp', {
        'result': 0,
        'epic_weapon_id': int(w['id']),
        'weapon_before_entry': before_entry,
        'epic_weapon_data': _weapon_wire(w),
        'changed_item': [],
    })


def _handle_orange_quest_active(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    is_active = r.bool() if r else True
    spec = battle_data._get_card_spec(card_id)
    qinfo = {
        'cardId': card_id,
        'cardEntry': int(spec.get('entry', 0)),
        'activeState': is_active,
        'currIndex': 0,
        'cond1Progress': 0,
        'cond2Progress': 0,
    }
    _state()['orangeQuest'] = qinfo
    _save()
    return _pack_s2c(OP_S2C_ORANGEQUESTACTIVE, 'S2C_OrangeQuestActive', {
        'result': 0,
        'quest_info': qinfo,
        'dupInfo': _state().get('orangeDupInfo', []),
    })


def _handle_orange_quest_info(payload: bytes) -> bytes:
    r = _skip_session(payload)
    is_finish = r.bool() if r else False
    qinfo = _state().get('orangeQuest', {
        'cardId': 1001,
        'cardEntry': 0,
        'activeState': False,
        'currIndex': 0,
        'cond1Progress': 0,
        'cond2Progress': 0,
    })
    cid = int(qinfo.get('cardId', 1001))
    return _pack_s2c(OP_S2C_ORANGEQUESTINFO, 'S2C_OrangeQuestInfo', {
        'result': 0,
        'is_finish_quest': is_finish,
        'quest_info': qinfo,
        'changeCardInfo': _build_card_dict(cid),
        'dupInfo': _state().get('orangeDupInfo', []),
    })


def _handle_orange_dup_combat_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': 0, 'grade': 0}
    if r:
        dup_data = {
            'dupEntry': r.i32(),
            'dupType': r.i32(),
            'trenchEntry': r.i32(),
            'battleEntry': r.i32(),
            'stage': r.i32(),
            'grade': r.i32(),
        }
    return _pack_s2c(OP_S2C_ORANGEDUPCOMBATREQ, 'S2C_OrangeDupCombatReq', {
        'result': 0,
        'dupData': dup_data,
        'phyForce': int(_state().get('phyForce', 120)),
        'reward_view': [],
    })


def _handle_orange_dup_combat_end_req(payload: bytes) -> bytes:
    r = _skip_session(payload)
    dup_data = {'dupEntry': 0, 'dupType': 0, 'trenchEntry': 0, 'battleEntry': 0, 'stage': 0, 'grade': 0}
    if r:
        dup_data = {
            'dupEntry': r.i32(),
            'dupType': r.i32(),
            'trenchEntry': r.i32(),
            'battleEntry': r.i32(),
            'stage': r.i32(),
            'grade': r.i32(),
        }
    return _pack_s2c(OP_S2C_ORANGEDUPCOMBATENDREQ, 'S2C_OrangeDupCombatEndReq', {
        'result': 0,
        'dupData': dup_data,
        'grade': 3,
        'is_pass': True,
        'level': int(_state().get('level', 1)),
        'exp': int(_state().get('exp', 0)),
        'phyForce': int(_state().get('phyForce', 120)),
        'cards': [],
        'dupInfo': _state().get('orangeDupInfo', []),
    })


def _handle_orange_weapon_refresh_prop(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i32() if r else 1
    lockpos: List[bool] = []
    b_auto = False
    if r:
        cnt = r.i16()
        lockpos = [r.bool() for _ in range(max(0, cnt))]
        b_auto = r.bool()
    w = _get_or_create_weapon(wid)
    props = w.setdefault('propVal', [
        {'propEnum': 1, 'propVal': 100, 'propQuality': 1, 'block': False},
        {'propEnum': 2, 'propVal': 50, 'propQuality': 1, 'block': False},
    ])
    pending = []
    for idx, p in enumerate(props):
        locked = lockpos[idx] if idx < len(lockpos) else bool(p.get('block', False))
        new_val = int(p.get('propVal', 100)) if locked else int(p.get('propVal', 100)) + 25
        pending.append({
            'propEnum': int(p.get('propEnum', idx + 1)),
            'propVal': new_val,
            'propQuality': min(5, int(p.get('propQuality', 1)) + (0 if locked else 1)),
            'block': locked,
        })
    w['pendingPropVal'] = pending
    rem_gold = _spend_gold(2000)
    _save()
    return _pack_s2c(OP_S2C_ORANGEWEAPONREFRESHPROP, 'S2C_OrangeWeaponReFreshProp', {
        'result': 0,
        'weapon_id': wid,
        'bAutoFresh': b_auto,
        'bTargetFinish': True,
        'item': {'entry': 0, 'num': 0, 'diff': 0},
        'goldnum': rem_gold,
        'goldcostnum': 2000,
        'bSaveed': False,
        'infos': [{
            'goldnum': rem_gold,
            'itemnum': 0,
            'goldcostnum': 2000,
            'itemcostnum': 0,
            'propVal': pending,
        }],
    })


def _handle_orange_weapon_prop_save(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i32() if r else 1
    w = _get_or_create_weapon(wid)
    pending = w.pop('pendingPropVal', None)
    if pending:
        w['propVal'] = pending
    _save()
    return _pack_s2c(OP_S2C_ORANGEWEAPONPROPSAVE, 'S2C_OrangeWeaponPropSave', {
        'result': 0,
        'weapon_id': wid,
        'propVal': list(w.get('propVal', [])),
    })


def _handle_orange_weapon_lock(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i32() if r else 1
    lockpos: List[bool] = []
    if r:
        cnt = r.i16()
        lockpos = [r.bool() for _ in range(max(0, cnt))]
    w = _get_or_create_weapon(wid)
    props = w.setdefault('propVal', [])
    for idx, p in enumerate(props):
        if idx < len(lockpos):
            p['block'] = lockpos[idx]
    _save()
    return _pack_s2c(OP_S2C_ORANGEWEAPONLOCK, 'S2C_OrangeWeaponLock', {
        'result': 0,
        'weapon_id': wid,
        'lockpos': lockpos,
    })


def _handle_awaken_weapon_swallow(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    swallows: List[Tuple[int, int, int]] = []
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            swallows.append((r.i32(), r.i32(), r.i32()))
    w = _get_or_create_weapon(wid)
    changed: List[Dict[str, int]] = []
    gain = 0
    for _itype, item_id, item_num in swallows:
        if item_num > 0:
            changed.append(_change_item(item_id, -item_num))
            gain += item_num * 100
    w['exp'] = int(w.get('exp', 0)) + max(100, gain)
    _save()
    return _pack_s2c(OP_S2C_AWAKENWEAPONSWALLOW, 'S2C_AwakenWeaponSwallow', {
        'result': 0,
        'awaken_weapon_id': int(w['id']),
        'awake_weapon_data': [_weapon_wire(w)],
        'changed_item': changed,
    })


def _handle_awaken_weapon_evolve(payload: bytes) -> bytes:
    r = _skip_session(payload)
    wid = r.i16() if r else 1
    w = _get_or_create_weapon(wid)
    before_entry = int(w.get('entry', 1001))
    w['lv'] = int(w.get('lv', 1)) + 1
    rem_gold = _spend_gold(5000)
    _save()
    return _pack_s2c(OP_S2C_AWAKENWEAPONEVOLVE, 'S2C_AwakenWeaponEvolve', {
        'result': 0,
        'awaken_weapon_id': int(w['id']),
        'weapon_before_entry': before_entry,
        'cur_gold': rem_gold,
        'awake_weapon_data': _weapon_wire(w),
    })


# ---------------------------------------------------------------------------
# 4. Core card nurture, SoulMark, Bless, Fel, SkillPoint
# ---------------------------------------------------------------------------

def _handle_req_card_break(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    step = r.i32() if r else 1
    cstate = _ensure_card_state(card_id)
    cstate['quality'] = min(15, int(cstate.get('quality', 1)) + 1)
    rem_gold = _spend_gold(5000)
    _save()
    return _pack_s2c(OP_S2C_REQCARDBREAK, 'S2C_ReqCardBreak', {
        'result': 0,
        'cardInfo': _build_card_dict(card_id),
        'gold': rem_gold,
        'step': step,
    })


def _skill_point_dict() -> Dict[str, int]:
    return {
        'totalPoint': int(_state().get('skillPoint', 10)),
        'passTime': 0,
        'maxPoint': 10,
        'buyCount': int(_state().get('skillPointBuyCount', 0)),
    }


def _handle_req_card_skill_lvl_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    skill_idx = r.i32() if r else 0
    step = r.i32() if r else 1
    cstate = _ensure_card_state(card_id)
    skills = list(cstate.get('skills', [1, 1, 1, 1]))
    while len(skills) <= skill_idx:
        skills.append(1)
    idx = max(0, skill_idx)
    skills[idx] = int(skills[idx]) + 1
    cstate['skills'] = skills
    cur_sp = int(_state().get('skillPoint', 10))
    _state()['skillPoint'] = max(0, cur_sp - 1)
    rem_gold = _spend_gold(500)
    _save()
    return _pack_s2c(OP_S2C_REQCARDSKILLLVLUP, 'S2C_ReqCardSkillLvlUp', {
        'result': 0,
        'gold': rem_gold,
        'card_id': card_id,
        'skillIndex': idx,
        'skillLv': skills[idx],
        'skillPoint': _skill_point_dict(),
        'step': step,
    })


def _handle_buy_skill_point(_payload: bytes) -> bytes:
    _state()['skillPoint'] = int(_state().get('skillPoint', 10)) + 10
    _state()['skillPointBuyCount'] = int(_state().get('skillPointBuyCount', 0)) + 1
    rem_stone = _spend_stone(10)
    _save()
    return _pack_s2c(OP_S2C_BUYSKILLPOINT, 'S2C_BuySkillPoint', {
        'result': 0,
        'skillPoint': _skill_point_dict(),
        'stone': rem_stone,
    })


def _handle_card_lv_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    target_lv = r.i32() if r else 1
    step = r.i32() if r else 1
    cstate = _ensure_card_state(card_id)
    cur_lv = int(cstate.get('level', 1))
    new_lv = target_lv if target_lv > cur_lv else cur_lv + 1
    cstate['level'] = new_lv
    _save()
    return _pack_s2c(OP_S2C_CARDLVUP, 'S2C_CardLvUp', {
        'result': 0,
        'cardInfo': _build_card_dict(card_id),
        'exp_pool': int(_state().get('expPool', 100000)),
        'step': step,
    })


def _handle_inlay_fetter_card(payload: bytes) -> bytes:
    r = _skip_session(payload)
    major = r.i64() if r else 1001
    minor = r.i64() if r else 1002
    slot = r.i32() if r else 0
    fetters = _state().setdefault('cardFetters', {})
    f_map = fetters.setdefault(str(major), {})
    f_map[str(slot)] = minor
    _save()
    return _pack_s2c(OP_S2C_INLAYFETTERCARD, 'S2C_InlayFetterCard', {
        'result': 0,
        'majorCardId': major,
        'minorCardId': minor,
        'slot': slot,
        'nakeMajorCardId': 0,
    })


def _handle_card_engrave(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    pos = r.i32() if r else 0
    cstate = _ensure_card_state(card_id)
    mask = int(cstate.get('engraveData', 0)) | (1 << max(0, pos))
    cstate['engraveData'] = mask
    rem_gold = _spend_gold(2000)
    _save()
    return _pack_s2c(OP_S2C_CARDENGRAVE, 'S2C_CardEngrave', {
        'result': 0,
        'CardInfo': _build_card_dict(card_id),
        'engrave_pos': pos,
        'changeCardChip': {'entry': 0, 'num': 0, 'diff': 0},
        'changeEngraveItem': {'entry': 0, 'num': 0, 'diff': 0},
        'changeSpecialItem': {'entry': 0, 'num': 0, 'diff': 0},
        'gold': rem_gold,
    })


def _handle_change_card_skin(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    skin_id = r.i32() if r else 0
    cstate = _ensure_card_state(card_id)
    cstate['cur_skin'] = skin_id
    _save()
    return _pack_s2c(OP_S2C_CHANGECARDSKIN, 'S2C_ChangeCardSkin', {
        'result': 0,
        'cardInfo': _build_card_dict(card_id),
    })


def _handle_get_card_skin_bag(_payload: bytes) -> bytes:
    skins_state = _state().get('cardSkins', {})
    skins = [{'card_entry': int(k), 'skins': [int(s) for s in v]} for k, v in skins_state.items()]
    return _pack_s2c(OP_S2C_GETCARDSKINBAG, 'S2C_GetCardSkinBag', {
        'result': 0,
        'skins': skins,
    })


def _handle_card_enhance(payload: bytes) -> bytes:
    r = _skip_session(payload)
    op_type = r.i32() if r else 0
    _enh_type = r.i32() if r else 0
    card_id = r.i64() if r else 1001
    enh_cnt = r.i16() if r else 1
    cstate = _ensure_card_state(card_id)
    cur_attr = cstate.setdefault('cardEnhanceAttr', {
        'stamina': 10, 'strength': 10, 'agility': 10, 'intelligence': 10,
    })
    delta = max(1, int(enh_cnt)) * 2
    unhandle = {
        'stamina': int(cur_attr.get('stamina', 10)) + delta,
        'strength': int(cur_attr.get('strength', 10)) + delta,
        'agility': int(cur_attr.get('agility', 10)) + delta,
        'intelligence': int(cur_attr.get('intelligence', 10)) + delta,
    }
    cstate['unhandleEnhanceAttr'] = unhandle
    rem_gold = _spend_gold(1000 * max(1, enh_cnt))
    rem_stone = _get_stone()
    _save()
    return _pack_s2c(OP_S2C_CARDENHANCE, 'S2C_CardEnhance', {
        'result': 0,
        'operateType': op_type,
        'cardId': card_id,
        'curAttr': cur_attr,
        'hasUnhandleEnhance': True,
        'unhandleAttr': unhandle,
        'gold': rem_gold,
        'stone': rem_stone,
        'item': {'entry': 0, 'num': 0, 'diff': 0},
        'cardEnhanceAttr': cur_attr,
        'cardEnhanceAward': list(cstate.get('cardEnhanceAward', [])),
        'specialItem': {'entry': 0, 'num': 0, 'diff': 0},
    })


def _handle_card_enhance_result(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    save_flag = r.bool() if r else True
    cstate = _ensure_card_state(card_id)
    unhandle = cstate.pop('unhandleEnhanceAttr', None)
    if save_flag and unhandle is not None:
        cstate['cardEnhanceAttr'] = unhandle
    cur_attr = cstate.setdefault('cardEnhanceAttr', {
        'stamina': 10, 'strength': 10, 'agility': 10, 'intelligence': 10,
    })
    _save()
    return _pack_s2c(OP_S2C_HANDLECARDENHANCERESULT, 'S2C_HandleCardEnhanceResult', {
        'result': 0,
        'cardId': card_id,
        'save': save_flag,
        'attr': cur_attr,
        'cardEnhanceAttr': cur_attr,
        'cardEnhanceAward': list(cstate.get('cardEnhanceAward', [])),
    })


def _ensure_arousal(cstate: Dict[str, Any]) -> Dict[str, Any]:
    return cstate.setdefault('cardArousal', {
        'curExp': 0,
        'starLv': 0,
        'enhanceLvs': [],
    })


def _handle_card_arousal_lv_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    cstate = _ensure_card_state(card_id)
    arousal = _ensure_arousal(cstate)
    arousal['starLv'] = min(10, int(arousal.get('starLv', 0)) + 1)
    arousal['curExp'] = int(arousal.get('curExp', 0)) + 100
    rem_gold = _spend_gold(2000)
    _save()
    return _pack_s2c(OP_S2C_CARDAROUSALLVUP, 'S2C_CardArousalLvUp', {
        'result': 0,
        'card_id': card_id,
        'item_change': {'entry': 0, 'num': 0, 'diff': 0},
        'gold': rem_gold,
        'arousal_exp_entry': 0,
        'cardArousalInfo': arousal,
    })


def _handle_card_arousal_enhance_lv_up(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    enh_entry = r.i32() if r else 1
    cstate = _ensure_card_state(card_id)
    arousal = _ensure_arousal(cstate)
    lvs = arousal.setdefault('enhanceLvs', [])
    found = False
    for item in lvs:
        if int(item.get('entry', 0)) == enh_entry:
            item['level'] = int(item.get('level', 0)) + 1
            found = True
            break
    if not found:
        lvs.append({'entry': enh_entry, 'level': 1})
    rem_gold = _spend_gold(1500)
    _save()
    return _pack_s2c(OP_S2C_CARDAROUSALENHANCELVUP, 'S2C_CardArousalEnhanceLvUp', {
        'result': 0,
        'card_id': card_id,
        'gold': rem_gold,
        'cardArousalInfo': arousal,
        'item_change': {'entry': 0, 'num': 0, 'diff': 0},
    })


def _handle_active_card_fel(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_entry = r.i32() if r else 0
    cid = _find_card_id_by_entry(card_entry)
    if cid is None:
        cid = 1001
    cstate = _ensure_card_state(cid)
    fel = cstate.setdefault('cardFel', {'level': 0, 'node': 0})
    node = int(fel.get('node', 0)) + 1
    if node >= 5:
        fel['level'] = int(fel.get('level', 0)) + 1
        fel['node'] = 0
    else:
        fel['node'] = node
    rem_gold = _spend_gold(3000)
    _save()
    return _pack_s2c(OP_S2C_ACTIVECARDFEL, 'S2C_ActiveCardFel', {
        'result': 0,
        'changeItems': [],
        'cardInfo': _build_card_dict(cid),
        'gold': rem_gold,
    })


def _ensure_card_bless(card_id: int) -> List[Dict[str, Any]]:
    all_bless = _state().setdefault('cardBless', {})
    return all_bless.setdefault(str(card_id), [])


def _find_or_create_bless(bless_entry: int, card_id: Optional[int] = None) -> Tuple[int, Dict[str, Any]]:
    all_bless = _state().setdefault('cardBless', {})
    if card_id is not None:
        lst = all_bless.setdefault(str(card_id), [])
        for b in lst:
            if int(b.get('bless_entry', 0)) == bless_entry:
                return card_id, b
        rec = {'bless_entry': bless_entry, 'cardchip_list': [], 'hasActivite': False}
        lst.append(rec)
        return card_id, rec
    for cid_str, lst in all_bless.items():
        for b in lst:
            if int(b.get('bless_entry', 0)) == bless_entry:
                return int(cid_str), b
    lst = all_bless.setdefault('1001', [])
    rec = {'bless_entry': bless_entry, 'cardchip_list': [], 'hasActivite': False}
    lst.append(rec)
    return 1001, rec


def _handle_get_card_bless_info(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    lst = _ensure_card_bless(card_id)
    return _pack_s2c(OP_S2C_GETCARDBLESSINFO, 'S2C_GetCardBlessInfo', {
        'result': 0,
        'cardblessinfo': lst,
        'card_id': card_id,
    })


def _handle_activate_card_bless(payload: bytes) -> bytes:
    r = _skip_session(payload)
    card_id = r.i64() if r else 1001
    bless_entry = r.i32() if r else 1
    _, rec = _find_or_create_bless(bless_entry, card_id=card_id)
    rec['hasActivite'] = True
    rem_gold = _spend_gold(2000)
    _save()
    return _pack_s2c(OP_S2C_ACTIVATECARDBLESS, 'S2C_ActivateCardBless', {
        'result': 0,
        'bless_entry': bless_entry,
        'cardblessinfo': rec,
        'coin': rem_gold,
        'card_id': card_id,
        'cardInfo': _build_card_dict(card_id),
    })


def _handle_card_bless_add(payload: bytes) -> bytes:
    r = _skip_session(payload)
    bless_entry = r.i32() if r else 1
    chip_id = r.i32() if r else 0
    cost_items: List[Tuple[int, int]] = []
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            cost_items.append((r.i32(), r.i32()))
    _, rec = _find_or_create_bless(bless_entry)
    chips = rec.setdefault('cardchip_list', [])
    chip_rec = None
    for c in chips:
        if int(c.get('cardchip_entry', 0)) == chip_id:
            chip_rec = c
            break
    if chip_rec is None:
        chip_rec = {'cardchip_entry': chip_id, 'cardchip_cost_count': 0, 'progress': 0}
        chips.append(chip_rec)
    changes: List[Dict[str, int]] = []
    add_cnt = 0
    for item_id, num in cost_items:
        if num > 0:
            changes.append(_change_item(item_id, -num))
            add_cnt += num
    chip_rec['cardchip_cost_count'] = int(chip_rec.get('cardchip_cost_count', 0)) + max(1, add_cnt)
    chip_rec['progress'] = min(100, int(chip_rec.get('progress', 0)) + max(10, add_cnt * 10))
    _save()
    return _pack_s2c(OP_S2C_CARDBLESSADD, 'S2C_CardBlessAdd', {
        'result': 0,
        'bless_entry': bless_entry,
        'card_chip_id': chip_id,
        'cardblessinfo': rec,
        'cardchip_item': changes,
    })


# ---------------------------------------------------------------------------
# SoulMark system
# ---------------------------------------------------------------------------

def _ensure_soulmarks_state() -> Dict[str, Dict[str, Any]]:
    return _state().setdefault('soulMarks', {})


def _next_soul_id() -> int:
    nxt = int(_state().get('nextSoulMarkId', 200001))
    _state()['nextSoulMarkId'] = nxt + 1
    return nxt


def _soulmark_wire(sm: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'soul_id': int(sm.get('soul_id', 0)),
        'soul_entry': int(sm.get('soul_entry', 1)),
        'card_entry': int(sm.get('card_entry', 0)),
        'locked': bool(sm.get('locked', False)),
        'is_new': bool(sm.get('is_new', False)),
        'attr': [int(a) for a in sm.get('attr', [1, 2, 3])],
    }


def _handle_soul_mark_info(_payload: bytes) -> bytes:
    sms = _ensure_soulmarks_state()
    return _pack_s2c(OP_S2C_USERSOULMARKINFO, 'S2C_SoulMarkInfo', {
        'result': 0,
        'items': [_soulmark_wire(s) for s in sms.values()],
    })


def _handle_build_soul_mark(payload: bytes) -> bytes:
    r = _skip_session(payload)
    quality = r.i32() if r else 1
    changes: List[Dict[str, int]] = []
    if r:
        cnt = r.i16()
        for _ in range(max(0, cnt)):
            g_entry = r.i32()
            g_num = r.i32()
            if g_num > 0:
                changes.append(_change_item(g_entry, -g_num))
    sid = _next_soul_id()
    sm = {
        'soul_id': sid,
        'soul_entry': max(1, quality),
        'card_entry': 0,
        'locked': False,
        'is_new': True,
        'attr': [10 * max(1, quality), 20 * max(1, quality), 30 * max(1, quality)],
    }
    _ensure_soulmarks_state()[str(sid)] = sm
    _save()
    return _pack_s2c(OP_S2C_USERBUILDSOULMARK, 'S2C_BuildSoulMark', {
        'result': 0,
        'soulmark': _soulmark_wire(sm),
        'items': changes,
    })


def _handle_merge_soul_mark(payload: bytes) -> bytes:
    r = _skip_session(payload)
    soul_ids: List[int] = []
    if r:
        cnt = r.i16()
        soul_ids = [r.i64() for _ in range(max(0, cnt))]
    sms = _ensure_soulmarks_state()
    max_entry = 1
    for sid in soul_ids:
        old = sms.pop(str(sid), None)
        if old:
            max_entry = max(max_entry, int(old.get('soul_entry', 1)))
    new_id = _next_soul_id()
    sm = {
        'soul_id': new_id,
        'soul_entry': max_entry + 1,
        'card_entry': 0,
        'locked': False,
        'is_new': True,
        'attr': [25 * (max_entry + 1), 35 * (max_entry + 1)],
    }
    sms[str(new_id)] = sm
    _save()
    return _pack_s2c(OP_S2C_USERMERGESOULMARK, 'S2C_MergeSoulMark', {
        'result': 0,
        'soulmark': _soulmark_wire(sm),
        'soul_ids': soul_ids,
    })


def _handle_wash_soul_mark(payload: bytes) -> bytes:
    r = _skip_session(payload)
    source = r.i64() if r else 0
    target = r.i64() if r else 0
    sms = _ensure_soulmarks_state()
    sm = sms.get(str(target))
    if sm is None:
        sm = {
            'soul_id': target or _next_soul_id(),
            'soul_entry': 1,
            'card_entry': 0,
            'locked': False,
            'is_new': False,
            'attr': [15, 25, 35],
        }
        sms[str(sm['soul_id'])] = sm
    else:
        sm['attr'] = [int(a) + 5 for a in sm.get('attr', [10, 20, 30])]
    if source and str(source) in sms and source != target:
        sms.pop(str(source), None)
    rem_stone = _spend_stone(20)
    _save()
    return _pack_s2c(OP_S2C_USERWASHSOULMARK, 'S2C_WashSoulMark', {
        'result': 0,
        'source': source,
        'target': _soulmark_wire(sm),
        'stone': rem_stone,
    })


def _handle_equip_soul_mark(payload: bytes) -> bytes:
    r = _skip_session(payload)
    soul_id = r.i64() if r else 0
    card_entry = r.i32() if r else 0
    opt_type = r.i16() if r else 1
    sms = _ensure_soulmarks_state()
    sm = sms.get(str(soul_id))
    if sm is None:
        sm = {
            'soul_id': soul_id or _next_soul_id(),
            'soul_entry': 1,
            'card_entry': 0,
            'locked': False,
            'is_new': False,
            'attr': [10, 20],
        }
        sms[str(sm['soul_id'])] = sm
    sm['card_entry'] = card_entry if opt_type != 0 else 0
    cid = _find_card_id_by_entry(card_entry) or 1001
    _save()
    return _pack_s2c(OP_S2C_USEREQUIPSOULMARK, 'S2C_EquipSoulMark', {
        'result': 0,
        'soulmark': _soulmark_wire(sm),
        'card': _build_card_dict(cid),
    })


def _handle_soul_mark_lock(payload: bytes) -> bytes:
    r = _skip_session(payload)
    soul_id = r.i64() if r else 0
    opt_type = r.i16() if r else 1
    sms = _ensure_soulmarks_state()
    sm = sms.get(str(soul_id))
    if sm is None:
        sm = {
            'soul_id': soul_id or _next_soul_id(),
            'soul_entry': 1,
            'card_entry': 0,
            'locked': bool(opt_type),
            'is_new': False,
            'attr': [10, 20],
        }
        sms[str(sm['soul_id'])] = sm
    else:
        sm['locked'] = bool(opt_type)
    _save()
    return _pack_s2c(OP_S2C_USERSOULMARKLOCK, 'S2C_SoulMarkLock', {
        'result': 0,
        'soulmark': _soulmark_wire(sm),
    })


# ---------------------------------------------------------------------------
# Dispatch table
# ---------------------------------------------------------------------------

_HANDLERS = {
    # Pet
    OP_C2S_GETPETSLIST: _handle_get_pets_list,
    OP_C2S_PETCOMPOSE: _handle_pet_compose,
    OP_C2S_PETLVUP: _handle_pet_lv_up,
    OP_C2S_PETSKILLLVUP: _handle_pet_skill_lv_up,
    OP_C2S_PETUPGRADEQUALITY: _handle_pet_upgrade_quality,
    OP_C2S_PETSELECTCOMBAT: _handle_pet_select_combat,
    OP_C2S_GET_PET_FETTERS: _handle_get_pet_fetters,
    OP_C2S_PET_FETTERS: _handle_pet_fetters,
    OP_C2S_GET_PET_GENIUS: _handle_get_pet_genius,
    OP_C2S_PET_GENIUS_START: _handle_pet_genius_start,
    OP_C2S_PET_GENIUS_LEVUP: _handle_pet_genius_levup,
    OP_C2S_GETPETCOMBAT: _handle_get_pet_combat,
    OP_C2S_PETENHANCEUNLOCK: _handle_pet_enhance_unlock,
    # Gem
    OP_C2S_GETGEMBAG: _handle_get_gem_bag,
    OP_C2S_EQUIPINLAYGEM: _handle_equip_inlay_gem,
    OP_C2S_ENCHASECARDGEM: _handle_enchase_card_gem,
    OP_C2S_REMOVECARDGEM: _handle_remove_card_gem,
    OP_C2S_BATCHCOMPOSECARDGEM: _handle_batch_compose_card_gem,
    OP_C2S_BATCHREMOVECARDGEM: _handle_batch_remove_card_gem,
    OP_C2S_BATCHENCHASECARDGEM: _handle_batch_enchase_card_gem,
    OP_C2S_FORTGEMREFINERY: _handle_fort_gem_refinery,
    # EpicWeapon / OrangeWeapon / AwakenWeapon
    OP_C2S_EPICWEAPONCOMPOSE: _handle_epic_weapon_compose,
    OP_C2S_EPICWEAPONCULTIVATE: _handle_epic_weapon_cultivate,
    OP_C2S_EPICWEAPONEQUIP: _handle_epic_weapon_equip,
    OP_C2S_EPICWEAPONUNEQUIP: _handle_epic_weapon_unequip,
    OP_C2S_EPICWEAPONSELL: _handle_epic_weapon_sell,
    OP_C2S_GETEPICWEAPONDATA: _handle_get_epic_weapon_data,
    OP_C2S_GETEPICWEAPONROBLIST: _handle_get_epic_weapon_rob_list,
    OP_C2S_EPICWEAPONROBBEGIN: _handle_epic_weapon_rob_begin,
    OP_C2S_EPICWEAPONROBEND: _handle_epic_weapon_rob_end,
    OP_C2S_ORANGEQUESTACTIVE: _handle_orange_quest_active,
    OP_C2S_ORANGEQUESTINFO: _handle_orange_quest_info,
    OP_C2S_ORANGEDUPCOMBATREQ: _handle_orange_dup_combat_req,
    OP_C2S_ORANGEDUPCOMBATENDREQ: _handle_orange_dup_combat_end_req,
    OP_C2S_COMPOSEORANGEEPICWEAPON: _handle_compose_orange_epic_weapon,
    OP_C2S_BUYEPICWEAPONPROTECT: _handle_buy_epic_weapon_protect,
    OP_C2S_EPICWEAPONSMASH: _handle_epic_weapon_smash,
    OP_C2S_EPICWEAPONBREAKPROTECT: _handle_epic_weapon_break_protect,
    OP_C2S_ORANGEWEAPONREFRESHPROP: _handle_orange_weapon_refresh_prop,
    OP_C2S_ORANGEWEAPONPROPSAVE: _handle_orange_weapon_prop_save,
    OP_C2S_ORANGEWEAPONLOCK: _handle_orange_weapon_lock,
    OP_C2S_EPICWEAPONAWAKE: _handle_epic_weapon_awake,
    OP_C2S_AWAKENWEAPONSWALLOW: _handle_awaken_weapon_swallow,
    OP_C2S_AWAKENWEAPONEVOLVE: _handle_awaken_weapon_evolve,
    OP_C2S_EPICWEAPONONEKEYLEVELUP: _handle_epic_weapon_one_key_level_up,
    # Card nurture & SoulMark / Bless / Fel / SkillPoint
    OP_C2S_REQCARDBREAK: _handle_req_card_break,
    OP_C2S_REQCARDSKILLLVLUP: _handle_req_card_skill_lvl_up,
    OP_C2S_INLAYFETTERCARD: _handle_inlay_fetter_card,
    OP_C2S_BUYSKILLPOINT: _handle_buy_skill_point,
    OP_C2S_CARDENGRAVE: _handle_card_engrave,
    OP_C2S_CARDLVUP: _handle_card_lv_up,
    OP_C2S_CHANGECARDSKIN: _handle_change_card_skin,
    OP_C2S_CARDENHANCE: _handle_card_enhance,
    OP_C2S_HANDLECARDENHANCERESULT: _handle_card_enhance_result,
    OP_C2S_GETCARDSKINBAG: _handle_get_card_skin_bag,
    OP_C2S_CARDAROUSALLVUP: _handle_card_arousal_lv_up,
    OP_C2S_CARDAROUSALENHANCELVUP: _handle_card_arousal_enhance_lv_up,
    OP_C2S_ACTIVECARDFEL: _handle_active_card_fel,
    OP_C2S_GETCARDBLESSINFO: _handle_get_card_bless_info,
    OP_C2S_ACTIVATECARDBLESS: _handle_activate_card_bless,
    OP_C2S_CARDBLESSADD: _handle_card_bless_add,
    OP_C2S_USERSOULMARKINFO: _handle_soul_mark_info,
    OP_C2S_USERBUILDSOULMARK: _handle_build_soul_mark,
    OP_C2S_USERMERGESOULMARK: _handle_merge_soul_mark,
    OP_C2S_USERWASHSOULMARK: _handle_wash_soul_mark,
    OP_C2S_USEREQUIPSOULMARK: _handle_equip_soul_mark,
    OP_C2S_USERSOULMARKLOCK: _handle_soul_mark_lock,
}

HANDLED_OPCODES = tuple(_HANDLERS.keys())


def handle_nurture_opcode(opcode: int, payload: bytes) -> Optional[bytes]:
    fn = _HANDLERS.get(opcode)
    if fn is None:
        return None
    return fn(payload)
