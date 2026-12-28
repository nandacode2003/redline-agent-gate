import type { Metadata } from 'next';
import Guard from '@/components/Guard';
import { Head } from '@/components/ui';

export const metadata: Metadata = { title: 'Drift guard' };

export default function GuardPage() {
  return (
    <>
      <Head title="Drift guard" text="Checks that every tool named in backticks in the prompt really exists. It runs in your browser and sends nothing anywhere." />
      <Guard />
    </>
  );
}
