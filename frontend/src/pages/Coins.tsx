import { useState } from 'react';
import { api } from '../api';
import { COIN_PACK_STARS, fmt, fmtDateTime, KIND_LABELS, useLoad } from '../lib';
import { useSession } from '../session';
import { openInvoice } from '../tg';
import { Chip, Coin, Empty, Spinner, Stepper, useToast } from '../ui';
import type { LedgerRow } from '../types';

export default function Coins() {
  const { session, refresh } = useSession();
  const toast = useToast();
  const [packs, setPacks] = useState(1);
  const [busy, setBusy] = useState(false);
  const ledger = useLoad(() => api.get<LedgerRow[]>('/coins/ledger'), []);

  async function buy() {
    setBusy(true);
    try {
      const { link } = await api.post<{ link: string }>('/coins/invoice', { packs });
      const status = await openInvoice(link);
      if (status === 'paid') {
        toast('Payment received. Your coins are on the way.');
        setTimeout(() => { void refresh(); ledger.reload(); }, 2000);
      } else if (status !== 'cancelled') toast('The payment did not go through.', 'err');
    } catch (e) {
      toast((e as Error).message, 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1 className="h1">CP coins</h1>
      <div className="balance static">
        <Coin size={56} />
        <div className="grow">
          <div className="muted small">Your balance</div>
          <div className="balance-num">{fmt(session?.coins)}</div>
        </div>
      </div>

      <div className="card">
        <h2 className="h2 flush">Buy coins</h2>
        <div className="chips">
          {[1, 2, 5, 10].map((n) => <Chip key={n} on={packs === n} onClick={() => setPacks(n)}>{fmt(n * 1000)}</Chip>)}
        </div>
        <div className="row between">
          <span className="muted">Packs of 1,000</span>
          <Stepper value={packs} min={1} max={100} onChange={setPacks} />
        </div>
        <button className="btn primary block" disabled={busy} onClick={() => void buy()}>
          Pay {fmt(packs * COIN_PACK_STARS)} ⭐ for {fmt(packs * 1000)} coins
        </button>
      </div>

      <h2 className="h2">History</h2>
      {ledger.loading ? <Spinner /> : (ledger.data ?? []).length === 0 ? <Empty title="No activity yet" /> : (
        <div className="card list">
          {ledger.data!.map((r) => (
            <div key={r.id} className="row between item">
              <div>
                <div>{KIND_LABELS[r.kind] ?? r.kind}</div>
                <div className="muted small">{fmtDateTime(r.created_at)}</div>
              </div>
              <b className={r.delta > 0 ? 'plus' : 'minus'}>{r.delta > 0 ? '+' : ''}{fmt(r.delta)}</b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
