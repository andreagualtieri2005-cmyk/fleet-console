import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fleet Console",
  description:
    "Simulated London home batteries on real Octopus Agile prices and weather: what a battery saves, and what forecasting costs.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <header className="border-b border-line bg-surface">
          <nav className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3">
            <Link href="/" className="font-semibold">
              Fleet Console
            </Link>
            <Link href="/" className="text-ink-2 hover:text-ink">
              Results
            </Link>
            <Link href="/scenarios" className="text-ink-2 hover:text-ink">
              Scenarios
            </Link>
          </nav>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>
        <footer className="border-t border-line px-4 py-6 text-center text-sm text-ink-2">
          A simulation: the homes are made up from 2013 London smart-meter data (Low Carbon London).
          Prices (Octopus Agile) and weather (Open-Meteo) are real. No real customer data.
        </footer>
      </body>
    </html>
  );
}
