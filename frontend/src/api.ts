export type Shop = { name: string; category: string; city: string }
export type Offer = {
  title: string
  products: string[]
  price: number | null
  discount: string | null
  start_date: string | null
  end_date: string | null
  conditions: string | null
}
export type Posts = { fr: string; ar: string; derja: string }
export type Draft = {
  offer: Offer
  posts: Posts
  missing: string[]
  warnings: string[]
  misleading: boolean
}
export type Mode = 'text' | 'photo' | 'voice'
export type Engine = 'rules' | 'local' | 'gemini'
export type Health = { engine: Engine; local: boolean; gemini: boolean }
export type Proposal = {
  id: string | null
  revision: number
  shop: Shop
  source_text: string
  source_type: Mode
  engine: Engine
  generated: Draft
  draft: Draft
  approved_at: string | null
  updated_at: string
}

export const demoShop = { name: 'Pizza Roma', city: 'Sidi Bouzid', category: 'Pizzeria' }
export const demoText = '2 pizzas au thon à 15 DT au total, du 8 au 10 janvier 2027. Sur place uniquement.'
export const labels = { rules: 'Règles locales', local: 'Qwen local', gemini: 'Gemini' }
export const languages = { fr: 'Français', ar: 'العربية', derja: 'Derja' }

async function request<T>(url: string, method = 'GET', body?: unknown): Promise<T> {
  const form = body instanceof FormData
  const response = await fetch('/api' + url, {
    method,
    headers: form ? {} : { 'Content-Type': 'application/json' },
    body: form ? body : JSON.stringify(body),
  }).catch(() => { throw new Error('Serveur inaccessible. Vérifiez que le service est lancé.') })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    if (typeof result.detail === 'string') throw new Error(result.detail)
    throw new Error('Vérifiez les champs saisis, le prix et les textes des trois langues.')
  }
  return result
}

export const api = {
  health: () => request<Health>('/health'),
  history: () => request<Proposal[]>('/offers'),
  compose: (shop: Shop, offer: Offer, posts?: Posts) => request<Draft>('/compose', 'POST', { shop, offer, posts }),
  generate(shop: Shop, text: string, engine: Engine, file?: File, persist = true) {
    const data = new FormData()
    data.set('shop', JSON.stringify(shop))
    data.set('engine', engine)
    data.set('text', text)
    data.set('persist', String(persist))
    if (file) data.set('file', file)
    return request<Proposal>('/generate', 'POST', data)
  },
  save(item: Proposal, draft: Draft, approve: boolean) {
    return request<Proposal>('/offers/' + item.id + (approve ? '/approve' : ''), approve ? 'POST' : 'PUT', {
      revision: item.revision, offer: draft.offer, posts: draft.posts, acknowledge: approve,
    })
  },
}
