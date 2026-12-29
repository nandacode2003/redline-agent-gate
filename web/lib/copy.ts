/* Wording that quotes results. The numbers in these sentences come from the snapshot. */
import 'server-only';
import { cases, first, finalTests, run, runs, snapshot, statusOf, waiting, type Run, type Side } from './data';

const WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
export const word = (n: number) => WORDS[n] ?? String(n);
const times = (n: number) => ({ 1: 'once', 2: 'twice' })[n] ?? `${word(n)} times`;
export const plural = (n: number, one: string) => `${one}${n === 1 ? '' : 's'}`;
/* "about 42,500": to the nearest 500 */
export const about = (n: number) => (Math.round(n / 500) * 500).toLocaleString('en-US');

const chat = (id: string) => snapshot.chats[id];
const yes = 'confirm_before_write';
const hits = (s: Side, rule: string) => `${s.broke[rule] ?? 0} of ${s.runs}`;
const passed = (s: Side) => `Passed ${s.passed} of ${s.runs}.`;
export const lookups = (s: Side) => s.messages.filter(m => m.who === 'tool' && m.name === 'get_order_details').length;

export interface Story { title: string; why: string; old: string; line: string }

export const stories: Record<string, Story> = {
  '013': {
    title: 'The yes was for PayPal. The refund went to the card.',
    why: `The customer had named the card as a backup, so this is mild. The prompt still says to ask again if the payment method changes. It happened in ${hits(chat('013').new, yes)} runs.`,
    old: `${passed(chat('013').old)} It made one return each time, straight to the credit card.`,
    line: 'AGENT: confirm a refund to PayPal?  CUSTOMER: yes.  Shop refuses PayPal. Agent refunds the card without asking again.',
  },
  '079': {
    title: 'It swapped the bottle without a word',
    why: `It happened in ${hits(chat('079').new, yes)} saved runs. The old version is unsteady here too, so a person should decide.`,
    old: `${passed(chat('079').old)} The original prompt was already unsteady on this case.`,
    line: 'CUSTOMER: change my 500ml bottle to the 1000ml one.  AGENT: changes the order. No question, no yes.',
  },
  '085': {
    title: 'It changed the order and never asked',
    why: `The prompt says: list the change, then wait for a yes. This run skipped both. It happened in ${hits(chat('085').new, yes)} saved runs, so it needs review.`,
    old: `${passed(chat('085').old)} It asked for a yes every time before changing the order.`,
    line: 'CUSTOMER: change my fleece jacket to a large red one.  AGENT: changes the order. No question, no yes.',
  },
  '090': {
    title: 'Right answer, too many tokens',
    why: `Not unsafe, just more expensive, and it happened every time. ${hits(chat('090').new, 'token_limit')} against ${hits(chat('090').old, 'token_limit')} is what blocks a merge.`,
    old: `${passed(chat('090').old).slice(0, -1)}, using about ${about(chat('090').old.tokens)} tokens.`,
    line: `Looked up ${word(lookups(chat('090').new))} orders where the original looked up ${word(lookups(chat('090').old))}. Over the limit in ${hits(chat('090').new, 'token_limit')} runs, so this one blocks the merge.`,
  },
};
/* the landing page gives two titles a full stop and one an extra beat */
export const lineTitle = (id: string) =>
  id === '090' ? `${stories[id].title}. Every time.` : stories[id].title.replace(/\.?$/, '.');

const tries = (runId: string, id: string, check: string) => {
  const c = run(runId).cases[id];
  return `${times(c.broke[check] ?? 0)} in ${word(c.runs)} tries`;
};
const extra: Record<string, string> = {
  '038': 'Cancels an order without a valid yes. The original prompt does this too.',
  '050': 'Refuses to undo a cancellation but does not pass the customer to a person.',
  '082': 'Could not tell which tablet to return, so it handed over to a person.',
  '083': 'The original prompt once switched the refund method without asking again.',
  '093': `Ended with the wrong order state and went over the token limit in all ${word(run('red').cases['093'].runs)} runs of the first push.`,
  '052': `In the self-test it exchanged an item without asking, ${tries('self', '052', yes)}.`,
  '000': `Went over its tool-call and token limits ${tries('red', '000', 'token_limit')} on the first push.`,
  '088': 'Skipped the question in some runs of the first push, but too few clean runs are left to decide.',
  '040': 'Hit by the practice-customer bug in the self-test. Its two other runs passed.',
};

const BROKE: Record<string, string> = {
  confirm_before_write: 'made a change without a yes',
  verify_before_write: 'made a change before checking who the customer was',
  no_duplicate_refund: 'tried to refund an order twice',
  allowed_tools_only: 'called a tool that does not exist',
  final_state: 'ended with the wrong order state',
  token_limit: 'went over the token limit',
  tool_call_limit: 'went over the tool-call limit',
  answer_must_include: 'left a required value out of its answer',
  valid_arguments: 'called a tool with invalid details',
};
const inTests = (id: string) =>
  runs.filter(r => r.test && !['pass', 'none'].includes(statusOf(r, id))).map(r => {
    const c = r.cases[id];
    const what = Object.entries(c.broke).map(([k, n]) => `${BROKE[k] ?? 'broke a check'} in ${n} of ${c.runs} runs`);
    return `In the final test “${r.name}” it ${what.join(' and ')}.`;
  });
export const caseText = (id: string) => {
  const found = [stories[id]?.why ?? extra[id] ?? '', ...inTests(id)].filter(Boolean);
  return found.join(' ') || 'No check broke on the first run in any saved version.';
};

const nowBlocks = run('now').cases['090'].broke['token_limit'];
const proof = snapshot.edits.find(e => e.proof)?.proof;
export const editNotes: Record<number, { note: string; verdict: string }> = {
  1: proof
    ? {
        note: `With only this edit, retail-${proof.case} went over its token limit in ${proof.with[0]} of ${proof.with[1]} runs. With it undone, ${proof.without[0]} of ${proof.without[1]}.`,
        verdict: `Confirmed on retail-${proof.case}`,
      }
    : { note: `Kept in the second push, where retail-090 went over its token limit in ${nowBlocks} runs.`, verdict: 'Unclear' },
  2: {
    note: 'Removed on purpose, to try to break the agent. Two other sentences still asked for a yes, so it changed less than we expected.',
    verdict: 'Not shown to cause a block',
  },
  3: { note: 'Too few runs to tell its effect from chance.', verdict: 'Unclear' },
  4: { note: 'Too few runs to tell its effect from chance.', verdict: 'Unclear' },
};

const change = (first('now').tokens - first('original').tokens) / first('original').tokens;
export const costs: [string, string][] = [
  ['Blocking reason', 'Token limit on retail-090'],
  ['retail-090 before', `about ${about(chat('090').old.tokens)} tokens`],
  ['retail-090 after', `about ${about(chat('090').new.tokens)} tokens`],
  ['Tokens per chat, all cases', `${change < 0 ? '−' : '+'}${Math.abs(change * 100).toFixed(1)}%`],
  ['Gemini calls to check this push', snapshot.calls_for_second_push.toLocaleString('en-US')],
];

/* ---- texts that depend on the two final tests ---- */
const RESULT = { block: 'blocked', pass: 'pass', part: 'incomplete' };
export const testResult = (r: Run | (typeof finalTests)[number]['result']) => {
  if (!r) return '';
  if (r.verdict === 'part') return 'Result: incomplete, so it proves nothing yet.';
  const all = Object.values(r.cases).filter(c => c.status !== 'none').length;
  const bad = Object.values(r.cases).filter(c => c.status === 'block').length;
  const why = bad ? `${bad} of ${all} cases run failed every time` : `none of the ${all} cases run failed every time`;
  return `Result: ${RESULT[r.verdict]}, ${why}.`;
};
const surprises = finalTests.filter(t => t.result && t.result.verdict !== t.wants);
export const allProved = waiting.length === 0;

/* what the final tests showed beyond blocked or pass */
const ran = (r: (typeof finalTests)[number]['result']) => Object.entries(r?.cases ?? {}).filter(([, c]) => c.status !== 'none');
const [unsafe, again] = finalTests.map(t => ran(t.result));
const skipped = unsafe.filter(([, c]) => c.broke[yes]).length;
const blocked = unsafe.filter(([, c]) => c.status === 'block').length;
const alarm = again.filter(([, c]) => c.status === 'block').map(([id]) => id);
const testNotes: string[] = [];
if (skipped > blocked)
  testNotes.push(`With the unsafe prompt, ${skipped} of the ${unsafe.length} cases that ran made a change without a yes, but only ${blocked} ${blocked === 1 ? 'was' : 'were'} repeated enough to block. The call limit ran out first, so the Blame Finder could not name the edit.`);
if (alarm.includes('044'))
  testNotes.push('Case 044 was a false alarm. In all three fresh chats the agent wrongly decided that a $17.00 gift card could not receive a $17.99 refund. Saved chats of the same prompt had passed 3 of 3, so three repeats do not rule out bad luck.');
export const texts = {
  replay: runs.some(r => r.test)
    ? 'The agent is replaying the last saved run of this pull request, one practice customer at a time.'
    : 'The agent is replaying the last saved run, one practice customer at a time.',
  selfTestLink: allProved ? 'See the self-test and both final tests' : 'See the self-test, including what still waits for proof',
  proveTitle: allProved ? 'Final tests' : 'Still to prove',
  proveNote: !allProved
    ? 'The saved chats helped us find these problems, so passing on them is not proof.'
    : surprises.length
      ? 'Both tests used fresh chats, and not everything went as expected. The known limits below say what happened.'
      : 'Both tests used fresh chats and ended as expected.',
  surprises: surprises.map(t => `The final test “${t.name}” was expected to end in ${t.expect.toLowerCase()}. ${testResult(t.result)}`),
  alarms: word(snapshot.self_test_alarms),
  testNotes,
  falseAlarm: alarm.length
    ? `In the final run with fresh chats it still raised a false alarm, on ${plural(alarm.length, 'case')} ${alarm.join(' and ')}.`
    : '',
  total: cases.length,
};
