export const TOKEN_KEY = 'archboard_access_token'

export function getAccessToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function authHeaders(includeJson = false) {
  const token = getAccessToken()
  return {
    ...(includeJson ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

export function makeNode(item, index) {
  return {
    id: crypto.randomUUID(),
    type: 'architecture',
    position: { x: 120 + (index % 3) * 220, y: 100 + Math.floor(index / 3) * 140 },
    data: { label: item.label, kind: item.kind, technology: item.technology },
  }
}

export function edgeKey(edge) {
  const source = edge.source ?? ''
  const sourceHandle = edge.sourceHandle ?? ''
  const target = edge.target ?? ''
  const targetHandle = edge.targetHandle ?? ''
  if (!source || !target) return ''
  return `${source}|${sourceHandle}|${target}|${targetHandle}`
}

export function normalizeDocument(document) {
  const edges = Array.isArray(document?.edges) ? document.edges : []
  const uniqueEdges = edges.filter((edge, index, allEdges) =>
    allEdges.findIndex(candidate => edgeKey(candidate) === edgeKey(edge)) === index
  )

  return {
    ...document,
    nodes: Array.isArray(document?.nodes) ? document.nodes : [],
    edges: uniqueEdges,
    entities: Array.isArray(document?.entities) ? document.entities : [],
  }
}

export function mergeChatMessages(current, incoming) {
  const messagesById = new Map(current.map(message => [message.id, message]))
  incoming.forEach(message => messagesById.set(message.id, message))
  return [...messagesById.values()].sort((left, right) =>
    new Date(left.created_at).getTime() - new Date(right.created_at).getTime()
  )
}

export function getChatDateKey(value) {
  const date = new Date(value)
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`
}

export function formatChatDate(value) {
  const date = new Date(value)
  const today = new Date()
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)

  if (getChatDateKey(date) === getChatDateKey(today)) return 'Today'
  if (getChatDateKey(date) === getChatDateKey(yesterday)) return 'Yesterday'

  return date.toLocaleDateString([], {
    month: 'long',
    day: 'numeric',
    ...(date.getFullYear() === today.getFullYear() ? {} : { year: 'numeric' }),
  })
}

function draftStorageKey(boardId) {
  return `archboard_draft_${boardId}`
}

export function readStoredDraft(boardId) {
  try {
    const raw = sessionStorage.getItem(draftStorageKey(boardId))
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed?.document) return null
    return {
      name: typeof parsed.name === 'string' ? parsed.name : null,
      revision: Number.isInteger(parsed.revision) ? parsed.revision : null,
      conflicted: parsed.conflicted === true,
      document: normalizeDocument(parsed.document),
    }
  } catch {
    return null
  }
}

export function writeStoredDraft(boardId, draft) {
  try {
    sessionStorage.setItem(draftStorageKey(boardId), JSON.stringify(draft))
  } catch {}
}

export function clearStoredDraft(boardId) {
  try {
    sessionStorage.removeItem(draftStorageKey(boardId))
  } catch {}
}
