import type { Metadata } from "next";
import ReplayView from "../../components/ReplayView";

export const metadata: Metadata = { title: "Race replay" };

export default function Page() {
  return (
    <>
      <h1>Race replay</h1>
      <p className="text-muted">
        Pick a race and a driver, then scrub through the laps. Each lap shows what the advisor would say
        and how the wear belief tightens as clean laps come in (SPEC §10.3).
      </p>
      <div className="mt-4">
        <ReplayView />
      </div>
    </>
  );
}
