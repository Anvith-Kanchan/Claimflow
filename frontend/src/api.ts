import type { Claim, ClaimHistoryEvent, PaginatedClaims, Policy, User, SettlementAuditInput, SettlementAuditResult, SettlementExtractionDraft, SavedSettlementAudit, PolicyClauseReview } from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';
const TOKEN_KEY = 'claimflow_access_token';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = 'request_failed') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function saveToken(token: string | null | undefined) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const item = document.cookie.split(';').map(value => value.trim()).find(value => value.startsWith(name + '='));
  if (!item) return null;
  try { return decodeURIComponent(item.slice(name.length + 1)); }
  catch { return item.slice(name.length + 1); }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Accept', 'application/json');
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const token = getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const method = (options.method || 'GET').toUpperCase();
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = readCookie('csrf_access_token');
    if (csrf) headers.set('X-CSRF-TOKEN', csrf);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: 'include' });
  } catch {
    throw new ApiError('Unable to reach ClaimFlow. Check that the API server is running.', 0, 'network_error');
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = body?.error;
    throw new ApiError(error?.message || 'Something went wrong. Please try again.', response.status, error?.code);
  }
  return body as T;
}

export const api = {
  async login(email: string, password: string) {
    return request<{ access_token?: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
  },
  async me() {
    return request<{ user: User }>('/auth/me');
  },
  async logout() {
    return request<{ logged_out: boolean }>('/auth/logout', { method: 'POST' });
  },
  async claims(params: { status?: string; q?: string; page?: number; per_page?: number } = {}) {
    const query = new URLSearchParams({
      page: String(params.page ?? 1),
      per_page: String(params.per_page ?? 50),
    });
    if (params.status && params.status !== 'all') query.set('status', params.status);
    if (params.q) query.set('q', params.q);
    return request<PaginatedClaims>(`/claims?${query.toString()}`);
  },
  async policies() {
    return request<{ items: Policy[] }>('/policies');
  },
  async createClaim(payload: {
    policy_number: string;
    incident_date: string;
    claim_amount: number;
    description: string;
  }, idempotencyKey: string) {
    return request<{ item: Claim; replayed: boolean }>('/claims', {
      method: 'POST',
      headers: { 'Idempotency-Key': idempotencyKey },
      body: JSON.stringify(payload),
    });
  },
  async history(claimId: number) {
    return request<{ items: ClaimHistoryEvent[] }>(`/claims/${claimId}/history`);
  },
  async auditSettlement(claimId: number, payload: SettlementAuditInput) {
    return request<{ item: SettlementAuditResult; claim_number: string }>(`/claims/${claimId}/settlement-audit`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  async saveSettlementAudit(claimId: number, payload: SettlementAuditInput) {
    return request<{ item: SavedSettlementAudit }>(`/claims/${claimId}/settlement-audits`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  async settlementAudits(claimId: number, limit = 20) {
    return request<{ items: SavedSettlementAudit[] }>(`/claims/${claimId}/settlement-audits?limit=${limit}`);
  },
  async deleteSettlementAudit(claimId: number, auditId: number) {
    return request<{ deleted: boolean }>(`/claims/${claimId}/settlement-audits/${auditId}`, {
      method: 'DELETE',
    });
  },
  async reviewPolicyClauses(claimId: number, payload: {
    source_text: string;
    source_name?: string;
    deductions: Array<{ type: string; reason: string; policy_clause: string }>;
  } | FormData) {
    return request<{ item: PolicyClauseReview; claim_number: string }>('/claims/' + claimId + '/policy-clause-review', {
      method: 'POST',
      body: payload instanceof FormData ? payload : JSON.stringify(payload),
    });
  },
  async documentCompleteness(claimId: number, documents: Array<{ type: string; provided: boolean; source_name?: string; page?: number | null }>) {
    return request<{ item: any; claim_number: string }>(`/claims/${claimId}/document-completeness`, {
      method: 'POST',
      body: JSON.stringify({ documents }),
    });
  },
  async compareLineItems(claimId: number, payload: {
    invoice_lines: Array<{ description: string; amount: string }>;
    assessment_lines: Array<{ description: string; amount: string }>;
  }) {
    return request<{ item: any; claim_number: string }>(`/claims/${claimId}/line-item-comparison`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  async createEscalationDossier(claimId: number, payload: {
    settlement: SettlementAuditInput;
    evidence_refs: Array<{ label: string; source_name: string; page?: number | null; excerpt?: string }>;
    invoice_lines?: Array<{ description: string; amount: string }>;
    assessment_lines?: Array<{ description: string; amount: string }>;
  }) {
    return request<{ item: any; audit: SettlementAuditResult; claim_number: string }>(`/claims/${claimId}/escalation-dossier`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  async extractSettlement(claimId: number, payload: { source_text: string; source_name?: string } | FormData) {
    return request<{ item: SettlementExtractionDraft; claim_number: string }>(`/claims/${claimId}/settlement-extraction`, {
      method: 'POST',
      body: payload instanceof FormData ? payload : JSON.stringify(payload),
    });
  },
  async updateStatus(
    claimId: number,
    status: string,
    note = '',
    options: { settlement_review?: SettlementAuditInput; settlement_review_acknowledged?: boolean } = {},
  ) {
    return request<{ item: Claim }>(`/claims/${claimId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, note, ...options }),
    });
  },
};
