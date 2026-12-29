import Link from 'next/link';
import { Fragment } from 'react';
import LandingEffects from '@/components/LandingEffects';
import { LogoText } from '@/components/Logo';
import { cases, first, links, run, snapshot, statusOf } from '@/lib/data';
import { lineTitle, stories, texts } from '@/lib/copy';

const WIDTHS = [3, 6, 2, 8, 4, 1.5, 5, 9, 3, 2];
const now = run('now');
const hot = Object.keys(stories).filter(id => ['block', 'review', 'short'].includes(statusOf(now, id)));
const jumps = [['#problem', 'Problem'], ['#lines', 'Cases'], ['#dial', 'How it works'], ['#numbers', 'Numbers']];

/* one line per practice customer */
const Bars = ({ row }: { row: 0 | 1 }) => (
  <div className="bar" role="group" aria-label={row ? 'Reworded prompt' : 'Original prompt'}>
    {cases.map((c, i) => {
      const w = WIDTHS[(i * 7 + row * 3) % 10];
      const style = { '--w': `clamp(1.5px,${w / 13}vw,${w}px)` } as React.CSSProperties;
      return row && hot.includes(c.id) ? (
        <button key={c.id} className="hot" data-id={c.id} aria-expanded="false" aria-label={`Case ${c.id}: ${lineTitle(c.id)}`} style={style}><i /><span className="say" /></button>
      ) : (
        <button key={c.id} tabIndex={-1} aria-hidden="true" className={(row ? i === 24 : i === 5) ? 'lean' : ''} style={style}><i /></button>
      );
    })}
  </div>
);

const Scene = ({ name, box, label, fill = true }: { name: string; box: string; label: string; fill?: boolean }) => (
  <svg data-scene={name} viewBox={box} preserveAspectRatio={fill ? 'xMidYMid slice' : undefined} role="img" aria-label={label} />
);

const TOKEN_ROWS = [['original', 'Original'], ['again', 'Original again'], ['red', 'PR #2, first push'], ['now', 'PR #2, second push']];

export default function Landing() {
  return (
    <main id="landing">
      <svg id="thread" aria-hidden="true"><path className="ghost" /><path className="live" /></svg>

      <header className="nav">
        <a className="logo" href="#top" aria-label="RedLine home"><LogoText /></a>
        <nav aria-label="Sections">{jumps.map(([href, name]) => <a key={href} href={href} data-jump="">{name}</a>)}</nav>
        <Link className="btn" href="/dashboard">Open the dashboard</Link>
      </header>

      <section className="hero">
        <div className="copy">
          <h1>Draw the line before your AI agent ships</h1>
          <p>Change one sentence in an agent’s prompt and it can start doing the wrong thing, politely. RedLine tests every change on {cases.length} practice customers and blocks the merge when something keeps breaking.</p>
          <div className="row"><Link className="btn big" href="/dashboard/pull-request">See a real blocked change</Link><a className="btn ghost big" href="#problem" data-jump="">Show me the problem</a></div>
        </div>
        <svg className="scene" data-scene="hero" viewBox="-20 0 940 700" role="img" aria-label="Pen sketch: a robot shop agent carrying boxes and money walks towards a door marked production, while a giant red pen draws a line across its path" />
      </section>

      <section className="sec" id="problem" data-side="l">
        <h2>A small edit. A quiet mistake.</h2>
        <p className="lead">Normal software has tests. An agent’s prompt usually has someone reading a few replies and saying “looks fine”.</p>
        <div className="manga">
          <figure><Scene name="tidy" box="0 0 480 360" label="A developer crosses out lines of a prompt on a laptop" /><figcaption>A developer tidies the prompt.</figcaption></figure>
          <figure><Scene name="ask" box="0 0 480 360" label="A customer asks to change a jacket order by phone" /><figcaption>A customer asks for a change.</figcaption></figure>
          <figure><Scene name="slam" box="0 0 480 360" label="The robot agent hits a big red button marked done" /><figcaption>The agent does it. It never asks for a yes.</figcaption></figure>
          <figure className="wide"><Scene name="quiet" box="0 0 980 320" label="At night the developer sleeps while a screen shows ordinary tests all green and the agent keeps working" /><figcaption>And every ordinary test is still green.</figcaption></figure>
        </div>
        <p className="small">Panel three really happened, in a saved practice chat. <Link href="/dashboard/chats/085">Read case 085</Link></p>
      </section>

      <section className="sec" id="lines" data-side="r">
        <h2>Thirty customers. Every line is one of them.</h2>
        <p className="lead">Top row: the original prompt. Bottom row: the same agent with one line reworded. A red line means something new went wrong. Press it to see what the agent did.</p>
        <div className="bars" id="bars"><Bars row={0} /><Bars row={1} /></div>
        <div className="chips" id="barchips">
          <span className="small">Open a case:</span>
          {hot.map(id => <button key={id} className="chip" data-id={id} aria-pressed="false">{id}</button>)}
          {hot.map(id => <Link key={id} className="link" href={`/dashboard/chats/${id}`} data-link={id} hidden={id !== '085'}>Read the full chat</Link>)}
        </div>
      </section>

      <section className="dialwrap" id="dial" data-side="l">
        <div className="dialpin">
          <h2>What happens when you open a pull request</h2>
          <svg id="dialsvg" viewBox="0 0 1200 268" aria-hidden="true" />
          <div className="stage" id="stage" aria-live="polite" />
          <div className="dialnav"><button id="dprev" aria-label="Previous step">←</button><span id="dcount" /><button id="dnext" aria-label="Next step">→</button></div>
        </div>
      </section>

      <section className="sec" id="numbers" data-side="r">
        <h2>What we measured</h2>
        <div className="nums">
          <div><b>{cases.length}</b><span>practice customers for every full check, adapted from the retail tasks in tau-bench</span></div>
          <div><b>{snapshot.chats_saved}</b><span>chats saved, so results can be checked again without paying for new AI calls</span></div>
          <div><b>3 of 3</b><span>times a check must break, against 0 of 3 before, to block a merge</span></div>
        </div>
        <div className="finding">
          <div><h3>Shorter wording cost more, not less</h3><p>First run of all {cases.length} cases. The original prompt never went over its token limit. Both reworded versions did.</p></div>
          <div id="tokbars">
            {TOKEN_ROWS.map(([id, name]) => {
              const f = first(id);
              return (
                <div className="hb" key={id}><span>{name}</span><span className="m">
                  {Array.from({ length: f.over }, (_, i) => <i key={i} />)}
                  <em>{f.over ? `${f.over} of ${f.of} over the limit` : 'None over the limit'}</em>
                </span></div>
              );
            })}
          </div>
        </div>
      </section>

      <section className="sec" id="tested" data-side="l">
        <div className="split">
          <Scene name="alarm" box="0 0 480 440" label="A smoke alarm ringing over a slice of toast" fill={false} />
          <div>
            <h2>We tested the tester</h2>
            <p className="lead">We ran the original prompt against itself. Nothing had changed, and RedLine still raised an alarm on {texts.alarms} cases.</p>
            <ol className="plain">
              <li>One came from a bug in our practice customer. We fixed it.</li>
              <li>The other showed that blocking on a single slip was too strict. Now it takes three out of three.</li>
              <li>Re-graded with the new rule, the same saved chats pass.</li>
              {texts.falseAlarm && <li>{texts.falseAlarm}</li>}
            </ol>
            <p><Link className="link" href="/dashboard/self-test">{texts.selfTestLink}</Link></p>
          </div>
        </div>
      </section>

      <section className="sec" id="use" data-side="r">
        <h2>How a team would use it</h2>
        <div className="steps">
          <div><h3>Add the GitHub Action</h3><p>One workflow file in the repo that holds the agent’s prompt.</p><code>uses: nandacode2003/redline-agent-gate</code></div>
          <div><h3>Write practice customers</h3><p>What they ask, what should happen, and what must never happen. The tools are pretend, so no real order is touched.</p></div>
          <div><h3>Open pull requests as usual</h3><p>Each one gets a comment: passed, needs review or blocked, with the chats behind it.</p></div>
        </div>
        <p className="small">Today RedLine is a working prototype, proven on one demo shop. Connecting another agent takes setup work.</p>
      </section>

      <section className="cta" id="end"><h2>Go and look for the red lines</h2><div className="row"><Link className="btn big" href="/dashboard">Open the dashboard</Link><a className="btn ghost big" href={links.pr}>View the pull request on GitHub</a></div></section>
      <footer><a className="logo" href="#top"><LogoText /></a><span>Built by Spandan Kumar Nanda</span><nav aria-label="Links"><a href={links.engine}>Engine code</a><a href={links.repo}>Demo shop</a><Link href="/dashboard/self-test">Known limits</Link></nav></footer>

      <LandingEffects
        lines={Object.fromEntries(hot.map(id => [id, [lineTitle(id), stories[id].line] as [string, string]]))}
        steps={steps}
      />
    </main>
  );
}

const e1 = snapshot.edits[0];
const p = e1.proof;
const opening = snapshot.chats['090'].new.messages[0];
const said = opening.who === 'tool' ? '' : opening.text;
const review = Object.values(now.cases).filter(c => c.status === 'review').length;
const block = now.cases['090'];

/* name, title, text, and the panel on the right */
const steps: { name: string; title: string; text: string; side: React.ReactNode }[] = [
  { name: 'Pull request', title: 'You change the prompt', text: 'RedLine reads three things from the pull request: the prompt, the tool list and the model settings. It never runs code from it.', side: <><del>- {e1.old}</del><span>+ {e1.new}</span></> },
  { name: 'Drift guard', title: 'Do the prompt and tools still match?', text: 'If the prompt names a tool or a field that no longer exists, the check stops here. This uses no AI calls.', side: <><span>prompt: `cancel_pending_order`</span><span>tools:&nbsp; cancel_pending_order</span><b>Match</b></> },
  { name: `${cases.length} customers`, title: 'Thirty practice customers call in', text: 'Returns, exchanges, cancellations, awkward requests. Each chat gets its own fresh pretend shop, so no real order is touched.', side: <><span>“{said.slice(0, 27)}…</span><span>{said.match(/Is the [^?]*\?/)?.[0]}”</span></> },
  { name: 'Three tries', title: 'One slip is not proof', text: 'AI answers vary, so a failure is tried again. It blocks only if the new version fails 3 of 3 and the old one fails 0 of 3.', side: <><span>old&nbsp; pass&nbsp; pass&nbsp; pass</span><span className="bad">new&nbsp; fail&nbsp; fail&nbsp; fail</span></> },
  { name: 'Blame', title: 'Which edit did it?', text: 'RedLine undoes the edits piece by piece and replays the failing chat until it finds the smallest change that breaks it.', side: p && <><span>edit 1 only: <b className="bad">{p.with[0]} of {p.with[1]} fail</b></span><span>edit 1 undone: <b>{p.without[0]} of {p.without[1]} fail</b></span></> },
  { name: 'Verdict', title: 'The answer lands on the pull request', text: 'Passed, needs review or blocked, with the chats behind it. A blocked change can’t be merged, even by the owner.', side: <Fragment><b className="bad">RedLine: blocked</b><span>retail-090: over the token limit, {block.broke.token_limit} of {block.runs}</span><span>{review} cases need review</span></Fragment> },
];
