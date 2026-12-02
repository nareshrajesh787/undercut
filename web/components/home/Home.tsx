"use client";
import { useEffect } from "react";
import NightTrack from "../scene/NightTrack";
import { SceneProvider, useScene } from "../scene/SceneContext";
import Hero from "./Hero";
import UndercutDemo from "./UndercutDemo";
import type { RaceData } from "../../lib/types";

/** The home page's dark half: the night-race hero, then the undercut demo on its own map. */
export default function HomeDark({ race }: { race: RaceData }) {
  return (
    <>
      <SceneProvider mode="field" lap={race.total_laps + 0.5}>
        <Hero race={race} />
      </SceneProvider>
      <SceneProvider mode="duel" lap={14.5}>
        <Duel race={race} />
      </SceneProvider>
    </>
  );
}

function Duel({ race }: { race: RaceData }) {
  const store = useScene();
  useEffect(() => store.set({ mode: "duel", lap: 14.5 }), [store]);
  return (
    <section id="undercut" className="wrap pb-6 pt-16" aria-labelledby="undercut-h">
      <div className="max-w-[40rem]">
        <h2 id="undercut-h" className="!mt-0">An undercut is an early stop that wins the place</h2>
        <p className="mt-3">
          The car behind stops while the car ahead stays out. It runs laps on fresh tyres and, once the rival stops too, it is the one in front.
          Move the chaser&apos;s stop and watch the gap.
        </p>
      </div>
      <div className="stage mt-6">
        <NightTrack race={race} fit="box" />
      </div>
      <div className="hud mt-3">
        <UndercutDemo />
      </div>
    </section>
  );
}
