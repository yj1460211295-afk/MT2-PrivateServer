"""SQLite-backed persistence for player state.

The game server owns this file. Business modules should use the small
PlayerStore API instead of issuing SQL directly.
"""

import json
import os
import shutil
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional


class PlayerStoreError(RuntimeError):
    """Raised when persisted player state cannot be safely loaded or saved."""


class PlayerStore:
    def __init__(self, db_path: str, timeout: float = 5.0) -> None:
        self.db_path = os.path.abspath(db_path)
        self.timeout = float(timeout)
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=self.timeout)

    def _initialize(self) -> None:
        with self._lock:
            connection = self._connect()
            try:
                with connection:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS player_state ("
                        "player_id INTEGER PRIMARY KEY, "
                        "state_json TEXT NOT NULL, "
                        "updated_at TEXT NOT NULL)"
                    )
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS store_metadata ("
                        "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                    )
                    connection.execute(
                        "INSERT INTO store_metadata (key, value) "
                        "VALUES (?, ?) ON CONFLICT(key) DO NOTHING",
                        ("schema_version", "1"),
                    )
            finally:
                connection.close()

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _read_legacy_json(path: str) -> Dict[str, Any]:
        backup_path = path + ".pre_sqlite.bak"
        if not os.path.exists(backup_path):
            shutil.copy2(path, backup_path)
        try:
            with open(path, "r", encoding="utf-8") as stream:
                state = json.load(stream)
        except (OSError, json.JSONDecodeError) as exc:
            raise PlayerStoreError(
                "Cannot import legacy player save %s; original was preserved at %s: %s"
                % (path, backup_path, exc)
            ) from exc
        if not isinstance(state, dict):
            raise PlayerStoreError(
                "Legacy player save %s must contain a JSON object" % path
            )
        return state

    def load_player_state(
        self, player_id: int, legacy_json_path: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        player_id = int(player_id)
        with self._lock:
            connection = self._connect()
            try:
                row = connection.execute(
                    "SELECT state_json FROM player_state WHERE player_id = ?",
                    (player_id,),
                ).fetchone()
                if row is not None:
                    try:
                        state = json.loads(row[0])
                    except json.JSONDecodeError as exc:
                        raise PlayerStoreError(
                            "Stored player state is invalid JSON for player %d" % player_id
                        ) from exc
                    if not isinstance(state, dict):
                        raise PlayerStoreError(
                            "Stored player state must be a JSON object for player %d"
                            % player_id
                        )
                    return state

                if not legacy_json_path or not os.path.isfile(legacy_json_path):
                    return None

                state = self._read_legacy_json(legacy_json_path)
                with connection:
                    connection.execute(
                        "INSERT INTO player_state (player_id, state_json, updated_at) "
                        "VALUES (?, ?, ?) ON CONFLICT(player_id) DO NOTHING",
                        (
                            player_id,
                            json.dumps(state, ensure_ascii=False, separators=(",", ":")),
                            self._timestamp(),
                        ),
                    )
                return state
            finally:
                connection.close()

    def save_player_state(self, player_id: int, state: Dict[str, Any]) -> None:
        player_id = int(player_id)
        if not isinstance(state, dict):
            raise PlayerStoreError("Player state must be a dictionary")
        try:
            state_json = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise PlayerStoreError("Player state cannot be encoded as JSON: %s" % exc) from exc

        with self._lock:
            connection = self._connect()
            try:
                with connection:
                    connection.execute(
                        "INSERT INTO player_state (player_id, state_json, updated_at) "
                        "VALUES (?, ?, ?) ON CONFLICT(player_id) DO UPDATE SET "
                        "state_json = excluded.state_json, updated_at = excluded.updated_at",
                        (player_id, state_json, self._timestamp()),
                    )
            finally:
                connection.close()
