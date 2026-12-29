import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import type { NextConfig } from 'next';

/* On Vercel the DSN is an environment variable. Locally it sits in the .env above this repo. */
function sentryDsn(): string {
  if (process.env.SENTRY_DSN_WEB) return process.env.SENTRY_DSN_WEB;
  for (const file of ['../.env', '../../.env']) {
    const at = path.join(process.cwd(), file);
    const found = existsSync(at) && readFileSync(at, 'utf8').match(/^SENTRY_DSN_WEB=["']?([^"'\r\n]*)/m);
    if (found) return found[1].trim();
  }
  return '';
}

const config: NextConfig = {
  env: { NEXT_PUBLIC_SENTRY_DSN: sentryDsn() }, // a browser DSN can only send reports
  turbopack: { root: process.cwd() },
  poweredByHeader: false,
  async redirects() {
    return [
      // the address the site had first
      { source: '/:path*', has: [{ type: 'host', value: 'redline-gate-xi.vercel.app' }], destination: 'https://redline.spandanwho.in/:path*', permanent: true },
      { source: '/dashboard/overview', destination: '/dashboard', permanent: false },
    ];
  },
};

export default config;
