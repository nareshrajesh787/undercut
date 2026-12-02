import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource/big-shoulders-display/700";
import "@fontsource/big-shoulders-display/800";
import "@fontsource/ibm-plex-sans/400";
import "@fontsource/ibm-plex-sans/500";
import "@fontsource/ibm-plex-sans/600";
import { Footer, Header } from "../components/Chrome";
import { loadSummary } from "../lib/data";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Undercut", template: "%s | Undercut" },
  description: "Probabilistic race-strategy engine with an in-browser simulator and publicly scored forecasts.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const n = loadSummary().headline.n_forecasts_counted;
  const status = n === 0 ? "No forecasts counted yet" : `${n} forecasts counted`;
  return (
    <html lang="en">
      <body>
        <Header status={status} />
        <main>{children}</main>
        <Footer />
      </body>
    </html>
  );
}
