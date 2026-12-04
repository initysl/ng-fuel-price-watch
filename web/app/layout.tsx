import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import { latestMonth } from "@/lib/derive";
import { monthLabel, monthsBetween } from "@/lib/dates";
import { getStateRows } from "@/lib/queries";

export const metadata: Metadata = {
  title: { default: "Nigeria Petrol Price Watch", template: "%s | Nigeria Petrol Price Watch" },
  description:
    "Average petrol prices for every Nigerian state, month by month, from the National Bureau of Statistics. Clean history, rankings and a free download.",
};

// The data changes at most monthly, so pages are built once and refreshed daily.
export const revalidate = 86400;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const latest = latestMonth(await getStateRows());
  const today = new Date().toISOString().slice(0, 10);
  // Be honest when NBS goes quiet: say so on every page.
  const stale = latest !== null && monthsBetween(latest, today) > 3;

  return (
    <html lang="en">
      <body>
        <header className="site-header">
          <div className="wrap">
            <Link href="/" className="brand">
              Nigeria Petrol <span>Price Watch</span>
            </Link>
            <nav aria-label="Main">
              <Link href="/">Overview</Link>
              <Link href="/zones">Zones</Link>
              <Link href="/spread">Spread</Link>
              <Link href="/data">Data</Link>
            </nav>
          </div>
        </header>
        {stale && latest && (
          <div className="banner" role="status">
            <div className="wrap">
              The latest NBS report is for <strong>{monthLabel(latest)}</strong>. NBS has not
              published a newer one yet, so the figures below are not current.
            </div>
          </div>
        )}
        <main className="wrap">{children}</main>
        <footer className="site-footer">
          <div className="wrap">
            <p>
              Price data: National Bureau of Statistics, Nigeria, PMS Price Watch. This project is
              not affiliated with or endorsed by the NBS.
            </p>
            <p>
              State figures are monthly averages and official estimates, not pump prices. Map
              boundaries: Natural Earth (public domain).
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
