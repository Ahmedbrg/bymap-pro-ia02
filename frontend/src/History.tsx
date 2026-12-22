import { useEffect, useState } from 'react'
import { Check, ChevronRight, FileClock, Search } from 'lucide-react'
import { api, labels, type Proposal } from './api'

const mode = { text: 'Texte', voice: 'Vocal', photo: 'Photo' }

export default function History({ timeline, select }: {
  timeline: boolean; select: (item: Proposal) => void
}) {
  const [items, setItems] = useState<Proposal[]>([])
  const [query, setQuery] = useState('')
  const [notice, setNotice] = useState('Chargement…')
  useEffect(() => {
    api.history().then(result => {
      setItems(result)
      setNotice(result.length ? 'Aucune offre correspondante.' : 'Vos prochains brouillons apparaîtront ici.')
    }).catch(error => setNotice(error.message))
  }, [])
  const rows = items.filter(item => [item.shop.name, item.draft.offer.title, item.source_text]
    .join(' ').toLowerCase().includes(query.toLowerCase()))
  return <section className="card history">
    <label className="search"><Search/><input type="search" aria-label="Rechercher" value={query}
      placeholder="Rechercher une offre ou un commerce" onChange={e => setQuery(e.target.value)}/></label>
    {rows.length === 0 && <p>{notice}</p>}
    {rows.map(item => <button key={item.id} onClick={() => select(item)} className="history-row">
      <span className="list-mark">{item.approved_at ? <Check/> : <FileClock/>}</span>
      <span className="title-group"><b>{item.draft.offer.title || 'Offre sans titre'}</b>
        <small>{item.shop.name} · {item.shop.city} · {mode[item.source_type]}</small>
        {timeline && <small>{labels[item.engine]} · Version {item.revision} · Voir l’original et la dernière version</small>}
      </span>
      <span className="status-group">
        <b>{item.approved_at ? 'Approuvée' : 'Brouillon'}</b>
        <small>{new Date(item.updated_at).toLocaleString('fr-FR', {dateStyle:'short',timeStyle:'short'})}</small>
      </span>
      <ChevronRight/>
    </button>)}
  </section>
}

export function Original({ item, resume }: { item: Proposal; resume: () => void }) {
  return <div className="stack">
    <p>{item.shop.name} · {mode[item.source_type]} · {labels[item.engine]}</p>
    <h3>Demande d’origine</h3>
    <div className="quote" dir="auto">{item.source_text}</div>
    {[item.generated, item.draft].map((draft, i) => <section className="snapshot" key={i}>
      <h3>{i === 0 ? 'Proposition initiale' : item.approved_at ? 'Version approuvée' : 'Dernier brouillon'}</h3>
      <strong>{draft.offer.title}</strong>
      <p>{draft.posts.fr}</p><p dir="rtl">{draft.posts.ar}</p><p dir="rtl">{draft.posts.derja}</p>
      <details><summary>Données structurées</summary><pre>{JSON.stringify(draft.offer, null, 2)}</pre></details>
    </section>)}
    <button className="primary" onClick={resume}>Ouvrir l’offre</button>
  </div>
}
