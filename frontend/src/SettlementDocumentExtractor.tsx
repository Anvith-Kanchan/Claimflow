import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, FileSearch, FileUp, Sparkles } from 'lucide-react';
import { api, ApiError } from './api';
import type { SettlementExtractionDraft } from './types';

type SamplePacketId = 'zero-dep' | 'gap' | 'nil-payout';

const samplePackets: Record<SamplePacketId, { title: string; text: string }> = {
  'zero-dep': {
    title: 'Zero-Dep depreciation dispute',
    text: `FICTIONAL DEMO PACKET 01 — MOTOR OWN-DAMAGE SETTLEMENT
All names, dates, values and document references below are invented for demonstration.

DOCUMENT A — GARAGE TAX INVOICE
Repairer: Sample Motor Works, Bengaluru
Invoice No: SMW/2026/1184
Claim No: CLM-DEMO-1001
Vehicle: Sample private car
Replacement parts and labour, taxes included
Final garage invoice total: INR 42,500.00

DOCUMENT B — SURVEYOR ASSESSMENT / SETTLEMENT WORKSHEET
Claim No: CLM-DEMO-1001
Admissible assessed loss before deductions: INR 36,400.00
Deductions listed:
Depreciation on replacement plastic parts: INR 5,200.00 — reference shown: Own Damage Section, depreciation schedule
Compulsory deductible: INR 1,000.00 — reference shown: Policy deductible
Consumables not admitted: INR 1,300.00 — no clause number printed
Net recommended amount after listed deductions: INR 28,900.00

DOCUMENT C — POLICY SCHEDULE EXTRACT
Policy No: DEMO-MOTOR-2026-001
Own-damage cover: Active
Add-on schedule: Zero Depreciation Protection
This sample wording is fictional. Check the actual policy schedule and endorsement before relying on an add-on.

DOCUMENT D — INSURER SETTLEMENT ADVICE
Claim No: CLM-DEMO-1001
Amount transferred to policyholder: INR 28,900.00
Settlement status: Paid
`,
  },
  gap: {
    title: 'Unexplained ₹1,900 payout gap',
    text: `FICTIONAL DEMO PACKET 02 — MOTOR OWN-DAMAGE SETTLEMENT
All names, dates, values and document references below are invented for demonstration.

DOCUMENT A — GARAGE TAX INVOICE
Repairer: Sample Auto Care, Bengaluru
Invoice No: SAC/2026/204
Claim No: CLM-DEMO-1002
Final garage invoice total: INR 42,500.00

DOCUMENT B — SURVEYOR ASSESSMENT
Claim No: CLM-DEMO-1002
Assessed admissible repair amount: INR 36,400.00
Itemised deductions:
Depreciation: INR 5,200.00 — clause reference not supplied
Compulsory deductible: INR 1,000.00 — policy deductible
Consumables adjustment: INR 1,300.00 — clause reference not supplied
Total itemised deductions: INR 7,500.00
Calculated amount after listed deductions: INR 28,900.00

DOCUMENT C — POLICY SCHEDULE EXTRACT
Policy No: DEMO-MOTOR-2026-002
Comprehensive own-damage cover: Active
No add-on is assumed in this sample. Verify the actual schedule.

DOCUMENT D — INSURER PAYMENT ADVICE
Claim No: CLM-DEMO-1002
Net amount transferred: INR 27,000.00
Payment advice does not itemise any additional adjustment.
`,
  },
  'nil-payout': {
    title: 'Unexplained nil payout',
    text: `FICTIONAL DEMO PACKET 03 — MOTOR CLAIM WITH NIL PAYMENT
All names, dates, values and document references below are invented for demonstration.

DOCUMENT A — GARAGE TAX INVOICE
Repairer: Sample Vehicle Repairs, Bengaluru
Invoice No: SVR/2026/077
Claim No: CLM-DEMO-1003
Final garage invoice total: INR 118,000.00

DOCUMENT B — SURVEYOR / LOSS ASSESSOR REPORT
Claim No: CLM-DEMO-1003
Assessed repair loss before policy deductions: INR 85,000.00
The supplied excerpt does not include the full item-wise assessment.

DOCUMENT C — POLICY SCHEDULE EXTRACT
Policy No: DEMO-MOTOR-2026-003
Private car comprehensive policy
No add-on or exclusion is assumed by this fictional sample. The complete policy wording must be checked.

DOCUMENT D — INSURER SETTLEMENT ADVICE
Claim No: CLM-DEMO-1003
Final amount payable: INR 0.00
The short advice does not state whether this is a full repudiation, a nil settlement or a pending adjustment. Request the formal written decision and the surveyor report.
`,
  },
};

type AppliedDraft = {
  garage_invoice?: string;
  assessed_amount?: string;
  actual_payout?: string;
  deductions: Array<{ type: string; amount: string; reason: string; policy_clause: string }>;
};

function EvidenceLine({ label, value, page, evidence, verified, visualSource, candidates = [], selectedValue = '', onChoose }: {
  label: string; value: string | null; page: number | null; evidence: string; verified: boolean; visualSource: boolean;
  candidates?: Array<{ value: string; page: number | null; evidence: string; evidence_verified: boolean }>;
  selectedValue?: string;
  onChoose?: (value: string) => void;
}) {
  return <div className="extraction-evidence-row">
    <div className="extraction-evidence-heading">
      <strong>{label}</strong>
      <span>{selectedValue ? `₹${selectedValue}` : value ? `₹${value}` : candidates.length ? 'Multiple candidates' : 'Not found'}</span>
      <small>{verified ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />}{verified ? `Source checked · ${page ? `page ${page}` : 'pasted text'}` : candidates.length > 1 ? 'Ambiguous amount — choose manually' : visualSource ? 'Visual check required' : 'Source quote not verified'}</small>
    </div>
    {evidence && <p>“{evidence}”</p>}
    {candidates.length > 1 && onChoose && <label className="audit-label extraction-candidate-select">Choose the amount that corresponds to this field
      <select value={selectedValue} onChange={event => onChoose(event.target.value)}>
        <option value="">Select a source-grounded candidate</option>
        {candidates.map((candidate, index) => <option key={index} value={candidate.value}>₹{candidate.value}{candidate.page ? ` · page ${candidate.page}` : ''}</option>)}
      </select>
      {candidates.map((candidate, index) => <small key={index}>Candidate {index + 1}: {candidate.evidence}</small>)}
    </label>}
  </div>;
}

export default function SettlementDocumentExtractor({ claimId, onApply }: {
  claimId: number;
  onApply: (draft: AppliedDraft) => void;
}) {
  const [sourceText, setSourceText] = useState('');
  const [sourceName, setSourceName] = useState('Pasted settlement email / SMS');
  const [samplePacketId, setSamplePacketId] = useState<SamplePacketId>('gap');
  const [file, setFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [draft, setDraft] = useState<SettlementExtractionDraft | null>(null);
  const [manualChoices, setManualChoices] = useState<Record<string, string>>({});
  const [applied, setApplied] = useState(false);
  const previewUrl = useMemo(() => file && file.type.startsWith('image/') ? URL.createObjectURL(file) : null, [file]);

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  const extract = async () => {
    if (!consent) {
      setError('Confirm that you want to send this document text to the configured AI provider.');
      return;
    }
    if (!file && !sourceText.trim()) {
      setError('Upload a PDF / image or paste settlement email / SMS text first.');
      return;
    }
    setBusy(true);
    setError('');
    setDraft(null);
    setManualChoices({});
    setApplied(false);
    try {
      let payload: FormData | { source_text: string; source_name?: string };
      if (file) {
        const form = new FormData();
        form.append('file', file);
        payload = form;
      } else {
        payload = { source_text: sourceText, source_name: sourceName };
      }
      const response = await api.extractSettlement(claimId, payload);
      setDraft(response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to extract this document.');
    } finally {
      setBusy(false);
    }
  };

  const apply = () => {
    if (!draft) return;
    const fieldNames = ['garage_invoice', 'assessed_amount', 'actual_payout'] as const;
    const unresolved = fieldNames.filter(name => draft.fields[name].status === 'ambiguous' && !manualChoices[name]);
    if (unresolved.length) {
      setError(`Choose a verified candidate for: ${unresolved.join(', ')} before applying the draft.`);
      return;
    }
    const chosenValue = (name: typeof fieldNames[number]) => manualChoices[name] || draft.fields[name].value || undefined;
    onApply({
      garage_invoice: chosenValue('garage_invoice'),
      assessed_amount: chosenValue('assessed_amount'),
      actual_payout: chosenValue('actual_payout'),
      deductions: draft.deductions.map(({ type, amount, reason, policy_clause }) => ({
        type, amount, reason, policy_clause,
      })),
    });
    setApplied(true);
  };

  return <section className="document-extraction-card">
    <div className="document-extraction-heading">
      <div className="document-extraction-icon"><Sparkles size={17} /></div>
      <div><strong>AI document reader</strong><span>Extract a draft from a garage invoice or insurer settlement message.</span></div>
    </div>
    <div className="extraction-sample-packet">
      <div><strong>Try a fictional sample packet</strong><span>Each packet combines a garage bill, survey report, policy schedule extract and settlement advice. Add-ons remain off until you confirm the policy schedule below.</span></div>
      <div className="extraction-sample-packet-controls">
        <select aria-label="Sample motor claim packet" value={samplePacketId} onChange={event => setSamplePacketId(event.target.value as SamplePacketId)}>
          <option value="zero-dep">Zero-Dep depreciation dispute</option>
          <option value="gap">Unexplained ₹1,900 payout gap</option>
          <option value="nil-payout">Unexplained nil payout</option>
        </select>
        <button type="button" className="button button-secondary" onClick={() => {
          const packet = samplePackets[samplePacketId];
          setSourceText(packet.text);
          setSourceName(packet.title + ' — fictional sample packet');
          setFile(null);
          if (fileInputRef.current) fileInputRef.current.value = '';
          setDraft(null);
          setApplied(false);
          setConsent(false);
          setError('');
        }}>Load sample packet</button>
      </div>
    </div>
    <label className="audit-label">Upload a PDF or image (PNG / JPG / WebP)
      <input ref={fileInputRef} type="file" accept="application/pdf,.pdf,image/png,.png,image/jpeg,.jpg,.jpeg,image/webp,.webp" onChange={event => { const nextFile = event.target.files?.[0] || null; setFile(nextFile); setSourceText(''); setDraft(null); setApplied(false); setConsent(false); setSourceName(nextFile?.name || 'Uploaded settlement document'); }} />
    </label>
    <div className="extraction-or">OR PASTE EMAIL / SMS TEXT</div>
    <label className="audit-label">Settlement text
      <textarea rows={3} maxLength={30000} value={sourceText} onChange={event => { setSourceText(event.target.value); setFile(null); if (fileInputRef.current) fileInputRef.current.value = ''; setDraft(null); setApplied(false); setConsent(false); setSourceName('Pasted insurer message'); }} placeholder="Paste the insurer's settlement email, SMS or statement text…" />
    </label>
    {file && <p className="extraction-file"><FileUp size={13} />{file.name} · {(file.size / 1024).toFixed(0)} KB</p>}
    {previewUrl && <img className="extraction-image-preview" src={previewUrl} alt="Selected settlement document preview for visual verification" />}
    <label className="extraction-consent"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /><span>I consent to send this PDF's extracted text, this image or pasted text to the AI provider configured by the project operator. I have removed unnecessary personal details.</span></label>
    <button type="button" className="button button-secondary extraction-run" onClick={() => void extract()} disabled={busy || !consent}>
      <FileSearch size={15} />{busy ? 'Reading document…' : 'Extract settlement fields'}
    </button>
    {error && <div className="audit-error"><AlertCircle size={15} />{error}</div>}
    {draft && <div className="extraction-result">
      <div className="extraction-result-heading"><strong>Extraction draft</strong><span>{draft.source_name} · {draft.document_type.replaceAll('_', ' ')}</span></div>
      <p className="extraction-warning">AI suggestions only. Check every value against the original document. ClaimFlow has not run the arithmetic yet. {draft.source_verification_mode === 'visual_review' ? 'Image quotes cannot be matched to a local text layer; visually verify every field using the preview.' : 'Text quotes are matched to the supplied text, but that does not prove the correct line was selected.'}</p>
      <div className="extraction-evidence-list">
        <EvidenceLine label="Garage invoice" value={draft.fields.garage_invoice.value} page={draft.fields.garage_invoice.page} evidence={draft.fields.garage_invoice.evidence} verified={draft.fields.garage_invoice.evidence_verified} visualSource={draft.source_verification_mode === 'visual_review'} candidates={draft.fields.garage_invoice.candidates} selectedValue={manualChoices.garage_invoice || ''} onChoose={value => setManualChoices(current => ({ ...current, garage_invoice: value }))} />
        <EvidenceLine label="Surveyor assessment" value={draft.fields.assessed_amount.value} page={draft.fields.assessed_amount.page} evidence={draft.fields.assessed_amount.evidence} verified={draft.fields.assessed_amount.evidence_verified} visualSource={draft.source_verification_mode === 'visual_review'} candidates={draft.fields.assessed_amount.candidates} selectedValue={manualChoices.assessed_amount || ''} onChoose={value => setManualChoices(current => ({ ...current, assessed_amount: value }))} />
        <EvidenceLine label="Actual payout" value={draft.fields.actual_payout.value} page={draft.fields.actual_payout.page} evidence={draft.fields.actual_payout.evidence} verified={draft.fields.actual_payout.evidence_verified} visualSource={draft.source_verification_mode === 'visual_review'} candidates={draft.fields.actual_payout.candidates} selectedValue={manualChoices.actual_payout || ''} onChoose={value => setManualChoices(current => ({ ...current, actual_payout: value }))} />
        {draft.deductions.map((item, index) => <EvidenceLine key={index} label={`Deduction: ${item.type.replaceAll('_', ' ')}`} value={item.amount} page={item.page} evidence={item.evidence} verified={item.evidence_verified} visualSource={draft.source_verification_mode === 'visual_review'} />)}
      </div>
      {!!draft.warnings.length && <ul className="extraction-warning-list">{draft.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>}
      <button type="button" className="button button-primary extraction-apply" onClick={apply}>
        <CheckCircle2 size={15} />{applied ? 'Draft applied — verify the fields below' : 'Confirm & apply extracted draft'}
      </button>
      <p className="extraction-footer">Applying fills the review form only. It does not submit a claim or run the audit. You can edit every value before running the deterministic checks.</p>
    </div>}
    <p className="extraction-footer">ClaimFlow does not save the uploaded PDF, image or pasted source. Scanned PDFs without selectable text are not supported by this MVP; upload a clear PNG/JPG/WebP image of the page instead. Image extracts cannot be source-matched locally, so compare every value with the preview before confirming.</p>
  </section>;
}
