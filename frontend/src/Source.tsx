import { useEffect, useRef, useState } from 'react'
import { Camera, FileText, Image, LoaderCircle, Mic, RefreshCw, Sparkles, Square, Trash2, Upload } from 'lucide-react'
import type { Mode } from './api'
import { Modal } from './ui'

type SourceProps = {
  mode: Mode; text: string; file?: File; busy: boolean; current: boolean
  onMode: (mode: Mode) => void; onText: (value: string) => void
  onFile: (file?: File) => void; generate: () => void
}

const modes = [
  { id: 'text', title: 'Texte', icon: FileText },
  { id: 'photo', title: 'Photo', icon: Image },
  { id: 'voice', title: 'Vocal', icon: Mic },
] as const

function Recorder({ receive }: { receive: (file: File) => void }) {
  const recorder = useRef<MediaRecorder | null>(null)
  const [seconds, setSeconds] = useState(-1)
  const [error, setError] = useState('')
  useEffect(() => () => {
    const rec = recorder.current
    if (rec) {
      rec.onstop = null
      rec.stream.getTracks().forEach(track => track.stop())
    }
  }, [])
  useEffect(() => {
    if (seconds < 0) return
    if (seconds >= 58) recorder.current?.stop()
    else {
      const timer = setTimeout(() => setSeconds(seconds + 1), 1000)
      return () => clearTimeout(timer)
    }
  }, [seconds])

  async function record() {
    setError('')
    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream)
      recorder.current = rec
      const chunks: Blob[] = []
      rec.ondataavailable = event => chunks.push(event.data)
      rec.onstop = () => {
        rec.stream.getTracks().forEach(t => t.stop())
        setSeconds(-1)
        const type = rec.mimeType.split(';')[0] || 'audio/webm'
        receive(new File(chunks, 'vocal.' + type.split('/')[1], { type }))
      }
      rec.start()
      setSeconds(0)
    } catch {
      stream?.getTracks().forEach(t => t.stop())
      setError('Micro indisponible. Autorisez-le ou importez un fichier audio.')
    }
  }
  return <>
    {seconds < 0 ? <button className="secondary" onClick={record}><Mic/>Enregistrer ma voix</button>
      : <button className="stop secondary" onClick={() => recorder.current?.stop()}><Square/>Arrêter · {seconds} s</button>}
    {error && <small role="alert">{error}</small>}
  </>
}

export default function Source({ mode, text, file, busy, current, onMode, onText, onFile, generate }: SourceProps) {
  const input = useRef<HTMLInputElement>(null)
  const [url, setUrl] = useState('')
  const [expanded, setExpanded] = useState(false)
  const photo = mode === 'photo'
  useEffect(() => {
    if (!file) { setUrl(''); return }
    const src = URL.createObjectURL(file)
    setUrl(src)
    return () => URL.revokeObjectURL(src)
  }, [file])
  return <section className="source">
    <div className="segments modes" aria-label="Source de l’offre">
      {modes.map(({ id, title, icon: Icon }) =>
        <button key={id} disabled={busy} aria-pressed={mode === id}
          onClick={() => { if (id !== mode) onMode(id) }}><Icon/>{title}</button>)}
    </div>
    {mode !== 'text' && (file || !text) && <div className={'media-box' + (text ? ' compact' : '')}>
      <input type="file" ref={input} hidden accept={photo ? 'image/png,image/jpeg,image/webp' : 'audio/*'}
        onChange={e => { onFile(e.target.files?.[0]); e.target.value = '' }}/>
      {file ? <>
        {photo ? <button className="show-photo" onClick={() => setExpanded(true)}>
          <img className="photo-upload" src={url} alt="Photo de l’offre"/>
          {text && <span>Voir la photo source</span>}
        </button> :
          <audio src={url} controls/>}
        <button disabled={busy} className="icon remove" onClick={() => onFile()} aria-label="Retirer le fichier"><Trash2/></button>
      </> : <>
        {photo ? <Camera size={32}/> : <Recorder receive={onFile}/>}
        <button className="link" onClick={() => input.current?.click()}>
          <Upload/>{photo ? 'Choisir une photo' : 'Importer un fichier audio'}
        </button>
        <small>{photo ? 'Menu, affiche ou étiquette · 8 Mo max.' : '60 secondes maximum · 8 Mo max.'}</small>
      </>}
    </div>}
    {expanded && file && <Modal title="Photo source" close={() => setExpanded(false)}>
      <img className="enlarged" src={url} alt="Offre à vérifier"/>
    </Modal>}
    {(mode === 'text' || text) && <div className="textarea-wrap">
      {mode !== 'text' && <small>{photo ? 'Texte détecté' : 'Transcription'} · Vérifiez les montants</small>}
      <textarea dir="auto" aria-label="Votre description" value={text} maxLength={2400} disabled={busy}
        placeholder="Ex. 2 pizzas au thon à 15 DT du 8 au 10 janvier 2027…"
        onChange={e => onText(e.target.value)}/>
      <div className="text-foot"><small>{text.length} / 2400</small>
        <button className="ai" disabled={busy || !text.trim()} onClick={generate}>
          {busy ? <LoaderCircle className="spin"/> : current ? <RefreshCw/> : <Sparkles/>}
          {busy ? 'Analyse…' : current ? 'Régénérer' : 'Générer l’offre'}
        </button></div>
    </div>}
    {mode !== 'text' && !text && file && <button className="primary full" disabled={busy} onClick={generate}>
      {busy ? <LoaderCircle className="spin"/> : <Sparkles/>}
      {busy ? 'Analyse en cours…' : photo ? 'Analyser la photo' : 'Transcrire et préparer l’offre'}
    </button>}
  </section>
}
