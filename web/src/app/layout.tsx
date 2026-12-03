import type { Metadata } from "next";
import { Hanken_Grotesk, JetBrains_Mono } from "next/font/google";
import "./globals.css";

/** Self-hosted by next/font at build time: no request to Google from visitors' browsers. */
const hanken = Hanken_Grotesk({ subsets: ["latin"], variable: "--font-hanken", display: "swap" });
const jetbrains = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "Fleet Console",
  description:
    "Simulated London home batteries on real Octopus Agile prices and weather: what a battery saves, and what forecasting costs.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${hanken.variable} ${jetbrains.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <header className="border-b border-line">
          <div className="mx-auto w-full max-w-6xl px-4 py-3 text-sm font-bold">Fleet Console</div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-10">{children}</main>
        <footer className="mx-auto w-full max-w-6xl px-4 pb-8 text-sm text-ink-2">
          <p className="border-t-2 border-rule pt-4">
            A simulation: the homes are made up from 2013 London smart-meter data (Low Carbon London). Prices (Octopus
            Agile) and weather (Open-Meteo) are real. No real customer data.
          </p>
        </footer>
      </body>
    </html>
  );
}
