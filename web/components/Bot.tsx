'use client';
import { useEffect, useRef } from 'react';
import { agent, type Arms, type Face } from '@/lib/sketch';

/* the agent, drawn in the dashboard's neutral tones */
export default function Bot({ face, arms = 'down' }: { face: Face; arms?: Arms }) {
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => { agent(svg.current!, face, arms); }, [face, arms]);
  return <div className={face === 'stop' ? 'bot halt' : 'bot'}><svg ref={svg} viewBox="-24 -14 296 434" aria-hidden="true" /></div>;
}
