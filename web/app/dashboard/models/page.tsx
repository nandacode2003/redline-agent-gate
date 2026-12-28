import type { Metadata } from 'next';
import Bot from '@/components/Bot';
import { Pill } from '@/components/icons';
import { Head } from '@/components/ui';
import { cases } from '@/lib/data';

export const metadata: Metadata = { title: 'Compare models' };

export default function Models() {
  return (
    <>
      <Head title="Compare models" text={`The same prompt and the same ${cases.length} customers, on two AI models.`}><Pill verdict="wait" /></Head>
      <section className="c">
        <div className="duo"><figure><Bot face="calm" /><figcaption>Model A</figcaption></figure><span>vs</span><figure><Bot face="happy" /><figcaption>Model B</figcaption></figure></div>
        <div className="in">
          <h2>No comparison yet</h2>
          <p className="mut" style={{ maxWidth: '70ch', marginTop: 4 }}>The feature is built and tested with a fake model. After its first real run, this page shows cases passed, tokens per chat and time per chat for each model.</p>
          <p style={{ marginTop: 12 }}><code>redline compare</code></p>
        </div>
      </section>
    </>
  );
}
