'use client';

import { FiMoon, FiSun } from 'react-icons/fi';
import { useTheme } from 'next-themes';
import { useEffect, useState } from 'react';

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  const isDark = mounted && resolvedTheme === 'dark';
  const label = mounted ? (isDark ? 'Light' : 'Dark') : 'Theme';

  return (
    <button
      className='theme-toggle'
      type='button'
      aria-label={
        mounted
          ? `Switch to ${label.toLowerCase()} theme`
          : 'Change color theme'
      }
      title={
        mounted
          ? `Switch to ${label.toLowerCase()} theme`
          : 'Change color theme'
      }
      onClick={() => setTheme(isDark ? 'light' : 'dark')}
    >
      {isDark ? <FiSun aria-hidden='true' /> : <FiMoon aria-hidden='true' />}
    </button>
  );
}
