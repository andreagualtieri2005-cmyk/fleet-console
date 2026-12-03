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
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-10">{children}</main>
        <footer className="mx-auto w-full max-w-6xl px-4 pb-8 text-sm text-ink-2">
          <div className="space-y-1 border-t-2 border-rule pt-4">
            <p>No real customer data.</p>
            <p className="text-xs">
              Data: household smart-meter readings from UK Power Networks&apos; Low Carbon London project, via the{" "}
              <a className="underline hover:text-ink" href="https://data.london.gov.uk/dataset/smartmeter-energy-use-data-in-london-households">
                London Datastore
              </a>{" "}
              (CC BY 4.0); weather data by{" "}
              <a className="underline hover:text-ink" href="https://open-meteo.com/">
                Open-Meteo.com
              </a>{" "}
              (CC BY 4.0); prices from the Octopus Energy public API.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
