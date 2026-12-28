/* Pen-sketch drawings. All original, drawn in code with rough.js. */
import rough from 'roughjs';
import type { Options } from 'roughjs/bin/core';

export let INK = '#1d1a16', PAPER = '#efe5d2', SHEET = '#f9f3e7', RED = '#d4141c', PENCIL = '#8b8070';
export const NS = 'http://www.w3.org/2000/svg';

type Kind = 'line' | 'rect' | 'circle' | 'oval' | 'poly' | 'path';
type Shape = any[];
export type Pen = ReturnType<typeof pen>;

export function pen(svg: SVGElement, seed = 1) {
  const rc = rough.svg(svg as SVGSVGElement);
  let g: Element = svg, n = seed;
  const o = (x: Options = {}): Options => ({ stroke: INK, strokeWidth: 1.7, roughness: 1.15, bowing: 1.1, seed: ++n * 7, hachureGap: 6, fillWeight: .8, ...x });
  const add = (el: Element) => (g.appendChild(el), el);
  const p = {
    group(t: string, cls?: string) { const old = g, k = document.createElementNS(NS, 'g'); if (t) k.setAttribute('transform', t); if (cls) k.setAttribute('class', cls); old.appendChild(k); g = k; return () => { g = old; }; },
    line: (a: number, b: number, c: number, d: number, x?: Options) => add(rc.line(a, b, c, d, o(x))),
    rect: (a: number, b: number, w: number, h: number, x?: Options) => add(rc.rectangle(a, b, w, h, o(x))),
    circle: (a: number, b: number, r: number, x?: Options) => add(rc.circle(a, b, r * 2, o(x))),
    oval: (a: number, b: number, w: number, h: number, x?: Options) => add(rc.ellipse(a, b, w, h, o(x))),
    poly: (pts: [number, number][], x?: Options) => add(rc.polygon(pts, o(x))),
    path: (d: string, x?: Options) => add(rc.path(d, o(x))),
    /* paper-filled shape, so it hides what is behind it, then optional hatching */
    solid(kind: Kind, args: Shape, fill = SHEET, x: Options = {}) { (p[kind] as (...a: any[]) => Element)(...args, { fill, fillStyle: 'solid', ...x }); },
    hatch(kind: Kind, args: Shape, x: Options = {}) { (p[kind] as (...a: any[]) => Element)(...args, { stroke: 'none', fill: INK, fillStyle: 'hachure', ...x }); },
    tube(d: string, w = 13) { for (const [c, k] of [[INK, w + 3.4], [SHEET, w]] as const) { const e = document.createElementNS(NS, 'path'); e.setAttribute('d', d); e.setAttribute('fill', 'none'); e.setAttribute('stroke', c); e.setAttribute('stroke-width', String(k)); e.setAttribute('stroke-linecap', 'round'); e.setAttribute('stroke-linejoin', 'round'); add(e); } },
    text(s: string, a: number, b: number, size = 20, x: Record<string, string | number> = {}) { const e = document.createElementNS(NS, 'text'); e.textContent = s; const at: Record<string, string | number> = { x: a, y: b, 'font-size': size, 'font-family': 'Gochi Hand, cursive', fill: INK, 'text-anchor': 'middle', ...x }; for (const k in at) e.setAttribute(k, String(at[k])); add(e); return e; },
    dots(x0: number, y0: number, w: number, h: number, gap = 9, r = 1.5, fade = 1) { let d = ''; for (let j = 0; j * gap < h; j++) for (let i = 0; i * gap < w; i++) { const q = r * (1 - fade * (j * gap) / h); if (q < .25) continue; const X = x0 + i * gap + (j % 2) * gap / 2, Y = y0 + j * gap; d += `M${X - q} ${Y}a${q} ${q} 0 1 0 ${2 * q} 0a${q} ${q} 0 1 0 ${-2 * q} 0`; } const e = document.createElementNS(NS, 'path'); e.setAttribute('d', d); e.setAttribute('fill', INK); e.setAttribute('opacity', '.5'); add(e); },
    speed(cx: number, cy: number, r0: number, r1: number, count = 60, x: Options = {}) { let s = 3; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647; for (let i = 0; i < count; i++) { const a = i / count * Math.PI * 2 + rnd() * .06, k = r0 * (1 + rnd() * .35); p.line(cx + Math.cos(a) * k, cy + Math.sin(a) * k * .8, cx + Math.cos(a) * r1, cy + Math.sin(a) * r1, { strokeWidth: .7 + rnd() * 1.8, roughness: .3, disableMultiStroke: true, ...x }); } },
  };
  return p;
}

/* draws the same thing three times with different wobble; CSS flips between them */
function boil(svg: SVGElement, fn: (p: Pen) => void) {
  const wrap = document.createElementNS(NS, 'g'); wrap.setAttribute('class', 'boil'); svg.appendChild(wrap);
  for (let i = 0; i < 3; i++) { const p = pen(svg, 10 + i * 50); const end = p.group('', 'f' + i); fn(p); end(); wrap.appendChild(svg.lastChild!); }
}

export type Face = 'calm' | 'happy' | 'stop';
export type Arms = 'carry' | 'press' | 'down' | 'stop';
function robot(p: Pen, t: string, { arms = 'carry', face = 'calm', step = true }: { arms?: Arms; face?: Face; step?: boolean } = {}) {
  const end = p.group(t);
  if (step) { p.tube('M92 284 L82 345 L66 398', 17); p.tube('M150 284 L186 326 L206 384', 17); p.solid('path', ['M38 412 q4 -24 34 -20 q18 2 18 20 z'], INK); p.solid('path', ['M184 402 q0 -24 30 -22 q26 4 26 18 z'], INK); }
  else { p.tube('M92 284 L90 396', 17); p.tube('M150 284 L152 396', 17); p.solid('path', ['M62 414 q2 -22 28 -20 q16 2 16 20 z'], INK); p.solid('path', ['M136 414 q2 -22 28 -20 q16 2 16 20 z'], INK); }
  p.line(120, 6, 120, 32, { strokeWidth: 2.4 }); p.solid('circle', [120, 2, 8], RED);
  p.solid('path', ['M66 34 Q120 24 174 34 Q184 36 184 48 L182 108 Q180 122 166 123 L74 123 Q60 122 58 108 L56 48 Q56 36 66 34 Z']);
  p.hatch('path', ['M160 34 L182 40 L182 112 L166 122 L156 122 Z'], { hachureGap: 5 });
  p.solid('path', ['M74 52 L160 52 L158 100 L76 100 Z'], INK);
  if (face === 'calm') { p.solid('circle', [98, 76, 8], SHEET, { stroke: SHEET }); p.solid('circle', [138, 76, 8], SHEET, { stroke: SHEET }); }
  if (face === 'happy') { p.path('M88 80 q10 -14 20 0', { stroke: SHEET, strokeWidth: 3.4 }); p.path('M128 80 q10 -14 20 0', { stroke: SHEET, strokeWidth: 3.4 }); }
  if (face === 'stop') { p.line(90, 68, 106, 84, { stroke: SHEET, strokeWidth: 3 }); p.line(106, 68, 90, 84, { stroke: SHEET, strokeWidth: 3 }); p.line(130, 68, 146, 84, { stroke: SHEET, strokeWidth: 3 }); p.line(146, 68, 130, 84, { stroke: SHEET, strokeWidth: 3 }); }
  p.solid('rect', [104, 123, 32, 13], PENCIL);
  p.solid('path', ['M52 140 Q120 130 188 140 L194 276 Q120 292 46 276 Z']);
  p.hatch('path', ['M164 138 L188 141 L194 276 L170 282 Z'], { hachureGap: 5 });
  p.solid('path', ['M80 152 L160 152 L168 282 Q120 290 72 282 Z'], PAPER); p.path('M80 152 Q120 128 160 152');
  p.text('AGENT', 120, 206, 26); p.path('M92 226 L148 226 L145 256 L95 256 Z');
  if (arms === 'carry') { p.tube('M50 160 L16 206 L60 232', 14); p.tube('M190 160 L232 196 L286 186', 14); p.solid('circle', [290, 184, 11]); }
  if (arms === 'press') { p.tube('M50 160 L10 200 L4 246', 14); p.tube('M190 160 L250 140 L292 176', 14); p.solid('circle', [294, 180, 11]); }
  if (arms === 'down') { p.tube('M50 160 L24 212 L28 262', 14); p.tube('M190 160 L216 212 L212 262', 14); }
  if (arms === 'stop') { p.tube('M50 160 L6 130 L-4 80', 14); p.tube('M190 160 L236 130 L246 80', 14); p.solid('circle', [-4, 76, 11]); p.solid('circle', [246, 76, 11]); }
  end();
}
function box(p: Pen, x: number, y: number, w: number, h: number, tag?: string) {
  const d = w * .28; p.solid('poly', [[[x, y], [x + d, y - d * .6], [x + w + d, y - d * .6], [x + w, y]]]); p.solid('poly', [[[x + w, y], [x + w + d, y - d * .6], [x + w + d, y + h - d * .6], [x + w, y + h]]]);
  p.hatch('poly', [[[x + w, y], [x + w + d, y - d * .6], [x + w + d, y + h - d * .6], [x + w, y + h]]], { hachureGap: 4 }); p.solid('rect', [x, y, w, h]); p.line(x + w * .4, y, x + w * .4, y + h * .35); p.line(x + w * .6, y, x + w * .6, y + h * .35); if (tag) p.text(tag, x + w / 2, y + h * .78, h * .36);
}

export const SCENES: Record<string, (svg: SVGSVGElement) => void> = {
  hero(svg) {
    const p = pen(svg, 1), soft = { stroke: PENCIL, strokeWidth: 1.1 };
    /* floor */
    const defs = document.createElementNS(NS, 'defs'); defs.innerHTML = '<linearGradient id="hf"><stop offset="0" stop-color="#000"/><stop offset=".17" stop-color="#fff"/></linearGradient><mask id="hm" maskUnits="userSpaceOnUse" x="-140" y="430" width="1200" height="300"><rect x="-140" y="430" width="1200" height="300" fill="url(#hf)"/></mask>'; svg.appendChild(defs);
    const floor = p.group('', 'floor'); (svg.lastChild as Element).setAttribute('mask', 'url(#hm)');
    for (let i = -4; i < 12; i++) p.line(470 + i * 58, 452, 470 + i * 190, 730, { ...soft, roughness: .7 });
    for (const y of [470, 498, 540, 604, 694]) p.line(-140, y, 1050, y, { ...soft, roughness: .8 });
    p.line(-140, 452, 1050, 452); floor();
    /* shelves */
    p.solid('rect', [20, 128, 250, 322]); for (const y of [226, 332]) p.line(20, y, 270, y, { strokeWidth: 3 });
    p.hatch('rect', [250, 128, 20, 322]);
    box(p, 40, 170, 62, 54); box(p, 132, 182, 48, 42); p.solid('rect', [204, 158, 26, 66]); p.hatch('rect', [204, 158, 26, 66], { hachureAngle: 60 });
    box(p, 44, 286, 46, 44); box(p, 118, 268, 80, 62); p.solid('circle', [222, 312, 17]); box(p, 60, 384, 92, 64); box(p, 184, 402, 44, 46);
    /* door to production */
    p.solid('rect', [640, 92, 208, 360]); p.solid('rect', [664, 122, 160, 330], PAPER); p.dots(668, 128, 152, 310, 10, 2.6, 1);
    p.path('M664 122 L742 150 L742 470 L664 452'); p.solid('poly', [[[664, 122], [738, 148], [738, 474], [664, 452]]]); p.hatch('poly', [[[664, 122], [738, 148], [738, 474], [664, 452]]], { hachureGap: 9 }); p.solid('circle', [724, 318, 6], INK);
    p.solid('rect', [650, 34, 190, 44]); p.text('PRODUCTION', 745, 65, 31); p.line(690, 78, 690, 92); p.line(800, 78, 800, 92);
    /* bulbs */
    p.path('M420 -260 Q426 -60 420 66'); p.solid('path', ['M392 96 Q396 66 420 66 Q444 66 448 96 Z']); p.oval(420, 98, 26, 12);
    for (let i = -2; i < 3; i++) p.line(420 + i * 16, 118, 420 + i * 26, 146, { ...soft });
    /* shadow */
    p.hatch('oval', [360, 632, 330, 40], { hachureGap: 5, hachureAngle: 0 });
    boil(svg, q => { robot(q, 'translate(196 196) scale(1.02)', { arms: 'carry' }); box(q, 456, 330, 92, 54, '$'); box(q, 470, 288, 64, 40); });
    /* the pen */
    boil(svg, q => {
      const end = q.group('translate(600 646) rotate(-33)');
      q.solid('path', ['M0 0 L54 -21 L54 21 Z']); q.solid('path', ['M0 0 L19 -7 L19 7 Z'], RED, { stroke: RED });
      q.solid('rect', [54, -21, 288, 42], RED); q.solid('path', ['M342 -21 L388 -17 Q398 0 388 17 L342 21 Z'], INK); q.solid('rect', [92, -32, 118, 8], INK);
      q.hatch('rect', [56, 6, 284, 14], { hachureGap: 5, hachureAngle: 0 }); end();
    });
  },
  tidy(svg) {
    const p = pen(svg, 3); p.dots(0, 0, 480, 120, 10, 2.4, 1);
    p.line(0, 262, 480, 262, { strokeWidth: 2.2 }); p.hatch('rect', [0, 264, 480, 100], { hachureGap: 9, hachureAngle: 12 });
    /* developer */
    p.solid('path', ['M70 262 Q72 188 126 178 L176 178 Q226 190 232 262 Z'], INK); p.solid('rect', [134, 152, 34, 34]); p.solid('path', ['M108 110 Q108 70 152 70 Q194 72 194 114 Q192 162 152 164 Q110 162 108 110 Z']);
    p.solid('path', ['M100 118 Q90 54 150 48 Q212 48 204 116 Q198 88 178 92 Q150 84 132 100 Q112 96 108 122 Z'], INK);
    p.circle(134, 122, 13, { strokeWidth: 2.2 }); p.circle(172, 122, 13, { strokeWidth: 2.2 }); p.line(147, 122, 159, 122); p.path('M140 146 q14 8 26 -1');
    /* laptop */
    p.solid('poly', [[[214, 158], [356, 158], [368, 252], [222, 252]]]); p.solid('poly', [[[206, 252], [384, 252], [402, 270], [196, 270]]]);
    ([[178, 90], [194, 112], [210, 74], [226, 104]] as const).forEach(([y, w], i) => { p.line(236, y, 236 + w, y, { strokeWidth: 2.4 }); if (i === 1 || i === 3) p.line(230, y + 3, 244 + w, y - 4, { stroke: RED, strokeWidth: 3.6 }); });
    p.solid('path', ['M286 62 Q288 24 352 22 Q438 20 440 66 Q440 110 362 108 L322 136 L326 104 Q286 98 286 62 Z']); p.text('Shorter is', 363, 60, 27); p.text('better.', 363, 88, 27);
  },
  ask(svg) {
    const p = pen(svg, 9); for (let i = 0; i < 9; i++) p.line(-10, 30 + i * 42, 490, 10 + i * 42, { stroke: PENCIL, strokeWidth: .8 });
    p.solid('path', ['M292 366 Q296 254 352 240 L406 240 Q470 256 476 366 Z']); p.hatch('path', ['M420 244 Q470 258 476 366 L436 366 Z'], { hachureGap: 5 }); p.path('M350 242 L380 282 L408 242');
    p.solid('rect', [362, 208, 36, 36]); p.solid('path', ['M330 150 Q330 108 380 106 Q428 108 428 154 Q426 216 380 220 Q332 216 330 150 Z']);
    p.solid('path', ['M322 178 Q312 84 382 80 Q452 84 440 184 Q438 214 428 222 Q432 150 414 128 Q374 140 340 124 Q330 150 332 196 Z'], INK);
    p.solid('oval', [358, 162, 8, 15], INK); p.solid('oval', [398, 162, 8, 15], INK); p.path('M368 192 q12 8 24 0');
    p.tube('M306 330 L262 300 L276 262', 16); p.solid('path', ['M250 196 L292 188 L304 262 L262 270 Z'], INK); p.solid('path', ['M256 204 L288 198 L297 254 L266 260 Z']);
    p.solid('path', ['M22 92 Q24 28 136 26 Q264 26 266 92 Q264 158 150 160 L236 206 L122 160 Q24 154 22 92 Z']);
    ['I want to change the', 'fleece jacket in my', 'pending order…'].forEach((s, i) => p.text(s, 144, 76 + i * 28, 23.5));
  },
  slam(svg) {
    const p = pen(svg, 14); p.speed(300, 210, 170, 620, 84);
    robot(p, 'translate(56 62) scale(.86)', { arms: 'press', face: 'happy', step: false });
    p.solid('path', ['M268 306 Q268 286 340 286 Q412 286 412 306 L418 366 L262 366 Z']); p.solid('path', ['M292 292 Q292 250 340 250 Q388 250 388 292 Q340 304 292 292 Z'], RED); p.oval(340, 256, 74, 16);
    p.solid('poly', [[[322, 76], [360, 96], [396, 58], [402, 100], [464, 92], [430, 126], [474, 154], [420, 158], [424, 200], [384, 172], [350, 204], [346, 164], [296, 168], [330, 134], [288, 108], [330, 110]]]); p.text('DONE!', 380, 142, 40, { transform: 'rotate(-8 380 130)' });
  },
  quiet(svg) {
    const p = pen(svg, 22); p.solid('rect', [-10, -10, 1000, 330], INK); for (let i = 0; i < 26; i++) { const x = (i * 197) % 980, y = (i * 61) % 170; p.line(x - 4, y, x + 4, y, { stroke: SHEET, strokeWidth: 1.4 }); p.line(x, y - 4, x, y + 4, { stroke: SHEET, strokeWidth: 1.4 }); }
    p.solid('path', ['M820 40 Q776 60 792 106 Q812 146 856 128 Q808 118 820 40 Z']);
    p.solid('rect', [-10, 262, 1000, 110]); p.hatch('rect', [-10, 270, 1000, 100], { hachureGap: 11, hachureAngle: 4 });
    p.solid('rect', [330, 66, 320, 178]); p.solid('rect', [346, 82, 288, 146], PAPER); p.solid('path', ['M466 244 L514 244 L524 270 L456 270 Z']);
    ['Order tests', 'Refund tests', 'Login tests'].forEach((s, i) => { p.path(`M368 ${112 + i * 40} l9 11 l17 -23`, { strokeWidth: 3.4 }); p.text(s, 412, 122 + i * 40, 27, { 'text-anchor': 'start' }); });
    p.solid('path', ['M96 270 Q98 214 170 212 Q256 212 262 270 Z']); p.solid('path', ['M130 226 Q126 182 176 178 Q226 182 222 230 Q178 248 130 226 Z'], INK); for (const [x, y, k] of [[232, 158, 16], [254, 124, 22], [284, 80, 30]]) p.path(`M${x} ${y} h${k} l${-k} ${k} h${k}`, { stroke: SHEET, strokeWidth: 3 });
    robot(p, 'translate(728 128) scale(.56)', { arms: 'carry', face: 'happy', step: false }); box(p, 872, 214, 50, 36, '$');
  },
  alarm(svg) {
    const p = pen(svg, 31);
    for (let i = 0; i < 3; i++) { p.path(`M${92 - i * 26} ${116 - i * 16} q-${22 + i * 4} ${56 + i * 14} 0 ${112 + i * 32}`, { stroke: RED, strokeWidth: 3 }); p.path(`M${388 + i * 26} ${116 - i * 16} q${22 + i * 4} ${56 + i * 14} 0 ${112 + i * 32}`, { stroke: RED, strokeWidth: 3 }); }
    boil(svg, q => { q.solid('circle', [240, 172, 118]); q.hatch('path', ['M300 72 Q388 130 344 226 Q310 284 250 290 Q330 220 300 72 Z'], { hachureGap: 6 }); q.solid('circle', [240, 172, 78], PAPER); for (let i = 0; i < 7; i++) q.line(186 + i * 18, 136 - Math.abs(3 - i) * -6, 186 + i * 18, 208 + Math.abs(3 - i) * -6, { strokeWidth: 4 }); q.solid('circle', [240, 78, 9], RED); });
    p.path('M150 356 q-16 -18 2 -32 q18 -14 4 -32', { stroke: PENCIL }); p.solid('path', ['M176 372 L304 372 L296 394 L184 394 Z']); p.solid('path', ['M196 372 Q194 332 218 334 L262 334 Q288 332 284 372 Z'], PAPER); p.hatch('path', ['M196 372 Q194 332 218 334 L262 334 Q288 332 284 372 Z'], { hachureGap: 7 }); p.path('M330 356 q-16 -18 2 -32 q18 -14 4 -32', { stroke: PENCIL });
    p.text('just toast', 240, 424, 30);
  },
};

/* the same agent, drawn in cool neutral tones for the dashboard */
export function agent(svg: SVGSVGElement, face: Face = 'calm', arms: Arms = 'down') {
  const keep = [INK, PAPER, SHEET, RED, PENCIL]; [INK, PAPER, SHEET, RED, PENCIL] = ['#1f2328', '#eef1f4', '#ffffff', '#cf222e', '#8c959f'];
  svg.innerHTML = ''; svg.setAttribute('viewBox', '-24 -14 296 434'); boil(svg, p => robot(p, '', { face, arms, step: false })); [INK, PAPER, SHEET, RED, PENCIL] = keep;
}
