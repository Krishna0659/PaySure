import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '@clerk/react';
import { apiFetch } from '../lib/api';
import { formatPaise, toPaise } from '../lib/money';

export default function ProjectSettlementPanel({invoice, profile, onChange}) {
  const {getToken}=useAuth();
  const [data,setData]=useState(null), [error,setError]=useState(''), [busy,setBusy]=useState(false);
  const [amount,setAmount]=useState(''), [evidence,setEvidence]=useState('');
  const [awards,setAwards]=useState({});
  const load=useCallback(async () => {
    const [accounting,policy,exits,history,notifications,cases]=await Promise.all([
      apiFetch(`/invoices/${invoice.id}/accounting`,{getToken}),apiFetch(`/invoices/${invoice.id}/approval-policy`,{getToken}),
      apiFetch(`/invoices/${invoice.id}/exits`,{getToken}),apiFetch(`/invoices/${invoice.id}/history`,{getToken}),
      apiFetch('/notifications',{getToken}),apiFetch('/disputes/my',{getToken})]);
    setData({accounting,policy,exits,history,notifications:notifications.filter(n=>n.invoice_id===invoice.id),cases:cases.filter(c=>invoice.milestones?.some(m=>m.id===c.milestone_id))});
  },[invoice.id,invoice.milestones,getToken]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- state is updated after the external API request resolves.
  useEffect(()=>{let active=true;load().catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[load]);
  async function action(path,body) {
    setBusy(true);setError('');
    try {await apiFetch(path,{getToken,method:'POST',body});await load();await onChange();}
    catch(e){setError(e.message);}
    finally{setBusy(false);}
  }
  const client=profile.id===invoice.client_id;
  const pending=invoice.milestones?.filter(m=>!['released','refunded','settled'].includes(m.status))||[];
  return <section className="my-6 rounded-xl border border-white/10 p-5 space-y-4" aria-label="Project accounting and rights">
    <h2 className="text-lg font-semibold">Accounting and project rights</h2>
    {error&&<p role="alert" className="text-red-300">{error}</p>}
    {data&&<>
      <dl className="grid gap-3 sm:grid-cols-3">{Object.entries({funded_paise:'Verified funding',escrow_paise:'Remaining project funds',earned_available_paise:'Earned entitlement',refund_entitlement_paise:'Refund entitlement',reserved_paise:'Provider operations reserved',provider_processed_paise:'Provider processed'}).map(([key,label])=><div key={key}><dt className="text-sm text-gray-400">{label}</dt><dd>{formatPaise(data.accounting[key])}</dd></div>)}</dl>
      <p className="text-sm text-gray-400">Bank credit is unverified. Earned and refund entitlements are accounting allocations; they do not confirm a bank payment.</p>
      {data.accounting.legacy_quarantined&&<p role="alert">Historical balances require reconciliation before movement.</p>}
      <ul>{data.accounting.settlements.map(s=><li key={s.id}>{s.kind}: {formatPaise(s.amount_paise)} · {s.status} · {s.bank_status}</li>)}</ul>
      <form onSubmit={e=>{e.preventDefault();try{action(`/invoices/${invoice.id}/settlements`,{kind:client?'refund':'transfer',amount_paise:toPaise(amount),idempotency_key:crypto.randomUUID()});}catch(err){setError(err.message);}}} className="flex flex-wrap gap-3">
        <label>Amount (INR) <input className="bg-transparent border rounded p-2" value={amount} onChange={e=>setAmount(e.target.value)} inputMode="decimal"/></label>
        <button disabled={busy} className="border rounded px-3">Request {client?'original-source refund':'provider transfer'}</button>
      </form>
      <p className="text-sm text-gray-400">Partner approval, verified funds and recent MFA are required. Transfers also require an approved beneficiary.</p>
      <details><summary>Automatic approval policy</summary><p>Optional version {data.policy.offered_version}: 24 hours after the client explicitly acknowledges a submission notification. Both parties must accept. Disputes stop release.</p>
        <p>Client accepted: {data.policy.acceptance?.client_accepted_at?'Yes':'No'} · Freelancer accepted: {data.policy.acceptance?.freelancer_accepted_at?'Yes':'No'}</p>
        <button disabled={busy} onClick={()=>action(`/invoices/${invoice.id}/approval-policy/accept`,{version:data.policy.offered_version})}>Accept this policy</button>
      </details>
      <details><summary>Notifications and submission acknowledgements</summary><ul>{data.notifications.map(n=><li className="my-2" key={n.id}>{n.payload.kind} · {n.status}{!n.read_at&&<button className="ml-3 underline" disabled={busy} onClick={()=>action(`/notifications/${n.id}/read`)}>I have read this notification</button>}</li>)}</ul></details>
      <details><summary>Cancellation and mutual exit</summary>
        {client&&<button disabled={busy} onClick={()=>action(`/invoices/${invoice.id}/cancel`)}>Cancel unassigned or unfunded project</button>}
        <p>Assigned work requires both parties' agreement or dispute adjudication. Propose how much the freelancer receives for each remaining milestone; the rest becomes refund entitlement.</p>
        {pending.map(m=><label className="block my-2" key={m.id}>{m.title}: award in paise (maximum {Math.round(Number(m.amount)*100)}) <input type="number" min="0" step="1" className="bg-transparent border" value={awards[m.id]||'0'} onChange={e=>setAwards({...awards,[m.id]:e.target.value})}/></label>)}
        <button disabled={busy} onClick={()=>action(`/invoices/${invoice.id}/exits`,{awards:Object.fromEntries(pending.map(m=>[m.id,Number(awards[m.id]||0)]))})}>Propose exit allocation</button>
        {data.exits.map(exit=><div key={exit.id} className="my-3"><p>Exit {exit.status}: {JSON.stringify(exit.terms.awards)}</p>{exit.status==='pending'&&exit.proposer_id!==profile.id&&<button disabled={busy} onClick={()=>action(`/exits/${exit.id}/accept`)}>Accept these allocations</button>}</div>)}
      </details>
      <details><summary>Dispute evidence and history</summary><label>Evidence or appeal reason<textarea className="block w-full bg-transparent border" maxLength={20000} value={evidence} onChange={e=>setEvidence(e.target.value)}/></label>
        {data.cases.map(c=><div className="my-3" key={c.id}><p>{c.reason} · {c.status} · Evidence deadline: {c.evidence_deadline||'Legacy review required'}</p><button disabled={busy||!evidence.trim()} onClick={()=>action(`/disputes/${c.id}/${['open','under_review'].includes(c.status)?'evidence':'appeal'}`,{content:evidence})}>{['open','under_review'].includes(c.status)?'Submit evidence':'Request independent appeal'}</button></div>)}
        <ul>{data.history.map(event=><li key={event.id}>{event.kind} · {new Date(event.created_at).toLocaleString()}<pre className="whitespace-pre-wrap text-sm">{JSON.stringify(event.payload,null,2)}</pre></li>)}</ul>
      </details>
    </>}
  </section>;
}
