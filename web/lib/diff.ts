export interface Word { text: string; changed: boolean }

/* longest common subsequence, word by word */
export function wordDiff(a: string, b: string): [Word[], Word[]] {
  const A = a.split(/(\s+)/), B = b.split(/(\s+)/);
  const m = Array.from({ length: A.length + 1 }, () => Array<number>(B.length + 1).fill(0));
  for (let i = A.length - 1; i >= 0; i--)
    for (let j = B.length - 1; j >= 0; j--) m[i][j] = A[i] === B[j] ? m[i + 1][j + 1] + 1 : Math.max(m[i + 1][j], m[i][j + 1]);
  const before: Word[] = [], after: Word[] = [];
  let i = 0, j = 0;
  while (i < A.length || j < B.length) {
    if (i < A.length && j < B.length && A[i] === B[j]) {
      before.push({ text: A[i++], changed: false });
      after.push({ text: B[j++], changed: false });
    } else if (j < B.length && (i >= A.length || m[i][j + 1] >= m[i + 1][j])) after.push({ text: B[j++], changed: true });
    else before.push({ text: A[i++], changed: true });
  }
  return [before, after];
}
