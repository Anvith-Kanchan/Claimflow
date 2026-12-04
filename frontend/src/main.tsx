import React, { useEffect, useState } from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import ThemeToggle from './ThemeToggle';
import SettlementAuditLauncher from './SettlementAuditLauncher';
import { getToken } from './api';
import './styles.css';
import './theme.css';

function ClaimFlowRoot() {
  const [authenticated, setAuthenticated] = useState(Boolean(getToken()));

  useEffect(() => {
    const syncAuth = () => setAuthenticated(Boolean(getToken()));
    window.addEventListener('claimflow:auth-change', syncAuth);
    return () => window.removeEventListener('claimflow:auth-change', syncAuth);
  }, []);

  return (
    <>
      <App />
      <ThemeToggle />
      {authenticated && <SettlementAuditLauncher />}
    </>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><ClaimFlowRoot /></React.StrictMode>,
);
