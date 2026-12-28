import Link from 'next/link';

export default function NotFound() {
  return (
    <main className="cta">
      <h2>Nothing on this line</h2>
      <div className="row"><Link className="btn big" href="/">Go to the start</Link><Link className="btn ghost big" href="/dashboard">Open the dashboard</Link></div>
    </main>
  );
}
