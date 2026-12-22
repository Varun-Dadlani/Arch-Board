import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  FiActivity,
  FiAlertTriangle,
  FiInfo,
  FiLayers,
  FiSearch,
  FiUsers,
  FiSave,
  FiBox,
  FiChevronDown,
  FiChevronUp,
  FiCode,
  FiDatabase,
  FiDownload,
  FiEye,
  FiEyeOff,
  FiFile,
  FiHardDrive,
  FiLogOut,
  FiMessageCircle,
  FiMoon,
  FiPlus,
  FiSend,
  FiSidebar,
  FiTrash2,
  FiX,
} from 'react-icons/fi'
import {
  SiAngular,
  SiDjango,
  SiExpress,
  SiFastapi,
  SiMongodb,
  SiMysql,
  SiPostgresql,
  SiRabbitmq,
  SiReact,
  SiRedis,
  SiSpringboot,
  SiVuedotjs,
} from 'react-icons/si'
import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  Background,
  ConnectionMode,
  Controls,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useEdgesState,
  useNodesState,
} from '@xyflow/react'
import { nodeCatalog } from './catalog.js'
import DataModelDialog from './DataModelDialog.jsx'
import { UserError, apiMessage, errorMessage, responseError } from './errorMessages.js'
import Toast from './Toast.jsx'
import { boardEdits, rebaseBoardEdits, reconcileCanvasNodes } from './boardEdits.js'
import {
  TOKEN_KEY, authHeaders, clearStoredDraft, edgeKey, formatChatDate, getAccessToken, getChatDateKey,
  makeNode, mergeChatMessages, normalizeDocument, readStoredDraft, writeStoredDraft,
} from './boardClient.js'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const WS_URL = import.meta.env.VITE_WS_URL || API_URL.replace(/^http/, 'ws')
const THEME_KEY = 'archboard_theme'
const EDGE_ANIMATION_KEY = 'archboard_edge_animation'
const emptyDocument = { nodes: [], edges: [], entities: [] }
const technologyIcons = {
  react: { Icon: SiReact, color: '#61dafb' },
  angular: { Icon: SiAngular, color: '#dd0031' },
  vue: { Icon: SiVuedotjs, color: '#42b883' },
  fastapi: { Icon: SiFastapi, color: '#009688' },
  django: { Icon: SiDjango, color: '#44b78b' },
  express: { Icon: SiExpress, color: '#9ba8bf' },
  'spring-boot': { Icon: SiSpringboot, color: '#6db33f' },
  postgresql: { Icon: SiPostgresql, color: '#4169e1' },
  mongodb: { Icon: SiMongodb, color: '#47a248' },
  mysql: { Icon: SiMysql, color: '#4479a1' },
  redis: { Icon: SiRedis, color: '#ff4438' },
  rabbitmq: { Icon: SiRabbitmq, color: '#ff6600' },
  'object-storage': { Icon: FiHardDrive, color: '#a78bfa' },
}

function TechnologyIcon({ technology }) {
  const { Icon, color } = technologyIcons[technology] || { Icon: FiBox, color: 'var(--blue)' }
  return <Icon style={{ color }} />
}

function ArchitectureNode({ data, selected }) {
  const connectedHandles = data.connectedHandles || []

  return (
    <div className={`architecture-node${selected ? ' is-selected' : ''}`}>
      <Handle id="top-target" className={connectedHandles.includes('top-target') ? 'is-connected' : ''} type="source" position={Position.Top} />
      <Handle id="right-source" className={connectedHandles.includes('right-source') ? 'is-connected' : ''} type="source" position={Position.Right} />
      <Handle id="bottom-source" className={connectedHandles.includes('bottom-source') ? 'is-connected' : ''} type="source" position={Position.Bottom} />
      <Handle id="left-target" className={connectedHandles.includes('left-target') ? 'is-connected' : ''} type="source" position={Position.Left} />
      <span className="architecture-node-icon" aria-hidden="true">
        <TechnologyIcon technology={data.technology} />
      </span>
      <span className="architecture-node-label" title={data.label}>{data.label}</span>
    </div>
  )
}

const nodeTypes = {
  architecture: ArchitectureNode,
  default: ArchitectureNode,
}

function AppDialog({ dialog, onClose }) {
  const dialogRef = useRef(null)

  useEffect(() => {
    const element = dialogRef.current
    if (!element) return

    if (dialog && !element.open) element.showModal()
    if (!dialog && element.open) element.close()
  }, [dialog])

  return (
    <dialog
      ref={dialogRef}
      className="app-dialog"
      aria-labelledby={dialog ? 'app-dialog-title' : undefined}
      aria-describedby={dialog ? 'app-dialog-message' : undefined}
      onCancel={event => {
        event.preventDefault()
        onClose()
      }}
    >
      {dialog && (
        <>
          <div className="app-dialog-main">
            <div className={`app-dialog-icon ${dialog.isDanger ? 'is-danger' : ''}`} aria-hidden="true">
              {dialog.isDanger ? <FiAlertTriangle /> : <FiInfo />}
            </div>
            <div className="app-dialog-copy">
              <h2 id="app-dialog-title">{dialog.title}</h2>
              <p id="app-dialog-message">{dialog.message}</p>
            </div>
          </div>
          <div className="app-dialog-actions">
            {dialog.onConfirm && (
              <button className="secondary" type="button" onClick={onClose}>
                Cancel
              </button>
            )}
            <button
              className={dialog.isDanger && dialog.onConfirm ? 'danger-button' : 'primary'}
              type="button"
              autoFocus
              onClick={() => {
                const confirm = dialog.onConfirm
                onClose()
                confirm?.()
              }}
            >
              {dialog.confirmLabel || (dialog.onConfirm ? 'Confirm' : 'Got it')}
            </button>
          </div>
        </>
      )}
    </dialog>
  )
}

function AppContent() {
  const { screenToFlowPosition } = useReactFlow()
  const [board, setBoard] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(() => !window.matchMedia('(max-width: 760px)').matches)
  const [boards, setBoards] = useState([])
  const [nodes, setNodes] = useNodesState([])
  const [edges, setEdges] = useEdgesState([])
  const [entities, setEntities] = useState([])
  const nodesWithConnectedHandles = useMemo(() => {
    const connectedHandlesByNode = new Map()
    edges.forEach(edge => {
      if (edge.sourceHandle) {
        const handles = connectedHandlesByNode.get(edge.source) || []
        handles.push(edge.sourceHandle)
        connectedHandlesByNode.set(edge.source, handles)
      }
      if (edge.targetHandle) {
        const handles = connectedHandlesByNode.get(edge.target) || []
        handles.push(edge.targetHandle)
        connectedHandlesByNode.set(edge.target, handles)
      }
    })

    return nodes.map(node => ({
      ...node,
      data: {
        ...node.data,
        connectedHandles: connectedHandlesByNode.get(node.id) || [],
      },
    }))
  }, [edges, nodes])
  const [name, setName] = useState('')
  const [isCreateBoardOpen, setIsCreateBoardOpen] = useState(false)
  const [createBoardName, setCreateBoardName] = useState('')
  const [isCreatingBoard, setIsCreatingBoard] = useState(false)
  const [appDialog, setAppDialog] = useState(null)
  const [notification, setNotification] = useState(null)
  const dismissToast = useCallback(() => setNotification(null), [])
  const notify = useCallback((message, kind = 'info') => {
    setNotification(current => current?.message === message && current.kind === kind ? current : { message, kind })
  }, [])
  const toast = <Toast notification={notification} onDismiss={dismissToast} />
  const [boilerplate, setBoilerplate] = useState(null)
  const [boilerplateCollapsed, setBoilerplateCollapsed] = useState(false)
  const [dataModelSession, setDataModelSession] = useState(null)
  const [boardRole, setBoardRole] = useState(null)
  const [authUser, setAuthUser] = useState(null)
  const [authReady, setAuthReady] = useState(false)
  const [authMode, setAuthMode] = useState('login')
  const [authError, setAuthError] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [authForm, setAuthForm] = useState({ username: '', email: '', password: '' })
  const [sidebarPanel, setSidebarPanel] = useState('components')
  const [componentSearch, setComponentSearch] = useState('')
  const catalog = useMemo(() => {
    const query = componentSearch.trim().toLowerCase()
    if (!query) return nodeCatalog
    return nodeCatalog.map(section => ({
      ...section,
      items: section.items.filter(item =>
        [item.label, item.technology, section.group].some(value => value.toLowerCase().includes(query))),
    })).filter(section => section.items.length)
  }, [componentSearch])
  const [theme, setTheme] = useState(() => localStorage.getItem(THEME_KEY) || 'dark')
  const [animateEdges, setAnimateEdges] = useState(() => localStorage.getItem(EDGE_ANIMATION_KEY) !== 'off')
  const displayEdges = useMemo(() => edges.map(edge =>
    Boolean(edge.animated) === animateEdges ? edge : { ...edge, animated: animateEdges }
  ), [edges, animateEdges])

  const [members, setMembers] = useState([])
  const [activeMemberIds, setActiveMemberIds] = useState(new Set())
  const [memberEmail, setMemberEmail] = useState('')
  const [memberRole, setMemberRole] = useState('editor')
  const [memberLoading, setMemberLoading] = useState(false)
  const [membersLoading, setMembersLoading] = useState(false)
  const [removingMemberId, setRemovingMemberId] = useState(null)
  const [memberMenuUserId, setMemberMenuUserId] = useState(null)
  const [memberMenuPosition, setMemberMenuPosition] = useState(null)
  const [editingMemberRoleId, setEditingMemberRoleId] = useState(null)
  const [selectedMemberRole, setSelectedMemberRole] = useState('editor')
  const [updatingMemberRoleId, setUpdatingMemberRoleId] = useState(null)
  const [{ open: isChatOpen, unread: chatUnreadCount }, setChatVisibility] = useState({ open: false, unread: 0 })
  const [chatMessages, setChatMessages] = useState([])
  const [chatDraft, setChatDraft] = useState('')
  const [isChatLoading, setIsChatLoading] = useState(false)
  const [isChatSending, setIsChatSending] = useState(false)
  const [chatError, setChatError] = useState('')
  const [chatReloadKey, setChatReloadKey] = useState(0)
  const isViewer = boardRole === 'viewer'
  const isOwner = boardRole === 'owner'
  const editingMember = members.find(member => member.user_id === editingMemberRoleId)
  const visibleGenerationDiagnostics = boilerplate?.diagnostics?.filter(
    diagnostic => diagnostic.code !== 'ENTITY_CRUD_UNSUPPORTED_BACKEND'
  ) || []

  const socketRef = useRef(null)
  const documentRef = useRef(emptyDocument)
  const deletedBoardIdsRef = useRef(new Set())
  const boardListRequestRef = useRef(0)
  const boardLoadRef = useRef(0)
  const hydratedBoardRef = useRef(null)
  const dirtyRef = useRef(false)
  const syncRef = useRef(null)
  const [hasBoardConflict, setHasBoardConflict] = useState(false)
  const draftDialogRef = useRef(null)

  useLayoutEffect(() => {
    if (hasBoardConflict) draftDialogRef.current?.showModal()
  }, [hasBoardConflict, board?.id])
  const chatMessagesEndRef = useRef(null)
  const chatShouldAutoScrollRef = useRef(true)
  const canvasWrapRef = useRef(null)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem(THEME_KEY, theme)
  }, [theme])

  useEffect(() => {
    localStorage.setItem(EDGE_ANIMATION_KEY, animateEdges ? 'on' : 'off')
  }, [animateEdges])

  useEffect(() => {
    setChatVisibility({ open: false, unread: 0 })
    setChatMessages([])
    setChatDraft('')
    setChatError('')
    setChatReloadKey(0)
    chatShouldAutoScrollRef.current = true
  }, [board?.id])

  useEffect(() => {
    if (!isChatOpen || !chatShouldAutoScrollRef.current) return

    const container = chatMessagesEndRef.current?.parentElement
    if (!container) return

    container.scrollTop = container.scrollHeight
  }, [chatMessages, isChatOpen])

  useEffect(() => {
    if (!board || hydratedBoardRef.current !== board.id || !dirtyRef.current) return
    const sync = syncRef.current
    writeStoredDraft(board.id, {
      name, document: documentRef.current, revision: sync.revision, conflicted: sync.conflicted,
    })
  }, [board, name, nodes, edges, entities])

  const markBoardConflict = useCallback(() => {
    const sync = syncRef.current
    if (!sync) return
    sync.conflicted = true
    dirtyRef.current = true
    writeStoredDraft(sync.boardId, {
      name: sync.localName, document: documentRef.current, revision: sync.revision, conflicted: true,
    })
    setHasBoardConflict(true)
  }, [])

  const sendPendingEdit = useCallback(() => {
    const sync = syncRef.current
    const socket = socketRef.current
    if (!sync?.ready || sync.conflicted || sync.inFlight || sync.saveId ||
        !sync.queued || socket?.readyState !== WebSocket.OPEN) return
    const edits = boardEdits(sync.base, sync.queued)
    if (edits.length === 0) {
      sync.queued = null
      return
    }
    socket.send(JSON.stringify({ type: 'document:edit', edits }))
    sync.inFlight = sync.queued
    sync.queued = null
  }, [])

  const editDocument = useCallback((document, share = true) => {
    documentRef.current = document
    if (!share || !syncRef.current) return
    const sync = syncRef.current
    dirtyRef.current = true
    sync.queued = document
    writeStoredDraft(sync.boardId, {
      name: sync.localName, document, revision: sync.revision, conflicted: sync.conflicted,
    })
    sendPendingEdit()
  }, [sendPendingEdit])

  const logout = useCallback(() => {
    dirtyRef.current = false
    syncRef.current = null
    setHasBoardConflict(false)
    if (socketRef.current) {
      socketRef.current.close()
      socketRef.current = null
    }
    localStorage.removeItem(TOKEN_KEY)
    setAuthUser(null)
    setBoard(null)
    setBoardRole(null)
    setIsCreateBoardOpen(false)
    setBoards([])
    setMembers([])
    setActiveMemberIds(new Set())
    setChatVisibility({ open: false, unread: 0 })
    setChatMessages([])
    setChatError('')
    setNodes([])
    setEdges([])
    setEntities([])
    setBoilerplate(null)
    setBoilerplateCollapsed(false)
    hydratedBoardRef.current = null
    window.history.replaceState({}, '', window.location.pathname)
    notify('Signed out.')
  }, [setEdges, setNodes])

  const loadMembers = useCallback(async boardId => {
    if (!boardId) {
      setMembers([])
      setActiveMemberIds(new Set())
      return
    }

    setMembersLoading(true)
    try {
      const response = await fetch(`${API_URL}/boards/${boardId}/members`, { headers: authHeaders() })
      if (response.status === 401) {
        logout()
        return
      }
      if (!response.ok) throw await responseError(response, 'Could not load board members')
      setMembers(await response.json())
    } catch (error) {
      console.error('Could not load board members:', error)
      notify(errorMessage(error, 'Could not load board members.'), 'error')
    } finally {
      setMembersLoading(false)
    }
  }, [logout])

  useEffect(() => {
    const activeBoardId = board?.id
    if (!isChatOpen || !activeBoardId) return undefined

    const controller = new AbortController()
    setIsChatLoading(true)
    setChatError('')

    fetch(`${API_URL}/boards/${activeBoardId}/chat`, {
      headers: authHeaders(),
      signal: controller.signal,
    })
      .then(async response => {
        if (response.status === 401) {
          logout()
          return null
        }
        if (!response.ok) {
          throw await responseError(response, 'Could not load chat history.')
        }
        return response.json()
      })
      .then(messages => {
        if (messages) setChatMessages(current => mergeChatMessages(current, messages))
      })
      .catch(error => {
        if (error.name === 'AbortError') return
        console.error('Could not load board chat:', error)
        setChatError(errorMessage(error, 'Could not load chat history.'))
        notify(errorMessage(error, 'Could not load chat history.'), 'error')
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsChatLoading(false)
      })

    return () => controller.abort()
  }, [isChatOpen, board?.id, chatReloadKey, logout])

  const submitAuth = async (event) => {
    event.preventDefault()
    setAuthError('')

    const endpoint = authMode === 'login' ? '/auth/login' : '/auth/register'
    const payload = authMode === 'login'
      ? { email: authForm.email, password: authForm.password }
      : authForm

    try {
      const response = await fetch(`${API_URL}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })

      if (!response.ok) {
        if (authMode === 'login') {
          throw new UserError([401, 422].includes(response.status)
            ? 'Invalid email or password'
            : 'Could not sign in. Please try again.')
        }
        throw await responseError(response, 'Authentication failed')
      }

      if (authMode === 'register') {
        setAuthMode('login')
        setShowPassword(false)
        setAuthForm({ username: '', email: authForm.email, password: '' })
        notify('Account created successfully. Please sign in with your email and password.', 'success')
        return
      }

      const token = await response.json()
      localStorage.setItem(TOKEN_KEY, token.access_token)

      const userResponse = await fetch(`${API_URL}/auth/me`, {
        headers: { Authorization: `Bearer ${token.access_token}` },
      })
      if (!userResponse.ok) throw new UserError('Could not load your account')

      const user = await userResponse.json()
      setAuthUser(user)
      setShowPassword(false)
      setAuthForm({ username: '', email: '', password: '' })
      notify('Signed in.')
    } catch (error) {
      setAuthError(errorMessage(error, 'Authentication failed'))
    }
  }

  const addBoardMember = async () => {
    if (!board) return

    const email = memberEmail.trim()
    if (!email) {
      notify('Please enter the member email.', 'error')
      return
    }

    setMemberLoading(true)

    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/members`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ email, role: memberRole }),
      })

      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('Only the board owner can add members.')
      if (response.status === 400) {
        throw await responseError(response, 'User is already a member of this board.')
      }
      if (response.status === 404) throw new UserError('No user found with this email address.')
      if (response.status === 422) throw new UserError('Please enter a valid email address.')
      if (!response.ok) {
        throw await responseError(response, 'Could not add member.')
      }

      await loadMembers(board.id)
      notify('Member added successfully.', 'success')
      setMemberEmail('')
    } catch (error) {
      console.error('Failed to add board member:', error)
      notify(errorMessage(error, 'Could not add member.'), 'error')
    } finally {
      setMemberLoading(false)
    }
  }

  const removeBoardMember = async member => {
    if (!board || !isOwner || member.role === 'owner') return

    setMemberMenuUserId(null)
    setEditingMemberRoleId(null)
    setRemovingMemberId(member.user_id)
    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/members/${member.user_id}`, {
        method: 'DELETE',
        headers: authHeaders(),
      })
      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('Only the board owner can remove members.')
      if (!response.ok) {
        throw await responseError(response, 'Could not remove member.')
      }
      setMembers(current => current.filter(currentMember => currentMember.user_id !== member.user_id))
      setActiveMemberIds(current => {
        const next = new Set(current)
        next.delete(member.user_id)
        return next
      })
      notify(`${member.username} was removed.`, 'success')
    } catch (error) {
      console.error('Failed to remove board member:', error)
      notify(errorMessage(error, 'Could not remove member.'), 'error')
    } finally {
      setRemovingMemberId(null)
    }
  }

  const requestRemoveBoardMember = member => {
    if (!board || !isOwner || member.role === 'owner') return
    setAppDialog({
      title: 'Remove board member?',
      message: `${member.username} will lose access to this board and its chat.`,
      confirmLabel: 'Remove member',
      isDanger: true,
      onConfirm: () => removeBoardMember(member),
    })
  }

  const updateBoardMemberRole = async member => {
    if (!board || !isOwner || member.role === 'owner') return
    if (selectedMemberRole === member.role) {
      setMemberMenuUserId(null)
      setEditingMemberRoleId(null)
      return
    }

    setUpdatingMemberRoleId(member.user_id)
    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/members/${member.user_id}`, {
        method: 'PATCH',
        headers: authHeaders(true),
        body: JSON.stringify({ role: selectedMemberRole }),
      })
      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('Only the board owner can change member roles.')
      if (!response.ok) {
        throw await responseError(response, 'Could not change member role.')
      }

      setMembers(current => current.map(currentMember =>
        currentMember.user_id === member.user_id
          ? { ...currentMember, role: selectedMemberRole }
          : currentMember
      ))
      setMemberMenuUserId(null)
      setEditingMemberRoleId(null)
      notify(`${member.username}'s role changed to ${selectedMemberRole}.`, 'success')
    } catch (error) {
      console.error('Failed to update board member role:', error)
      notify(errorMessage(error, 'Could not change member role.'), 'error')
    } finally {
      setUpdatingMemberRoleId(null)
    }
  }

  const sendChatMessage = async event => {
    event.preventDefault()
    if (!board || !chatDraft.trim() || isChatSending) return

    setIsChatSending(true)
    setChatError('')
    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/chat`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ content: chatDraft.trim() }),
      })
      if (response.status === 401) {
        logout()
        return
      }
      if (!response.ok) {
        throw await responseError(response, 'Could not send message.')
      }

      const message = await response.json()
      setChatMessages(current => mergeChatMessages(current, [message]))
      setChatDraft('')
    } catch (error) {
      console.error('Could not send board chat message:', error)
      setChatError(errorMessage(error, 'Could not send message.'))
      notify(errorMessage(error, 'Could not send message.'), 'error')
    } finally {
      setIsChatSending(false)
    }
  }

  const onConnect = useCallback((connection) => {
    if (boardRole === 'viewer') return
    const document = documentRef.current
    const key = edgeKey(connection)
    if (!key || document.edges.some(edge => edgeKey(edge) === key)) return
    const edges = addEdge({ ...connection, animated: true }, document.edges)
    editDocument({ ...document, edges })
    setEdges(edges)
  }, [boardRole, editDocument, setEdges])

  const handleNodesChange = useCallback((changes) => {
    // Viewers still need React Flow's local measurements to render nodes.
    const allowedChanges = boardRole === 'viewer'
      ? changes.filter(change => change.type === 'dimensions')
      : changes
    if (!allowedChanges.length) return
    const document = documentRef.current
    const nodes = applyNodeChanges(allowedChanges, document.nodes)
    const removed = new Set(allowedChanges.filter(change => change.type === 'remove').map(change => change.id))
    const edges = removed.size
      ? document.edges.filter(edge => !removed.has(edge.source) && !removed.has(edge.target))
      : document.edges
    editDocument({ ...document, nodes, edges }, allowedChanges.some(change => change.type !== 'select' && change.type !== 'dimensions'))
    if (edges !== document.edges) setEdges(edges)
    setNodes(nodes)
  }, [boardRole, editDocument, setEdges, setNodes])

  const handleEdgesChange = useCallback((changes) => {
    if (boardRole === 'viewer') return
    const document = documentRef.current
    const edges = applyEdgeChanges(changes, document.edges)
    editDocument({ ...document, edges }, changes.some(change => change.type !== 'select'))
    setEdges(edges)
  }, [boardRole, editDocument, setEdges])

  const loadBoards = useCallback(async () => {
    const requestId = ++boardListRequestRef.current

    try {
      const response = await fetch(`${API_URL}/boards`, { headers: authHeaders() })
      if (response.status === 401) {
        logout()
        return
      }
      if (!response.ok) throw await responseError(response, 'Could not load boards')

      const loadedBoards = await response.json()
      if (requestId !== boardListRequestRef.current) return

      const filteredBoards = loadedBoards.filter(
        savedBoard => !deletedBoardIdsRef.current.has(savedBoard.id)
      )

      setBoards(filteredBoards)
    } catch (error) {
      console.error('Could not load boards:', error)
      if (requestId === boardListRequestRef.current) {
        notify('Could not load your saved boards.', 'error')
      }
    }
  }, [logout])

  const openCreateBoard = () => {
    setCreateBoardName('')
    setIsCreateBoardOpen(true)
  }

  const createBoard = async boardName => {
    const freshBoardName = boardName.trim()
    if (!freshBoardName) {
      notify('Please enter a board name.', 'error')
      return
    }

    setIsCreatingBoard(true)
    try {
      dirtyRef.current = false
      const response = await fetch(`${API_URL}/boards`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ name: freshBoardName, document: emptyDocument }),
      })

      if (response.status === 401) {
        logout()
        return
      }
      if (!response.ok) throw await responseError(response, 'Could not create board')

      const created = await response.json()
      deletedBoardIdsRef.current.delete(created.id)
      clearStoredDraft(created.id)

      setBoard(created)
      setBoardRole(created.member_role)
      setBoards(current => [created, ...current.filter(item => item.id !== created.id)])
      setNodes([])
      setEdges([])
      setEntities([])
      documentRef.current = emptyDocument
      dirtyRef.current = false
      syncRef.current = { boardId: created.id, revision: created.revision, base: emptyDocument, name: created.name, localName: created.name }
      setHasBoardConflict(false)
      setName(freshBoardName)
      setBoilerplate(null)
      setBoilerplateCollapsed(false)
      hydratedBoardRef.current = created.id
      window.history.replaceState({}, '', `?board=${created.id}`)
      setIsCreateBoardOpen(false)
      notify('Board created.', 'success')
    } catch (error) {
      console.error('Could not create board:', error)
      notify(errorMessage(error, 'Could not create a new board.'), 'error')
    } finally {
      setIsCreatingBoard(false)
    }
  }

  const openBoard = useCallback(async (boardId, discardDraft = false) => {
    if (!boardId) return

    const loadId = ++boardLoadRef.current

    try {
      const response = await fetch(`${API_URL}/boards/${boardId}`, { headers: authHeaders() })

      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403 || response.status === 404) {
        if (loadId === boardLoadRef.current) {
          hydratedBoardRef.current = null
          window.history.replaceState({}, '', window.location.pathname)
          notify('Create a board to start collaborating.')
        }
        return
      }
      if (!response.ok) throw await responseError(response, 'Could not load board')

      const loadedBoard = await response.json()
      if (loadId !== boardLoadRef.current) return

      if (discardDraft) clearStoredDraft(boardId)
      const draft = loadedBoard.member_role === 'viewer' ? null : readStoredDraft(boardId)
      const latestDocument = normalizeDocument(loadedBoard.live_document ?? loadedBoard.document)
      const initialDocument = draft?.document || latestDocument
      const initialName = draft?.name ?? loadedBoard.name
      const conflicted = Boolean(draft && (draft.conflicted || draft.revision !== loadedBoard.revision))

      dirtyRef.current = Boolean(draft)
      syncRef.current = {
        boardId, revision: draft ? draft.revision : loadedBoard.revision, base: latestDocument,
        name: loadedBoard.name, localName: initialName, conflicted,
        queued: draft && !conflicted && JSON.stringify(initialDocument) !== JSON.stringify(latestDocument) ? initialDocument : null,
      }
      setHasBoardConflict(conflicted)
      setBoard(loadedBoard)
      setBoardRole(loadedBoard.member_role)
      setBoilerplate(null)
      setName(initialName)
      setNodes(initialDocument.nodes)
      setEdges(initialDocument.edges)
      setEntities(initialDocument.entities)
      documentRef.current = initialDocument
      hydratedBoardRef.current = boardId
      window.history.replaceState({}, '', `?board=${loadedBoard.id}`)
      if (!conflicted) notify('Board loaded')
    } catch (error) {
      console.error('Could not open board:', error)
      notify(errorMessage(error, 'Could not load board.'), 'error')
    }
  }, [logout, setEdges, setNodes])

  const saveBoard = async () => {
    const sync = syncRef.current
    if (!board || !sync || sync.conflicted || sync.saveId || isViewer) return
    if (sync.inFlight) {
      notify('Waiting for the latest live edit. Try saving again in a moment.')
      return
    }

    const document = documentRef.current
    const savedName = sync.localName
    sync.saveId = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte =>
      byte.toString(16).padStart(2, '0')
    ).join('')
    try {
      const boardId = board.id
      const response = await fetch(`${API_URL}/boards/${boardId}`, {
        method: 'PATCH',
        headers: authHeaders(true),
        body: JSON.stringify({ name: savedName, document, revision: sync.revision, save_id: sync.saveId }),
      })

      if (syncRef.current !== sync) return
      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 409) {
        markBoardConflict()
        return
      }
      if (response.status === 403) throw new UserError('You do not have permission to save this board')
      if (!response.ok) throw await responseError(response, 'Could not save board')

      const updatedBoard = await response.json()
      if (syncRef.current !== sync) return
      setBoards(current => current.map(currentBoard =>
        currentBoard.id === updatedBoard.id ? updatedBoard : currentBoard
      ))
      if (!sync.conflicted && sync.revision <= updatedBoard.revision) {
        sync.revision = updatedBoard.revision
        sync.base = normalizeDocument(updatedBoard.document)
        sync.name = updatedBoard.name
        if (sync.queued === document) sync.queued = null
        dirtyRef.current = Boolean(sync.queued || sync.localName !== savedName)
        if (dirtyRef.current) {
          writeStoredDraft(boardId, {
            name: sync.localName, document: documentRef.current, revision: sync.revision,
          })
        } else {
          clearStoredDraft(boardId)
        }
        notify(dirtyRef.current ? 'Saved. You have newer edits.' : 'Saved', 'success')
      }
    } catch (error) {
      console.error('Could not save board:', error)
      if (syncRef.current === sync) notify(errorMessage(error, 'Could not save board.'), 'error')
    } finally {
      sync.saveId = null
      if (syncRef.current === sync) sendPendingEdit()
    }
  }

  const handleBoardSelection = async nextBoardId => {
    if (!nextBoardId || nextBoardId === board?.id) return

    await openBoard(nextBoardId)
  }

  const deleteBoard = async () => {
    if (!board) return

    try {
      const boardId = board.id
      boardListRequestRef.current += 1

      const response = await fetch(`${API_URL}/boards/${boardId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      })

      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('Only the board owner can delete this board')
      if (!response.ok) throw await responseError(response, 'Could not delete board')

      deletedBoardIdsRef.current.add(boardId)
      clearStoredDraft(boardId)
      setBoards(current => current.filter(savedBoard => savedBoard.id !== boardId))

      dirtyRef.current = false
      syncRef.current = null
      setHasBoardConflict(false)
      boardLoadRef.current += 1
      hydratedBoardRef.current = null

      if (socketRef.current) {
        socketRef.current.close()
        socketRef.current = null
      }

      setBoard(null)
      setBoardRole(null)
      setBoilerplate(null)
      setName('')
      setNodes([])
      setEdges([])
      setEntities([])
      documentRef.current = emptyDocument
      window.history.replaceState({}, '', window.location.pathname)
      notify('Board deleted.', 'success')
    } catch (error) {
      console.error('Could not delete board:', error)
      notify(errorMessage(error, 'Could not delete board.'), 'error')
    }
  }

  const requestDeleteBoard = () => {
    if (!board) return
    setAppDialog({
      title: 'Delete this board?',
      message: `"${board.name}" and its architecture will be permanently deleted. This action cannot be undone.`,
      confirmLabel: 'Delete board',
      isDanger: true,
      onConfirm: deleteBoard,
    })
  }

  const createBoilerplate = async () => {
    if (!board || documentRef.current.nodes.length === 0) {
      notify('Add at least one component before generating code.', 'error')
      return
    }

    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/boilerplate`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ name, document: documentRef.current }),
      })

      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('You do not have permission to generate boilerplate')
      if (!response.ok) {
        throw await responseError(response, 'Could not generate code. Please try again.')
      }

      setBoilerplate(await response.json())
      notify('Code generated.', 'success')
    } catch (error) {
      console.error('Boilerplate generation failed:', error)
      notify(errorMessage(error, 'Could not generate code.'), 'error')
    }
  }

  const downloadBoilerplate = async () => {
    if (!board) return

    try {
      const response = await fetch(`${API_URL}/boards/${board.id}/boilerplate/download`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ name, document: documentRef.current }),
      })

      if (response.status === 401) {
        logout()
        return
      }
      if (response.status === 403) throw new UserError('You do not have permission to download boilerplate')
      if (!response.ok) throw await responseError(response, 'Could not download code. Please try again.')

      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `${name.trim() || board.name}-boilerplate.zip`
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      console.error('Boilerplate download failed:', error)
      notify(errorMessage(error, 'Could not download code.'), 'error')
    }
  }

  const addNode = (item, position) => {
    if (isViewer) return
    const current = documentRef.current.nodes
    let nextPosition = position
    if (!nextPosition && canvasWrapRef.current) {
      const rect = canvasWrapRef.current.getBoundingClientRect()
      nextPosition = screenToFlowPosition({
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
      })
    }

    if (!nextPosition) {
      nextPosition = { x: 120 + (current.length % 3) * 220, y: 100 + Math.floor(current.length / 3) * 140 }
    }

    const occupied = current.some(node => {
      const nodePosition = node.positionAbsolute ?? node.position
      return Math.abs(nodePosition.x - nextPosition.x) < 180 && Math.abs(nodePosition.y - nextPosition.y) < 140
    })
    if (occupied) {
      const offsets = [[220, 0], [-220, 0], [0, 140], [0, -140], [220, 140], [-220, 140], [220, -140], [-220, -140]]
      const openOffset = offsets.find(([x, y]) => !current.some(node => {
        const nodePosition = node.positionAbsolute ?? node.position
        return Math.abs(nodePosition.x - (nextPosition.x + x)) < 180 && Math.abs(nodePosition.y - (nextPosition.y + y)) < 140
      }))
      if (openOffset) nextPosition = { x: nextPosition.x + openOffset[0], y: nextPosition.y + openOffset[1] }
    }

    const next = makeNode(item, current.length)
    next.position = nextPosition
    const updated = [...current, next]
    editDocument({ ...documentRef.current, nodes: updated })
    setNodes(updated)
  }

  useEffect(() => {
    const token = getAccessToken()
    if (!token) {
      setAuthReady(true)
      return
    }

    fetch(`${API_URL}/auth/me`, { headers: authHeaders() })
      .then(response => {
        if (!response.ok) throw new UserError('Session expired')
        return response.json()
      })
      .then(setAuthUser)
      .catch(() => localStorage.removeItem(TOKEN_KEY))
      .finally(() => setAuthReady(true))
  }, [])

  useEffect(() => {
    if (!board || !authReady || !authUser) return undefined

    const boardId = board.id
    const sync = syncRef.current
    const token = getAccessToken()

    if (!token) {
      notify('Authentication required for live collaboration.')
      return undefined
    }

    const socketUrl = `${WS_URL}/ws/boards/${boardId}?token=${encodeURIComponent(token)}`
    const socket = new WebSocket(socketUrl)
    socketRef.current = socket

    socket.onopen = () => {
      console.log(`WebSocket connected for board ${boardId}`)
    }

    socket.onmessage = event => {
      if (socketRef.current !== socket || syncRef.current !== sync) return
      try {
        const message = JSON.parse(event.data)

        if (message.type === 'presence:snapshot') {
          setActiveMemberIds(new Set(message.users.map(activeUser => activeUser.user_id)))
          return
        }

        if (message.type === 'presence') {
          setActiveMemberIds(current => {
            const next = new Set(current)
            if (message.event === 'joined') next.add(message.user_id)
            if (message.event === 'left') next.delete(message.user_id)
            return next
          })
          return
        }

        if (message.type === 'members:changed') {
          loadMembers(boardId)
          return
        }

        if (message.type === 'chat:message' && message.message) {
          const nextMessage = message.message
          const isOwnMessage = nextMessage.user_id === authUser.id
          setChatMessages(current => mergeChatMessages(current, [nextMessage]))
          if (!isOwnMessage) {
            setChatVisibility(current => current.open
              ? current
              : { ...current, unread: current.unread + 1 })
          }
          return
        }

        if (message.type === 'member:role_changed' && message.user_id === authUser.id) {
          setBoardRole(message.role)
          if (message.role === 'viewer') {
            setDataModelSession(null)
            openBoard(boardId)
          }
          return
        }

        if (message.type === 'document:conflict') {
          markBoardConflict()
          return
        }

        const acknowledged = message.type === 'document:ack'
        if (acknowledged && (!sync.inFlight || sync.conflicted)) return

        if (acknowledged || ['document:load', 'document:update', 'document:saved'].includes(message.type)) {
          if (message.type === 'document:load') sync.ready = true
          if (sync.conflicted || (message.save_id && message.save_id === sync.saveId)) return
          if (!acknowledged && message.revision <= sync.revision) {
            sendPendingEdit()
            return
          }

          if (!acknowledged && sync.inFlight) {
            if (!sync.remote || sync.remote.revision < message.revision) sync.remote = message
            return
          }

          const localBase = acknowledged ? sync.inFlight : sync.base
          const snapshot = acknowledged && sync.remote?.revision > message.revision ? sync.remote : message
          sync.inFlight = null
          sync.remote = null
          const nameChanged = typeof snapshot.name === 'string' && sync.name !== snapshot.name
          const document = normalizeDocument(snapshot.document)
          const pending = sync.queued ? boardEdits(localBase, sync.queued) : []
          const merged = rebaseBoardEdits(pending, document)

          if (!merged || (nameChanged && sync.localName !== sync.name)) {
            markBoardConflict()
            return
          }
          sync.base = document
          sync.revision = snapshot.revision
          sync.queued = pending.length ? merged : null
          if (nameChanged) {
            sync.name = snapshot.name
            sync.localName = snapshot.name
            setName(snapshot.name)
          }
          if (boardEdits(documentRef.current, merged).length) {
            const nodes = reconcileCanvasNodes(documentRef.current.nodes, merged.nodes)
            setNodes(nodes)
            setEdges(merged.edges)
            setEntities(merged.entities)
            documentRef.current = { ...merged, nodes }
          } else {
            const { nodes, edges, entities } = documentRef.current
            documentRef.current = { ...merged, nodes, edges, entities }
          }
          if (dirtyRef.current) {
            writeStoredDraft(boardId, {
              name: sync.localName, document: documentRef.current, revision: sync.revision,
            })
          }
          sendPendingEdit()
          return
        }

        if (message.type === 'error') {
          if (sync.inFlight) markBoardConflict()
          else notify(apiMessage(message.message, 'Could not sync this edit. Check your board and try again.'), 'error')
        }
      } catch (error) {
        console.error('Invalid WebSocket message:', error)
      }
    }

    socket.onerror = () => {
      notify('Live connection unavailable. You can still save your changes.', 'error')
    }

    socket.onclose = event => {
      console.log(`WebSocket disconnected for board ${boardId}`, event.code)
      if (socketRef.current !== socket) return
      sync.ready = false
      if (sync.inFlight) {
        sync.queued ??= sync.inFlight
        sync.inFlight = null
      }
      if (event.code === 1008) {
        dirtyRef.current = false
        hydratedBoardRef.current = null
        setBoard(null)
        setBoardRole(null)
        setMembers([])
        setActiveMemberIds(new Set())
        setNodes([])
        setEdges([])
        setEntities([])
        documentRef.current = emptyDocument
        syncRef.current = null
        setHasBoardConflict(false)
        setBoards(current => current.filter(item => item.id !== boardId))
        window.history.replaceState({}, '', window.location.pathname)
        notify('You do not have access to this board.', 'error')
      } else if (!sync.conflicted) notify('Live connection unavailable. You can still save your changes.', 'error')
      if (socketRef.current === socket) socketRef.current = null
    }

    return () => {
      if (socketRef.current === socket) socketRef.current = null
      socket.close()
    }
  }, [authReady, authUser, board, loadMembers, markBoardConflict, sendPendingEdit, setEdges, setNodes])

  useEffect(() => {
    if (!authReady || !authUser) return

    const boardId = new URLSearchParams(window.location.search).get('board')
    if (!boardId || hydratedBoardRef.current === boardId) return

    openBoard(boardId)
  }, [authReady, authUser, openBoard])

  useEffect(() => {
    if (!authReady || !authUser) return
    loadBoards()
  }, [authReady, authUser, loadBoards])

  useEffect(() => {
    setActiveMemberIds(new Set())
    if (!board) {
      setMembers([])
      return
    }
    loadMembers(board.id)
  }, [board?.id, loadMembers])

  if (!authReady) {
    return (
      <main className="auth-page">
        <div className="auth-card loading-card">
          <div className="product-name"><FiLayers aria-hidden="true" />ArchBoard</div>
          <p>Loading your workspace...</p>
        </div>
      </main>
    )
  }

  if (!authUser) {
    return (
      <main className="auth-page">
        {toast}
        <section className="auth-card">
          <div className="product-name"><FiLayers aria-hidden="true" />ArchBoard</div>
          <h1>{authMode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
          <p className="auth-lead">{authMode === 'login' ? 'Sign in to your architecture workspace.' : 'Design systems and collaborate with your team.'}</p>

          <div className="auth-tabs">
            <button type="button" className={authMode === 'login' ? 'active' : ''} onClick={() => { setAuthMode('login'); setAuthError(''); setShowPassword(false) }}>Sign in</button>
            <button type="button" className={authMode === 'register' ? 'active' : ''} onClick={() => { setAuthMode('register'); setAuthError(''); setShowPassword(false) }}>Sign up</button>
          </div>


          <form onSubmit={submitAuth} onChange={() => setAuthError('')}>
            {authMode === 'register' && (
              <label>
                Username
                <input
                  value={authForm.username}
                  onChange={event => { setAuthForm({ ...authForm, username: event.target.value }) }}
                  placeholder="Enter a username"
                  minLength="1"
                  maxLength="160"
                  required
                />
              </label>
            )}

            <label>
              Email
              <input
                type="email"
                value={authForm.email}
                onChange={event => { setAuthForm({ ...authForm, email: event.target.value }) }}
                placeholder="Enter your email"
                maxLength="320"
                required
              />
            </label>

            <div className="auth-password">
              <label htmlFor="auth-password">Password</label>
              <div className="auth-password-input">
                <input
                  id="auth-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={authMode === 'login' ? 'current-password' : 'new-password'}
                  value={authForm.password}
                  onChange={event => {
                    const password = event.target.value
                    setAuthForm(current => ({ ...current, password }))
                    if (!password) setShowPassword(false)
                  }}
                  placeholder="Enter your password"
                  minLength={authMode === 'register' ? 8 : undefined}
                  maxLength="128"
                  required
                />
                {authForm.password && (
                  <button
                    type="button"
                    onClick={() => setShowPassword(visible => !visible)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    title={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <FiEyeOff aria-hidden="true" /> : <FiEye aria-hidden="true" />}
                  </button>
                )}
              </div>
            </div>

            
            {authError && <div className="auth-error" role="alert">{authError}</div>}
            <button className="primary auth-submit" type="submit">
              {authMode === 'login' ? 'Sign in' : 'Create account'}
            </button>
          </form>

        </section>
      </main>
    )
  }

  const sidebarVisible = Boolean(board) && sidebarOpen

  return (
    <main className={sidebarVisible ? 'app-shell' : 'app-shell sidebar-collapsed'}>
      {!hasBoardConflict && toast}
      <header className="topbar">
        <div className="topbar-left">
          <div className="topbar-brand">
            {board && (
              <button
                className="theme-toggle sidebar-toggle"
                type="button"
                aria-controls="workspace-sidebar"
                aria-expanded={sidebarOpen}
                aria-label={sidebarOpen ? 'Hide sidebar' : 'Show sidebar'}
                title={sidebarOpen ? 'Hide sidebar' : 'Show sidebar'}
                onClick={() => {
                  setMemberMenuUserId(null)
                  setSidebarOpen(open => !open)
                }}
              >
                <FiSidebar aria-hidden="true" />
              </button>
            )}
            <div className="product-name"><FiLayers aria-hidden="true" />ArchBoard</div>

          </div>
          {board && (
            <div className="board-title">
              <span className="eyebrow">Board name</span>
              <input
                value={name}
                readOnly={isViewer}
                onChange={event => {
                  const sync = syncRef.current
                  if (!sync) return
                  sync.localName = event.target.value
                  dirtyRef.current = true
                  setName(sync.localName)
                }}
                aria-label="Board name"
              />
            </div>
          )}

          <div className="topbar-board-actions">
            <button className="secondary" type="button" onClick={openCreateBoard} title="New board" aria-label="New board">
              <FiPlus aria-hidden="true" />
              <span>New board</span>
            </button>
            <select
              className="board-picker"
              value={board?.id || ''}
              onChange={event => handleBoardSelection(event.target.value)}
              aria-label="Select a board"
            >
              <option value="" disabled>Select a board</option>
              {boards.map(savedBoard => (
                <option key={savedBoard.id} value={savedBoard.id}>{savedBoard.name}</option>
              ))}
            </select>

            {board && isOwner && <button className="secondary board-delete" title="Delete board" aria-label="Delete board" onClick={requestDeleteBoard}><FiTrash2 aria-hidden="true" /></button>}
            {board && !isViewer && <button className="secondary" title="Data model" aria-label="Data model" onClick={() => setDataModelSession({
              boardId: board.id, document: documentRef.current,
            })}><FiDatabase aria-hidden="true" /><span>Data model</span></button>}
            {board && !isViewer && <button className="secondary generate-button" title="Generate code" aria-label="Generate code" onClick={createBoilerplate}><FiCode aria-hidden="true" /><span>Generate code</span></button>}
            {board && isViewer && <button className="secondary generate-button" title="Download code" aria-label="Download code" onClick={downloadBoilerplate}><FiDownload aria-hidden="true" /><span>Download code</span></button>}
            {board && !isViewer && !hasBoardConflict && (
              <button className="primary" onClick={saveBoard} title="Save changes" aria-label="Save changes"><FiSave aria-hidden="true" /><span>Save changes</span></button>
            )}
          </div>
        </div>

        <div className="topbar-account-actions">
          <details
            className="profile-menu"
            onBlur={event => {
              if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
            }}
            onKeyDown={event => {
              if (event.key === 'Escape') event.currentTarget.open = false
            }}
          >
            <summary className="profile-trigger" aria-label="Open profile menu">
              <span className="avatar">{authUser.username.slice(0, 1).toUpperCase()}</span>
            </summary>
            <div className="profile-dropdown">
              <div className="profile-dropdown-heading">
                <span className="avatar profile-avatar" aria-hidden="true">
                  {authUser.username.slice(0, 1).toUpperCase()}
                </span>
                <div>
                  <strong>{authUser.username}</strong>
                  <span>{authUser.email}</span>
                </div>
              </div>
              <label className="profile-preference">
                <FiMoon aria-hidden="true" />
                <span>Dark mode</span>
                <input
                  role="switch"
                  type="checkbox"
                  checked={theme === 'dark'}
                  onChange={event => setTheme(event.target.checked ? 'dark' : 'light')}
                />
              </label>
              <label className="profile-preference">
                <FiActivity aria-hidden="true" />
                <span>Edge animation</span>
                <input
                  role="switch"
                  type="checkbox"
                  checked={animateEdges}
                  onChange={event => setAnimateEdges(event.target.checked)}
                />
              </label>
              <button className="profile-signout" type="button" onClick={logout}>
                <FiLogOut aria-hidden="true" />
                <span>Sign out</span>
              </button>
            </div>
          </details>
        </div>
      </header>

      <aside
        className="sidebar"
        id="workspace-sidebar"
        hidden={!sidebarVisible}
        onScroll={() => setMemberMenuUserId(null)}
      >
        <div className="library-tabs" role="group" aria-label="Sidebar view">
          <button type="button" aria-pressed={sidebarPanel === 'components'} onClick={() => { setSidebarPanel('components'); setMemberMenuUserId(null) }}>
            <FiLayers aria-hidden="true" /> Components
          </button>
          <button type="button" aria-pressed={sidebarPanel === 'members'} onClick={() => setSidebarPanel('members')}>
            <FiUsers aria-hidden="true" /> Members
          </button>
        </div>
        {board && sidebarPanel === 'members' && (
          <section className="members-panel" aria-labelledby="members-heading">
            <div className="members-panel-heading">
              <h2 id="members-heading">Board members</h2>
            </div>
            <p className="members-summary">
              {members.length} {members.length === 1 ? 'Member' : 'Members'}
              {activeMemberIds.size > 0 && ` · ${activeMemberIds.size} Online`}
            </p>

            {members.length > 0 ? (
              <ul className="member-list">
                {members.map(member => {
                  const isActive = activeMemberIds.has(member.user_id)
                  return (
                    <li className="member-row" key={member.user_id}>
                      <span className="member-avatar" aria-hidden="true">{member.username.slice(0, 1).toUpperCase()}</span>
                      <div className="member-details">
                        <strong title={member.username}>{member.username}</strong>
                        <span className="member-role">{member.role}</span>
                        <span className="member-presence">
                          <i className={isActive ? 'presence-dot is-active' : 'presence-dot'} />
                          {isActive ? 'Online' : 'Offline'}
                        </span>
                      </div>
                      {isOwner && member.role !== 'owner' && (
                        <div className="member-actions">
                          <button
                            className="member-menu-trigger"
                            type="button"
                            onClick={event => {
                              if (memberMenuUserId === member.user_id) {
                                setMemberMenuUserId(null)
                                setMemberMenuPosition(null)
                                return
                              }
                              const bounds = event.currentTarget.getBoundingClientRect()
                              setMemberMenuPosition({
                                top: Math.min(bounds.bottom + 4, window.innerHeight - 88),
                                right: Math.max(8, window.innerWidth - bounds.right),
                              })
                              setMemberMenuUserId(member.user_id)
                            }}
                            disabled={removingMemberId === member.user_id || updatingMemberRoleId === member.user_id}
                            aria-label={`Actions for ${member.username}`}
                            aria-expanded={memberMenuUserId === member.user_id}
                            title={`Actions for ${member.username}`}
                          >
                            ···
                          </button>
                          {memberMenuUserId === member.user_id && (
                            <div
                              className="member-action-menu"
                              style={{ top: memberMenuPosition?.top, right: memberMenuPosition?.right }}
                            >
                              <button
                                className="member-action-option"
                                type="button"
                                onClick={() => {
                                  setSelectedMemberRole(member.role)
                                  setMemberMenuUserId(null)
                                  setMemberMenuPosition(null)
                                  setEditingMemberRoleId(member.user_id)
                                }}
                              >
                                Change role
                              </button>
                              <button
                                className="member-action-option is-danger"
                                type="button"
                                onClick={() => requestRemoveBoardMember(member)}
                                disabled={removingMemberId === member.user_id}
                              >
                                Remove
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="members-empty">{membersLoading ? 'Loading members...' : 'No members found.'}</p>
            )}

            {isOwner && (
              <form
                className="member-add-form"
                onSubmit={event => { event.preventDefault(); addBoardMember() }}
              >
                <label htmlFor="member-email">Add a member</label>
                <input
                  id="member-email"
                  type="email"
                  value={memberEmail}
                  onChange={event => { setMemberEmail(event.target.value) }}
                  placeholder="Member email"
                  disabled={memberLoading}
                  required
                />
                <select aria-label="New member role" value={memberRole} onChange={event => setMemberRole(event.target.value)} disabled={memberLoading}>
                  <option value="editor">Editor</option>
                  <option value="viewer">Viewer</option>
                </select>
                <button className="primary" type="submit" disabled={memberLoading || !memberEmail.trim()}>
                  {memberLoading ? 'Adding...' : 'Add member'}
                </button>
              </form>
            )}

          </section>
        )}

        {sidebarPanel === 'components' && (
          <div className="component-categories">
            <label className="component-search">
              <FiSearch aria-hidden="true" />
              <input type="search" aria-label="Search components" placeholder="Search components" value={componentSearch} onChange={event => setComponentSearch(event.target.value)} />
            </label>
            {!catalog.length && <p className="catalog-empty">No components found. Try a different name.</p>}
          {catalog.map(section => (
            <details className="component-category" key={section.group + Boolean(componentSearch.trim())} open>
              <summary>
                <span>{section.group}</span>
                <span className="component-category-chevron" aria-hidden="true" />
              </summary>
              <div className="component-category-items">
                {section.items.map(item => (
                  <button
                    className="node-button"
                    key={item.technology}
                    onClick={() => {
                      addNode(item)
                      if (window.matchMedia('(max-width: 760px)').matches) setSidebarOpen(false)
                    }}
                    onDragStart={event => {
                      event.dataTransfer.setData('application/archboard-component', JSON.stringify(item))
                      event.dataTransfer.effectAllowed = 'copy'
                    }}
                    draggable={Boolean(board) && !isViewer}
                    disabled={!board || isViewer}
                    title={isViewer ? 'Viewers cannot add components' : 'Click or drag onto the board'}
                  >
                    <span className="component-library-icon" aria-hidden="true">
                      <TechnologyIcon technology={item.technology} />
                    </span>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            </details>
          ))}
          </div>
        )}
      </aside>

      <section className="workspace">
        <div
          ref={canvasWrapRef}
          className="canvas-wrap"
          onDragOver={event => {
            if (event.dataTransfer.types.includes('application/archboard-component')) {
              event.preventDefault()
              event.dataTransfer.dropEffect = 'copy'
            }
          }}
          onDrop={event => {
            const itemData = event.dataTransfer.getData('application/archboard-component')
            if (!itemData || !board || isViewer) return
            event.preventDefault()
            try {
              const item = JSON.parse(itemData)
              if (!nodeCatalog.some(section => section.items.some(catalogItem =>
                catalogItem.technology === item.technology &&
                catalogItem.label === item.label &&
                catalogItem.kind === item.kind
              ))) return
              addNode(item, screenToFlowPosition({ x: event.clientX, y: event.clientY }))
            } catch (error) {
              console.error('Could not add dropped component:', error)
              notify('Could not add the dropped component.', 'error')
            }
          }}
        >
          <ReactFlow
            key={board?.id || 'empty-board'}
            proOptions={{ hideAttribution: true }}
            connectionMode={ConnectionMode.Loose}
            nodeTypes={nodeTypes}
            nodes={nodesWithConnectedHandles}
            edges={displayEdges}
            onNodesChange={handleNodesChange}
            onEdgesChange={handleEdgesChange}
            onConnect={onConnect}
            isValidConnection={(connection) => {
              if (connection.source === connection.target) return false
              const key = edgeKey(connection)
              return !edges.some(edge => edgeKey(edge) === key)
            }}
            nodesDraggable={!isViewer}
            nodesConnectable={!isViewer}
            elementsSelectable={!isViewer}
            fitView
          >
            <Background gap={24} size={1.5} />
            {board && <Controls showFitView showInteractive={false} />}
          </ReactFlow>

          {!board && (
            <div className="canvas-empty">
              <h1>Start with a new board</h1>
              <p>Create a board to begin mapping your system architecture.</p>
              <button className="primary empty-create-button" onClick={openCreateBoard}>
                <span className="empty-icon" aria-hidden="true">+</span>
                <span>Create a new board</span>
              </button>
            </div>
          )}
          {board && (
            <button
              className={`secondary chat-toggle ${isChatOpen ? 'is-active' : ''} ${chatUnreadCount > 0 ? 'has-unread' : ''}`}
              type="button"
              onClick={() => {
                chatShouldAutoScrollRef.current = true
                setChatVisibility(current => ({ open: !current.open, unread: 0 }))
              }}
              aria-label={`Board chat${chatUnreadCount > 0 ? `, ${chatUnreadCount} unread messages` : ''}`}
              aria-expanded={isChatOpen}
              aria-controls="board-chat-panel"
            >
              <FiMessageCircle className="chat-toggle-icon" aria-hidden="true" />
              {chatUnreadCount > 0 && (
                <span className="chat-unread-count" aria-label={`${chatUnreadCount} unread messages`}>
                  {chatUnreadCount > 99 ? '99+' : chatUnreadCount}
                </span>
              )}
            </button>
          )}
          {board && isChatOpen && (
            <section
              className="chat-panel"
              id="board-chat-panel"
              role="dialog"
              aria-label={`Board chat: ${board.name}`}
            >
              <header className="chat-header">
                <div className="conversation-title">
                  <h2>Board chat</h2>
                  <span>{activeMemberIds.size} online</span>
                </div>
                <button
                  className="chat-close"
                  type="button"
                  onClick={() => setChatVisibility({ open: false, unread: 0 })}
                  aria-label="Close board chat"
                >
                  <FiX aria-hidden="true" />
                </button>
              </header>

              <div
                className="chat-messages"
                role="log"
                aria-live="polite"
                aria-relevant="additions"
                onScroll={event => {
                  const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
                  chatShouldAutoScrollRef.current = scrollHeight - scrollTop - clientHeight < 48
                }}
              >
                {isChatLoading && chatMessages.length === 0 && (
                  <p className="chat-state">Loading conversation...</p>
                )}
                {chatError && (
                  <div className="chat-load-error">
                    <button type="button" onClick={() => setChatReloadKey(current => current + 1)}>
                      Retry
                    </button>
                  </div>
                )}
                {!isChatLoading && !chatError && chatMessages.length === 0 && (
                  <div className="chat-empty">
                    <span aria-hidden="true">✦</span>
                    <strong>Start the conversation</strong>
                    <p>Messages here are shared with everyone on this board.</p>
                  </div>
                )}
                {chatMessages.map((message, index) => {
                  const isOwnMessage = message.user_id === authUser.id
                  const showDateDivider = index === 0 ||
                    getChatDateKey(chatMessages[index - 1].created_at) !== getChatDateKey(message.created_at)
                  const dateLabel = formatChatDate(message.created_at)
                  return (
                    <div className="chat-message-group" key={message.id}>
                      {showDateDivider && (
                        <div className="chat-date-divider" role="separator" aria-label={dateLabel}>
                          <span>{dateLabel}</span>
                        </div>
                      )}
                      <article className={`chat-message ${isOwnMessage ? 'is-own-message' : ''}`}>
                        {!isOwnMessage && (
                          <span className="chat-message-avatar" aria-hidden="true">
                            {message.username.slice(0, 1).toUpperCase()}
                          </span>
                        )}
                        <div className="chat-message-content">
                          <div className="chat-message-meta">
                            <strong>{isOwnMessage ? 'You' : message.username}</strong>
                            <time dateTime={message.created_at}>
                              {new Date(message.created_at).toLocaleTimeString([], {
                                hour: 'numeric',
                                minute: '2-digit',
                              })}
                            </time>
                          </div>
                          <p>{message.content}</p>
                        </div>
                      </article>
                    </div>
                  )
                })}
                <div ref={chatMessagesEndRef} />
              </div>

              <form className="chat-composer" onSubmit={sendChatMessage}>
                <label className="visually-hidden" htmlFor="chat-message-input">Write a message</label>
                <textarea
                  id="chat-message-input"
                  value={chatDraft}
                  onChange={event => {
                    setChatDraft(event.target.value)
                    if (chatError) setChatError('')
                  }}
                  onKeyDown={event => {
                    if (event.key === 'Enter' && !event.shiftKey) {
                      event.preventDefault()
                      event.currentTarget.form.requestSubmit()
                    }
                  }}
                  placeholder="Write a message..."
                  maxLength={2000}
                  rows={1}
                  disabled={isChatSending}
                />
                <button
                  className="primary chat-send"
                  type="submit"
                  disabled={isChatSending || !chatDraft.trim()}
                  aria-label={isChatSending ? "Sending message" : "Send message"}
                  title="Send message"
                >
                  <FiSend size={19} aria-hidden="true" />
                </button>
              </form>
            </section>
          )}
        </div>

        {boilerplate && (
          <section className={`boilerplate-panel ${boilerplateCollapsed ? 'is-collapsed' : ''}`}>
            <div className="boilerplate-heading">
              <div className="boilerplate-summary">
                <span className="eyebrow">GENERATED PROJECT</span>
                <strong className="boilerplate-project-name">{boilerplate.project_name}</strong>
                <div className="boilerplate-technologies" aria-label="Selected technologies">
                  {boilerplate.technologies.length > 0
                    ? boilerplate.technologies.map(technology => (
                      <span className="technology-tag" key={technology}>{technology}</span>
                    ))
                    : <span className="technology-tag">No technologies selected</span>}
                </div>
              </div>

              <div className="boilerplate-actions">
                <button
                  className="panel-toggle"
                  onClick={() => setBoilerplateCollapsed(current => !current)}
                  aria-expanded={!boilerplateCollapsed}
                  aria-label={boilerplateCollapsed ? 'Expand generated project' : 'Hide generated files'}
                  title={boilerplateCollapsed ? 'Expand generated files' : 'Hide generated files'}
                >
                  {boilerplateCollapsed ? <FiChevronDown aria-hidden="true" /> : <FiChevronUp aria-hidden="true" />}
                  <span>{boilerplateCollapsed ? 'Show files' : 'Hide files'}</span>
                </button>

                <button className="primary boilerplate-download" onClick={downloadBoilerplate}>
                  <FiDownload aria-hidden="true" />
                  <span>Download project</span>
                </button>

                <button
                  className="boilerplate-dismiss"
                  type="button"
                  onClick={() => {
                    setBoilerplate(null)
                    setBoilerplateCollapsed(false)
                  }}
                  aria-label="Dismiss starter project"
                  title="Remove Generated Project"
                >
                  <FiX aria-hidden="true" />
                </button>
              </div>
            </div>

            {!boilerplateCollapsed && (
              <div className="boilerplate-files">
                {boilerplate.entities?.length > 0 && (
                  <section className="generated-data-model" aria-label="Generated data model">
                    <strong size="lg">Data model</strong>
                    <div className="generated-entity-list">
                      {boilerplate.entities.map(entity => (
                        <div className="generated-entity" key={entity.name}>
                          <strong>{entity.name}</strong>
                          <span>{entity.fields.map(field => `${field.name}: ${field.type}`).join(' · ') || 'ID only'}</span>
                          <small>{Object.entries(entity.operations || {}).filter(([, enabled]) => enabled).map(([operation]) => operation).join(', ') || 'No CRUD routes selected'}</small>
                        </div>
                      ))}
                    </div>
                  </section>
                )}
                {visibleGenerationDiagnostics.length > 0 && (
                  <ul className="generation-diagnostics" aria-label="Generation notes">
                    {visibleGenerationDiagnostics.map((diagnostic, index) => (
                      <li className={`diagnostic-${diagnostic.severity}`} key={`${diagnostic.code}-${index}`}>{diagnostic.message}</li>
                    ))}
                  </ul>
                )}
                <div className="boilerplate-files-heading">
                  <span>Project Structure Preview </span>
                  <span>{Object.keys(boilerplate.files).length} Files Generated </span>
                </div>
                <ul>
                  {Object.keys(boilerplate.files).map(file => (
                    <li className="boilerplate-file" key={file} title={file}>
                      <FiFile aria-hidden="true" />
                      <span>{file}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

      </section>

      {isCreateBoardOpen && (
        <div className="create-board-backdrop">
          <section
            className="create-board-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-board-title"
          >
            <h2 id="create-board-title">Create a new board</h2>
            <p>Choose a name for your architecture board.</p>
            <form onSubmit={event => { event.preventDefault(); createBoard(createBoardName) }}>
              <label htmlFor="create-board-name">Board name</label>
              <input
                id="create-board-name"
                autoFocus
                maxLength={160}
                value={createBoardName}
                onChange={event => { setCreateBoardName(event.target.value) }}
                placeholder="e.g. Customer platform"
                disabled={isCreatingBoard}
                required
              />
              <div className="create-board-actions">
                <button
                  className="secondary"
                  type="button"
                  onClick={() => setIsCreateBoardOpen(false)}
                  disabled={isCreatingBoard}
                >
                  Cancel
                </button>
                <button className="primary" type="submit" disabled={isCreatingBoard}>
                  {isCreatingBoard ? 'Creating...' : 'Create board'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {dataModelSession && dataModelSession.boardId === board?.id && (
        <DataModelDialog
          entities={dataModelSession.document.entities}
          onError={message => notify(message, 'error')}
          onClose={() => setDataModelSession(null)}
          onSave={nextEntities => {
            if (isViewer || !board) return 'You no longer have permission to edit this board.'
            const base = dataModelSession.document
            const edits = boardEdits(base, { ...base, entities: nextEntities })
            const nextDocument = rebaseBoardEdits(edits, documentRef.current)
            if (!nextDocument) return 'A teammate changed the same entity. Your draft is still here; copy your changes before reopening the data model.'
            editDocument(nextDocument)
            setEntities(nextDocument.entities)
            setDataModelSession(null)
            setBoilerplate(null)
            notify('Data model updated. Save changes to keep it.')
          }}
        />
      )}

      {editingMember && (
        <div
          className="member-modal-overlay"
          onMouseDown={event => {
            if (event.target === event.currentTarget && updatingMemberRoleId !== editingMember.user_id) {
              setEditingMemberRoleId(null)
            }
          }}
        >
          <section
            className="member-modal member-role-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="change-member-role-title"
          >
            <div className="member-modal-header">
              <div>
                <h2 id="change-member-role-title">Change member role</h2>
                <p>Choose what <strong>{editingMember.username}</strong> can do on this board.</p>
              </div>
              <button
                className="modal-close"
                type="button"
                onClick={() => setEditingMemberRoleId(null)}
                disabled={updatingMemberRoleId === editingMember.user_id}
                aria-label="Close"
              >
                <FiX aria-hidden="true" />
              </button>
            </div>
            <form
              className="member-form"
              onSubmit={event => {
                event.preventDefault()
                updateBoardMemberRole(editingMember)
              }}
            >
              <label htmlFor="change-member-role">
                Role
                <select
                  id="change-member-role"
                  value={selectedMemberRole}
                  onChange={event => setSelectedMemberRole(event.target.value)}
                  disabled={updatingMemberRoleId === editingMember.user_id}
                >
                  <option value="editor">Editor</option>
                  <option value="viewer">Viewer</option>
                </select>
              </label>
              <p className="role-help">{selectedMemberRole === 'editor' ? 'Editors can change the diagram and data model.' : 'Viewers can explore the board but cannot edit it.'}</p>
              <div className="member-modal-actions">
                <button
                  className="secondary"
                  type="button"
                  onClick={() => setEditingMemberRoleId(null)}
                  disabled={updatingMemberRoleId === editingMember.user_id}
                >
                  Cancel
                </button>
                <button className="primary" type="submit" disabled={updatingMemberRoleId === editingMember.user_id}>
                  {updatingMemberRoleId === editingMember.user_id ? 'Saving...' : 'Save role'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {board && hasBoardConflict && (
        <dialog ref={draftDialogRef} className="app-dialog draft-dialog" aria-labelledby="draft-title" aria-describedby="draft-message"
          onCancel={event => event.preventDefault()}>
          {toast}
          <h2 id="draft-title">Unsaved draft</h2>
          <p id="draft-message">This board changed elsewhere. Loading the latest version will discard your local draft.</p>
          <div className="app-dialog-actions">
            <button className="secondary" onClick={() => {
              const draft = { name, document: documentRef.current, revision: syncRef.current.revision }
              const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], { type: 'application/json' }))
              const link = document.createElement('a')
              link.href = url
              link.download = 'archboard-draft.json'
              link.click()
              setTimeout(() => URL.revokeObjectURL(url), 0)
            }}>Download draft</button>
            <button className="secondary" disabled={isViewer} onClick={downloadBoilerplate}>Generate code</button>
            <button className="danger-button" onClick={() => openBoard(board.id, true)}>Load latest</button>
          </div>
        </dialog>
      )}
      <AppDialog
        dialog={appDialog}
        onClose={() => setAppDialog(null)}
      />
    </main>
  )
}

export default function App() {
  return (
    <ReactFlowProvider>
      <AppContent />
    </ReactFlowProvider>
  )
}
