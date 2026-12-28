/* Small server-rendered pieces shared by the dashboard pages. */
import Link from 'next/link';
import { areaOf, cases, count, help, kinds, links, run, runs, snapshot, statusOf, type Run } from '@/lib/data';
import { LABELS, type Status } from '@/lib/labels';
import { stories, word } from '@/lib/copy';
import { Icon } from './icons';

export const Head = ({ title, text, children }: { title: React.ReactNode; text: string; children?: React.ReactNode }) => (
  <div className="hd"><div><h1>{title}</h1><p>{text}</p></div>{children}</div>
);
export const Card = ({ title, text, pad = true, children }: { title: string; text?: string; pad?: boolean; children: React.ReactNode }) => (
  <section className="c"><header><h2>{title}</h2>{text && <p>{text}</p>}</header>{pad ? <div className="in">{children}</div> : children}</section>
);
export const Bar = ({ name, value, max, shown, tone = '' }: { name: string; value: number; max: number; shown: string; tone?: string }) => (
  <div className="br"><span>{name}</span><span className="tk"><i className={tone} style={{ width: `${(value / max) * 100}%` }} /></span><b>{shown}</b></div>
);
export const Legend = ({ of }: { of: Status[] }) => (
  <div className="lg">{of.map(k => <span key={k}><i className={`k-${k}`} />{LABELS[k].name}</span>)}</div>
);
export const Mini = ({ of }: { of: Run }) => (
  <span className="mini" aria-hidden="true">{kinds(of).reverse().map(k => <i key={k} className={`k-${k}`} style={{ flex: count(of)[k] }} />)}</span>
);
export const Square = ({ of, id, label }: { of: Run; id: string; label: string }) => {
  const s = statusOf(of, id);
  return <button className={`k-${s}`} data-case={id} aria-label={`${label}: ${LABELS[s].name}`} title={`retail-${id}: ${LABELS[s].name}`} />;
};

const TABS: [string, string, number?][] = [
  ['', 'Checks', cases.length], ['/changes', 'Changes', snapshot.edits.length], ['/runs', 'All runs', runs.length], ['/cost', 'Cost'],
];
export const PullRequest = ({ tab, children }: { tab: string; children: React.ReactNode }) => (
  <>
    <div className="hd">
      <div>
        <h1>Make the prompt more concise <span className="mut" style={{ fontWeight: 400 }}>#2</span></h1>
        <p style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 12px', alignItems: 'center', marginTop: 8 }}>
          <span className="pill open"><Icon name="pr" />Open</span>
          <span><code>concise-prompt</code> into <code>main</code>. The first push broke the prompt on purpose, and the pull request says so.</span>
        </p>
      </div>
      <a className="b" href={links.pr}>View on GitHub</a>
    </div>
    <nav className="tb" aria-label="Pull request">
      {TABS.map(([path, name, n]) => <Link key={name} href={`/dashboard/pull-request${path}`} aria-current={path === tab ? 'page' : undefined}>{name}{n && <span className="n">{n}</span>}</Link>)}
    </nav>
    {children}
  </>
);

const PUSH_TEXT: Record<string, string> = {
  now: 'Only the shorter opening line is left. It makes one case cost more in every run.',
  red: `${word(snapshot.edits.length)[0].toUpperCase()}${word(snapshot.edits.length).slice(1)} edits at once. Case 093 ended with the wrong order and went over its token limit in every run.`,
};
export const Checks = ({ id }: { id: 'now' | 'red' }) => {
  const r = run(id), n = count(r);
  return (
    <section className="c">
      <div className="mb"><span className="o"><Icon name="block" /></span><div>
        <h2>Merging is blocked</h2>
        <p className="mut">{n.block} failing, {n.review + n.short} to review, {n.known} known, {n.pass} passed{n.none ? `, ${n.none} without a run` : ''}. {PUSH_TEXT[id]}</p>
      </div></div>
      {kinds(r).map(k => (
        <details key={k} open={k !== 'pass' && k !== 'none'}>
          <summary>{LABELS[k].name}<span className="n" style={{ margin: 0 }}>{n[k]}</span><span className="mut" style={{ fontWeight: 400 }}>{help(r, k)}</span></summary>
          {cases.filter(c => statusOf(r, c.id) === k).map(c => (
            <button key={c.id} className="r" data-case={c.id}>
              <span className={k}><Icon name={k} /></span>
              <span><b>retail-{c.id}</b><small>{areaOf(c.id)}{stories[c.id] && `: ${stories[c.id].title}`}</small></span>
              <span className="e">Details</span>
            </button>
          ))}
        </details>
      ))}
    </section>
  );
};
