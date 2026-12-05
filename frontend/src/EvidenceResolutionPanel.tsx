import { useMemo, useState } from 'react';
import { ClipboardCopy, FileCheck2, FileSearch, GitCompareArrows, ListChecks } from 'lucide-react';
import { api, ApiError } from './api';
import type { SettlementAuditInput } from './types';
import './evidence-resolution.css';

const documentOptions = [
  ['garage_invoice', 'Final garage invoice', true],
  ['surveyor_report', 'Surveyor / loss assessor report', true],
  ['settlement_advice', 'Insurer settlement advice', true],
  ['policy_schedule', 'Policy schedule / certificate', true],
  ['endorsements', 'Relevant endorsements / add-on wording', false],
  ['repair_photos', 'Repair / damage photographs', false],
  ['payment_proof', 'Bank credit / payment proof', false],
  ['insurer_correspondence', 'Insurer email / SMS correspondence', false],
] as const;

type DocumentKind =
  | 'garage_invoice'
  | 'surveyor_report'
  | 'settlement_advice'
  | 'policy_schedule'
  | 'endorsements'
  | 'repair_photos'
  | 'payment_proof'
  | 'insurer_correspondence';
type ChecklistState = Record<DocumentKind, { provided: boolean; source_name: string; page: string }>;
type LineItem = { description: string; amount: string };

function parseLines(value: string): LineItem[] {
  return value.split('\n').map(row => row.trim()).filter(Boolean).map((row, index) => {
    const pieces = row.split('|').map(part => part.trim());
    if (pieces.length !== 2 || !pieces[0] || !/^\d+(?:\.\d{1,2})?$/.test(pieces[1])) {
      throw new Error(`Line ${index + 1} must use: description | amount`);
    }
    return { description: pieces[0], amount: pieces[1] };
  });
}

function parseEvidenceRefs(value: string) {
  return value.split('\n').map(row => row.trim()).filter(Boolean).map((row, index) => {
    const pieces = row.split('|').map(part => part.trim());
    const [label, source_name, rawPage, ...excerptParts] = pieces;
    if (!label || !source_name || pieces.length > 4) {
      throw new Error(`Source reference ${index + 1} must use: label | file name | page | optional excerpt`);
    }
    const page = rawPage ? Number(rawPage) : null;
    if (rawPage && (!Number.isInteger(page) || (page as number) < 1)) {
      throw new Error(`Source reference ${index + 1} has an invalid page`);
    }
    return { label, source_name, page, excerpt: excerptParts.join(' | ') || undefined };
  });
}

export default function EvidenceResolutionPanel({ claimId, claimNumber, settlement }: {
  claimId: number;
  claimNumber: string;
  settlement: SettlementAuditInput;
}) {
  const initialState = useMemo(() => Object.fromEntries(
    documentOptions.map(([kind]) => [kind, { provided: false, source_name: '', page: '' }]),
  ) as ChecklistState, []);
  const [checklistState, setChecklistState] = useState<ChecklistState>(initialState);
  const [checklist, setChecklist] = useState<any>(null);
  const [invoiceText, setInvoiceText] = useState('Front bumper replacement | 12000\nLeft headlamp assembly | 8500');
  const [assessmentText, setAssessmentText] = useState('Front bumper repair | 7000');
  const [comparison, setComparison] = useState<any>(null);
  const [sourceRefsText, setSourceRefsText] = useState('Garage invoice | garage-invoice.pdf | 1 | Final garage invoice total\nSettlement advice | settlement-advice.pdf | 2 | Net amount transferred');
  const [dossier, setDossier] = useState<any>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  const documents = useMemo(() => documentOptions.map(([kind]) => {
    const item = checklistState[kind];
    return {
      type: kind,
      provided: item.provided,
      source_name: item.source_name || undefined,
      page: item.page ? Number(item.page) : null,
    };
  }), [checklistState]);

  const updateDocument = (kind: DocumentKind, field: 'provided' | 'source_name' | 'page', value: boolean | string) => {
    setChecklistState(current => ({
      ...current,
      [kind]: { ...current[kind], [field]: value },
    }));
    setChecklist(null);
  };

  const checkDocuments = async () => {
    setBusy('checklist');
    setError('');
    try {
      const response = await api.documentCompleteness(claimId, documents);
      setChecklist(response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to check document completeness.');
    } finally {
      setBusy('');
    }
  };

  const compareLines = async () => {
    setBusy('compare');
    setError('');
    setComparison(null);
    try {
      const response = await api.compareLineItems(claimId, {
        invoice_lines: parseLines(invoiceText),
        assessment_lines: parseLines(assessmentText),
      });
      setComparison(response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to compare repair lines.');
    } finally {
      setBusy('');
    }
  };

  const createDossier = async () => {
    setBusy('dossier');
    setError('');
    setDossier(null);
    setCopied(false);
    try {
      const refs = parseEvidenceRefs(sourceRefsText);
      const invoiceLines = invoiceText.trim() ? parseLines(invoiceText) : [];
      const assessmentLines = assessmentText.trim() ? parseLines(assessmentText) : [];
      const response = await api.createEscalationDossier(claimId, {
        settlement,
        evidence_refs: refs,
        ...(invoiceLines.length || assessmentLines.length ? {
          invoice_lines: invoiceLines,
          assessment_lines: assessmentLines,
        } : {}),
      });
      setDossier(response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to prepare the evidence dossier.');
    } finally {
      setBusy('');
    }
  };

  const copyDossier = async () => {
    if (!dossier) return;
    try {
      await navigator.clipboard.writeText(`Subject: ${dossier.subject}\n\n${dossier.body}`);
      setCopied(true);
    } catch {
      setError('Clipboard access is unavailable. Select and copy the draft text manually.');
    }
  };

  return <section className="evidence-resolution-card">
    <div className="evidence-resolution-heading">
      <div className="policy-clause-icon"><ListChecks size={17} /></div>
      <div><strong>Evidence-to-resolution workspace</strong><span>{claimNumber} · check missing documents, compare repair lines and prepare a sourced clarification draft.</span></div>
    </div>

    <div className="evidence-resolution-section">
      <div className="evidence-resolution-section-title"><FileCheck2 size={15} /><strong>Document completeness</strong></div>
      <p>Mark only documents you actually have. This records presence for this session; it does not verify authenticity or legal sufficiency.</p>
      <div className="evidence-checklist">
        {documentOptions.map(([kind, label, required]) => <div className="evidence-checklist-row" key={kind}>
          <label><input type="checkbox" checked={checklistState[kind].provided} onChange={event => updateDocument(kind, 'provided', event.target.checked)} /><span>{label}{required && <em>Required for reconciliation</em>}</span></label>
          {checklistState[kind].provided && <div className="evidence-source-inputs">
            <input aria-label={label + ' source file'} placeholder="File name" value={checklistState[kind].source_name} onChange={event => updateDocument(kind, 'source_name', event.target.value)} />
            <input aria-label={label + ' page'} type="number" min="1" placeholder="Page" value={checklistState[kind].page} onChange={event => updateDocument(kind, 'page', event.target.value)} />
          </div>}
        </div>)}
      </div>
      <button type="button" className="button button-secondary" onClick={() => void checkDocuments()} disabled={busy !== ''}>{busy === 'checklist' ? 'Checking…' : 'Check completeness'}</button>
      {checklist && <div className="evidence-check-result">
        <strong>{checklist.required_provided}/{checklist.required_count} core sources present · {checklist.completion_percent}%</strong>
        <div className="evidence-progress"><span style={{ width: checklist.completion_percent + '%' }} /></div>
        {checklist.required_missing.length ? <p>Still needed: {checklist.required_missing.join(', ').replaceAll('_', ' ')}.</p> : <p>All four core source types are marked present. Verify they are complete and correspond to this claim.</p>}
      </div>}
    </div>

    <div className="evidence-resolution-section">
      <div className="evidence-resolution-section-title"><GitCompareArrows size={15} /><strong>Compare invoice and surveyor line items</strong></div>
      <p>Paste one line per row using <code>description | amount</code>. Matching is a text-similarity suggestion, not a definitive part-level reconciliation.</p>
      <div className="evidence-line-input-grid">
        <label>Garage invoice lines<textarea rows={4} value={invoiceText} onChange={event => { setInvoiceText(event.target.value); setComparison(null); }} /></label>
        <label>Surveyor assessment lines<textarea rows={4} value={assessmentText} onChange={event => { setAssessmentText(event.target.value); setComparison(null); }} /></label>
      </div>
      <button type="button" className="button button-secondary" onClick={() => void compareLines()} disabled={busy !== ''}>{busy === 'compare' ? 'Comparing…' : 'Compare repair lines'}</button>
      {comparison && <div className="evidence-comparison-result">
        <strong>{comparison.unmatched_invoice_lines} invoice-only · {comparison.unmatched_assessment_lines} assessment-only lines</strong>
        {comparison.matches.map((match: any, index: number) => <div className="evidence-match-row" key={index}>
          <span>{match.invoice_line?.description || 'No invoice match'}</span>
          <span>{match.assessment_line?.description || 'No survey match'}</span>
          <em>{match.status.replaceAll('_', ' ')} · {match.description_similarity.toFixed(2)}</em>
          <small>Amount difference: ₹{match.amount_difference}</small>
        </div>)}
        <p>{comparison.notice}</p>
      </div>}
    </div>

    <div className="evidence-resolution-section">
      <div className="evidence-resolution-section-title"><FileSearch size={15} /><strong>Source references for the escalation draft</strong></div>
      <p>Use one line per reference: <code>label | file name | page | optional excerpt</code>. References are copied into the draft; source files are not attached or stored.</p>
      <textarea rows={3} value={sourceRefsText} onChange={event => setSourceRefsText(event.target.value)} />
      <button type="button" className="button button-primary" onClick={() => void createDossier()} disabled={busy !== ''}>{busy === 'dossier' ? 'Preparing draft…' : 'Prepare evidence-backed clarification draft'}</button>
      {dossier && <div className="evidence-dossier-result">
        <div><strong>{dossier.subject}</strong><span>{dossier.evidence_references.length} source references · draft only</span></div>
        <pre>{dossier.body}</pre>
        <button type="button" className="button button-secondary" onClick={() => void copyDossier()}><ClipboardCopy size={14} />{copied ? 'Copied' : 'Copy draft'}</button>
        <p>{dossier.notice}</p>
      </div>}
    </div>
    {error && <div className="audit-error">{error}</div>}
  </section>;
}
