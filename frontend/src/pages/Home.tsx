import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronRight, Crown, Plus, Send, Users } from 'lucide-react';
import { api } from '../api';
import { fmt, fmtDateTime, useLoad } from '../lib';
import { useSession } from '../session';
import { Avatar, Coin, Countdown, Empty, Pill, Spinner, Tabs } from '../ui';
import type { Channel, RequestItem } from '../types';

type Tab = 'scheduled' | 'active' | 'completed';
const STATUS: Record<Channel['status'], { label: string; tone: 'ok' | 'warn' | 'bad' | 'muted' }> = {
  approved: { label: 'Live', tone: 'ok' },
  pending: { label: 'In review', tone: 'warn' },
  draft: { label: 'Finish setup', tone: 'muted' },
  declined: { label: 'Declined', tone: 'bad' },
};

function CampaignCard({ c, tab }: { c: RequestItem; tab: Tab }) {
  return (
    <div className="card row gap">
      <Avatar ch={c.partner_channel} />
      <div className="grow">
        <b>{c.partner_channel?.title ?? 'Removed channel'}</b>
        <div className="muted small">{c.hours}-hour swap with {c.my_channel?.title ?? 'your channel'}</div>
        <div className="small strong">
          {tab === 'scheduled' && <Countdown to={c.start_at} label="Starts in" />}
          {tab === 'active' && <Countdown to={c.end_at} label="Ends in" />}
          {tab === 'completed' &&
            (c.campaign_status === 'failed'
              ? 'Could not run. Coins were refunded.'
              : `Finished ${fmtDateTime(c.end_at)}`)}
        </div>
      </div>
    </div>
  );
}

export default function Home() {
  const { session } = useSession();
  const nav = useNavigate();
  const [tab, setTab] = useState<Tab>('scheduled');
  const channels = useLoad(() => api.get<Channel[]>('/channels/mine'), []);
  const campaigns = useLoad(() => api.get<RequestItem[]>(`/campaigns?status=${tab}`), [tab]);
  if (!session) return null;
  const sub = session.subscription;
  const sorted = [...(channels.data ?? [])].sort((a, b) => Number(b.status === 'approved') - Number(a.status === 'approved'));

  return (
    <div className="page">
      <header>
        <h1 className="h1">Hi, {session.first_name || 'there'}</h1>
      </header>

      <button className="balance" onClick={() => nav('/coins')}>
        <Coin size={56} />
        <div className="grow">
          <div className="muted small">CP coins</div>
          <div className="balance-num">{fmt(session.coins)}</div>
        </div>
        <span className="balance-cta">Top up <ChevronRight size={16} /></span>
      </button>

      <button className="plan-card" onClick={() => nav('/subscribe')}>
        <span className="plan-badge" aria-hidden>
          <Crown size={24} />
        </span>
        <div className="grow left">
          <div className="muted small">Subscription plan</div>
          <div className="row gap-sm wrap">
            <b className="plan-name">{sub.plan_name}</b>
            {sub.is_paid && sub.days_left != null && (
              <Pill tone="ok">{sub.days_left} day{sub.days_left === 1 ? '' : 's'} left</Pill>
            )}
          </div>
          <div className="muted small">
            {sub.max_channels} channel{sub.max_channels === 1 ? '' : 's'} · {sub.max_promos} promo{sub.max_promos === 1 ? '' : 's'} each
          </div>
        </div>
        <span className="balance-cta">{sub.is_paid ? 'Plans' : 'Upgrade'} <ChevronRight size={16} /></span>
      </button>

      <h2 className="h2">Your channels</h2>
      {channels.loading ? <Spinner /> : sorted.length === 0 ? (
        <Empty title="No channels yet" text="Add a channel to start swapping promos."
          action={<button className="btn primary" onClick={() => nav('/add')}>Add a channel</button>} />
      ) : (
        <div className="stack">
          {sorted.map((c) => (
            <button key={c.id} className="card row gap tap" onClick={() => nav(`/setup/${c.id}`)}>
              <Avatar ch={c} />
              <div className="grow left">
                <b>{c.title}</b>
                <div className="muted small">{c.niche ?? 'No niche yet'}</div>
              </div>
              <Pill tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Pill>
            </button>
          ))}
        </div>
      )}

      <div className="shortcuts">
        <button onClick={() => nav('/add')}><Plus size={20} />Add channel</button>
        <button onClick={() => nav('/send')}><Send size={20} />Send promo</button>
        <button onClick={() => nav('/partners')}><Users size={20} />Partners</button>
      </div>

      <h2 className="h2">Campaigns</h2>
      <Tabs<Tab> value={tab} onChange={setTab}
        tabs={[{ id: 'scheduled', label: 'Scheduled' }, { id: 'active', label: 'Active' }, { id: 'completed', label: 'Completed' }]} />
      {campaigns.loading ? <Spinner /> : (campaigns.data ?? []).length === 0 ? (
        <Empty title={tab === 'scheduled' ? 'Nothing scheduled' : tab === 'active' ? 'Nothing live right now' : 'No finished campaigns yet'}
          text={tab === 'scheduled' ? 'Accepted promos appear here until they go live.' : undefined} />
      ) : (
        <div className="stack">{campaigns.data!.map((c) => <CampaignCard key={c.id} c={c} tab={tab} />)}</div>
      )}
    </div>
  );
}
