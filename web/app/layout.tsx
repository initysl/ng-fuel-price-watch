import type { Metadata } from "next";
import { Suspense } from "react";
import "@fontsource-variable/saira/wght.css";
import "@fontsource-variable/changa/wght.css";
import "@fontsource/zen-tokyo-zoo/index.css";
import "./globals.css";
import { latestMonth } from "@/lib/derive";
import { getStateRows } from "@/lib/queries";
import { ThemeProvider } from "@/components/theme-provider";
import { SiteHeader } from "@/components/site-header";
import { FreshnessBanner } from "@/components/freshness-banner";

export const metadata: Metadata = {
  title: {
    default: "Premium Motor Spirit Price Watch",
    template: "%s | Fuel Price Watch",
  },
  description:
    "Monthly average fuel prices for every Nigerian state, from National Bureau of Statistics reports. Explore clean history, rankings and free data downloads.",
};

// The data changes at most monthly, so pages are built once and refreshed daily.
export const revalidate = 86400;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let latestByProduct: { PMS: string | null; AGO: string | null; DPK: string | null } = {
    PMS: null, AGO: null, DPK: null,
  };
  try {
    const [pmsRows, agoRows, dpkRows] = await Promise.all([
      getStateRows("PMS"), getStateRows("AGO"), getStateRows("DPK"),
    ]);
    latestByProduct = {
      PMS: latestMonth(pmsRows), AGO: latestMonth(agoRows), DPK: latestMonth(dpkRows),
    };
  } catch (error) {
    // Keep the freshness notice quiet when the database is temporarily unavailable.
    console.error("Could not load the latest report for the freshness notice.", error);
  }
  const today = new Date().toISOString().slice(0, 10);

  return (
    <html lang="en" suppressHydrationWarning>
      {/* Browser extensions can add attributes to body before React hydrates. */}
      <body suppressHydrationWarning>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
          <Suspense fallback={null}>
            <SiteHeader />
          </Suspense>
          <Suspense fallback={null}>
            <FreshnessBanner latestByProduct={latestByProduct} today={today} />
          </Suspense>
          <main className="wrap">{children}</main>
          <footer className="site-footer">
            <div className="wrap">
              <p>
                An independent view of National Bureau of Statistics fuel price data. Not affiliated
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
