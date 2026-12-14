import type { Metadata } from 'next';
import Link from 'next/link';
import { TrendChart } from '@/components/TrendChart';
import { monthLabel } from '@/lib/dates';
import { naira } from '@/lib/format';
import { getPersistenceRows, getSpreadRows, getStateRows } from '@/lib/queries';
import { productCode, productFuelName } from '@/lib/products';

export const revalidate = 86400;
export async function generateMetadata({ searchParams }: { searchParams: Promise<{ product?: string }> }): Promise<Metadata> {
  const fuel = productFuelName(productCode((await searchParams).product));
  return { title: `How unequal are ${fuel} prices?` };
}

export default async function Spread({ searchParams }: { searchParams: Promise<{ product?: string }> }) {
  const product = productCode((await searchParams).product);
  const fuel = productFuelName(product);
  const [spread, persistence, states] = await Promise.all([
    getSpreadRows(product),
    getPersistenceRows(product),
    getStateRows(product),
  ]);
  if (spread.length === 0)
    return <p className='lede'>No data has been loaded yet.</p>;

  const name = new Map(states.map((s) => [s.code, s.name]));
  const link = (code: string) => (
    <Link href={`/state/${code}${product === 'PMS' ? '' : `?product=${product}`}`}>{name.get(code) ?? code}</Link>
  );
  const recent = [...spread].reverse().slice(0, 12);
  const window = persistence[0]?.monthsInWindow ?? 12;
  const dear = persistence.filter((p) => p.monthsTop5 > 0).slice(0, 8);
  const cheap = [...persistence]
    .sort(
      (a, b) =>
        b.monthsBottom5 - a.monthsBottom5 || a.code.localeCompare(b.code),
    )
    .filter((p) => p.monthsBottom5 > 0)
    .slice(0, 8);

  return (
    <>
      <h1>How unequal are {fuel} prices?</h1>
      <p className='lede'>
        The gap between the most and least expensive state each month. A
        widening gap points to supply or distribution problems rather than a
        nationwide price move.
      </p>

      <TrendChart
        label='Line chart of the gap in naira between the most and least expensive state, by month'
        data={spread.map((s) => ({ month: s.month, gap: s.spread }))}
        lines={[
          {
            key: 'gap',
            label: 'Gap, most vs least expensive',
            color: 'var(--series-one)',
          },
        ]}
      />

      <h2>Most and least expensive state</h2>
      <div className='table-wrap'>
        <table>
          <thead>
            <tr>
              <th>Month</th>
              <th>Most expensive</th>
              <th className='num'>Price</th>
              <th>Cheapest</th>
              <th className='num'>Price</th>
              <th className='num'>Gap</th>
            </tr>
          </thead>
          <tbody>
            {recent.map((s) => (
              <tr key={s.month}>
                <td>{monthLabel(s.month)}</td>
                <td>{link(s.mostExpensive)}</td>
                <td className='num'>{naira(s.max)}</td>
                <td>{link(s.cheapest)}</td>
                <td className='num'>{naira(s.min)}</td>
                <td className='num'>{naira(s.spread)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>Who is consistently expensive or cheap?</h2>
      <p className='muted'>
        Months spent among the five most (or least) expensive states, out of the
        latest {window}.
      </p>
      <div className='split'>
        <div className='table-wrap'>
          <table>
            <caption>Most often among the five most expensive</caption>
            <tbody>
              {dear.map((p) => (
                <tr key={p.code}>
                  <td>{link(p.code)}</td>
                  <td className='num'>
                    {p.monthsTop5} of {p.monthsInWindow}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className='table-wrap'>
          <table>
            <caption>Most often among the five cheapest</caption>
            <tbody>
              {cheap.map((p) => (
                <tr key={p.code}>
                  <td>{link(p.code)}</td>
                  <td className='num'>
                    {p.monthsBottom5} of {p.monthsInWindow}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
