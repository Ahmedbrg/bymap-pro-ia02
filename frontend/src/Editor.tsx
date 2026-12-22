import { useState } from 'react'
import { CalendarDays, Check, CheckCircle2, ChevronDown, ChevronUp, CircleAlert, Copy, ImageOff, Pencil, Percent, ScanText } from 'lucide-react'
import { languages, type Draft, type Offer, type Posts, type Shop } from './api'
import { ShopBadge } from './ui'

const money = (amount: number) => amount.toLocaleString('fr-FR', { maximumFractionDigits: 3 }) + ' DT'
const formatDate = (date: string) => new Date(date + 'T12:00:00').toLocaleDateString('fr-FR', {
  day: 'numeric', month: 'short', year: 'numeric',
})

function suggestedTitle(offer: Offer) {
  const lot = offer.conditions?.match(/^Lot de (\d+)\b/i)
  const products = offer.products.join(' + ')
  const title = lot ? lot[1] + ' ' + products : [products, offer.discount].filter(Boolean).join(' · ')
  return title.trim().slice(0, 200)
}

export function Facts({ draft, edit }: { draft: Draft; edit: (offer: Offer) => void }) {
  const o = draft.offer
  const [showDiscount, setShowDiscount] = useState(!!o.discount || o.price === null)
  const [products, setProducts] = useState(o.products.join(', '))
  const [price, setPrice] = useState(o.price?.toString().replace('.', ',') || '')
  function update(values: Partial<Offer>) {
    const next = { ...o, ...values }
    // Conserver le titre si le commerçant l’a personnalisé.
    if (o.title === suggestedTitle(o)) next.title = suggestedTitle(next)
    edit(next)
  }
  const missing = !o.products.length || (o.price == null && !o.discount) || !o.start_date || !o.end_date
  return <section className="facts">
    <div className="line">
      <h3>Détails de l’offre{!missing && !draft.warnings.length && <CheckCircle2 className="valid" size={17}/>}</h3>
      <button className="link discount" onClick={() => setShowDiscount(!showDiscount)} aria-expanded={showDiscount}>
        <Percent size={14}/>Remise{showDiscount ? <ChevronUp size={14}/> : <ChevronDown size={14}/>}
      </button>
    </div>
    {draft.warnings.map(w => <div className="warning" key={w}><CircleAlert/>{w}</div>)}
    <div className="form-grid">
      <label>Produits
        <input value={products} placeholder="À compléter" dir="auto" className={!o.products.length ? 'empty' : ''}
          onChange={e => {
            const raw = e.target.value
            const list = raw.split(',').map(p => p.trim()).filter(Boolean)
            setProducts(raw)
            update({ products: list })
          }}/>
      </label>
      <label>{o.conditions?.startsWith('Lot de') ? 'Prix du lot' : 'Prix'}
        <span className="control"><input inputMode="decimal" value={price} placeholder={o.discount ? 'Facultatif' : 'À compléter'}
          className={o.price === null && !o.discount ? 'empty' : ''}
          onChange={e => {
            const raw = e.target.value
            if (!/^\d{0,7}([,.]\d{0,3})?$/.test(raw)) return
            setPrice(raw)
            const amount = parseFloat(raw.replace(',', '.'))
            update({ price: isNaN(amount) ? null : amount })
          }}/><b>DT</b></span>
      </label>
      {showDiscount && <label className="wide">Remise ou avantage
        <input placeholder="Ex. 20 %" value={o.discount ?? ''} maxLength={160}
          onChange={e => update({ discount: e.target.value || null })}/></label>}
      {(['start_date', 'end_date'] as const).map(key =>
        <label key={key}>{key === 'start_date' ? 'Début' : 'Fin'}
          <span className={'date-field' + (!o[key] ? ' empty' : '')}>
            <input type="date" value={o[key] ?? ''} aria-label={key === 'start_date' ? 'Début' : 'Fin'}
              onChange={e => update({ [key]: e.target.value || null })}/>
            <span>{o[key] ? o[key].split('-').reverse().join('/') : 'À compléter'}</span><CalendarDays size={16}/>
          </span>
        </label>)}
      <label className="wide">Conditions <small>· facultatif</small>
        <input value={o.conditions ?? ''} maxLength={800} dir="auto" placeholder="À compléter"
          onChange={e => update({ conditions: e.target.value || null })}/>
      </label>
    </div>
  </section>
}

export function Preview({ draft, shop, editable, edit, showPicture, removePicture }: {
  draft?: Draft; shop: Shop; editable: boolean; edit: () => void; showPicture: boolean; removePicture: () => void
}) {
  const [lang, setLang] = useState<keyof Posts>('fr')
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState(false)
  const o = draft?.offer
  async function copy() {
    if (!draft) return
    try {
      await navigator.clipboard.writeText(draft.posts[lang])
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch { setCopyError(true) }
  }
  return <section className="card preview">
    <div className="line">
      <h2>Aperçu de la publication</h2>
      {draft && <button className="icon" onClick={copy} aria-label="Copier le texte" title="Copier le texte">
        {copied ? <Check/> : <Copy/>}</button>}
    </div>
    {copyError && <small>Sélectionnez le texte pour le copier.</small>}
    <div className="languages">
      {Object.entries(languages).map(([key, label]) =>
        <button key={key} aria-pressed={key === lang} onClick={() => setLang(key as keyof Posts)}>{label}</button>)}
    </div>
    {!draft || !o ? <div className="preview-empty"><ScanText size={42}/><h3>Aperçu de votre offre</h3>
      <p>Ajoutez un texte, une photo ou un vocal pour préparer les trois versions.</p></div> :
      <article>
        <div className="line author"><ShopBadge shop={shop}/>
          {editable && <button className="link" onClick={edit}><Pencil size={15}/>Modifier</button>}</div>
        {showPicture && <div className="hero">
          <img src="/thon.webp" alt="Deux pizzas au thon, exemple de présentation"/>
          {editable && <button onClick={removePicture} className="icon" title="Masquer l’illustration de démonstration"
            aria-label="Masquer l’illustration de démonstration"><ImageOff size={16}/></button>}
        </div>}
        <div className={showPicture ? 'offer-line' : 'offer-line ticket'}>
          <h3 dir="auto">{o.title || 'Titre à compléter'}</h3>
          {o.price !== null && <strong>{money(o.price)}</strong>}
        </div>
        <p dir={lang === 'fr' ? 'ltr' : 'rtl'} lang={lang === 'fr' ? 'fr' : 'ar'}>{draft.posts[lang]}</p>
        <div className="period"><CalendarDays size={16}/>
          {o.start_date && o.end_date ? formatDate(o.start_date) + ' – ' + formatDate(o.end_date) : 'Dates à compléter'}
        </div>
      </article>}
  </section>
}

export function PostForm({ draft, apply }: { draft: Draft; apply: (draft: Draft) => void }) {
  const [title, setTitle] = useState(draft.offer.title)
  const [posts, setPosts] = useState(draft.posts)
  return <form className="stack" onSubmit={e => {
    e.preventDefault()
    apply({ ...draft, offer: { ...draft.offer, title }, posts })
  }}>
    <label>Titre<input dir="auto" required value={title} maxLength={200} onChange={e => setTitle(e.target.value)}/></label>
    {(Object.keys(posts) as (keyof Posts)[]).map(key => <label key={key}>{languages[key]}
      <textarea required maxLength={2500} dir={key === 'fr' ? 'ltr' : 'rtl'} value={posts[key]}
        onChange={e => setPosts({ ...posts, [key]: e.target.value })}/>
    </label>)}
    <small>Modifier ensuite un produit, une date ou un prix réécrira les trois textes.</small>
    <button className="primary">Appliquer les modifications</button>
  </form>
}
