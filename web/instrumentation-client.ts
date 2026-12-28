import * as Sentry from '@sentry/browser';

const dsn = process.env.NEXT_PUBLIC_SENTRY_DSN;
if (dsn && process.env.NODE_ENV === 'production') {
  Sentry.init({ dsn, environment: location.hostname === 'localhost' ? 'local' : 'production' });
}
