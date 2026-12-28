import type { Metadata } from 'next';
import Link from 'next/link';
import { Icon, Pill } from '@/components/icons';
import Replay from '@/components/Replay';
import { Bar, Card, Head, Legend, Mini } from '@/components/ui';
import { cases, count, dots, first, kinds, outOf, run, runs, waiting } from '@/lib/data';
import { texts } from '@/lib/copy';

export const metadata: Metadata = { title: 'Overview' };

const PAGES: Record<string, string> = { red: '/dashboard/pull-request', now: '/dashboard/pull-request' };
const OVER = [['original', 'Original'], ['again', 'Original again'], ['red', 'First push'], ['now', 'Second push']];
const TOKENS = [['original', 'Original'], ['red', 'First push'], ['now', 'Second push']];

export default function Overview() {
  const now = run('now'), n = count(now);
  return (
    <>
      <Head title="Overview" text="Latest results for the demo shop agent."><Link className="b p" href="/dashboard/pull-request">Review pull request</Link></Head>
      <div className="g">
        <Replay cases={dots(now)} text={texts.replay}><Legend of={kinds(now)} /></Replay>
        <div className="st">
          <div><span>Blocking</span><b className="block">{n.block}</b><small>Failed 3 of 3 runs</small></div>
          <div><span>To review</span><b>{n.review + n.short}</b><small>Failed at least once</small></div>
          <div><span>Known issues</span><b>{n.known}</b><small>Already in the old version</small></div>
          <div><span>Passed</span><b>{n.pass}</b><small>Out of {cases.length} cases</small></div>
        </div>
        <Card title="Runs" pad={false}>
          {[...runs].reverse().map(r => {
            const tone = r.verdict === 'part' ? 'known' : r.verdict;
            return (
              <Link key={r.id} className="r" href={PAGES[r.id] ?? '/dashboard/self-test'}>
                <span className={tone}><Icon name={r.verdict === 'part' ? 'short' : r.verdict} /></span>
                <span><b>{r.name}</b><small>{r.sub}</small></span>
                <span className="e"><Mini of={r} /><span className="opt">{count(r).pass} of {outOf(r)} passed</span><Pill verdict={r.verdict} /></span>
              </Link>
            );
          })}
          {waiting.map(w => (
            <div key={w.id} className="r">
              <span className="known"><Icon name="wait" /></span>
              <span><b>{w.name}</b><small>{w.sub}. Expected: {w.expect.toLowerCase()}</small></span>
              <span className="e"><Pill verdict="wait" /></span>
            </div>
          ))}
        </Card>
        <div className="g2">
          <Card title="Cases over the token limit" text={`First run of ${cases.length} cases, before the practice-customer fix`}>
            {OVER.map(([id, name]) => <Bar key={id} name={name} value={first(id).over} max={6} shown={String(first(id).over)} tone="k-block" />)}
          </Card>
          <Card title="Tokens per chat" text="Shorter wording made chats longer">
            {TOKENS.map(([id, name]) => <Bar key={id} name={name} value={first(id).tokens} max={40000} shown={first(id).tokens.toLocaleString('en-US')} />)}
          </Card>
        </div>
      </div>
    </>
  );
}
