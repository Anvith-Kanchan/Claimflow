# Demo and user-validation guide

This guide is for a short, repeatable ClaimFlow Lens demonstration. It uses fictional seeded data and does not require an OpenAI API key unless you choose to show AI settlement-document extraction.

## Before the demo

1. Start the local backend and frontend using the main README.
2. Confirm the backend health endpoint returns the status "ok" and service "claimflow-api".
3. Sign in once as the customer and once as the administrator to confirm both demo roles are available.
4. Keep the customer and admin browser sessions / credentials ready, but do not show API keys, local .env files or personal data in a recording.
5. Use only the fictional seeded claims and fictional sample policy text.

Customer demo credentials:

- alex@claimflow.demo / Customer123!
- Sample claim for an initial Lens walkthrough: CLM-DEMO-1002 (under review)

Administrator demo credentials:

- admin@claimflow.demo / Admin123!
- Pre-settlement gate claim: CLM-DEMO-1003 (approved)

## Suggested 3-minute demo

### 0:00–0:25 — State the problem

Use a concrete fictional settlement:

- Garage invoice: ₹42,500
- Surveyor assessment: ₹36,400
- Itemised deductions: ₹7,500
- Calculated payout after those deductions: ₹28,900
- Actual payout shown: ₹27,000

Ask: **Where did the additional ₹1,900 go?**

Position ClaimFlow as a settlement-transparency layer, not another claim-status tracker.

### 0:25–1:05 — Show the evidence workflow

1. Enter the customer demo account and open an accessible claim.
2. Launch Settlement Lens.
3. Add the settlement figures and the three fictional deduction lines: depreciation ₹5,200, compulsory deductible ₹1,000 and consumables ₹1,300.
4. Open **Policy Clause Finder**.
5. Load the built-in fictional sample wording or paste a fictional policy excerpt.
6. Run the lookup and show ranked candidate passages, unique explicitly resolved clause references and contextual exclusions/endorsements labelled as unverified relationships.
7. In the Evidence-to-resolution workspace, mark which core sources are present, compare the sample invoice/survey lines and prepare a draft with filename/page references.

Say explicitly that these are category-anchored lexical candidates (or optionally locally enabled dense/re-ranked candidates). They are not a decision that the deduction is covered or invalid. For a real review, the user must provide their own full policy wording and verify the schedule, add-ons, endorsements, exclusions and claim facts.

### 1:05–1:45 — Show the financial reconciliation

1. Set actual payout to ₹27,000.
2. Run the deterministic settlement audit.
3. Show the rupee waterfall and the ₹1,900 unexplained difference.
4. Explain that the backend uses Python Decimal arithmetic for the settlement calculation; the language model is not used for money calculations.
5. Open the flags and the questions to ask the insurer.

### 1:45–2:15 — Show the next action

Open the clarification / escalation pack. Show the item-wise question for the insurer and explain that the application prepares a draft; it does not file a complaint or decide legal eligibility.

### 2:15–3:00 — Show backend enforcement

1. Sign in as the administrator.
2. Open CLM-DEMO-1003.
3. Show that it starts in approved status.
4. Run the review and attempt the transition to settled.
5. Explain that the backend recomputes the review and requires acknowledgement plus a reason when review / warning flags exist.

The guard is enforced by the API, not only by a disabled frontend button.

## Optional AI extraction segment

Only include this segment when the backend has a working OpenAI API key and there is time to show it reliably.

1. Open the AI document reader on an accessible claim.
2. Load the fictional ₹1,900 gap packet.
3. Explain the consent prompt before sending the source to the configured provider.
4. Extract a draft and inspect the source excerpts.
5. Confirm and apply the draft, then manually verify the fields before running the audit.

Do not claim source matching proves that the model selected the correct financial line. Text quotes are checked against the provided text; image results require visual review.

## Screenshot and demo-video capture checklist

Use real screenshots from the running application, with fictional data only. Recommended captures:

- Customer dashboard with the claim register.
- Policy Clause Finder showing candidate passage excerpts and page references.
- Rupee waterfall showing the ₹1,900 gap.
- Questions / clarification pack.
- Admin pre-settlement guard with the acknowledgement requirement.

For a demo video, narrate the user problem first, show the application doing the work, and finish with the API-enforced guard. Avoid a long architecture monologue. Keep the video legible at normal speed and do not add copyrighted music.

## User validation plan

The repository does not claim that policyholders have validated this product yet. The worksheet in [user-validation-worksheet.md](user-validation-worksheet.md) contains five session scripts, consent language, a scorecard and a results template. Do not invent user counts, success rates, saved time or testimonials.

Before making an impact claim, run at least five short task-based sessions with people who have experience reading a motor-claim settlement or policy schedule, where practical. Use fictional or redacted documents; do not retain participants' real policy documents.

Suggested tasks:

1. Ask the participant to explain the difference between the entered assessment, deductions and payout.
2. Ask them to find the ₹1,900 gap.
3. Ask them to use the Policy Clause Finder for one deduction and explain what the candidate passage does and does not establish.
4. Ask them to identify the next question they would send the insurer.
5. Ask them to interpret the admin review warning.

Record only what is necessary:

| Field | What to capture |
|---|---|
| Participant code | Anonymous label such as P1; do not record unnecessary personal details |
| Task | Which task was attempted |
| Outcome | Completed, partially completed or not completed |
| Friction | Where they hesitated or misunderstood |
| Quote | Exact feedback only with permission |
| Change | What you changed or decided not to change |

Report the sample size and limitations. Five convenience-sampled sessions are usability feedback, not proof of industry-wide impact.

## Competition and reuse rules

Check the specific buildathon's own terms before submitting. Devfolio's general participant guidance says projects should generally be started during the event and that modified pre-existing work or continuation of older work may need organizer pre-approval. That is not automatically the rule for every event; ask the relevant organizer and disclose prior work where required.

References:

- [Devfolio judging criteria](https://guide.devfolio.co/docs/guide/judging)
- [Devfolio participant guidance on existing projects](https://guide.devfolio.co/docs/guide/participating-in-hackathons/judging-1)

## Judge-facing product boundaries

ClaimFlow currently:

- Reconciles settlement figures deterministically.
- Checks the presence of core evidence types without persisting the checklist.
- Suggests one-to-one invoice/survey line matches and flags ambiguous or unmatched lines for human review.
- Prepares a clarification dossier using user-supplied filenames, pages and excerpts; the dossier remains a draft and does not send messages.
- Extracts candidate settlement fields using optional consent-based AI extraction.
- Retrieves category-anchored policy passages, optionally enhanced by local embeddings/reranking, and resolves unique explicit clause references.
- Prepares questions and an escalation draft.
- Requires a fresh review before an administrator marks an approved claim as settled.

ClaimFlow does **not**:

- Decide whether a deduction is legally or contractually valid.
- Infer complete policy coverage from one matching paragraph.
- Prove that a clause is absent when no candidate is found.
- File a complaint or provide legal advice.
- Claim measured user impact until real user testing is performed.
