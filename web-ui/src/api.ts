import type {
  AbTestResult,
  AuthState,
  AuthUser,
  HitlDecision,
  ProfileVariant,
  ScenarioItem,
  ScenarioRunResult,
  TransportMode,
  UserProfile,
} from './types';

async function parseJson<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    const detail = await resp.text().catch(() => resp.statusText);
    throw new Error(`API ${resp.status}: ${detail}`);
  }
  return (await resp.json()) as T;
}

export async function fetchScenarios(): Promise<ScenarioItem[]> {
  const resp = await fetch('/api/scenarios');
  return parseJson<ScenarioItem[]>(resp);
}

export async function fetchRooms(): Promise<ScenarioItem[]> {
  const resp = await fetch('/api/rooms');
  return parseJson<ScenarioItem[]>(resp);
}

export interface CreateRoomParams {
  room_name: string;
  participants: string[];
  meeting_title: string;
  meeting_date: string;
  start_time: string;
  end_time: string;
  location: string;
}

export async function createRoom(params: CreateRoomParams): Promise<ScenarioItem> {
  const resp = await fetch('/api/rooms', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<ScenarioItem>(resp);
}

export async function deleteRoom(roomKey: string): Promise<void> {
  const resp = await fetch(`/api/rooms/${encodeURIComponent(roomKey)}`, {
    method: 'DELETE',
  });
  await parseJson<{status: string; room_key: string}>(resp);
}

export async function updateRoomProfile(
  roomKey: string,
  params: {
    preferences: string[];
    max_travel_minutes: number;
    transport_mode: TransportMode;
  },
): Promise<UserProfile> {
  const resp = await fetch(`/api/rooms/${encodeURIComponent(roomKey)}/profile`, {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<UserProfile>(resp);
}

export async function addFixedSchedule(
  roomKey: string,
  params: {
    title: string;
    date: string;
    start_time: string;
    end_time: string;
    location: string;
  },
): Promise<UserProfile> {
  const resp = await fetch(
    `/api/rooms/${encodeURIComponent(roomKey)}/fixed-schedules`,
    {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(params),
    },
  );
  return parseJson<UserProfile>(resp);
}

export async function deleteFixedSchedule(
  roomKey: string,
  eventId: string,
): Promise<UserProfile> {
  const resp = await fetch(
    `/api/rooms/${encodeURIComponent(roomKey)}/fixed-schedules/${encodeURIComponent(eventId)}`,
    {
      method: 'DELETE',
    },
  );
  return parseJson<UserProfile>(resp);
}

export interface RunScenarioParams {
  scenario_id: string;
  profile_variant: ProfileVariant;
  custom_preferences: string[] | null;
  custom_max_travel_minutes: number;
  custom_transport_mode: TransportMode;
  custom_event_text?: string;
}

export async function runScenario(
  params: RunScenarioParams,
): Promise<ScenarioRunResult> {
  const resp = await fetch('/api/run', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<ScenarioRunResult>(resp);
}

export interface SubmitHitlParams {
  run_id: string;
  decision: HitlDecision;
  note: string;
  edited_start?: string | null;
}

export async function submitHitl(
  params: SubmitHitlParams,
): Promise<ScenarioRunResult> {
  const resp = await fetch('/api/hitl', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<ScenarioRunResult>(resp);
}

export interface SendChatParams {
  scenario_id: string;
  sender?: string;
  text: string;
  source?: 'chat' | 'weather' | 'place';
  recent_messages: Array<{id: string; sender: string; timestamp: string; text: string}>;
  profile_variant: ProfileVariant;
  custom_preferences: string[] | null;
  custom_max_travel_minutes: number;
  custom_transport_mode: TransportMode;
}

export async function sendChatMessage(
  params: SendChatParams,
): Promise<ScenarioRunResult> {
  const resp = await fetch('/api/chat/send', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<ScenarioRunResult>(resp);
}

export async function resetChatRoom(scenarioId: string): Promise<void> {
  const resp = await fetch(`/api/chat/reset/${encodeURIComponent(scenarioId)}`, {
    method: 'POST',
  });
  await parseJson<{status: string; scenario_id: string}>(resp);
}

export async function runAbTest(): Promise<AbTestResult> {
  const resp = await fetch('/api/ab-test', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({}),
  });
  return parseJson<AbTestResult>(resp);
}

export async function runLiveWeatherCheck(roomKey: string): Promise<{
  weather: Record<string, unknown> | null;
  run_result: ScenarioRunResult;
}> {
  const resp = await fetch(
    `/api/rooms/${encodeURIComponent(roomKey)}/live-check`,
    {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({}),
    },
  );
  return parseJson<{
    weather: Record<string, unknown> | null;
    run_result: ScenarioRunResult;
  }>(resp);
}

export async function fetchAuthMe(): Promise<AuthState> {
  const resp = await fetch('/api/auth/me');
  return parseJson<AuthState>(resp);
}

export async function updateAccountProfile(params: {
  display_name: string;
}): Promise<{authenticated: boolean; user: AuthUser}> {
  const resp = await fetch('/api/auth/me', {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<{authenticated: boolean; user: AuthUser}>(resp);
}

export async function registerAccount(params: {
  email: string;
  password: string;
  display_name: string;
}): Promise<{authenticated: boolean; user: AuthUser}> {
  const resp = await fetch('/api/auth/register', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<{authenticated: boolean; user: AuthUser}>(resp);
}

export async function loginAccount(params: {
  email: string;
  password: string;
}): Promise<{authenticated: boolean; user: AuthUser}> {
  const resp = await fetch('/api/auth/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(params),
  });
  return parseJson<{authenticated: boolean; user: AuthUser}>(resp);
}

export async function logoutAccount(): Promise<void> {
  const resp = await fetch('/api/auth/logout', {method: 'POST'});
  await parseJson<{status: string}>(resp);
}

export async function joinRoomByInvite(
  inviteToken: string,
): Promise<ScenarioItem> {
  const resp = await fetch('/api/rooms/join', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({invite_token: inviteToken}),
  });
  return parseJson<ScenarioItem>(resp);
}
