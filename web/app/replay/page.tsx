import type { Metadata } from "next";
import ReplayView from "../../components/ReplayView";
import { PageHead } from "../../components/ui";

export const metadata: Metadata = { title: "Race replay" };

export default function Page() {
  return (
    <>
      <PageHead eyebrow="Replay" title="Race replay">
        <p className="!mt-0">
          Pick a race and a driver, then scrub through the laps. Each lap shows what the advisor would say
          and how the wear belief tightens as clean laps come in (SPEC §10.3).
        </p>
      </PageHead>
      <ReplayView />
    </>
  );
}
