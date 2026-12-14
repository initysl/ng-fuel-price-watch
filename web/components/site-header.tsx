'use client';

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { FiActivity, FiDatabase, FiHome, FiMap } from 'react-icons/fi';
import { PiGasPumpFill } from 'react-icons/pi';
import { ThemeToggle } from '@/components/theme-toggle';
import { productCode, productLabel, productShortName } from '@/lib/products';

const navigation = [
  { href: '/', label: 'Overview', icon: FiHome },
  { href: '/zones', label: 'Zones', icon: FiMap },
  { href: '/spread', label: 'Spread', icon: FiActivity },
  { href: '/data', label: 'Data', icon: FiDatabase },
];

const COMPACT_AT = 52;
const EXPAND_AT = 16;

export function SiteHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const product = productCode(searchParams.get('product') ?? undefined);
  const [compact, setCompact] = useState(false);

  useEffect(() => {
    const updateCompact = () => {
      const scrollY = window.scrollY;
      setCompact((wasCompact) =>
        wasCompact ? scrollY > EXPAND_AT : scrollY > COMPACT_AT,
      );
    };

    updateCompact();
    window.addEventListener('scroll', updateCompact, { passive: true });
    return () => window.removeEventListener('scroll', updateCompact);
  }, []);

  return (
    <header className={`site-header${compact ? ' is-compact' : ''}`}>
      <div className='wrap'>
        <div className='brand-lockup'>
          <Link
            href={product === 'PMS' ? '/' : `/?product=${product}`}
            className='brand-mark'
            aria-label='Fuel Price Watch home'
            title='Fuel Price Watch'
          >
            <PiGasPumpFill aria-hidden='true' />
          </Link>
          <Link
            href={product === 'PMS' ? '/' : `/?product=${product}`}
            className='brand'
            aria-label='Fuel Price Watch'
            title='Fuel Price Watch'
          >
            <strong>{productShortName(product)}</strong>
            <span>PRICE WATCH</span>
          </Link>
        </div>

        <nav className='primary-nav' aria-label='Main navigation'>
          {navigation.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={`${href}${product === 'PMS' ? '' : `?product=${product}`}`}
                aria-current={active ? 'page' : undefined}
              >
                <Icon aria-hidden='true' />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className='header-tools'>
          <label className='product-select-label' htmlFor='product-select'>Fuel</label>
          <select
            id='product-select'
            className='product-select'
            aria-label='Choose fuel product'
            value={product}
            onChange={(event) => {
              const next = new URLSearchParams(searchParams.toString());
              if (event.target.value === 'PMS') next.delete('product');
              else next.set('product', event.target.value);
              const query = next.toString();
              router.push(`${pathname}${query ? `?${query}` : ''}`);
            }}
          >
            <option value='PMS'>{productLabel('PMS')}</option>
            <option value='AGO'>{productLabel('AGO')}</option>
            <option value='DPK'>{productLabel('DPK')}</option>
          </select>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
