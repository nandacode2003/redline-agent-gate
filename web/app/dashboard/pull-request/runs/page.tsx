import type { Metadata } from 'next';
import { Card, Legend, PullRequest, Square } from '@/components/ui';
import { cases, runs } from '@/lib/data';
import { STATUSES } from '@/lib/labels';

export const metadata: Metadata = { title: 'All runs' };

export default function AllRuns() {
  return (
    <PullRequest tab="/runs">
      <Card title="Every case in every run" text="Select a square to see what happened.">
        <div className="sc"><table className="mx">
          <thead><tr><td />{cases.map(c => <th key={c.id} scope="col"><span>{c.id}</span></th>)}</tr></thead>
          <tbody>{runs.map(r => (
            <tr key={r.id}><th scope="row">{r.name}</th>{cases.map(c => <td key={c.id}><Square of={r} id={c.id} label={`${r.name}, case ${c.id}`} /></td>)}</tr>
          ))}</tbody>
        </table></div>
        <div style={{ marginTop: 18 }}><Legend of={STATUSES} /></div>
      </Card>
    </PullRequest>
  );
}
