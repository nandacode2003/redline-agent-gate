import type { Metadata } from 'next';
import { Pill } from '@/components/icons';
import { Card, Head, Legend, Square } from '@/components/ui';
import { testResult, texts, word } from '@/lib/copy';
import { cases, finalTests, kinds, run, snapshot } from '@/lib/data';

export const metadata: Metadata = { title: 'Self-test' };

export default function SelfTest() {
  const self = run('self'), slip = self.cases['052'];
  // the badge speaks for the newest self-test; the squares are the earlier one
  const latest = finalTests.find(t => t.id === 'again')?.result?.verdict;
  return (
    <>
      <Head title="Self-test" text="The original prompt checked against itself. Nothing changed, so nothing should block."><Pill verdict={latest ?? self.verdict} label={latest === 'block' ? 'Blocked: false alarm' : undefined} /></Head>
      <div className="g">
        <Card title="Earlier self-test, re-graded with the new rule" text={`Case 052 slipped once in ${word(slip.runs)} tries. That is normal variation, so it goes to review.`}>
          <div className="sq">{cases.map(c => <Square key={c.id} of={self} id={c.id} label={`Case ${c.id}`} />)}</div>
          <div style={{ marginTop: 14 }}><Legend of={kinds(self)} /></div>
        </Card>
        <div className="g2">
          <Card title="What it found">
            <h3>A bug in our practice customer</h3><p className="mut">It did not recognise “Would you like to confirm…?” as a question. Fixed, and now a unit test.</p>
            <h3 style={{ marginTop: 14 }}>A rule that was too strict</h3><p className="mut">One slip used to block. The unchanged prompt slips on about {snapshot.self_test_alarms} of {cases.length} cases, so almost any change could have gone red.</p>
          </Card>
          <Card title={texts.proveTitle}>
            {finalTests.map(t => <div key={t.id}><h3>{t.name}</h3><p className="mut" style={{ marginBottom: 14 }}>{t.sub}. Expected result: {t.expect.toLowerCase()}. {testResult(t.result)}</p></div>)}
            <p className="mut">{texts.proveNote}</p>
          </Card>
        </div>
        <Card title="Known limits">
          <ul style={{ margin: 0, paddingLeft: 20, display: 'grid', gap: 6 }}>
            <li>Tested on one demo shop with one AI model.</li>
            <li>A case that passes its first run is not repeated, so rare slips can be missed.</li>
            <li>Someone with write access could edit the workflow file inside their own pull request.</li>
            {[...texts.surprises, ...texts.testNotes].map(t => <li key={t}>{t}</li>)}
          </ul>
        </Card>
      </div>
    </>
  );
}
