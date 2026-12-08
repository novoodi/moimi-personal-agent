export type TransportMode = 'transit' | 'car' | 'walk';

export type ProfileVariant = 'default' | 'profile_b';

export type HitlDecision = 'approve' | 'edit' | 'reject';

export type FinalStatus =
  | 'SILENT'
  | 'DIGEST_READY'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'EDITED'
  | 'REJECTED'
  | 'FAILED';

export type GateStatus =
  | 'PASS'
  | 'SILENT'
  | 'ESCALATE'
  | 'RETRY'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'EDITED';

export interface FixedSchedule {
  event_id: string;
  title: string;
  date: string;
  start_time: string;
  end_time: string;
  location: string;
}

export interface UserProfile {
  user_id: string;
  name: string;
  goal: string;
  preferences: string[];
  max_travel_minutes: number;
  transport_mode: TransportMode;
  fixed_schedules?: FixedSchedule[];
}

export interface ScenarioMessage {
  id: string;
  sender: string;
  timestamp: string;
  text: string;
  is_notice?: boolean;
}

export interface ScenarioEvent {
  event_id: string;
  source: 'chat' | 'calendar' | 'weather' | 'place' | 'tick' | string;
  room_id: string;
  user_id: string;
  timestamp: string;
  revision?: number;
  entity_key?: string;
  topic_fingerprint?: string;
  sender?: string;
  text: string;
  is_backfill?: boolean;
  metadata?: Record<string, unknown>;
}

export interface CalendarEventItem {
  event_id: string;
  title: string;
  date: string;
  start_time: string;
  end_time: string;
  location: string;
  status: string;
}

export interface AuthUser {
  user_id: string;
  email: string;
  display_name: string;
  auth_provider: string;
  preferences?: string[];
  max_travel_minutes?: number;
  transport_mode?: TransportMode;
  fixed_schedules?: FixedSchedule[];
}

export interface AuthState {
  authenticated: boolean;
  user: AuthUser | null;
  oauth: {
    google_enabled: boolean;
    kakao_enabled: boolean;
  };
}

export interface ScenarioItem {
  scenario_id: string;
  room_key?: string;
  title: string;
  room_id: string;
  room_name?: string;
  short_tag?: string;
  trigger_label?: string;
  participants?: string[];
  is_preset?: boolean;
  is_private?: boolean;
  owner_user_id?: string | null;
  invite_token?: string | null;
  room_status: string;
  room_state?: Record<string, unknown>;
  user_profile: UserProfile;
  has_profile_b: boolean;
  profile_b?: UserProfile | null;
  event_count: number;
  messages: ScenarioMessage[];
  events: ScenarioEvent[];
  calendar_events: CalendarEventItem[];
  latest_run?: ScenarioRunResult | null;
}

export interface GateTrace {
  gate_number: number;
  gate_name: string;
  status: GateStatus;
  reason: string;
  llm_called: boolean;
  details?: Record<string, unknown>;
}

export interface ToolCallRecord {
  tool_name: string;
  args?: Record<string, unknown>;
  result_summary: string;
  read_only: boolean;
}

export interface PlaceCandidate {
  name: string;
  category?: string;
  status: 'OPEN' | 'CLOSED' | 'UNKNOWN';
  travel_minutes: number;
  parking_available: boolean;
  atmosphere?: string;
  reason: string;
  address?: string;
}

export interface ScheduleDiff {
  event_id: string;
  before_summary: string;
  after_summary: string;
  new_date: string;
  new_start: string;
  new_end: string;
  new_location: string;
  change_highlights?: string[];
  conflict_resolved?: string;
}

export interface Citation {
  source_id: string;
  source_type: string;
  quote: string;
}

export interface PreparedPackage {
  should_speak: boolean;
  silence_reason?: string | null;
  urgency: 'IMMEDIATE' | 'DIGEST' | 'NONE';
  headline: string;
  schedule_diff?: ScheduleDiff | null;
  recommended_places: PlaceCandidate[];
  notice_draft: string;
  citations: Citation[];
}

export interface HitlActionItem {
  tool_name: string;
  args: Record<string, unknown>;
  allowed_decisions: string[];
}

export interface ScenarioRunResult {
  run_id: string;
  scenario_id: string;
  scenario_title: string;
  llm_mode_used: 'gemini' | 'anthropic' | 'openai' | 'scripted';
  router_model: string;
  deep_agent_model: string;
  llm_call_count: number;
  gates: GateTrace[];
  tool_calls: ToolCallRecord[];
  verification_attempts: number;
  final_status: FinalStatus;
  prepared_package?: PreparedPackage | null;
  pending_hitl_actions: HitlActionItem[];
  external_state_mutated: boolean;
  updated_preferences: string[];
  langsmith_run_url?: string | null;
  error?: string | null;
}

export interface AbTestResult {
  profile_a: ScenarioRunResult;
  profile_b: ScenarioRunResult;
}
