import type { Metadata } from "next";
import SandboxView from "../../components/SandboxView";
import { Accent, PageHead } from "../../components/ui";

export const metadata: Metadata = { title: "Strategy sandbox" };

export default function Page() {
  return (
    <Accent accent="#a6e07a">
      <PageHead title="Strategy sandbox">
        <p className="!mt-0">
          Build a plan and compare it with the optimal closed-loop policy. The dynamic program and the simulator run in your
          browser, in a web worker, on parameters built only from data before the race (SPEC §10.3).
        </p>
      </PageHead>
      <SandboxView />
    </Accent>
  );
}
