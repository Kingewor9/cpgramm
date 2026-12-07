import { useState } from 'react';
import { api } from '../api';
import { fmt, fmtDateTime, useLoad } from '../lib';
import { useSession } from '../session';
import { Avatar, Empty, Pill, PromoPreview, Sheet, Spinner, Tabs, useToast } from '../ui';
import type { RequestItem } from '../types';

type Tab = 'pending' | 'accepted' | 'declined';

function statusPill(r: RequestItem) {
  if (r.status === 'accepted') {
    const m: Record<string, [string, 'ok' | 'warn' | 'bad' | 'muted']> = {
      scheduled: ['Scheduled', 'warn'], starting: ['Starting', 'warn'], active: ['Live', 'ok'],
      ending: ['Ending', 'ok'], completed: ['Completed', 'muted'], failed: ['Failed', 'bad'],
    };
    const [label, tone] = m[r.campaign_status ?? 'scheduled'];
    return <Pill tone={tone}>{label}</Pill>;
  }
  if (r.status === 'expired') return <Pill tone="muted">Expired</Pill>;
  if (r.status === 'declined') return <Pill tone="bad">Declined</Pill>;
  return <Pill tone="warn">Waiting</Pill>;
}

export default function Promos() {
  const { refresh } = useSession();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>('pending');
  const list = useLoad(() => api.get<RequestItem[]>(`/requests?status=${tab}`), [tab]);
  const [accepting, setAccepting] = useState<RequestItem | null>(null);
  const [declining, setDeclining] = useState<RequestItem | null>(null);
  const [promoId, setPromoId] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  async function accept() {
    if (!accepting) return;
    setBusy(true);
    try {
      await api.post(`/requests/${accepting.id}/accept`, { promo_id: promoId });
      toast(`Accepted. ${fmt(accepting.cost)} coins are credited after the promo completes.`);
      setAccepting(null); setPromoId('');
      await refresh(); list.reload();
    } catch (e) { toast((e as Error).message, 'err'); } finally { setBusy(false); }
  }

  async function decline() {
    if (!declining) return;
    setBusy(true);
    try {
      await api.post(`/requests/${declining.id}/decline`, { reason });
      toast('Request declined');
      setDeclining(null); setReason('');
      list.reload();
    } catch (e) { toast((e as Error).message, 'err'); } finally { setBusy(false); }
  }

  return (
    <div className="page">
      <h1 className="h1">Promos</h1>
      <Tabs<Tab> value={tab} onChange={setTab}
        tabs={[{ id: 'pending', label: 'Pending' }, { id: 'accepted', label: 'Accepted' }, { id: 'declined', label: 'Declined' }]} />
      {list.loading ? <Spinner /> : (list.data ?? []).length === 0 ? (
        <Empty title={`No ${tab} promos`} text={tab === 'pending' ? 'Requests you send or receive wait here until they are answered.' : undefined} />
      ) : (
        <div className="stack">
          {list.data!.map((r) => (
            <div key={r.id} className="card">
              <div className="row gap">
                <Avatar ch={r.partner_channel} />
                <div className="grow">
                  <b>{r.partner_channel?.title ?? 'Removed channel'}</b>
                  <div className="muted small">{r.direction === 'sent' ? 'You sent this' : 'They sent this to you'}</div>
                </div>
                {statusPill(r)}
              </div>
              <div className="row between gap-top small">
                <span>{fmtDateTime(r.start_at)} for {r.hours}h</span>
                <b>{r.direction === 'sent' ? `−${fmt(r.cost)} coins` : `${fmt(r.cost)} coins on completion`}</b>
              </div>
              <PromoPreview promo={r.direction === 'sent' ? r.my_promo : r.partner_promo}
                label={r.direction === 'sent' ? 'Your promo' : 'Their promo, for your channel'} />
              {r.decline_reason && <p className="muted small">Reason: {r.decline_reason}</p>}
              {r.direction === 'received' && r.status === 'pending' && (
                <div className="row gap-sm gap-top">
                  <button className="btn primary grow" onClick={() => { setAccepting(r); setPromoId(r.my_promos?.[0]?.id ?? ''); }}>Accept</button>
                  <button className="btn ghost grow" onClick={() => setDeclining(r)}>Decline</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <Sheet open={!!accepting} onClose={() => setAccepting(null)} title="Choose your promo">
        <p className="muted small">This promo will run on {accepting?.partner_channel?.title}. You receive {fmt(accepting?.cost)} coins after it completes.</p>
        <div className="stack">
          {(accepting?.my_promos ?? []).map((p) => (
            <button key={p.id} className={`promo-pick${promoId === p.id ? ' on' : ''}`} onClick={() => setPromoId(p.id ?? '')}>
              <img src={p.image_url} alt="" onError={(e) => { (e.target as HTMLImageElement).style.visibility = 'hidden'; }} />
              <span className="clamp">{p.text}</span>
              <span className="cta-tag">{p.cta}</span>
            </button>
          ))}
        </div>
        <button className="btn primary block" disabled={!promoId || busy} onClick={() => void accept()}>Accept request</button>
      </Sheet>

      <Sheet open={!!declining} onClose={() => setDeclining(null)} title="Decline request">
        <label className="field"><span>Reason</span>
          <textarea rows={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Tell them why" />
        </label>
        <button className="btn danger block" disabled={reason.trim().length < 3 || busy} onClick={() => void decline()}>Decline request</button>
      </Sheet>
    </div>
  );
}
