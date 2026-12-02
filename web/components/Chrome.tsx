"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogoMark } from "./Cars";

const NAV = [
  ["/", "Home"],
  ["/replay/", "Replay"],
  ["/sandbox/", "Sandbox"],
  ["/degradation/", "Degradation"],
  ["/track-record/", "Track record"],
  ["/methods/", "Methods"],
] as const;

export function Header() {
  const path = usePathname() ?? "/";
  const here = (href: string) => (href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, "")));
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-page/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5">
        <Link href="/" className="group flex items-center gap-2 text-ink no-underline hover:text-ink" aria-label="Undercut, home">
          <span className="transition-transform duration-200 group-hover:-rotate-6 group-hover:scale-110">
            <LogoMark />
          </span>
          <span className="font-display text-xl font-extrabold uppercase italic tracking-tight">
            Under<span className="text-accent">cut</span>
          </span>
        </Link>
        <nav aria-label="Main" className="min-w-0">
          <ul className="!mt-0 flex flex-wrap gap-x-1 gap-y-1">
            {NAV.map(([href, label]) => {
              const on = here(href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={on ? "page" : undefined}
                    className={`block rounded-md px-2.5 py-1.5 text-sm font-semibold no-underline transition-colors ${
                      on ? "bg-accent text-[#0a0e1c] hover:text-[#0a0e1c]" : "text-ink hover:bg-raise hover:text-accent"
                    }`}
                  >
                    {label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>
      <div className="kerb" aria-hidden="true" />
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-16 border-t border-line bg-panel/80">
      <div className="kerb" aria-hidden="true" />
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-6 text-sm text-muted">
        <LogoMark size={22} />
        <p className="!mt-0">Unofficial. Not affiliated with Formula 1, the FIA or any team.</p>
      </div>
    </footer>
  );
}
