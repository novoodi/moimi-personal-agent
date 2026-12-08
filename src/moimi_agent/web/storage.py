"""SQLite persistent storage for Moimi Web Chat App rooms, messages, profiles, and runs."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from moimi_agent.gates.schemas import ScenarioRunResult

logger = logging.getLogger(__name__)


class AppDatabase:
    """Thread-safe SQLite store backing persistent chat rooms, schedules, and run history."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    room_key TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    room_name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    short_tag TEXT NOT NULL,
                    trigger_label TEXT NOT NULL,
                    room_status TEXT NOT NULL DEFAULT 'OPEN',
                    is_preset INTEGER NOT NULL DEFAULT 0,
                    participants_json TEXT NOT NULL,
                    user_profile_json TEXT NOT NULL,
                    profile_b_json TEXT,
                    calendar_events_json TEXT NOT NULL,
                    place_catalog_json TEXT NOT NULL,
                    weather_data_json TEXT NOT NULL,
                    past_reviews_json TEXT NOT NULL,
                    preset_events_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    room_key TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    text TEXT NOT NULL,
                    is_notice INTEGER NOT NULL DEFAULT 0,
                    sort_order INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_history (
                    run_id TEXT PRIMARY KEY,
                    room_key TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_room ON messages(room_key, sort_order);
                CREATE INDEX IF NOT EXISTS idx_runs_room ON run_history(room_key, created_at);
                """
            )
            self._conn.commit()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().astimezone().isoformat()

    def seed_presets(
        self,
        scenarios_dir: Path,
        room_metadata: dict[str, dict[str, str]],
    ) -> None:
        with self._lock:
            for path in sorted(scenarios_dir.glob("*.json")):
                raw = json.loads(path.read_text(encoding="utf-8"))
                room_key = raw["scenario_id"]
                exists = self._conn.execute(
                    "SELECT 1 FROM rooms WHERE room_key = ?", (room_key,)
                ).fetchone()
                if exists:
                    continue
                self._insert_preset_room(raw, room_metadata)
            self._conn.commit()

    def _insert_preset_room(
        self,
        raw: dict[str, Any],
        room_metadata: dict[str, dict[str, str]],
    ) -> None:
        room_key = raw["scenario_id"]
        meta = room_metadata.get(room_key, {})
        now = self._now_iso()
        self._conn.execute(
            """
            INSERT OR REPLACE INTO rooms (
                room_key, room_id, room_name, title, short_tag, trigger_label,
                room_status, is_preset, participants_json, user_profile_json,
                profile_b_json, calendar_events_json, place_catalog_json,
                weather_data_json, past_reviews_json, preset_events_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                room_key,
                raw["room_id"],
                meta.get("room_name", raw["title"]),
                raw["title"],
                meta.get("short_tag", room_key[:3]),
                meta.get("trigger_label", "이벤트 수신"),
                raw.get("room_state", {}).get("status", "OPEN"),
                1,
                json.dumps(raw.get("known_names", []), ensure_ascii=False),
                json.dumps(raw["user_profile"], ensure_ascii=False),
                json.dumps(raw["profile_b"], ensure_ascii=False) if "profile_b" in raw else None,
                json.dumps(raw.get("calendar_events", []), ensure_ascii=False),
                json.dumps(raw.get("place_catalog", {}), ensure_ascii=False),
                json.dumps(raw.get("weather_data", {}), ensure_ascii=False),
                json.dumps(raw.get("past_reviews", []), ensure_ascii=False),
                json.dumps(raw.get("events", []), ensure_ascii=False),
                now,
            ),
        )
        for idx, msg in enumerate(raw.get("messages", [])):
            self._conn.execute(
                """
                INSERT OR REPLACE INTO messages (id, room_key, sender, timestamp, text, is_notice, sort_order)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    str(msg.get("id") or f"{room_key}_m{idx}"),
                    room_key,
                    str(msg.get("sender", "참여자")),
                    str(msg.get("timestamp", now)),
                    str(msg.get("text", "")),
                    idx,
                ),
            )

    def _row_to_room_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        room_key = row["room_key"]
        msg_rows = self._conn.execute(
            "SELECT id, sender, timestamp, text, is_notice FROM messages WHERE room_key = ? ORDER BY sort_order ASC",
            (room_key,),
        ).fetchall()
        messages = [
            {
                "id": m["id"],
                "sender": m["sender"],
                "timestamp": m["timestamp"],
                "text": m["text"],
                "is_notice": bool(m["is_notice"]),
            }
            for m in msg_rows
        ]
        run_row = self._conn.execute(
            "SELECT result_json FROM run_history WHERE room_key = ? ORDER BY created_at DESC LIMIT 1",
            (room_key,),
        ).fetchone()
        latest_run = json.loads(run_row["result_json"]) if run_row else None

        events = json.loads(row["preset_events_json"])
        profile_b = json.loads(row["profile_b_json"]) if row["profile_b_json"] else None
        return {
            "scenario_id": room_key,
            "room_key": room_key,
            "title": row["title"],
            "room_id": row["room_id"],
            "room_name": row["room_name"],
            "short_tag": row["short_tag"],
            "trigger_label": row["trigger_label"],
            "participants": json.loads(row["participants_json"]),
            "room_status": row["room_status"],
            "room_state": {"status": row["room_status"]},
            "is_preset": bool(row["is_preset"]),
            "user_profile": json.loads(row["user_profile_json"]),
            "has_profile_b": profile_b is not None,
            "profile_b": profile_b,
            "event_count": len(events),
            "messages": messages,
            "events": events,
            "calendar_events": json.loads(row["calendar_events_json"]),
            "latest_run": latest_run,
        }

    def list_rooms(self, presets_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            if presets_only:
                rows = self._conn.execute(
                    "SELECT * FROM rooms WHERE is_preset = 1 ORDER BY room_key ASC"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM rooms ORDER BY is_preset ASC, CASE WHEN is_preset = 0 THEN updated_at END DESC, room_key ASC"
                ).fetchall()
            return [self._row_to_room_dict(r) for r in rows]

    def get_room(self, room_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            return self._row_to_room_dict(row) if row else None

    def get_scenario_dict(self, room_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                return None
            room_dict = self._row_to_room_dict(row)
            out: dict[str, Any] = {
                "scenario_id": room_key,
                "title": row["title"],
                "room_id": row["room_id"],
                "room_state": {"status": row["room_status"]},
                "known_names": room_dict["participants"],
                "user_profile": room_dict["user_profile"],
                "messages": [
                    {k: v for k, v in m.items() if k != "is_notice"}
                    for m in room_dict["messages"]
                ],
                "calendar_events": room_dict["calendar_events"],
                "past_reviews": json.loads(row["past_reviews_json"]),
                "weather_data": json.loads(row["weather_data_json"]),
                "place_catalog": json.loads(row["place_catalog_json"]),
                "events": room_dict["events"],
            }
            if room_dict["profile_b"] is not None:
                out["profile_b"] = room_dict["profile_b"]
            return out

    def create_custom_room(
        self,
        room_name: str,
        participants: list[str],
        meeting_title: str,
        meeting_date: str,
        start_time: str,
        end_time: str,
        location: str,
        kakao_api_key: str = "",
    ) -> dict[str, Any]:
        clean_name = room_name.strip() or "새 모임방"
        clean_loc = location.strip() or "강남"
        clean_title = meeting_title.strip() or f"{clean_name} 모임"
        clean_participants = [p.strip() for p in participants if p.strip()] or ["김정현", "친구"]
        owner_name = clean_participants[0]
        room_key = f"custom_{uuid.uuid4().hex[:8]}"
        room_id = f"room_{room_key}"
        now = self._now_iso()

        place_catalog = self._build_initial_place_catalog(clean_loc, kakao_api_key=kakao_api_key)
        user_profile = {
            "user_id": f"user_{owner_name}",
            "name": owner_name,
            "goal": f"{clean_name} 일정 충돌 예방 및 맞춤 장소 조율",
            "preferences": ["좋아요: 역세권 실내", "싫어요: 웨이팅 긴 곳"],
            "max_travel_minutes": 30,
            "transport_mode": "transit",
            "fixed_schedules": [],
        }
        calendar_events = [
            {
                "event_id": f"cal_{room_key}",
                "title": clean_title,
                "date": meeting_date,
                "start_time": start_time,
                "end_time": end_time,
                "location": clean_loc,
                "status": "TENTATIVE",
            }
        ]
        weather_data = {
            meeting_date: {
                "source_id": f"weather:{meeting_date}",
                "city": "서울",
                "date": meeting_date,
                "summary": "맑음, 강수확률 10%",
                "rain_prob": 10,
                "condition": "맑음",
            }
        }
        welcome_text = f"{meeting_date} {start_time}에 {clean_loc}에서 '{clean_title}' 어때요?"
        preset_events = [
            {
                "event_id": f"ev_{room_key}_rain",
                "source": "weather",
                "room_id": room_id,
                "user_id": user_profile["user_id"],
                "timestamp": now,
                "revision": 1,
                "entity_key": f"weather:{room_id}:{meeting_date}",
                "topic_fingerprint": f"{room_id}:rain:{meeting_date}",
                "sender": "system",
                "text": f"{meeting_date} {start_time} {clean_loc} 강수확률 80% 호우 예보 — 실내 대안 확인 필요",
                "metadata": {"city": "서울", "date": meeting_date, "rain_prob": 80, "condition": "호우"},
            }
        ]

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO rooms (
                    room_key, room_id, room_name, title, short_tag, trigger_label,
                    room_status, is_preset, participants_json, user_profile_json,
                    profile_b_json, calendar_events_json, place_catalog_json,
                    weather_data_json, past_reviews_json, preset_events_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'OPEN', 0, ?, ?, NULL, ?, ?, ?, '[]', ?, ?)
                """,
                (
                    room_key,
                    room_id,
                    clean_name,
                    clean_title,
                    "MY",
                    "호우 예보 테스트",
                    json.dumps(clean_participants, ensure_ascii=False),
                    json.dumps(user_profile, ensure_ascii=False),
                    json.dumps(calendar_events, ensure_ascii=False),
                    json.dumps(place_catalog, ensure_ascii=False),
                    json.dumps(weather_data, ensure_ascii=False),
                    json.dumps(preset_events, ensure_ascii=False),
                    now,
                ),
            )
            self._conn.execute(
                """
                INSERT INTO messages (id, room_key, sender, timestamp, text, is_notice, sort_order)
                VALUES (?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    f"m_{room_key}_init",
                    room_key,
                    clean_participants[-1] if len(clean_participants) > 1 else owner_name,
                    now,
                    welcome_text,
                ),
            )
            self._conn.commit()
            room = self.get_room(room_key)
            assert room is not None
            return room

    @staticmethod
    def _build_initial_place_catalog(location: str, kakao_api_key: str = "") -> dict[str, dict[str, Any]]:
        area = location.split()[0] if location.strip() else "강남"
        catalog: dict[str, dict[str, Any]] = {}
        if kakao_api_key.strip():
            try:
                resp = httpx.get(
                    "https://dapi.kakao.com/v2/local/search/keyword.json",
                    params={"query": f"{area} 조용한 식당 카페", "size": 3},
                    headers={"Authorization": f"KakaoAK {kakao_api_key.strip()}"},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    for idx, doc in enumerate(resp.json().get("documents", [])):
                        name = str(doc.get("place_name", "")).strip()
                        if not name:
                            continue
                        addr = str(doc.get("road_address_name") or doc.get("address_name") or area)
                        catalog[name] = {
                            "category": str(doc.get("category_name", "음식점/카페")),
                            "status": "OPEN",
                            "travel_minutes": 10 + idx * 4,
                            "parking_available": True,
                            "atmosphere": "실내 쾌적·역세권",
                            "reason": f"카카오 로컬 검색 영업 확인(OPEN) — {addr}",
                            "address": addr,
                        }
            except Exception as exc:
                logger.warning("Custom room Kakao lookup failed: %s", exc)

        if not catalog:
            catalog = {
                f"{area} 역세권 실내 다이닝 라운지": {
                    "category": "역세권 실내 다이닝",
                    "status": "OPEN",
                    "travel_minutes": 8,
                    "parking_available": True,
                    "atmosphere": "조용하고 쾌적한 역세권 실내 공간",
                    "reason": f"{area} 지하철 출구 직결 실내 공간으로 우천·일정 변경 시 편합니다.",
                    "address": f"서울 {area} 중심가",
                },
                f"{area} 센트럴 주차 지원 키친": {
                    "category": "실내 레스토랑",
                    "status": "OPEN",
                    "travel_minutes": 14,
                    "parking_available": True,
                    "atmosphere": "실내 쾌적·지하 주차 지원",
                    "reason": f"{area} 인근 전용 주차가 가능한 실내 다이닝",
                    "address": f"서울 {area} 타워 지하 1층",
                },
            }
        return catalog

    def delete_custom_room(self, room_key: str) -> LiteralResult:
        with self._lock:
            row = self._conn.execute(
                "SELECT is_preset FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                return "not_found"
            if int(row["is_preset"]) == 1:
                return "forbidden_preset"
            self._conn.execute("DELETE FROM messages WHERE room_key = ?", (room_key,))
            self._conn.execute("DELETE FROM run_history WHERE room_key = ?", (room_key,))
            self._conn.execute("DELETE FROM rooms WHERE room_key = ?", (room_key,))
            self._conn.commit()
            return "deleted"

    def append_message(
        self,
        room_key: str,
        msg_id: str,
        sender: str,
        timestamp: str,
        text: str,
        is_notice: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) AS max_ord FROM messages WHERE room_key = ?",
                (room_key,),
            ).fetchone()
            next_ord = int(row["max_ord"]) + 1 if row else 0
            self._conn.execute(
                """
                INSERT OR REPLACE INTO messages (id, room_key, sender, timestamp, text, is_notice, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, room_key, sender, timestamp, text, 1 if is_notice else 0, next_ord),
            )
            self._conn.execute(
                "UPDATE rooms SET updated_at = ? WHERE room_key = ?",
                (self._now_iso(), room_key),
            )
            self._conn.commit()
            return {
                "id": msg_id,
                "sender": sender,
                "timestamp": timestamp,
                "text": text,
                "is_notice": is_notice,
            }

    def update_profile(
        self,
        room_key: str,
        preferences: list[str] | None = None,
        max_travel_minutes: int | None = None,
        transport_mode: str | None = None,
        fixed_schedules: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT user_profile_json FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Room not found: {room_key}")
            profile = json.loads(row["user_profile_json"])
            if preferences is not None:
                profile["preferences"] = list(preferences)
            if max_travel_minutes is not None:
                profile["max_travel_minutes"] = int(max_travel_minutes)
            if transport_mode is not None:
                profile["transport_mode"] = transport_mode
            if fixed_schedules is not None:
                profile["fixed_schedules"] = list(fixed_schedules)
            self._conn.execute(
                "UPDATE rooms SET user_profile_json = ?, updated_at = ? WHERE room_key = ?",
                (json.dumps(profile, ensure_ascii=False), self._now_iso(), room_key),
            )
            self._conn.commit()
            return profile

    def add_fixed_schedule(self, room_key: str, item: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT user_profile_json FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Room not found: {room_key}")
            profile = json.loads(row["user_profile_json"])
            schedules = list(profile.get("fixed_schedules", []))
            new_item = {
                "event_id": item.get("event_id") or f"fixed_{uuid.uuid4().hex[:6]}",
                "title": item["title"],
                "date": item["date"],
                "start_time": item["start_time"],
                "end_time": item["end_time"],
                "location": item.get("location") or "서울",
            }
            schedules.append(new_item)
            return self.update_profile(room_key, fixed_schedules=schedules)

    def delete_fixed_schedule(self, room_key: str, event_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT user_profile_json FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Room not found: {room_key}")
            profile = json.loads(row["user_profile_json"])
            schedules = [
                fs for fs in profile.get("fixed_schedules", []) if fs.get("event_id") != event_id
            ]
            return self.update_profile(room_key, fixed_schedules=schedules)

    def update_calendar_and_status(
        self,
        room_key: str,
        calendar_events: list[dict[str, Any]],
        room_status: str | None = None,
    ) -> None:
        with self._lock:
            if room_status is not None:
                self._conn.execute(
                    "UPDATE rooms SET calendar_events_json = ?, room_status = ?, updated_at = ? WHERE room_key = ?",
                    (json.dumps(calendar_events, ensure_ascii=False), room_status, self._now_iso(), room_key),
                )
            else:
                self._conn.execute(
                    "UPDATE rooms SET calendar_events_json = ?, updated_at = ? WHERE room_key = ?",
                    (json.dumps(calendar_events, ensure_ascii=False), self._now_iso(), room_key),
                )
            self._conn.commit()

    def save_run_result(self, room_key: str, result: ScenarioRunResult) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO run_history (run_id, room_key, result_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (result.run_id, room_key, result.model_dump_json(), self._now_iso()),
            )
            self._conn.commit()

    def update_weather_data(self, room_key: str, date: str, record: dict[str, Any]) -> None:
        with self._lock:
            row = self._conn.execute(
                "SELECT weather_data_json FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                return
            wdata = json.loads(row["weather_data_json"])
            wdata[date] = record
            self._conn.execute(
                "UPDATE rooms SET weather_data_json = ?, updated_at = ? WHERE room_key = ?",
                (json.dumps(wdata, ensure_ascii=False), self._now_iso(), room_key),
            )
            self._conn.commit()

    def reset_room(
        self,
        room_key: str,
        scenarios_dir: Path,
        room_metadata: dict[str, dict[str, str]],
    ) -> tuple[dict[str, Any], str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT room_id, is_preset FROM rooms WHERE room_key = ?", (room_key,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Room not found: {room_key}")
            room_id = str(row["room_id"])
            is_preset = int(row["is_preset"]) == 1
            self._conn.execute("DELETE FROM run_history WHERE room_key = ?", (room_key,))
            if is_preset:
                self._conn.execute("DELETE FROM messages WHERE room_key = ?", (room_key,))
                preset_path = scenarios_dir / f"{room_key}.json"
                raw = json.loads(preset_path.read_text(encoding="utf-8"))
                self._insert_preset_room(raw, room_metadata)
            else:
                # Keep custom room and its first welcome message (sort_order == 0)
                self._conn.execute(
                    "DELETE FROM messages WHERE room_key = ? AND sort_order > 0",
                    (room_key,),
                )
                self._conn.execute(
                    "UPDATE rooms SET room_status = 'OPEN', updated_at = ? WHERE room_key = ?",
                    (self._now_iso(), room_key),
                )
            self._conn.commit()
            room = self.get_room(room_key)
            assert room is not None
            return room, room_id

    def close(self) -> None:
        with self._lock:
            self._conn.close()


LiteralResult = str
