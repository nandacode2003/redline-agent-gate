'use client';
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { mountLanding, type Dial } from '@/lib/landing';

interface Step { name: string; title: string; text: string; side: React.ReactNode }

/* Draws the sketches and runs the red line, the case lines and the dial. */
export default function LandingEffects({ lines, steps }: { lines: Record<string, [string, string]>; steps: Step[] }) {
  const [step, setStep] = useState(0);
  const [stage, setStage] = useState<Element | null>(null);
  const dial = useRef<Dial>({ names: steps.map(s => s.name), show: setStep });
  const story = useRef(lines);
  useEffect(() => {
    setStage(document.getElementById('stage'));
    return mountLanding(story.current, dial.current);
  }, []);
  const s = steps[step];
  return stage && createPortal(<><div><h3>{s.title}</h3><p>{s.text}</p></div><div>{s.side}</div></>, stage);
}
