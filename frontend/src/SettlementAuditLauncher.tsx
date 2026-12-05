import { useEffect, useMemo, useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertCircle, ArrowRight, CheckCircle2, ClipboardCopy, FileSearch,
  Info, Plus, ShieldCheck, Trash2, TriangleAlert, X,
} from 'lucide-react';
import { api, ApiError } from './api';
import type { Claim, SettlementAuditInput, SettlementAuditResult } from './types';
import './settlement.css';
import EscalationPack from './EscalationPack';
import SettlementDocumentExtractor from './SettlementDocumentExtractor';

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
});

const deductionTypes = [
  { value: 'depreciation', label: 'Depreciation' },
  { value: 'compulsory_deductible', label: 'Compulsory deductible' },
  { value: 'voluntary_deductible', label: 'Voluntary deductible' },
  { value: 'consumables', label: 'Consumables' },
  { value: 'betterment', label: 'Betterment' },
  { value: 'salvage', label: 'Salvage value' },
  { value: 'gst_tax_adjustment', label: 'GST / tax adjustment' },
  { value: 'idv_pro_rata', label: 'IDV / pro-rata adjustment' },
  { value: 'labour_painting_rate_cap', label: 'Labour / painting rate cap' },
  { value: 'other', label: 'Other' },
] as const;

type DeductionDraft = { id: number; type: string; amount: string; reason: string; policy_clause: string };

const sampleDeductions: DeductionDraft[] = [
  { id: 1, type: 'depreciation', amount: '5200', reason: 'Depreciation applied to replacement parts', policy_clause: '' },
  { id: 2, type: 'compulsory_deductible', amount: '1000', reason: 'Compulsory deductible', policy_clause: '' },
  { id: 3, type: 'consumables', amount: '1300', reason: 'Consumables not admitted', policy_clause: '' },
];

function numberValue(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function buildExplanationRequest(result: SettlementAuditResult, claimNumber: string) {
  const totals = result.totals;
  const lines = [
    `Subject: Request for itemised explanation – motor claim ${claimNumber}`,
    '',
    `I am requesting a written, item-wise explanation of the settlement for claim ${claimNumber}.`,
    '',
    `Garage invoice: ${currency.format(numberValue(totals.garage_invoice))}`,
    `Surveyor-assessed amount: ${currency.format(numberValue(totals.surveyor_assessed))}`,
    `Actual payout: ${currency.format(numberValue(totals.actual_payout))}`,
    `Deductions entered: ${currency.format(numberValue(totals.itemised_deductions))}`,
    `Calculated payout after deductions: ${currency.format(numberValue(totals.calculated_payout))}`,
    `Excess deductions over assessment: ${currency.format(numberValue(totals.excess_deductions))}`,
    `Unreconciled difference: ${currency.format(Math.abs(numberValue(totals.unexplained_difference)))}`,
    '',
    'Please provide:',
    ...result.questions_to_ask.map((question, index) => `${index + 1}. ${question}`),
    '',
    'Please identify the applicable policy/add-on clause and provide the calculation or surveyor note supporting each deduction or reduction.',
    '',
    'Regards,',
    '[Policyholder name]',
  ];
  return lines.join('\n');
}

function SeverityIcon({ severity }: { severity: string }) {
  if (severity === 'warning') return <AlertCircle size={17} />;
  if (severity === 'review') return <TriangleAlert size={17} />;
  return <Info size={17} />;
}

type Scenario = 'zero-dep' | 'gap' | 'repudiation';

export default function SettlementAuditLauncher({ initialClaim, embedded = false, onReviewComplete }: {
  initialClaim?: Claim;
  embedded?: boolean;
  onReviewComplete?: (payload: SettlementAuditInput, result: SettlementAuditResult) => void;
} = {}) {
  const [open, setOpen] = useState(false);
  const [claims, setClaims] = useState<Claim[]>(initialClaim ? [initialClaim] : []);
  const [claimsLoading, setClaimsLoading] = useState(false);
  const [claimsLoaded, setClaimsLoaded] = useState(Boolean(initialClaim));
  const [claimsError, setClaimsError] = useState('');
  const [claimId, setClaimId] = useState(initialClaim ? String(initialClaim.id) : '');
  const [invoice, setInvoice] = useState(initialClaim ? String(initialClaim.claim_amount) : '42500');
  const [assessed, setAssessed] = useState(initialClaim ? '' : '36400');
  const [payout, setPayout] = useState(initialClaim ? '' : '28900');
  const [deductions, setDeductions] = useState<DeductionDraft[]>(initialClaim ? [] : sampleDeductions);
  const [zeroDep, setZeroDep] = useState(false);
  const [consumablesCover, setConsumablesCover] = useState(false);
  const [engineProtect, setEngineProtect] = useState(false);
  const [result, setResult] = useState<SettlementAuditResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const listedClaim = useMemo(() => claims.find(claim => String(claim.id) === claimId), [claims, claimId]);
  const selectedClaim = initialClaim ?? listedClaim;

  useEffect(() => {
    if (initialClaim) {
      setClaims([initialClaim]);
      setClaimId(String(initialClaim.id));
      setClaimsLoaded(true);
      return;
    }
    if (!open || claimsLoaded || claimsLoading) return;
    setClaimsLoading(true);
    api.claims().then(response => {
      setClaims(response.items);
      setClaimsError('');
    }).catch(err => setClaimsError(err instanceof Error ? err.message : 'Unable to load claims.'))
      .finally(() => { setClaimsLoading(false); setClaimsLoaded(true); });
  }, [open, claimsLoaded, claimsLoading, initialClaim]);

  useEffect(() => {
    if (initialClaim) return;
    if (!claimId && claims[0]) setClaimId(String(claims[0].id));
  }, [claims, claimId, initialClaim]);

  const buildPayload = (): SettlementAuditInput => ({
    garage_invoice: invoice,
    assessed_amount: assessed,
    actual_payout: payout,
    deductions: deductions.map(({ type, amount, reason, policy_clause }) => ({ type, amount, reason, policy_clause })),
    policy_add_ons: [
      ...(zeroDep ? ['zero_depreciation'] : []),
      ...(consumablesCover ? ['consumables_cover'] : []),
      ...(engineProtect ? ['engine_protect'] : []),
    ],
  });

  const executeAudit = async (payload: SettlementAuditInput) => {
    if (!selectedClaim) {
      setError('Select one of your claims before running the review.');
      return;
    }
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const response = await api.auditSettlement(selectedClaim.id, payload);
      setResult(response.item);
      onReviewComplete?.(payload, response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to run the settlement review.');
    } finally {
      setBusy(false);
    }
  };

  const loadPreset = async (scenario: Scenario) => {
    const nextDeductions = scenario === 'repudiation'
      ? []
      : sampleDeductions.map(item => ({ ...item }));
    const nextPayout = scenario === 'gap' ? '27000' : scenario === 'repudiation' ? '0' : '28900';
    const nextZeroDep = scenario === 'zero-dep';

    setInvoice('42500');
    setAssessed('36400');
    setPayout(nextPayout);
    setDeductions(nextDeductions);
    setZeroDep(nextZeroDep);
    setConsumablesCover(false);
    setEngineProtect(false);
    setCopied(false);

    await executeAudit({
      garage_invoice: '42500',
      assessed_amount: '36400',
      actual_payout: nextPayout,
      deductions: nextDeductions.map(({ type, amount, reason, policy_clause }) => ({ type, amount, reason, policy_clause })),
      policy_add_ons: nextZeroDep ? ['zero_depreciation'] : [],
    });
  };

  const runAudit = async (event: FormEvent) => {
    event.preventDefault();
    await executeAudit(buildPayload());
  };

  const applyExtraction = (draft: {
    garage_invoice?: string;
    assessed_amount?: string;
    actual_payout?: string;
    deductions: Array<{ type: string; amount: string; reason: string; policy_clause: string }>;
  }) => {
    if (draft.garage_invoice) setInvoice(draft.garage_invoice);
    if (draft.assessed_amount) setAssessed(draft.assessed_amount);
    if (draft.actual_payout) setPayout(draft.actual_payout);
    if (draft.garage_invoice || draft.assessed_amount || draft.actual_payout) setDeductions(
      draft.deductions.map((item, index) => ({ id: index + 1, ...item })),
    );
    setResult(null);
  };

  const copyRequest = async () => {
    if (!result || !selectedClaim) return;
    try {
      await navigator.clipboard.writeText(buildExplanationRequest(result, selectedClaim.claim_number));
      setCopied(true);
    } catch {
      setError('Clipboard access was blocked. Select and copy the request manually.');
    }
  };

  return <>
    <button type="button" className={embedded ? 'button button-secondary audit-inline-launcher' : 'audit-launcher'} onClick={() => setOpen(true)}><FileSearch size={16} /><span>{embedded ? 'Open Settlement Lens' : 'Settlement clarity'}</span></button>
    {open && <div className="audit-overlay" role="presentation" onMouseDown={event => event.target === event.currentTarget && setOpen(false)}>
      <section className="audit-dialog" role="dialog" aria-modal="true" aria-labelledby="audit-dialog-title">
        <header className="audit-dialog-header"><div><span className="eyebrow">CLAIMFLOW LENS</span><h2 id="audit-dialog-title">Settlement clarity</h2></div><button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label="Close settlement review"><X size={19} /></button></header>
        {claimsLoading && <div className="audit-load-state">Loading your claims…</div>}
        {claimsError && <div className="audit-error"><AlertCircle size={16} />{claimsError}<button type="button" className="audit-retry" onClick={() => { setClaimsError(''); setClaimsLoaded(false); }}>Retry</button></div>}
        {!claimsLoading && !claims.length && <div className="audit-inline-warning">No claims are available for this account yet. Submit a demo claim first, then reopen Settlement clarity.</div>}
        {claims.length > 0 && <section className="audit-workspace">
    <div className="audit-intro-card">
      <div className="audit-intro-icon"><FileSearch size={21} /></div>
      <div>
        <div className="audit-kicker">CLAIMFLOW LENS ․ MOTOR CLAIMS</div>
        <h2>Make every rupee explainable.</h2>
        <p>Compare the garage invoice, surveyor assessment, deductions and payout. Find gaps that deserve a clear, clause-specific explanation.</p><div className="audit-sample-disclaimer">Quick scenarios use fictional figures. Replace every value with your settlement documents before relying on a review.</div>
      </div>
      <div className="audit-preset-row" aria-label="Fictional demo scenarios">
        <button type="button" onClick={() => void loadPreset('zero-dep')} disabled={busy}>Zero-Dep depreciation dispute</button>
        <button type="button" onClick={() => void loadPreset('gap')} disabled={busy}>Unexplained ₹1,900 gap</button>
        <button type="button" onClick={() => void loadPreset('repudiation')} disabled={busy}>Unexplained total repudiation</button>
      </div>
    </div>

    <div className="audit-grid">
      <form className="audit-form-card" onSubmit={runAudit}>
        <div className="audit-card-heading"><div><span className="eyebrow">01 / SETTLEMENT INPUTS</span><h3>What happened to the payout?</h3></div><span className="audit-step-pill">Your figures</span></div>
        {selectedClaim && <SettlementDocumentExtractor claimId={selectedClaim.id} onApply={applyExtraction} />}
        {!initialClaim && <label className="audit-label">Claim to review
          <select value={claimId} onChange={event => { setClaimId(event.target.value); setResult(null); }} required>
            {claims.map(claim => <option key={claim.id} value={claim.id}>{claim.claim_number} • {claim.policy_number}</option>)}
          </select>
        </label>}
        { !claims.length && <div className="audit-inline-warning">Submit or load a demo claim first. This review is attached to a claim you own.</div>}
        <div className="audit-number-grid">
          <label className="audit-label">Garage invoice (₹)<input type="number" min="0.01" step="0.01" value={invoice} onChange={event => { setInvoice(event.target.value); setResult(null); }} required /></label>
          <label className="audit-label">Surveyor assessment (₹)<input type="number" min="0" step="0.01" value={assessed} onChange={event => { setAssessed(event.target.value); setResult(null); }} required /></label>
          <label className="audit-label">Actual insurer payout (₹)<input type="number" min="0" step="0.01" value={payout} onChange={event => { setPayout(event.target.value); setResult(null); }} required /></label>
        </div>

        <div className="audit-subheading"><div><strong>Itemised deductions</strong><span>Enter each amount shown in the settlement statement.</span></div><button type="button" className="audit-add-button" onClick={() => setDeductions(current => [...current, { id: Math.max(0, ...current.map(item => item.id)) + 1, type: 'other', amount: '', reason: '', policy_clause: '' }])}><Plus size={15} /> Add line</button></div>
        <div className="audit-deductions">
          {deductions.map((item, index) => <div className="audit-deduction-row" key={item.id}>
            <div className="audit-deduction-top"><span>Deduction {index + 1}</span><button type="button" className="audit-remove-button" aria-label={`Remove deduction ${index + 1}`} onClick={() => { setDeductions(current => current.filter(row => row.id !== item.id)); setResult(null); }}><Trash2 size={14} /></button></div>
            <div className="audit-deduction-fields">
              <label className="audit-label">Type<select value={item.type} onChange={event => updateDeduction(item.id, 'type', event.target.value)}>{deductionTypes.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
              <label className="audit-label">Amount (₹)<input type="number" min="0" step="0.01" value={item.amount} onChange={event => updateDeduction(item.id, 'amount', event.target.value)} placeholder="0" required /></label>
            </div>
            <div className="audit-deduction-fields audit-explanation-fields">
              <label className="audit-label">Reason shown by insurer<input value={item.reason} onChange={event => updateDeduction(item.id, 'reason', event.target.value)} placeholder="e.g. depreciation on plastic parts" /></label>
              <label className="audit-label">Policy clause reference<input value={item.policy_clause} onChange={event => updateDeduction(item.id, 'policy_clause', event.target.value)} placeholder="e.g. Section I, clause 2" /></label>
            </div>
          </div>)}
           {!deductions.length && <div className="audit-empty-lines">No deductions entered. Add a line if the insurer has withheld an amount.</div>}
        </div>

        <div className="audit-subheading audit-cover-heading"><div><strong>What add-ons are on your policy?</strong><span>Select only what your policy schedule actually shows.</span></div></div>
        <div className="audit-addon-list">
          <label><input type="checkbox" checked={zeroDep} onChange={event => { setZeroDep(event.target.checked); setResult(null); }} /><span><strong>Zero Depreciation</strong><small>Nil depreciation / bumper-to-bumper add-on</small></span></label>
          <label><input type="checkbox" checked={consumablesCover} onChange={event => { setConsumablesCover(event.target.checked); setResult(null); }} /><span><strong>Consumables Cover</strong><small>Cover for eligible consumables, subject to policy terms</small></span></label>
          <label><input type="checkbox" checked={engineProtect} onChange={event => { setEngineProtect(event.target.checked); setResult(null); }} /><span><strong>Engine Protect</strong><small>Specified engine / gearbox damage, subject to the endorsement's conditions</small></span></label>
        </div>
        {error && <div className="audit-error"><AlertCircle size={16} />{error}</div>}
        <div className="audit-form-footer"><span>Calculations run on the server. No claim status is changed.</span><button className="button button-primary" disabled={busy || !claims.length}>{busy ? 'Reviewing…' : 'Run settlement review'} <ArrowRight size={16} /></button></div>
      </form>

      <aside className="audit-results-card">
        {!result ? <div className="audit-empty-result"><div className="audit-empty-result-icon"><FileSearch size={25} /></div><span className="eyebrow">02 / REVIEW RESULTS</span><h3>Your settlement picture will appear here.</h3><p>Run the review to reconcile the numbers and surface missing explanations or add-on/deduction combinations worth checking.</p><div className="audit-empty-note"><ShieldCheck size={17} /><span>Evidence-first, not verdict-first. A flag is a question to verify against the policy wording—not proof of wrongdoing.</span></div></div> : <>
          <div className="audit-results-header"><div><span className="eyebrow">02 / REVIEW RESULTS</span><h3>Settlement snapshot</h3></div><span className="audit-result-chip"><CheckCircle2 size={13} /> Reviewed</span></div>
          <div className="audit-metric-list">
            <div><span>Garage invoice</span><strong>{currency.format(numberValue(result.totals.garage_invoice))}</strong></div>
            <div><span>Surveyor assessment</span><strong>{currency.format(numberValue(result.totals.surveyor_assessed))}</strong></div>
            <div><span>Itemised deductions</span><strong>{currency.format(numberValue(result.totals.itemised_deductions))}</strong></div>
            <div><span>Calculated payout after deductions</span><strong>{currency.format(numberValue(result.totals.calculated_payout))}</strong></div>
            <div><span>Excess deductions over assessment</span><strong className={numberValue(result.totals.excess_deductions) > 0 ? 'audit-amount-warning' : ''}>{currency.format(numberValue(result.totals.excess_deductions))}</strong></div>
            <div className="audit-metric-total"><span>Actual payout</span><strong>{currency.format(numberValue(result.totals.actual_payout))}</strong></div>
          </div>
          <div className="audit-gap-cards">
            <div><span>Invoice → assessment gap</span><strong>{currency.format(Math.abs(numberValue(result.totals.assessment_gap)))}</strong></div>
            <div><span>Unexplained payout gap</span><strong className={Math.abs(numberValue(result.totals.unexplained_difference)) > 0.01 ? 'audit-amount-warning' : ''}>{currency.format(Math.abs(numberValue(result.totals.unexplained_difference)))}</strong></div>
          </div>
          <div className="audit-flags-heading"><strong>What deserves a closer look?</strong><span>{result.flags.length} check{result.flags.length === 1 ? '' : 's'}</span></div>
          <div className="audit-flag-list">{result.flags.map(flag => <article className={`audit-flag audit-flag-${flag.severity}`} key={flag.code}><div className="audit-flag-icon"><SeverityIcon severity={flag.severity} /></div><div><strong>{flag.title}</strong><p>{flag.detail}</p></div></article>)}</div>
          <div className="audit-questions"><div><strong>Questions to send the insurer</strong><span>Generated from the figures and add-ons you entered.</span></div>{result.questions_to_ask.length ? <ol>{result.questions_to_ask.map(question => <li key={question}>{question}</li>)}</ol> : <p>No specific follow-up question was generated from these inputs. Keep the itemised settlement statement with your records.</p>}<button type="button" className="button button-secondary audit-copy-button" onClick={copyRequest}><ClipboardCopy size={15} />{copied ? 'Copied request' : 'Copy explanation request'}</button><EscalationPack claimNumber={selectedClaim?.claim_number || ''} policyNumber={selectedClaim?.policy_number || ''} result={result} /></div>
        </>}
      </aside>
    </div>

    <div className="audit-principle"><ShieldCheck size={18} /><div><strong>What this tool does—and does not do</strong><p>It checks the arithmetic and consistency of the figures you enter. It does not read your actual policy PDF yet, decide whether a claim is payable, or establish that a deduction is unlawful. Always verify flags against your policy schedule, add-on wording and surveyor report.</p></div></div>
  </section>}
      </section>
    </div>}
  </>;
}
