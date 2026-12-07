import { useEffect } from 'react';
import { HashRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import Nav from './Nav';
import { SessionProvider, useSession } from './session';
import { initData, wa } from './tg';
import { Spinner, ToastProvider } from './ui';
import Admin from './pages/Admin';
import AddChannel from './pages/AddChannel';
import ChannelSetup from './pages/ChannelSetup';
import Coins from './pages/Coins';
import Home from './pages/Home';
import Partners from './pages/Partners';
import Promos from './pages/Promos';
import SendPage from './pages/Send';
import Subscribe from './pages/Subscribe';

const MAIN = ['/', '/send', '/promos', '/partners', '/admin'];

function Shell() {
  const { session, loading, error, refresh } = useSession();
  const loc = useLocation();
  const navigate = useNavigate();
  const isMain = MAIN.includes(loc.pathname);

  useEffect(() => {
    const b = wa?.BackButton;
    if (!b) return;
    if (isMain) { b.hide(); return; }
    const onBack = () => navigate(-1);
    b.show();
    b.onClick(onBack);
    return () => b.offClick(onBack);
  }, [isMain, navigate]);

  if (!initData) {
    return (
      <div className="page center">
        <h1 className="h1">Open CP Gram in Telegram</h1>
        <p className="muted">This app runs inside Telegram. Open it from @cpgramm_bot.</p>
      </div>
    );
  }
  if (loading) return <div className="page center"><Spinner /></div>;
  if (error || !session) {
    return (
      <div className="page center">
        <h1 className="h1">Could not connect</h1>
        <p className="muted">{error ?? 'Please try again.'}</p>
        <button className="btn primary" onClick={() => { void refresh(); }}>Try again</button>
      </div>
    );
  }

  return (
    <>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/send" element={<SendPage />} />
        <Route path="/promos" element={<Promos />} />
        <Route path="/partners" element={<Partners />} />
        <Route path="/admin" element={session.is_admin ? <Admin /> : <Navigate to="/" replace />} />
        <Route path="/coins" element={<Coins />} />
        <Route path="/add" element={<AddChannel />} />
        <Route path="/setup/:id" element={<ChannelSetup />} />
        <Route path="/subscribe" element={<Subscribe />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      {isMain && <Nav isAdmin={session.is_admin} />}
    </>
  );
}

export default function App() {
  return (
    <HashRouter>
      <ToastProvider>
        <SessionProvider>
          <Shell />
        </SessionProvider>
      </ToastProvider>
    </HashRouter>
  );
}
