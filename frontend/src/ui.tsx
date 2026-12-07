import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react';
import { media } from './api';
import { fmtDuration } from './lib';
import { haptic } from './tg';
import type { PublicChannel } from './types';

export function Avatar({ ch, size = 44 }: { ch?: Pick<PublicChannel, 'title' | 'photo_url'> | null; size?: number }) {
  const [bad, setBad] = useState(false);
  const letter = (ch?.title ?? '?').trim().charAt(0).toUpperCase();
  return (
    <div className="avatar" style={{ width: size, height: size, fontSize: size * 0.4 }}>
      {ch?.photo_url && !bad ? <img src={media(ch.photo_url)} alt="" onError={() => setBad(true)} /> : letter}
    </div>
  );
}

export function Coin({ size = 28 }: { size?: number }) {
  return (
    <span className="coin" style={{ width: size, height: size, fontSize: size * 0.34 }} aria-hidden>
      <i>CP</i>
    </span>
  );
}

export function Spinner() {
  return <div className="spinner" role="status" aria-label="Loading" />;
}

export function Empty({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {action}
    </div>
  );
}

export function Pill({ tone = 'muted', children }: { tone?: 'ok' | 'warn' | 'bad' | 'muted' | 'accent'; children: ReactNode }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

export function Chip({ on, onClick, disabled, children }: { on?: boolean; onClick?: () => void; disabled?: boolean; children: ReactNode }) {
  return (
    <button type="button" className={`chip${on ? ' on' : ''}`} disabled={disabled}
      onClick={() => { haptic.tap(); onClick?.(); }}>
      {children}
    </button>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? 'tab on' : 'tab'}
          onClick={() => onChange(t.id)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prev; };
  }, [open]);
  if (!open) return null;
  return (
    <div className="sheet-wrap">
      <div className="scrim" onClick={onClose} />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title}>
        <div className="grab" />
        <div className="sheet-head">
          <h3>{title}</h3>
          <button className="btn ghost sm" onClick={onClose}>Close</button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </div>
  );
}

export function Countdown({ to, label }: { to: string; label: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const ms = new Date(to).getTime() - now;
  return <span className="countdown">{label} {ms <= 0 ? 'any moment now' : fmtDuration(ms)}</span>;
}

export function Stepper({ value, min, max, onChange }: { value: number; min: number; max: number; onChange: (n: number) => void }) {
  return (
    <div className="stepper">
      <button type="button" aria-label="Decrease" disabled={value <= min} onClick={() => onChange(value - 1)}>−</button>
      <span>{value}</span>
      <button type="button" aria-label="Increase" disabled={value >= max} onClick={() => onChange(value + 1)}>+</button>
    </div>
  );
}

export function PromoPreview({ promo, label }: { promo: { image_url: string; text: string; cta: string } | null; label: string }) {
  if (!promo) return null;
  return (
    <div className="promo-prev">
      <img src={promo.image_url} alt="" onError={(e) => { (e.target as HTMLImageElement).style.visibility = 'hidden'; }} />
      <div>
        <div className="muted small">{label}</div>
        <p className="clamp">{promo.text}</p>
        <span className="cta-tag">{promo.cta}</span>
      </div>
    </div>
  );
}

// ---- toast ----
type Toast = { id: number; msg: string; kind: 'ok' | 'err' };
const ToastCtx = createContext<(msg: string, kind?: 'ok' | 'err') => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((msg: string, kind: 'ok' | 'err' = 'ok') => {
    const id = Date.now() + Math.random();
    setItems((s) => [...s, { id, msg, kind }]);
    kind === 'ok' ? haptic.ok() : haptic.err();
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 3800);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">
        {items.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.msg}</div>)}
      </div>
    </ToastCtx.Provider>
  );
}
