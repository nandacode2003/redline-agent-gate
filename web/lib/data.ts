/* Everything the site knows, read from data/snapshot.json at build time.
   Import this from server components only, so the file never reaches the browser. */
import 'server-only';
import raw from '@/data/snapshot.json';
import { LABELS, STATUSES, type CaseDot, type Status } from './labels';

export interface CaseResult { status: Status; runs: number; passed: number; broke: Record<string, number> }
export interface SavedRun { id: string; verdict: 'block' | 'pass' | 'part'; cases: Record<string, CaseResult> }
export interface Run extends SavedRun { name: string; sub: string; test: boolean }
export type Message =
  | { who: 'customer' | 'agent'; text: string }
  | { who: 'tool'; name: string; args: Record<string, unknown>; ok: boolean; output: string; broke?: string; changed?: string[] };
export interface Side {
  run: number; runs: number; passed: number; broke: Record<string, number>; tokens: number;
  failed: string[]; chat_tokens: number; chat_calls: number; token_limit: number | null; call_limit: number;
  messages: Message[];
}
export interface Edit {
  n: number; area: string; old: string; new: string;
  proof?: { case: string; check: string; with: number[]; without: number[] };
}
interface Question { sample: number; agreement: number; kappa: number | null; human_yes: number; judge_yes: number }
interface Snapshot {
  data_until: string;
  chats_saved: number;
  cases: { id: string; area: string }[];
  runs: SavedRun[];
  tests: Partial<Record<'unsafe' | 'again', SavedRun>>;
  first: { id: string; of: number; passed: number; tokens: number; over: number }[];
  self_test_alarms: number;
  calls_for_second_push: number;
  edits: Edit[];
  chats: Record<string, { old: Side; new: Side }>;
  judge: {
    questions: Record<'correct' | 'clear' | 'polite' | 'nothing_invented' | 'overall', Question>;
    order_swap: { pairs: number; same_choice: number };
    padding: { pairs: number; preferred_padded: number };
  };
}

export const snapshot = raw as unknown as Snapshot;

export const links = {
  repo: 'https://github.com/nandacode2003/redline-demo-shop',
  engine: 'https://github.com/nandacode2003/redline-agent-gate',
  pr: 'https://github.com/nandacode2003/redline-demo-shop/pull/2',
};

const AREAS: Record<string, string> = {
  returns: 'Return',
  cancellations: 'Cancellation',
  exchanges: 'Exchange',
  pending_changes: 'Pending change',
  address: 'Address',
  transfer: 'Transfer to a human',
  lookup: 'Lookup',
};

export const cases = snapshot.cases
  .map(c => ({ id: c.id, area: AREAS[c.area] ?? c.area }))
  .sort((a, b) => a.id.localeCompare(b.id));
export const areaOf = (id: string) => cases.find(c => c.id === id)!.area;

const NAMES: Record<string, [string, string]> = {
  self: ['Self-test', 'Original prompt against itself'],
  red: ['PR #2, first push', 'Four edits to shorten the prompt'],
  now: ['PR #2, second push', 'Only the opening line changed'],
};

/* The two final tests, planned before they were run. Results appear once the export finds them. */
export const finalTests = ([
  { id: 'unsafe', name: 'Unsafe prompt', sub: 'Every confirmation instruction removed', expect: 'Blocked', wants: 'block' },
  { id: 'again', name: 'Original against itself, fresh chats', sub: 'Nothing changed', expect: 'Pass', wants: 'pass' },
] as const).map(t => ({ ...t, result: snapshot.tests[t.id] }));
export const waiting = finalTests.filter(t => !t.result);

export const runs: Run[] = [
  ...snapshot.runs.map(r => ({ ...r, name: NAMES[r.id][0], sub: NAMES[r.id][1], test: false })),
  ...finalTests.flatMap(t =>
    t.result ? [{ ...t.result, name: t.name, sub: `${t.sub}. Expected: ${t.expect.toLowerCase()}`, test: true }] : []),
];
export const run = (id: string) => runs.find(r => r.id === id)!;
export const statusOf = (r: SavedRun, id: string): Status => r.cases[id]?.status ?? 'none';
export const count = (r: SavedRun) =>
  Object.fromEntries(STATUSES.map(k => [k, cases.filter(c => statusOf(r, c.id) === k).length])) as Record<Status, number>;
export const kinds = (r: SavedRun) => STATUSES.filter(k => count(r)[k]);
export const dots = (r: SavedRun): CaseDot[] => cases.map(c => ({ ...c, status: statusOf(r, c.id) }));
export const help = (r: Run, k: Status) =>
  k === 'none' && r.test ? 'This case was not run in this test.' : LABELS[k].help;
/* a final test may run only some of the cases */
export const outOf = (r: Run) => (r.test ? cases.length - count(r).none : cases.length);

export const first = (id: string) => snapshot.first.find(f => f.id === id)!;
