import { useEffect, useRef, type ReactNode } from 'react'
import { Check, ChevronDown, Clock3, HelpCircle, MapPin, Pizza, Plus, Settings2, Sparkles, Store, Tags, X } from 'lucide-react'
import { demoShop, type Shop } from './api'

export function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-labelledby="modal-title" onCancel={close}
    onClick={e => { if (e.target === ref.current) close() }}>
    <div className="dialog-body">
      <div className="line"><h2 id="modal-title">{title}</h2>
        <button className="icon" aria-label="Fermer" onClick={close}><X /></button>
      </div>
      {children}
    </div>
  </dialog>
}

export function ShopBadge({ shop }: { shop: Shop }) {
  const pizza = shop.category.toLowerCase().includes('pizz')
  return <div className="shop-badge">
    <span className={'shop-icon' + (pizza ? ' pizza' : '')}>{pizza ? <Pizza/> : <Store/>}</span>
    <div><strong>{shop.name}</strong><small><MapPin size={13}/>{shop.city}</small></div>
  </div>
}

export type Page = 'edit' | 'offers' | 'history'
export type Panel = 'settings' | 'shop' | 'help' | 'approve' | 'posts' | 'original'

export function Sidebar({ shop, page, go, open, create }: {
  shop: Shop; page: Page; go: (p: Page) => void; open: (p: Panel) => void; create: () => void
}) {
  return <aside>
    <div className="brand"><img src="/mark.svg" alt="" />ByMap <span>PRO</span></div>
    <button className="shop-switch" onClick={() => open('shop')} aria-label="Changer de commerce">
      <ShopBadge shop={shop}/><ChevronDown size={17}/>
    </button>
    <nav>
      <button className={page === 'edit' ? 'selected' : ''} onClick={() => go('edit')}><Sparkles/>Copilote</button>
      <button className={page === 'offers' ? 'selected' : ''} onClick={() => go('offers')}><Tags/>Mes offres</button>
      <button className="mobile-add" aria-label="Créer une offre" onClick={create}><Plus/></button>
      <button className={page === 'history' ? 'selected' : ''} onClick={() => go('history')}><Clock3/>Historique</button>
      <button className="mobile-settings" onClick={() => open('settings')}><Settings2/>Réglages</button>
    </nav>
    <div className="cartography" aria-hidden="true"/>
    <div className="bottom-nav">
      <button onClick={() => open('help')}><HelpCircle/>Aide</button>
      <button onClick={() => open('settings')}><Settings2/>Paramètres</button>
      <div className="user"><span>SB</span><div>Sami B.<small>Commerçant</small></div></div>
    </div>
  </aside>
}

export function Profile({ shop, apply }: { shop: Shop; apply: (shop: Shop) => void }) {
  return <form className="stack" onSubmit={event => {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    apply({ name: String(fields.get('name')).trim(), category: String(fields.get('category')).trim(),
      city: String(fields.get('city')).trim() })
  }}>
    <p>Ces informations accompagnent le prochain brouillon. Les offres déjà enregistrées conservent leur commerce.</p>
    <label>Nom du commerce<input required name="name" maxLength={100} defaultValue={shop.name}/></label>
    <label>Catégorie<input required name="category" maxLength={100} defaultValue={shop.category}/></label>
    <label>Ville<input required name="city" maxLength={100} defaultValue={shop.city}/></label>
    <div className="line"><button type="button" className="link" onClick={() => apply(demoShop)}>Pizza Roma</button>
      <button className="primary"><Check/>Continuer</button></div>
  </form>
}
