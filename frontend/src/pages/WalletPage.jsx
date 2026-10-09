import {useEffect,useState} from 'react';
import {useAuth} from '@clerk/react';
import {Link} from 'react-router-dom';
import AppShell from '../components/layout/AppShell';
import {useUserContext} from '../context/user-context';
import {apiFetch} from '../lib/api';
import {formatPaise} from '../lib/money';
export default function WalletPage(){
  const {profile}=useUserContext();const {getToken}=useAuth();
  const [data,setData]=useState(null),[error,setError]=useState('');
  useEffect(()=>{let active=true;apiFetch('/wallet/accounting',{getToken}).then(value=>{if(active)setData(value);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[getToken]);
  return <AppShell role={profile?.role}><h1 className="text-3xl font-bold mb-3">Project balances</h1><p className="text-gray-400 mb-6">Verified journal balances. Entitlements and reserved operations are separate from bank settlement.</p>
    {error&&<p role="alert">{error}</p>}{!data&&!error&&<p>Loading accounting…</p>}
    {data&&<><dl className="grid sm:grid-cols-2 gap-5">{Object.entries({earned_available_paise:'Earned entitlement',escrow_paise:'Project funds held',refund_entitlement_paise:'Refund entitlement',reserved_paise:'Provider operations reserved'}).map(([key,label])=><div className="border border-white/10 p-5 rounded-xl" key={key}><dt>{label}</dt><dd className="text-2xl">{formatPaise(data[key])}</dd></div>)}</dl><p className="my-5">Reusable wallet balances are not enabled. Bank credit: unverified.</p>
      <ul className="space-y-4">{data.projects.map(project=><li key={project.invoice_id} className="border border-white/10 rounded-xl p-4"><Link className="underline" to={`/invoices/${project.invoice_id}`}>{project.title}</Link><p>Remaining funds: {formatPaise(project.escrow_paise)} · Provider processed: {formatPaise(project.provider_processed_paise)}</p>{project.legacy_quarantined&&<p>Historical funding needs reconciliation.</p>}</li>)}</ul></>}
  </AppShell>;
}
