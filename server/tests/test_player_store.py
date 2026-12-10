import base64
import copy
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

import battle_data
import codec
from player_store import PlayerStore, PlayerStoreError
import stub_server
from stub_server import _battle_context_key

# unittest discovery imports every test module before executing the suite. Keep
# business-module saves made by tests out of the developer's real player file.
_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="mt2-server-tests-")
battle_data._PLAYER_STORE = PlayerStore(
    os.path.join(_TEST_DB_DIR.name, "players.sqlite3")
)


class PlayerStoreTest(unittest.TestCase):
    def test_imports_legacy_save_once_and_keeps_backup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "players.sqlite3")
            legacy_path = os.path.join(temp_dir, "save_10001.json")
            original = {"level": 25, "gold": 54321, "cards": {"1001": {"level": 8}}}
            with open(legacy_path, "w", encoding="utf-8") as stream:
                json.dump(original, stream)

            store = PlayerStore(db_path)
            imported = store.load_player_state(10001, legacy_path)
            self.assertEqual(imported, original)

            backup_path = legacy_path + ".pre_sqlite.bak"
            with open(backup_path, "r", encoding="utf-8") as stream:
                self.assertEqual(json.load(stream), original)

            with open(legacy_path, "w", encoding="utf-8") as stream:
                json.dump({"level": 1}, stream)
            self.assertEqual(store.load_player_state(10001, legacy_path), original)

    def test_saves_players_independently(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = PlayerStore(os.path.join(temp_dir, "players.sqlite3"))
            first = {"level": 12, "gold": 800}
            second = {"level": 3, "gold": 100}

            store.save_player_state(10001, first)
            store.save_player_state(10002, second)

            self.assertEqual(store.load_player_state(10001), first)
            self.assertEqual(store.load_player_state(10002), second)
            self.assertIsNone(store.load_player_state(10003))

    def test_corrupt_legacy_save_fails_without_discarding_copy(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "players.sqlite3")
            legacy_path = os.path.join(temp_dir, "save_10001.json")
            corrupt = b"{not valid json"
            with open(legacy_path, "wb") as stream:
                stream.write(corrupt)

            store = PlayerStore(db_path)
            with self.assertRaises(PlayerStoreError):
                store.load_player_state(10001, legacy_path)

            with open(legacy_path + ".pre_sqlite.bak", "rb") as stream:
                self.assertEqual(stream.read(), corrupt)

    def test_progress_batch_commits_once_and_discards_uncommitted_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            original_store = battle_data._PLAYER_STORE
            original_state = battle_data.PROGRESS_STATE
            isolated_store = PlayerStore(os.path.join(temp_dir, "players.sqlite3"))
            battle_data._PLAYER_STORE = isolated_store
            battle_data.PROGRESS_STATE = {"gold": 100}
            try:
                battle_data.begin_progress_batch()
                battle_data.PROGRESS_STATE["gold"] = 250
                battle_data.save_progress(battle_data.PROGRESS_STATE)
                self.assertIsNone(isolated_store.load_player_state(10001))
                self.assertTrue(battle_data.commit_progress_batch())
                self.assertEqual(isolated_store.load_player_state(10001), {"gold": 250})
                battle_data.end_progress_batch()

                battle_data.begin_progress_batch()
                battle_data.PROGRESS_STATE["gold"] = 999
                battle_data.save_progress(battle_data.PROGRESS_STATE)
                battle_data.discard_progress_batch()
                self.assertEqual(isolated_store.load_player_state(10001), {"gold": 250})
                battle_data.end_progress_batch()
            finally:
                battle_data.end_progress_batch()
                battle_data._PLAYER_STORE = original_store
                battle_data.PROGRESS_STATE = original_state

    def test_battle_context_key_uses_only_the_shared_session_prefix(self):
        prefix = bytes.fromhex("11 27 00 00 00 00 00 00 40 e2 01 00 00 00 00 00")
        first = _battle_context_key(prefix + b"first request body")
        second = _battle_context_key(prefix + b"different request body")
        other_prefix = bytes.fromhex("12 27 00 00 00 00 00 00 40 e2 01 00 00 00 00 00")

        self.assertEqual(first, second)
        self.assertEqual(len(first), 12)
        self.assertEqual(first, _battle_context_key(prefix[:12] + b'\x52\0\0\0' + b'result'))
        self.assertNotEqual(first, _battle_context_key(other_prefix + b"first request body"))

    def test_failed_http_handler_restores_state_and_discards_database_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            original_store = battle_data._PLAYER_STORE
            original_state = battle_data.PROGRESS_STATE
            isolated_store = PlayerStore(os.path.join(temp_dir, "players.sqlite3"))
            battle_data._PLAYER_STORE = isolated_store
            battle_data.PROGRESS_STATE = {"gold": 321, "items": {"1": 2}}
            state_before = copy.deepcopy(battle_data.PROGRESS_STATE)
            server = stub_server.make_server(0, "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def fail_after_mutation(_payload):
                    battle_data.PROGRESS_STATE["gold"] = 999
                    battle_data.save_progress(battle_data.PROGRESS_STATE)
                    raise RuntimeError("intentional test failure")

                request = urllib.request.Request(
                    "http://127.0.0.1:%d/ransmit.cgi?serverId=1&userid=10001" % server.server_port,
                    data=base64.b64encode(codec.Frame(opcode=881, payload=b"\0" * 16).pack()),
                    method="POST",
                )
                with mock.patch.object(stub_server, "log") as log_mock, \
                     mock.patch.object(battle_data, "build_s2c_use_item", side_effect=fail_after_mutation):
                    with urllib.request.urlopen(request, timeout=5) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(json.loads(response.read()), {
                            "code": 0, "data": {}, "message": ""
                        })

                self.assertEqual(battle_data.PROGRESS_STATE, state_before)
                self.assertIsNone(isolated_store.load_player_state(10001))
                self.assertTrue(any("handler_err" in str(call.args[0]) for call in log_mock.call_args_list))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                battle_data._PLAYER_STORE = original_store
                battle_data.PROGRESS_STATE = original_state


if __name__ == "__main__":
    unittest.main()
