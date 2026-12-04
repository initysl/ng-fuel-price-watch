import { describe, expect, it } from "vitest";

// Checks a running site. Skipped unless SMOKE_URL is set, so `npm test` stays offline.
//   SMOKE_URL=http://localhost:3000 npm test
//   SMOKE_URL=https://your-site.vercel.app npm test
const base = process.env.SMOKE_URL?.replace(/\/$/, "");

async function get(path: string) {
  const res = await fetch(`${base}${path}`);
  // React separates adjacent text nodes with <!-- -->; drop those so text reads as a person sees it.
  const text = (await res.text()).replaceAll("<!-- -->", "");
  return { status: res.status, headers: res.headers, text };
}

describe.skipIf(!base)("the running site", () => {
  it("home shows the latest national average and a map of all 37 states", async () => {
    const { status, text } = await get("/");

    expect(status).toBe(200);
    expect(text).toMatch(/National average, [A-Z][a-z]{2} \d{4}/);
    expect(text).toMatch(/₦[\d,]+\.\d{2}/);
    expect(text.match(/<path /g)).toHaveLength(37); // one per state, drawn on the server
  });

  it("a state page shows that state's price and rank", async () => {
    const { status, text } = await get("/state/NG-LA");

    expect(status).toBe(200);
    expect(text).toContain("Petrol price in Lagos");
    expect(text).toContain("of 37");
  });

  it("an unknown state is a 404", async () => {
    expect((await get("/state/NG-ZZ")).status).toBe(404);
  });

  it.each(["/zones", "/spread", "/data"])("%s loads", async (path) => {
    expect((await get(path)).status).toBe(200);
  });

  it("the CSV downloads with notes, a header and whole months of 37 states", async () => {
    const { status, headers, text } = await get("/data/state-monthly.csv");
    const lines = text.split("\n").filter((l) => l && !l.startsWith("#"));
    const [header, ...rows] = lines;

    expect(status).toBe(200);
    expect(headers.get("content-type")).toContain("text/csv");
    expect(headers.get("content-disposition")).toContain("ng-petrol-prices-by-state-");
    expect(text.startsWith("# ")).toBe(true); // source and date notes come first
    expect(header.split(",").slice(0, 5)).toEqual([
      "product_code", "state_code", "state_name", "zone", "price_month",
    ]);
    expect(rows.length).toBeGreaterThan(0);
    expect(rows.length % 37).toBe(0); // 37 states in every month
  });
});
