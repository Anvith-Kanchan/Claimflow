import { useEffect, useRef, useState } from 'react';
import { BookOpenCheck, FileSearch, FileText, Search, ShieldCheck, Link2, AlertTriangle } from 'lucide-react';
import { api, ApiError } from './api';
import type { PolicyClauseReview as PolicyClauseReviewResult } from './types';
import './policy-clause.css';

type DeductionQuery = {
  type: string;
  reason: string;
  policy_clause: string;
};

const fictionalPolicySample = [
  'FICTIONAL SAMPLE WORDING — FOR INTERFACE TESTING ONLY.',
  'This is invented sample text, not an insurer policy or legal reference.',
  '',
  'SECTION I — DEPRECIATION',
  'Depreciation on replaced parts in a partial-loss repair shall be calculated using the rate stated in the policy schedule, subject to the applicable add-on, exclusions and conditions.',
  '',
  'SECTION I — COMPULSORY DEDUCTIBLE',
  'The compulsory deductible shown in the policy schedule shall be borne by the insured for each admissible claim.',
  '',
  'SECTION I — CONSUMABLES',
  'Consumable items are not covered unless a consumables add-on is shown in the policy schedule. The terms, limits and exclusions of that add-on apply.',
  '',
  'SECTION I — SALVAGE',
  'Where salvage is retained by the insured, the assessed salvage value and its treatment shall be shown in the settlement calculation.',
].join('\n');

export default function PolicyClauseFinder({
  claimId,
  deductions,
}: {
  claimId: number;
  deductions: DeductionQuery[];
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [sourceText, setSourceText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<PolicyClauseReviewResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const deductionSignature = JSON.stringify(deductions);

  useEffect(() => {
    setResult(null);
  }, [deductionSignature]);

  const loadSample = () => {
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
    setSourceText(fictionalPolicySample);
    setResult(null);
    setError('');
  };

  const searchPolicy = async () => {
    if (!deductions.length) {
      setError('Add at least one deduction line before searching the policy.');
      return;
    }
    if (!file && !sourceText.trim()) {
      setError('Upload a selectable-text policy PDF or paste policy wording first.');
      return;
    }

    setBusy(true);
    setError('');
    setResult(null);
    try {
      let payload: FormData | {
        source_text: string;
        source_name: string;
        deductions: DeductionQuery[];
      };
      const query = deductions.map(({ type, reason, policy_clause }) => ({ type, reason, policy_clause }));
      if (file) {
        const form = new FormData();
        form.append('file', file);
        form.append('deductions', JSON.stringify(query));
        payload = form;
      } else {
        payload = {
          source_text: sourceText,
          source_name: 'Pasted policy wording',
          deductions: query,
        };
      }
      const response = await api.reviewPolicyClauses(claimId, payload);
      setResult(response.item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Unable to search this policy document.');
    } finally {
      setBusy(false);
    }
  };

  return <section className="policy-clause-card">
    <div className="policy-clause-header">
      <div className="policy-clause-icon"><BookOpenCheck size={17} /></div>
      <div>
        <strong>Policy Clause Finder</strong>
        <span>Find likely passages and related exclusions, endorsements and conditions.</span>
      </div>
    </div>

    <div className="policy-clause-notice">
      <ShieldCheck size={15} />
      <span>Category-anchored lexical retrieval by default. Optional embeddings and reranking run locally; policy text is never sent to a hosted embedding model or stored by ClaimFlow.</span>
    </div>

    <label className="audit-label">Upload policy wording (selectable-text PDF)
      <input
        ref={fileInputRef}
        type="file"
        accept="application/pdf,.pdf"
        onChange={event => {
          setFile(event.target.files?.[0] || null);
          setSourceText('');
          setResult(null);
          setError('');
        }}
      />
    </label>

    <div className="policy-clause-or">OR PASTE POLICY WORDING</div>
    <label className="audit-label">Policy text
      <textarea
        rows={5}
        maxLength={30000}
        value={sourceText}
        onChange={event => {
          setSourceText(event.target.value);
          setFile(null);
          if (fileInputRef.current) fileInputRef.current.value = '';
          setResult(null);
          setError('');
        }}
        placeholder="Paste the relevant policy wording, schedule or endorsement text…"
      />
    </label>

    <div className="policy-clause-source-row">
      <span>{file ? file.name + ' · ' + (file.size / 1024).toFixed(0) + ' KB' : sourceText.length.toLocaleString('en-IN') + ' / 30,000 characters'}</span>
      <button type="button" className="policy-clause-sample" onClick={loadSample}>Load fictional sample wording</button>
    </div>

    <p className="policy-clause-helper">
      Searches the current deduction categories and descriptions. Selectable-text PDF only; scanned PDFs and image-only pages are not OCR-processed. Maximum PDF size: 4 MB and 10 pages.
    </p>

    <button
      type="button"
      className="button button-secondary policy-clause-run"
      onClick={() => void searchPolicy()}
      disabled={busy || !deductions.length || (!file && !sourceText.trim())}
    >
      <Search size={15} />{busy ? 'Searching policy text…' : 'Find relevant policy passages'}
    </button>

    {!deductions.length && <p className="policy-clause-helper">Add a deduction above to enable a category-specific search.</p>}
    {error && <div className="audit-error">{error}</div>}

    {result && <div className="policy-clause-results">
      <div className="policy-clause-results-title">
        <div><strong>Policy evidence results</strong><span>{result.source_name}</span><small>{result.model_status?.dense_retrieval === 'enabled_local' ? 'Local dense embeddings enabled' : 'Lexical retrieval only'} · {result.model_status?.reranker === 'enabled_local' ? 'Local reranker enabled' : 'No cross-encoder reranker'}</small></div>
        <span>{result.deductions.length} deduction line{result.deductions.length === 1 ? '' : 's'}</span>
      </div>
      {result.deductions.map(item => <article className="policy-clause-finding" key={item.index}>
        <div className="policy-clause-finding-heading">
          <div><strong>{item.index}. {item.label}</strong>{item.reason && <span>{item.reason}</span>}</div>
          <span className={item.status === 'candidate_passages_found' ? 'policy-clause-status-found' : 'policy-clause-status-empty'}>
            {item.status === 'candidate_passages_found' ? 'Candidate text found' : 'No candidate found'}
          </span>
        </div>
        {item.candidates.length ? item.candidates.map((candidate, index) => <div className="policy-clause-candidate" key={item.index + '-' + index}>
          <div className="policy-clause-candidate-meta">
            <span><FileText size={13} />{candidate.heading || 'Policy passage'}{candidate.page ? ' · Page ' + candidate.page : ''}</span>
            <span>{candidate.term_match_count} term match{candidate.term_match_count === 1 ? '' : 'es'}</span>
          </div>
          <blockquote>{candidate.excerpt}</blockquote>
          <div className="policy-clause-terms">
            {candidate.matched_terms.map(term => <span key={term}>{term}</span>)}
            {candidate.dense_similarity !== null && candidate.dense_similarity !== undefined && <span>dense similarity {candidate.dense_similarity.toFixed(3)}</span>}
          </div>
          {!!candidate.reference_links?.length && <div className="policy-clause-related">
            <div className="policy-clause-related-title"><Link2 size={14} /><strong>Explicit clause references</strong></div>
            {candidate.reference_links.map((link, linkIndex) => <div className="policy-clause-candidate-meta" key={linkIndex}>
              <span>{link.reference_text}</span>
              <span>{link.resolution_status === 'resolved' ? 'Resolved to supplied heading' : link.resolution_status === 'ambiguous' ? 'Multiple possible targets' : 'Target not found in supplied text'}</span>
            </div>)}
          </div>}
        </div>) : <p className="policy-clause-no-match">No candidate was retrieved for this deduction. This does not prove that the policy has no applicable clause.</p>}
        {item.related_context.length > 0 && <div className="policy-clause-related">
          <div className="policy-clause-related-title"><Link2 size={14} /><strong>Related policy context to review</strong></div>
          <p>These passages were found elsewhere in the supplied wording. They are not necessarily linked by a formal clause reference; check the complete document.</p>
          {item.related_context.map((context, contextIndex) => <div className="policy-clause-candidate" key={item.index + '-context-' + contextIndex}>
            <div className="policy-clause-candidate-meta">
              <span><AlertTriangle size={13} />{context.heading || 'Related provision'}{context.page ? ' · Page ' + context.page : ''}</span>
              <span>{context.relationship === 'explicit_reference' ? 'Explicit clause reference' : 'Context only · link not established'} · {context.relationship_tags.map(tag => tag.replaceAll('_', ' ')).join(' · ')}</span>
            </div>
            <blockquote>{context.excerpt}</blockquote>
            {context.clause_references.length > 0 && <div className="policy-clause-terms">{context.clause_references.map(ref => <span key={ref}>{ref}</span>)}</div>}
          </div>)}
        </div>}
      </article>)}
      <p className="policy-clause-disclaimer">{result.notice} This tool does not decide whether a deduction is contractually valid and does not automatically fill the settlement form's policy-clause reference.</p>
      <div className="policy-clause-local-status"><FileSearch size={14} />Source processed locally and not saved by ClaimFlow.</div>
    </div>}
  </section>;
}
