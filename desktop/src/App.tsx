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
  ChevronLeft,
  ChevronRight,
  Copy,
  FileText,
  FolderOpen,
  History,
  LoaderCircle,
  MessageSquarePlus,
  Minus,
  Pencil,
  RefreshCw,
  SlidersHorizontal,
  Square,
  Trash2,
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
type SlideRef = { fid: string; num: number; file: string }
type LectureFileRef = { fid: string; name: string; kind: string }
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
  lectureFiles?: LectureFileRef[]
  filename?: string
  mode?: string
  grounded?: boolean
  citations?: Citation[]
  // conversation tree: every edit or regenerate adds a sibling instead of overwriting
  parent?: string | null
  children?: string[]
  prompt?: string // what was actually sent, when it differs from what is shown (hidden context)
  fileId?: string
}
type Citation = { n: number; source: string; file: string; num: number | null; fid: string | null }
type Chat = {
  id: string
  title: string
  created: number
  updated: number
  nodes: Record<string, Message>
  roots: string[]
  active: Record<string, string> // parent id (or ROOT) -> the child shown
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
}
type ChatEvent = {
  token?: string
  error?: string
  done?: boolean
  progress?: { part: number; of: number }
  sources?: string[]
  slides?: SlideRef[]
  files?: LectureFileRef[]
  filename?: string
  mode?: string
  grounded?: boolean
  citations?: Citation[]
  text?: string // the final reply, when the server added inline citations after streaming
}

const CHATS_KEY = 'ilm.chats.v1'
const ROOT = 'root'
const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms))
const nextFrame = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

function loadChats(): Record<string, Chat> {
  try {
    const data = JSON.parse(localStorage.getItem(CHATS_KEY) ?? '{}') as Record<string, Chat>
    for (const chat of Object.values(data)) {
      for (const node of Object.values(chat.nodes)) {
        if (!node.pending) continue
        node.pending = false
        if (!node.text && !node.error) node.error = 'This reply was interrupted.'
      }
    }
    return data
  } catch {
    return {}
  }
}

/** The branch on screen: from the first message, follow the chosen child at every step. */
function thread(chat?: Chat): Message[] {
  if (!chat) return []
  const out: Message[] = []
  let key = ROOT
  let ids = chat.roots
  while (ids.length) {
    const chosen = chat.active[key]
    const id = chosen && ids.includes(chosen) ? chosen : ids[ids.length - 1]
    const node = chat.nodes[id]
    if (!node) break
    out.push(node)
    key = id
    ids = node.children ?? []
  }
  return out
}

/** Messages from the first one down to `id` (inclusive), following parents. */
function pathTo(chat: Chat | undefined, id: string | null): Message[] {
  const out: Message[] = []
  let node = chat && id ? chat.nodes[id] : undefined
  while (node) {
    out.unshift(node)
    node = node.parent ? chat?.nodes[node.parent] : undefined
  }
  return out
}

const siblingsOf = (chat: Chat, node: Message) =>
  node.parent ? chat.nodes[node.parent]?.children ?? [] : chat.roots

const historyFor = (path: Message[]) =>
  path
    .filter((item) => !item.pending && item.text.trim())
    .map((item) => ({ role: item.role, content: item.prompt ?? item.text }))

/** Turn [1], [2] into links the Markdown renderer shows as clickable reference numbers. */
function linkCitations(text: string, citations?: Citation[]) {
  if (!citations?.length) return text
  const known = new Set(citations.map((citation) => citation.n))
  let fence = false
  return text.split('\n').map((line) => {
    if (/^\s*(```|~~~)/.test(line)) fence = !fence
    if (fence) return line
    return line.replace(/\[(\d{1,2})\](?!\()/g, (match, n: string) =>
      known.has(Number(n)) ? `[${n}](#cite-${n})` : match,
    )
  }).join('\n')
}

const citedNumbers = (text: string) =>
  new Set([...text.matchAll(/\[(\d{1,2})\]/g)].map((match) => Number(match[1])))

function timeAgo(when: number) {
  const minutes = Math.round((Date.now() - when) / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return days === 1 ? 'Yesterday' : days < 7 ? `${days} days ago` : new Date(when).toLocaleDateString()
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
  // LaTeX display delimiters \[ ... \] -> $$ ... $$ (Markdown would otherwise eat the backslashes)
  text = text
    .replace(/^([ \t]*)\\\[\s*$/gm, '$1$$$$')
    .replace(/^([ \t]*)\\\]\s*$/gm, '$1$$$$')
    .replace(/\\\[(.+?)\\\]/g, (_, body: string) => `$$${body.trim()}$$`)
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
  const [chats, setChats] = useState<Record<string, Chat>>(loadChats)
  const [chatId, setChatId] = useState<string | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [editingId, setEditingId] = useState('')
  const [editDraft, setEditDraft] = useState('')
  const [welcomeLeaving, setWelcomeLeaving] = useState(false)
  const [collapsing, setCollapsing] = useState(false)
  const [folders, setFolders] = useState<Folder[]>([])
  const [folderId, setFolderId] = useState('')
  const [folderPath, setFolderPath] = useState('')
  const [folderMenuOpen, setFolderMenuOpen] = useState(false)
  const [folderBrowse, setFolderBrowse] = useState<FolderBrowse | null>(null)
  const [browseLoading, setBrowseLoading] = useState(false)
  const [browseError, setBrowseError] = useState('')
  const [health, setHealth] = useState<Health | null>(null)
  const [strongModel, setStrongModel] = useState(true)
  const [modelMenuOpen, setModelMenuOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [slide, setSlide] = useState<SlideRef | null>(null)
  const [slideInfo, setSlideInfo] = useState<SlideInfo | null>(null)
  const [slideLoading, setSlideLoading] = useState(false)
  const [slideImageFailed, setSlideImageFailed] = useState(false)
  const [slideImageLoaded, setSlideImageLoaded] = useState(false)
  const [copiedMessageId, setCopiedMessageId] = useState('')
  const [notice, setNotice] = useState('')
  const messagesRef = useRef<HTMLDivElement>(null)
  const folderPickerRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const windowTransitioning = useRef(false)
  const chat = chatId ? chats[chatId] : undefined
  const messages = thread(chat)
  const inChat = messages.length > 0

  // keep every chat on disk (WebView storage survives restarts); debounced while a reply streams in
  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        localStorage.setItem(CHATS_KEY, JSON.stringify(chats))
      } catch (error) {
        console.warn('Unable to save chat history', error)
      }
    }, 300)
    return () => window.clearTimeout(timer)
  }, [chats])

  /**
   * Size the native window to a layout ('bubble' | 'panel' | 'preview'). The window is always
   * exactly as big as what it shows. When it grows, Rust hides it; it is shown again only after
   * the page has drawn at the new size (`beforeReveal` runs while hidden), so no old picture
   * ever appears stretched across the screen.
   */
  const resizeNativeWindow = useCallback(async (layout: WindowLayout, beforeReveal?: () => void) => {
    if (!isTauri()) {
      if (beforeReveal) flushSync(beforeReveal)
      return
    }
    try {
      await invoke('set_window_region', { layout })
      if (beforeReveal) flushSync(beforeReveal)
      await sleep(50)
    } finally {
      await invoke('reveal_window')
    }
  }, [])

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
      await invoke('set_window_region', { layout: 'bubble' })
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
  }, [])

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
  }, [chats, chatId])

  useEffect(() => {
    const textarea = inputRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 108)}px`
    textarea.style.overflowY = textarea.scrollHeight > 108 ? 'auto' : 'hidden'
  }, [draft])

  /** Open: the window grows (hidden) to the panel's size, then the bubble grows into the panel. */
  const expand = async () => {
    if (expanded || windowTransitioning.current) return
    windowTransitioning.current = true
    try {
      await resizeNativeWindow('panel')
      await nextFrame()
      flushSync(() => {
        setPanelVisible(true)
        setExpanded(true)
      })
      window.setTimeout(() => inputRef.current?.focus(), PANEL_TRANSITION_MS + 40)
    } catch (error) {
      console.error('Unable to expand Ilm', error)
      setNotice('Could not open the Ilm panel.')
    } finally {
      windowTransitioning.current = false
    }
  }

  /** Close: the panel shrinks back into the bubble (same motion as opening), then the window shrinks. */
  const collapse = async () => {
    if (!expanded || windowTransitioning.current) return
    windowTransitioning.current = true
    setModelMenuOpen(false)
    setFolderMenuOpen(false)
    try {
      if (slide) {
        await resizeNativeWindow('panel')
        flushSync(() => {
          setSlide(null)
          setSlideInfo(null)
        })
      }
      // the opening played backwards: the panel shrinks into the bubble while its contents fade
      flushSync(() => {
        setCollapsing(true)
        setExpanded(false)
      })
      await sleep(PANEL_TRANSITION_MS + 20)
      flushSync(() => {
        setPanelVisible(false)
        setCollapsing(false)
      })
      await resizeNativeWindow('bubble')
    } catch (error) {
      console.error('Unable to collapse Ilm', error)
      setCollapsing(false)
      setNotice('Could not resize the Ilm window.')
    } finally {
      windowTransitioning.current = false
    }
  }

  const updateNode = (cid: string, id: string, change: (node: Message) => Partial<Message>) => {
    setChats((all) => {
      const target = all[cid]?.nodes[id]
      if (!target) return all
      return {
        ...all,
        [cid]: { ...all[cid], nodes: { ...all[cid].nodes, [id]: { ...target, ...change(target) } } },
      }
    })
  }

  /** Stream one reply from /chat into the assistant message `aid` of chat `cid`. */
  const streamReply = async (cid: string, aid: string, body: Record<string, unknown>) => {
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
          session_id: cid,
          folder_id: folderId || null,
          folder_path: folderId && folderPath ? folderPath : null,
          model: strongModel ? 'strong' : 'main',
          ...body,
        }),
      })
      if (!response.ok) {
        let detail = `Ilm returned an error (${response.status}).`
        try {
          const data = (await response.json()) as { detail?: string }
          if (typeof data.detail === 'string' && data.detail) detail = data.detail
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
          updateNode(cid, aid, (item) => ({
            text: event.done && event.text ? event.text : item.text + (event.token ?? ''),
            error: event.error ?? item.error,
            progress: event.progress ?? item.progress,
            sources: event.done ? event.sources ?? [] : item.sources,
            slides: event.done ? event.slides ?? [] : item.slides,
            lectureFiles: event.done ? event.files ?? [] : item.lectureFiles,
            filename: event.done ? event.filename : item.filename,
            mode: event.done ? event.mode : item.mode,
            grounded: event.done ? event.grounded : item.grounded,
            citations: event.done ? event.citations ?? [] : item.citations,
          }))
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
        updateNode(cid, aid, () => ({
          error: 'The response ended before it finished. Please try again.',
        }))
      }
    } catch (error) {
      const stopped = error instanceof DOMException && error.name === 'AbortError'
      updateNode(cid, aid, () => ({
        ...(stopped ? { text: `${replyText}\n\n_(stopped)_` } : {}),
        error: stopped
          ? undefined
          : error instanceof Error && error.message !== 'Failed to fetch'
            ? error.message
            : 'Could not reach Ilm. Start the backend with `py ilm.py`.',
      }))
    } finally {
      updateNode(cid, aid, () => ({ pending: false }))
      abortRef.current = null
      setBusy(false)
    }
  }

  /**
   * Send a message. `prompt` is hidden context: it is what the model receives while `text` is what the
   * chat shows. `parentId` (for edits) puts the message under an earlier point of the conversation,
   * as a new branch next to the old one.
   */
  const send = async (
    override?: string,
    fileId?: string,
    options: { prompt?: string; parentId?: string | null } = {},
  ) => {
    const text = (override ?? draft).trim()
    if (!text || busy) return

    let cid = chatId && chats[chatId] ? chatId : null
    const now = Date.now()
    if (!cid) {
      setHistoryOpen(false)
      setWelcomeLeaving(true) // the welcome title fades out first, then the chat (and the corner logo) come in
      await sleep(240)
      const newId = crypto.randomUUID()
      cid = newId
      setChats((all) => ({
        ...all,
        [newId]: { id: newId, title: text.slice(0, 80), created: now, updated: now, nodes: {}, roots: [], active: {} },
      }))
      setChatId(newId)
    }
    const parentId = options.parentId !== undefined
      ? options.parentId
      : messages.length ? messages[messages.length - 1].id : null
    const history = historyFor(pathTo(chats[cid], parentId))
    const uid = crypto.randomUUID()
    const aid = crypto.randomUUID()
    const target = cid
    setChats((all) => {
      const current = all[target]
      const nodes: Record<string, Message> = {
        ...current.nodes,
        [uid]: { id: uid, role: 'user', text, prompt: options.prompt, fileId, parent: parentId, children: [aid] },
        [aid]: { id: aid, role: 'assistant', text: '', pending: true, parent: uid, children: [] },
      }
      let roots = current.roots
      if (parentId && nodes[parentId]) {
        nodes[parentId] = { ...nodes[parentId], children: [...(nodes[parentId].children ?? []), uid] }
      } else {
        roots = [...roots, uid]
      }
      return {
        ...all,
        [target]: {
          ...current,
          nodes,
          roots,
          active: { ...current.active, [parentId ?? ROOT]: uid, [uid]: aid },
          updated: now,
        },
      }
    })
    setDraft('')
    setWelcomeLeaving(false)
    await streamReply(target, aid, {
      text: options.prompt ?? text,
      file_id: fileId ?? null,
      history,
    })
  }

  /** Ask again: a new reply next to the old one, with arrows to flip between them. */
  const regenerate = async (reply: Message) => {
    if (!chat || busy || !reply.parent) return
    const question = chat.nodes[reply.parent]
    if (!question) return
    const cid = chat.id
    const aid = crypto.randomUUID()
    setChats((all) => {
      const current = all[cid]
      const asked = current.nodes[question.id]
      return {
        ...all,
        [cid]: {
          ...current,
          nodes: {
            ...current.nodes,
            [aid]: { id: aid, role: 'assistant', text: '', pending: true, parent: question.id, children: [] },
            [question.id]: { ...asked, children: [...(asked.children ?? []), aid] },
          },
          active: { ...current.active, [question.id]: aid },
          updated: Date.now(),
        },
      }
    })
    await streamReply(cid, aid, {
      text: question.prompt ?? question.text,
      file_id: question.fileId ?? null,
      history: historyFor(pathTo(chat, question.parent ?? null)),
    })
  }

  const startEdit = (message: Message) => {
    setEditingId(message.id)
    setEditDraft(message.text)
  }

  const saveEdit = (message: Message) => {
    const text = editDraft.trim()
    setEditingId('')
    if (!text || text === message.text.trim()) return
    void send(text, message.fileId, { parentId: message.parent ?? null })
  }

  const switchBranch = (message: Message, delta: number) => {
    if (!chat || busy) return
    const siblings = siblingsOf(chat, message)
    const next = siblings[siblings.indexOf(message.id) + delta]
    if (!next) return
    setChats((all) => ({
      ...all,
      [chat.id]: { ...all[chat.id], active: { ...all[chat.id].active, [message.parent ?? ROOT]: next } },
    }))
  }

  const newChat = () => {
    abortRef.current?.abort()
    setChatId(null)
    setHistoryOpen(false)
    setEditingId('')
    setDraft('')
  }

  const openChat = (id: string) => {
    if (busy) abortRef.current?.abort()
    setChatId(id)
    setHistoryOpen(false)
    setEditingId('')
  }

  const deleteChat = (id: string) => {
    setChats((all) => {
      const rest = { ...all }
      delete rest[id]
      return rest
    })
    if (chatId === id) setChatId(null)
    void fetch(`${API}/reset/${encodeURIComponent(id)}`, { method: 'POST' }).catch(() => undefined)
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
    const opening = !slide
    flushSync(() => {
      setSlide(reference)
      setSlideInfo(null)
      setSlideImageFailed(false)
      setSlideImageLoaded(false)
      setSlideLoading(true)
    })
    if (opening) {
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
      setSlideInfo((await response.json()) as SlideInfo)
    } catch {
      setNotice('Could not load that slide.')
    } finally {
      setSlideLoading(false)
    }
  }

  const closeSlide = async () => {
    if (!slide) return
    try {
      // shrink first (the preview just slides out of the window), then remove it
      await resizeNativeWindow('panel')
      setSlide(null)
      setSlideInfo(null)
    } catch (error) {
      setSlide(null)
      setSlideInfo(null)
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

  const onComposerKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      if (busy) abortRef.current?.abort()
      else void send()
    }
  }

  const selectedFolder = folders.find((folder) => folder.id === folderId)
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
        if (editingId) {
          setEditingId('')
          return
        }
        if (historyOpen) {
          setHistoryOpen(false)
          return
        }
        if (slide) void closeSlide()
        else void collapse()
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
          <>
          {collapsing && (
            <span className="collapse-mark" aria-hidden="true">
              <img src="/ilm-mark.png" alt="" />
            </span>
          )}
          <div className={`panel${collapsing ? ' collapsing' : ''}`}>
            <header className="topbar">
              <div
                className="drag-zone"
                data-tauri-drag-region
                title="Drag to move · double-click to return to the corner"
                onDoubleClick={() => void positionTopRight()}
              >
                <span className={`brand${inChat ? ' brand-out' : ''}`}>
                  <span className="brand-mark">
                    <img src="/ilm-mark.png" alt="" />
                  </span>
                  <span className="brand-title">ilm</span>
                </span>
                {inChat && (
                  <span className="chat-title" key={`title-${chatId}`} title={chat?.title}>
                    {chat?.title}
                  </span>
                )}
              </div>
              {inChat && (
                <span className="corner-mark" key={`mark-${chatId}`} aria-hidden="true">
                  <img src="/ilm-mark.png" alt="" />
                </span>
              )}
              <button
                className="icon-button close-button"
                type="button"
                title="Collapse"
                aria-label="Collapse"
                onClick={() => void collapse()}
              >
                <Minus size={16} />
              </button>
            </header>

            <div className="toolbar">
              <span className="files-label">Files</span>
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
                  {selectedFolder?.state === 'indexing' && (
                    <span className="folder-learning">
                      {selectedFolder.done ?? 0}/{selectedFolder.total ?? 0}
                    </span>
                  )}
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
                <button
                  className={`icon-button${historyOpen ? ' active' : ''}`}
                  type="button"
                  title="Chat history"
                  aria-label="Chat history"
                  aria-pressed={historyOpen}
                  onClick={() => setHistoryOpen((open) => !open)}
                >
                  <History size={16} />
                </button>
                {(inChat || historyOpen) && (
                  <button
                    className="icon-button"
                    type="button"
                    title="New chat"
                    aria-label="New chat"
                    onClick={newChat}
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
              {historyOpen ? (
                <div className="history">
                  <div className="history-head">
                    <strong>Your chats</strong>
                    <span>{Object.keys(chats).length}</span>
                  </div>
                  {Object.values(chats).length ? (
                    Object.values(chats)
                      .sort((a, b) => b.updated - a.updated)
                      .map((item) => (
                        <div className={`history-row${item.id === chatId ? ' current' : ''}`} key={item.id}>
                          <button className="history-open" type="button" onClick={() => openChat(item.id)}>
                            <span>{item.title}</span>
                            <small>{timeAgo(item.updated)}</small>
                          </button>
                          <button
                            className="icon-button history-delete"
                            type="button"
                            title="Delete chat"
                            aria-label={`Delete chat: ${item.title}`}
                            onClick={() => deleteChat(item.id)}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      ))
                  ) : (
                    <div className="history-empty">No chats yet. Your conversations will be saved here.</div>
                  )}
                </div>
              ) : messages.length === 0 ? (
                <div className={`welcome${welcomeLeaving ? ' leaving' : ''}`}>
                  <div className="welcome-content">
                    <h1>Make sense of your lectures.</h1>
                    <p>Ask a question about the files you’ve selected.</p>
                    <div
                      className="suggestions"
                      role="group"
                      aria-label="Suggested prompts"
                    >
                      <button
                        className="suggestion-card"
                        type="button"
                        onClick={() =>
                          void send('Summarize my latest lecture slides', undefined, {
                            prompt:
                              'Give me an overview of my latest lecture slides: say in one sentence what the ' +
                              'lecture is about, then list its main topics as short bullets.',
                          })
                        }
                      >
                        <span className="suggestion-copy"><strong>Summarize recent slides</strong></span>
                        <ChevronRight className="suggestion-arrow" size={16} />
                      </button>
                      <button
                        className="suggestion-card"
                        type="button"
                        onClick={() => {
                          setDraft('Explain slide 5 of my latest lecture')
                          inputRef.current?.focus()
                        }}
                      >
                        <span className="suggestion-copy"><strong>Explain a slide</strong></span>
                        <ChevronRight className="suggestion-arrow" size={16} />
                      </button>
                      <button
                        className="suggestion-card"
                        type="button"
                        onClick={() =>
                          void send('Quiz me', undefined, { prompt: 'Quiz me on my latest lecture slides' })
                        }
                      >
                        <span className="suggestion-copy"><strong>Quiz me</strong></span>
                        <ChevronRight className="suggestion-arrow" size={16} />
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="conversation">
                  {messages.map((message) => {
                    const siblings = chat ? siblingsOf(chat, message) : [message.id]
                    const branch = siblings.indexOf(message.id)
                    const branchSwitch = siblings.length > 1 && (
                      <span className="branch-switch" aria-label={`Version ${branch + 1} of ${siblings.length}`}>
                        <button
                          type="button"
                          aria-label="Previous version"
                          disabled={busy || branch <= 0}
                          onClick={() => switchBranch(message, -1)}
                        >
                          <ChevronLeft size={14} />
                        </button>
                        <span>{branch + 1}/{siblings.length}</span>
                        <button
                          type="button"
                          aria-label="Next version"
                          disabled={busy || branch >= siblings.length - 1}
                          onClick={() => switchBranch(message, 1)}
                        >
                          <ChevronRight size={14} />
                        </button>
                      </span>
                    )
                    const cited = citedNumbers(message.text)
                    const references = (message.citations ?? []).filter(
                      (citation) => !cited.size || cited.has(citation.n),
                    )
                    const openCitation = (citation?: Citation) => {
                      if (citation?.fid && citation.num) {
                        void openSlide({ fid: citation.fid, num: citation.num, file: citation.file })
                      }
                    }
                    return (
                    <article
                      className={`message ${message.role}${message.pending ? ' pending' : ''}${editingId === message.id ? ' editing' : ''}`}
                      key={message.id}
                    >
                      {message.role === 'assistant' && (
                        <div className="assistant-mark">
                          <img src="/ilm-mark.png" alt="" />
                        </div>
                      )}
                      <div className="message-content">
                        {message.role === 'user' ? (
                          editingId === message.id ? (
                            <div className="edit-box">
                              <textarea
                                value={editDraft}
                                autoFocus
                                rows={Math.min(6, Math.max(2, editDraft.split('\n').length))}
                                aria-label="Edit message"
                                onChange={(event) => setEditDraft(event.target.value)}
                                onKeyDown={(event) => {
                                  if (event.key === 'Enter' && !event.shiftKey) {
                                    event.preventDefault()
                                    saveEdit(message)
                                  }
                                }}
                              />
                              <div className="edit-actions">
                                <button type="button" onClick={() => setEditingId('')}>Cancel</button>
                                <button
                                  type="button"
                                  className="primary"
                                  disabled={busy || !editDraft.trim()}
                                  onClick={() => saveEdit(message)}
                                >
                                  Send
                                </button>
                              </div>
                            </div>
                          ) : (
                            <>
                              <p>{message.text}</p>
                              <div className="message-actions user-actions">
                                {branchSwitch}
                                <button
                                  className="action-button"
                                  type="button"
                                  title="Edit message"
                                  aria-label="Edit message"
                                  disabled={busy}
                                  onClick={() => startEdit(message)}
                                >
                                  <Pencil size={13} />
                                </button>
                              </div>
                            </>
                          )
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
                                <p>Choose a lecture to start a slide-by-slide explanation.</p>
                                {message.lectureFiles.map((file) => (
                                  <button
                                    className="lecture-result"
                                    type="button"
                                    key={file.fid}
                                    disabled={busy}
                                    onClick={() =>
                                      void send('Explain the entire lecture slide by slide.', file.fid)
                                    }
                                  >
                                    <FileText size={16} />
                                    <span className="lecture-result-name" title={file.name}>
                                      {file.name}
                                    </span>
                                    <span className="lecture-result-kind">{file.kind}</span>
                                    <span className="lecture-result-action">Explain</span>
                                  </button>
                                ))}
                              </div>
                            ) : message.text ? (
                              <ReactMarkdown
                                remarkPlugins={[remarkGfm, remarkMath]}
                                rehypePlugins={[rehypeKatex]}
                                components={{
                                  a: ({ href, children }) => {
                                    if (href?.startsWith('#cite-')) {
                                      const n = Number(href.slice(6))
                                      const citation = message.citations?.find((item) => item.n === n)
                                      return (
                                        <button
                                          className="cite-ref"
                                          type="button"
                                          title={citation ? citation.source : undefined}
                                          aria-label={`Reference ${n}${citation ? `: ${citation.source}` : ''}`}
                                          onClick={() => openCitation(citation)}
                                        >
                                          {n}
                                        </button>
                                      )
                                    }
                                    return (
                                      <a href={href} target="_blank" rel="noreferrer">
                                        {children}
                                      </a>
                                    )
                                  },
                                }}
                              >
                                {linkCitations(normalizeMathMarkdown(message.text), message.citations)}
                              </ReactMarkdown>
                            ) : null}
                            {message.error && (
                              <p className="message-error">{message.error}</p>
                            )}
                            {message.text &&
                              !message.pending &&
                              message.grounded === false && (
                                <p className="grounding-note">
                                  This reply wasn’t grounded in indexed course files. Verify any course-specific details.
                                </p>
                              )}
                            {references.length > 0 ? (
                              <div className="references" role="group" aria-label="References">
                                <span className="references-label">References</span>
                                <ol>
                                  {references.map((citation) => (
                                    <li key={citation.n}>
                                      <button
                                        type="button"
                                        disabled={!citation.fid || !citation.num}
                                        onClick={() => openCitation(citation)}
                                      >
                                        <span className="reference-n">[{citation.n}]</span>
                                        <span className="reference-text">
                                          {citation.file}
                                          {citation.num ? <em>, slide {citation.num}</em> : null}
                                        </span>
                                      </button>
                                    </li>
                                  ))}
                                </ol>
                              </div>
                            ) : (
                              <>
                                {message.sources && message.sources.length > 0 && (
                                  <div className="source-list" role="group" aria-label="Sources">
                                    <span className="source-list-label">Sources</span>
                                    {message.sources.map((source) => (
                                      <span className="source-chip" key={source}>
                                        <FileText size={12} />
                                        <span>{source}</span>
                                      </span>
                                    ))}
                                  </div>
                                )}
                                {message.slides && message.slides.length > 0 && (
                                  <div className="citations">
                                    {message.slides.map((reference) => (
                                      <button
                                        type="button"
                                        key={`${reference.fid}-${reference.num}`}
                                        aria-label={`Open ${reference.file}, slide ${reference.num}`}
                                        onClick={() => void openSlide(reference)}
                                      >
                                        {reference.file} · Slide {reference.num}
                                      </button>
                                    ))}
                                  </div>
                                )}
                              </>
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
                            {!message.pending && (message.text || message.error) && (
                              <div className="message-actions">
                                {message.text && (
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
                                <button
                                  className="copy-button"
                                  type="button"
                                  title="Write a new answer"
                                  disabled={busy}
                                  onClick={() => void regenerate(message)}
                                >
                                  <RefreshCw size={13} />
                                  Retry
                                </button>
                                {branchSwitch}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </article>
                    )
                  })}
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
                <div className="model-picker">
                  <button
                    className={`composer-tool${strongModel ? ' selected' : ''}`}
                    type="button"
                    title={`Response mode: ${strongModel ? 'Strong' : 'Fast'}`}
                    aria-label={`Response mode: ${strongModel ? 'Strong' : 'Fast'}`}
                    aria-expanded={modelMenuOpen}
                    onClick={() => setModelMenuOpen((value) => !value)}
                  >
                    <SlidersHorizontal size={18} />
                  </button>
                  {modelMenuOpen && (
                    <div className="model-menu">
                      <button
                        type="button"
                        onClick={() => {
                          setStrongModel(false)
                          setModelMenuOpen(false)
                        }}
                      >
                        <span>Fast response</span>
                        <small>Quick answers</small>
                        {!strongModel && <Check size={14} />}
                      </button>
                      <button
                        type="button"
                        disabled={!health?.solver}
                        onClick={() => {
                          setStrongModel(true)
                          setModelMenuOpen(false)
                        }}
                      >
                        <span>Strong response</span>
                        <small>{health?.solver ? 'Deeper reasoning' : 'Not available'}</small>
                        {strongModel && <Check size={14} />}
                      </button>
                    </div>
                  )}
                </div>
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
          </>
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
                  <div className="slide-empty slide-rendering" role="status">
                    <LoaderCircle className="spin" />
                    <span>Rendering the slide…</span>
                  </div>
                )}
                <img
                  className={`slide-image${slideImageLoaded ? '' : ' loading'}`}
                  src={`${API}/slide/${encodeURIComponent(slide.fid)}/${slide.num}.png`}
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
          <footer className="slide-footer">
            <span>{slideInfo?.count ? `${slide.num} / ${slideInfo.count}` : 'Preview'}</span>
            <span>Use ← and → to browse</span>
          </footer>
        </section>
      )}
    </main>
  )
}

export default App
