/* Landing page: sketches, the case lines, the dial and the red thread. */
import { INK, NS, pen, RED, SCENES, SHEET } from './sketch';

export interface Dial { names: string[]; show: (step: number) => void }

export function mountLanding(story: Record<string, [string, string]>, dial: Dial): () => void {
  const land = document.getElementById('landing')!;
  const $ = <T extends Element = HTMLElement>(s: string) => land.querySelector<T>(s)!;
  const $$ = <T extends Element = HTMLElement>(s: string) => [...land.querySelectorAll<T>(s)];
  const stop = new AbortController(), on = { signal: stop.signal };
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  $$<SVGSVGElement>('svg[data-scene]').forEach(s => { s.replaceChildren(); SCENES[s.dataset.scene!](s); });
  $$<HTMLAnchorElement>('[data-jump]').forEach(a => a.addEventListener('click', e => {
    e.preventDefault(); document.getElementById(a.hash.slice(1))!.scrollIntoView({ behavior: calm ? 'auto' : 'smooth' });
  }, on));

  /* ---- case lines ---- */
  let typing: ReturnType<typeof setInterval> | undefined;
  function openCase(id: string) {
    clearInterval(typing);
    $$('.bar .hot').forEach(b => { const open = b.dataset.id === id; b.classList.toggle('open', open); b.setAttribute('aria-expanded', String(open)); if (open) b.removeAttribute('aria-label'); else b.setAttribute('aria-label', `Case ${b.dataset.id}: ${story[b.dataset.id!][0]}`); });
    $$('#barchips .chip').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.id === id)));
    $$('#barchips [data-link]').forEach(a => { a.hidden = a.dataset.link !== id; });
    const say = $(`.bar [data-id="${id}"] .say`), [t, d] = story[id];
    const head = document.createElement('b'), out = document.createElement('span'); head.textContent = t; say.replaceChildren(head, out);
    let n = calm ? d.length : 0; out.textContent = d.slice(0, n);
    if (!calm) typing = setInterval(() => { n += 2; out.textContent = d.slice(0, n) + (n < d.length ? '▌' : ''); if (n >= d.length) clearInterval(typing); }, 18);
  }
  $$('.bar .hot,#barchips .chip').forEach(b => b.addEventListener('click', () => openCase(b.dataset.id!), on));
  openCase('085' in story ? '085' : Object.keys(story)[0]);
  if (!calm) $$('.bar').forEach(row => {
    let last = -1; const bars = [...row.children] as HTMLElement[];
    row.addEventListener('pointermove', e => {
      const b = (e.target as Element).closest('button'), i = b ? bars.indexOf(b) : -1; if (!b || i < 0 || i === last) return; last = i;
      if (b.classList.contains('open')) return;
      bars.forEach((x, j) => { const far = Math.abs(j - i); if (far < 13 && !x.classList.contains('hot')) x.firstElementChild!.animate([{ background: far ? '#e9a08f' : RED, transform: x.classList.contains('lean') ? 'rotate(7deg)' : `scaleY(${1 - .1 / (far + 1)})` }, {}], { duration: 620, delay: far * 26, easing: 'ease-out' }); });
    }, on);
  });

  /* ---- dial ---- */
  const svg = $<SVGSVGElement>('#dialsvg'), GAP = 13, RAD = 1000, CX = 600, CY = 1096, N = dial.names.length;
  const rot = document.createElementNS(NS, 'g'); svg.innerHTML = '<defs><linearGradient id="fg"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".22" stop-color="#fff"/><stop offset=".78" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><mask id="fm"><rect width="1200" height="268" fill="url(#fg)"/></mask></defs>';
  const hold = document.createElementNS(NS, 'g'); hold.setAttribute('mask', 'url(#fm)'); hold.appendChild(rot); svg.appendChild(hold);
  let h = '';
  for (let k = -52; k <= (N - 1) * 13 + 52; k++) { const a = k * GAP / 13, r = Math.sin(k * 12.9898) * 43758.5453, w = r - Math.floor(r), main = k % 13 === 0 && k >= 0 && k <= (N - 1) * 13; h += `<line transform="rotate(${a} ${CX} ${CY})" x1="${CX + w * 1.6 - .8}" x2="${CX - w * 1.6 + .8}" y1="${CY - RAD - (main ? 24 : w * 5)}" y2="${CY - RAD + 52 + w * 9}" stroke="${INK}" stroke-width="${main ? 4 : 1.3 + w * 1.3}" stroke-linecap="round"/>`; }
  dial.names.forEach((name, i) => { const w = name.length * 11.5 + 40; h += `<g class="dl" data-i="${i}" transform="rotate(${i * GAP} ${CX} ${CY})"><rect x="${CX - w / 2}" y="${CY - RAD - 76}" width="${w}" height="44" rx="3" stroke="${INK}" stroke-width="2.4"/><text x="${CX}" y="${CY - RAD - 47}" text-anchor="middle" font-family="Schibsted Grotesk" font-weight="700" font-size="21">${name}</text></g>`; });
  rot.innerHTML = h;
  const need = document.createElementNS(NS, 'g'); svg.appendChild(need);
  { const p = pen(need, 4); p.line(CX, CY - RAD - 28, CX, CY - RAD + 134, { stroke: RED, strokeWidth: 6, roughness: 1.4 }); p.solid('path', [`M${CX - 13} ${CY - RAD + 130} L${CX + 13} ${CY - RAD + 130} L${CX} ${CY - RAD + 156} Z`], RED, { stroke: RED }); }
  let cur = -1; const wrap = $('#dial'), prev = $<HTMLButtonElement>('#dprev'), next = $<HTMLButtonElement>('#dnext');
  function show(i: number) {
    if (i === cur) return; cur = i; dial.show(i);
    $('#dcount').textContent = `Step ${i + 1} of ${N}`; prev.disabled = !i; next.disabled = i === N - 1;
    rot.querySelectorAll('.dl').forEach((g, j) => { g.children[0].setAttribute('fill', j === i ? RED : SHEET); g.children[0].setAttribute('stroke', j === i ? RED : INK); g.children[1].setAttribute('fill', j === i ? '#fff' : INK); });
  }
  const span = () => wrap.offsetHeight - innerHeight, topOf = (el: Element) => el.getBoundingClientRect().top + scrollY;
  const goStep = (i: number) => scrollTo({ top: topOf(wrap) + Math.max(0, Math.min(N - 1, i)) / (N - 1) * span(), behavior: calm ? 'auto' : 'smooth' });
  function turn() { const t = Math.max(0, Math.min(1, (scrollY - topOf(wrap)) / span())) * (N - 1), b = Math.floor(t), f = t - b, x = (f - .28) / .44, e = f < .28 ? 0 : f > .72 ? 1 : x * x * (3 - 2 * x); rot.setAttribute('transform', `rotate(${-(b + e) * GAP} ${CX} ${CY})`); show(Math.min(N - 1, Math.round(b + e))); }
  prev.addEventListener('click', () => goStep(cur - 1), on); next.addEventListener('click', () => goStep(cur + 1), on);
  let drag: { x: number; y: number; moved: number } | null = null;
  svg.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: scrollY, moved: 0 }; }, on);
  addEventListener('pointermove', e => { if (!drag || e.pointerType === 'touch') return; const dx = e.clientX - drag.x; drag.moved = Math.abs(dx); scrollTo(0, drag.y - dx * 2.6); }, on);
  addEventListener('pointerup', e => { if (drag && drag.moved < 5) { const g = e.target instanceof Element ? e.target.closest<SVGGElement>('.dl') : null; if (g) goStep(Number(g.dataset.i)); } else if (drag) goStep(cur); drag = null; }, on);

  /* ---- the red thread: one hand-drawn line down the whole page ---- */
  const live = $<SVGPathElement>('#thread .live'), ghost = $<SVGPathElement>('#thread .ghost'); let table: [number, number][] = [], total = 0, base = 0;
  function route() {
    if (!land.clientWidth) return; // hidden while the router keeps the page around
    const box = land.getBoundingClientRect(), w = land.clientWidth, at = (el: Element) => { const r = el.getBoundingClientRect(); return { l: r.left - box.left, t: r.top - box.top, r: r.right - box.left, b: r.bottom - box.top }; };
    const L = Math.max(8, w * .021), R = w - L, hs = at($('.hero .scene')), k = (hs.r - hs.l) / 940, sx = (v: number) => hs.l + (v + 20) * k, sy = (v: number) => hs.t + v * k;
    const first = `M${sx(618)} ${sy(452)} C${sx(612)} ${sy(520)} ${sx(596)} ${sy(570)} ${sx(600)} ${sy(646)}`; let d = first, x = sx(600), y = sy(646), n = 0; const wob = () => Math.sin(++n * 9.7) * Math.min(5, L * .3);
    for (const s of $$('[data-side]')) {
      const b = at(s), side = s.dataset.side === 'l' ? L : R, pad = s.classList.contains('dialwrap') ? 0 : parseFloat(getComputedStyle(s).paddingTop), y1 = b.t + (pad ? pad * .78 : -8), y0 = y + (y1 - y) * .55;
      d += ` C${x} ${y0} ${side} ${y + (y1 - y) * .4} ${side} ${y1}`; x = side; y = y1;
      const to = b.b + (pad ? 0 : -20), m = Math.max(1, Math.round((to - y1) / 260)); for (let j = 1; j <= m; j++) { const q = y1 + (to - y1) * j / m, nx = j === m ? side : side + wob(), st = (q - y) * .45; d += ` C${x} ${y + st} ${nx} ${q - st} ${nx} ${q}`; x = nx; y = q; }
    }
    const end = $('#end h2'), h2 = at(end), rng = document.createRange(); rng.selectNodeContents(end); const tr = [...rng.getClientRects()].pop()!, a = tr.left - box.left, z = tr.right - box.left, u = h2.b + 14;
    d += ` C${x} ${u - 150} ${z + (R - z) * .6} ${u - 14} ${z + 6} ${u - 2} Q${(a + z) / 2} ${u + 9} ${a - 4} ${u + 4} Q${(a + z) / 2} ${u + 19} ${z - 30} ${u + 16}`;
    live.setAttribute('d', first); base = live.getTotalLength(); live.setAttribute('d', d); ghost.setAttribute('d', d); total = live.getTotalLength(); live.style.strokeDasharray = String(total); live.style.strokeWidth = w < 700 ? '4' : '7'; table = []; let top = 0; for (let i = 0; i <= 500; i++) { const l = total * i / 500; top = Math.max(top, live.getPointAtLength(l).y); table.push([top, l]); }
    draw();
  }
  function draw() { const y = scrollY + innerHeight * .74, end = scrollY + innerHeight > document.documentElement.scrollHeight - 60; let l = total; if (!calm && !end) { l = 0; const i = table.findIndex(t => t[0] > y); if (i > 0) l = table[i - 1][1] + (table[i][1] - table[i - 1][1]) * (y - table[i - 1][0]) / Math.max(1, table[i][0] - table[i - 1][0]); else if (i < 0) l = total; l = Math.max(l, base); if (scrollY < 4) l = base; } live.style.strokeDashoffset = String(total - l); }
  let tick = false; const gone = () => stop.signal.aborted;
  addEventListener('scroll', () => { if (tick) return; tick = true; requestAnimationFrame(() => { tick = false; if (gone()) return; turn(); draw(); }); }, { passive: true, ...on });
  const ro = new ResizeObserver(() => { route(); turn(); }); ro.observe(land);
  document.fonts?.ready.then(() => { if (!gone()) route(); });

  return () => { stop.abort(); clearInterval(typing); ro.disconnect(); };
}
