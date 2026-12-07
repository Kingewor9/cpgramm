import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { fmt } from '../lib';
import { Avatar, Spinner, useToast } from '../ui';
import type { Channel, LookupResult } from '../types';

export default function AddChannel() {
  const nav = useNavigate();
  const toast = useToast();
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<LookupResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function find() {
    setBusy(true); setError(''); setFound(null);
    try {
      setFound(await api.post<LookupResult>('/channels/lookup', { query }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function add() {
    if (!found) return;
    if (found.already_added && found.channel_id) return nav(`/setup/${found.channel_id}`);
    setBusy(true);
    try {
      const ch = await api.post<Channel>('/channels', { query: found.username ? `@${found.username}` : String(found.tg_chat_id) });
      nav(`/setup/${ch.id}`, { replace: true });
    } catch (e) {
      toast((e as Error).message, 'err');
      setBusy(false);
    }
  }

  const basis = found?.views_basis === '24h' ? 'last 24 hours' : found?.views_basis === 'last5' ? 'last 5 posts' : null;

  return (
    <div className="page">
      <h1 className="h1">Add a channel</h1>
      <div className="card">
        <label className="field">
          <span>Channel @username or ID</span>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="@mychannel or -1001234567890"
            autoCapitalize="none" autoCorrect="off" />
        </label>
        <p className="muted small">
          Private channel? Add @cpgramm_bot to it as an admin first, then enter the channel ID.
        </p>
        <button className="btn primary block" disabled={busy || query.trim().length < 3} onClick={() => void find()}>
          Find channel
        </button>
        {error && <p className="err-note">{error}</p>}
      </div>

      {busy && !found && <Spinner />}

      {found && (
        <div className="card">
          <div className="row gap">
            <Avatar ch={{ title: found.title, photo_url: found.photo_url }} size={56} />
            <div className="grow">
              <b>{found.title}</b>
              <div className="muted small">{found.username ? `@${found.username}` : 'Private channel'}</div>
            </div>
          </div>
          <div className="grid2 gap-top">
            <div className="stat"><b>{fmt(found.subscribers)}</b><span>Subscribers</span></div>
            <div className="stat">
              <b>{fmt(found.avg_views_24h)}</b>
              <span>{basis ? `Avg views, ${basis}` : 'Avg views unavailable'}</span>
            </div>
          </div>
          <button className="btn primary block" disabled={busy} onClick={() => void add()}>
            {found.already_added ? 'Open setup' : 'Add channel'}
          </button>
        </div>
      )}
    </div>
  );
}
