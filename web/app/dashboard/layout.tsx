import Shell, { type CaseCard } from '@/components/Shell';
import { caseText, stories } from '@/lib/copy';
import { cases, count, help, links, run, runs, snapshot, statusOf } from '@/lib/data';

const cards: CaseCard[] = cases.map(c => ({
  ...c,
  title: stories[c.id]?.title ?? null,
  text: caseText(c.id),
  chat: c.id in snapshot.chats,
  runs: runs.map(r => ({ name: r.name, status: statusOf(r, c.id), help: help(r, statusOf(r, c.id)) })),
}));

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <Shell cards={cards} repo={links.repo} blocking={count(run('now')).block}>{children}</Shell>;
}
