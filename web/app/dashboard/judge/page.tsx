import type { Metadata } from 'next';
import { Icon } from '@/components/icons';
import { Card, Head } from '@/components/ui';
import { snapshot } from '@/lib/data';

export const metadata: Metadata = { title: 'AI judge' };

const { questions, order_swap: swap, padding } = snapshot.judge;
const ROWS = [
  ['Correct', questions.correct], ['Clear', questions.clear], ['Polite', questions.polite],
  ['Nothing invented', questions.nothing_invented], ['Overall', questions.overall],
] as const;
const percent = (n: number) => `${Math.round(Number((n * 100).toFixed(2)))}%`;

export default function Judge() {
  const n = questions.overall.sample;
  return (
    <>
      <Head title="AI judge" text={`A second AI graded ${n} chats, and so did a person, without seeing each other’s marks. It is not reliable enough to block, so it only warns.`}>
        <span className="pill wait"><Icon name="review" />Warns only</span>
      </Head>
      <div className="g">
        <div className="st t3">
          <div><span>Overall agreement</span><b>{percent(questions.overall.agreement)}</b><small>With a person, {n} chats</small></div>
          <div><span>Same pick after swapping order</span><b className="block">{swap.same_choice} of {swap.pairs}</b><small>Should be close to {swap.pairs}</small></div>
          <div><span>Padded answer preferred</span><b>{padding.preferred_padded} of {padding.pairs}</b><small>Lower is better</small></div>
        </div>
        <Card title="Judge against a person" text="Kappa near zero means agreement no better than chance. Both sides said yes almost every time, which makes it hard to measure." pad={false}>
          <div className="sc" tabIndex={0} role="region" aria-label="Judge against a person"><table className="t">
            <thead><tr><th>Question</th><th className="x">Agreement</th><th className="x">Kappa</th><th className="x">Person: yes</th><th className="x">Judge: yes</th></tr></thead>
            <tbody>{ROWS.map(([name, q]) => (
              <tr key={name}>
                <td><b style={{ fontWeight: 600 }}>{name}</b></td><td className="x">{percent(q.agreement)}</td>
                <td className="x">{q.kappa === null ? 'n/a' : q.kappa.toFixed(2).replace('-', '−')}</td>
                <td className="x">{q.human_yes} of {q.sample}</td><td className="x">{q.judge_yes} of {q.sample}</td>
              </tr>
            ))}</tbody>
          </table></div>
        </Card>
      </div>
    </>
  );
}
