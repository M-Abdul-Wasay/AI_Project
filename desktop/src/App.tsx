import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { invoke, isTauri } from '@tauri-apps/api/core'
import { PhysicalPosition } from '@tauri-apps/api/dpi'
import { currentMonitor, getCurrentWindow, primaryMonitor } from '@tauri-apps/api/window'
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  FolderOpen,
  Images,
  LoaderCircle,
  MessageSquarePlus,
  Minus,
  Square,
  X,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import 'katex/dist/katex.min.css'
import './App.css'

const API = 'http://127.0.0.1:8000'
const PANEL_TRANSITION_MS = 360

type WindowLayout = 'bubble' | 'panel' | 'preview'
type SlideRef = { fid: string; num: number; file: string; source?: string }
type LectureFileRef = { fid: string; name: string; kind: string }
type FocusFile = { fid: string; name: string }
type Folder = {
  id: string
  path: string
  name: string
  state: string
  files?: number
  done?: number
  total?: number
}
type FolderDirectory = { name: string; path: string }
type FolderBrowse = {
  rootId: string
  path: string
  parent: string | null
  docs: number
  dirs: FolderDirectory[]
}
type Message = {
  id: string
  role: 'user' | 'assistant'
  text: string
  pending?: boolean
  error?: string
  progress?: { part: number; of: number }
  sources?: string[]
  slides?: SlideRef[]
  focusFile?: FocusFile
  lectureFiles?: LectureFileRef[]
  filename?: string
  mode?: string
  grounded?: boolean
}
type Health = {
  reachable: boolean
  llm: boolean
  rag: boolean
  solver: boolean
  indexing: boolean
}
type SlideInfo = {
  fid: string
  file: string
  num: number
  count: number
  kind: string
  title: string
  text: string
  image: boolean
  exact?: boolean
}
type ChatEvent = {
  token?: string
  error?: string
  done?: boolean
  progress?: { part: number; of: number }
  sources?: string[]
  slides?: SlideRef[]
  focus_file?: FocusFile
  files?: LectureFileRef[]
  filename?: string
  mode?: string
  grounded?: boolean
}

const freshSession = () => crypto.randomUUID()

const slideImageUrl = (fid: string, num: number) =>
  `${API}/slide/${encodeURIComponent(fid)}/${num}.png`

/** Sources not already shown as a slide card (those cards say the same thing, with a picture). */
const otherSources = (message: Message) => {
  const carded = new Set((message.slides ?? []).map((reference) => reference.source))
  return (message.sources ?? []).filter((source) => !carded.has(source))
}

const SLIDE_LINK = '#ilm-slide/'
const citationPattern = /\[(slides?|pages?)\s+(\d+)(?:\s*(?:of|in|,|-|–)\s*([^\]\n]+?))?\]/gi

const sameFile = (a: string, b: string) => {
  const clean = (name: string) => name.toLowerCase().replace(/\.(pptx|pdf|docx)$/, '').trim()
  return clean(a) === clean(b)
}

/** Turn "[Slide 7]" / "[Slide 7 of Lecture 5.pptx]" into links the preview can open. */
function linkSlideCitations(text: string, slides: SlideRef[] = [], focus?: FocusFile) {
  const files = new Map<string, string>()
  slides.forEach((reference) => files.set(reference.fid, reference.file))
  if (focus) files.set(focus.fid, focus.name)
  if (files.size === 0) return text
  return text.replace(citationPattern, (whole, _kind: string, num: string, file?: string) => {
    let fid: string | undefined
    if (file) {
      fid = [...files].find(([, name]) => sameFile(name, file))?.[0]
    } else {
      fid = slides.find((reference) => reference.num === Number(num))?.fid
        ?? focus?.fid
        ?? (files.size === 1 ? [...files.keys()][0] : undefined)
    }
    return fid ? `[${whole.slice(1, -1)}](${SLIDE_LINK}${encodeURIComponent(fid)}/${num})` : whole
  })
}

const relativeFolderParts = (root: string, path: string) =>
  path.slice(root.length).replace(/^[\\/]+/, '').split(/[\\/]+/).filter(Boolean)

const mathSignal = /(?:\\[a-zA-Z]+|[_^]\s*(?:\{[^}]+\}|[a-zA-Z0-9])|[=<>≤≥])/

function findClosingParenthesis(text: string, start: number) {
  let depth = 0
  for (let index = start; index < text.length; index += 1) {
    if (text[index] === '\\') {
      index += 1
      continue
    }
    if (text[index] === '(') depth += 1
    if (text[index] === ')' && --depth === 0) return index
  }
  return -1
}

function wrapBareParentheticalMath(line: string) {
  let output = ''
  for (let index = 0; index < line.length;) {
    if (line[index] === '`') {
      let ticks = 1
      while (line[index + ticks] === '`') ticks += 1
      const delimiter = '`'.repeat(ticks)
      const end = line.indexOf(delimiter, index + ticks)
      const spanEnd = end < 0 ? line.length : end + ticks
      output += line.slice(index, spanEnd)
      index = spanEnd
      continue
    }

    if (line.startsWith('\\(', index)) {
      const end = line.indexOf('\\)', index + 2)
      if (end >= 0) {
        const body = line.slice(index + 2, end).trim()
        output += mathSignal.test(body) ? `$${body}$` : line.slice(index, end + 2)
        index = end + 2
        continue
      }
    }

    if (line[index] === '$' && line[index - 1] !== '\\') {
      const delimiter = line.startsWith('$$', index) ? '$$' : '$'
      const end = line.indexOf(delimiter, index + delimiter.length)
      if (end >= 0) {
        output += line.slice(index, end + delimiter.length)
        index = end + delimiter.length
        continue
      }
    }

    if (line[index] === '(') {
      const end = findClosingParenthesis(line, index)
      if (end >= 0) {
        const body = line.slice(index + 1, end).trim()
        if (mathSignal.test(body)) {
          output += `$${body}$`
          index = end + 1
          continue
        }
      }
    }

    output += line[index]
    index += 1
  }
  return output
}

function normalizeMathMarkdown(text: string) {
  let codeFence = ''
  let displayMath = false
  return text.split('\n').map((line) => {
    const fence = line.match(/^\s*(```+|~~~+)/)?.[1]
    if (fence) {
      if (!codeFence) codeFence = fence[0]
      else if (codeFence === fence[0]) codeFence = ''
      return line
    }
    if (codeFence) return line
    if (line.trim() === '$$') {
      displayMath = !displayMath
      return line
    }
    if (displayMath) return line

    const match = line.match(/^([ \t]*)([-*+]\s+)?(.+)$/)
    if (!match || (match[1].length >= 4 && !match[2])) return line
    const expression = match[3].trim()
    if (expression.startsWith('(')) {
      const end = findClosingParenthesis(expression, 0)
      if (end === expression.length - 1) {
        const body = expression.slice(1, end).trim()
        if (mathSignal.test(body)) {
          if (match[2]) {
            const itemIndent = match[1] + ' '.repeat(match[2].length)
            return `${match[1]}${match[2]}$$\n${itemIndent}${body}\n${itemIndent}$$`
          }
          return `${match[1]}$$\n${match[1]}${body}\n${match[1]}$$`
        }
      }
    }
    return wrapBareParentheticalMath(line)
  }).join('\n')
}

function App() {
  const [expanded, setExpanded] = useState(false)
  const [panelVisible, setPanelVisible] = useState(false)
  const [messages, setMessages] = useState<Message[]>([])
  const [folders, setFolders] = useState<Folder[]>([])
  const [folderId, setFolderId] = useState('')
  const [folderPath, setFolderPath] = useState('')
  const [folderMenuOpen, setFolderMenuOpen] = useState(false)
  const [folderBrowse, setFolderBrowse] = useState<FolderBrowse | null>(null)
  const [browseLoading, setBrowseLoading] = useState(false)
  const [browseError, setBrowseError] = useState('')
  const [health, setHealth] = useState<Health | null>(null)
  // What the desktop app did about the backend at launch (started it, or why it couldn't).
  const [backendNote, setBackendNote] = useState<{ state: string; message: string; log?: string } | null>(null)
  useEffect(() => {
    if (!isTauri()) return
    invoke<{ state: string; message: string; log?: string }>('backend_info')
      .then(setBackendNote)
      .catch(() => setBackendNote(null))
  }, [])
  const [strongModel, setStrongModel] = useState(true)
  const [modelMenuOpen, setModelMenuOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [slide, setSlide] = useState<SlideRef | null>(null)
  const [slideInfo, setSlideInfo] = useState<SlideInfo | null>(null)
  const [slideLoading, setSlideLoading] = useState(false)
  const [slideImageFailed, setSlideImageFailed] = useState(false)
  const [slideImageLoaded, setSlideImageLoaded] = useState(false)
  const filmstripRef = useRef<HTMLDivElement>(null)
  const slideRequest = useRef(0)
  const [copiedMessageId, setCopiedMessageId] = useState('')
  const [notice, setNotice] = useState('')
  const messagesRef = useRef<HTMLDivElement>(null)
  const folderPickerRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const sessionRef = useRef(freshSession())
  const windowTransitioning = useRef(false)

  const setNativeRegion = useCallback(async (layout: WindowLayout) => {
    if (!isTauri()) return
    await invoke('set_window_region', { layout })
  }, [])

  const resizeNativeWindow = useCallback(async (
    layout: WindowLayout,
    applyLayout?: () => void,
    finishLayout?: () => void,
  ) => {
    if (!isTauri()) {
      if (layout === 'bubble') {
        if (applyLayout) flushSync(applyLayout)
        await new Promise((resolve) => window.setTimeout(resolve, PANEL_TRANSITION_MS))
        if (finishLayout) flushSync(finishLayout)
      } else if (applyLayout) {
        flushSync(applyLayout)
      }
      return
    }

    if (layout === 'bubble') {
      if (applyLayout) flushSync(applyLayout)
      await new Promise((resolve) => window.setTimeout(resolve, PANEL_TRANSITION_MS))
      if (finishLayout) flushSync(finishLayout)
      await setNativeRegion(layout)
      return
    }

    await setNativeRegion(layout)
    if (applyLayout) flushSync(applyLayout)
  }, [setNativeRegion])

  const positionTopRight = async () => {
    if (!isTauri()) return
    try {
      const monitor = (await primaryMonitor()) ?? (await currentMonitor())
      if (!monitor) return

      const appWindow = getCurrentWindow()
      const size = await appWindow.outerSize()
      const area = monitor.workArea
      const inset = Math.round(16 * monitor.scaleFactor)
      const x = Math.max(
        area.position.x,
        area.position.x + area.size.width - size.width - inset,
      )
      const maxY = Math.max(
        area.position.y,
        area.position.y + area.size.height - size.height,
      )
      const y = Math.min(maxY, area.position.y + inset)
      await appWindow.setPosition(new PhysicalPosition(x, y))
    } catch (error) {
      console.error('Unable to reposition Ilm', error)
      setNotice('Could not reposition the Ilm window.')
    }
  }

  useEffect(() => {
    let cancelled = false
    const showAtCorner = async () => {
      if (!isTauri()) return
      const appWindow = getCurrentWindow()
      await setNativeRegion('bubble')
      const monitor = (await primaryMonitor()) ?? (await currentMonitor())
      if (!monitor || cancelled) {
        await appWindow.show()
        return
      }

      const scale = monitor.scaleFactor
      const size = await appWindow.outerSize()
      const area = monitor.workArea
      const inset = Math.round(16 * scale)
      const x = area.position.x + area.size.width - size.width - inset
      const y = area.position.y + inset
      await appWindow.setPosition(new PhysicalPosition(x, y))
      if (!cancelled) await appWindow.show()
    }

    void showAtCorner().catch((error: unknown) => {
      console.error('Unable to place Ilm on screen', error)
      if (!cancelled) setNotice('Could not position the Ilm window.')
    })

    return () => {
      cancelled = true
    }
  }, [setNativeRegion])

  const refreshStatus = useCallback(async () => {
    try {
      const response = await fetch(`${API}/health`, { cache: 'no-store' })
      if (!response.ok) throw new Error(`Backend returned ${response.status}`)
      const data = (await response.json()) as Omit<Health, 'reachable'>
      setHealth({ reachable: true, ...data })

      if (data.rag) {
        const folderResponse = await fetch(`${API}/folders`, { cache: 'no-store' })
        if (!folderResponse.ok) throw new Error('Could not load folders')
        const folderData = (await folderResponse.json()) as { folders?: Folder[] }
        setFolders(folderData.folders ?? [])
        setFolderId((current) =>
          current && !(folderData.folders ?? []).some((folder) => folder.id === current)
            ? ''
            : current,
        )
      } else {
        setFolders([])
        setFolderId('')
      }
    } catch {
      setHealth({
        reachable: false,
        llm: false,
        rag: false,
        solver: false,
        indexing: false,
      })
    }
  }, [])

  useEffect(() => {
    void refreshStatus()
    const timer = window.setInterval(() => void refreshStatus(), 8000)
    return () => window.clearInterval(timer)
  }, [refreshStatus])

  useEffect(() => {
    if (!folderMenuOpen) return
    const closeOnOutsideClick = (event: PointerEvent) => {
      if (
        event.target instanceof Node &&
        !folderPickerRef.current?.contains(event.target)
      ) {
        setFolderMenuOpen(false)
      }
    }
    document.addEventListener('pointerdown', closeOnOutsideClick)
    return () => document.removeEventListener('pointerdown', closeOnOutsideClick)
  }, [folderMenuOpen])

  useEffect(() => {
    const container = messagesRef.current
    if (container) container.scrollTop = container.scrollHeight
  }, [messages])

  useEffect(() => {
    const textarea = inputRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 108)}px`
    textarea.style.overflowY = textarea.scrollHeight > 108 ? 'auto' : 'hidden'
  }, [draft])

  const expand = async () => {
    if (expanded || windowTransitioning.current) return
    windowTransitioning.current = true
    try {
      await resizeNativeWindow('panel', () => {
        setPanelVisible(true)
        setExpanded(true)
      })
      windowTransitioning.current = false
      window.setTimeout(() => inputRef.current?.focus(), PANEL_TRANSITION_MS + 40)
    } catch (error) {
      windowTransitioning.current = false
      console.error('Unable to expand Ilm', error)
      setNotice('Could not open the Ilm panel.')
    }
  }

  const collapse = () => {
    if (!expanded || windowTransitioning.current) return
    windowTransitioning.current = true
    void resizeNativeWindow('bubble', () => {
      setExpanded(false)
      setModelMenuOpen(false)
    }, () => {
      setPanelVisible(false)
      setSlide(null)
      setSlideInfo(null)
    })
      .catch((error: unknown) => {
        console.error('Unable to collapse Ilm', error)
        setNotice('Could not resize the Ilm window.')
      })
      .finally(() => {
        windowTransitioning.current = false
      })
  }

  const patchMessage = (id: string, patch: Partial<Message>) => {
    setMessages((items) =>
      items.map((item) => (item.id === id ? { ...item, ...patch } : item)),
    )
  }

  const send = async (override?: string, fileId?: string) => {
    const text = (override ?? draft).trim()
    if (!text || busy) return

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      text,
    }
    const assistantMessage: Message = {
      id: crypto.randomUUID(),
      role: 'assistant',
      text: '',
      pending: true,
    }
    setMessages((items) => [...items, userMessage, assistantMessage])
    setDraft('')
    setBusy(true)

    const controller = new AbortController()
    abortRef.current = controller
    let replyText = ''
    let streamCompleted = false
    try {
      const response = await fetch(`${API}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          session_id: sessionRef.current,
          text,
          folder_id: folderId || null,
          folder_path: folderId && folderPath ? folderPath : null,
          file_id: fileId ?? null,
          model: strongModel && health?.solver ? 'strong' : 'main',
        }),
      })
      if (!response.ok) {
        let detail = `Ilm returned an error (${response.status}).`
        try {
          const body = (await response.json()) as { detail?: string }
          if (typeof body.detail === 'string' && body.detail) detail = body.detail
        } catch {
          // Keep the readable status message when the server response isn't JSON.
        }
        throw new Error(detail)
      }
      if (!response.body) throw new Error('Ilm returned an empty response.')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      const handleEventBlock = (block: string) => {
        const dataLine = block.split(/\r?\n/).find((line) => line.startsWith('data:'))
        if (!dataLine) return
        try {
          const event = JSON.parse(dataLine.slice(5).trim()) as ChatEvent
          if (event.done) streamCompleted = true
          replyText += event.token ?? ''
          setMessages((items) =>
            items.map((item) =>
              item.id === assistantMessage.id
                ? {
                    ...item,
                    text: item.text + (event.token ?? ''),
                    error: event.error ?? item.error,
                    progress: event.progress ?? item.progress,
                    sources: event.done ? event.sources ?? [] : item.sources,
                    slides: event.done ? event.slides ?? [] : item.slides,
                    focusFile: event.done ? event.focus_file : item.focusFile,
                    lectureFiles: event.done ? event.files ?? [] : item.lectureFiles,
                    filename: event.done ? event.filename : item.filename,
                    mode: event.done ? event.mode : item.mode,
                    grounded: event.done ? event.grounded : item.grounded,
                  }
                : item,
            ),
          )
        } catch (error) {
          console.warn('Ignoring malformed chat event', error)
        }
      }
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        let boundary = buffer.match(/\r?\n\r?\n/)
        while (boundary?.index !== undefined) {
          const delimiter = boundary[0]
          const boundaryIndex = boundary.index
          handleEventBlock(buffer.slice(0, boundaryIndex))
          buffer = buffer.slice(boundaryIndex + delimiter.length)
          boundary = buffer.match(/\r?\n\r?\n/)
        }
      }
      buffer += decoder.decode()
      if (buffer.trim()) handleEventBlock(buffer)
      if (!streamCompleted) {
        patchMessage(assistantMessage.id, {
          error: 'The response ended before it finished. Please try again.',
        })
      }
    } catch (error) {
      const stopped = error instanceof DOMException && error.name === 'AbortError'
      patchMessage(assistantMessage.id, {
        ...(stopped ? { text: `${replyText}\n\n_(stopped)_` } : {}),
        error: stopped
          ? undefined
          : error instanceof Error && error.message !== 'Failed to fetch'
            ? error.message
            : 'Could not reach Ilm. Start the backend with `py ilm.py`.',
      })
    } finally {
      patchMessage(assistantMessage.id, { pending: false })
      abortRef.current = null
      setBusy(false)
    }
  }

  const newChat = async () => {
    abortRef.current?.abort()
    try {
      await fetch(`${API}/reset/${encodeURIComponent(sessionRef.current)}`, {
        method: 'POST',
      })
    } catch (error) {
      console.warn('Unable to reset the previous session', error)
    }
    const nextSession = freshSession()
    sessionRef.current = nextSession
    setMessages([])
    setDraft('')
  }

  const copyMessage = async (message: Message) => {
    try {
      await navigator.clipboard.writeText(message.text)
      setCopiedMessageId(message.id)
    } catch (error) {
      console.error('Unable to copy the response', error)
      setNotice('Could not copy the response.')
    }
  }

  const openSlide = async (reference: SlideRef) => {
    const request = ++slideRequest.current
    const sameDeck = slide?.fid === reference.fid && slideInfo !== null
    setSlide(reference)
    setSlideImageFailed(false)
    setSlideImageLoaded(false)
    if (!sameDeck) {
      // a different deck: start clean. Same deck: keep the filmstrip and count while the next slide loads
      setSlideInfo(null)
      setSlideLoading(true)
    }
    if (!slide) {
      try {
        await resizeNativeWindow('preview')
      } catch (error) {
        console.error('Unable to open the slide preview', error)
        setSlide(null)
        setSlideLoading(false)
        setNotice('Could not open the slide preview.')
        return
      }
    }
    try {
      const response = await fetch(
        `${API}/slide/${encodeURIComponent(reference.fid)}/${reference.num}/info`,
      )
      if (!response.ok) throw new Error(`Slide request failed (${response.status})`)
      const info = (await response.json()) as SlideInfo
      if (request !== slideRequest.current) return // the user already moved on to another slide
      setSlideInfo(info)
      if (info.image && info.count > reference.num) {
        // warm the cache so "next" is instant
        new Image().src = slideImageUrl(reference.fid, reference.num + 1)
      }
    } catch {
      if (request === slideRequest.current) setNotice('Could not load that slide.')
    } finally {
      if (request === slideRequest.current) setSlideLoading(false)
    }
  }

  const closeSlide = async () => {
    if (!slide) return
    setSlide(null)
    setSlideInfo(null)
    try {
      await resizeNativeWindow('panel')
    } catch (error) {
      console.error('Unable to close the slide preview', error)
      setNotice('Could not resize the Ilm window.')
    }
  }

  const stepSlide = (delta: number) => {
    if (!slide || !slideInfo) return
    const next = slide.num + delta
    if (next < 1 || (slideInfo.count > 0 && next > slideInfo.count)) return
    void openSlide({ ...slide, num: next })
  }

  useEffect(() => {
    filmstripRef.current
      ?.querySelector<HTMLElement>('.filmstrip-item.active')
      ?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
  }, [slide?.num, slideInfo?.count])

  const onComposerKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      if (busy) abortRef.current?.abort()
      else void send()
    }
  }

  const selectedFolder = folders.find((folder) => folder.id === folderId)
  const indexingFolder = folders.find((folder) => folder.state === 'indexing')
  const status: { tone: string; label: string; hint: string } | null = !health
    ? null
    : !health.reachable
      ? backendNote?.state === 'starting'
        ? { tone: 'working', label: 'Starting Ilm…', hint: backendNote.message }
        : {
            tone: 'offline',
            label: 'Backend offline',
            hint: backendNote && backendNote.state !== 'running'
              ? `${backendNote.message}${backendNote.log ? ` (log: ${backendNote.log})` : ''}`
              : 'Start it with: python ilm.py',
          }
      : !health.llm
        ? { tone: 'offline', label: 'Model offline', hint: 'File search works. Answers need a model in models/gguf/.' }
        : indexingFolder
          ? {
              tone: 'working',
              label: `Learning ${indexingFolder.done ?? 0}/${indexingFolder.total ?? 0}`,
              hint: `Reading files in ${indexingFolder.name}`,
            }
          : null
  const fileCount = (selectedFolder ? [selectedFolder] : folders).reduce(
    (total, folder) => total + (folder.files ?? 0),
    0,
  )
  const scopeSummary = !health?.reachable
    ? backendNote && backendNote.state !== 'running'
      ? backendNote.message
      : 'Ilm can’t reach its backend. Start it with python ilm.py.'
    : fileCount
      ? `Searching ${fileCount} file${fileCount === 1 ? '' : 's'} in ${selectedFolder ? selectedFolder.name : 'your library'}.`
      : 'No files learned yet. Add a folder of slides to get started.'

  const selectedFolderLabel = selectedFolder
    ? [
        selectedFolder.name,
        ...relativeFolderParts(selectedFolder.path, folderPath),
      ].join(' / ')
    : 'All my files'
  const browseRoot = folderBrowse
    ? folders.find((folder) => folder.id === folderBrowse.rootId)
    : undefined
  const browseFolderLabel =
    browseRoot && folderBrowse
      ? [
          browseRoot.name,
          ...relativeFolderParts(browseRoot.path, folderBrowse.path),
        ].join(' / ')
      : ''
  const loadFolderBrowse = async (path: string, rootId: string) => {
    setBrowseLoading(true)
    setBrowseError('')
    setFolderBrowse({ rootId, path, parent: null, docs: 0, dirs: [] })
    try {
      const response = await fetch(`${API}/browse?path=${encodeURIComponent(path)}`)
      if (!response.ok) throw new Error(`Folder request failed (${response.status})`)
      const data = (await response.json()) as Omit<FolderBrowse, 'rootId'>
      setFolderBrowse({ ...data, rootId })
    } catch (error) {
      console.error('Unable to browse lecture folders', error)
      setBrowseError('Could not open this folder.')
    } finally {
      setBrowseLoading(false)
    }
  }

  const toggleFolderMenu = () => {
    setModelMenuOpen(false)
    if (folderMenuOpen) {
      setFolderMenuOpen(false)
      return
    }

    setFolderMenuOpen(true)
    setBrowseError('')
    if (selectedFolder) {
      void loadFolderBrowse(folderPath || selectedFolder.path, selectedFolder.id)
    } else {
      setFolderBrowse(null)
    }
  }

  return (
    <main
      className="window-root"
      onKeyDown={(event) => {
        const target = event.target
        const isTextEntry =
          target instanceof HTMLElement &&
          (target.isContentEditable || target.matches('input, textarea, select'))
        if (slide && !isTextEntry && event.key === 'ArrowLeft') {
          event.preventDefault()
          stepSlide(-1)
          return
        }
        if (slide && !isTextEntry && event.key === 'ArrowRight') {
          event.preventDefault()
          stepSlide(1)
          return
        }
        if (event.key !== 'Escape') return
        if (folderMenuOpen) {
          setFolderMenuOpen(false)
          return
        }
        if (modelMenuOpen) {
          setModelMenuOpen(false)
          return
        }
        if (slide) void closeSlide()
        else collapse()
      }}
    >
      <section
        className={`widget-shell${expanded ? ' expanded' : ''}${slide ? ' with-slide' : ''}`}
      >
        {!panelVisible ? (
          <button
            className="launcher"
            type="button"
            aria-label="Open Ilm"
            onClick={() => void expand()}
          >
            <img src="/ilm-mark.png" alt="" />
          </button>
        ) : (
          <div className="panel">
            <header className="topbar">
              <div
                className="drag-zone"
                data-tauri-drag-region
                title="Drag to move · double-click to return to the corner"
                onDoubleClick={() => void positionTopRight()}
              >
                <span className="brand-mark">
                  <img src="/ilm-mark.png" alt="" />
                </span>
                <span className="brand-title">Ilm</span>
              </div>
              {status && (
                <span className={`service-status ${status.tone}`} role="status" title={status.hint}>
                  <span className="service-status-dot" />
                  {status.label}
                </span>
              )}
              <button
                className="icon-button close-button"
                type="button"
                title="Collapse"
                aria-label="Collapse"
                onClick={collapse}
              >
                <Minus size={16} />
              </button>
            </header>

            <div className="toolbar">
              <div
                className={`folder-picker${folderMenuOpen ? ' open' : ''}`}
                ref={folderPickerRef}
              >
                <button
                  className="folder-trigger"
                  type="button"
                  aria-haspopup="dialog"
                  aria-expanded={folderMenuOpen}
                  onClick={toggleFolderMenu}
                >
                  <span className="folder-trigger-icon">
                    <FolderOpen size={16} />
                  </span>
                  <span className="folder-trigger-name">
                    {selectedFolderLabel}
                  </span>
                  <ChevronDown className="folder-chevron" size={16} />
                </button>
                {folderMenuOpen && (
                  <div className="folder-menu" role="dialog" aria-label="Choose file scope">
                    {folderBrowse && browseRoot ? (
                      <>
                        <div className="folder-browser-heading">
                          <button
                            className="folder-back"
                            type="button"
                            aria-label="Back to parent folder"
                            disabled={
                              !folderBrowse.parent ||
                              folderBrowse.path === browseRoot.path
                            }
                            onClick={() => {
                              if (folderBrowse.parent) {
                                void loadFolderBrowse(folderBrowse.parent, folderBrowse.rootId)
                              }
                            }}
                          >
                            <ArrowLeft size={15} />
                          </button>
                          <div>
                            <strong>{browseFolderLabel}</strong>
                            <small>
                              {folderBrowse.docs} files in this folder
                            </small>
                          </div>
                        </div>
                        <div className="folder-browser-list">
                          {browseLoading ? (
                            <div className="folder-browser-message">
                              <LoaderCircle size={15} className="spin" />
                              <span>Loading folders…</span>
                            </div>
                          ) : browseError ? (
                            <div className="folder-browser-message error">
                              {browseError}
                            </div>
                          ) : folderBrowse.dirs.length ? (
                            folderBrowse.dirs.map((directory) => (
                              <button
                                className="folder-option"
                                key={directory.path}
                                type="button"
                                onClick={() =>
                                  void loadFolderBrowse(directory.path, folderBrowse.rootId)
                                }
                              >
                                <span className="folder-option-icon">
                                  <FolderOpen size={16} />
                                </span>
                                <span className="folder-option-copy">
                                  <span>{directory.name}</span>
                                  <small>Open folder</small>
                                </span>
                                <ChevronRight size={15} />
                              </button>
                            ))
                          ) : (
                            <div className="folder-browser-message">
                              No subfolders here. You can use this folder as-is.
                            </div>
                          )}
                        </div>
                        <button
                          className="folder-scope-action"
                          type="button"
                          disabled={browseLoading || Boolean(browseError)}
                          onClick={() => {
                            setFolderId(folderBrowse.rootId)
                            setFolderPath(folderBrowse.path)
                            setFolderMenuOpen(false)
                          }}
                        >
                          <Check size={15} />
                          Use this folder
                        </button>
                      </>
                    ) : (
                      <>
                        <div className="folder-menu-heading">Choose what Ilm can search</div>
                        <button
                          className={`folder-option${folderId === '' ? ' selected' : ''}`}
                          type="button"
                          onClick={() => {
                            setFolderId('')
                            setFolderPath('')
                            setFolderMenuOpen(false)
                          }}
                        >
                          <span className="folder-option-icon">
                            <FileText size={16} />
                          </span>
                          <span className="folder-option-copy">
                            <span>All my files</span>
                            <small>Search your whole library</small>
                          </span>
                          {folderId === '' && <Check size={16} />}
                        </button>
                        {folders.map((folder) => (
                          <button
                            className="folder-option"
                            key={folder.id}
                            type="button"
                            onClick={() =>
                              void loadFolderBrowse(folder.path, folder.id)
                            }
                          >
                            <span className="folder-option-icon">
                              <FolderOpen size={16} />
                            </span>
                            <span className="folder-option-copy">
                              <span>{folder.name}</span>
                              <small>
                                {folder.state === 'indexing'
                                  ? `Learning · ${folder.done ?? 0} of ${folder.total ?? 0} files`
                                  : `${folder.files ?? 0} indexed files · Browse folders`}
                              </small>
                            </span>
                            <ChevronRight size={15} />
                          </button>
                        ))}
                        {!folders.length && (
                          <div className="folder-browser-message">
                            No indexed folders are available yet.
                          </div>
                        )}
                      </>
                    )}
                  </div>
                )}
              </div>
              <div className="toolbar-actions">
                {messages.length > 0 && (
                  <button
                    className="icon-button"
                    type="button"
                    title="New chat"
                    aria-label="New chat"
                    onClick={() => void newChat()}
                  >
                    <MessageSquarePlus size={16} />
                  </button>
                )}
              </div>
            </div>

            <div
              className="message-list"
              ref={messagesRef}
              role="region"
              aria-label="Conversation"
            >
              {messages.length === 0 ? (
                <div className="welcome">
                  <h1>Ask about your lectures</h1>
                  <p>{scopeSummary}</p>
                  <div className="suggestions" role="group" aria-label="Suggested prompts">
                    {[
                      { label: 'Show my lecture files', prompt: 'List my lecture files' },
                      { label: 'Summarize my latest slides', prompt: "What's in my latest lecture slides?" },
                      { label: 'Quiz me', prompt: 'Quiz me' },
                    ].map((suggestion) => (
                      <button
                        className="suggestion-card"
                        type="button"
                        key={suggestion.label}
                        disabled={busy}
                        onClick={() => void send(suggestion.prompt)}
                      >
                        {suggestion.label}
                        <ChevronRight size={15} />
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="conversation">
                  {messages.map((message) => (
                    <article
                      className={`message ${message.role}${message.pending ? ' pending' : ''}`}
                      key={message.id}
                    >
                      {message.role === 'assistant' && (
                        <div className="assistant-mark">
                          <img src="/ilm-mark.png" alt="" />
                        </div>
                      )}
                      <div className="message-content">
                        {message.role === 'user' ? (
                          <p>{message.text}</p>
                        ) : (
                          <>
                            {message.pending && !message.text && (
                              <div className="thinking" role="status">
                                <LoaderCircle size={15} className="spin" />
                                <span>
                                  {message.progress
                                    ? `Working through part ${message.progress.part} of ${message.progress.of}`
                                    : 'Thinking'}
                                </span>
                              </div>
                            )}
                            {message.lectureFiles && message.lectureFiles.length > 0 ? (
                              <div className="lecture-results">
                                <p>Preview a lecture, or let Ilm explain it slide by slide.</p>
                                {message.lectureFiles.map((file) => (
                                  <div className="lecture-result" key={file.fid}>
                                    <FileText size={16} />
                                    <span className="lecture-result-name" title={file.name}>
                                      {file.name}
                                    </span>
                                    <button
                                      type="button"
                                      onClick={() => void openSlide({ fid: file.fid, num: 1, file: file.name })}
                                    >
                                      Preview
                                    </button>
                                    <button
                                      type="button"
                                      className="primary"
                                      disabled={busy}
                                      onClick={() =>
                                        void send(`Explain ${file.name} slide by slide.`, file.fid)
                                      }
                                    >
                                      Explain
                                    </button>
                                  </div>
                                ))}
                              </div>
                            ) : message.text ? (
                              <ReactMarkdown
                                remarkPlugins={[remarkGfm, remarkMath]}
                                rehypePlugins={[rehypeKatex]}
                                components={{
                                  a: ({ href, children }) => {
                                    if (href?.startsWith(SLIDE_LINK)) {
                                      const [fid, num] = href.slice(SLIDE_LINK.length).split('/')
                                      const fileId = decodeURIComponent(fid)
                                      const file =
                                        message.slides?.find((reference) => reference.fid === fileId)?.file
                                        ?? message.focusFile?.name
                                        ?? ''
                                      return (
                                        <button
                                          type="button"
                                          className="inline-citation"
                                          title="Open slide preview"
                                          onClick={() => void openSlide({ fid: fileId, num: Number(num), file })}
                                        >
                                          {children}
                                        </button>
                                      )
                                    }
                                    return <a href={href} target="_blank" rel="noreferrer">{children}</a>
                                  },
                                }}
                              >
                                {linkSlideCitations(
                                  normalizeMathMarkdown(message.text),
                                  message.slides,
                                  message.focusFile,
                                )}
                              </ReactMarkdown>
                            ) : null}
                            {message.error && (
                              <p className="message-error">{message.error}</p>
                            )}
                            {message.text &&
                              !message.pending &&
                              message.grounded === false && (
                                <p className="grounding-note">
                                  Not based on your files. Double-check course-specific details.
                                </p>
                              )}
                            {otherSources(message).length > 0 && (
                              <div className="source-list" role="group" aria-label="Sources">
                                <span className="source-list-label">Sources</span>
                                {otherSources(message).map((source) => (
                                  <span className="source-chip" key={source}>
                                    <FileText size={12} />
                                    <span>{source}</span>
                                  </span>
                                ))}
                              </div>
                            )}
                            {message.filename && (
                              <a
                                className="file-result"
                                href={`${API}/outputs/${encodeURIComponent(message.filename)}`}
                                target="_blank"
                                rel="noreferrer"
                              >
                                <FileText size={15} />
                                Download {message.filename}
                              </a>
                            )}
                            {!message.pending && message.slides && message.slides.length > 0 && (
                              <div className="citations" role="group" aria-label="Cited slides">
                                {message.slides.map((reference) => (
                                  <button
                                    type="button"
                                    className="citation-card"
                                    key={`${reference.fid}-${reference.num}`}
                                    aria-label={`Open ${reference.file}, slide ${reference.num}`}
                                    title={`${reference.file} · Slide ${reference.num}`}
                                    onClick={() => void openSlide(reference)}
                                  >
                                    <span className="citation-thumb">
                                      <img
                                        src={slideImageUrl(reference.fid, reference.num)}
                                        alt=""
                                        loading="lazy"
                                        onError={(event) => {
                                          event.currentTarget.style.display = 'none'
                                        }}
                                      />
                                      <FileText size={16} />
                                    </span>
                                    <span className="citation-label">
                                      <strong>Slide {reference.num}</strong>
                                      <span>{reference.file}</span>
                                    </span>
                                  </button>
                                ))}
                              </div>
                            )}
                            {!message.pending &&
                              message.focusFile &&
                              (!message.slides || message.slides.length === 0) && (
                                <button
                                  type="button"
                                  className="file-result preview-file"
                                  onClick={() =>
                                    void openSlide({
                                      fid: message.focusFile!.fid,
                                      num: 1,
                                      file: message.focusFile!.name,
                                    })
                                  }
                                >
                                  <Images size={15} />
                                  Preview {message.focusFile.name}
                                </button>
                              )}
                            {message.text && !message.pending && !message.lectureFiles?.length && (
                              <button
                                className="copy-button"
                                type="button"
                                onClick={() => void copyMessage(message)}
                              >
                                {copiedMessageId === message.id ? (
                                  <Check size={13} />
                                ) : (
                                  <Copy size={13} />
                                )}
                                {copiedMessageId === message.id ? 'Copied' : 'Copy'}
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </div>

            <footer className="composer-wrap">
              {notice && (
                <div className="notice" role="status">
                  <span>{notice}</span>
                  <button type="button" aria-label="Dismiss" onClick={() => setNotice('')}>
                    <X size={14} />
                  </button>
                </div>
              )}
              <div className="composer">
                <textarea
                  ref={inputRef}
                  value={draft}
                  rows={1}
                  placeholder="Ask about your files..."
                  aria-label="Message. Press Enter to send, Shift plus Enter for a new line."
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={onComposerKeyDown}
                />
                {health?.solver && (
                  <div className="model-picker">
                    <button
                      className="composer-tool"
                      type="button"
                      aria-haspopup="menu"
                      aria-expanded={modelMenuOpen}
                      aria-label={`Answer mode: ${strongModel ? 'Strong' : 'Fast'}`}
                      onClick={() => setModelMenuOpen((value) => !value)}
                    >
                      {strongModel ? 'Strong' : 'Fast'}
                      <ChevronDown size={13} />
                    </button>
                    {modelMenuOpen && (
                      <div className="model-menu" role="menu">
                        {[
                          { strong: false, label: 'Fast', hint: 'Quick everyday answers' },
                          { strong: true, label: 'Strong', hint: 'Slower, better at slides and solving' },
                        ].map((option) => (
                          <button
                            type="button"
                            role="menuitemradio"
                            aria-checked={strongModel === option.strong}
                            key={option.label}
                            onClick={() => {
                              setStrongModel(option.strong)
                              setModelMenuOpen(false)
                            }}
                          >
                            <span>{option.label}</span>
                            <small>{option.hint}</small>
                            {strongModel === option.strong && <Check size={14} />}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                <button
                  className={`send-button${busy ? ' stop' : ''}`}
                  type="button"
                  aria-label={busy ? 'Stop generating' : 'Send message'}
                  disabled={!busy && !draft.trim()}
                  onClick={() => (busy ? abortRef.current?.abort() : void send())}
                >
                  {busy ? <Square size={13} fill="currentColor" /> : <ArrowUp size={17} />}
                </button>
              </div>
            </footer>
          </div>
        )}
      </section>

      {slide && (
        <section
          className="slide-window"
          role="dialog"
          aria-modal="false"
          aria-label="Slide preview"
        >
          <header className="slide-header">
            <div data-tauri-drag-region>
              <strong>
                {slideInfo?.kind === 'page' ? 'Page' : 'Slide'} {slide.num}
              </strong>
              <span>{slideInfo?.file ?? slide.file}</span>
            </div>
            <div className="slide-controls">
              <button
                type="button"
                aria-label="Previous slide"
                disabled={slide.num <= 1}
                onClick={() => stepSlide(-1)}
              >
                <ArrowDown className="previous-slide" size={16} />
              </button>
              <button
                type="button"
                aria-label="Next slide"
                disabled={Boolean(slideInfo?.count && slide.num >= slideInfo.count)}
                onClick={() => stepSlide(1)}
              >
                <ArrowDown className="next-slide" size={16} />
              </button>
              <button type="button" aria-label="Close preview" onClick={closeSlide}>
                <X size={17} />
              </button>
            </div>
          </header>
          <div className="slide-body">
            {slideLoading ? (
              <div className="slide-empty"><LoaderCircle className="spin" /></div>
            ) : slideInfo?.image && !slideImageFailed ? (
              <>
                {!slideImageLoaded && (
                  <div className="slide-empty slide-rendering">
                    <LoaderCircle className="spin" />
                    <span>Rendering slide…</span>
                  </div>
                )}
                <img
                  className={`slide-image${slideImageLoaded ? ' loaded' : ''}`}
                  key={`${slide.fid}-${slide.num}`}
                  src={slideImageUrl(slide.fid, slide.num)}
                  alt={slideInfo.title || `${slideInfo.kind} ${slide.num}`}
                  onLoad={() => setSlideImageLoaded(true)}
                  onError={() => setSlideImageFailed(true)}
                />
              </>
            ) : (
              <div className="slide-text">
                <h2>{slideInfo?.title || `${slideInfo?.kind ?? 'Slide'} ${slide.num}`}</h2>
                <p>{slideInfo?.text || 'No preview is available for this slide.'}</p>
              </div>
            )}
          </div>
          {slideInfo?.image && slideInfo.count > 1 && (
            <div className="filmstrip" ref={filmstripRef} role="list" aria-label="All slides">
              {Array.from({ length: slideInfo.count }, (_, index) => index + 1).map((num) => (
                <button
                  type="button"
                  role="listitem"
                  key={num}
                  className={`filmstrip-item${num === slide.num ? ' active' : ''}`}
                  aria-label={`${slideInfo.kind === 'page' ? 'Page' : 'Slide'} ${num}`}
                  aria-current={num === slide.num ? 'true' : undefined}
                  onClick={() => num !== slide.num && void openSlide({ ...slide, num })}
                >
                  <img src={slideImageUrl(slide.fid, num)} alt="" loading="lazy" />
                  <span>{num}</span>
                </button>
              ))}
            </div>
          )}
          <footer className="slide-footer">
            <span>{slideInfo?.count ? `${slide.num} / ${slideInfo.count}` : 'Preview'}</span>
            <span>
              {slideInfo && slideInfo.image && slideInfo.exact === false
                ? 'Approximate preview · install LibreOffice for exact slides'
                : 'Use ← and → to browse'}
            </span>
          </footer>
        </section>
      )}
    </main>
  )
}

export default App
