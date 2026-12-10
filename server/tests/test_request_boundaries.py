"""Regression tests for state, payment, retry, and network boundaries."""
import base64
import concurrent.futures
import copy
import io
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battle_data
import codec
import fastbuf_auto
import limit_lottery_data
import stub_server
from player_resources import spend_resources
from player_store import PlayerStore, PlayerStoreError
from tests.test_runestone_purchase import _decode_class, _load_schema


SCHEMA = _load_schema()


def decode(raw, class_name):
    return _decode_class(codec.FastBufReader(codec.parse_frame(raw).payload), class_name, SCHEMA)


class RequestBoundaryTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory(prefix='mt2-boundary-tests-')
        self.addCleanup(temp_dir.cleanup)
        self.store = PlayerStore(os.path.join(temp_dir.name, 'players.sqlite3'))
        state = battle_data._default_progress_state()
        state.update({'gold': 1000, 'stone': 0, 'level': 10, 'exp': 0, 'items': {}})
        for patcher in (
            mock.patch.object(battle_data, '_PLAYER_STORE', self.store),
            mock.patch.object(battle_data, '_SAVE_PATH', battle_data._DEFAULT_SAVE_PATH),
            mock.patch.object(battle_data, 'PROGRESS_STATE', state),
            mock.patch.dict(stub_server._BATTLE_CONTEXTS, {}, clear=True),
            mock.patch.object(stub_server, 'log'),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.server = stub_server.make_server(0, '127.0.0.1')
        self.server.handle_error = mock.Mock()
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def post(self, opcode, payload):
        raw = codec.Frame(opcode=opcode, payload=payload).pack()
        request = urllib.request.Request(
            'http://127.0.0.1:%d/ransmit.cgi' % self.server.server_port,
            data=base64.b64encode(raw))
        with urllib.request.urlopen(request, timeout=2) as response:
            return base64.b64decode(response.read(), validate=True)

    def start_payload(self, protocol_key=80):
        return fastbuf_auto.encode_class('C2S_DuplicateCombat', {
            'sessionInfo': {'userid': 10001, 'key': 123456, 'protocolKey': protocol_key},
            'dupData': {'dupEntry': 1, 'dupType': 0, 'trenchEntry': 16},
            'cardPosList': [1001], 'start_time': 1800000000,
        })

    def end_payload(self, passed=True, protocol_key=82):
        return fastbuf_auto.encode_class('C2S_DuplicateEndReq', {
            'sessionInfo': {'userid': 10001, 'key': 123456, 'protocolKey': protocol_key},
            'data': {'result': passed, 'time': 10, 'end_time': 1800000010},
        })

    def test_empty_inventory_survives_sqlite_reload(self):
        battle_data.save_progress(battle_data.PROGRESS_STATE)
        loaded = battle_data.load_progress()
        self.assertEqual(loaded['items'], {})

    def test_legacy_save_missing_inventory_gets_defaults(self):
        self.assertEqual(battle_data._normalize_progress_state({})['items'], battle_data.DEFAULT_ITEMS)

    def test_end_without_start_does_not_grant_rewards(self):
        before = copy.deepcopy(battle_data.PROGRESS_STATE)
        result = decode(self.post(353, self.end_payload()), 'S2C_DuplicateEndReq')
        self.assertEqual(result['result'], 608)
        self.assertFalse(result['is_pass'])
        self.assertEqual(result['reward']['gold'], 0)
        self.assertEqual(before, battle_data.PROGRESS_STATE)

    def test_win_matches_changed_protocol_key_and_retries_once(self):
        self.post(65, self.start_payload())
        first = self.post(353, self.end_payload(protocol_key=82))
        after = copy.deepcopy(battle_data.PROGRESS_STATE)
        # Real capture: out/stub_server_live.log:415,420 changes 0x50 -> 0x52.
        retry = self.post(353, self.end_payload(protocol_key=83))
        result = decode(first, 'S2C_DuplicateEndReq')
        self.assertEqual(result['dupData']['trenchEntry'], 16)
        self.assertTrue(result['is_pass'])
        self.assertEqual(after['gold'], 1200)
        self.assertEqual(first, retry)
        self.assertEqual(after, battle_data.PROGRESS_STATE)
        self.assertEqual(after, self.store.load_player_state(10001))

    def test_loss_and_loss_retry_do_not_grant_win_rewards(self):
        self.post(65, self.start_payload())
        before = copy.deepcopy(battle_data.PROGRESS_STATE)
        first = self.post(353, self.end_payload(False))
        result = decode(first, 'S2C_DuplicateEndReq')
        self.assertEqual(result['result'], 0)
        self.assertFalse(result['is_pass'])
        self.assertEqual(result['reward']['gold'], 0)
        self.assertEqual(result['reward']['exp'], 0)
        self.assertEqual(result['grade'], 0)
        self.assertEqual(first, self.post(353, self.end_payload(False, 83)))
        self.assertEqual(before, battle_data.PROGRESS_STATE)

    def test_completed_battle_rejects_different_result_and_allows_new_start(self):
        self.post(65, self.start_payload())
        self.post(353, self.end_payload())
        result = decode(self.post(353, self.end_payload(False)), 'S2C_DuplicateEndReq')
        self.assertEqual(result['result'], 608)
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1200)
        # Retrying the original start must not reopen the completed battle.
        self.post(65, self.start_payload())
        self.post(353, self.end_payload())
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1200)
        self.post(65, self.start_payload(protocol_key=84))
        self.post(353, self.end_payload(protocol_key=85))
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1400)

    def test_failed_commit_restores_battle_context_for_retry(self):
        self.post(65, self.start_payload())
        before = copy.deepcopy(battle_data.PROGRESS_STATE)
        contexts = copy.deepcopy(stub_server._BATTLE_CONTEXTS)
        handler = stub_server.Handler.__new__(stub_server.Handler)
        with mock.patch.object(self.store, 'save_player_state', side_effect=PlayerStoreError('disk full')):
            with self.assertRaisesRegex(PlayerStoreError, 'disk full'):
                handler._process_game_frame(codec.Frame(opcode=353, payload=self.end_payload()))
        self.assertEqual(before, battle_data.PROGRESS_STATE)
        self.assertEqual(contexts, stub_server._BATTLE_CONTEXTS)
        self.assertIsNone(self.store.load_player_state(10001))
        self.post(353, self.end_payload())
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1200)

    def test_slow_request_body_does_not_block_other_game_requests(self):
        reading = threading.Event()
        original = stub_server.Handler._read_post_body

        def observe(handler):
            if handler.headers.get('X-Test-Slow'):
                reading.set()
            return original(handler)

        slow = socket.create_connection(('127.0.0.1', self.server.server_port), timeout=2)
        try:
            with mock.patch.object(stub_server.Handler, '_read_post_body', observe):
                slow.sendall(b'POST /ransmit.cgi HTTP/1.1\r\nHost: localhost\r\n'
                             b'X-Test-Slow: 1\r\nContent-Length: 100\r\n\r\nx')
                self.assertTrue(reading.wait(timeout=1))
                self.assertEqual(codec.parse_frame(self.post(873, b'\0' * 16)).opcode, 880)
        finally:
            slow.shutdown(socket.SHUT_RDWR)
            slow.close()

    def test_failed_lottery_response_restores_costs_and_free_quota(self):
        before = copy.deepcopy(battle_data.PROGRESS_STATE)
        payload = (codec.FastBufWriter().i64(10001).i32(123456).i32(1)
                   .i32(0).i32(0).bool(False).bool(True).bool(False).i32(0).getvalue())
        original = fastbuf_auto.encode_class

        def fail_response(class_name, fields):
            if class_name == 'S2C_DrawLotteryCard':
                raise RuntimeError('cannot encode reward')
            return original(class_name, fields)

        handler = stub_server.Handler.__new__(stub_server.Handler)
        with mock.patch.object(fastbuf_auto, 'encode_class', side_effect=fail_response):
            with self.assertRaisesRegex(RuntimeError, 'cannot encode reward'):
                handler._process_game_frame(codec.Frame(opcode=277, payload=payload))
        self.assertEqual(before, battle_data.PROGRESS_STATE)
        self.assertIsNone(self.store.load_player_state(10001))

    def test_stalled_request_body_times_out_with_408(self):
        slow = socket.create_connection(('127.0.0.1', self.server.server_port), timeout=2)
        try:
            with mock.patch.object(stub_server, 'POST_READ_TIMEOUT', 0.05):
                slow.sendall(b'POST /ransmit.cgi HTTP/1.1\r\nHost: localhost\r\n'
                             b'Content-Length: 100\r\n\r\nx')
                response = slow.recv(4096)
                self.assertIn(b' 408 ', response.split(b'\r\n', 1)[0])
            self.assertEqual(codec.parse_frame(self.post(873, b'\0' * 16)).opcode, 880)
        finally:
            slow.close()

    def test_missing_response_rolls_back_mutations(self):
        before = copy.deepcopy(battle_data.PROGRESS_STATE)

        def no_response(_frame):
            battle_data.PROGRESS_STATE['gold'] = 9999
            battle_data.save_progress(battle_data.PROGRESS_STATE)
            stub_server._BATTLE_CONTEXTS[b'test'] = {'new': True}
            return None

        handler = stub_server.Handler.__new__(stub_server.Handler)
        with mock.patch.object(handler, '_do_POST_locked', side_effect=no_response):
            self.assertIsNone(handler._process_game_frame(codec.Frame(opcode=65000)))
        self.assertEqual(before, battle_data.PROGRESS_STATE)
        self.assertEqual(stub_server._BATTLE_CONTEXTS, {})
        self.assertIsNone(self.store.load_player_state(10001))

    def fake_handler(self, opcode, payload):
        handler = stub_server.Handler.__new__(stub_server.Handler)
        body = base64.b64encode(codec.Frame(opcode=opcode, payload=payload).pack())
        handler.path = '/ransmit.cgi'
        handler.headers = {'Content-Length': str(len(body))}
        handler.connection = mock.Mock()
        handler.connection.gettimeout.return_value = None
        handler.rfile = io.BytesIO(body)
        handler.wfile = mock.Mock()
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        return handler

    def test_failed_response_write_keeps_committed_reward_and_retry_result(self):
        self.post(65, self.start_payload())
        handler = self.fake_handler(353, self.end_payload())
        handler.wfile.write.side_effect = BrokenPipeError('reader disconnected')
        with self.assertRaises(BrokenPipeError):
            handler.do_POST()
        self.assertEqual(self.store.load_player_state(10001)['gold'], 1200)
        self.assertTrue(decode(self.post(353, self.end_payload()), 'S2C_DuplicateEndReq')['is_pass'])
        self.assertEqual(battle_data.PROGRESS_STATE['gold'], 1200)

    def test_response_is_written_without_holding_state_lock(self):
        handler = self.fake_handler(873, b'\0' * 16)

        def write(_body):
            def acquire_from_another_thread():
                acquired = battle_data.STATE_LOCK.acquire(timeout=0.5)
                if acquired:
                    battle_data.STATE_LOCK.release()
                return acquired
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                self.assertTrue(pool.submit(acquire_from_another_thread).result(timeout=1))

        handler.wfile.write.side_effect = write
        handler.do_POST()

    def test_invalid_or_oversized_content_length_is_rejected_before_read(self):
        for headers in ({'Content-Length': '-1'}, {'Content-Length': 'bad'},
                        {'Content-Length': str(stub_server.MAX_POST_BYTES + 1)},
                        {'Transfer-Encoding': 'chunked'}):
            with self.subTest(headers=headers):
                handler = self.fake_handler(873, b'\0' * 16)
                handler.headers = headers
                handler.rfile = mock.Mock()
                with self.assertRaises(ValueError):
                    handler._read_post_body()
                handler.rfile.read.assert_not_called()


class LotteryCostTest(unittest.TestCase):
    def setUp(self):
        self.state = {'gold': 9000, 'stone': 180, 'cards': {}, 'items': {}}
        options = {
            0: {'stone': 180, 'gold': 0, 'count': 1, 'drop': -1, 'last_drop': -1,
                'lottery_entry': 0, 'ticket_entry': 1228, 'free_cd': 86400, 'day_free_count': 1},
            2: {'stone': 0, 'gold': 9000, 'count': 1, 'drop': -1, 'last_drop': -1,
                'lottery_entry': 1, 'ticket_entry': 1226, 'free_cd': 300, 'day_free_count': 5},
        }
        for patcher in (mock.patch.object(battle_data, 'PROGRESS_STATE', self.state),
                        mock.patch.object(battle_data, 'LOTTERY_OPTIONS', options),
                        mock.patch.object(battle_data, 'save_progress')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def draw(self, option=0, pool=0, free=False, ticket=False, niudan=False):
        payload = (codec.FastBufWriter().i64(10001).i32(123456).i32(1)
                   .i32(pool).i32(option).bool(niudan).bool(free).bool(ticket).i32(0).getvalue())
        return decode(battle_data.build_s2c_draw_lottery_card(payload), 'S2C_DrawLotteryCard')

    def test_insufficient_currency_does_not_deduct_or_roll_rewards(self):
        for option, pool, field, error in ((0, 0, 'stone', 111), (2, 1, 'gold', 103)):
            with self.subTest(currency=field):
                self.state[field] = 0
                before = copy.deepcopy(self.state)
                result = self.draw(option, pool)
                self.assertEqual(result['result'], error)
                self.assertEqual(result['rewardList'], [])
                self.assertEqual(before, self.state)
                battle_data.save_progress.assert_not_called()

    def test_exact_balance_deducts_once_and_grants_one_reward(self):
        result = self.draw()
        self.assertEqual(result['result'], 0)
        self.assertEqual(result['stone'], 0)
        self.assertEqual(len(result['rewardList']), 1)
        battle_data.save_progress.assert_called_once()

    def test_bad_option_and_pool_are_rejected_without_mutation(self):
        for option, pool in ((999, 0), (0, 1)):
            before = copy.deepcopy(self.state)
            self.assertEqual(self.draw(option, pool)['result'], 1202)
            self.assertEqual(before, self.state)

    def test_free_count_and_cooldown_are_server_owned(self):
        with mock.patch.object(battle_data.time, 'time', return_value=1800000000):
            first = self.draw(free=True)
            self.assertEqual(first['result'], 0)
            self.assertEqual(first['free_count'], 0)
            before = copy.deepcopy(self.state)
            self.assertEqual(self.draw(free=True)['result'], 1201)
            self.assertEqual(before, self.state)
            self.assertEqual(self.state['stone'], 180)
            gold = self.draw(2, 1, free=True)
            self.assertEqual(gold['freeCd'], 1800000300)
            self.assertEqual(gold['free_count'], 4)
            self.assertEqual(self.draw(2, 1, free=True)['result'], 1201)
            info = decode(limit_lottery_data.build_s2c_get_lottery_card_info(), 'S2C_GetLotteryCardInfo')
            discounts = {row['entry']: row for row in info['discountList']}
            self.assertEqual(discounts[2]['free_cd'], gold['freeCd'])
            self.assertEqual(discounts[2]['free_count'], 4)
        with mock.patch.object(battle_data.time, 'time', return_value=1800000300):
            self.assertEqual(self.draw(2, 1, free=True)['result'], 0)
        with mock.patch.object(battle_data.time, 'time', return_value=1800086401):
            self.assertEqual(self.draw(free=True)['result'], 0)

    def test_ticket_is_required_and_consumed_instead_of_currency(self):
        before = copy.deepcopy(self.state)
        self.assertEqual(self.draw(ticket=True)['result'], 129)
        self.assertEqual(before, self.state)
        self.state['items']['1228'] = 1
        result = self.draw(ticket=True)
        self.assertEqual(result['result'], 0)
        self.assertEqual(result['ticket'], {'entry': 1228, 'num': 0, 'diff': -1})
        self.assertEqual(self.state['stone'], 180)
        self.assertNotIn('1228', self.state['items'])

    def test_conflicting_or_unsupported_payment_flags_are_rejected(self):
        for flags in ({'free': True, 'ticket': True}, {'niudan': True}):
            before = copy.deepcopy(self.state)
            self.assertEqual(self.draw(**flags)['result'], 12488)
            self.assertEqual(before, self.state)

    def test_multiple_resource_costs_are_validated_before_any_deduction(self):
        before = copy.deepcopy(self.state)
        self.assertEqual(spend_resources(self.state, gold=1, stone=181), 111)
        self.assertEqual(before, self.state)
        self.assertEqual(spend_resources(self.state, gold=1, items={1228: 1}), 129)
        self.assertEqual(before, self.state)
        with self.assertRaises(ValueError):
            spend_resources(self.state, gold=-1)
        self.assertEqual(before, self.state)


if __name__ == '__main__':
    unittest.main()
