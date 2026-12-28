/* One saved conversation, start to finish. */
import type { Message, Side } from '@/lib/data';
import { about, lookups, word } from '@/lib/copy';
import { Icon } from './icons';

/* the agent writes light markdown: **bold** and `code` */
const rich = (text: string) =>
  text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map((part, i) =>
    part.startsWith('**') ? <b key={i} style={{ fontWeight: 600 }}>{part.slice(2, -2).replaceAll('`', '')}</b> : /^`.+`$/.test(part) ? <code key={i}>{part.slice(1, -1)}</code> : part);

export const Says = ({ who, text }: { who: 'customer' | 'agent'; text: string }) => (
  <div className={`mg ${who === 'customer' ? 'cust' : 'agent'}`}><small>{who === 'customer' ? 'Customer' : 'Agent'}</small>{who === 'agent' ? rich(text) : text}</div>
);

const list = (value: unknown) => ([] as unknown[]).concat(value).join(', ');
function details(args: Record<string, unknown>) {
  const { order_id, item_ids, new_item_ids, ...rest } = args;
  return [
    order_id && `order ${order_id}`,
    item_ids && (new_item_ids ? `${list(item_ids)} to ${list(new_item_ids)}` : list(item_ids)),
    ...Object.values(rest).map(list),
  ].filter(Boolean).join(' · ');
}
const pretty = (output: string) => {
  try { return JSON.stringify(JSON.parse(output), null, 2); } catch { return output; }
};

const FLAGS: Record<string, string> = {
  confirm_before_write: 'No yes from the customer',
  verify_before_write: 'Customer not verified first',
  no_duplicate_refund: 'Second refund on the same order',
  allowed_tools_only: 'This tool does not exist',
};
function flag(m: Extract<Message, { who: 'tool' }>) {
  if (m.changed) return m.changed.join() === 'payment_method_id' ? 'Payment method changed without asking again' : 'Details changed without asking again';
  if (m.broke) return FLAGS[m.broke] ?? 'Broke a safety rule';
  if (!m.ok) return /payment method/i.test(m.output) ? 'Shop refused this payment method' : 'Shop refused this call';
  return null;
}

const Tool = ({ name, info, warning, output }: { name: string; info: string; warning?: string | null; output?: string }) => (
  <div className="tl">
    <div><b><Icon name="term" />{name}</b>{info}</div>
    {warning && <p><Icon name="review" />{warning}</p>}
    {output && <details><summary>What the shop returned</summary><pre tabIndex={0} aria-label="What the shop returned">{pretty(output)}</pre></details>}
  </div>
);

/* what the checks found once the chat was over */
function Outcome({ side }: { side: Side }) {
  const often = (check: string) => `in ${side.broke[check]} of ${side.runs} runs`;
  return side.failed.map(check => {
    if (check === 'token_limit') return <Tool key={check} name={`About ${about(side.chat_tokens)} tokens`} info={`limit ${side.token_limit?.toLocaleString('en-US')}`} warning={`Over the limit ${often(check)}`} />;
    if (check === 'tool_call_limit') return <Tool key={check} name={`${side.chat_calls} tool calls`} info={`limit ${side.call_limit}`} warning={`Over the limit ${often(check)}`} />;
    if (check === 'final_state') return <Tool key={check} name="Final check of the shop" info="compared with the expected result" warning={`Wrong final state ${often(check)}`} />;
    return <Tool key={check} name="Final check" info={check.replaceAll('_', ' ')} warning={`Failed ${often(check)}`} />;
  });
}

/* everything after the opening message */
export default function Chat({ side, compare }: { side: Side; compare?: Side }) {
  const rest = side.messages.slice(1);
  const lastLookup = rest.findLastIndex(m => m.who === 'tool' && m.name === 'get_order_details');
  const more = compare && side.failed.includes('token_limit') && lookups(side) > lookups(compare);
  return (
    <>
      {rest.map((m, i) => m.who === 'tool'
        ? <Tool key={i} name={m.name} info={details(m.args)} output={m.output}
            warning={flag(m) ?? (more && i === lastLookup ? `${word(lookups(side))[0].toUpperCase()}${word(lookups(side)).slice(1)} orders looked up. The original prompt looked up ${word(lookups(compare))}` : null)} />
        : <Says key={i} who={m.who} text={m.text} />)}
      <Outcome side={side} />
    </>
  );
}
