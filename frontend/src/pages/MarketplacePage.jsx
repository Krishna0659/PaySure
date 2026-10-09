import { useEffect, useState } from 'react'
import { useAuth } from '@clerk/react'
import AppShell from '../components/layout/AppShell'
import { useUserContext } from '../context/user-context'
import { apiFetch } from '../lib/api'

export default function MarketplacePage() {
  const { getToken } = useAuth()
  const { profile } = useUserContext()
  const [projects, setProjects] = useState([])
  const [proposals, setProposals] = useState({})
  const [message, setMessage] = useState('')
  const [pending, setPending] = useState(null)
  useEffect(() => {
    let active = true
    apiFetch('/marketplace/', { getToken }).then(data => {
      if (active) setProjects(data || [])
    }).catch(error => { if (active) setMessage(error.message) })
    return () => { active = false }
  }, [getToken])
  const apply = async id => {
    setPending(id)
    try {
      await apiFetch('/applications/', { getToken, method: 'POST', body: { invoice_id: id, proposal_text: proposals[id] || null } })
      setMessage('Application submitted. Private project details become available after assignment.')
    } catch (error) { setMessage(error.message) }
    finally { setPending(null) }
  }
  return <AppShell role={profile?.role}>
    <h1 className="text-3xl font-bold mb-3">Funded projects</h1>
    <p className="text-slate-400 mb-6">Public listings contain only the scope shared for applications. Project conversations, deliverables and financial records stay private.</p>
    {message && <p role="status" className="mb-4 text-emerald-300">{message}</p>}
    {!projects.length && <p>No open funded projects.</p>}
    <div className="grid gap-5 md:grid-cols-2">{projects.map(project => <article key={project.id} className="rounded-xl border border-white/10 bg-white/5 p-5">
      <h2 className="text-xl font-semibold">{project.title}</h2>
      <p className="my-3 text-slate-300">{project.public_summary || 'No public summary provided.'}</p>
      <p className="mb-4">₹{Number(project.total_amount).toLocaleString('en-IN')}</p>
      {profile?.role === 'freelancer' && <>
        <textarea aria-label={`Proposal for ${project.title}`} value={proposals[project.id] || ''} onChange={e => setProposals({ ...proposals, [project.id]: e.target.value })} className="w-full rounded border border-white/20 bg-black/20 p-3" />
        <button disabled={pending === project.id} onClick={() => apply(project.id)} className="mt-3 rounded bg-emerald-700 px-4 py-2">{pending === project.id ? 'Submitting…' : 'Apply'}</button>
      </>}
    </article>)}</div>
  </AppShell>
}
