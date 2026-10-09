import {useEffect,useState} from 'react';
import {useAuth} from '@clerk/react';
import AppShell from '../components/layout/AppShell';
import {useUserContext} from '../context/user-context';
import {apiFetch} from '../lib/api';
export default function AccountPage(){
  const {profile,setProfile}=useUserContext();const {getToken}=useAuth();
  const [name,setName]=useState(null),[phone,setPhone]=useState(null),[reference,setReference]=useState('');
  const [closure,setClosure]=useState(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{apiFetch('/account/closure',{getToken}).then(setClosure).catch(e=>setError(e.message));},[getToken]);
  async function perform(fn){setBusy(true);setError('');setNotice('');try{await fn();}catch(e){setError(e.message);}finally{setBusy(false);}}
  async function exportData(){const data=await apiFetch('/account/export',{getToken,method:'POST'});const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='paysure-account-export.json';a.click();URL.revokeObjectURL(url);setNotice('Account export downloaded. Keep it private.');}
  return <AppShell role={profile?.role}><h1 className="text-3xl font-bold mb-5">Account and privacy</h1>
    {error&&<p role="alert" className="text-red-300 my-3">{error}</p>}{notice&&<p role="status">{notice}</p>}
    <form className="space-y-3 border border-white/10 p-5 rounded-xl" onSubmit={e=>{e.preventDefault();perform(async()=>{const value=await apiFetch('/users/me',{getToken,method:'PUT',body:{full_name:name??profile.full_name,phone:phone??profile.phone}});setProfile(value);setNotice('Profile saved.');});}}>
      <label className="block">Full name<input required maxLength={255} className="block bg-transparent border p-2" value={name??profile?.full_name??''} onChange={e=>setName(e.target.value)}/></label>
      <label className="block">Phone<input maxLength={20} className="block bg-transparent border p-2" value={phone??profile?.phone??''} onChange={e=>setPhone(e.target.value)}/></label>
      <p>Role: {profile?.role}. Identity and role changes require the controlled support process.</p><button disabled={busy} className="border rounded px-4 py-2">Save profile</button>
    </form>
    {profile?.role==='freelancer'&&<form className="my-5 space-y-3" onSubmit={e=>{e.preventDefault();perform(async()=>{await apiFetch('/users/me/beneficiary',{getToken,method:'POST',body:{account_reference:reference}});setNotice('Partner reference verified; cooling-off period applies.');});}}><label>Partner linked-account reference<input className="block bg-transparent border p-2" value={reference} onChange={e=>setReference(e.target.value)} placeholder="acc_…"/></label><p>Complete verification with the approved payment partner. Do not upload identity or bank documents here. Recent MFA is required.</p><button disabled={busy} className="border rounded p-2">Verify beneficiary reference</button></form>}
    <section className="my-6 space-y-3"><h2 className="text-xl">Data export and closure</h2><p>Export and closure require recent MFA. Closure preserves financial obligations and case evidence. Pseudonymization requires the approved retention period and an audited review.</p>
      <button disabled={busy} className="border rounded p-2 mr-3" onClick={()=>perform(exportData)}>Download my data</button>
      <button disabled={busy} className="border rounded p-2" onClick={()=>perform(async()=>{setClosure(await apiFetch('/account/closure',{getToken,method:'POST'}));setNotice('Closure request recorded; review its status below.');})}>Request account closure</button>
      {closure&&<div><p>Status: {closure.status}</p><ul>{(closure.blockers||[]).map(b=><li key={b}>{b}</li>)}</ul><p>Eligible after: {closure.eligible_after||'Approved retention policy pending'}</p></div>}
    </section>
  </AppShell>;
}
