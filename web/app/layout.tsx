import type { Metadata, Viewport } from 'next';
import './landing.css';
import './dashboard.css';

const title = 'RedLine: draw the line before your AI agent ships';
const description =
  'RedLine tests every change to an AI agent’s prompt on 30 practice customers and blocks the merge when something keeps breaking.';

export const metadata: Metadata = {
  metadataBase: new URL(`https://${process.env.VERCEL_PROJECT_PRODUCTION_URL ?? 'redline-gate-xi.vercel.app'}`),
  title: { default: title, template: '%s · RedLine' },
  description,
  openGraph: { title, description, siteName: 'RedLine', type: 'website', locale: 'en_US' },
  twitter: { card: 'summary_large_image', title, description },
};
export const viewport: Viewport = { themeColor: '#efe5d2' };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preload" href="/fonts/schibsted-grotesk-latin-wght-normal.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body>{children}</body>
    </html>
  );
}
