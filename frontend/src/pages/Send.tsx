import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronRight, Search } from 'lucide-react';
import { api } from '../api';
import { fmt, localTime, useLoad, WEEKDAYS } from '../lib';
import { useSession } from '../session';
import { Avatar, Chip, Coin, Empty, Sheet, Spinner, useToast } from '../ui';
import type { Availability, Channel, PublicChannel } from '../types';

function SendSheet({ fromId, targetId, onClose }: { fromId: string; targetId: string; onClose: () => void }) {
  const { session, refresh } = useSession();
  const toast = useToast();
  const nav = useNavigate();
  const av = useLoad(() => api.get<Availability>(`/send/targets/${targetId}/availability?from_channel_id=${fromId}`), [targetId, fromId]);
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [hours, setHours] = useState(0);
  const [promo, setPromo] = useState('');
  const [busy, setBusy] = useState(false);

  const data = av.data;
  useEffect(() => { if (data?.promos.length === 1) setPromo(data.promos[0].id ?? ''); }, [data]);

  const day = data?.days.find((d) => d.date === date);
  const price = data?.hours.find((h) => h.hours === hours)?.price ?? 0;
  const short = price > (session?.coins ?? 0);
  const ready = date && time && hours && promo;

  async function send() {
    setBusy(true);
    try {
      await api.post('/requests', { from_channel_id: fromId, target_channel_id: targetId, promo_id: promo, date, time, hours });
      toast('Promo request sent');
      await refresh();
      onClose();
      nav('/promos');
    } catch (e) {
      toast((e as Error).message, 'err');
      av.reload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet open onClose={onClose} title={data?.target.title ?? 'Send promo'}>
      {av.loading && !data ? <Spinner /> : av.error ? <p className="err-note">{av.error}</p> : data && (
        data.days.length === 0 ? (
          <Empty title="No open days" text="This channel has no free times in the next two weeks." />
        ) : (
          <>
            <h4 className="label">Day</h4>
            <div className="days">
              {data.days.map((d) => (
                <button key={d.date} disabled={d.full} className={`day${date === d.date ? ' on' : ''}${d.full ? ' full' : ''}`}
                  onClick={() => { setDate(d.date); setTime(''); }}>
                  <span>{WEEKDAYS[d.weekday]}</span>
                  <b>{Number(d.date.slice(8))}</b>
                  <small>{d.full ? 'Booked' : `${d.slots_total - d.slots_used} left`}</small>
                </button>
              ))}
            </div>
            {data.days.some((d) => d.full) && (
              <p className="muted small">Days marked Booked have no free slots. Pick another day.</p>
            )}

            <h4 className="label">Duration</h4>
            <div className="chips">
              {data.hours.map((h) => (
                <Chip key={h.hours} on={hours === h.hours} onClick={() => setHours(h.hours)}>{h.hours}h · {fmt(h.price)}</Chip>
              ))}
            </div>

            <h4 className="label">Start time <span className="muted small">(your local time)</span></h4>
            {!day ? <p className="muted small">Choose a day first.</p> : (
              <div className="chips">
                {day.times.map((t) => (
                  <Chip key={t} on={time === t} onClick={() => setTime(t)}>{localTime(day.date, t)}</Chip>
                ))}
              </div>
            )}

            <h4 className="label">Promo to run</h4>
            <div className="stack">
              {data.promos.map((p) => (
                <button key={p.id} className={`promo-pick${promo === p.id ? ' on' : ''}`} onClick={() => setPromo(p.id ?? '')}>
                  <img src={p.image_url} alt="" onError={(e) => { (e.target as HTMLImageElement).style.visibility = 'hidden'; }} />
                  <span className="clamp">{p.text}</span>
                  <span className="cta-tag">{p.cta}</span>
                </button>
              ))}
            </div>

            <div className="row between summary">
              <span>Cost</span>
              <b className="row gap-sm"><Coin size={20} />{price ? fmt(price) : '—'}</b>
            </div>
            {short && <p className="err-note">You need {fmt(price - (session?.coins ?? 0))} more coins. <button className="link" onClick={() => nav('/coins')}>Top up</button></p>}
            <button className="btn primary block" disabled={!ready || short || busy} onClick={() => void send()}>Send promo request</button>
          </>
        )
      )}
    </Sheet>
  );
}

export default function SendPage() {
  const [params] = useSearchParams();
  const mine = useLoad(() => api.get<Channel[]>('/channels/mine'), []);
  const approved = (mine.data ?? []).filter((c) => c.status === 'approved');
  const [from, setFrom] = useState(params.get('from') ?? '');
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [open, setOpen] = useState<string | null>(params.get('target'));
  const nav = useNavigate();

  useEffect(() => { if (!from && approved.length) setFrom(approved[0].id); }, [approved, from]);
  useEffect(() => { const t = setTimeout(() => setDq(q), 300); return () => clearTimeout(t); }, [q]);

  const targets = useLoad(
    () => (from ? api.get<PublicChannel[]>(`/send/targets?channel_id=${from}&q=${encodeURIComponent(dq)}`) : Promise.resolve([] as PublicChannel[])),
    [from, dq],
  );
  const current = approved.find((c) => c.id === from);

  return (
    <div className="page">
      <h1 className="h1">Send a promo</h1>
      {mine.loading ? <Spinner /> : approved.length === 0 ? (
        <Empty title="No approved channel yet" text="Once a channel is approved you can send promos to others in its niche."
          action={<button className="btn primary" onClick={() => nav('/add')}>Add a channel</button>} />
      ) : (
        <>
          <div className="chips">
            {approved.map((c) => <Chip key={c.id} on={from === c.id} onClick={() => setFrom(c.id)}>{c.title}</Chip>)}
          </div>
          {current && <p className="muted small">Showing channels in {current.niche}.</p>}
          <label className="search">
            <Search size={18} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search channels" />
          </label>
          {targets.loading ? <Spinner /> : (targets.data ?? []).length === 0 ? (
            <Empty title="No channels found" text="Nobody else in this niche is open to promos right now." />
          ) : (
            <div className="stack">
              {targets.data!.map((t) => (
                <button key={t.id} className="card row gap tap" onClick={() => setOpen(t.id)}>
                  <Avatar ch={t} />
                  <div className="grow left">
                    <b>{t.title}</b>
                    <div className="muted small">{fmt(t.subscribers)} subscribers</div>
                  </div>
                  <ChevronRight size={20} className="muted" />
                </button>
              ))}
            </div>
          )}
        </>
      )}
      {open && from && <SendSheet fromId={from} targetId={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
