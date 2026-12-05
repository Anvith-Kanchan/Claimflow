import { useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertCircle, ArrowRight, CheckCircle2, ClipboardCopy, FileSearch,
  Info, Plus, ShieldCheck, Trash2, TriangleAlert, X,
} from 'lucide-react';
import { api, ApiError } from './api';
import type { Claim, SettlementAuditInput, SettlementAuditResult, SavedSettlementAudit } from './types';
import './settlement.css';
import EscalationPack from './EscalationPack';
import SettlementDocumentExtractor from './SettlementDocumentExtractor';
import PolicyClauseFinder from './PolicyClauseFinder';
import EvidenceResolutionPanel from './EvidenceResolutionPanel';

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


function SettlementWaterfall({ result }: { result: SettlementAuditResult }) {
  const totals = result.totals;
  const invoice = numberValue(totals.garage_invoice);
  const assessed = numberValue(totals.surveyor_assessed);
  const calculated = numberValue(totals.calculated_payout);
  const actual = numberValue(totals.actual_payout);
  const rows = [
    { label: 'Garage invoice', kind: 'total', value: invoice, tone: 'invoice' },
    { label: 'Assessment adjustment', kind: 'change', from: invoice, to: assessed, value: assessed - invoice, tone: 'assessment' },
    { label: 'Surveyor assessment', kind: 'total', value: assessed, tone: 'assessment-total' },
    { label: 'Deductions applied', kind: 'change', from: assessed, to: calculated, value: calculated - assessed, tone: 'deductions' },
    { label: 'Calculated payout', kind: 'total', value: calculated, tone: 'calculated' },
    { label: 'Difference to actual payout', kind: 'change', from: calculated, to: actual, value: actual - calculated, tone: 'unexplained' },
    { label: 'Actual payout', kind: 'total', value: actual, tone: 'actual' },
  ] as const;
  const scale = Math.max(invoice, assessed, calculated, actual, 1);

  return <section className="audit-waterfall">
    <div className="audit-waterfall-heading"><strong>Rupee waterfall</strong><span>Each step reconciles to the next amount</span></div>
    {rows.map(row => {
      const isChange = row.kind === 'change';
      const startValue = isChange ? Math.min(row.from, row.to) : 0;
      const widthValue = isChange ? Math.abs(row.to - row.from) : row.value;
      const sign = isChange ? (row.value > 0 ? '+' : row.value < 0 ? '−' : '') : '';
      const tone = isChange && row.value > 0 ? 'increase' : row.tone;
      return <div className={'audit-waterfall-row ' + (isChange ? 'audit-waterfall-change-row' : '')} key={row.label}>
        <span>{row.label}</span>
        <div className="audit-waterfall-track">
          <div
            className={'audit-waterfall-bar audit-waterfall-' + tone}
            style={{ left: (startValue / scale * 100) + '%', width: (widthValue / scale * 100) + '%' }}
          />
        </div>
        <strong>{isChange ? sign + currency.format(Math.abs(row.value)) : currency.format(row.value)}</strong>
      </div>;
    })}
    <p>The assessed-value step and payout bridge are arithmetic comparisons. Coverage and the treatment of repair lines still depend on the actual policy wording.</p>
  </section>;
}

type Scenario = 'zero-dep' | 'gap' | 'repudiation';

export default function SettlementAuditLauncher({ initialClaim, embedded = false, onReviewComplete, onDraftChange }: {
  initialClaim?: Claim;
  embedded?: boolean;
  onReviewComplete?: (payload: SettlementAuditInput, result: SettlementAuditResult) => void;
  onDraftChange?: () => void;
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
  const [partScheduleConfirmed, setPartScheduleConfirmed] = useState(false);
  const [partCategory, setPartCategory] = useState('rubber_plastic_tyres_batteries_airbags');
  const [partAmount, setPartAmount] = useState('');
  const [partDepreciation, setPartDepreciation] = useState('');
  const [ctlThresholdConfirmed, setCtlThresholdConfirmed] = useState(false);
  const [idv, setIdv] = useState('');
  const [repairRetrievalCost, setRepairRetrievalCost] = useState('');
  const [returnToInvoiceAddon, setReturnToInvoiceAddon] = useState(false);
  const [result, setResult] = useState<SettlementAuditResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [savedAudits, setSavedAudits] = useState<SavedSettlementAudit[]>([]);
  const [auditHistoryLoading, setAuditHistoryLoading] = useState(false);
  const [auditHistoryError, setAuditHistoryError] = useState('');
  const [savingAudit, setSavingAudit] = useState(false);
  const [deletingAuditId, setDeletingAuditId] = useState<number | null>(null);
  const activeAuditRequest = useRef(0);
  const listedClaim = useMemo(() => claims.find(claim => String(claim.id) === claimId), [claims, claimId]);
  const selectedClaim = initialClaim ?? listedClaim;

  const invalidateReview = () => {
    activeAuditRequest.current += 1;
    setBusy(false);
    setResult(null);
    onDraftChange?.();
  };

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

  const selectedClaimId = selectedClaim?.id;

  useEffect(() => {
    if (!open || !selectedClaimId) return;
    let active = true;
    setAuditHistoryLoading(true);
    setAuditHistoryError('');
    api.settlementAudits(selectedClaimId).then(response => {
      if (active) setSavedAudits(response.items);
    }).catch(err => {
      if (active) setAuditHistoryError(err instanceof Error ? err.message : 'Saved reviews could not be loaded.');
    }).finally(() => {
      if (active) setAuditHistoryLoading(false);
    });
    return () => { active = false; };
  }, [open, selectedClaimId, result]);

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
    motor_rule_checks: {
      policy_uses_common_part_depreciation_schedule: partScheduleConfirmed,
      part_replacements: partAmount || partDepreciation ? [{
        category: partCategory,
        part_amount: partAmount,
        depreciation_applied: partDepreciation || '0',
      }] : [],
      ctl: ctlThresholdConfirmed ? {
        policy_uses_75_percent_test: true,
        idv,
        repair_retrieval_cost_before_tax: repairRetrievalCost,
      } : { policy_uses_75_percent_test: false },
      return_to_invoice_addon: returnToInvoiceAddon,
    },
  });

  const executeAudit = async (payload: SettlementAuditInput) => {
    if (!selectedClaim) {
      setError('Select one of your claims before running the review.');
      return;
    }
    const requestId = ++activeAuditRequest.current;
    onDraftChange?.();
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const response = await api.auditSettlement(selectedClaim.id, payload);
      if (requestId !== activeAuditRequest.current) return;
      setResult(response.item);
      onReviewComplete?.(payload, response.item);
    } catch (err) {
      if (requestId !== activeAuditRequest.current) return;
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to run the settlement review.');
    } finally {
      if (requestId === activeAuditRequest.current) setBusy(false);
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
    setPartScheduleConfirmed(false);
    setPartAmount('');
    setPartDepreciation('');
    setCtlThresholdConfirmed(false);
    setIdv('');
    setRepairRetrievalCost('');
    setReturnToInvoiceAddon(false);
    setCopied(false);

    await executeAudit({
      garage_invoice: '42500',
      assessed_amount: '36400',
      actual_payout: nextPayout,
      deductions: nextDeductions.map(({ type, amount, reason, policy_clause }) => ({ type, amount, reason, policy_clause })),
      policy_add_ons: nextZeroDep ? ['zero_depreciation'] : [],
      motor_rule_checks: {
        policy_uses_common_part_depreciation_schedule: false,
        part_replacements: [],
        ctl: { policy_uses_75_percent_test: false },
        return_to_invoice_addon: false,
      },
    });
  };

  const updateDeduction = (id: number, field: keyof DeductionDraft, value: string) => {
    setDeductions(current => current.map(item => item.id === id ? { ...item, [field]: value } : item));
    invalidateReview();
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
    if (draft.deductions.length) {
      setDeductions(draft.deductions.map((item, index) => ({ id: index + 1, ...item })));
    }
    invalidateReview();
  };

  const saveCurrentAudit = async () => {
    if (!selectedClaim || !result) return;
    setSavingAudit(true);
    setAuditHistoryError('');
    try {
      const response = await api.saveSettlementAudit(selectedClaim.id, buildPayload());
      setSavedAudits(current => [response.item, ...current.filter(item => item.id !== response.item.id)].slice(0, 20));
    } catch (err) {
      setAuditHistoryError(err instanceof Error ? err.message : 'The review could not be saved.');
    } finally {
      setSavingAudit(false);
    }
  };

  const restoreSavedAudit = (record: SavedSettlementAudit) => {
    const input = record.input;
    const motor = input.motor_rule_checks;
    setInvoice(String(input.garage_invoice));
    setAssessed(String(input.assessed_amount));
    setPayout(String(input.actual_payout));
    setDeductions(input.deductions.map((item, index) => ({ id: index + 1, ...item, amount: String(item.amount) })));
    setZeroDep(input.policy_add_ons.includes('zero_depreciation'));
    setConsumablesCover(input.policy_add_ons.includes('consumables_cover'));
    setEngineProtect(input.policy_add_ons.includes('engine_protect'));
    setPartScheduleConfirmed(Boolean(motor?.policy_uses_common_part_depreciation_schedule));
    const savedPart = motor?.part_replacements?.[0];
    setPartCategory(savedPart?.category || 'rubber_plastic_tyres_batteries_airbags');
    setPartAmount(savedPart ? String(savedPart.part_amount) : '');
    setPartDepreciation(savedPart ? String(savedPart.depreciation_applied) : '');
    setCtlThresholdConfirmed(Boolean(motor?.ctl?.policy_uses_75_percent_test));
    setIdv(motor?.ctl?.idv === undefined ? '' : String(motor.ctl.idv));
    setRepairRetrievalCost(motor?.ctl?.repair_retrieval_cost_before_tax === undefined ? '' : String(motor.ctl.repair_retrieval_cost_before_tax));
    setReturnToInvoiceAddon(Boolean(motor?.return_to_invoice_addon));
    invalidateReview();
    setResult(record.result);
    setCopied(false);
  };

  const deleteSavedAudit = async (auditId: number) => {
    if (!selectedClaim) return;
    setDeletingAuditId(auditId);
    setAuditHistoryError('');
    try {
      await api.deleteSettlementAudit(selectedClaim.id, auditId);
      setSavedAudits(current => current.filter(item => item.id !== auditId));
    } catch (err) {
      setAuditHistoryError(err instanceof Error ? err.message : 'The saved review could not be deleted.');
    } finally {
      setDeletingAuditId(null);
    }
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
        <button type="button" onClick={() => void loadPreset('repudiation')} disabled={busy}>Unexplained nil payout</button>
      </div>
    </div>

    <div className="audit-grid">
      <form className="audit-form-card" onSubmit={runAudit}>
        <div className="audit-card-heading"><div><span className="eyebrow">01 / SETTLEMENT INPUTS</span><h3>What happened to the payout?</h3></div><span className="audit-step-pill">Your figures</span></div>
        {selectedClaim && <SettlementDocumentExtractor claimId={selectedClaim.id} onApply={applyExtraction} />}
        {!initialClaim && <label className="audit-label">Claim to review
          <select value={claimId} onChange={event => { setClaimId(event.target.value); invalidateReview(); }} required>
            {claims.map(claim => <option key={claim.id} value={claim.id}>{claim.claim_number} • {claim.policy_number}</option>)}
          </select>
        </label>}
        { !claims.length && <div className="audit-inline-warning">Submit or load a demo claim first. This review is attached to a claim you own.</div>}
        <div className="audit-number-grid">
          <label className="audit-label">Garage invoice (₹)<input type="number" min="0.01" step="0.01" value={invoice} onChange={event => { setInvoice(event.target.value); invalidateReview(); }} required /></label>
          <label className="audit-label">Surveyor assessment (₹)<input type="number" min="0" step="0.01" value={assessed} onChange={event => { setAssessed(event.target.value); invalidateReview(); }} required /></label>
          <label className="audit-label">Actual insurer payout (₹)<input type="number" min="0" step="0.01" value={payout} onChange={event => { setPayout(event.target.value); invalidateReview(); }} required /></label>
        </div>

        <div className="audit-subheading"><div><strong>Itemised deductions</strong><span>Enter each amount shown in the settlement statement.</span></div><button type="button" className="audit-add-button" onClick={() => { setDeductions(current => [...current, { id: Math.max(0, ...current.map(item => item.id)) + 1, type: 'other', amount: '', reason: '', policy_clause: '' }]); invalidateReview(); }}><Plus size={15} /> Add line</button></div>
        <div className="audit-deductions">
          {deductions.map((item, index) => <div className="audit-deduction-row" key={item.id}>
            <div className="audit-deduction-top"><span>Deduction {index + 1}</span><button type="button" className="audit-remove-button" aria-label={`Remove deduction ${index + 1}`} onClick={() => { setDeductions(current => current.filter(row => row.id !== item.id)); invalidateReview(); }}><Trash2 size={14} /></button></div>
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

        {selectedClaim && <PolicyClauseFinder
          claimId={selectedClaim.id}
          deductions={deductions.map(({ type, reason, policy_clause }) => ({ type, reason, policy_clause }))}
        />}

        {selectedClaim && <EvidenceResolutionPanel
          claimId={selectedClaim.id}
          claimNumber={selectedClaim.claim_number}
          settlement={buildPayload()}
        />}

        <div className="audit-subheading audit-cover-heading"><div><strong>What add-ons are on your policy?</strong><span>Select only what your policy schedule actually shows.</span></div></div>
        <div className="audit-addon-list">
          <label><input type="checkbox" checked={zeroDep} onChange={event => { setZeroDep(event.target.checked); invalidateReview(); }} /><span><strong>Zero Depreciation</strong><small>Nil depreciation / bumper-to-bumper add-on</small></span></label>
          <label><input type="checkbox" checked={consumablesCover} onChange={event => { setConsumablesCover(event.target.checked); invalidateReview(); }} /><span><strong>Consumables Cover</strong><small>Cover for eligible consumables, subject to policy terms</small></span></label>
          <label><input type="checkbox" checked={engineProtect} onChange={event => { setEngineProtect(event.target.checked); invalidateReview(); }} /><span><strong>Engine Protect</strong><small>Specified engine / gearbox damage, subject to the endorsement's conditions</small></span></label>
          <label><input type="checkbox" checked={returnToInvoiceAddon} onChange={event => { setReturnToInvoiceAddon(event.target.checked); invalidateReview(); }} /><span><strong>Return to Invoice (RTI)</strong><small>Potentially relevant only where the claim qualifies as TL / CTL under your wording</small></span></label>
        </div>

        <details className="motor-rule-details">
          <summary>Optional policy-specific motor rule checks</summary>
          <div className="motor-rule-panel">
            <div className="motor-rule-block">
              <strong>Part depreciation reference schedule</strong>
              <p>Use only when your policy wording confirms these common rates for partial-loss replacement parts. These are not universal policy rules.</p>
              <label className="extraction-consent"><input type="checkbox" checked={partScheduleConfirmed} onChange={event => { setPartScheduleConfirmed(event.target.checked); invalidateReview(); }} /><span>I confirmed my policy uses the referenced part-depreciation schedule.</span></label>
              <div className="audit-deduction-fields">
                <label className="audit-label">Part category
                  <select value={partCategory} onChange={event => { setPartCategory(event.target.value); invalidateReview(); }}>
                    <option value="rubber_plastic_tyres_batteries_airbags">Rubber / plastic, tyres, batteries or airbags · 50%</option>
                    <option value="fibreglass">Fibre-glass component · 30%</option>
                    <option value="glass">Glass part · 0%</option>
                  </select>
                </label>
                <label className="audit-label">Part value for depreciation (₹)<input type="number" min="0.01" step="0.01" value={partAmount} onChange={event => { setPartAmount(event.target.value); invalidateReview(); }} placeholder="e.g. 10000" /></label>
                <label className="audit-label">Depreciation charged (₹)<input type="number" min="0" step="0.01" value={partDepreciation} onChange={event => { setPartDepreciation(event.target.value); invalidateReview(); }} placeholder="e.g. 5000" /></label>
              </div>
              {zeroDep && <p className="motor-rule-caution">Zero Depreciation is selected. The base schedule comparison will be suppressed because the add-on's exclusions and limits vary by wording.</p>}
            </div>
            <div className="motor-rule-block">
              <strong>Potential Total Loss / Constructive Total Loss check</strong>
              <p>Some current Indian motor policy wordings use repair / retrieval cost above 75% of IDV (often before taxes) as a CTL test. IRDAI's 2024 Master Circular requires each insurer to publish its own criteria. Confirm the exact wording before enabling this check.</p>
              <label className="extraction-consent"><input type="checkbox" checked={ctlThresholdConfirmed} onChange={event => { setCtlThresholdConfirmed(event.target.checked); invalidateReview(); }} /><span>I confirmed that this product's published TL / CTL criterion uses the 75% of IDV test.</span></label>
              <div className="audit-deduction-fields">
                <label className="audit-label">Insured Declared Value / IDV (₹)<input type="number" min="0.01" step="0.01" value={idv} onChange={event => { setIdv(event.target.value); invalidateReview(); }} placeholder="Use policy schedule IDV" /></label>
                <label className="audit-label">Repair + retrieval estimate before taxes (₹)<input type="number" min="0" step="0.01" value={repairRetrievalCost} onChange={event => { setRepairRetrievalCost(event.target.value); invalidateReview(); }} placeholder="Use surveyor estimate" /></label>
              </div>
            </div>
          </div>
        </details>
        {error && <div className="audit-error"><AlertCircle size={16} />{error}</div>}
        <div className="audit-form-footer"><span>Calculations run on the server. No claim status is changed.</span><button className="button button-primary" disabled={busy || !claims.length}>{busy ? 'Reviewing…' : 'Run settlement review'} <ArrowRight size={16} /></button></div>
      </form>

      <aside className="audit-results-card">
        {!result ? <div className="audit-empty-result"><div className="audit-empty-result-icon"><FileSearch size={25} /></div><span className="eyebrow">02 / REVIEW RESULTS</span><h3>Your settlement picture will appear here.</h3><p>Run the review to reconcile the numbers and surface missing explanations or add-on/deduction combinations worth checking.</p><div className="audit-empty-note"><ShieldCheck size={17} /><span>Evidence-first, not verdict-first. A flag is a question to verify against the policy wording—not proof of wrongdoing.</span></div></div> : <>
          <div className="audit-results-header"><div><span className="eyebrow">02 / REVIEW RESULTS</span><h3>Settlement snapshot</h3></div><span className="audit-result-chip"><CheckCircle2 size={13} /> Reviewed</span></div>
          <SettlementWaterfall result={result} />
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
          <div className="audit-questions"><div><strong>Questions to send the insurer</strong><span>Generated from the figures and add-ons you entered.</span></div>{result.questions_to_ask.length ? <ol>{result.questions_to_ask.map(question => <li key={question}>{question}</li>)}</ol> : <p>No specific follow-up question was generated from these inputs. Keep the itemised settlement statement with your records.</p>}<button type="button" className="button button-secondary audit-copy-button" onClick={copyRequest}><ClipboardCopy size={15} />{copied ? 'Copied request' : 'Copy explanation request'}</button><EscalationPack claimNumber={selectedClaim?.claim_number || ''} policyNumber={selectedClaim?.policy_number || ''} result={result} /><button type="button" className="button button-primary audit-save-button" onClick={() => void saveCurrentAudit()} disabled={savingAudit || !selectedClaim}>{savingAudit ? 'Saving review…' : 'Save this review to claim history'}</button></div>
        </>}
      </aside>
    </div>
    {selectedClaim && <section className="audit-saved-history">
      <div className="audit-saved-history-heading">
        <div><strong>Saved review history</strong><span>Only confirmed figures and review outputs are retained. Source PDFs and pasted emails are not saved.</span></div>
        <span>{auditHistoryLoading ? 'Loading…' : `${savedAudits.length} saved`}</span>
      </div>
      {auditHistoryError && <div className="audit-error"><AlertCircle size={15} />{auditHistoryError}</div>}
      {!auditHistoryLoading && !savedAudits.length && <p className="audit-history-empty">No saved reviews yet. Save a completed review to keep an audit snapshot with this claim.</p>}
      {!!savedAudits.length && <div className="audit-saved-history-list">
        {savedAudits.map(record => <article key={record.id} className="audit-saved-history-item">
          <div><strong>{currency.format(numberValue(record.result.totals.actual_payout))} actual payout</strong><span>{new Date(record.created_at).toLocaleString('en-IN')} · saved by {record.actor} · {record.result.flags.length} checks</span></div>
          <div className="audit-history-actions">
            <button type="button" className="button button-secondary" onClick={() => restoreSavedAudit(record)}>Open</button>
            <button type="button" className="audit-history-delete" disabled={deletingAuditId === record.id} onClick={() => void deleteSavedAudit(record.id)}>{deletingAuditId === record.id ? 'Deleting…' : 'Delete'}</button>
          </div>
        </article>)}
      </div>}
    </section>}

    <div className="audit-principle"><ShieldCheck size={18} /><div><strong>What this tool does—and does not do</strong><p>It checks the arithmetic and consistency of the figures you enter. It does not read your actual policy PDF yet, decide whether a claim is payable, or establish that a deduction is unlawful. Always verify flags against your policy schedule, add-on wording and surveyor report.</p></div></div>
  </section>}
      </section>
    </div>}
  </>;
}
