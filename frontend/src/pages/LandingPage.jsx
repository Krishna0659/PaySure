import { useState } from 'react'
import { motion, useReducedMotion } from 'framer-motion'
import { ArrowRight, ArrowUpRight, Check, CirclePlay, FileText, LockKeyhole, Layers, ShieldCheck, Wallet } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import '../styles/landing.css'

const milestones = [
  { name: 'Wireframes', amount: '₹10,000', held: '₹50,000', progress: 0 },
  { name: 'Visual design', amount: '₹25,000', held: '₹40,000', progress: 20 },
  { name: 'Developer handoff', amount: '₹15,000', held: '₹15,000', progress: 70 },
]

const steps = [
  [FileText, 'Agree on the work', 'Create an invoice with a clear deliverable and price for each milestone.'],
  [LockKeyhole, 'Fund the project', 'The client deposits the invoice amount into escrow before work begins.'],
  [Wallet, 'Review and release', 'Submit each deliverable for review. Approval releases that milestone’s payment.'],
]

function Brand() {
  return <span className="ps-brand"><ShieldCheck size={28} />PaySure</span>
}

function Preview() {
  const [selected, setSelected] = useState(1)
  const current = milestones[selected]
  return (
    <aside className="ps-preview" aria-label="Interactive example invoice">
      <div className="ps-row">
        <span className="ps-caption"><Layers size={16} /> Example project</span>
        <span className="ps-status"><LockKeyhole size={13} /> In escrow</span>
      </div>
      <h2>Website redesign</h2>
      <div className="ps-row ps-balance" aria-live="polite" aria-atomic="true">
        <strong key={selected}>{current.held}</strong>
        <span>held of ₹50,000</span>
      </div>
      <div className="ps-track"><div style={{ width: current.progress + '%' }} /></div>
      <div className="ps-row ps-hint"><span>Preview a milestone</span><span>{current.progress}% released</span></div>
      {milestones.map((item, i) => (
        <button key={item.name} type="button" aria-pressed={selected === i}
          className="ps-stage" onClick={() => setSelected(i)}>
          <span className="ps-index">{i < selected ? <Check size={15} /> : i + 1}</span>
          {item.name}<b>{item.amount}</b>
        </button>
      ))}
    </aside>
  )
}

export default function LandingPage() {
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false)
  const reduced = useReducedMotion()

  const handleGetStarted = () => {
    setLeaving(true)
    setTimeout(() => navigate('/login'), 650)
  }

  const jump = id => document.getElementById(id)?.scrollIntoView({ behavior: reduced ? 'instant' : 'smooth' })
  const start = <button className="ps-action" onClick={handleGetStarted}>Get Started <ArrowRight size={18} /></button>

  return (
    <motion.div className="ps-home" animate={{ opacity: leaving ? 0 : 1 }}
      transition={{ duration: reduced ? 0 : 0.6 }}>
      <nav className="ps-wrap ps-row">
        <Brand />
        <div className="ps-links">
          <button onClick={() => jump('how-it-works')}>How it works</button>
          <button onClick={() => jump('stats')}>Features</button>
          <button onClick={() => jump('cta')}>Pricing</button>
        </div>
        {start}
      </nav>
      <main>
        <section className="ps-wrap ps-hero">
          <svg className="ps-wave" viewBox="0 0 1200 640" aria-hidden="true">
            {Array.from({ length: 42 }, (_, i) => (
              <path key={i} d={`M0 ${510+i*3} C440 ${530-i*9} 470 ${-250+i*22} 800 ${260+i*6} S1100 ${400-i*10} 1200 ${100+i*6}`} />
            ))}
          </svg>
          <div className="ps-copy">
            <span className="ps-caption">Milestone-based escrow</span>
            <h1>Freelance work.<br /><em>Fair payments.</em></h1>
            <p>Agree on milestones, hold funds in escrow, and release payments as work gets approved. Both sides can see where the money stands.</p>
            <div className="ps-actions">{start}
              <button onClick={() => jump('how-it-works')}><CirclePlay size={20} /> See how it works</button>
            </div>
          </div>
          <Preview />
        </section>
        <section className="ps-wrap ps-steps" id="how-it-works">
          <span className="ps-caption">How it works</span>
          <h2>From invoice to payout</h2>
          <div className="ps-grid">
            {steps.map(([Icon, title, detail], i) => (
              <motion.article key={title} initial={reduced ? false : { y: 24 }}
                whileInView={{ y: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.09 }}>
                <div className="ps-row"><Icon size={25} /> 0{i + 1}</div>
                <h3>{title}</h3><p>{detail}</p>
              </motion.article>
            ))}
          </div>
        </section>
        <section className="ps-wrap ps-details" id="stats">
          <h2>Project tools</h2>
          <div>
            {[
              ['Milestone invoices', 'Break a project into smaller deliverables so each payment has a clear purpose.'],
              ['File submissions', 'Attach work to the relevant milestone so the client can review it in context.'],
              ['Dispute review', 'If an issue arises, raise a dispute for an administrator to review.'],
            ].map(([title, detail]) => (
              <details key={title}><summary>{title}<ArrowUpRight size={20} /></summary><p>{detail}</p></details>
            ))}
          </div>
        </section>
        <section id="cta" className="ps-wrap ps-end">
          <span className="ps-caption">Pricing by milestone</span>
          <h2>Set the price for each deliverable.</h2>
          <p>Agree on the total project amount together before funding.</p>
          <div className="ps-actions">{start}<button onClick={() => jump('how-it-works')}>Watch Demo <CirclePlay size={18} /></button></div>
        </section>
      </main>
      <footer className="ps-wrap ps-row">
        <Brand />
        <div className="ps-links">{['Privacy', 'Terms', 'Docs', 'Contact'].map(label => <a key={label} href="#">{label}</a>)}</div>
        <small>© PaySure</small>
      </footer>
    </motion.div>
  )
}
