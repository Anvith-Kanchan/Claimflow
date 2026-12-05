# Why ClaimFlow is becoming a settlement-transparency tool

## The problem we chose

A claim tracker shows whether a claim is pending or settled. It does not explain why the garage invoice, surveyor assessment and insurer payout differ, which deductions were applied, or what policy clause supports each deduction.

The customer needs answers to practical questions:
- Which repair lines were not admitted against the garage invoice?
- Which deductions were applied, and how were they calculated?
- Which policy clause or add-on wording supports each deduction?
- Do the itemised deductions reconcile with the actual payout?
- What exact explanation should the customer request from the insurer?

## Evidence from Indian public sources

### 1. Claim-related issues are a large part of insurance grievances

The Ministry of Finance's answer to Rajya Sabha Unstarred Question 1996, answered 10 March 2026, reports 126,412 claim-related complaints out of 257,790 total complaints in FY 2024–25 (49.04%). The corresponding FY 2023–24 figure was 100,996 out of 215,569 (46.85%). Listed grounds include claims not disposed of, repudiation without reasons, and differences between assessed loss and the amount settled.

Source: [Rajya Sabha Q1996 – Complaints against insurance companies (10 March 2026)](https://sansad.in/getFile/annex/270/AU1996_iwWN2B.pdf?source=pqars#page=1)

### 2. Repudiation is prominent in Ombudsman complaints

The Reserve Bank of India's report dated 30 June 2026, citing IRDAI data, records 35,186 Insurance Ombudsman complaints about partial or total repudiation in FY 2025–26, representing 72.9% of Ombudsman complaints in the table (48,295 total). This is the share of Ombudsman complaints—not the share of all insurance claims rejected. The report also states that 69% of non-life grievances on Bima Bharosa were claim-related.

Source: [RBI report – Annual Report of Ombudsman Schemes, Chapter III](https://www.rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1326&UrlPage=)

### 3. Motor settlements need transparent explanations

A Ministry of Finance / PIB release dated 16 December 2025 summarises IRDAI's motor-claims framework: surveyor/loss-assessor details and deductions/settlements should be transparent, reasonable and supported by documentary explanation. The release reports motor-insurance complaints at 24.8% in FY 2024–25, down from 26.18% in FY 2023–24.

Source: [PIB – IRDAI strengthens regulatory framework for motor insurance claim settlement (16 December 2025)](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204758&lang=1&reg=6)

### 4. Basic tracking is already offered

ACKO's public car-claim page describes online claim filing and real-time status updates through digital channels. Rebuilding a claim tracker is therefore a weak differentiator.

Source: [ACKO – Car insurance claim process](https://www.acko.com/car-insurance/claims/)

## Product direction: ClaimFlow Lens

**An evidence-first settlement-transparency layer for motor claims.** It compares four figures:

1. Garage invoice.
2. Surveyor-assessed amount.
3. Itemised deductions.
4. Actual insurer payout.

It then:
- calculates the invoice-to-assessment gap;
- checks whether itemised deductions reconcile with the assessment-to-payout gap;
- detects deductions without a reason or policy-clause reference;
- flags user-reported add-on/deduction combinations that should be checked against the actual policy wording;
- generates neutral, copyable questions to request item-wise explanations.

## What the MVP does not claim

- It does not decide whether a claim is payable.
- It does not state that an insurer acted unlawfully or committed fraud.
- It does not infer policy coverage from a product name or checkbox.
- It does not replace the policy schedule, full wording, endorsements or surveyor report.
- Add-ons are self-reported and are not verified against uploaded policy documents.

A flag means **“verify this and ask for evidence”**, not **“the insurer is wrong.”**

## Buildathon roadmap

### Implemented MVP
- Authenticated, per-claim settlement review endpoint.
- INR arithmetic reconciliation.
- Invoice/assessment gap, unexplained payout and missing-clause checks.
- Review flags for user-reported Zero Depreciation / Consumables Cover combinations.
- Neutral questions-to-ask and copyable explanation request.
- Tests for arithmetic, validation and claim ownership.

### Next high-value increments
1. Upload policy schedule, invoice, survey report and settlement advice PDFs.
2. Extract amounts and clause references with page-level evidence; require user confirmation before calculations.
3. Add a document-completeness checklist for motor claim types.
4. Add a claim/grievance timeline showing applicable time limits with source and date.
5. Generate a grievance/escalation dossier from the actual evidence, without promising an outcome.

Health-claim cashless timelines are a possible separate future module. They are deliberately outside this motor-claim MVP so the product stays focused and demonstrable.
## Other high-impact problems we evaluated

### Health-claim cashless delays

A Lok Sabha answer reported 73,729 grievances relating to health-insurance claims on Bima Bharosa through February 2026. The figure covers health-claim grievances broadly; it is not a count of rejected claims. Separately, the Ministry of Finance confirmed IRDAI's prescribed cashless timelines: decide pre-authorisation within one hour and final discharge authorisation within three hours. A useful future feature is a patient-owned timeline that records hospital request, insurer/TPA response and discharge approval timestamps, then assembles the evidence if a deadline appears to have been missed. This is a different workflow from motor settlement reconciliation.

Sources: [Lok Sabha answer – health insurance claim grievances (2026)](https://sansad.in/getFile/loksabhaquestions/annex/187/AU5816_xz9Ew6.pdf?source=pqals#page=2); [PIB – Health insurance sector and prescribed cashless timelines (26 March 2026)](https://www.pib.gov.in/newsite/erelcontent.aspx?lang=2&reg=48&relid=286915).

### Mis-selling and unfair business practices

A Rajya Sabha answer reported 26,667 grievances classified as Unfair Business Practices in FY 2024–25, equal to 10.34% of all Bima Bharosa complaints. The category includes mis-selling and other unfair practices; it should not be described as a pure mis-selling count. A future policy-purchase checker could compare the proposal form, Customer Information Sheet and issued policy to highlight discrepancies in waiting periods, exclusions, sum insured, add-ons and declared information. It should show source-page evidence and let the user confirm, not make an automated legal conclusion.

Source: [Rajya Sabha starred question on mis-selling practices (17 March 2026)](https://sansad.in/getFile/annex/270/AS269_fjARWi.pdf?source=pqars#page=2).

### Why the first MVP stays with motor settlements

The motor workflow has a compact, demonstrable evidence chain: invoice → surveyor assessment → itemised deductions → payout. Its arithmetic can be checked deterministically and each unexplained difference can become a specific request for a clause reference or surveyor note. Health cashless-delay tracking and policy-sale suitability checks are valuable, but they require different inputs and workflows. Keeping them as separate modules makes the first version focused and testable.

## Implementation update — 6 December 2026

The current MVP extends the original settlement-transparency workflow with:

- Category-anchored lexical retrieval, synthetic positive/negative regression fixtures, explicit clause/section/endorsement resolution and contextual leads kept separate from proven links.
- Optional FastEmbed dense retrieval and local cross-encoder reranking; policy content is not sent to hosted embedding/reranking services.
- Source-grounded amount candidates; different verified amounts are left ambiguous until a human selects one.
- A claim-scoped document-presence checklist, one-to-one suggested repair-line comparison and server-recomputed clarification dossier.
- HttpOnly cookie JWT sessions with CSRF protection, bearer-token support for API clients, Flask-Limiter with Redis-backed storage, Alembic migrations, Hypothesis settlement invariants, PostgreSQL CI and a Playwright customer smoke test.
- Request IDs, basic request timing/status logs and a database readiness endpoint.

The retrieval fixture set is synthetic and is a regression aid, not evidence of accuracy on real policy wordings. The five-session usability worksheet remains a plan; no external participant sessions or user-impact measurements are claimed. The application remains a portfolio/buildathon demo and is not approved for real policyholder data.
