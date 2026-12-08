import { useState } from 'react';
import { Check, Crown } from 'lucide-react';
import { api } from '../api';
import { fmt, fmtDateTime, useLoad } from '../lib';
import { useSession } from '../session';
import { openInvoice } from '../tg';
import { Pill, Spinner, useToast } from '../ui';
import type { Plan } from '../types';

export default function Subscribe() {
  const { session, refresh } = useSession();
  const toast = useToast();
  const plans = useLoad(() => api.get<Plan[]>('/plans'), []);
  const [busyPlan, setBusyPlan] = useState<string | null>(null);
  const s = session?.subscription;

  async function pay(planId: Plan['id']) {
    setBusyPlan(planId);
    try {
      const { link } = await api.post<{ link: string }>('/subscription/invoice', { plan: planId });
      const status = await openInvoice(link);
      if (status === 'paid') {
        toast('Subscription updated. Your bonus CP coins are on the way!');
        for (let i = 0; i < 5; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          await refresh();
        }
      } else if (status !== 'cancelled') {
        toast('The payment did not go through.', 'err');
      }
    } catch (e) {
      toast((e as Error).message, 'err');
    } finally {
      setBusyPlan(null);
    }
  }

  return (
    <div className="page">
      <h1 className="h1">Subscription plans</h1>

      {s && (
        <div className="card">
          <div className="row between">
            <div className="row gap-sm">
              <span className="plan-badge sm" aria-hidden><Crown size={18} /></span>
              <div>
                <div className="muted small">Current plan</div>
                <b className="plan-name">{s.plan_name}</b>
              </div>
            </div>
            <Pill tone={s.is_paid ? 'ok' : 'muted'}>
              {s.is_paid && s.days_left != null
                ? `${s.days_left} day${s.days_left === 1 ? '' : 's'} left`
                : 'Free'}
            </Pill>
          </div>
          {s.is_paid && s.ends_at ? (
            <p className="muted small">
              Expires on <b>{fmtDateTime(s.ends_at)}</b>. Renewing or upgrading adds 30 days and credits the plan&apos;s CP coins bonus again.
            </p>
          ) : (
            <p className="muted small">
              Upgrade with Telegram Stars to register more channels, save more promos per channel, and earn CP coins bonuses on every renewal.
            </p>
          )}
        </div>
      )}

      {plans.loading ? <Spinner /> : plans.error ? (
        <p className="err-note">{plans.error}</p>
      ) : (
        <div className="stack">
          {(plans.data ?? []).map((p) => {
            const isCurrent = s?.plan === p.id;
            const blockedDowngrade = !!(s?.is_paid && p.tier > 0 && p.tier < s.tier);
            const actionLabel = isCurrent
              ? `Renew · ${fmt(p.stars)} ⭐`
              : s?.is_paid && p.tier > s.tier
                ? `Upgrade · ${fmt(p.stars)} ⭐`
                : `Subscribe · ${fmt(p.stars)} ⭐`;

            return (
              <div key={p.id} className={`card plan-option${isCurrent ? ' current' : ''}`}>
                <div className="row between wrap">
                  <div className="row gap-sm">
                    <h2 className="h2 flush">{p.name}</h2>
                    {isCurrent && <Pill tone="accent">Current plan</Pill>}
                  </div>
                  <span className="plan-price">
                    {p.stars === 0 ? 'Free' : `${fmt(p.stars)} ⭐ / 30d`}
                  </span>
                </div>

                <ul className="checks plan-features">
                  <li className="done">
                    <Check size={16} />
                    <span>Up to {p.max_channels} channel{p.max_channels === 1 ? '' : 's'}</span>
                  </li>
                  <li className="done">
                    <Check size={16} />
                    <span>{p.max_promos} promo{p.max_promos === 1 ? '' : 's'} per channel</span>
                  </li>
                  <li className="done">
                    <Check size={16} />
                    <span>
                      {fmt(p.coins_bonus)} CP coins bonus {p.one_time_bonus ? '(one-time)' : 'on every renewal'}
                    </span>
                  </li>
                </ul>

                {p.stars > 0 && (
                  blockedDowngrade ? (
                    <p className="muted small">Included while your {s?.plan_name} plan is active.</p>
                  ) : (
                    <button
                      className={`btn block ${isCurrent ? 'ghost' : 'primary'}`}
                      disabled={busyPlan !== null}
                      onClick={() => void pay(p.id)}
                    >
                      {busyPlan === p.id ? 'Opening invoice…' : actionLabel}
                    </button>
                  )
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
