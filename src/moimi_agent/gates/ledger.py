"""Gate 1: Revision Ledger Store (SQLite).

Implements Tyri Gate 1 ("수집 · 장부: 바뀐 것만 판단으로 올린다"):
- Backfill records (`is_backfill=True`) are stored silently without alerting.
- Re-fetched identical payload hashes (`entity_key + payload_hash`) are blocked silently.
- Already-notified facts (`room_id + topic_fingerprint`) are blocked across channels unless marked as a reversal/amendment.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from moimi_agent.gates.schemas import AgentEventInput, GateTrace


class LedgerStore:
    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS event_revisions (
                entity_key TEXT NOT NULL,
                revision INTEGER NOT NULL,
                payload_hash TEXT NOT NULL,
                room_id TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                PRIMARY KEY (entity_key, revision, payload_hash)
            );
            CREATE TABLE IF NOT EXISTS latest_hashes (
                entity_key TEXT PRIMARY KEY,
                payload_hash TEXT NOT NULL,
                revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS notified_facts (
                room_id TEXT NOT NULL,
                topic_fingerprint TEXT NOT NULL,
                summary TEXT NOT NULL,
                PRIMARY KEY (room_id, topic_fingerprint)
            );
            """
        )
        self._conn.commit()

    @staticmethod
    def compute_hash(event: AgentEventInput) -> str:
        canonical = json.dumps(
            {
                "entity_key": event.entity_key,
                "topic_fingerprint": event.topic_fingerprint,
                "sender": event.sender,
                "text": event.text.strip(),
                "metadata_fact": {
                    k: v
                    for k, v in event.metadata.items()
                    if k not in ("fetched_at", "poll_id", "channel_checked_at")
                },
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    def ingest(self, event: AgentEventInput) -> GateTrace:
        payload_hash = self.compute_hash(event)
        cur = self._conn.cursor()

        # Always store revision history for auditing
        cur.execute(
            """
            INSERT OR IGNORE INTO event_revisions
                (entity_key, revision, payload_hash, room_id, source, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (event.entity_key, event.revision, payload_hash, event.room_id, event.source, event.timestamp),
        )

        # 1) Initial backfill suppression
        if event.is_backfill:
            cur.execute(
                "INSERT OR REPLACE INTO latest_hashes (entity_key, payload_hash, revision) VALUES (?, ?, ?)",
                (event.entity_key, payload_hash, event.revision),
            )
            self._conn.commit()
            return GateTrace(
                gate_number=1,
                gate_name="수집 · 리비전 장부 (Ledger)",
                status="SILENT",
                reason="SILENT_BACKFILL: 초기 과거 기록 적재는 저장만 하고 알리지 않습니다.",
                llm_called=False,
                details={"entity_key": event.entity_key, "revision": event.revision, "hash": payload_hash},
            )

        # 2) Unchanged hash suppression (e.g., confirmation timestamp-only refetch)
        row = cur.execute(
            "SELECT payload_hash, revision FROM latest_hashes WHERE entity_key = ?",
            (event.entity_key,),
        ).fetchone()
        if row and row[0] == payload_hash:
            self._conn.commit()
            return GateTrace(
                gate_number=1,
                gate_name="수집 · 리비전 장부 (Ledger)",
                status="SILENT",
                reason="SILENT_UNCHANGED: 확인 시각만 바뀐 동일 리비전 재수집입니다.",
                llm_called=False,
                details={"entity_key": event.entity_key, "hash": payload_hash},
            )

        # Update latest hash
        cur.execute(
            "INSERT OR REPLACE INTO latest_hashes (entity_key, payload_hash, revision) VALUES (?, ?, ?)",
            (event.entity_key, payload_hash, event.revision),
        )

        # 3) Cross-channel duplicate fact suppression unless reversal/amendment
        is_amendment = bool(event.metadata.get("is_amendment") or event.metadata.get("is_reversal"))
        dup = cur.execute(
            "SELECT summary FROM notified_facts WHERE room_id = ? AND topic_fingerprint = ?",
            (event.room_id, event.topic_fingerprint),
        ).fetchone()
        self._conn.commit()

        if dup and not is_amendment:
            return GateTrace(
                gate_number=1,
                gate_name="수집 · 리비전 장부 (Ledger)",
                status="SILENT",
                reason="SILENT_DUPLICATE_FACT: 이미 다른 채널/이전 알림으로 안내한 동일 사안입니다.",
                llm_called=False,
                details={"topic_fingerprint": event.topic_fingerprint, "previous_summary": dup[0]},
            )

        return GateTrace(
            gate_number=1,
            gate_name="수집 · 리비전 장부 (Ledger)",
            status="PASS",
            reason=f"새 변경 사실 감지 (source={event.source}, rev={event.revision}, hash={payload_hash})",
            llm_called=False,
            details={"entity_key": event.entity_key, "revision": event.revision, "hash": payload_hash},
        )

    def record_notified_fact(self, room_id: str, topic_fingerprint: str, summary: str) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO notified_facts (room_id, topic_fingerprint, summary) VALUES (?, ?, ?)",
            (room_id, topic_fingerprint, summary),
        )
        self._conn.commit()

    def clear_room(self, room_id: str) -> None:
        self._conn.execute("DELETE FROM event_revisions WHERE room_id = ?", (room_id,))
        self._conn.execute("DELETE FROM notified_facts WHERE room_id = ?", (room_id,))
        self._conn.execute("DELETE FROM latest_hashes WHERE entity_key LIKE ?", (f"%{room_id}%",))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
