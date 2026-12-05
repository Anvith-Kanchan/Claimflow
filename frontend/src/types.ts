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
}

export interface SettlementAuditFlag {
  code: string;
  severity: 'info' | 'review' | 'warning';
  title: string;
  detail: string;
}

export interface SettlementAuditResult {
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
}
