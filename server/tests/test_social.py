"""好友与邮件系统（social_data.py）单元测试。"""
import copy
import os
import sys
import unittest
from unittest import mock

_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

import battle_data
import codec
import social_data


def _session_writer() -> codec.FastBufWriter:
    w = codec.FastBufWriter()
    w.i64(10001)
    w.i32(1)
    w.i32(1)
    return w


class TestSocialData(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_state = copy.deepcopy(battle_data.PROGRESS_STATE)
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update({
            'level': 10,
            'exp': 0,
            'gold': 100000,
            'stone': 10000,
            'phyForce': 120,
            'name': 'mt2crack1',
            'items': {'936': 50, '2422': 10},
        })
        self._save_patcher = mock.patch.object(battle_data, 'save_progress')
        self.mock_save = self._save_patcher.start()

    def tearDown(self) -> None:
        self._save_patcher.stop()
        battle_data.PROGRESS_STATE.clear()
        battle_data.PROGRESS_STATE.update(self._orig_state)

    def test_unknown_opcode_returns_none(self) -> None:
        self.assertIsNone(social_data.handle_social_opcode(99999, b''))

    # ------------------------------------------------------------------ 邮件测试

    def test_mail_list_seeded_and_read(self) -> None:
        raw = social_data.handle_social_opcode(113, _session_writer().getvalue())
        self.assertIsNotNone(raw)
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 114)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)  # OpResult_Ok
        mail_cnt = r.i16()
        self.assertEqual(mail_cnt, 3)

        # 读取第一封邮件
        w = _session_writer()
        w.bool(True)
        w.i64(100001)
        read_raw = social_data.handle_social_opcode(129, w.getvalue())
        read_frame = codec.parse_frame(read_raw)
        self.assertEqual(read_frame.opcode, 130)
        rr = codec.FastBufReader(read_frame.payload)
        self.assertEqual(rr.i32(), 0)
        self.assertTrue(rr.bool())
        self.assertEqual(rr.i64(), 100001)
        self.assertTrue(battle_data.PROGRESS_STATE['mails'][0]['is_readed'])

        # 获取完整邮件内容
        whole_raw = social_data.handle_social_opcode(1651, w.getvalue())
        whole_frame = codec.parse_frame(whole_raw)
        self.assertEqual(whole_frame.opcode, 1652)
        wr = codec.FastBufReader(whole_frame.payload)
        self.assertEqual(wr.i32(), 0)
        self.assertTrue(wr.bool())
        self.assertEqual(wr.i64(), 100001)
        self.assertIn('新人启动礼包', wr.string())

    def test_pick_mail_affix_grants_rewards_once(self) -> None:
        w = _session_writer()
        w.i64(100001)
        raw = social_data.handle_social_opcode(121, w.getvalue())
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 128)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i64(), 100001)

        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 150000)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10500)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['936'], 70)
        self.assertTrue(battle_data.PROGRESS_STATE['mails'][0]['already_pick'])

        # 重复领取不应再增加资源
        social_data.handle_social_opcode(121, w.getvalue())
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 150000)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10500)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['936'], 70)

    def test_get_all_mail_affix_and_delete(self) -> None:
        raw = social_data.handle_social_opcode(4712, _session_writer().getvalue())
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 4713)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 150000)
        self.assertEqual(battle_data.PROGRESS_STATE['stone'], 10500)
        self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], 180)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['936'], 70)
        self.assertEqual(battle_data.PROGRESS_STATE['items']['2422'], 13)

        # 删除 100001 和 100003
        w = _session_writer()
        w.i16(0)  # mailIdList
        w.i16(2)  # sysMailIdList
        w.i64(100001)
        w.i64(100003)
        del_raw = social_data.handle_social_opcode(145, w.getvalue())
        del_frame = codec.parse_frame(del_raw)
        self.assertEqual(del_frame.opcode, 146)
        remaining = [m['mail_id'] for m in battle_data.PROGRESS_STATE['mails']]
        self.assertEqual(remaining, [100002])

        # 删除最后一封后不会重新 seed
        w2 = _session_writer()
        w2.i16(0)
        w2.i16(1)
        w2.i64(100002)
        social_data.handle_social_opcode(145, w2.getvalue())
        self.assertEqual(battle_data.PROGRESS_STATE['mails'], [])
        list_raw = social_data.handle_social_opcode(113, _session_writer().getvalue())
        lr = codec.FastBufReader(codec.parse_frame(list_raw).payload)
        self.assertEqual(lr.i32(), 0)
        self.assertEqual(lr.i16(), 0)

    def test_send_mail(self) -> None:
        w = _session_writer()
        w.i64(20001)
        w.string('你好啊')
        raw = social_data.handle_social_opcode(117, w.getvalue())
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 118)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        self.assertEqual(r.i64(), 20001)

    # ------------------------------------------------------------------ 好友测试

    def test_friend_list_and_req_list_seeded(self) -> None:
        w = _session_writer()
        w.bool(False)
        raw = social_data.handle_social_opcode(19, w.getvalue())
        frame = codec.parse_frame(raw)
        self.assertEqual(frame.opcode, 20)
        r = codec.FastBufReader(frame.payload)
        self.assertEqual(r.i32(), 0)
        # PickInviteRewardInfo
        _ = r.i32()
        entry_cnt = r.i16()
        for _ in range(entry_cnt):
            r.i32()
        friend_cnt = r.i16()
        self.assertEqual(friend_cnt, 4)

        req_raw = social_data.handle_social_opcode(39, _session_writer().getvalue())
        req_frame = codec.parse_frame(req_raw)
        self.assertEqual(req_frame.opcode, 40)
        self.assertEqual(len(battle_data.PROGRESS_STATE['friendReqs']), 2)

    def test_agree_refuse_add_delete_friend(self) -> None:
        # 同意 20011
        w = _session_writer()
        w.i64(20011)
        agree_raw = social_data.handle_social_opcode(41, w.getvalue())
        self.assertEqual(codec.parse_frame(agree_raw).opcode, 48)
        ids = [f['id'] for f in battle_data.PROGRESS_STATE['friends']]
        self.assertIn(20011, ids)
        self.assertNotIn(20011, battle_data.PROGRESS_STATE['friendReqs'])

        # 拒绝 20012
        w_ref = _session_writer()
        w_ref.i64(20012)
        w_ref.bool(False)
        ref_raw = social_data.handle_social_opcode(49, w_ref.getvalue())
        self.assertEqual(codec.parse_frame(ref_raw).opcode, 50)
        self.assertEqual(battle_data.PROGRESS_STATE['friendReqs'], [])

        # 添加 20013
        w_add = _session_writer()
        w_add.i64(20013)
        add_raw = social_data.handle_social_opcode(37, w_add.getvalue())
        self.assertEqual(codec.parse_frame(add_raw).opcode, 38)
        self.assertIn(20013, [f['id'] for f in battle_data.PROGRESS_STATE['friends']])

        # 删除 20013
        del_raw = social_data.handle_social_opcode(51, w_add.getvalue())
        self.assertEqual(codec.parse_frame(del_raw).opcode, 52)
        self.assertNotIn(20013, [f['id'] for f in battle_data.PROGRESS_STATE['friends']])

    def test_agree_all_friend(self) -> None:
        raw = social_data.handle_social_opcode(281, _session_writer().getvalue())
        self.assertEqual(codec.parse_frame(raw).opcode, 288)
        self.assertEqual(len(battle_data.PROGRESS_STATE['friends']), 6)
        self.assertEqual(battle_data.PROGRESS_STATE['friendReqs'], [])

    def test_search_shake_recommend_friend(self) -> None:
        w = _session_writer()
        w.bool(False)
        w.i64(0)
        w.string('方砖')
        s_raw = social_data.handle_social_opcode(35, w.getvalue())
        self.assertEqual(codec.parse_frame(s_raw).opcode, 36)

        sh_raw = social_data.handle_social_opcode(53, _session_writer().getvalue())
        self.assertEqual(codec.parse_frame(sh_raw).opcode, 54)

        rec_raw = social_data.handle_social_opcode(4720, _session_writer().getvalue())
        self.assertEqual(codec.parse_frame(rec_raw).opcode, 4721)

    def test_give_and_accept_friend_phy_force(self) -> None:
        w = _session_writer()
        w.i64(20001)
        give_raw = social_data.handle_social_opcode(55, w.getvalue())
        self.assertEqual(codec.parse_frame(give_raw).opcode, 56)
        self.assertTrue(battle_data.PROGRESS_STATE['friends'][0]['alreadyGivePhyForceToday'])

        # 领取单个好友体力
        acc_raw = social_data.handle_social_opcode(57, w.getvalue())
        acc_frame = codec.parse_frame(acc_raw)
        self.assertEqual(acc_frame.opcode, 64)
        ar = codec.FastBufReader(acc_frame.payload)
        self.assertEqual(ar.i32(), 0)
        self.assertEqual(ar.i64(), 20001)
        self.assertEqual(ar.i32(), 122)
        self.assertEqual(ar.i32(), 19)
        self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], 122)

        # 重复领取同一个好友不增加体力
        social_data.handle_social_opcode(57, w.getvalue())
        self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], 122)

        # 一键领取剩余 3 个好友体力（3 * 2 = 6）
        all_raw = social_data.handle_social_opcode(289, _session_writer().getvalue())
        self.assertEqual(codec.parse_frame(all_raw).opcode, 290)
        self.assertEqual(battle_data.PROGRESS_STATE['phyForce'], 128)
        self.assertEqual(battle_data.PROGRESS_STATE['remainPhyForceAccept'], 16)

    # ------------------------------------------------------------------ 周边社交空应答

    def test_qq_friends_fresh_and_recall_details(self) -> None:
        qq_raw = social_data.handle_social_opcode(1399, _session_writer().getvalue())
        qq_frame = codec.parse_frame(qq_raw)
        self.assertEqual(qq_frame.opcode, 1400)
        qr = codec.FastBufReader(qq_frame.payload)
        self.assertEqual(qr.i32(), 0)
        self.assertEqual(qr.i16(), 0)

        rc_raw = social_data.handle_social_opcode(4134, _session_writer().getvalue())
        rc_frame = codec.parse_frame(rc_raw)
        self.assertEqual(rc_frame.opcode, 4135)
        rr = codec.FastBufReader(rc_frame.payload)
        self.assertEqual(rr.i32(), 0)
        self.assertFalse(rr.bool())
        self.assertFalse(rr.bool())
        self.assertEqual(rr.i16(), 0)
        self.assertEqual(rr.i32(), 0)


if __name__ == '__main__':
    unittest.main()
