"""FastAPI local console & persistent multi-user WebSocket API for Moimi Proactive Agent."""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

import anyio
import httpx
from fastapi import Body, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from moimi_agent.agent.orchestrator import MoimiProactiveOrchestrator
from moimi_agent.agent.workspace import ScenarioWorkspace
from moimi_agent.config import PROJECT_ROOT, load_settings
from moimi_agent.gates.ledger import LedgerStore
from moimi_agent.gates.schemas import AgentEventInput, ScenarioRunResult, UserProfile
from moimi_agent.harness.weather_client import OpenMeteoWeatherClient
from moimi_agent.web.beta_guard import PublicBetaGuard
from moimi_agent.web.mobile_bridge import MobileBridgeService, MobileObserveRequest
from moimi_agent.web.storage import AppDatabase
from moimi_agent.web.ws_hub import RoomConnectionManager

SCENARIOS_DIR = Path(os.getenv("MOIMI_SCENARIOS_DIR", str(PROJECT_ROOT / "data" / "scenarios")))
STATIC_DIR = Path(__file__).resolve().parent / "static"

_ROOM_METADATA: dict[str, dict[str, str]] = {
    "s01_rain_outdoor_urgent": {
        "room_name": "여의도 한강 피크닉 방",
        "short_tag": "s01",
        "trigger_label": "호우 예보 수신",
    },
    "s02_followup_schedule_conflict": {
        "room_name": "토요일 강남 저녁방",
        "short_tag": "s02",
        "trigger_label": "일정 충돌·발목 부상 톡",
    },
    "s03_chatter_and_injection_silent": {
        "room_name": "자유 수다방",
        "short_tag": "s03",
        "trigger_label": "잡담·중복·인젝션 4건",
    },
    "s04_already_resolved_silent": {
        "room_name": "성수 스터디 모임방",
        "short_tag": "s04",
        "trigger_label": "확정 방 뒤늦은 질문",
    },
    "s05_hitl_reject_and_relearn": {
        "room_name": "연남동 금요 모임방",
        "short_tag": "s05",
        "trigger_label": "식당 임시 휴무 알림",
    },
    "s06_personalization_ab_diff": {
        "room_name": "주말 종로 점심방",
        "short_tag": "s06",
        "trigger_label": "식당 폐업 알림",
    },
}

app = FastAPI(title="Moimi Proactive Personal Agent Web App", version="0.2.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_settings = load_settings()
_orchestrator = MoimiProactiveOrchestrator(_settings)
_mobile_bridge = MobileBridgeService(_orchestrator)

_db_path = Path(os.getenv("MOIMI_DB_PATH", str(PROJECT_ROOT / "data" / "moimi_app.db")))
_db_path.parent.mkdir(parents=True, exist_ok=True)
_db = AppDatabase(_db_path)
_db.seed_presets(SCENARIOS_DIR, _ROOM_METADATA)
_shared_ledger = LedgerStore(_db_path)
_ws_hub = RoomConnectionManager()
_beta_guard = PublicBetaGuard(
    daily_llm_cap=_settings.public_beta_daily_llm_cap,
    ip_rpm=_settings.public_beta_ip_rpm,
)


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

_run_to_room: dict[str, str] = {}
_run_to_variant: dict[str, str] = {}
_oauth_states: dict[str, str] = {}
SESSION_COOKIE = "moimi_session"


def _current_user(request: Request) -> dict[str, Any] | None:
    token = request.cookies.get(SESSION_COOKIE)
    return _db.get_user_by_session(token)


def _require_auth_user(request: Request) -> dict[str, Any]:
    user = _current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="로그인이 필요합니다. (비공개 모임방 생성·초대 합류는 로그인 후 이용 가능합니다.)",
        )
    return user


def _set_session_cookie(response: Response, request: Request, raw_token: str) -> None:
    is_https = (
        request.headers.get("x-forwarded-proto", "").lower() == "https"
        or request.url.scheme == "https"
    )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=30 * 86400,
        path="/",
    )


def _google_oauth_enabled() -> bool:
    return bool(
        _settings.google_oauth_client_id.strip()
        and _settings.google_oauth_client_secret.strip()
    )


def _kakao_oauth_client_id() -> str:
    return _settings.kakao_oauth_client_id.strip() or _settings.kakao_rest_api_key.strip()


def _kakao_oauth_enabled() -> bool:
    return bool(_kakao_oauth_client_id())


def _request_base_url(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    if request.headers.get("x-forwarded-proto", "").lower() == "https" and base.startswith("http://"):
        base = "https://" + base[len("http://"):]
    return base


class RunRequest(BaseModel):
    scenario_id: str
    llm_mode: str | None = None
    profile_variant: Literal["default", "profile_b", "custom"] = "default"
    custom_preferences: list[str] | None = None
    custom_max_travel_minutes: int | None = None
    custom_transport_mode: Literal["transit", "car", "walk"] | None = None
    custom_event_text: str | None = None


class HitlDecisionRequest(BaseModel):
    run_id: str
    decision: Literal["approve", "edit", "reject"]
    note: str = ""
    edited_start: str | None = None
    edited_notice: str | None = None


class WebChatSendRequest(BaseModel):
    scenario_id: str
    sender: str = "김정현"
    text: str
    source: Literal["chat", "weather", "place"] = "chat"
    recent_messages: list[dict[str, str]] = Field(default_factory=list)
    profile_variant: Literal["default", "profile_b", "custom"] = "default"
    custom_preferences: list[str] | None = None
    custom_max_travel_minutes: int | None = None
    custom_transport_mode: Literal["transit", "car", "walk"] | None = None
    llm_mode: str | None = None


class CreateRoomRequest(BaseModel):
    room_name: str
    participants: list[str] = Field(default_factory=lambda: ["김정현", "친구"])
    meeting_title: str = ""
    meeting_date: str
    start_time: str = "18:00"
    end_time: str = "20:00"
    location: str = "강남역"


class UpdateProfileRequest(BaseModel):
    preferences: list[str]
    max_travel_minutes: int = 30
    transport_mode: Literal["transit", "car", "walk"] = "transit"


class FixedScheduleRequest(BaseModel):
    title: str
    date: str
    start_time: str
    end_time: str
    location: str = "서울"


class AbTestRequest(BaseModel):
    llm_mode: str | None = None


class LiveCheckRequest(BaseModel):
    llm_mode: str | None = None


class AuthRegisterRequest(BaseModel):
    email: str
    password: str
    display_name: str = ""


class AuthLoginRequest(BaseModel):
    email: str
    password: str


class JoinRoomRequest(BaseModel):
    invite_token: str


class UpdateAccountRequest(BaseModel):
    display_name: str


def _resolve_profile_override(
    sc: dict[str, Any],
    profile_variant: Literal["default", "profile_b", "custom"],
    custom_preferences: list[str] | None,
    custom_max_travel_minutes: int | None,
    custom_transport_mode: Literal["transit", "car", "walk"] | None,
) -> UserProfile | None:
    if profile_variant == "profile_b" and "profile_b" in sc:
        return UserProfile(**sc["profile_b"])
    base_prof = UserProfile(**sc["user_profile"])
    if custom_preferences is not None or custom_max_travel_minutes or custom_transport_mode:
        return base_prof.model_copy(
            update={
                "preferences": custom_preferences if custom_preferences is not None else base_prof.preferences,
                "max_travel_minutes": custom_max_travel_minutes or base_prof.max_travel_minutes,
                "transport_mode": custom_transport_mode or base_prof.transport_mode,
            }
        )
    return None


def _get_scenario_or_404(room_key: str) -> dict[str, Any]:
    sc = _db.get_scenario_dict(room_key)
    if sc is None:
        raise HTTPException(status_code=404, detail=f"Room/Scenario '{room_key}' not found")
    return sc


def _require_room_access(room_key: str, user: dict[str, Any] | None) -> dict[str, Any]:
    user_id = user["user_id"] if user else None
    exists, allowed = _db.can_access_room(room_key, user_id)
    if not exists:
        raise HTTPException(status_code=404, detail=f"Room/Scenario '{room_key}' not found")
    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="비공개 모임방입니다. 초대 링크로 참여한 멤버만 접근할 수 있습니다.",
        )
    return _get_scenario_or_404(room_key)


async def _broadcast_room_update(room_key: str) -> None:
    room = _db.get_room(room_key)
    if room is not None:
        await _ws_hub.broadcast(
            room_key,
            {
                "type": "room_updated",
                "room_key": room_key,
                "room": room,
            },
        )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "0.2.0",
        "llm_mode": _settings.resolved_llm_mode(),
        "data_source_mode": _settings.data_source_mode,
        "beta_guard": _beta_guard.stats(),
    }


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    user = _current_user(request)
    return {
        "authenticated": user is not None,
        "user": user,
        "oauth": {
            "google_enabled": _google_oauth_enabled(),
            "kakao_enabled": _kakao_oauth_enabled(),
        },
    }


@app.put("/api/auth/me")
def auth_update_me(req: UpdateAccountRequest, request: Request) -> dict[str, Any]:
    user = _require_auth_user(request)
    try:
        updated = _db.update_user_display_name(user["user_id"], req.display_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
    return {"authenticated": True, "user": updated}


@app.post("/api/auth/register")
def auth_register(req: AuthRegisterRequest, request: Request, response: Response) -> dict[str, Any]:
    try:
        user = _db.create_user(
            email=req.email,
            password=req.password,
            display_name=req.display_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = _db.create_session(user["user_id"])
    _set_session_cookie(response, request, token)
    return {"authenticated": True, "user": user}


@app.post("/api/auth/login")
def auth_login(req: AuthLoginRequest, request: Request, response: Response) -> dict[str, Any]:
    user = _db.authenticate_user(email=req.email, password=req.password)
    if user is None:
        raise HTTPException(status_code=401, detail="이메일/아이디 또는 비밀번호가 일치하지 않습니다.")
    token = _db.create_session(user["user_id"])
    _set_session_cookie(response, request, token)
    return {"authenticated": True, "user": user}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response) -> dict[str, str]:
    _db.delete_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"status": "logged_out"}


@app.get("/api/auth/google/login")
def auth_google_login(request: Request, join: str = "") -> RedirectResponse:
    if not _google_oauth_enabled():
        raise HTTPException(status_code=503, detail="Google OAuth가 설정되지 않았습니다.")
    state = secrets.token_urlsafe(16)
    _oauth_states[state] = join
    redirect_uri = f"{_request_base_url(request)}/api/auth/google/callback"
    qs = urlencode(
        {
            "client_id": _settings.google_oauth_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "online",
            "prompt": "select_account",
        }
    )
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{qs}")


@app.get("/api/auth/google/callback")
async def auth_google_callback(request: Request, code: str = "", state: str = "") -> RedirectResponse:
    if not _google_oauth_enabled():
        raise HTTPException(status_code=503, detail="Google OAuth가 설정되지 않았습니다.")
    if not code or state not in _oauth_states:
        raise HTTPException(status_code=400, detail="유효하지 않은 OAuth 요청입니다.")
    join_token = _oauth_states.pop(state, "")

    redirect_uri = f"{_request_base_url(request)}/api/auth/google/callback"

    def _exchange() -> dict[str, Any]:
        tok_resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": _settings.google_oauth_client_id,
                "client_secret": _settings.google_oauth_client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=8.0,
        )
        if tok_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Google 토큰 교환에 실패했습니다.")
        access_token = tok_resp.json().get("access_token", "")
        info_resp = httpx.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=8.0,
        )
        if info_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Google 사용자 정보 조회에 실패했습니다.")
        return info_resp.json()

    info = await anyio.to_thread.run_sync(_exchange)
    email = str(info.get("email") or "").strip()
    name = str(info.get("name") or email.split("@")[0]).strip()
    if not email:
        raise HTTPException(status_code=400, detail="Google 계정 이메일을 가져올 수 없습니다.")

    user = _db.upsert_oauth_user(email=email, display_name=name, provider="google")
    sess_token = _db.create_session(user["user_id"])
    dest = f"/?join={join_token}" if join_token else "/"
    resp = RedirectResponse(dest)
    _set_session_cookie(resp, request, sess_token)
    return resp


@app.get("/api/auth/kakao/login")
def auth_kakao_login(request: Request, join: str = "") -> RedirectResponse:
    if not _kakao_oauth_enabled():
        raise HTTPException(status_code=503, detail="카카오 로그인이 설정되지 않았습니다.")
    state = secrets.token_urlsafe(16)
    _oauth_states[state] = join
    redirect_uri = f"{_request_base_url(request)}/api/auth/kakao/callback"
    qs = urlencode(
        {
            "client_id": _kakao_oauth_client_id(),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
    )
    return RedirectResponse(f"https://kauth.kakao.com/oauth/authorize?{qs}")


@app.get("/api/auth/kakao/callback")
async def auth_kakao_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
) -> RedirectResponse:
    if not _kakao_oauth_enabled():
        raise HTTPException(status_code=503, detail="카카오 로그인이 설정되지 않았습니다.")
    if error:
        if state:
            _oauth_states.pop(state, None)
        return RedirectResponse("/")
    if not code or state not in _oauth_states:
        raise HTTPException(status_code=400, detail="유효하지 않은 카카오 OAuth 요청입니다.")
    join_token = _oauth_states.pop(state, "")

    redirect_uri = f"{_request_base_url(request)}/api/auth/kakao/callback"
    client_id = _kakao_oauth_client_id()
    client_secret = _settings.kakao_oauth_client_secret.strip()

    def _exchange() -> dict[str, Any]:
        token_payload: dict[str, str] = {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code": code,
        }
        if client_secret:
            token_payload["client_secret"] = client_secret
        tok_resp = httpx.post(
            "https://kauth.kakao.com/oauth/token",
            data=token_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
            timeout=8.0,
        )
        if tok_resp.status_code != 200:
            err_suffix = ""
            try:
                err_body = tok_resp.json()
                code_str = err_body.get("error_code") or err_body.get("error") or ""
                desc_str = err_body.get("error_description") or ""
                if code_str or desc_str:
                    err_suffix = f" ({code_str}: {desc_str})".strip()
                    if err_suffix:
                        err_suffix = " " + err_suffix
            except Exception:
                pass
            raise HTTPException(status_code=401, detail=f"카카오 토큰 교환에 실패했습니다.{err_suffix}")
        access_token = tok_resp.json().get("access_token", "")
        info_resp = httpx.get(
            "https://kapi.kakao.com/v2/user/me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=8.0,
        )
        if info_resp.status_code != 200:
            info_suffix = ""
            try:
                info_err = info_resp.json()
                code_str = info_err.get("code") or ""
                msg_str = info_err.get("msg") or ""
                if code_str or msg_str:
                    info_suffix = f" ({code_str}: {msg_str})"
            except Exception:
                pass
            raise HTTPException(status_code=401, detail=f"카카오 사용자 정보 조회에 실패했습니다.{info_suffix}")
        return info_resp.json()

    info = await anyio.to_thread.run_sync(_exchange)
    kakao_id = str(info.get("id") or "").strip()
    if not kakao_id:
        raise HTTPException(status_code=400, detail="카카오 사용자 식별자를 가져올 수 없습니다.")

    account = info.get("kakao_account") if isinstance(info.get("kakao_account"), dict) else {}
    profile = account.get("profile") if isinstance(account.get("profile"), dict) else {}
    properties = info.get("properties") if isinstance(info.get("properties"), dict) else {}
    nickname = str(
        profile.get("nickname") or properties.get("nickname") or f"카카오_{kakao_id[-4:]}"
    ).strip()
    email = str(account.get("email") or "").strip() or f"kakao_{kakao_id}@kakao.local"

    user = _db.upsert_oauth_user(email=email, display_name=nickname, provider="kakao")
    sess_token = _db.create_session(user["user_id"])
    dest = f"/?join={join_token}" if join_token else "/"
    resp = RedirectResponse(dest)
    _set_session_cookie(resp, request, sess_token)
    return resp


@app.get("/api/scenarios")
def list_scenarios() -> list[dict[str, Any]]:
    return _db.list_rooms(presets_only=True)


@app.get("/api/rooms")
def list_rooms(request: Request) -> list[dict[str, Any]]:
    user = _current_user(request)
    return _db.list_rooms(presets_only=False, user_id=user["user_id"] if user else None)


@app.post("/api/rooms")
def create_room(req: CreateRoomRequest, request: Request) -> dict[str, Any]:
    user = _require_auth_user(request)
    return _db.create_custom_room(
        room_name=req.room_name,
        participants=req.participants,
        meeting_title=req.meeting_title,
        meeting_date=req.meeting_date,
        start_time=req.start_time,
        end_time=req.end_time,
        location=req.location,
        kakao_api_key=_settings.kakao_rest_api_key,
        owner_user_id=user["user_id"],
        owner_profile=user,
    )


@app.post("/api/rooms/join")
async def join_room(req: JoinRoomRequest, request: Request) -> dict[str, Any]:
    user = _require_auth_user(request)
    joined = _db.join_room_by_invite(req.invite_token, user)
    if joined is None:
        raise HTTPException(status_code=404, detail="유효하지 않거나 만료된 초대 링크입니다.")
    await _broadcast_room_update(joined["room_key"])
    return joined


@app.delete("/api/rooms/{room_key}")
def delete_room(room_key: str, request: Request) -> dict[str, str]:
    user = _require_auth_user(request)
    res = _db.delete_custom_room(room_key, requester_user_id=user["user_id"])
    if res == "not_found":
        raise HTTPException(status_code=404, detail=f"Room '{room_key}' not found")
    if res == "forbidden_preset":
        raise HTTPException(status_code=400, detail="Preset demo rooms cannot be deleted")
    if res == "forbidden_not_owner":
        raise HTTPException(status_code=403, detail="모임방 방장만 삭제할 수 있습니다.")
    return {"status": "deleted", "room_key": room_key}


@app.put("/api/rooms/{room_key}/profile")
async def update_room_profile(room_key: str, req: UpdateProfileRequest, request: Request) -> dict[str, Any]:
    _require_room_access(room_key, _current_user(request))
    try:
        profile = _db.update_profile(
            room_key,
            preferences=req.preferences,
            max_travel_minutes=req.max_travel_minutes,
            transport_mode=req.transport_mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await _broadcast_room_update(room_key)
    return profile


@app.post("/api/rooms/{room_key}/fixed-schedules")
async def add_room_fixed_schedule(room_key: str, req: FixedScheduleRequest, request: Request) -> dict[str, Any]:
    _require_room_access(room_key, _current_user(request))
    try:
        profile = _db.add_fixed_schedule(room_key, req.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await _broadcast_room_update(room_key)
    return profile


@app.delete("/api/rooms/{room_key}/fixed-schedules/{event_id}")
async def delete_room_fixed_schedule(room_key: str, event_id: str, request: Request) -> dict[str, Any]:
    _require_room_access(room_key, _current_user(request))
    try:
        profile = _db.delete_fixed_schedule(room_key, event_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await _broadcast_room_update(room_key)
    return profile


@app.post("/api/rooms/{room_key}/live-check")
async def live_weather_check(
    room_key: str,
    request: Request,
    req: LiveCheckRequest | None = Body(default=None),
) -> dict[str, Any]:
    _beta_guard.check_ip_rate_limit(_client_ip(request))
    sc = _require_room_access(room_key, _current_user(request))
    cal = sc.get("calendar_events", [])
    target_date = str(cal[0].get("date")) if cal else datetime.now().strftime("%Y-%m-%d")
    target_loc = str(cal[0].get("location") or "서울") if cal else "서울"

    live_record = await anyio.to_thread.run_sync(
        lambda: OpenMeteoWeatherClient.fetch_daily(target_loc, target_date)
    )
    ts = datetime.now().astimezone().isoformat()
    uid = sc["user_profile"]["user_id"]

    if live_record is not None:
        _db.update_weather_data(room_key, target_date, live_record)
        sc.setdefault("weather_data", {})[target_date] = live_record
        rain_prob = int(live_record.get("rain_prob") or 0)
        condition = str(live_record.get("condition") or "")
        is_adverse = rain_prob >= 50 or condition in ("비", "호우", "눈", "뇌우")
        summary_text = str(live_record["summary"])
        ev = AgentEventInput(
            event_id=f"ev_live_weather_{uuid.uuid4().hex[:6]}",
            source="weather" if is_adverse else "tick",
            room_id=sc["room_id"],
            user_id=uid,
            timestamp=ts,
            revision=1,
            entity_key=f"live_weather:{sc['room_id']}:{target_date}:{uuid.uuid4().hex[:6]}",
            topic_fingerprint=f"live_weather:{sc['room_id']}:{target_date}:{rain_prob}",
            sender="system",
            text=summary_text if is_adverse else f"[실시간 기상 정상] {summary_text}",
            metadata={
                "city": live_record["city"],
                "date": target_date,
                "rain_prob": rain_prob,
                "condition": condition,
                **({} if is_adverse else {"digest_only": True}),
            },
        )
    else:
        ev = AgentEventInput(
            event_id=f"ev_live_weather_unknown_{uuid.uuid4().hex[:6]}",
            source="tick",
            room_id=sc["room_id"],
            user_id=uid,
            timestamp=ts,
            revision=1,
            entity_key=f"live_weather_unknown:{sc['room_id']}:{uuid.uuid4().hex[:6]}",
            topic_fingerprint=f"live_weather_unknown:{sc['room_id']}:{target_date}",
            sender="system",
            text=f"{target_date} {target_loc} 실시간 기상 예보 확인 불가(UNKNOWN — 예보 범위 초과 또는 네트워크 오류)",
            metadata={"digest_only": True, "date": target_date},
        )

    sc["events"] = [ev.model_dump()]
    ws = ScenarioWorkspace.from_scenario_dict(sc)
    requested_mode = req.llm_mode if req else None
    mode_override = _beta_guard.apply_daily_cap(requested_mode, _settings.resolved_llm_mode())
    result = await anyio.to_thread.run_sync(
        lambda: _orchestrator.run_workspace(
            ws,
            ledger=_shared_ledger,
            llm_mode_override=mode_override,
            close_ledger_on_finish=False,
        )
    )
    _beta_guard.record_usage(result.llm_mode_used, result.llm_call_count)
    _db.save_run_result(room_key, result)
    _run_to_room[result.run_id] = room_key
    _run_to_variant[result.run_id] = "default"
    await _broadcast_room_update(room_key)
    return {"weather": live_record, "run_result": result.model_dump()}


@app.post("/api/run", response_model=ScenarioRunResult)
async def run_scenario(req: RunRequest, request: Request) -> ScenarioRunResult:
    _beta_guard.check_ip_rate_limit(_client_ip(request))
    sc = _require_room_access(req.scenario_id, _current_user(request))
    if req.custom_event_text and sc.get("events"):
        sc["events"][-1]["text"] = req.custom_event_text

    profile_override = _resolve_profile_override(
        sc,
        profile_variant=req.profile_variant,
        custom_preferences=req.custom_preferences,
        custom_max_travel_minutes=req.custom_max_travel_minutes,
        custom_transport_mode=req.custom_transport_mode,
    )

    mode_override = _beta_guard.apply_daily_cap(req.llm_mode, _settings.resolved_llm_mode())
    result = await anyio.to_thread.run_sync(
        lambda: _orchestrator.run_scenario(
            sc,
            llm_mode_override=mode_override,
            profile_override=profile_override,
        )
    )
    _beta_guard.record_usage(result.llm_mode_used, result.llm_call_count)
    _db.save_run_result(req.scenario_id, result)
    _run_to_room[result.run_id] = req.scenario_id
    _run_to_variant[result.run_id] = req.profile_variant
    await _broadcast_room_update(req.scenario_id)
    return result


@app.post("/api/chat/send", response_model=ScenarioRunResult)
async def web_chat_send(req: WebChatSendRequest, request: Request) -> ScenarioRunResult:
    _beta_guard.check_ip_rate_limit(_client_ip(request))
    user = _current_user(request)
    sc = _require_room_access(req.scenario_id, user)
    existing_ids = {str(m.get("id", "")) for m in sc.get("messages", [])}
    merged_messages = list(sc.get("messages", []))
    for m in req.recent_messages:
        mid = str(m.get("id", ""))
        if mid and mid not in existing_ids:
            merged_messages.append(m)
            existing_ids.add(mid)
    sc["messages"] = merged_messages

    clean_text = req.text.strip()
    effective_sender = (req.sender or "").strip()
    is_private_room = sc.get("scenario_id", "").startswith("custom_")
    if user is not None and is_private_room and (not effective_sender or effective_sender == "김정현"):
        effective_sender = user["display_name"]
    if not effective_sender:
        effective_sender = user["display_name"] if user else "김정현"

    digest = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:10]
    ts = datetime.now().astimezone().isoformat()
    msg_id = f"m_{uuid.uuid4().hex[:10]}"
    user_id = (
        sc["profile_b"]["user_id"]
        if req.profile_variant == "profile_b" and "profile_b" in sc
        else sc["user_profile"]["user_id"]
    )
    new_event = AgentEventInput(
        event_id=f"web_ev_{digest}",
        source=req.source,
        room_id=sc["room_id"],
        user_id=user_id,
        timestamp=ts,
        revision=1,
        entity_key=f"web:{sc['room_id']}:{digest}",
        topic_fingerprint=f"web:{sc['room_id']}:{digest}",
        sender=effective_sender,
        text=clean_text,
        metadata={},
    )
    sc["events"] = [new_event.model_dump()]

    _db.append_message(
        req.scenario_id,
        msg_id=msg_id,
        sender=effective_sender,
        timestamp=ts,
        text=clean_text,
        is_notice=False,
    )

    profile_override = _resolve_profile_override(
        sc,
        profile_variant=req.profile_variant,
        custom_preferences=req.custom_preferences,
        custom_max_travel_minutes=req.custom_max_travel_minutes,
        custom_transport_mode=req.custom_transport_mode,
    )
    ws = ScenarioWorkspace.from_scenario_dict(sc, profile_override=profile_override)
    mode_override = _beta_guard.apply_daily_cap(req.llm_mode, _settings.resolved_llm_mode())
    result = await anyio.to_thread.run_sync(
        lambda: _orchestrator.run_workspace(
            ws,
            ledger=_shared_ledger,
            llm_mode_override=mode_override,
            close_ledger_on_finish=False,
        )
    )
    _beta_guard.record_usage(result.llm_mode_used, result.llm_call_count)
    _db.save_run_result(req.scenario_id, result)
    _run_to_room[result.run_id] = req.scenario_id
    _run_to_variant[result.run_id] = req.profile_variant
    await _broadcast_room_update(req.scenario_id)
    return result


@app.post("/api/chat/reset/{scenario_id}")
async def web_chat_reset(scenario_id: str, request: Request) -> dict[str, Any]:
    _require_room_access(scenario_id, _current_user(request))
    try:
        room, room_id = _db.reset_room(scenario_id, SCENARIOS_DIR, _ROOM_METADATA)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _shared_ledger.clear_room(room_id)
    await _broadcast_room_update(scenario_id)
    return {"status": "reset", "scenario_id": scenario_id, "room": room}


@app.post("/api/hitl", response_model=ScenarioRunResult)
async def submit_hitl(req: HitlDecisionRequest, request: Request) -> ScenarioRunResult:
    room_key = _run_to_room.get(req.run_id)
    if room_key is not None:
        _require_room_access(room_key, _current_user(request))
    try:
        updated = await anyio.to_thread.run_sync(
            lambda: _orchestrator.resume_hitl(
                run_id=req.run_id,
                decision=req.decision,
                note=req.note,
                edited_start=req.edited_start,
                edited_notice=req.edited_notice,
            )
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    room_key = _run_to_room.get(req.run_id)
    variant = _run_to_variant.get(req.run_id, "default")
    if room_key is not None:
        if variant != "profile_b" and updated.updated_preferences:
            _db.update_profile(room_key, preferences=updated.updated_preferences)

        if req.decision in ("approve", "edit") and updated.prepared_package:
            diff = updated.prepared_package.schedule_diff
            room_obj = _db.get_room(room_key)
            if diff and room_obj is not None:
                cals = list(room_obj.get("calendar_events", []))
                if cals:
                    cals[0] = {
                        **cals[0],
                        "date": diff.new_date,
                        "start_time": req.edited_start if (req.decision == "edit" and req.edited_start) else diff.new_start,
                        "end_time": diff.new_end,
                        "location": diff.new_location,
                        "status": "CONFIRMED",
                    }
                    _db.update_calendar_and_status(room_key, cals)

            notice_text = req.edited_notice or updated.prepared_package.notice_draft
            if notice_text:
                _db.append_message(
                    room_key,
                    msg_id=f"notice_{uuid.uuid4().hex[:8]}",
                    sender="모이미 공지",
                    timestamp=datetime.now().astimezone().isoformat(),
                    text=notice_text,
                    is_notice=True,
                )

        _db.save_run_result(room_key, updated)
        await _broadcast_room_update(room_key)

    return updated


@app.post("/api/ab-test")
def run_ab_test(request: Request, req: AbTestRequest | None = Body(default=None)) -> dict[str, Any]:
    _beta_guard.check_ip_rate_limit(_client_ip(request))
    sc = _get_scenario_or_404("s06_personalization_ab_diff")
    requested_mode = req.llm_mode if req else None
    mode = _beta_guard.apply_daily_cap(requested_mode, _settings.resolved_llm_mode())
    res_a = _orchestrator.run_scenario(sc, llm_mode_override=mode)
    _beta_guard.record_usage(res_a.llm_mode_used, res_a.llm_call_count)
    mode_b = _beta_guard.apply_daily_cap(requested_mode, _settings.resolved_llm_mode())
    res_b = _orchestrator.run_scenario(sc, llm_mode_override=mode_b, profile_override=UserProfile(**sc["profile_b"]))
    _beta_guard.record_usage(res_b.llm_mode_used, res_b.llm_call_count)
    return {"profile_a": res_a.model_dump(), "profile_b": res_b.model_dump()}


@app.websocket("/ws/rooms/{room_key}")
async def room_websocket(websocket: WebSocket, room_key: str, user: str = "게스트") -> None:
    session_user = _db.get_user_by_session(websocket.cookies.get(SESSION_COOKIE))
    exists, allowed = _db.can_access_room(
        room_key,
        session_user["user_id"] if session_user else None,
    )
    if not exists or not allowed:
        await websocket.close(code=4403)
        return
    display_user = session_user["display_name"] if session_user else user
    await _ws_hub.connect(room_key, websocket, display_user)
    await _ws_hub.broadcast_presence(room_key)
    try:
        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        _ws_hub.disconnect(room_key, websocket)
        await _ws_hub.broadcast_presence(room_key)


@app.post("/api/mobile/observe", response_model=ScenarioRunResult)
def mobile_observe(req: MobileObserveRequest) -> ScenarioRunResult:
    return _mobile_bridge.observe(req)


@app.post("/api/mobile/hitl", response_model=ScenarioRunResult)
async def mobile_hitl(req: HitlDecisionRequest, request: Request) -> ScenarioRunResult:
    return await submit_hitl(req, request)


@app.post("/api/mobile/reset/{room_id}")
def mobile_reset(room_id: str) -> dict[str, str]:
    _mobile_bridge.reset_room(room_id)
    return {"status": "reset", "room_id": room_id}
