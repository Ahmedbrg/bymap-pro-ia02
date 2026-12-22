import { useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, CircleAlert, House, Info, LockKeyhole, MapPin, Plus, Save, ShieldCheck, Sparkles, X } from 'lucide-react'
import { api, demoShop, demoText, labels, type Draft, type Engine, type Health, type Mode, type Offer, type Proposal, type Shop } from './api'
import { Modal, Profile, Sidebar, type Page, type Panel } from './ui'
import Source from './Source'
import { Facts, PostForm, Preview } from './Editor'
import History, { Original } from './History'

const headings = { edit: 'Créer une offre', offers: 'Mes offres', history: 'Historique' }
const dialogs = { shop: 'Mon commerce', settings: 'Paramètres', help: 'Utiliser le copilote',
  original: 'Historique de l’offre', approve: 'Confirmer l’approbation', posts: 'Modifier la publication' }

export default function App() {
  const [page, setPage] = useState<Page>('edit')
  const [panel, setPanel] = useState<Panel>()
  const [health, setHealth] = useState<Health>()
  const [engine, setEngine] = useState<Engine>('rules')
  const [shop, setShop] = useState<Shop>(demoShop)
  const [mode, setMode] = useState<Mode>('text')
  const [text, setText] = useState(demoText)
  const [file, setFile] = useState<File>()
  const [record, setRecord] = useState<Proposal>()
  const [draft, setDraft] = useState<Draft>()
  const [inspected, setInspected] = useState<Proposal>()
  const [picture, setPicture] = useState(true)
  const [busy, setBusy] = useState(false)
  const [updating, setUpdating] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const sequence = useRef(0)
  const approved = !!record?.approved_at

  function display(item: Proposal) {
    sequence.current++
    setUpdating(false)
    setRecord(item)
    setDraft(item.draft)
    setText(item.source_text)
    setShop(item.shop)
    setMode(item.source_type)
    setPage('edit')
    setError('')
    setPanel(undefined)
  }

  useEffect(() => {
    api.health().then(info => {
      setHealth(info)
      setEngine(info.engine)
    }).catch(err => setError(err.message))
    // L'exemple d'accueil ne crée pas de ligne en base et ne consomme pas de quota.
    api.generate(demoShop, demoText, 'rules', undefined, false)
      .then(example => { if (sequence.current === 0) display(example) })
      .catch(err => setError(err.message))
  }, [])

  useEffect(() => {
    if (!success) return
    const timer = setTimeout(() => setSuccess(''), 3400)
    return () => clearTimeout(timer)
  }, [success])

  function clearResult() {
    sequence.current++
    setUpdating(false)
    setRecord(undefined)
    setDraft(undefined)
    setError('')
    setSuccess('')
    setPicture(false)
  }
  function reset(source: Mode = 'text', profile = shop) {
    clearResult()
    setShop(profile)
    setMode(source)
    setText('')
    setFile(undefined)
    setPage('edit')
    setPanel(undefined)
    window.scrollTo(0, 0)
  }
  function loadItem(item: Proposal) {
    setFile(undefined)
    setPicture(false)
    display(item)
    window.scrollTo(0, 0)
  }

  async function generate() {
    const request = ++sequence.current
    setBusy(true)
    setError('')
    try {
      const next = await api.generate(shop, text, engine, text ? undefined : file)
      if (request !== sequence.current) return
      display(next)
      setSuccess('Brouillon créé · ' + labels[next.engine])
    } catch (err) { if (request === sequence.current) setError((err as Error).message) }
    finally { setBusy(false) }
  }

  // Ignore les réponses tardives si le commerçant a déjà changé une autre valeur.
  function updateFacts(offer: Offer) {
    if (!draft) return
    const request = ++sequence.current
    setDraft({ ...draft, offer })
    setUpdating(true)
    setError('')
    window.setTimeout(async () => {
      if (request !== sequence.current) return
      try {
        const result = await api.compose(shop, offer)
        if (request === sequence.current) setDraft({ ...result, offer })
      } catch (err) {
        if (request === sequence.current) setError((err as Error).message)
      } finally {
        if (request === sequence.current) setUpdating(false)
      }
    }, 220)
  }

  async function editPosts(value: Draft) {
    setPanel(undefined)
    setBusy(true)
    try {
      setDraft(await api.compose(shop, value.offer, value.posts))
      setError('')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function save(approve: boolean) {
    if (!record || !draft) return
    setPanel(undefined)
    setBusy(true)
    setError('')
    try {
      const saved = record.id ? record : await api.generate(shop, record.source_text, 'rules')
      setRecord(saved)
      const next = await api.save(saved, draft, approve)
      display(next)
      setSuccess(approve ? 'Offre approuvée. Rien n’a été publié.' : 'Brouillon enregistré.')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const required = draft?.missing.filter(k => k !== 'conditions') || []
  const invalidDates = !!(draft?.offer.start_date && draft?.offer.end_date && draft.offer.end_date < draft.offer.start_date)
  const locked = busy || updating
  const demoPicture = picture && !!draft?.offer.products.some(p => /pizza.*thon/i.test(p))
  const newOffer = () => reset()
  return <div className="layout">
    <Sidebar page={page} shop={shop} open={setPanel} go={setPage} create={newOffer}/>
    <main>
      <header>
        <div className="breadcrumb"><House size={17}/>Espace Pro<ChevronRight size={15}/><b>{page === 'edit' ? 'Copilote' : headings[page]}</b></div>
        <div className="mobile-brand"><img src="/mark.svg" alt=""/>ByMap <b>PRO</b></div>
        <div className="utilities">
          <button className="city" onClick={() => setPanel('shop')}><MapPin size={16}/>{shop.city}</button>
          <button className="engine" onClick={() => setPanel('settings')}><span/>{health ? labels[engine] : 'Connexion…'}</button>
          <button aria-label="Comment ça marche ?" className="icon" onClick={() => setPanel('help')}><Info size={19}/></button>
        </div>
      </header>
      <div className="workspace">
        <div className="line heading">
          <div className="heading-title">
            <h1>{approved && page === 'edit' ? 'Votre offre' : headings[page]}</h1>
            {page === 'edit' && draft && <span className={approved ? 'badge ok' : 'badge'}>{approved ? 'Approuvée' : record?.id ? 'Brouillon' : 'Exemple'}</span>}
          </div>
          <button className="secondary new" disabled={busy} onClick={newOffer}><Plus/>Nouvelle offre</button>
        </div>
        {error && <div role="alert" className="warning error"><CircleAlert/>{error}
          <button aria-label="Fermer le message" onClick={() => setError('')}><X size={16}/></button></div>}
        {page !== 'edit' ? <History timeline={page === 'history'} select={item => {
          if (page === 'history') { setInspected(item); setPanel('original') }
          else loadItem(item)
        }}/> : <>
          <div className="columns" aria-busy={busy}>
            <section className="card editor">
              <div className="line"><h2><span className="magic"><Sparkles size={18}/></span>Votre offre</h2>
                {record?.id && <button className="link" onClick={() => { setInspected(record); setPanel('original') }}>Voir l’original</button>}
              </div>
              {approved && record ? <div className="readonly stack">
                <p><ShieldCheck/>Approuvée le {new Date(record.approved_at!).toLocaleString('fr-FR')}</p>
                <h3>Demande initiale</h3><p dir="auto">{text}</p>
                <p>Ce prototype enregistre votre accord sans publier sur ByMap.</p>
                <button className="secondary" onClick={() => { reset(); setText(text) }}>Reprendre le texte</button>
              </div> : <>
                <Source mode={mode} busy={busy} current={!!draft} text={text} file={file} generate={generate}
                  onMode={reset} onText={value => { clearResult(); setText(value) }}
                  onFile={value => { clearResult(); setText(''); setFile(value) }}/>
                {engine === 'gemini' && <small className="remote">Le contenu envoyé à Gemini peut être utilisé par Google. Utilisez des données fictives.</small>}
                {draft && <fieldset disabled={busy}><Facts key={record?.id || 'sample'} draft={draft} edit={updateFacts}/></fieldset>}
              </>}
            </section>
            <Preview draft={draft} shop={shop} showPicture={demoPicture} removePicture={() => setPicture(false)}
              editable={!approved && !locked} edit={() => setPanel('posts')}/>
          </div>
          {draft && !approved && <footer>
            <span><ShieldCheck/>{required.length ? 'Complétez les champs signalés avant de valider.'
              : invalidDates ? 'La date de fin doit suivre la date de début.'
              : 'Rien ne sera publié sans votre accord.'}</span>
            <div className="actions">
              <button className="secondary" disabled={locked} onClick={() => save(false)}><Save/>Enregistrer</button>
              <button className="primary" disabled={locked || !!required.length || invalidDates || !!error}
                onClick={() => setPanel('approve')}><Check/>Approuver l’offre</button>
            </div>
          </footer>}
        </>}
      </div>
    </main>
    {success && <div className="toast" role="status"><Check/>{success}</div>}
    {panel && <Modal title={dialogs[panel]} close={() => setPanel(undefined)}>
      {panel === 'shop' && <Profile shop={shop} apply={value => reset('text', value)}/>}
      {panel === 'posts' && draft && <PostForm draft={draft} apply={editPosts}/>}
      {panel === 'original' && inspected && <Original item={inspected} resume={() => loadItem(inspected)}/>}
      {panel === 'approve' && draft && <div className="stack">
        <p>Vérifiez les trois versions avant de confirmer. L’offre approuvée sera conservée en lecture seule.</p>
        <div className="snapshot"><strong>{draft.offer.title}</strong>
          <p>{draft.posts.fr}</p><p dir="rtl">{draft.posts.ar}</p><p dir="rtl">{draft.posts.derja}</p></div>
        {draft.warnings.map(w => <div className="warning" key={w}><CircleAlert/>{w}</div>)}
        <div className="line"><button className="link" onClick={() => setPanel(undefined)}>Revenir</button>
          <button className="primary" disabled={locked} onClick={() => save(true)}><LockKeyhole/>Confirmer mon accord</button></div>
      </div>}
      {panel === 'settings' && <div className="stack"><h3>Moteur de génération</h3>
        <p>Le choix s’applique aux prochaines demandes de cette session.</p>
        {(['local', 'gemini', 'rules'] as const).map(id => <button key={id} className="secondary"
          disabled={id !== 'rules' && !health?.[id]} onClick={() => { setEngine(id); setPanel(undefined) }}>
          {engine === id && <Check/>}{labels[id]}
          {id === 'gemini' && !health?.gemini && ' · Clé absente'}
          {id === 'local' && !health?.local && ' · Modèle absent'}
        </button>)}
        <small>Qwen et les règles fonctionnent sur cet ordinateur. Gemini transmet votre demande à Google. Les médias originaux ne sont pas enregistrés dans SQLite.</small>
      </div>}
      {panel === 'help' && <div className="stack">
        <p>Choisissez le commerce, puis décrivez les produits, le prix ou la remise et les dates. Vous pouvez aussi importer une photo ou enregistrer un vocal.</p>
        <p>Corrigez les champs extraits. Le bouton Modifier permet de retoucher les textes après avoir vérifié les détails.</p>
        <p>La transcription en derja peut confondre les chiffres. Relisez les montants avant de donner votre accord.</p>
        <small>Prototype indépendant · Les offres approuvées restent sur cet ordinateur. L’exemple initial utilise les règles locales et une image illustrative.</small>
      </div>}
    </Modal>}
  </div>
}
