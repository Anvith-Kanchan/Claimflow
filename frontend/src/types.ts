export type UserRole = 'customer' | 'admin';
export type ClaimStatus = 'submitted' | 'under_review' | 'approved' | 'rejected' | 'settled';

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
}

export interface Policy {
  id: number;
  policy_number: string;
  coverage_amount: number;
  policy_type: string;
  status: string;
}

export interface Claim {
  id: number;
  claim_number: string;
  policy_number: string;
  policy_type: string;
  claim_amount: number;
  incident_date: string;
  description: string;
  status: ClaimStatus;
  created_at: string;
  updated_at: string;
  customer?: { id: number; name: string; email: string };
}

export interface ClaimHistoryEvent {
  id: number;
  from_status: ClaimStatus | null;
  to_status: ClaimStatus;
  note: string | null;
  actor: string;
  created_at: string;
}

export interface PaginatedClaims {
  items: Claim[];
  pagination: { page: number; per_page: number; total: number; pages: number };
}

export interface SettlementAuditDeductionInput {
  type: string;
  amount: string | number;
  reason: string;
  policy_clause: string;
}

export interface SettlementAuditInput {
  garage_invoice: string | number;
  assessed_amount: string | number;
  actual_payout: string | number;
  deductions: SettlementAuditDeductionInput[];
  policy_add_ons: string[];
  motor_rule_checks?: {
    policy_uses_common_part_depreciation_schedule: boolean;
    part_replacements: Array<{
      category: string;
      part_amount: string | number;
      depreciation_applied: string | number;
    }>;
    ctl: {
      policy_uses_75_percent_test: boolean;
      idv?: string | number;
      repair_retrieval_cost_before_tax?: string | number;
    };
    return_to_invoice_addon: boolean;
  };
}

export interface SettlementAuditFlag {
  code: string;
  severity: 'info' | 'review' | 'warning';
  title: string;
  detail: string;
}

export interface SettlementAuditResult {
  motor_rule_checks?: {
    part_schedule_confirmed: boolean;
    part_schedule_active: boolean;
    part_depreciation: Array<{ category: string; label: string; part_amount: string; reference_rate: string; depreciation_applied: string; policy_schedule_confirmed: string }>;
    ctl: {
      policy_uses_75_percent_test: boolean;
      idv?: string;
      repair_retrieval_cost_before_tax?: string;
      reference_threshold_percent?: string;
      reference_threshold_amount?: string;
      threshold_exceeded: boolean | null;
    };
    return_to_invoice_addon: boolean;
  };
  totals: {
    garage_invoice: string;
    surveyor_assessed: string;
    assessment_gap: string;
    itemised_deductions: string;
    actual_payout: string;
    calculated_payout: string;
    unexplained_difference: string;
    excess_deductions: string;
    invoice_less_payout: string;
  };
  deductions: Array<SettlementAuditDeductionInput & { label: string }>;
  policy_add_ons: string[];
  flags: SettlementAuditFlag[];
  questions_to_ask: string[];
  disclaimer: string;
}

 
export interface ExtractedSettlementField {
  value: string | null;
  page: number | null;
  evidence: string;
  evidence_verified: boolean;
  status?: 'verified' | 'unverified' | 'missing' | 'ambiguous';
  candidates?: Array<{ value: string; page: number | null; evidence: string; evidence_verified: boolean }>;
}

export interface ExtractedSettlementDeduction {
  type: string;
  amount: string;
  reason: string;
  policy_clause: string;
  page: number | null;
  evidence: string;
  evidence_verified: boolean;
}

export interface SettlementExtractionDraft {
  source_name: string;
  document_type: string;
  fields: {
    garage_invoice: ExtractedSettlementField;
    assessed_amount: ExtractedSettlementField;
    actual_payout: ExtractedSettlementField;
  };
  deductions: ExtractedSettlementDeduction[];
  warnings: string[];
  requires_human_confirmation: true;
  source_is_not_saved: true;
  source_verification_mode: 'text_match' | 'visual_review';
}

 
export interface PolicyClauseCandidate {
  page: number | null;
  heading: string;
  excerpt: string;
  matched_terms: string[];
  term_match_count: number;
  relationship_tags: string[];
  clause_references: string[];
  passage_id?: string;
  section_id?: string | null;
  heading_reference_id?: string | null;
  dense_similarity?: number | null;
  reference_links?: Array<{ reference_text: string; reference_id: string; resolution_status: 'resolved' | 'ambiguous' | 'unresolved'; target: { passage_id: string; page: number | null; heading: string; excerpt: string } | null }>;
}

export interface PolicyClauseContext {
  page: number | null;
  heading: string;
  excerpt: string;
  relationship_tags: string[];
  clause_references: string[];
  relationship?: 'explicit_reference' | 'context_only_unverified';
  resolution_status?: 'resolved' | 'not_linked';
  reference_text?: string | null;
  passage_id?: string;
}

export interface PolicyClauseFinding {
  index: number;
  type: string;
  label: string;
  reason: string;
  declared_policy_clause: string;
  status: 'candidate_passages_found' | 'no_candidate_found';
  candidates: PolicyClauseCandidate[];
  related_context: PolicyClauseContext[];
  unresolved_references?: Array<{ reference_text: string; reference_id: string; resolution_status: string; target: null }>;
}

export interface PolicyClauseReview {
  source_name: string;
  source_is_not_saved: true;
  processing: 'hybrid_lexical_rrf' | 'hybrid_lexical_dense_rrf';
  retrieval_methods: string[];
  model_status?: { dense_retrieval: string; reranker: string; policy_text_sent_to_hosted_model: false };
  requires_human_review: true;
  notice: string;
  deductions: PolicyClauseFinding[];
}

export interface SavedSettlementAudit {
  id: number;
  claim_id: number;
  actor: string;
  input: SettlementAuditInput;
  result: SettlementAuditResult;
  created_at: string;
}
