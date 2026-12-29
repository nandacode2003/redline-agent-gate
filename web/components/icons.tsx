import { LABELS, type Status, type Verdict } from '@/lib/labels';

const PATHS = {
  block: '<circle cx="8" cy="8" r="6.5"/><path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4"/>',
  pass: '<circle cx="8" cy="8" r="6.5"/><path d="M5.2 8.3l2 2 3.7-4.2"/>',
  review: '<path d="M8 2.2l6.2 11H1.8z"/><path d="M8 6.6v3M8 11.4v.1"/>',
  short: '<circle cx="8" cy="8" r="6.5" stroke-dasharray="2.6 2.4"/><path d="M8 4.8V8l2 1.4"/>',
  known: '<circle cx="8" cy="8" r="6.5"/><path d="M5 8h6"/>',
  none: '<circle cx="8" cy="8" r="6.5"/>',
  wait: '<circle cx="8" cy="8" r="6.5"/><path d="M8 4.6V8l2.2 1.4"/>',
  home: '<path d="M2.5 7L8 2.5 13.5 7v6.5h-4V10h-3v3.5h-4z"/>',
  pr: '<circle cx="4" cy="3.8" r="1.6"/><circle cx="4" cy="12.2" r="1.6"/><circle cx="12" cy="12.2" r="1.6"/><path d="M4 5.4v5.2M12 10.6V6.5c0-1.6-.9-2.5-2.5-2.5H7.6M9.2 2.2L7.4 4l1.8 1.8"/>',
  chat: '<path d="M2.5 3h11v7.5H7L4 13.2v-2.7H2.5z"/>',
  shield: '<path d="M8 1.8l5.2 2v4c0 3-2.1 5.2-5.2 6.4C4.900 13 2.800 10.800 2.800 7.800v-4z"/><path d="M5.700 7.900l1.700 1.700 3-3.300"/>',
  judge: '<path d="M8 2.200v11.300M4.500 13.500h7M2.500 4.500h11M4 4.500L2.200 9h3.600zM12 4.500L10.200 9h3.600z"/>',
  plug: '<path d="M5.500 2v3.500M10.500 2v3.500M3.500 5.500h9V8a4.500 4.500 0 0 1-9 0zM8 12.500V14.500"/>',
  split: '<rect x="2" y="3" width="5" height="10" rx="1"/><rect x="9" y="3" width="5" height="10" rx="1"/>',
  term: '<path d="M3 4.500L6.500 8 3 11.500M8.500 11.500H13"/>',
  file: '<path d="M4 1.800h5l3 3v9.400H4zM9 1.800v3h3"/>',
};
export type IconName = keyof typeof PATHS;

export const Icon = ({ name }: { name: IconName }) => (
  <svg className="i" viewBox="0 0 16 16" aria-hidden="true" dangerouslySetInnerHTML={{ __html: PATHS[name] }} />
);

/* status: icon plus word, never colour alone */
export const Tag = ({ status, help }: { status: Status; help?: string }) => (
  <span className={`s ${status}`} title={help ?? LABELS[status].help}><Icon name={status} />{LABELS[status].name}</span>
);

const PILLS: Record<Verdict, [string, IconName, string]> = {
  block: ['block', 'block', 'Blocked'],
  pass: ['pass', 'pass', 'Passed'],
  wait: ['wait', 'wait', 'Not run yet'],
  part: ['wait', 'short', 'Incomplete'],
};
export const Pill = ({ verdict, label }: { verdict: Verdict; label?: string }) => {
  const [cls, icon, text] = PILLS[verdict];
  return <span className={`pill ${cls}`}><Icon name={icon} />{label ?? text}</span>;
};
