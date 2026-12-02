"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogoMark } from "./Cars";

const NAV = [
  ["/replay/", "Replay", "#6fc0f2"],
  ["/sandbox/", "Sandbox", "#a6e07a"],
  ["/degradation/", "Tyre wear", "#e58fd8"],
  ["/track-record/", "Track record", "#a99bf2"],
  ["/methods/", "Methods", "#5ccfb4"],
] as const;

export function Header() {
  const path = usePathname() ?? "/";
  const here = (href: string) => path.startsWith(href.replace(/\/$/, ""));
  return (
    <header className="border-b border-line">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-1 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2 text-ink no-underline" aria-label="Undercut, home">
          <LogoMark />
          <span className="font-display text-3xl font-extrabold leading-none">Undercut</span>
        </Link>
        <nav aria-label="Main" className="min-w-0">
          <ul className="!mt-0 flex flex-wrap gap-x-5 gap-y-0">
            {NAV.map(([href, label, color]) => {
              const on = here(href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={on ? "page" : undefined}
                    style={{ textDecorationColor: color }}
                    className={`block py-2 text-base font-medium underline-offset-[10px] ${on ? "underline decoration-[3px]" : "text-muted no-underline hover:text-ink hover:underline hover:decoration-[3px]"}`}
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
    <footer className="mt-20 border-t border-line">
      <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-muted sm:px-6">
        <p className="!mt-0">Unofficial. Not affiliated with Formula 1, the FIA or any team.</p>
      </div>
    </footer>
  );
}
