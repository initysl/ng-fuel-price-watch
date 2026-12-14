'use client';

import { useSearchParams } from 'next/navigation';
import { monthLabel, monthsBetween } from '@/lib/dates';
import { productCode } from '@/lib/products';

export function FreshnessBanner({
  latestByProduct,
  today,
}: {
  latestByProduct: { PMS: string | null; AGO: string | null; DPK: string | null };
  today: string;
}) {
  const searchParams = useSearchParams();
  const product = productCode(searchParams.get('product') ?? undefined);
  const latest = latestByProduct[product];
  if (!latest || monthsBetween(latest, today) <= 3) return null;

  return (
    <div className='banner' role='status'>
      <div className='wrap'>
        The latest {product} report is for <strong>{monthLabel(latest)}</strong>. NBS has not
        published a newer one yet, so the figures below are not current.
      </div>
    </div>
  );
}
