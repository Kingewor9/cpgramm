import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { fmt, fmtDateTime, useLoad } from '../lib';
import { Avatar, Empty, Spinner } from '../ui';
import type { Partner } from '../types';

export default function Partners() {
  const nav = useNavigate();
  const list = useLoad(() => api.get<Partner[]>('/partners'), []);
  return (
    <div className="page">
      <h1 className="h1">Partners</h1>
      {list.loading ? <Spinner /> : (list.data ?? []).length === 0 ? (
        <Empty title="No partners yet" text="Channels you finish a promo with show up here so you can book them again quickly." />
      ) : (
        <div className="stack">
          {list.data!.map((p) => (
            <div key={p.channel.id} className="card row gap">
              <Avatar ch={p.channel} />
              <div className="grow">
                <b>{p.channel.title}</b>
                <div className="muted small">{fmt(p.channel.subscribers)} subscribers</div>
                <div className="muted small">{p.count} promo{p.count === 1 ? '' : 's'} together, last {fmtDateTime(p.last_at)}</div>
              </div>
              <button className="btn primary sm" disabled={!p.my_channel_id}
                onClick={() => nav(`/send?from=${p.my_channel_id}&target=${p.channel.id}`)}>
                Promote again
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
