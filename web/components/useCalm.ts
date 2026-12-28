import { useSyncExternalStore } from 'react';

const query = '(prefers-reduced-motion:reduce)';
const watch = (changed: () => void) => {
  const media = matchMedia(query);
  media.addEventListener('change', changed);
  return () => media.removeEventListener('change', changed);
};
export const useCalm = () => useSyncExternalStore(watch, () => matchMedia(query).matches, () => false);
