import type { Metadata } from "next";
import type { ReactNode } from "react";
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
        <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
