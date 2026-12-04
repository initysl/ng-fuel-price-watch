/** Shapes of the rows read from the mart views. Dates are 'YYYY-MM-DD' strings. */

export type StateRow = {
  code: string; // NG-LA
  name: string;
  zone: string;
  month: string; // first day of the month the price refers to
  price: number; // NGN per litre
  national: number; // mean of the states that month
  vsNationalPct: number;
  momPct: number | null; // null when last month is missing
  yoyPct: number | null; // null when last year's month is missing
  rankExpensive: number; // 1 = most expensive
  rankCheapest: number; // 1 = cheapest
};

export type ZoneRow = {
  zone: string;
  month: string;
  price: number;
  nStates: number;
  momPct: number | null;
};

export type SpreadRow = {
  month: string;
  max: number;
  min: number;
  spread: number;
  ratio: number;
  mostExpensive: string; // state code
  cheapest: string; // state code
};

export type PersistenceRow = {
  code: string;
  name: string;
  latestMonth: string;
  monthsInWindow: number;
  monthsTop5: number;
  monthsBottom5: number;
};
