import { Home, Inbox, Send, Shield, Users } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { haptic } from './tg';

const items = [
  { to: '/', label: 'Home', Icon: Home, end: true },
  { to: '/send', label: 'Send', Icon: Send },
  { to: '/promos', label: 'Promos', Icon: Inbox },
  { to: '/partners', label: 'Partners', Icon: Users },
];

export default function Nav({ isAdmin }: { isAdmin: boolean }) {
  const all = isAdmin ? [...items, { to: '/admin', label: 'Admin', Icon: Shield }] : items;
  return (
    <nav className="nav" aria-label="Main">
      {all.map(({ to, label, Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={() => haptic.tap()}
          className={({ isActive }) => (isActive ? 'nav-item on' : 'nav-item')}>
          <Icon size={20} strokeWidth={2.2} />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
