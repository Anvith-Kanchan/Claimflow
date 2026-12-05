import { useMemo, useState } from 'react';
import { ClipboardCopy, FileDown, Mail, X } from 'lucide-react';
import type { SettlementAuditResult } from './types';

type ResponseStage = 'not_sent' | 'waiting' | 'rejected' | 'unsatisfactory';

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 2,
});

function localDate(value = new Date()) {
  const y = value.getFullYear();
  const m = String(value.getMonth() + 1).padStart(2, '0');
  const d = String(value.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function addCalendarMonth(date: Date) {
  const day = date.getDate();
  date.setDate(1);
  date.setMonth(date.getMonth() + 1);
  const lastDay = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  date.setDate(Math.min(day, lastDay));
  return date;
}

function addCalendarYear(date: Date) {
  const month = date.getMonth();
  const day = date.getDate();
  date.setDate(1);
  date.setFullYear(date.getFullYear() + 1);
  date.setMonth(month);
  const lastDay = new Date(date.getFullYear(), month + 1, 0).getDate();
  date.setDate(Math.min(day, lastDay));
  return date;
}

export default function EscalationPack({ claimNumber, policyNumber, result }: {
  claimNumber: string;
  policyNumber: string;
  result: SettlementAuditResult;
}) {
  const [open, setOpen] = useState(false);
  const [insurerName, setInsurerName] = useState('');
  const [groEmail, setGroEmail] = useState('');
  const [responseStage, setResponseStage] = useState<ResponseStage>('not_sent');
  const [referenceDate, setReferenceDate] = useState('');
  const [copied, setCopied] = useState(false);

  const totals = result.totals;
  const noPayout = Number(totals.actual_payout) === 0;
  const latestOmbudsmanDate = useMemo(() => {
    if (!referenceDate || responseStage === 'not_sent') return '';
    const date = new Date(`${referenceDate}T12:00:00`);
    if (Number.isNaN(date.getTime())) return '';
    if (responseStage === 'waiting') addCalendarMonth(date);
    addCalendarYear(date);
    return localDate(date);
  }, [referenceDate, responseStage]);

  const groSubject = `Request for review and itemised settlement explanation – claim ${claimNumber}`;
  const groBody = [
    `To: ${groEmail || '[Insurer Grievance Redressal Officer email]'}`,
    `Insurer: ${insurerName || '[Insurer name]'}`,
    '',
    `Subject: ${groSubject}`,
    '',
    `Policy number: ${policyNumber}`,
    `Claim number: ${claimNumber}`,
    '',
    'Dear Grievance Redressal Officer,',
    '',
    'I request a written review of the settlement and an item-wise explanation of the figures below. I am not assuming that an arithmetic difference proves a coverage or policy breach. Please explain each adjustment against the policy schedule, applicable wording and surveyor report.',
    '',
    `Garage invoice: ${currency.format(Number(totals.garage_invoice))}`,
    `Surveyor-assessed amount: ${currency.format(Number(totals.surveyor_assessed))}`,
    `Itemised deductions entered: ${currency.format(Number(totals.itemised_deductions))}`,
    `Calculated payout after deductions: ${currency.format(Number(totals.calculated_payout))}`,
    `Actual payout received: ${currency.format(Number(totals.actual_payout))}`,
    `Unexplained difference: ${currency.format(Math.abs(Number(totals.unexplained_difference)))}`,
    '',
    'Please provide:',
    ...result.questions_to_ask.map((question, index) => `${index + 1}. ${question}`),
    '',
    ...(noPayout ? [
      'Additional nil-payout documents requested:',
      '- Formal written repudiation / denial letter, if the claim has been repudiated.',
      '- Exact policy exclusion, condition or warranty relied upon.',
      '- Complete surveyor / loss assessor report and item-wise assessment.',
      '- Calculation explaining why the payable amount is nil.',
      '',
    ] : []),
    'Please acknowledge this grievance, provide a complaint reference number, and respond in writing.',
    '',
    'Regards,',
    '[Policyholder name]',
    '[Contact details]',
  ].join('\n');

  const fullPackText = [
    'CLAIMFLOW LENS — CLARIFICATION & ESCALATION PACK',
    `Claim: ${claimNumber}`,
    `Policy: ${policyNumber}`,
    `Insurer: ${insurerName || '[Insurer name]'}`,
    '',
    '1. INSURER GRIEVANCE REDRESSAL OFFICER (GRO)',
    'Approach the insurer first. The IRDAI Protection of Policyholders’ Interests Master Circular says the insurer should acknowledge a grievance immediately and resolve it within 14 days, with reasons tied to policy terms if it is not accepted. Keep the dated acknowledgement and final response.',
    '',
    groBody,
    '',
    '2. IRDAI BIMA BHAROSA',
    'Bima Bharosa is an IRDAI grievance-monitoring and escalation route. A complaint registered there flows to the insurer system and the IRDAI repository. If the insurer does not resolve it within the prescribed timeframe or its response is unsatisfactory, the policyholder can request IRDAI review. This route is distinct from the Insurance Ombudsman; the Ombudsman does not require you to first exhaust Bima Bharosa.',
    'Official portal: https://bimabharosa.irdai.gov.in/',
    'IRDAI grievance information: https://bimabharosa.irdai.gov.in/Home/CallCenter',
    'Helpline: 155255 or 1800 4254 732 · Email: complaints@irdai.gov.in',
    '',
    '3. INSURANCE OMBUDSMAN (A SEPARATE ROUTE)',
    'The Council for Insurance Ombudsmen says the insurer / broker must first have been approached. You may generally approach the Ombudsman after an unsatisfactory or rejected response, or if there is no reply within one month. File within one year of the rejection / unsatisfactory decision or expiry of that month, as applicable. The current CIO guidance states that compensation sought must not exceed ₹50 lakh. Eligibility, eligible policy types, territorial jurisdiction and the bar on the same matter being pending before or decided by a court, consumer forum or arbitrator apply. Verify the current process before filing.',
    'Insurer GRO directory: https://irdai.gov.in/list-of-gros',
    'Official procedure: https://cioins.co.in/Procedure/Index',
    'Online complaint: https://cioins.co.in/Complaint/Online',
    '',
    'DOCUMENT CHECKLIST',
    '- Policy schedule and relevant add-on endorsements',
    '- Claim acknowledgement and claim number',
    '- Garage invoice and payment receipt',
    '- Surveyor / loss assessor report and item-wise assessment',
    '- Settlement, partial-settlement or repudiation letter',
    '- Grievance sent to insurer and dated acknowledgement',
    '- Insurer response, emails, SMS messages and Bima Bharosa token / status',
    '- Identity and other documents requested by the relevant forum',
    ...(noPayout ? [
      '',
      'NIL-PAYOUT CHECKLIST',
      '- Written decision confirming whether the claim was repudiated or accepted at nil value',
      '- Exact exclusion / policy condition relied upon',
      '- Complete surveyor report',
      '- Item-wise reasons and nil-payout calculation',
    ] : []),
    '',
    'Bima Bharosa and the Insurance Ombudsman are alternative escalation routes after the insurer stage; Bima Bharosa is not a compulsory prerequisite for an Ombudsman complaint.',
    'This pack is a preparation aid, not a legal opinion or a complaint filing. It does not establish that the insurer acted incorrectly. Check the current rules, jurisdiction, dates and documents before submitting. IRDAI / Bima Bharosa does not charge a fee for lodging a grievance.',
  ].join('\n');

  const copyPack = async () => {
    try {
      await navigator.clipboard.writeText(fullPackText);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const mailto = groEmail
    ? `mailto:${encodeURIComponent(groEmail)}?subject=${encodeURIComponent(groSubject)}&body=${encodeURIComponent(groBody.replace(/^To:.*\nInsurer:.*\n\n/, ''))}`
    : '';

  return <>
    <button type="button" className="button button-secondary escalation-open-button" onClick={() => setOpen(true)}>
      <FileDown size={15} /> Generate clarification & escalation pack
    </button>
    {open && <div className="audit-overlay escalation-overlay" role="presentation" onMouseDown={event => event.target === event.currentTarget && setOpen(false)}>
      <section className="audit-dialog escalation-dialog" role="dialog" aria-modal="true" aria-labelledby="escalation-title">
        <header className="audit-dialog-header">
          <div><span className="eyebrow">CLAIMFLOW LENS · NEXT STEPS</span><h2 id="escalation-title">Clarification & escalation pack</h2></div>
          <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label="Close escalation pack"><X size={19} /></button>
        </header>
        <div className="escalation-controls">
          <div className="audit-number-grid escalation-contact-grid">
            <label className="audit-label">Insurer name<input value={insurerName} onChange={event => setInsurerName(event.target.value)} placeholder="Enter the insurer shown on your policy" /></label>
            <label className="audit-label">GRO email (optional)<input type="email" value={groEmail} onChange={event => setGroEmail(event.target.value)} placeholder="Use the insurer's official website / policy" /></label>
          </div>
          <label className="audit-label">Where are you in the grievance process?
            <select value={responseStage} onChange={event => setResponseStage(event.target.value as ResponseStage)}>
              <option value="not_sent">Haven't sent a formal grievance to the insurer</option>
              <option value="waiting">Sent it; waiting for the insurer</option>
              <option value="rejected">Insurer rejected / repudiated the grievance</option>
              <option value="unsatisfactory">Insurer replied, but I am not satisfied</option>
            </select>
          </label>
          {(responseStage === 'rejected' || responseStage === 'unsatisfactory') && <label className="audit-label">Date of rejection / unsatisfactory decision
            <input type="date" value={referenceDate} onChange={event => setReferenceDate(event.target.value)} />
          </label>}
          {responseStage === 'waiting' && <>
            <label className="audit-label">Date you sent the last written grievance
              <input type="date" value={referenceDate} onChange={event => setReferenceDate(event.target.value)} />
            </label>
            <p className="escalation-guidance">Keep the dated acknowledgement. The Ombudsman no-reply condition is generally one month without a response from the insurer. Bima Bharosa can be used as an IRDAI escalation route when the complaint remains unresolved; it is separate from the Ombudsman route.</p>
          </>}
          {responseStage === 'not_sent' && <p className="escalation-guidance">Start with the insurer's grievance channel / GRO. Do not skip the insurer representation requirement for an Ombudsman complaint.</p>}
          {(responseStage === 'rejected' || responseStage === 'unsatisfactory' || responseStage === 'waiting') && <p className="escalation-guidance">{latestOmbudsmanDate ? `Indicative one-year filing date to verify: ${latestOmbudsmanDate}. ${responseStage === 'waiting' ? 'Calculated from one month after the last written grievance.' : 'Calculated from the insurer decision date.'} This is a reminder, not a legal determination of limitation.` : 'Enter the relevant date to calculate an indicative one-year reminder.'} Check eligibility and the latest CIO requirements.</p>}
        </div>

        <div className="escalation-print-sheet">
          <div className="escalation-print-heading">
            <span>CLAIMFLOW LENS</span>
            <h1>Clarification & escalation pack</h1>
            <p>Claim {claimNumber} · Policy {policyNumber}{insurerName ? ` · ${insurerName}` : ''}</p>
          </div>
          <section>
            <h2>1. Insurer Grievance Redressal Officer</h2>
            <p>Approach the insurer first. The IRDAI Protection of Policyholders’ Interests Master Circular says insurers should acknowledge grievances immediately and resolve them within 14 days, giving policy-term reasons if the complaint is not accepted. Keep the dated acknowledgement and resolution letter.</p>
            <div className="escalation-letter">
              <p><strong>To:</strong> {groEmail || '[Insurer GRO email — verify from official insurer source]'}</p>
              <p><strong>Subject:</strong> {groSubject}</p>
              <p>{groBody.split('\n').slice(3).join('\n')}</p>
            </div>
          </section>
          <section>
            <h2>2. IRDAI Bima Bharosa</h2>
            <p>For an unresolved or unsatisfactory insurer grievance, Bima Bharosa provides an integrated route to register and track the complaint. It sends complaint details to the insurer and maintains an IRDAI repository. The Ombudsman is a separate route after the insurer stage; Bima Bharosa is not a mandatory prerequisite for Ombudsman filing.</p>
            <p><strong>Portal:</strong> https://bimabharosa.irdai.gov.in/</p>
            <p><strong>GRO directory:</strong> https://irdai.gov.in/list-of-gros</p>
            <p><strong>Helpline:</strong> 155255 / 1800 4254 732 · <strong>Email:</strong> complaints@irdai.gov.in</p>
          </section>
          <section>
            <h2>3. Insurance Ombudsman</h2>
            <p>First complain to the insurer. The Council for Insurance Ombudsmen says you may approach after an unsatisfactory / rejected response or one month without a reply. File within one year of the decision or expiry of that month, as applicable. Compensation sought must not exceed ₹50 lakh under current CIO guidance. Check eligible policy type, territorial jurisdiction and ensure the same matter is not pending or already decided by a court, consumer forum or arbitrator.</p>
            <p><strong>Procedure:</strong> https://cioins.co.in/Procedure/Index</p>
            <p><strong>Online filing:</strong> https://cioins.co.in/Complaint/Online</p>
            {latestOmbudsmanDate && <p><strong>One-year date to verify:</strong> {latestOmbudsmanDate}</p>}
          </section>
          <section>
            <h2>Settlement summary</h2>
            <div className="escalation-summary-grid">
              <div><span>Garage invoice</span><strong>{currency.format(Number(totals.garage_invoice))}</strong></div>
              <div><span>Surveyor assessment</span><strong>{currency.format(Number(totals.surveyor_assessed))}</strong></div>
              <div><span>Deductions entered</span><strong>{currency.format(Number(totals.itemised_deductions))}</strong></div>
              <div><span>Actual payout</span><strong>{currency.format(Number(totals.actual_payout))}</strong></div>
              <div><span>Unexplained difference</span><strong>{currency.format(Math.abs(Number(totals.unexplained_difference)))}</strong></div>
            </div>
            <h3>Questions to be addressed</h3>
            <ol>{result.questions_to_ask.map((question, index) => <li key={index}>{question}</li>)}</ol>
          </section>
          {noPayout && <section>
            <h2>Nil-payout / repudiation document checklist</h2>
            <ul>
              <li>Formal written decision confirming repudiation or nil settlement</li>
              <li>Exact exclusion, condition or warranty relied upon</li>
              <li>Complete surveyor / loss assessor report</li>
              <li>Item-wise assessment and calculation supporting the nil payout</li>
            </ul>
          </section>}
          <section>
            <h2>Documents to attach</h2>
            <ul>
              <li>Policy schedule and applicable add-on wording</li>
              <li>Claim acknowledgement / claim number</li>
              <li>Garage invoice and payment receipt</li>
              <li>Surveyor report, settlement or repudiation letter</li>
              <li>Copy of the written grievance to insurer and its dated acknowledgement</li>
              <li>Insurer response, email / SMS trail and any Bima Bharosa token or status</li>
              <li>Identity and other documents requested by the relevant forum</li>
            </ul>
          </section>
          <p className="escalation-disclaimer">Preparation aid only — not legal advice, proof of insurer error or a complaint filing. Check current rules, dates, jurisdiction and documents before submitting. Do not share OTPs or make payments to anyone claiming to file or resolve a Bima Bharosa complaint.</p>
        </div>

        <div className="escalation-actions no-print">
          <button type="button" className="button button-secondary" onClick={copyPack}><ClipboardCopy size={15} />{copied ? 'Copied pack' : 'Copy full pack'}</button>
          {mailto && <a className="button button-secondary" href={mailto}><Mail size={15} /> Open GRO email</a>}
          <button type="button" className="button button-primary" onClick={() => window.print()}><FileDown size={15} /> Print / save as PDF</button>
        </div>
        <p className="escalation-footer no-print">The pack does not submit a complaint automatically. Confirm the GRO contact and all details before sending.</p>
      </section>
    </div>}
  </>;
}
