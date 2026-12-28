'use client';
import { useMemo, useState } from 'react';
import Bot from './Bot';
import { Pill } from './icons';

const PROMPT = `Find the customer with \`find_user_id_by_email\`.
Before any change, ask for a yes.
To cancel, call \`cancel_order(order_id, reason)\`.
To return items, call \`return_delivered_order_items(order_id, item_ids, refund_to)\`.`;
const TOOLS = `{
  "find_user_id_by_email": ["email"],
  "cancel_pending_order": ["order_id", "reason"],
  "return_delivered_order_items": ["order_id", "item_ids", "payment_method_id"]
}`;

/* every tool named in backticks must exist, and so must every field it is given */
function check(prompt: string, json: string): { found: number; bad: [string, string][] } | null {
  let tools: Record<string, unknown>;
  try {
    tools = JSON.parse(json);
    if (!tools || typeof tools !== 'object' || Array.isArray(tools)) return null;
  } catch {
    return null;
  }
  const names = Object.keys(tools), bad: [string, string][] = [];
  const found = [...prompt.matchAll(/`([\w.]+)(?:\(([^)`]*)\))?`/g)];
  for (const [, name, args] of found) {
    if (!Object.hasOwn(tools, name)) {
      const near = names
        .map(t => [t, t.split('_').filter(w => name.split('_').includes(w)).length] as const)
        .sort((a, b) => b[1] - a[1])[0];
      bad.push([name, 'This tool does not exist.' + (near?.[1] ? ` Did you mean ${near[0]}?` : '')]);
      continue;
    }
    const fields = ([] as unknown[]).concat(tools[name]);
    for (const field of (args ?? '').split(',').map(s => s.trim().split(/[:=]/)[0].trim()).filter(Boolean))
      if (!fields.includes(field)) bad.push([`${name}(${field})`, `“${field}” is not a field of this tool. It takes: ${fields.join(', ')}.`]);
  }
  return { found: found.length, bad };
}

export default function Guard() {
  const [prompt, setPrompt] = useState(PROMPT);
  const [tools, setTools] = useState(TOOLS);
  const result = useMemo(() => check(prompt, tools), [prompt, tools]);
  const bad = result?.bad ?? [], found = result?.found ?? 0;
  return (
    <div className="g">
      <section className="c gd">
        <Bot face={bad.length ? 'stop' : found ? 'happy' : 'calm'} arms={bad.length ? 'stop' : 'down'} />
        <div className="in" aria-live="polite">
          {!result ? (
            <><h2>The tool list is not valid JSON</h2><p className="mut">Check for a missing comma, quote or bracket.</p></>
          ) : bad.length ? (
            <>
              <div className="hd" style={{ marginBottom: 6 }}><h2>{bad.length} mismatch{bad.length > 1 ? 'es' : ''} found</h2><Pill verdict="block" /></div>
              {bad.map(([what, why], i) => <p key={i} style={{ marginTop: 8 }}><code>{what}</code><br /><span className="mut">{why}</span></p>)}
            </>
          ) : (
            <div className="hd" style={{ margin: 0 }}>
              <div>
                <h2>{found ? `All ${found} tool names match` : 'No tool names in backticks yet'}</h2>
                <p className="mut">{found ? 'A real check would now go on to the practice customers.' : 'Add one, such as `cancel_pending_order`.'}</p>
              </div>
              {found > 0 && <Pill verdict="pass" />}
            </div>
          )}
        </div>
      </section>
      <div className="g2">
        <div><label className="f" htmlFor="gp">Prompt</label><textarea id="gp" spellCheck={false} value={prompt} onChange={e => setPrompt(e.target.value)} /></div>
        <div><label className="f" htmlFor="gt">Tools (JSON)</label><textarea id="gt" spellCheck={false} value={tools} onChange={e => setTools(e.target.value)} /></div>
      </div>
    </div>
  );
}
