"""宠物、宝石、史诗/橙武/觉醒武器与卡牌核心养成协议单元测试。"""
import json
import os
import struct
import sys
import unittest
from unittest import mock

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

import battle_data
import codec
import nurture_data


def _load_schema() -> dict:
    path = os.path.join(SERVER_DIR, 'fastbuf_schema.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _read_value(r: codec.FastBufReader, ftype: str, schema: dict, enums: set, classes: dict):
    if ftype in ('int', 'Int32'):
        return r.i32()
    if ftype in ('uint', 'UInt32'):
        return r.u32()
    if ftype in ('long', 'Int64'):
        return r.i64()
    if ftype in ('ulong', 'UInt64'):
        return int.from_bytes(r._take(8), 'little', signed=False)
    if ftype in ('short', 'Int16'):
        return r.i16()
    if ftype in ('ushort', 'UInt16'):
        return r.u16()
    if ftype in ('byte', 'Byte'):
        return r.u8()
    if ftype in ('bool', 'Boolean'):
        return r.bool()
    if ftype in ('float', 'Single'):
        return struct.unpack('<f', r._take(4))[0]
    if ftype in ('string', 'String'):
        return r.string()
    if ftype.startswith('List<') and ftype.endswith('>'):
        cnt = r.i16()
        inner = ftype[5:-1].strip()
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    if ftype.endswith('[]'):
        cnt = r.i16()
        inner = ftype[:-2].strip()
        return [_read_value(r, inner, schema, enums, classes) for _ in range(cnt)]
    cname = ftype if ftype in classes else ftype.split('.')[-1]
    if cname in classes:
        return _decode_class(r, cname, schema, enums, classes)
    ename = ftype if ftype in enums else ftype.split('.')[-1]
    if ename in enums:
        return r.i32()
    raise ValueError(f'Unsupported FastBuf type: {ftype}')


def _decode_class(r: codec.FastBufReader, class_name: str, schema: dict,
                  enums: set = None, classes: dict = None) -> dict:
    if enums is None:
        enums = set(schema['enums'])
    if classes is None:
        classes = schema['classes']
    out = {}
    for ftype, fname in classes[class_name]:
        out[fname] = _read_value(r, ftype, schema, enums, classes)
    return out


def _write_session(w: codec.FastBufWriter, userid: int = 10001) -> None:
    w.i64(userid)
    w.i32(1)
    w.i32(1)


class TestNurtureProtocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = _load_schema()

    def setUp(self) -> None:
        self.state = {
            'level': 20,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'skillPoint': 10,
            'items': {'501': 10, '601': 20},
            'gems': {'501': 5},
            'cards': {
                '1001': {'level': 10, 'curExp': 0, 'starLv': 2, 'quality': 2, 'skills': [1, 1, 1, 1]},
                '1002': {'level': 8, 'curExp': 0, 'starLv': 1, 'quality': 1, 'skills': [1, 1, 1, 1]},
            },
        }
        self.p_state = mock.patch.object(battle_data, 'PROGRESS_STATE', self.state)
        self.p_save = mock.patch.object(battle_data, 'save_progress')
        self.p_state.start()
        self.mock_save = self.p_save.start()

    def tearDown(self) -> None:
        self.p_save.stop()
        self.p_state.stop()

    def _decode_s2c(self, raw_frame: bytes, expected_opcode: int, class_name: str) -> dict:
        self.assertIsNotNone(raw_frame)
        frame = codec.parse_frame(raw_frame)
        self.assertEqual(frame.opcode, expected_opcode)
        r = codec.FastBufReader(frame.payload)
        decoded = _decode_class(r, class_name, self.schema)
        self.assertEqual(r.pos, len(frame.payload), f'Unconsumed trailing bytes in {class_name}')
        self.assertEqual(decoded.get('result'), 0)
        return decoded

    def test_unknown_opcode_returns_none(self) -> None:
        self.assertIsNone(nurture_data.handle_nurture_opcode(999999, b''))

    def test_all_handled_opcodes_count_and_smoke(self) -> None:
        self.assertEqual(len(nurture_data.HANDLED_OPCODES), 67)
        w = codec.FastBufWriter()
        _write_session(w)
        # Smoke test every opcode with a minimal session header
        for op in nurture_data.HANDLED_OPCODES:
            resp = nurture_data.handle_nurture_opcode(op, w.getvalue())
            self.assertIsNotNone(resp, f'Opcode {op} returned None')

    def test_pet_lifecycle(self) -> None:
        # Compose pet 101
        w = codec.FastBufWriter()
        _write_session(w)
        w.i16(101)
        comp = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETCOMPOSE, w.getvalue()),
            nurture_data.OP_S2C_PETCOMPOSE,
            'S2C_PetCompose',
        )
        unid = comp['newPet']['unid']
        self.assertEqual(comp['newPet']['entry'], 101)

        # Level up pet
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(101)
        w.i32(1000)
        lv = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETLVUP, w.getvalue()),
            nurture_data.OP_S2C_PETLVUP,
            'S2C_PetLvUp',
        )
        self.assertEqual(lv['pet']['level'], 2)

        # Skill level up
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(unid)
        w.i16(1011)
        sk = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETSKILLLVUP, w.getvalue()),
            nurture_data.OP_S2C_PETSKILLLVUP,
            'S2C_PetSkillLvUp',
        )
        self.assertEqual(sk['pet']['skills'][0]['level'], 2)

        # Upgrade quality
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(101)
        qual = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETUPGRADEQUALITY, w.getvalue()),
            nurture_data.OP_S2C_PETUPGRADEQUALITY,
            'S2C_PetUpgradeQuality',
        )
        self.assertEqual(qual['pet']['quality'], 2)

        # Select combat & get pets list & get combat
        w = codec.FastBufWriter()
        _write_session(w)
        w.i16(1)
        w.i64(unid)
        sel = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETSELECTCOMBAT, w.getvalue()),
            nurture_data.OP_S2C_PETSELECTCOMBAT,
            'S2C_PetSelectCombat',
        )
        self.assertEqual(sel['combatPets'], [unid])

        w = codec.FastBufWriter()
        _write_session(w)
        lst = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_GETPETSLIST, w.getvalue()),
            nurture_data.OP_S2C_GETPETSLIST,
            'S2C_GetPetsList',
        )
        self.assertEqual(len(lst['petsList']), 1)
        self.assertEqual(lst['combatPets'], [unid])

        # Fetters & Genius & EnhanceUnlock
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(unid)
        w.i64(100002)
        w.bool(True)
        fet = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PET_FETTERS, w.getvalue()),
            nurture_data.OP_S2C_PET_FETTERS,
            'S2C_Pet_Fetters',
        )
        self.assertEqual(fet['pet_fetter']['pet_fetters'], [100002])

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(unid)
        w.i32(11)
        gs = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PET_GENIUS_START, w.getvalue()),
            nurture_data.OP_S2C_PET_GENIUS_START,
            'S2C_Pet_Genius_Start',
        )
        self.assertEqual(gs['pet_genius']['genius'][0]['lev'], 1)

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(unid)
        w.i32(11)
        w.i32(1)
        gl = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PET_GENIUS_LEVUP, w.getvalue()),
            nurture_data.OP_S2C_PET_GENIUS_LEVUP,
            'S2C_Pet_Genius_LevUp',
        )
        self.assertEqual(gl['pet_genius']['genius'][0]['lev'], 2)

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(unid)
        w.i32(0)
        eu = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_PETENHANCEUNLOCK, w.getvalue()),
            nurture_data.OP_S2C_PETENHANCEUNLOCK,
            'S2C_PetEnhanceUnlock',
        )
        self.assertEqual(eu['pet']['enhance_lev'], 1)

    def test_gem_and_card_gem_operations(self) -> None:
        # GetGemBag
        w = codec.FastBufWriter()
        _write_session(w)
        bag = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_GETGEMBAG, w.getvalue()),
            nurture_data.OP_S2C_GETGEMBAG,
            'S2C_GetGemBag',
        )
        self.assertEqual(bag['gemList'][0]['entry'], 501)

        # EnchaseCardGem
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(0)
        w.i32(501)
        enc = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_ENCHASECARDGEM, w.getvalue()),
            nurture_data.OP_S2C_ENCHASECARDGEM,
            'S2C_EnchaseCardGem',
        )
        self.assertEqual(enc['CardInfo']['cardGemInfo'][0]['entry'], 501)

        # RemoveCardGem
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(0)
        rem = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_REMOVECARDGEM, w.getvalue()),
            nurture_data.OP_S2C_REMOVECARDGEM,
            'S2C_RemoveCardGem',
        )
        self.assertEqual(rem['CardInfo']['cardGemInfo'][0]['entry'], 0)

        # BatchEnchaseCardGem & BatchRemoveCardGem
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        b_enc = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_BATCHENCHASECARDGEM, w.getvalue()),
            nurture_data.OP_S2C_BATCHENCHASECARDGEM,
            'S2C_BatchEnchaseCardGem',
        )
        self.assertEqual(b_enc['cardInfo']['cardGemInfo'][0]['entry'], 501)

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        b_rem = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_BATCHREMOVECARDGEM, w.getvalue()),
            nurture_data.OP_S2C_BATCHREMOVECARDGEM,
            'S2C_BatchRemoveCardGem',
        )
        self.assertEqual(b_rem['cardInfo']['cardGemInfo'][0]['entry'], 0)

        # BatchComposeCardGem
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(501)
        comp = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_BATCHCOMPOSECARDGEM, w.getvalue()),
            nurture_data.OP_S2C_BATCHCOMPOSECARDGEM,
            'S2C_BatchComposeCardGem',
        )
        self.assertTrue(len(comp['change_items']) >= 1)

    def test_epic_orange_awaken_weapon_lifecycle(self) -> None:
        # Compose epic weapon
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(3001)
        comp = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_EPICWEAPONCOMPOSE, w.getvalue()),
            nurture_data.OP_S2C_EPICWEAPONCOMPOSE,
            'S2C_EpicWeaponCompose',
        )
        wid = comp['newWeapon']['id']

        # Equip on 1001
        w = codec.FastBufWriter()
        _write_session(w)
        w.i16(wid)
        w.i64(1001)
        eq = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_EPICWEAPONEQUIP, w.getvalue()),
            nurture_data.OP_S2C_EPICWEAPONEQUIP,
            'S2C_EpicWeaponEquip',
        )
        self.assertEqual(eq['changeCardInfo']['epicWeaponId'], wid)

        # Refresh prop & save
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(wid)
        w.i16(2)
        w.bool(True)
        w.bool(False)
        w.bool(False)
        w.i32(1)
        w.i32(0)
        w.i32(0)
        ref = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_ORANGEWEAPONREFRESHPROP, w.getvalue()),
            nurture_data.OP_S2C_ORANGEWEAPONREFRESHPROP,
            'S2C_OrangeWeaponReFreshProp',
        )
        self.assertTrue(ref['bTargetFinish'])

        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(wid)
        sav = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_ORANGEWEAPONPROPSAVE, w.getvalue()),
            nurture_data.OP_S2C_ORANGEWEAPONPROPSAVE,
            'S2C_OrangeWeaponPropSave',
        )
        self.assertEqual(len(sav['propVal']), 2)

        # Awaken evolve
        w = codec.FastBufWriter()
        _write_session(w)
        w.i16(wid)
        evo = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_AWAKENWEAPONEVOLVE, w.getvalue()),
            nurture_data.OP_S2C_AWAKENWEAPONEVOLVE,
            'S2C_AwakenWeaponEvolve',
        )
        self.assertEqual(evo['awake_weapon_data']['lv'], 2)

        # Unequip
        w = codec.FastBufWriter()
        _write_session(w)
        w.i16(wid)
        w.i64(1001)
        uneq = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_EPICWEAPONUNEQUIP, w.getvalue()),
            nurture_data.OP_S2C_EPICWEAPONUNEQUIP,
            'S2C_EpicWeaponUnequip',
        )
        self.assertEqual(uneq['changeCardInfo']['epicWeaponId'], 0)

    def test_core_card_nurture_and_soulmark(self) -> None:
        # CardLvUp
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(15)
        w.i32(1)
        lv = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_CARDLVUP, w.getvalue()),
            nurture_data.OP_S2C_CARDLVUP,
            'S2C_CardLvUp',
        )
        self.assertEqual(lv['cardInfo']['cardInfo']['level'], 15)

        # ReqCardBreak
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(1)
        brk = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_REQCARDBREAK, w.getvalue()),
            nurture_data.OP_S2C_REQCARDBREAK,
            'S2C_ReqCardBreak',
        )
        self.assertEqual(brk['cardInfo']['cardInfo']['quality'], 3)

        # ReqCardSkillLvlUp & BuySkillPoint
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(0)
        w.i32(1)
        sk = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_REQCARDSKILLLVLUP, w.getvalue()),
            nurture_data.OP_S2C_REQCARDSKILLLVLUP,
            'S2C_ReqCardSkillLvlUp',
        )
        self.assertEqual(sk['skillLv'], 2)

        w = codec.FastBufWriter()
        _write_session(w)
        sp = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_BUYSKILLPOINT, w.getvalue()),
            nurture_data.OP_S2C_BUYSKILLPOINT,
            'S2C_BuySkillPoint',
        )
        self.assertEqual(sp['skillPoint']['buyCount'], 1)

        # CardBless activate & add
        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(1001)
        w.i32(7)
        bl = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_ACTIVATECARDBLESS, w.getvalue()),
            nurture_data.OP_S2C_ACTIVATECARDBLESS,
            'S2C_ActivateCardBless',
        )
        self.assertTrue(bl['cardblessinfo']['hasActivite'])

        # ActiveCardFel
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(0)
        fel = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_ACTIVECARDFEL, w.getvalue()),
            nurture_data.OP_S2C_ACTIVECARDFEL,
            'S2C_ActiveCardFel',
        )
        self.assertEqual(fel['cardInfo']['cardFel']['node'], 1)

        # SoulMark build -> equip -> lock -> merge
        w = codec.FastBufWriter()
        _write_session(w)
        w.i32(3)
        w.i16(0)
        sm1 = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_USERBUILDSOULMARK, w.getvalue()),
            nurture_data.OP_S2C_USERBUILDSOULMARK,
            'S2C_BuildSoulMark',
        )
        sid = sm1['soulmark']['soul_id']

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(sid)
        w.i32(0)
        w.i16(1)
        eq = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_USEREQUIPSOULMARK, w.getvalue()),
            nurture_data.OP_S2C_USEREQUIPSOULMARK,
            'S2C_EquipSoulMark',
        )
        self.assertEqual(eq['soulmark']['soul_id'], sid)

        w = codec.FastBufWriter()
        _write_session(w)
        w.i64(sid)
        w.i16(1)
        lk = self._decode_s2c(
            nurture_data.handle_nurture_opcode(nurture_data.OP_C2S_USERSOULMARKLOCK, w.getvalue()),
            nurture_data.OP_S2C_USERSOULMARKLOCK,
            'S2C_SoulMarkLock',
        )
        self.assertTrue(lk['soulmark']['locked'])


if __name__ == '__main__':
    unittest.main()
