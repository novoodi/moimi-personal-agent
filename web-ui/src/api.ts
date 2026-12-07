import type {
  AbTestResult,
  HitlDecision,
  ProfileVariant,
  ScenarioItem,
  ScenarioRunResult,
  TransportMode,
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

export async function runAbTest(): Promise<AbTestResult> {
  const resp = await fetch('/api/ab-test', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({}),
  });
  return parseJson<AbTestResult>(resp);
}
