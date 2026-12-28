import type { Metadata } from 'next';
import PushSwitch from '@/components/PushSwitch';
import { Checks, PullRequest } from '@/components/ui';

export const metadata: Metadata = { title: 'Pull request checks' };

export default function ChecksPage() {
  return <PullRequest tab=""><PushSwitch second={<Checks id="now" />} first={<Checks id="red" />} /></PullRequest>;
}
