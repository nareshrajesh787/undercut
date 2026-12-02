"use client";
import Link from "next/link";
import { LIVERIES, SideCar } from "./Cars";
import { HeroTrack } from "./Track";

export default function Hero() {
  return (
    <section aria-labelledby="hero" className="reveal relative overflow-hidden rounded-3xl border border-line bg-panel/70">
      <div className="kerb-top absolute inset-x-0 top-0" aria-hidden="true" />
      <div className="stripe-bg grid items-center gap-2 px-5 pb-2 pt-9 sm:px-9 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <p className="eyebrow">Probabilistic race strategy</p>
          <h1 id="hero" className="mt-2">
            Strategy as a <span className="text-accent">probability</span>, scored in public
          </h1>
          <p className="mt-4 max-w-xl text-lg text-muted">
            A Bayesian lap-time model, a safety-car-aware pit optimizer and forecasts that are registered before the race and
            scored afterwards. The engine also runs in your browser.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              href="/replay/"
              className="rounded-lg bg-accent px-5 py-3 font-bold text-[#0a0e1c] no-underline transition hover:-translate-y-0.5 hover:bg-[#d6ff7a] hover:text-[#0a0e1c]"
            >
              Open the replay
            </Link>
            <Link
              href="/sandbox/"
              className="rounded-lg border border-hot px-5 py-3 font-bold text-ink no-underline transition hover:-translate-y-0.5 hover:bg-hot hover:text-[#0a0e1c]"
            >
              Build your own plan
            </Link>
          </div>
        </div>
        <div className="-mx-3 sm:mx-0">
          <HeroTrack />
        </div>
      </div>
      {/* road strip with a generic car, wheels turning */}
      <div className="relative h-24 overflow-hidden border-t border-line bg-[#0a1022]" aria-hidden="true">
        <div className="absolute inset-x-0 bottom-3 h-px bg-line" />
        <svg className="absolute inset-x-0 bottom-0 h-8 w-[calc(100%+60px)]" preserveAspectRatio="none" viewBox="0 0 600 20">
          <g className="road-lines">
            {Array.from({ length: 22 }, (_, i) => (
              <rect key={i} x={i * 30} y={9} width={18} height={3} fill="#2a3668" />
            ))}
          </g>
        </svg>
        <div className="car-bob absolute bottom-3 left-1/2 w-60 -translate-x-1/2 sm:w-72">
          <SideCar livery={LIVERIES[0]} tyre="#ffb020" spinning />
        </div>
      </div>
    </section>
  );
}
