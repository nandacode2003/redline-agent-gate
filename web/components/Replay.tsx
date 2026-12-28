'use client';
import { useEffect, useState } from 'react';
import { LABELS, type CaseDot } from '@/lib/labels';
import Bot from './Bot';
import { Tag } from './icons';
import { useCalm } from './useCalm';

/* the agent goes through the last saved run, one case at a time */
export default function Replay({ cases, text, children }: { cases: CaseDot[]; text: string; children: React.ReactNode }) {
  const calm = useCalm();
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const blocked = Math.max(0, cases.findIndex(c => c.status === 'block'));
  const at = calm ? blocked : index, now = cases[at], s = now.status;
  const advance = () => setIndex(i => (i + 1) % cases.length);
  useEffect(() => {
    if (calm || !playing) return;
    const wait = index === cases.length - 1 ? 4000 : s === 'block' ? 3200 : s === 'review' ? 1500 : 620;
    const timer = setTimeout(advance, wait);
    return () => clearTimeout(timer);
  }, [calm, playing, index, s, cases.length]);
  return (
    <section className="c play">
      <Bot face={s === 'block' ? 'stop' : s === 'review' ? 'calm' : 'happy'} arms={s === 'block' ? 'stop' : 'down'} />
      <div className="body">
        <h2>Pull request #2 is blocked</h2>
        <p className="sub">{text}</p>
        <div className="now" aria-live="off">
          <span><b style={{ fontWeight: 600 }}>retail-{now.id}</b> <span className="mut">{now.area}</span> &nbsp;<Tag status={s} /></span>
          {!calm && <button className="b" onClick={() => { if (!playing) advance(); setPlaying(!playing); }}>{playing ? 'Pause' : 'Play'}</button>}
        </div>
        <div className="sq">
          {cases.map((c, i) => (
            <button key={c.id} data-case={c.id} className={`${calm || i <= at ? `k-${c.status}` : ''}${i === at ? ' at' : ''}`}
              aria-label={`Case ${c.id}: ${LABELS[c.status].name}`} title={`retail-${c.id}: ${LABELS[c.status].name}`} />
          ))}
        </div>
        <div style={{ marginTop: 14 }}>{children}</div>
      </div>
    </section>
  );
}
