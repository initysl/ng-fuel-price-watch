import type { Metadata } from "next";
import "@fontsource-variable/saira/wght.css";
import "@fontsource-variable/changa/wght.css";
import "@fontsource/zen-tokyo-zoo/index.css";
import "./globals.css";
import { latestMonth } from "@/lib/derive";
import { monthLabel, monthsBetween } from "@/lib/dates";
import { getStateRows } from "@/lib/queries";
import { ThemeProvider } from "@/components/theme-provider";
import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: {
    default: "Premium Motor Spirit Price Watch",
    template: "%s | PMS Price Watch",
  },
  description:
    "Average petrol prices for every Nigerian state, month by month, from the National Bureau of Statistics. Clean history, rankings and a free download.",
};

// The data changes at most monthly, so pages are built once and refreshed daily.
export const revalidate = 86400;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let latest: string | null = null;
  try {
    latest = latestMonth(await getStateRows());
  } catch (error) {
    // Keep the freshness notice quiet when the database is temporarily unavailable.
    console.error("Could not load the latest report for the freshness notice.", error);
  }
  const today = new Date().toISOString().slice(0, 10);
  // Be honest when NBS goes quiet: say so on every page.
  const stale = latest !== null && monthsBetween(latest, today) > 3;

  return (
    <html lang="en" suppressHydrationWarning>
      {/* Browser extensions can add attributes to body before React hydrates. */}
      <body suppressHydrationWarning>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
          <SiteHeader />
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
