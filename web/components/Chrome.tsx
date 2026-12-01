import Link from "next/link";

const NAV = [
  ["/", "Home"],
  ["/replay/", "Replay"],
  ["/sandbox/", "Sandbox"],
  ["/degradation/", "Degradation"],
  ["/track-record/", "Track record"],
  ["/methods/", "Methods"],
] as const;

export function Header() {
  return (
    <header className="border-b border-line bg-panel">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <span className="text-lg font-semibold tracking-tight">Undercut</span>
        <nav aria-label="Main">
          <ul className="flex flex-wrap gap-x-4 gap-y-1">
            {NAV.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="underline-offset-4 hover:underline">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-12 border-t border-line bg-panel">
      <div className="mx-auto max-w-5xl px-4 py-6 text-sm text-muted">
        <p>Unofficial. Not affiliated with Formula 1, the FIA or any team.</p>
      </div>
    </footer>
  );
}
