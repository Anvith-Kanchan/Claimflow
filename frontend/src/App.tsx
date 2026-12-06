import './styles.css';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import {
  Activity, ArrowRight, Check, CheckCircle2,
  ChevronDown, Clock3, FileCheck2, FileText, Filter,
  LayoutDashboard, LogOut, Menu, Plus, Search, ShieldCheck, X,
} from 'lucide-react';
import { ApiError, api, saveToken } from './api';
import type { Claim, ClaimHistoryEvent, ClaimStatus, PaginatedClaims, Policy, User, SettlementAuditInput, SettlementAuditResult } from './types';
import SettlementAuditLauncher from './SettlementAuditLauncher';

const currency = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const dateFormatter = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
const statusLabels: Record<ClaimStatus, string> = {
  submitted: 'Submitted',
  under_review: 'Under review',
  approved: 'Approved',
  rejected: 'Rejected',
  settled: 'Settled',
};

function formatDate(value: string) {
  const dateOnlyParts = value.split('-').map(Number);
  const isDateOnly = value.length === 10 && dateOnlyParts.length === 3
    && Number.isInteger(dateOnlyParts[0]) && Number.isInteger(dateOnlyParts[1]) && Number.isInteger(dateOnlyParts[2])
    && value[4] === '-' && value[7] === '-';
  const parsed = isDateOnly
    ? new Date(dateOnlyParts[0], dateOnlyParts[1] - 1, dateOnlyParts[2])
    : new Date(value);
  return dateFormatter.format(parsed);
}

function localDateInputValue(value = new Date()) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function createIdempotencyKey() {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi?.randomUUID) return cryptoApi.randomUUID();

  const bytes = new Uint8Array(16);
  if (cryptoApi?.getRandomValues) cryptoApi.getRandomValues(bytes);
  else bytes.forEach((_value, index) => { bytes[index] = Math.floor(Math.random() * 256); });
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function StatusBadge({ status }: { status: ClaimStatus }) {
  return <span className={`status-badge status-${status}`}><span className="status-dot" />{statusLabels[status]}</span>;
}

function Brand({ compact = false }: { compact?: boolean }) {
  return <div className={`brand ${compact ? 'brand-compact' : ''}`}>
    <div className="brand-mark"><ShieldCheck size={19} strokeWidth={2.4} /></div>
    {!compact && <div className="brand-name">claim<span>flow</span></div>}
  </div>;
}

function LoginScreen({ onLogin }: { onLogin: (email: string, password: string) => Promise<void> }) {
  const [email, setEmail] = useState('alex@claimflow.demo');
  const [password, setPassword] = useState('Customer123!');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await onLogin(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setBusy(false);
    }
  };

  const enterDemo = async (role: 'customer' | 'admin') => {
    const credentials = role === 'admin'
      ? { email: 'admin@claimflow.demo', password: 'Admin123!' }
      : { email: 'alex@claimflow.demo', password: 'Customer123!' };
    setBusy(true);
    setError('');
    try {
      await onLogin(credentials.email, credentials.password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to enter the demo.');
    } finally {
      setBusy(false);
    }
  };

  return <main className="login-page">
    <section className="login-story">
      <div className="story-top"><Brand /><span className="story-kicker">Motor claims / Evidence record 01</span></div>
      <div className="story-content">
        <div className="eyebrow"><span className="eyebrow-rule" /> ClaimFlow Lens</div>
        <h1>A settlement<br /><em>should add up.</em></h1>
        <p>Bring the garage invoice, surveyor assessment and insurer payment into one review. Trace each amount to its source before drawing a conclusion.</p>
        <div className="story-proof"><div className="proof-icon"><Check size={16} /></div><div><strong>Source first. Arithmetic second.</strong><span>Extraction is a draft. The evidence and decision remain yours to verify.</span></div></div>
      </div>
      <div className="story-bottom"><span>Motor own-damage claims</span><span>CF / 001</span></div>
      <figure className="story-photo">
        <img
          src="https://images.pexels.com/photos/8986070/pexels-photo-8986070.jpeg?cs=srgb&dl=pexels-artempodrez-8986070.jpg&fm=jpg"
          alt="A mechanic inspecting a white SUV raised on a lift inside an auto repair workshop"
          fetchPriority="high"
          decoding="async"
        />
        <figcaption><span>Workshop inspection / illustrative</span><a href="https://www.pexels.com/photo/a-mechanic-inspecting-a-vehicle-8986070/" target="_blank" rel="noreferrer">Photo by Artem Podrez / Pexels</a></figcaption>
      </figure>
    </section>
    <section className="login-panel">
      <div className="login-panel-inner">
        <div className="mobile-brand"><Brand /></div>
        <div className="login-heading"><span className="eyebrow">Workspace access</span><h2>Sign in</h2><p>Use your ClaimFlow demo account to continue.</p></div>
        <form className="login-form" onSubmit={submit}>
          <label>Email address<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" required /></label>
          <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" required /></label>
          {error && <div className="form-error"><X size={15} />{error}</div>}
          <button className="button button-primary button-full" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Continue to workspace'} <ArrowRight size={17} /></button>
        </form>
        <div className="demo-divider"><span />Seeded demonstration accounts<span /></div>
        <div className="demo-buttons">
          <button type="button" className="demo-button" onClick={() => void enterDemo('customer')} disabled={busy}><span className="demo-avatar avatar-customer">AM</span><span><strong>Enter customer demo</strong><small>Sample claims and settlement records</small></span><ArrowRight size={16} /></button>
          <button type="button" className="demo-button" onClick={() => void enterDemo('admin')} disabled={busy}><span className="demo-avatar avatar-admin">ML</span><span><strong>Enter admin demo</strong><small>Claim review and status controls</small></span><ArrowRight size={16} /></button>
        </div>
        <p className="login-footnote">Uses fictional seeded data · No live insurer or payment connection</p>
      </div>
    </section>
  </main>;
}

function StatCard({ icon, label, value, hint, tone }: { icon: ReactNode; label: string; value: string; hint: string; tone: string }) {
  return <article className="stat-card">
    <div className={`stat-icon ${tone}`}>{icon}</div>
    <div className="stat-label">{label}</div>
    <div className="stat-value">{value}</div>
    <div className="stat-hint">{hint}</div>
  </article>;
}

function EmptyState({ onCreate, isAdmin }: { onCreate?: () => void; isAdmin: boolean }) {
  return <div className="empty-state">
    <div className="empty-icon"><FileText size={24} /></div>
    <h3>No claims found</h3>
    <p>{isAdmin ? 'There are no claims matching the current filters.' : 'When you submit a claim, its progress will appear here.'}</p>
    {onCreate && <button className="button button-primary" onClick={onCreate}><Plus size={16} /> Submit a claim</button>}
  </div>;
}

function ClaimTable({ claims, isAdmin, onSelect, onCreate }: {
  claims: Claim[]; isAdmin: boolean; onSelect: (claim: Claim) => void; onCreate?: () => void;
}) {
  if (claims.length === 0) return <EmptyState onCreate={onCreate} isAdmin={isAdmin} />;
  return <div className="table-wrap">
    <table className="claims-table">
      <thead><tr><th>Claim details</th>{isAdmin && <th>Customer</th>}<th>Incident date</th><th>Claim amount</th><th>Status</th><th /></tr></thead>
      <tbody>{claims.map(claim => <tr key={claim.id} onClick={() => onSelect(claim)} tabIndex={0} onKeyDown={e => e.key === 'Enter' && onSelect(claim)}>
        <td><div className="claim-id">{claim.claim_number}</div><div className="claim-policy">Policy {claim.policy_number}</div></td>
        {isAdmin && <td><div className="customer-cell">{claim.customer?.name || 'Customer'}</div><div className="claim-policy">{claim.customer?.email}</div></td>}
        <td className="muted-cell">{formatDate(claim.incident_date)}</td>
        <td className="amount-cell">{currency.format(claim.claim_amount)}</td>
        <td><StatusBadge status={claim.status} /></td>
        <td><button className="icon-button row-arrow" aria-label={`View ${claim.claim_number}`} onClick={e => { e.stopPropagation(); onSelect(claim); }}><ArrowRight size={17} /></button></td>
      </tr>)}</tbody>
    </table>
  </div>;
}

function CreateClaimModal({ policies, onClose, onCreated }: {
  policies: Policy[]; onClose: () => void; onCreated: (claim: Claim) => void;
}) {
  const [policyNumber, setPolicyNumber] = useState(policies[0]?.policy_number || '');
  const [incidentDate, setIncidentDate] = useState('');
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const idempotency = useRef<{ signature: string; key: string } | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const payload = {
        policy_number: policyNumber,
        incident_date: incidentDate,
        claim_amount: Number(amount),
        description: description.trim(),
      };
      const signature = JSON.stringify(payload);
      if (!idempotency.current || idempotency.current.signature !== signature) {
        idempotency.current = { signature, key: createIdempotencyKey() };
      }
      const response = await api.createClaim(payload, idempotency.current.key);
      onCreated(response.item);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit claim.');
    } finally {
      setBusy(false);
    }
  };

  return <div className="modal-backdrop" role="presentation" onMouseDown={e => e.target === e.currentTarget && onClose()}>
    <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="new-claim-title">
      <div className="modal-header"><div><span className="eyebrow">NEW REQUEST</span><h2 id="new-claim-title">Submit a claim</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19} /></button></div>
      <p className="modal-intro">Share a few details about the incident. You can track the claim as it moves through review.</p>
      <form onSubmit={submit} className="claim-form">
        <label>Policy<select value={policyNumber} onChange={e => setPolicyNumber(e.target.value)} required>{policies.map(policy => <option key={policy.id} value={policy.policy_number}>{policy.policy_number} · {policy.policy_type}</option>)}</select></label>
        <div className="form-grid"><label>Incident date<input type="date" value={incidentDate} max={localDateInputValue()} onChange={e => setIncidentDate(e.target.value)} required /></label><label>Claim amount (₹)<input type="number" min="1" step="0.01" value={amount} onChange={e => setAmount(e.target.value)} placeholder="e.g. 25000" required /></label></div>
        <label>What happened?<textarea value={description} onChange={e => setDescription(e.target.value)} minLength={20} maxLength={2000} rows={4} placeholder="Describe the incident and the damage (20–2,000 characters)…" required /></label>
        <div className="form-foot"><span>{description.length}/2,000 characters</span><span>Amounts are checked against policy coverage.</span></div>
        {error && <div className="form-error"><X size={15} />{error}</div>}
        <div className="modal-actions"><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button type="submit" className="button button-primary" disabled={busy || !policies.length}>{busy ? 'Submitting…' : 'Submit claim'} <ArrowRight size={16} /></button></div>
      </form>
    </section>
  </div>;
}

function ClaimDetail({ claim, user, history, onClose, onStatusUpdated }: {
  claim: Claim; user: User; history: ClaimHistoryEvent[]; onClose: () => void; onStatusUpdated: (claim: Claim) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [showReject, setShowReject] = useState(false);
  const [preSettlementReview, setPreSettlementReview] = useState<{
    input: SettlementAuditInput;
    result: SettlementAuditResult;
  } | null>(null);
  const [reviewAcknowledged, setReviewAcknowledged] = useState(false);
  const [reviewOverrideNote, setReviewOverrideNote] = useState('');
  const isAdmin = user.role === 'admin';
  const reviewFlags = preSettlementReview?.result.flags.filter(flag => flag.severity === 'review' || flag.severity === 'warning') || [];
  const reviewNeedsAcknowledgement = reviewFlags.length > 0;
  const canMarkSettled = Boolean(preSettlementReview) && (
    !reviewNeedsAcknowledgement || (reviewAcknowledged && reviewOverrideNote.trim().length >= 20)
  );

  const updateStatus = async (nextStatus: ClaimStatus) => {
    setBusy(true);
    setError('');
    try {
      const statusNote = nextStatus === 'settled' ? reviewOverrideNote.trim() || note : note;
      const response = await api.updateStatus(
        claim.id,
        nextStatus,
        statusNote,
        nextStatus === 'settled' && preSettlementReview ? {
          settlement_review: preSettlementReview.input,
          settlement_review_acknowledged: reviewAcknowledged,
        } : {},
      );
      onStatusUpdated(response.item);
      setNote('');
      setShowReject(false);
      setPreSettlementReview(null);
      setReviewAcknowledged(false);
      setReviewOverrideNote('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update claim.');
    } finally {
      setBusy(false);
    }
  };

  return <div className="drawer-backdrop" role="presentation" onMouseDown={e => e.target === e.currentTarget && onClose()}>
    <aside className="detail-drawer" role="dialog" aria-modal="true" aria-labelledby="detail-title">
      <div className="drawer-top"><span className="eyebrow">CLAIM DETAILS</span><button className="icon-button" onClick={onClose} aria-label="Close details"><X size={19} /></button></div>
      <div className="detail-heading"><div><div className="detail-id">{claim.claim_number}</div><h2 id="detail-title">{currency.format(claim.claim_amount)}</h2><div className="detail-subtitle">Policy {claim.policy_number} · {claim.policy_type}</div></div><StatusBadge status={claim.status} /></div>
      {claim.customer && <div className="detail-customer"><span className="detail-customer-avatar">{claim.customer.name.split(' ').map(part => part[0]).slice(0, 2).join('')}</span><div><strong>{claim.customer.name}</strong><small>{claim.customer.email}</small></div></div>}
      <div className="detail-section"><div className="section-title">Incident information</div><div className="detail-grid"><div><span>Incident date</span><strong>{formatDate(claim.incident_date)}</strong></div><div><span>Submitted</span><strong>{formatDate(claim.created_at)}</strong></div></div><p className="incident-description">{claim.description}</p></div>
      <div className="detail-section settlement-lens-section">
        <div className="section-title">Settlement transparency</div>
        <p className="incident-description">Compare the final garage bill, assessment, deductions and insurer payout for this claim.</p>
        <SettlementAuditLauncher
          key={claim.id}
          initialClaim={claim}
          embedded
          onReviewComplete={isAdmin && claim.status === 'approved' ? (input, result) => {
            setPreSettlementReview({ input, result });
            setReviewAcknowledged(false);
            setReviewOverrideNote('');
          } : undefined}
          onDraftChange={isAdmin && claim.status === 'approved' ? () => {
            setPreSettlementReview(null);
            setReviewAcknowledged(false);
            setReviewOverrideNote('');
          } : undefined}
        />
      </div>
      <div className="detail-section"><div className="section-title">Activity history <span>{history.length} events</span></div>
        <div className="timeline">{history.map((event, index) => <div className="timeline-item" key={event.id}><div className={`timeline-marker ${index === history.length - 1 ? 'timeline-current' : ''}`}><Check size={12} /></div><div className="timeline-content"><div className="timeline-title">{statusLabels[event.to_status]}</div><div className="timeline-meta">{event.actor} · {formatDate(event.created_at)}</div>{event.note && <p>{event.note}</p>}</div></div>)}</div>
      </div>
      {isAdmin && claim.status !== 'rejected' && claim.status !== 'settled' && <div className="admin-actions"><div className="section-title">Review actions</div>
        {claim.status === 'submitted' && <button className="button button-primary button-full" disabled={busy} onClick={() => updateStatus('under_review')}>Start review <ArrowRight size={16} /></button>}
        {claim.status === 'under_review' && <><button className="button button-primary button-full" disabled={busy} onClick={() => updateStatus('approved')}>Approve claim <CheckCircle2 size={16} /></button>{!showReject ? <button className="button button-danger button-full" disabled={busy} onClick={() => setShowReject(true)}>Reject claim</button> : <div className="reject-box"><label>Rejection reason<textarea rows={3} minLength={10} value={note} onChange={e => setNote(e.target.value)} placeholder="Explain why this claim is being rejected…" /></label><div className="reject-actions"><button className="button button-secondary" onClick={() => { setShowReject(false); setNote(''); }}>Cancel</button><button className="button button-danger" disabled={busy || note.trim().length < 10} onClick={() => updateStatus('rejected')}>Confirm rejection</button></div></div>}</>}
        {claim.status === 'approved' && <div className="pre-settlement-gate">
          <div className="section-title">Pre-settlement guardrail</div>
          {!preSettlementReview ? <p>Run Settlement Lens above. ClaimFlow rechecks the figures before this claim can be marked as settled.</p> : <>
            <div className={reviewNeedsAcknowledgement ? 'pre-settlement-result pre-settlement-review' : 'pre-settlement-result'}>
              <strong>{reviewNeedsAcknowledgement ? `${reviewFlags.length} item(s) need acknowledgement` : 'No review / warning flags from the entered figures'}</strong>
              <span>{preSettlementReview.result.flags.map(flag => flag.title).join(' · ')}</span>
            </div>
            {reviewNeedsAcknowledgement && <>
              <label className="pre-settlement-ack"><input type="checkbox" checked={reviewAcknowledged} onChange={event => setReviewAcknowledged(event.target.checked)} /><span>I reviewed these findings and am explicitly acknowledging the unresolved items before proceeding.</span></label>
              <label className="audit-label">Reason for overriding the review flags (minimum 20 characters)
                <textarea rows={3} maxLength={500} value={reviewOverrideNote} onChange={event => setReviewOverrideNote(event.target.value)} placeholder="Record why the claim can be settled despite the flagged items, or what supporting evidence was checked…" />
              </label>
            </>}
          </>}
          <button className="button button-primary button-full" disabled={busy || !canMarkSettled} onClick={() => updateStatus('settled')}>Mark as settled <CheckCircle2 size={16} /></button>
          <small>The API reruns the deterministic checks and records an override reason in claim history when findings need acknowledgement.</small>
        </div>}
        {error && <div className="form-error"><X size={15} />{error}</div>}
      </div>}
      <div className="drawer-footer"><ShieldCheck size={15} /> Claim updates are recorded in the activity history.</div>
    </aside>
  </div>;
}

function Dashboard({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [activeView, setActiveView] = useState<'overview' | 'claims'>('overview');
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [searchValue, setSearchValue] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [selectedClaim, setSelectedClaim] = useState<Claim | null>(null);
  const [history, setHistory] = useState<ClaimHistoryEvent[]>([]);
  const [page, setPage] = useState(1);
  const [pagination, setPagination] = useState<PaginatedClaims['pagination']>({ page: 1, per_page: 50, total: 0, pages: 0 });
  const [mobileMenu, setMobileMenu] = useState(false);
  const isAdmin = user.role === 'admin';

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [claimResponse, policyResponse] = await Promise.all([
        api.claims({ status: statusFilter, q: search, page, per_page: 50 }),
        api.policies(),
      ]);
      setClaims(claimResponse.items);
      setPagination(claimResponse.pagination);
      setPolicies(policyResponse.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        saveToken(null);
        onLogout();
        return;
      }
      setLoadError(err instanceof Error ? err.message : 'Unable to load the dashboard.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search, page, onLogout]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!selectedClaim) {
      setHistory([]);
      return;
    }
    api.history(selectedClaim.id).then(response => setHistory(response.items)).catch(() => setHistory([]));
  }, [selectedClaim?.id]);

  const stats = useMemo(() => ({
    total: pagination.total,
    pending: claims.filter(c => c.status === 'submitted' || c.status === 'under_review').length,
    approved: claims.filter(c => c.status === 'approved' || c.status === 'settled').length,
    settled: claims.filter(c => c.status === 'settled').reduce((sum, c) => sum + c.claim_amount, 0),
  }), [claims, pagination.total]);

  const submitSearch = (event: FormEvent) => {
    event.preventDefault();
    setSearch(searchValue.trim());
    setPage(1);
    setActiveView('claims');
  };

  const handleCreated = (claim: Claim) => {
    setShowCreate(false);
    setSelectedClaim(claim);
    void load();
  };

  const handleStatusUpdated = (updated: Claim) => {
    setClaims(current => current.map(claim => claim.id === updated.id ? updated : claim));
    setSelectedClaim(updated);
    api.history(updated.id).then(response => setHistory(response.items)).catch(() => undefined);
  };

  return <div className="app-shell">
    <aside className={`sidebar ${mobileMenu ? 'sidebar-open' : ''}`}>
      <div className="sidebar-brand"><Brand /><span className="brand-edition">Motor claims / India</span><button className="icon-button mobile-close" onClick={() => setMobileMenu(false)} aria-label="Close navigation"><X size={18} /></button></div>
      <div className="workspace-label">Workspace</div>
      <nav className="side-nav" aria-label="Workspace">
        <button className={activeView === 'overview' ? 'nav-item active' : 'nav-item'} onClick={() => { setActiveView('overview'); setMobileMenu(false); }}><LayoutDashboard size={17} />Overview</button>
        <button className={activeView === 'claims' ? 'nav-item active' : 'nav-item'} onClick={() => { setActiveView('claims'); setMobileMenu(false); }}><FileCheck2 size={17} />{isAdmin ? 'Claim register' : 'My claims'}<span className="nav-count">{pagination.total}</span></button>
      </nav>
      <div className="sidebar-note">
        <span className="sidebar-note-rule" />
        <span className="sidebar-note-label">A better paper trail</span>
        <p>Every figure should lead back to a source. Every decision should leave a record.</p>
      </div>
      <div className="sidebar-spacer" />
      <div className="sidebar-status"><span className="sidebar-status-dot" />Demo environment <span>·</span> No live insurer connection</div>
      <div className="sidebar-user"><div className={`user-avatar ${isAdmin ? 'user-admin' : ''}`}>{user.name.split(' ').map(part => part[0]).slice(0, 2).join('')}</div><div className="user-meta"><strong>{user.name}</strong><span>{isAdmin ? 'Claims reviewer' : 'Policyholder'}</span></div><button className="icon-button logout-button" onClick={onLogout} aria-label="Sign out"><LogOut size={17} /></button></div>
    </aside>
    {mobileMenu && <button className="mobile-scrim" onClick={() => setMobileMenu(false)} aria-label="Close navigation" />}
    <main className="main-area">
      <header className="topbar">
        <div className="topbar-left"><button className="icon-button mobile-menu-button" onClick={() => setMobileMenu(true)} aria-label="Open navigation"><Menu size={20} /></button><div className="breadcrumb"><span>ClaimFlow</span><span className="breadcrumb-slash">/</span><strong>{activeView === 'overview' ? 'Overview' : isAdmin ? 'Claim register' : 'My claims'}</strong></div></div>
        <div className="topbar-right"><div className="environment-pill"><span />Sandbox data</div><div className="topbar-avatar">{user.name.split(' ').map(part => part[0]).slice(0, 2).join('')}</div></div>
      </header>
      <div className="page-content">
        <section className="page-heading">
          <div className="page-heading-copy"><div className="eyebrow">{isAdmin ? 'Operations desk / Motor own damage' : 'Policyholder desk / Motor own damage'}</div><h1>{activeView === 'overview' ? (isAdmin ? 'Claims desk' : `Good to see you, ${user.name.split(' ')[0]}`) : (isAdmin ? 'Claim register' : 'Your claims')}</h1><p>{isAdmin ? 'A working view of incoming claims, decisions and settlement records.' : 'The documents, status and activity linked to your motor claims.'}</p></div>
          {!isAdmin && <button className="button button-primary" onClick={() => setShowCreate(true)}><Plus size={16} /> Open a claim</button>}
        </section>
        {loadError && <div className="error-banner"><Activity size={17} /><span>{loadError}</span><button onClick={() => void load()}>Retry</button></div>}
        {activeView === 'overview' && <>
          <section className="stats-grid" aria-label="Claim summary">
            <StatCard icon={<FileText size={18} />} label="Claims on file" value={String(stats.total)} hint={isAdmin ? 'Across the register' : 'Linked to your account'} tone="stat-quiet" />
            <StatCard icon={<Clock3 size={18} />} label="Needs attention" value={String(stats.pending)} hint="Submitted or under review" tone="stat-warm" />
            <StatCard icon={<CheckCircle2 size={18} />} label="Approved / settled" value={String(stats.approved)} hint="Recorded outcomes" tone="stat-positive" />
            <StatCard icon={<Activity size={18} />} label="Settled value" value={currency.format(stats.settled)} hint="Across settled claims" tone="stat-ink" />
          </section>
          <section className="ledger-note">
            <figure className="ledger-note-photo">
              <img
                src="https://images.pexels.com/photos/8986069/pexels-photo-8986069.jpeg?cs=srgb&dl=pexels-artempodrez-8986069.jpg&fm=jpg"
                alt="A mechanic checks the underside of a vehicle with a work light"
                loading="lazy"
                decoding="async"
              />
              <figcaption>Workshop context · not claim evidence</figcaption>
            </figure>
            <div className="ledger-note-copy"><div className="ledger-note-mark"><ShieldCheck size={17} /></div><strong>Evidence before conclusion</strong><p>Extraction prepares a draft. Source checks, arithmetic and policy wording still need a human review.</p></div>
            <span className="ledger-note-index">CF / 01</span>
          </section>
        </>}
        <section className="claims-section">
          <div className="section-toolbar">
            <div><div className="section-overline">{activeView === 'overview' ? 'Latest activity' : 'All recorded requests'}</div><h2>{activeView === 'overview' ? 'Recent claims' : 'Claim register'}</h2><p>{isAdmin ? 'Select a record to inspect documents, amounts and the review history.' : 'Select a record to follow its status and review history.'}</p></div>
            <div className="toolbar-actions">
              <form className="search-box" onSubmit={submitSearch}><Search size={16} /><input value={searchValue} onChange={e => setSearchValue(e.target.value)} placeholder="Find a claim" aria-label="Search claims" /><button type="submit" aria-label="Apply search"><ArrowRight size={15} /></button></form>
              <div className="filter-select"><Filter size={15} /><select value={statusFilter} onChange={e => { setStatusFilter(e.target.value); setPage(1); setActiveView('claims'); }} aria-label="Filter by status"><option value="all">Every status</option><option value="submitted">Submitted</option><option value="under_review">Under review</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="settled">Settled</option></select><ChevronDown size={14} /></div>
            </div>
          </div>
          {loading ? <div className="loading-state"><div className="spinner" />Loading claim records…</div> : <ClaimTable claims={activeView === 'overview' ? claims.slice(0, 5) : claims} isAdmin={isAdmin} onSelect={setSelectedClaim} onCreate={!isAdmin ? () => setShowCreate(true) : undefined} />}
          {!loading && activeView === 'claims' && pagination.pages > 1 && <div className="pagination-controls"><span>Page {pagination.page} of {pagination.pages} · {pagination.total} records</span><div><button className="button button-secondary" disabled={page <= 1 || loading} onClick={() => setPage(current => Math.max(1, current - 1))}>Previous</button><button className="button button-secondary" disabled={page >= pagination.pages || loading} onClick={() => setPage(current => Math.min(pagination.pages, current + 1))}>Next</button></div></div>}
          {!loading && activeView === 'overview' && claims.length > 5 && <button className="view-all-button" onClick={() => setActiveView('claims')}>Open claim register <ArrowRight size={15} /></button>}
        </section>
        {!isAdmin && <section className="policy-card"><div className="policy-card-icon"><ShieldCheck size={18} /></div><div className="policy-card-copy"><strong>Policies on file</strong><span>{policies.length ? `${policies.length} policy linked to your account` : 'No active policies found'}</span></div><div className="policy-list">{policies.map(policy => <div className="policy-pill" key={policy.id}><span>{policy.policy_number}</span><small>{currency.format(policy.coverage_amount)} cover</small></div>)}</div></section>}
        <footer className="page-footer"><span>ClaimFlow · Independent demonstration project</span><span><ShieldCheck size={13} /> Sample records only — not an insurer decision system</span></footer>
      </div>
    </main>
    {showCreate && <CreateClaimModal policies={policies} onClose={() => setShowCreate(false)} onCreated={handleCreated} />}
    {selectedClaim && <ClaimDetail claim={selectedClaim} user={user} history={history} onClose={() => setSelectedClaim(null)} onStatusUpdated={handleStatusUpdated} />}
  </div>;
}
 
export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);

  useEffect(() => {
    // Try the HttpOnly cookie session first; development can still use the bearer-token fallback.
    api.me().then(response => setUser(response.user)).catch(() => saveToken(null)).finally(() => setCheckingSession(false));
  }, []);

  const handleLogin = async (email: string, password: string) => {
    const response = await api.login(email, password);
    saveToken(response.access_token);
    setUser(response.user);
  };

  const handleLogout = useCallback(() => {
    void api.logout().catch(() => undefined).finally(() => {
      saveToken(null);
      setUser(null);
    });
  }, []);

  if (checkingSession) return <div className="full-loading"><div className="spinner" />Opening your workspace…</div>;
  if (!user) return <LoginScreen onLogin={handleLogin} />;
  return <Dashboard user={user} onLogout={handleLogout} />;
}
