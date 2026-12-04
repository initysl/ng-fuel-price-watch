import type { Metadata } from "next";
import Link from "next/link";
import { PiGasPumpFill } from "react-icons/pi";
import "@fontsource-variable/saira/wght.css";
import "@fontsource-variable/changa/wght.css";
import "@fontsource/zen-tokyo-zoo/index.css";
import "./globals.css";
import { latestMonth } from "@/lib/derive";
import { monthLabel, monthsBetween } from "@/lib/dates";
import { getStateRows } from "@/lib/queries";
import { ThemeProvider } from "@/components/theme-provider";
import { ThemeToggle } from "@/components/theme-toggle";

export const metadata: Metadata = {
  title: { default: "Nigeria Petrol Price Watch", template: "%s | Nigeria Petrol Price Watch" },
  description:
    "Average petrol prices for every Nigerian state, month by month, from the National Bureau of Statistics. Clean history, rankings and a free download.",
};

// The data changes at most monthly, so pages are built once and refreshed daily.
export const revalidate = 86400;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let latest: string | null = null;
  let dataUnavailable = false;
  try {
    latest = latestMonth(await getStateRows());
  } catch (error) {
    // Let the page-level error boundary render a retry screen if the data service is down.
    dataUnavailable = true;
    console.error("Could not load the latest report for the site header.", error);
  }
  const today = new Date().toISOString().slice(0, 10);
  // Be honest when NBS goes quiet: say so on every page.
  const stale = latest !== null && monthsBetween(latest, today) > 3;

  return (
    <html lang="en" suppressHydrationWarning>
      {/* Browser extensions can add attributes to body before React hydrates. */}
      <body suppressHydrationWarning>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
          <header className="site-header">
            <div className="wrap">
              <div className="brand-lockup">
                <Link href="/" className="brand-mark" aria-label="Nigeria Petrol Price Watch home">
                  <PiGasPumpFill aria-hidden="true" />
                </Link>
                <Link href="/" className="brand">
                  Nigeria Petrol <span>Price watch</span>
                </Link>
              </div>
              <nav className="primary-nav" aria-label="Main navigation">
                <Link href="/">Overview</Link>
                <Link href="/zones">Zones</Link>
                <Link href="/spread">Spread</Link>
                <Link href="/data">Data</Link>
              </nav>
              <ThemeToggle />
              <div className="header-status">
                <span
                  className={`live-dot${dataUnavailable ? " live-dot--offline" : ""}`}
                  aria-hidden="true"
                />
                <span>
                  {latest
                    ? `Latest report · ${monthLabel(latest)}`
                    : dataUnavailable
                      ? "Report status unavailable"
                      : "Awaiting first report"}
                </span>
              </div>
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
                An independent view of National Bureau of Statistics petrol price data. Not affiliated
                with or endorsed by the NBS.
              </p>
              <p>
                Monthly state averages, not live pump prices · Map boundaries: Natural Earth, public
                domain.
              </p>
            </div>
          </footer>
        </ThemeProvider>
      </body>
    </html>
  );
}
