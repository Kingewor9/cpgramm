import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Check, Circle } from 'lucide-react';
import { api } from '../api';
import { ALL_HOURS, fmt, PRICES, useLoad, utcOffsetLabel, WEEKDAYS } from '../lib';
import { useSession } from '../session';
import { confirmDialog } from '../tg';
import { Avatar, Chip, Pill, Spinner, Stepper, useToast } from '../ui';
import type { Channel, Promo } from '../types';

const TIMES = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, '0')}:00`);
const blankPromo = (): Promo => ({ image_url: '', text: '', link: '', cta: 'Join us' });

export default function ChannelSetup() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { session } = useSession();
  const load = useLoad(() => api.get<Channel>(`/channels/${id}`), [id]);
  const niches = useLoad(() => api.get<string[]>('/niches'), []);
  const sub = session?.subscription;
  const maxPromos = sub?.max_promos ?? 1;

  const [niche, setNiche] = useState('');
  const [days, setDays] = useState<number[]>([]);
  const [times, setTimes] = useState<string[]>([]);
  const [hours, setHours] = useState<number[]>([]);
  const [slots, setSlots] = useState(3);
  const [promos, setPromos] = useState<Promo[]>([]);
  const [busy, setBusy] = useState('');
  const [botMsg, setBotMsg] = useState('');

  const ch = load.data;
  useEffect(() => {
    if (!ch) return;
    setNiche(ch.niche ?? ''); setDays(ch.days); setTimes(ch.times); setHours(ch.hours);
    setSlots(ch.max_slots); setPromos(ch.promos);
  }, [ch]);

  if (load.loading && !ch) return <div className="page center"><Spinner /></div>;
  if (!ch) return <div className="page"><p className="err-note">{load.error ?? 'Channel not found.'}</p></div>;

  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const profileSaved = !!(ch.niche && ch.days.length && ch.times.length && ch.hours.length);
  const promosSaved = ch.promos.length > 0;
  const canSubmit = profileSaved && promosSaved && ch.bot_active && (ch.status === 'draft' || ch.status === 'declined');
  const profileValid = niche && days.length && times.length && hours.length;
  const setPromo = (i: number, patch: Partial<Promo>) => setPromos((p) => p.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  async function run<T>(key: string, fn: () => Promise<T>, ok?: string): Promise<T | undefined> {
    setBusy(key);
    try {
      const r = await fn();
      if (ok) toast(ok);
      return r;
    } catch (e) {
      toast((e as Error).message, 'err');
    } finally {
      setBusy('');
    }
  }

  const saveProfile = async () => {
    const r = await run('profile', () => api.put<Channel>(`/channels/${id}/profile`,
      { niche, days, times, hours, max_slots: slots }), 'Availability saved');
    if (r) load.setData(r);
  };
  const savePromos = async () => {
    const r = await run('promos', () => api.put<Channel>(`/channels/${id}/promos`, { promos }), 'Promos saved');
    if (r) load.setData(r);
  };
  const previewPromo = async (promo: Promo, index: number) => {
    await run(`preview-${index}`, () => api.post(`/channels/${id}/promos/preview`, promo), 'Preview sent to your Telegram chat');
  };
  const verify = async () => {
    const r = await run('bot', () => api.post<{ ok: boolean; reason: string }>(`/channels/${id}/verify-bot`));
    if (!r) return;
    setBotMsg(r.ok ? '' : r.reason);
    if (r.ok) { toast('Bot connected'); load.reload(); }
  };
  const submit = async () => {
    const r = await run('submit', () => api.post(`/channels/${id}/submit`), 'Submitted for review');
    if (r) load.reload();
  };
  const remove = async () => {
    if (!(await confirmDialog('Remove this channel from CP Gram?'))) return;
    const r = await run('delete', () => api.del(`/channels/${id}`), 'Channel removed');
    if (r) nav('/', { replace: true });
  };

  const linkHint = ch.is_private ? 'https://t.me/+AbCdEf…' : `https://t.me/${ch.username}  or  https://t.me/${ch.username}/123`;

  return (
    <div className="page">
      <div className="row gap">
        <Avatar ch={ch} size={52} />
        <div className="grow">
          <h1 className="h1 flush">{ch.title}</h1>
          <div className="muted small">{ch.username ? `@${ch.username}` : 'Private channel'}, {fmt(ch.subscribers)} subscribers</div>
        </div>
      </div>

      {ch.status !== 'draft' && (
        <div className={`card note ${ch.status}`}>
          <Pill tone={ch.status === 'approved' ? 'ok' : ch.status === 'pending' ? 'warn' : 'bad'}>
            {ch.status === 'approved' ? 'Approved' : ch.status === 'pending' ? 'In review' : 'Declined'}
          </Pill>
          {ch.status === 'pending' && <p>We are reviewing your channel. You will get a message when it is done.</p>}
          {ch.mod_comment && <p>Moderator note: {ch.mod_comment}</p>}
        </div>
      )}

      <section className="card">
        <h2 className="h2 flush">Niche</h2>
        <p className="muted small">You will only swap promos with channels in the same niche.</p>
        <div className="chips">
          {(niches.data ?? []).map((n) => <Chip key={n} on={niche === n} onClick={() => setNiche(n)}>{n}</Chip>)}
        </div>
      </section>

      <section className="card">
        <h2 className="h2 flush">When you accept promos</h2>
        <label className="field"><span>Days</span></label>
        <div className="chips">
          {WEEKDAYS.map((d, i) => <Chip key={d} on={days.includes(i)} onClick={() => setDays(toggle(days, i))}>{d}</Chip>)}
        </div>
        <label className="field"><span>Start times ({utcOffsetLabel() === 'UTC' ? 'UTC' : `UTC, you are ${utcOffsetLabel()}`})</span></label>
        <div className="chips">
          {TIMES.map((t) => <Chip key={t} on={times.includes(t)} onClick={() => setTimes(toggle(times, t))}>{t}</Chip>)}
        </div>
        <div className="row gap-sm">
          <button className="btn ghost sm" onClick={() => setTimes(TIMES)}>All times</button>
          <button className="btn ghost sm" onClick={() => setTimes([])}>Clear</button>
        </div>
        <label className="field"><span>Durations you accept</span></label>
        <div className="chips">
          {ALL_HOURS.map((h) => (
            <Chip key={h} on={hours.includes(h)} onClick={() => setHours(toggle(hours, h))}>{h}h · {fmt(PRICES[h])}</Chip>
          ))}
        </div>
        <div className="row between">
          <span>Max promos per day</span>
          <Stepper value={slots} min={1} max={12} onChange={setSlots} />
        </div>
        <button className="btn primary block" disabled={!profileValid || busy === 'profile'} onClick={() => void saveProfile()}>
          Save availability
        </button>
      </section>

      <section className="card">
        <h2 className="h2 flush">Your promos</h2>
        <p className="muted small">
          Save up to {maxPromos} on your {sub?.plan_name ?? 'Free Tier'} plan. You pick one each time you send or accept a request.
        </p>
        {promos.length > maxPromos && (
          <p className="err-note">
            Your {sub?.plan_name ?? 'Free Tier'} plan allows up to {maxPromos} promo{maxPromos === 1 ? '' : 's'} per channel.{' '}
            Remove extra promos or <button className="link" onClick={() => nav('/subscribe')}>upgrade your plan</button>.
          </p>
        )}
        {promos.map((p, i) => (
          <div key={p.id ?? i} className="promo-form">
            <div className="row between"><b>Promo {i + 1}</b>
              <button className="btn ghost sm" onClick={() => setPromos(promos.filter((_, j) => j !== i))}>Remove</button>
            </div>
            <label className="field"><span>Image link</span>
              <input value={p.image_url} onChange={(e) => setPromo(i, { image_url: e.target.value })} placeholder="https://…/banner.jpg" />
            </label>
            <label className="field"><span>Text ({p.text.length}/1000)</span>
              <textarea rows={4} maxLength={1000} value={p.text} onChange={(e) => setPromo(i, { text: e.target.value })} />
            </label>
            <label className="field"><span>Channel link</span>
              <input value={p.link} onChange={(e) => setPromo(i, { link: e.target.value })} placeholder={linkHint} />
            </label>
            <label className="field"><span>Button text</span>
              <input value={p.cta} maxLength={32} onChange={(e) => setPromo(i, { cta: e.target.value })} />
            </label>
            <button className="btn ghost" disabled={busy === `preview-${i}`} onClick={() => void previewPromo(p, i)}>
              {busy === `preview-${i}` ? 'Sending preview…' : 'Send preview'}
            </button>
          </div>
        ))}
        <div className="row gap-sm">
          {promos.length < maxPromos && <button className="btn ghost" onClick={() => setPromos([...promos, blankPromo()])}>Add promo</button>}
          <button className="btn primary" disabled={busy === 'promos' || promos.length === 0 || promos.length > maxPromos} onClick={() => void savePromos()}>Save promos</button>
        </div>
        {promos.length >= maxPromos && maxPromos < 5 && (
          <p className="muted small">
            Need more promos? <button className="link" onClick={() => nav('/subscribe')}>Upgrade your plan</button>
          </p>
        )}
      </section>

      <section className="card">
        <h2 className="h2 flush">Activate the bot</h2>
        <p>Add <b>@cpgramm_bot</b> to your channel as an administrator and turn on <b>Post messages</b> and <b>Delete messages</b>. Then verify.</p>
        {ch.bot_active ? <Pill tone="ok">Bot connected</Pill> : (
          <>
            <button className="btn primary block" disabled={busy === 'bot'} onClick={() => void verify()}>Verify bot</button>
            {botMsg && <p className="err-note">{botMsg}</p>}
          </>
        )}
      </section>

      <section className="card">
        <h2 className="h2 flush">Submit for review</h2>
        <ul className="checks">
          <li className={profileSaved ? 'done' : ''}>{profileSaved ? <Check size={16} /> : <Circle size={16} />} Availability saved</li>
          <li className={promosSaved ? 'done' : ''}>{promosSaved ? <Check size={16} /> : <Circle size={16} />} At least one promo saved</li>
          <li className={ch.bot_active ? 'done' : ''}>{ch.bot_active ? <Check size={16} /> : <Circle size={16} />} Bot connected</li>
        </ul>
        <button className="btn primary block" disabled={!canSubmit || busy === 'submit'} onClick={() => void submit()}>
          {ch.status === 'pending' ? 'In review' : ch.status === 'approved' ? 'Approved' : 'Submit for review'}
        </button>
      </section>

      <button className="btn danger block" disabled={busy === 'delete'} onClick={() => void remove()}>Remove channel</button>
    </div>
  );
}
