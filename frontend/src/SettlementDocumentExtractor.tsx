import { useEffect, useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, FileSearch, FileUp, Sparkles } from 'lucide-react';
import { api, ApiError } from './api';
import type { SettlementExtractionDraft } from './types';

type AppliedDraft = {
  garage_invoice?: string;
  assessed_amount?: string;
  actual_payout?: string;
  deductions: Array<{ type: string; amount: string; reason: string; policy_clause: string }>;
};

function EvidenceLine({ label, value, page, evidence, verified, visualSource }: {
  label: string; value: string | null; page: number | null; evidence: string; verified: boolean; visualSource: boolean;
}) {
  return <div className="extraction-evidence-row">
    <div className="extraction-evidence-heading">
      <strong>{label}</strong>
      <span>{value ? `₹${value}` : 'Not found'}</span>
      <small>{verified ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />}{verified ? `Source checked · ${page ? `page ${page}` : 'pasted text'}` : visualSource ? 'Visual check required' : 'Source quote not verified'}</small>
    </div>
    {evidence && <p>“{evidence}”</p>}
  </div>;
}

export default function SettlementDocumentExtractor({ claimId, onApply }: {
  claimId: number;
  onApply: (draft: AppliedDraft) => void;
}) {
  const [sourceText, setSourceText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [draft, setDraft] = useState<SettlementExtractionDraft | null>(null);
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
    setApplied(false);
    try {
      let payload: FormData | { source_text: string; source_name?: string };
      if (file) {
        const form = new FormData();
        form.append('file', file);
        payload = form;
      } else {
        payload = { source_text: sourceText, source_name: 'Pasted settlement email / SMS' };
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
    onApply({
      garage_invoice: draft.fields.garage_invoice.value || undefined,
      assessed_amount: draft.fields.assessed_amount.value || undefined,
      actual_payout: draft.fields.actual_payout.value || undefined,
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
    <label className="audit-label">Upload a PDF or image (PNG / JPG / WebP)
      <input type="file" accept="application/pdf,.pdf,image/png,.png,image/jpeg,.jpg,.jpeg,image/webp,.webp" onChange={event => { setFile(event.target.files?.[0] || null); setDraft(null); setApplied(false); setConsent(false); }} />
    </label>
    <div className="extraction-or">OR PASTE EMAIL / SMS TEXT</div>
    <label className="audit-label">Settlement text
      <textarea rows={3} maxLength={30000} value={sourceText} onChange={event => { setSourceText(event.target.value); setFile(null); setDraft(null); setApplied(false); setConsent(false); }} placeholder="Paste the insurer's settlement email, SMS or statement text…" />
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
        <EvidenceLine label="Garage invoice" {...draft.fields.garage_invoice} visualSource={draft.source_verification_mode === 'visual_review'} />
        <EvidenceLine label="Surveyor assessment" {...draft.fields.assessed_amount} visualSource={draft.source_verification_mode === 'visual_review'} />
        <EvidenceLine label="Actual payout" {...draft.fields.actual_payout} visualSource={draft.source_verification_mode === 'visual_review'} />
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
