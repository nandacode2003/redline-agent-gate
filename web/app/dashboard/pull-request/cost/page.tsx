import type { Metadata } from 'next';
import { Card, PullRequest } from '@/components/ui';
import { costs } from '@/lib/copy';

export const metadata: Metadata = { title: 'Pull request cost' };

export default function Cost() {
  return (
    <PullRequest tab="/cost">
      <div className="g2">
        <Card title="What the second push costs" pad={false}>
          <table className="t"><tbody>{costs.map(([what, value]) => <tr key={what}><td className="mut">{what}</td><td className="x"><b style={{ fontWeight: 600 }}>{value}</b></td></tr>)}</tbody></table>
        </Card>
        <Card title="How to read this">
          <p>Cost never decides the verdict on its own. A case blocks only when it goes over its limit in 3 of 3 runs and the old version never did.</p>
          <p className="mut" style={{ marginTop: 10 }}>If a blocking case moves money without the customer’s yes, the amount is listed here too.</p>
        </Card>
      </div>
    </PullRequest>
  );
}
