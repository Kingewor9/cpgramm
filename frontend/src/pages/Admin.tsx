import { useState } from 'react';
import { api } from '../api';
import { fmt, fmtDateTime, useLoad } from '../lib';
import { confirmDialog } from '../tg';
import { Avatar, Empty, Pill, PromoPreview, Sheet, Spinner, Tabs, useToast } from '../ui';
import type { Analytics, BroadcastRow, Channel } from '../types';

type Tab = 'moderation' | 'broadcast' | 'analytics';

function Moderation() {
  const toast = useToast();
  const list = useLoad(() => api.get<Channel[]>('/admin/channels?status=pending'), []);
  const [target, setTarget] = useState<{ ch: Channel; approve: boolean } | null>(null);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);

  async function decide() {
    if (!target) return;
    setBusy(true);
    try {
      await api.post(`/admin/channels/${target.ch.id}/decide`, { approve: target.approve, comment });
      toast(target.approve ? 'Channel approved' : 'Channel declined');
      setTarget(null); setComment('');
      list.reload();
    } catch (e) { toast((e as Error).message, 'err'); } finally { setBusy(false); }
  }

  async function refresh(c: Channel) {
    try { await api.post(`/admin/channels/${c.id}/refresh`); list.reload(); toast('Stats refreshed'); }
    catch (e) { toast((e as Error).message, 'err'); }
  }

  if (list.loading) return <Spinner />;
  if (!list.data?.length) return <Empty title="Queue is empty" text="New channels waiting for review appear here." />;
  return (
    <div className="stack">
      {list.data.map((c) => (
        <div key={c.id} className="card">
          <div className="row gap">
            <Avatar ch={c} size={52} />
            <div className="grow">
              <b>{c.title}</b>
              <div className="muted small">{c.username ? `@${c.username}` : `ID ${c.tg_chat_id}`}</div>
            </div>
            <Pill tone="accent">{c.niche}</Pill>
          </div>
          <div className="grid2 gap-top">
            <div className="stat"><b>{fmt(c.subscribers)}</b><span>Subscribers</span></div>
            <div className="stat">
              <b>{fmt(c.avg_views_24h)}</b>
              <span>{c.views_basis === '24h' ? 'Avg views, 24h' : c.views_basis === 'last5' ? 'Avg views, last 5 posts' : 'Avg views unavailable'}</span>
            </div>
          </div>
          {c.promos.map((p, i) => <PromoPreview key={p.id ?? i} promo={p} label={`Promo ${i + 1}: ${p.link}`} />)}
          <div className="row gap-sm gap-top">
            <button className="btn primary grow" onClick={() => setTarget({ ch: c, approve: true })}>Accept</button>
            <button className="btn danger grow" onClick={() => setTarget({ ch: c, approve: false })}>Decline</button>
            <button className="btn ghost" onClick={() => void refresh(c)}>Refresh</button>
          </div>
        </div>
      ))}
      <Sheet open={!!target} onClose={() => setTarget(null)} title={target?.approve ? 'Accept channel' : 'Decline channel'}>
        <label className="field"><span>Comment for the owner</span>
          <textarea rows={3} maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)}
            placeholder={target?.approve ? 'Welcome aboard' : 'What needs to change?'} />
        </label>
        <button className={`btn block ${target?.approve ? 'primary' : 'danger'}`} disabled={comment.trim().length < 3 || busy}
          onClick={() => void decide()}>
          {target?.approve ? 'Accept channel' : 'Decline channel'}
        </button>
      </Sheet>
    </div>
  );
}

function Broadcast() {
  const toast = useToast();
  const history = useLoad(() => api.get<BroadcastRow[]>('/admin/broadcasts'), []);
  const [text, setText] = useState('');
  const [image, setImage] = useState('');
  const [ctaText, setCtaText] = useState('');
  const [ctaUrl, setCtaUrl] = useState('');
  const [when, setWhen] = useState('');
  const [busy, setBusy] = useState(false);

  async function go(mode: 'preview' | 'now' | 'schedule') {
    if (mode === 'now' && !(await confirmDialog('Send this message to every user now?'))) return;
    setBusy(true);
    try {
      await api.post('/admin/broadcast', {
        text, image_url: image || null, cta_text: ctaText || null, cta_url: ctaUrl || null, mode,
        send_at: mode === 'schedule' && when ? new Date(when).toISOString() : null,
      });
      toast(mode === 'preview' ? 'Preview sent to you' : mode === 'now' ? 'Broadcast started' : 'Broadcast scheduled');
      if (mode !== 'preview') { setText(''); setImage(''); setCtaText(''); setCtaUrl(''); setWhen(''); history.reload(); }
    } catch (e) { toast((e as Error).message, 'err'); } finally { setBusy(false); }
  }

  return (
    <>
      <div className="card">
        <label className="field"><span>Image link (optional)</span>
          <input value={image} onChange={(e) => setImage(e.target.value)} placeholder="https://…/banner.jpg" /></label>
        <label className="field"><span>Message ({text.length}/{image ? 1024 : 4096})</span>
          <textarea rows={6} value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Supports <b>bold</b>, <i>italic</i> and <a href='…'>links</a>" /></label>
        <div className="grid2">
          <label className="field"><span>Button label</span>
            <input value={ctaText} onChange={(e) => setCtaText(e.target.value)} placeholder="Open now" /></label>
          <label className="field"><span>Button link</span>
            <input value={ctaUrl} onChange={(e) => setCtaUrl(e.target.value)} placeholder="https://t.me/…" /></label>
        </div>
        <label className="field"><span>Schedule for (your local time)</span>
          <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>
        <div className="row gap-sm wrap">
          <button className="btn ghost grow" disabled={busy || !text.trim()} onClick={() => void go('preview')}>Preview</button>
          <button className="btn ghost grow" disabled={busy || !text.trim() || !when} onClick={() => void go('schedule')}>Schedule</button>
          <button className="btn primary grow" disabled={busy || !text.trim()} onClick={() => void go('now')}>Send now</button>
        </div>
      </div>
      <h2 className="h2">Recent broadcasts</h2>
      {history.loading ? <Spinner /> : (history.data ?? []).length === 0 ? <Empty title="Nothing sent yet" /> : (
        <div className="card list">
          {history.data!.map((b) => (
            <div key={b.id} className="item">
              <div className="row between">
                <Pill tone={b.status === 'done' ? 'ok' : b.status === 'sending' ? 'warn' : 'muted'}>{b.status}</Pill>
                <span className="muted small">{fmtDateTime(b.send_at)}</span>
              </div>
              <p className="clamp">{b.text}</p>
              {b.status === 'done' && <div className="muted small">{fmt(b.sent)} delivered, {fmt(b.failed)} failed</div>}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function Tile({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return <div className="stat"><b>{typeof value === 'number' ? fmt(value) : value}</b><span>{label}</span>{hint && <small>{hint}</small>}</div>;
}

function AnalyticsView() {
  const a = useLoad(() => api.get<Analytics>('/admin/analytics'), []);
  if (a.loading) return <Spinner />;
  if (!a.data) return <p className="err-note">{a.error}</p>;
  const { users, channels, promos, money } = a.data;
  return (
    <>
      <h2 className="h2">Users</h2>
      <div className="grid2">
        <Tile label="Total users" value={users.total} />
        <Tile label="New today" value={users.new_today} />
        <Tile label="New this month" value={users.new_month} />
        <Tile label="Free Tier" value={users.free_plan} />
        <Tile label="Paid active" value={users.paid_active} />
        <Tile label="Starter active" value={users.starter_active} />
        <Tile label="Pro active" value={users.pro_active} />
        <Tile label="Agency active" value={users.agency_active} />
      </div>
      <h2 className="h2">Channels</h2>
      <div className="grid2">
        <Tile label="Connected" value={channels.connected} />
        <Tile label="Waiting for review" value={channels.pending} />
        <Tile label="New today" value={channels.new_today} />
        <Tile label="New this month" value={channels.new_month} />
        <Tile label="Approved today" value={channels.approved_today} />
        <Tile label="Declined" value={channels.declined} />
      </div>
      {channels.top_niches.length > 0 && (
        <div className="card list">
          {channels.top_niches.map((n) => (
            <div key={n.niche} className="row between item"><span>{n.niche}</span><b>{n.count}</b></div>
          ))}
        </div>
      )}
      <h2 className="h2">Cross promotions</h2>
      <div className="grid2">
        <Tile label="Sent today" value={promos.today} />
        <Tile label="Sent this month" value={promos.month} />
        <Tile label="Live now" value={promos.live_now} />
        <Tile label="Scheduled" value={promos.scheduled} />
        <Tile label="Completed today" value={promos.completed_today} />
        <Tile label="Completed this month" value={promos.completed_month} />
        <Tile label="Acceptance rate" value={promos.acceptance_rate == null ? '—' : `${promos.acceptance_rate}%`} />
        <Tile label="Failed to post" value={promos.failed} />
      </div>
      <h2 className="h2">Money</h2>
      <div className="grid2">
        <Tile label="Stars earned, all time" value={money.stars_total} />
        <Tile label="Stars this month" value={money.stars_month} />
        <Tile label="Coins in circulation" value={money.coins_in_circulation} />
        <Tile label="Coins bought" value={money.coins_purchased} />
      </div>
    </>
  );
}

export default function Admin() {
  const [tab, setTab] = useState<Tab>('moderation');
  return (
    <div className="page">
      <h1 className="h1">Admin</h1>
      <Tabs<Tab> value={tab} onChange={setTab}
        tabs={[{ id: 'moderation', label: 'Moderation' }, { id: 'broadcast', label: 'Broadcast' }, { id: 'analytics', label: 'Analytics' }]} />
      {tab === 'moderation' && <Moderation />}
      {tab === 'broadcast' && <Broadcast />}
      {tab === 'analytics' && <AnalyticsView />}
    </div>
  );
}
