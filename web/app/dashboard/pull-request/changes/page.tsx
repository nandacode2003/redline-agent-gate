import type { Metadata } from 'next';
import { Icon } from '@/components/icons';
import { PullRequest } from '@/components/ui';
import { editNotes, word } from '@/lib/copy';
import { snapshot, type Edit } from '@/lib/data';
import { wordDiff } from '@/lib/diff';

export const metadata: Metadata = { title: 'Pull request changes' };

const EditCard = ({ edit }: { edit: Edit }) => {
  const [before, after] = edit.new ? wordDiff(edit.old, edit.new) : [[{ text: edit.old, changed: false }], null];
  const { note, verdict } = editNotes[edit.n], tone = edit.proof ? 'block' : 'known';
  return (
    <section className="c">
      <header><h2><Icon name="file" /> system_prompt.md, {edit.area}</h2><span className={`s ${tone}`}><Icon name={tone} />{verdict}</span></header>
      <div className="df">
        <div className="m"><span>{edit.n}</span><span>−</span><p>{before.map((w, i) => (w.changed ? <s key={i}>{w.text}</s> : w.text))}</p></div>
        {after && <div className="a"><span>{edit.n}</span><span>+</span><p>{after.map((w, i) => (w.changed ? <u key={i}>{w.text}</u> : w.text))}</p></div>}
      </div>
      <p className="nt">{note}</p>
    </section>
  );
};

export default function Changes() {
  return (
    <PullRequest tab="/changes">
      <p className="mut" style={{ marginBottom: 14 }}>The first push made {word(snapshot.edits.length)} edits. The second push kept only the first one. RedLine undoes edits piece by piece to find which one causes a failure.</p>
      <div className="g">{snapshot.edits.map(e => <EditCard key={e.n} edit={e} />)}</div>
    </PullRequest>
  );
}
