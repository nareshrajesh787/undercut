import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource/big-shoulders-display/700";
import "@fontsource/big-shoulders-display/800";
import "@fontsource/ibm-plex-sans/400";
import "@fontsource/ibm-plex-sans/500";
import "@fontsource/ibm-plex-sans/600";
import { Footer, Header } from "../components/Chrome";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Undercut", template: "%s | Undercut" },
  description: "Probabilistic race-strategy engine with an in-browser simulator and publicly scored forecasts.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Header />
        <main className="mx-auto max-w-6xl px-4 pb-8 pt-6 sm:px-6">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
