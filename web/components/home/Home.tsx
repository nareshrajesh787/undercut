"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { SceneProvider, useScene } from "../scene/SceneContext";
import { BeliefHud, ScHud, ScoreHud, WearHud } from "./Hud";
import Hero from "./Hero";
import UndercutDemo from "./UndercutDemo";
import { Beat, World, useScrolly } from "./World";
import { fmt } from "../../lib/format";
import { lapForProgress, scrollProgress } from "../../lib/scene";
import type { DegEra, LapModelRow, RaceData, SiteParams } from "../../lib/types";

export interface HomeData {
  race: RaceData;
  params: SiteParams;
  eras: DegEra[];
  lapModels: LapModelRow[];
  nRaces: number;
  nCounted: number;
}

export default function Home(props: HomeData) {
  return (
    <SceneProvider>
      <Story {...props} />
    </SceneProvider>
  );
}

function P({ children }: { children: ReactNode }) {
  return <p>{children}</p>;
}

function Story({ race, params, eras, lapModels, nRaces, nCounted }: HomeData) {
  const store = useScene();
  const scrolly = useScrolly();
  const nLaps = race.wear.length;
  const [undercutOn, setUndercutOn] = useState(false);
  const [lap, setLap] = useState(1);
  const [cutoff, setCutoff] = useState(0.5);
  const learnRef = useRef<HTMLDivElement>(null);
  const learnActive = useRef(false);

  const m1 = (c: number) => lapModels.find((r) => r.model === "M1" && r.cutoff === c)!;
  const m0b = (c: number) => lapModels.find((r) => r.model === "M0b" && r.cutoff === c)!;
  const m0 = (c: number) => lapModels.find((r) => r.model === "M0" && r.cutoff === c)!;

  const setLearnLap = useCallback(
    (l: number) => {
      setLap(l);
      store.set({ mode: "learn", sc: 0, lap: l + 0.5, hl: null, pulse: store.state.pulse + 1 });
    },
    [store],
  );

  // Scroll-linked belief: on wide screens the lap follows how far the learning text has scrolled.
  useEffect(() => {
    if (!scrolly) return;
    let raf = 0;
    const onScroll = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = learnRef.current;
        if (!el || !learnActive.current) return;
        const r = el.getBoundingClientRect();
        const l = lapForProgress(scrollProgress(r.top, r.height, window.innerHeight, 0.5), nLaps);
        setLap((cur) => {
          if (cur === l) return cur;
          store.set({ mode: "learn", lap: l + 0.5, pulse: store.state.pulse + 1 });
          return l;
        });
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => { window.removeEventListener("scroll", onScroll); cancelAnimationFrame(raf); };
  }, [scrolly, nLaps, store]);

  return (
    <>
      <World race={race}>
        <Hero race={race} />

        <Beat
          id="undercut"
          title="An undercut is an early stop that wins the place"
          hudHeight="19rem"
          onStep={() => { setUndercutOn(true); store.set({ mode: "undercut", sc: 0, lap: 14.5 }); }}
          steps={[
            <div key="a">
              <P>The car behind stops while the car ahead stays out. It runs laps on fresh tyres and, once the rival stops too, it is the one in front.</P>
              <P>The two cars on the map are the chaser and the rival. The bright stretch of road between them is the gap.</P>
            </div>,
            <div key="b">
              <h3>Move the stop</h3>
              <P>Drag the slider in the panel, or use the arrow keys. Stop earlier and the fresh tyres have more laps to work before the rival reacts. Stop too late and there is little left to gain.</P>
              <P>The demo uses fitted pace and wear from one real race. Its starting gap, tyre age and rival stop lap are assumptions, and the panel says so.</P>
            </div>,
          ]}
          hud={() => <UndercutDemo run={undercutOn} />}
        />

        <Beat
          id="wear"
          title="Tyres slow you down, and compounds differ"
          hudHeight="19rem"
          onStep={() => { store.set({ mode: "wear", sc: 0, lap: 30.5, hl: null }); }}
          steps={[
            <div key="a">
              <P>A tyre loses grip as it runs. Each lap costs a little more time than the lap before. The slope of that loss, in seconds per lap, is what the model learns for every compound.</P>
              <P>On the map, the ring round each dot fills as that car&apos;s tyre ages.</P>
            </div>,
            <div key="b">
              <P>The slope is not fixed. In 2022 to 2025 the median soft wore fastest, at {fmt(eras.find((e) => e.compound === "SOFT" && e.era === "2022-2025")?.p50)} s per lap. In 2026 the median medium ({fmt(eras.find((e) => e.compound === "MEDIUM" && e.era === "2026")?.p50)}) is steeper than the median soft ({fmt(eras.find((e) => e.compound === "SOFT" && e.era === "2026")?.p50)}).</P>
              <P><Link href="/degradation/">Compare compounds, eras and circuits.</Link></P>
            </div>,
          ]}
          hud={(a) => <WearHud eras={eras} step={a} scrolly={scrolly} />}
        />

        <Beat
          id="safety-car"
          title="A safety car changes the maths"
          hudHeight="21rem"
          onStep={(i) => { store.set({ mode: "sc", sc: i === 0 ? 0 : 1, lap: 20.5, hl: null }); }}
          steps={[
            <div key="a">
              <P>Under green, a pit stop costs {params.pit_loss_s[0]} s against cars that stay out. The model knows that figure for this circuit.</P>
            </div>,
            <div key="b">
              <P>A safety car slows every car, by {params.slowdown_s[1]} s a lap here, and bunches the field up behind it. A virtual safety car slows it by {params.slowdown_s[2]} s. The model prices a stop separately for each of the three states.</P>
              <P>For this race the exported extra cost of a stop under a safety car is {params.pit_loss_s[1]} s, and {params.pit_loss_s[2]} s under a virtual one. These two figures are still being checked, so read the bars as the model&apos;s current numbers.</P>
            </div>,
            <div key="c">
              <P>Safety cars are not a surprise to the model. It fits how often one starts on each lap from earlier races only, then picks stops that hold up if one comes. Lap 1 is the riskiest.</P>
            </div>,
          ]}
          hud={(a) => (
            <ScHud pit={params.pit_loss_s} slow={params.slowdown_s} scEntry={params.hazard.sc_entry} vscEntry={params.hazard.vsc_entry} step={scrolly ? a : 1} scrolly={scrolly} />
          )}
        />

        <Beat
          id="learn"
          title="The model learns while the race runs"
          hudHeight="19rem"
          onStep={() => { learnActive.current = true; store.set({ mode: "learn", sc: 0, hl: null, lap: lap + 0.5 }); }}
          steps={[
            <div key="a" ref={learnRef}>
              <P>Before lights out the model knows only earlier races, so it is unsure how fast tyres wear today. That doubt is the wide outline in the panel.</P>
              <P>Every clean lap adds evidence, and a ring pulses on the start line for each lap counted. The belief narrows and settles near what this race shows.</P>
              <P>A narrower belief means firmer pit advice. The update is exact, and the browser version is tested against the Python numbers.</P>
            </div>,
          ]}
          hud={() => <BeliefHud wear={race.wear} lap={lap} setLap={setLearnLap} scrolly={scrolly} />}
        />

        <Beat
          id="evidence"
          title="Does it work? Barely better than its closest rival"
          hudHeight="20rem"
          onStep={(i) => { store.set({ mode: "evidence", sc: 0, hl: null }); if (i === 1) setCutoff(0.75); if (i === 0) setCutoff(0.5); }}
          steps={[
            <div key="a">
              <P>
                Half way through a race, the model forecasts the rest. Its median remaining-time error is {fmt(m1(0.5).median_remaining_time_medae_s)} s for M1,
                {" "}{fmt(m0b(0.5).median_remaining_time_medae_s)} s for M0b and {fmt(m0(0.5).median_remaining_time_medae_s)} s for the plain baseline M0.
                Against M0b, M1 barely wins.
              </P>
            </div>,
            <div key="b">
              <P>M1 pulls ahead late. With three quarters of the race seen, M1 misses by {fmt(m1(0.75).median_remaining_time_medae_s)} s and M0b by {fmt(m0b(0.75).median_remaining_time_medae_s)} s. Its 80% interval covers {fmt(m1(0.5).pooled_coverage_80)} of laps at half distance, close to the 0.8 it promises.</P>
            </div>,
            <div key="c">
              <P>These are backtests over {nRaces} past races, not forecasts. The count of pre-registered forecasts scored so far is {nCounted}. Until a forecast is filed before a race and scored after it, none of this counts as a track record.</P>
              <P><Link href="/track-record/#gallery">See where the forecast missed most.</Link></P>
            </div>,
          ]}
          hud={() => <ScoreHud rows={lapModels} cutoff={cutoff} setCutoff={setCutoff} />}
        />
        <div className="h-16 lg:h-[40vh]" aria-hidden="true" />
      </World>
    </>
  );
}
