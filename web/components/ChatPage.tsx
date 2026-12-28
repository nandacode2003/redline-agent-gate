import Link from 'next/link';
import { areaOf, run, snapshot, statusOf } from '@/lib/data';
import { caseText, stories } from '@/lib/copy';
import Chat, { Says } from './Chat';
import { Tag } from './icons';
import { Head } from './ui';

export default function ChatPage({ id }: { id: string }) {
  const chat = snapshot.chats[id], story = stories[id];
  const tabs = Object.keys(stories).includes(id) ? Object.keys(stories) : [...Object.keys(stories), id];
  const opening = chat.new.messages[0];
  const open = opening.who === 'tool' ? '' : opening.text;
  const { new: neu, old } = chat;
  return (
    <>
      <Head title="Chats" text="The same customer, before and after the prompt change.">
        <nav className="seg" aria-label="Choose a case">{tabs.map(k => <Link key={k} href={`/dashboard/chats/${k}`} aria-current={k === id ? 'page' : undefined}>{k}</Link>)}</nav>
      </Head>
      <div className="g"><section className="c">
        <header><h2>{story?.title ?? `retail-${id}, ${areaOf(id).toLowerCase()}`}</h2><Tag status={statusOf(run('now'), id)} /><p>{caseText(id)}</p></header>
        <div className="tw">
          <section><h2>Original prompt</h2><Says who="customer" text={open} /><p>{story?.old ?? `Passed ${old.passed} of ${old.runs}.`}</p><Chat side={old} /></section>
          <section><h2>Second push</h2><Says who="customer" text={open} />{!story && <p>Passed {neu.passed} of {neu.runs}.</p>}<Chat side={neu} compare={old} /></section>
        </div>
      </section></div>
    </>
  );
}
