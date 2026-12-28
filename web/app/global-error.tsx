'use client';
import { useEffect } from 'react';
import * as Sentry from '@sentry/browser';

export default function GlobalError({ error }: { error: Error }) {
  useEffect(() => { Sentry.captureException(error); }, [error]);
  return (
    <html lang="en">
      <body style={{ font: '17px/1.55 system-ui, sans-serif', padding: '15vh 24px', textAlign: 'center' }}>
        <h1>This page broke</h1>
        <p>The error was reported. <a href="/">Go back to the start</a></p>
      </body>
    </html>
  );
}
