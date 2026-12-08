import { useEffect, useRef, useState } from 'react';

export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export const ALL_HOURS = [1, 2, 4, 6, 8, 12];
export const PRICES: Record<number, number> = { 1: 1000, 2: 2000, 4: 2500, 6: 3000, 8: 4000, 12: 5000 };
export const COIN_PACK_STARS = 250; // per 1,000 coins

export const fmt = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString());

export const fmtDateTime = (iso: string) =>
  new Date(iso).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

export function fmtDuration(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(h)}:${pad(m)}:${pad(s % 60)}`;
}

export function utcOffsetLabel(): string {
  const m = -new Date().getTimezoneOffset();
  if (m === 0) return 'UTC';
  const sign = m > 0 ? '+' : '-';
  const abs = Math.abs(m);
  const h = Math.floor(abs / 60);
  const mm = abs % 60;
  return `UTC${sign}${h}${mm ? ':' + String(mm).padStart(2, '0') : ''}`;
}

/** "09:00" on a UTC date -> the same moment in the viewer's local time */
export function localTime(date: string, hhmm: string): string {
  return new Date(`${date}T${hhmm}:00Z`).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export const KIND_LABELS: Record<string, string> = {
  welcome_bonus: 'Welcome bonus',
  promo_request: 'Promo request sent',
  refund: 'Refund',
  promo_accept_credit: 'Request accepted',
  promo_reward: 'Promo completed',
  coin_purchase: 'Coins purchased',
  subscription_bonus: 'Plan bonus coins',
  reversal: 'Reversal',
};

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  useEffect(() => {
    let live = true;
    setLoading(true);
    setError(null);
    fnRef
      .current()
      .then((d) => live && setData(d))
      .catch((e: Error) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, loading, error, reload: () => setTick((t) => t + 1), setData };
}
