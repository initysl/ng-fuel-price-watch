'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import { FiActivity, FiDatabase, FiHome, FiMap } from 'react-icons/fi';
import { PiGasPumpFill } from 'react-icons/pi';
import { ThemeToggle } from '@/components/theme-toggle';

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
            href='/'
            className='brand-mark'
            aria-label='Premium Motor Spirit Price Watch home'
            title='Premium Motor Spirit Price Watch'
          >
            <PiGasPumpFill aria-hidden='true' />
          </Link>
          <Link
            href='/'
            className='brand'
            aria-label='Premium Motor Spirit Price Watch'
            title='Premium Motor Spirit Price Watch'
          >
            <strong>PMS</strong>
            <span>PRICE WATCH</span>
          </Link>
        </div>

        <nav className='primary-nav' aria-label='Main navigation'>
          {navigation.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? 'page' : undefined}
              >
                <Icon aria-hidden='true' />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className='header-tools'>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
