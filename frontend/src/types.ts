export interface Promo { id?: string; image_url: string; text: string; link: string; cta: string }

export interface PublicChannel {
  id: string; title: string; username: string | null; is_private: boolean;
  subscribers: number | null; avg_views_24h: number | null; views_basis: string | null;
  niche: string | null; photo_url: string | null;
}

export interface Channel extends PublicChannel {
  tg_chat_id: number; status: 'draft' | 'pending' | 'approved' | 'declined'; mod_comment: string | null;
  bot_active: boolean; days: number[]; times: string[]; hours: number[]; max_slots: number;
  promos: Promo[]; created_at: string; owner_id?: number;
}

export interface Subscription {
  plan: 'free' | 'starter' | 'pro' | 'agency';
  plan_name: string;
  tier: number;
  is_paid: boolean;
  ends_at: string | null;
  days_left: number | null;
  max_channels: number;
  max_promos: number;
}

export interface Plan {
  id: 'free' | 'starter' | 'pro' | 'agency';
  name: string;
  tier: number;
  stars: number;
  days: number | null;
  max_channels: number;
  max_promos: number;
  coins_bonus: number;
  one_time_bonus: boolean;
}

export interface Session {
  id: number; first_name: string; username: string | null; coins: number; is_admin: boolean;
  subscription: Subscription;
}

export interface RequestItem {
  id: string; direction: 'sent' | 'received';
  status: 'pending' | 'accepted' | 'declined' | 'expired';
  campaign_status: 'scheduled' | 'starting' | 'active' | 'ending' | 'completed' | 'failed' | null;
  hours: number; cost: number; start_at: string; end_at: string; created_at: string;
  decline_reason: string | null; my_promo: Promo | null; partner_promo: Promo | null;
  my_channel: PublicChannel | null; partner_channel: PublicChannel | null; my_promos?: Promo[];
}

export interface LookupResult {
  title: string; username: string | null; is_private: boolean; subscribers: number | null;
  avg_views_24h: number | null; views_basis: string; photo_url: string | null; tg_chat_id: number;
  already_added: boolean; channel_id: string | null;
}

export interface Availability {
  target: PublicChannel;
  hours: { hours: number; price: number }[];
  promos: Promo[];
  days: { date: string; weekday: number; times: string[]; slots_used: number; slots_total: number; full: boolean }[];
}

export interface Partner { channel: PublicChannel; count: number; last_at: string; my_channel_id: string | null }
export interface LedgerRow { id: string; delta: number; kind: string; created_at: string; meta: Record<string, unknown> }
export interface BroadcastRow { id: string; text: string; status: string; send_at: string; sent: number; failed: number }

export interface Analytics {
  users: {
    total: number; new_today: number; new_month: number; free_plan: number;
    paid_active: number; starter_active: number; pro_active: number; agency_active: number;
  };
  channels: {
    connected: number; pending: number; declined: number; drafts: number; new_today: number; new_month: number;
    approved_today: number; top_niches: { niche: string; count: number }[];
  };
  promos: {
    today: number; month: number; total: number; pending: number; scheduled: number; live_now: number;
    completed_today: number; completed_month: number; failed: number; acceptance_rate: number | null;
  };
  money: { stars_total: number; stars_month: number; coins_in_circulation: number; coins_purchased: number };
}
