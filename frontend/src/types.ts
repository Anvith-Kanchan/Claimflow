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
