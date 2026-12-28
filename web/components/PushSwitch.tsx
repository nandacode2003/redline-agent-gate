'use client';
import { useState } from 'react';

export default function PushSwitch({ second, first }: { second: React.ReactNode; first: React.ReactNode }) {
  const [push, setPush] = useState<'second' | 'first'>('second');
  return (
    <>
      <div className="hd" style={{ marginBottom: 14 }}><div className="seg" role="group" aria-label="Choose a push">
        <button aria-pressed={push === 'second'} onClick={() => setPush('second')}>Second push</button>
        <button aria-pressed={push === 'first'} onClick={() => setPush('first')}>First push</button>
      </div></div>
      <div key={push}>{push === 'second' ? second : first}</div>
    </>
  );
}
