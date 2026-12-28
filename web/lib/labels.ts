export type Status = 'block' | 'review' | 'short' | 'known' | 'pass' | 'none';
export type Verdict = 'block' | 'pass' | 'part' | 'wait';

export const LABELS: Record<Status, { name: string; help: string }> = {
  block: { name: 'Blocked', help: 'New version broke the same check in 3 of 3 runs. Old version: 0 of 3.' },
  review: { name: 'Needs review', help: 'It broke at least once, but not every time. A person should look.' },
  short: { name: 'Runs missing', help: 'It broke, but there are too few saved runs to decide.' },
  known: { name: 'Known issue', help: 'The old version has the same problem, so it does not block.' },
  pass: { name: 'Passed', help: 'No check was broken in the first run.' },
  none: { name: 'No run', help: 'The saved chat was set aside after a bug fix.' },
};
export const STATUSES = Object.keys(LABELS) as Status[];

/* the small pieces of a case that client components need */
export interface CaseDot { id: string; area: string; status: Status }
