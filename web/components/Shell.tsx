'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Status } from '@/lib/labels';
import { Icon, Tag, type IconName } from './icons';
import { LogoText } from './Logo';

export interface CaseCard {
  id: string; area: string; title: string | null; text: string; chat: boolean;
  runs: { name: string; status: Status; help: string }[];
}

const MENU: [string, [string, string, IconName, boolean?][]][] = [
  ['', [['/dashboard', 'Overview', 'home'], ['/dashboard/pull-request', 'Pull request', 'pr', true], ['/dashboard/chats', 'Chats', 'chat']]],
  ['Trust', [['/dashboard/self-test', 'Self-test', 'shield'], ['/dashboard/judge', 'AI judge', 'judge']]],
  ['Tools', [['/dashboard/guard', 'Drift guard', 'plug'], ['/dashboard/models', 'Compare models', 'split']]],
];

export default function Shell({ cards, repo, blocking, children }: { cards: CaseCard[]; repo: string; blocking: number; children: React.ReactNode }) {
  const path = usePathname();
  const [open, setOpen] = useState<string | null>(null);
  const back = useRef<HTMLElement | null>(null), search = useRef<HTMLInputElement>(null), panel = useRef<HTMLElement>(null), side = useRef<HTMLElement>(null);
  const card = cards.find(c => c.id === open);

  const show = useCallback((id: string) => { back.current = document.activeElement as HTMLElement | null; setOpen(id); }, []);
  const shut = useCallback(() => { setOpen(null); back.current?.focus?.(); }, []);
  useEffect(() => { if (open) panel.current?.querySelector('button')?.focus(); }, [open]);
  useEffect(() => {
    if (innerWidth < 981) side.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
  }, [path]);
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (open) {
        if (e.key === 'Escape') shut();
        if (e.key === 'Tab' && panel.current) {
          const all = [...panel.current.querySelectorAll<HTMLElement>('button,a')], i = all.indexOf(document.activeElement as HTMLElement);
          e.preventDefault(); all[(i + (e.shiftKey ? -1 : 1) + all.length) % all.length].focus();
        }
      } else if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|TEXTAREA/.test((e.target as Element).tagName)) {
        e.preventDefault(); search.current?.focus();
      }
    };
    addEventListener('keydown', press);
    return () => removeEventListener('keydown', press);
  }, [open, shut]);

  const seek = () => {
    const q = search.current!, id = q.value.match(/\d{1,3}/)?.[0].padStart(3, '0');
    const found = cards.some(c => c.id === id);
    q.setCustomValidity(found ? '' : 'No case with that number. Try 013, 079, 085 or 090.');
    if (found) { q.value = ''; show(id!); } else q.reportValidity();
  };

  return (
    <>
      <div id="dash">
        <header className="top">
          <Link className="logo" href="/" title="Back to the landing page"><LogoText /></Link>
          <span className="crumb"><a href={repo}>nandacode2003 / <b>redline-demo-shop</b></a></span>
          <form id="find" role="search" onSubmit={e => { e.preventDefault(); seek(); }}>
            <label htmlFor="q" className="vh">Find a case</label>
            <input id="q" ref={search} list="caselist" placeholder="Find a case, such as 085" autoComplete="off"
              onInput={e => { e.currentTarget.setCustomValidity(''); if (/^\d{3}$/.test(e.currentTarget.value)) seek(); }} />
            <datalist id="caselist">{cards.map(c => <option key={c.id} value={c.id}>{c.area}</option>)}</datalist><kbd>/</kbd>
          </form>
          <a className="b" href={repo}>GitHub</a>
        </header>
        <aside>
          <nav id="side" aria-label="Dashboard" ref={side}>
            {MENU.map(([group, links]) => [
              group && <b key={group}>{group}</b>,
              ...links.map(([href, name, icon, hot]) => (
                <Link key={href} href={href} aria-current={(href === '/dashboard' ? path === href : path.startsWith(href)) ? 'page' : undefined}>
                  <Icon name={icon} />{name}{hot && blocking > 0 && <span className="n hot">{blocking}</span>}
                </Link>
              )),
            ])}
          </nav>
          <p>Saved runs only. Browsing here makes no AI calls.</p>
        </aside>
        {/* any button with data-case opens the side panel */}
        <main id="view" tabIndex={-1} onClick={e => { const c = (e.target as Element).closest<HTMLElement>('[data-case]'); if (c) show(c.dataset.case!); }}>{children}</main>
      </div>
      {card && (
        <div id="drawer">
          <div className="shade" onClick={shut} />
          <section role="dialog" aria-modal="true" aria-labelledby="dtitle" ref={panel}>
            <button className="x" aria-label="Close" onClick={shut}>×</button>
            <h2 id="dtitle">retail-{card.id}</h2><p className="mut">{card.area}</p>
            <div className="c">{card.runs.map(r => <div key={r.name} className="r" style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}><span>{r.name}</span><Tag status={r.status} help={r.help} /></div>)}</div>
            {card.title && <h3>{card.title}</h3>}
            <p className={card.title ? 'mut' : undefined} style={{ margin: card.title ? '6px 0 18px' : '0 0 18px' }}>{card.text}</p>
            {card.chat && <Link className="b p" href={`/dashboard/chats/${card.id}`} onClick={() => setOpen(null)}>Open the chat</Link>}
          </section>
        </div>
      )}
    </>
  );
}
