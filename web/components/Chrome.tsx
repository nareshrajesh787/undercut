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

export function Header({ status }: { status: string }) {
  const path = usePathname() ?? "/";
  const here = (href: string) => path.startsWith(href.replace(/\/$/, ""));
  return (
    <header className="relative z-30 border-b border-line bg-page">
      <div className="wrap flex flex-wrap items-center gap-x-7 gap-y-0 py-2">
        <Link href="/" className="flex items-center gap-2 text-ink no-underline" aria-label="Undercut, home">
          <LogoMark />
          <span className="font-display text-3xl font-extrabold leading-none">Undercut</span>
        </Link>
        <nav aria-label="Main" className="order-3 w-full min-w-0 md:order-2 md:w-auto md:flex-1">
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
        <Link href="/track-record/" className="pill ml-auto md:order-3 md:ml-0">
          <i aria-hidden="true" />
          {status}
        </Link>
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="border-t border-line bg-page">
      <div className="wrap py-8 text-sm text-muted">
        <p className="!mt-0">Unofficial. Not affiliated with Formula 1, the FIA or any team.</p>
      </div>
    </footer>
  );
}
