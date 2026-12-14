import type { Metadata } from 'next';
import { monthLabel } from '@/lib/dates';
import { latestMonth } from '@/lib/derive';
import { getStateRows } from '@/lib/queries';
import { productCode, productFuelName } from '@/lib/products';

export const revalidate = 86400;
export const metadata: Metadata = { title: 'Data, method and limits' };

const COLUMNS: [string, string][] = [
  ['product_code', 'Fuel product code, such as PMS (petrol), AGO (diesel) or DPK (kerosene).'],
  [
    'state_code',
    'ISO 3166-2 code, e.g. NG-LA for Lagos. NG-FC is the Federal Capital Territory.',
  ],
  ['state_name', 'State name.'],
  ['zone', 'One of the six geopolitical zones.'],
  ['price_month', 'First day of the month the price refers to.'],
  ['avg_price_ngn', 'NBS average retail price in naira per litre.'],
  [
    'national_avg_ngn',
    'Mean of the 37 states that month. This equals the national figure NBS publishes.',
  ],
  [
    'vs_national_pct',
    'How far the state is above (+) or below (−) the national average, in percent.',
  ],
  [
    'mom_pct',
    'Change from the previous month, in percent. Empty if that month is missing.',
  ],
  [
    'yoy_pct',
    'Change from the same month a year earlier, in percent. Empty if missing.',
  ],
  [
    'rank_expensive',
    '1 is the most expensive state that month, 37 the cheapest.',
  ],
  ['rank_cheapest', '1 is the cheapest state that month.'],
];

export default async function DataPage({ searchParams }: { searchParams: Promise<{ product?: string }> }) {
  const product = productCode((await searchParams).product);
  const fuel = productFuelName(product);
  const month = latestMonth(await getStateRows(product));
  const repo = process.env.NEXT_PUBLIC_REPO_URL;
  const refreshed = new Date().toISOString().slice(0, 10);

  return (
    <>
      <h1>Data, method and limits</h1>
      <p className='lede'>
        Every month the National Bureau of Statistics publishes the average
        price of {fuel} for each state in a separate Excel file. This project
        collects those files and checks them, then combines them into one clean
        history.
      </p>

      <h2>Download</h2>
      <p>
        <a className='button' href={`/data/state-monthly.csv${product === 'PMS' ? '' : `?product=${product}`}`} download>
          Download all states, all months (CSV)
        </a>
      </p>
      <ul className='prose'>
        <li>
          Latest NBS report in the data:{' '}
          <strong>{month ? monthLabel(month) : 'none yet'}</strong>.
        </li>
        <li>
          This page was last refreshed on <strong>{refreshed}</strong>. It
          refreshes daily.
        </li>
        <li>
          Source: National Bureau of Statistics, Nigeria,{' '}
          <em>{product === 'AGO' ? 'Automotive Gas Oil (Diesel) Price Watch' : product === 'DPK' ? 'National Household Kerosene Price Watch' : 'Premium Motor Spirit (Petrol) Price Watch'}</em>. Cleaned and
          combined here; not affiliated with or endorsed by the NBS. Please
          credit the NBS and link back to this site if you use the data.
        </li>
        <li>
          Lines at the top of the file that start with <code>#</code> are notes.
          In pandas use <code>read_csv(url, comment=&quot;#&quot;)</code>; in R
          use <code>comment.char = &quot;#&quot;</code>.
        </li>
        {repo && (
          <li>
            Code and method: <a href={repo}>{repo.replace('https://', '')}</a>
          </li>
        )}
      </ul>

      <h2>What is in the file</h2>
      <div className='table-wrap'>
        <table>
          <thead>
            <tr>
              <th>Column</th>
              <th>Meaning</th>
            </tr>
          </thead>
          <tbody>
            {COLUMNS.map(([name, meaning]) => (
              <tr key={name}>
                <td>
                  <code>{name}</code>
                </td>
                <td style={{ whiteSpace: 'normal' }}>{meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>How it is made</h2>
      <ul className='prose'>
        <li>
          Each monthly file is saved untouched and fingerprinted, so any number
          can be traced to its source file.
        </li>
        <li>
          State names are matched to a fixed list. An unknown spelling stops the
          run instead of being guessed.
        </li>
        <li>
          Each file is checked before it is loaded: 37 states in every month,
          prices in a plausible range, and the national average must equal the
          mean of the states.
        </li>
        <li>
          Each report is kept as its own edition, so nothing is overwritten if
          NBS ever restates a number.
        </li>
        <li>
          Zone averages are computed from the states for every month, because
          NBS publishes them only for the current month, and its January 2025
          North Central figure does not match its own states.
        </li>
      </ul>

      <h2>Limits you should know about</h2>
      <ul className='prose'>
        <li>
          These are monthly averages. They do not show daily changes at the
          pump.
        </li>
        <li>
          Reports appear about a month after the month they describe, and
          sometimes later.
        </li>
        <li>
          A state average hides differences between cities and rural areas.
        </li>
        <li>
          NBS does not fully document how it samples prices, so treat the
          figures as official estimates.
        </li>
        <li>
          The national and zone figures are unweighted means of the state
          figures.
        </li>
      </ul>
    </>
  );
}
