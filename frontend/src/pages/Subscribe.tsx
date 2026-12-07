import { useState } from 'react';
import { api } from '../api';
import { fmtDateTime } from '../lib';
import { useSession } from '../session';
import { openInvoice } from '../tg';
import { useToast } from '../ui';

export default function Subscribe() {
  const { session, refresh } = useSession();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const s = session?.subscription;

  async function pay() {
    setBusy(true);
    try {
      const { link } = await api.post<{ link: string }>('/subscription/invoice');
      const status = await openInvoice(link);
      if (status === 'paid') {
        toast('Subscription active. Thank you!');
        for (let i = 0; i < 5; i++) { await new Promise((r) => setTimeout(r, 1500)); await refresh(); }
      } else if (status !== 'cancelled') toast('The payment did not go through.', 'err');
    } catch (e) {
      toast((e as Error).message, 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1 className="h1">Monthly access</h1>
      <div className="card">
        <p>
          {s?.active
            ? s.in_trial ? 'You are on the free 30-day trial.' : 'Your subscription is active.'
            : 'Your access has ended.'}
          {s?.ends_at && <> {s.active ? 'It runs until' : 'It ended on'} <b>{fmtDateTime(s.ends_at)}</b>.</>}
        </p>
        <p className="muted">Each month costs 250 ⭐ and adds 20,000 CP coins to your balance. Renewing early adds 30 days to your current end date.</p>
        <button className="btn primary block" disabled={busy} onClick={() => void pay()}>Pay 250 ⭐</button>
      </div>
    </div>
  );
}
