import type { Metadata } from "next";
import SandboxView from "../../components/SandboxView";

export const metadata: Metadata = { title: "Strategy sandbox" };

export default function Page() {
  return (
    <>
      <h1>Strategy sandbox</h1>
      <p className="text-muted">
        Build a plan and compare it with the optimal closed-loop policy. The dynamic program and the simulator run in your
        browser, in a web worker, on parameters built only from data before the race (SPEC §10.3).
      </p>
      <div className="mt-4">
        <SandboxView />
      </div>
    </>
  );
}
