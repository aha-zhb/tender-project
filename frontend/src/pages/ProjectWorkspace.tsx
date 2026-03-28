import { ChangeEvent, MouseEvent as ReactMouseEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useProjectStore } from '@/stores/projectStore'
import { projectApi } from '@/lib/api'
import { useChatStore } from '@/stores/chatStore'
import { useAuthStore } from '@/stores/authStore'
import { bidApi, documentApi, materialApi } from '@/lib/api'
import {
  Check,
  Circle,
  ImagePlus,
  Loader,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Paperclip,
  Plus,
  Search,
  Send,
  Square,
  Upload,
  UserCircle2,
} from 'lucide-react'

type Step = 'upload' | 'parse' | 'materials' | 'generate' | 'edit'
type ArtifactTab = 'document' | 'analysis' | 'framework' | 'materials' | 'bid'
type WorkflowStageKey = 'document' | 'analysis' | 'framework' | 'materials' | 'bid'

interface BidChapter {
  id: string
  title?: string
  chapter?: string
  type?: string
  content?: string
  generation_status?: string
  skill_id?: string
  error_message?: string
  strategy_genes?: string[]
  strategy_capsules?: string[]
}

interface RalphLoopTrace {
  stage_name?: string
  iterations?: number
  max_iterations?: number
  completed?: boolean
  stopped_by?: string
  last_reason?: string
  attempts?: Array<{
    iteration?: number
    complete?: boolean
    reason?: string
    score?: number
    blocking_items?: string[]
    next_actions?: Array<{
      action_type?: string
      description?: string
      payload?: {
        check_id?: string
        recommended_assets?: {
          genes?: string[]
          capsules?: string[]
        }
      }
    }>
  }>
}

interface BidVersionContent {
  chapters?: BidChapter[]
  ralph_loop?: Record<string, RalphLoopTrace>
  evaluations?: Record<string, {
    summary?: {
      score?: number
      status?: string
      passed_checks?: number
      total_checks?: number
    }
    observations?: Record<string, any>
    checks?: Array<{ check_id?: string; passed?: boolean }>
  }>
  artifacts?: Record<string, {
    meta?: {
      source?: string
      fallback_used?: boolean
      fallback_reason?: string
    }
    pending_slots?: Array<{ slot_id?: string; chapter_title?: string }>
    format_violations?: Array<{ check_id?: string; detail?: string; chapter_uid?: string }>
    blocking_issues?: Array<{ issue?: string; count?: number }>
  }>
}

interface ProjectDocument {
  id: string
  name: string
  status: string
  created_at: string
  mime_type?: string
}

interface MaterialItem {
  id: string
  category: string
  name: string
  description?: string
  status: string
  material_type: string
  content?: string
}

interface AnalysisData {
  project_name?: string
  status?: string
  error_message?: string
  analysis_duration?: number
  key_requirements?: Array<{ category?: string; requirements?: string[] }>
  scoring_criteria?: Array<{ criterion?: string; weight?: number; items?: string[] }>
  bid_directory_framework?: Array<{ chapter?: string; type?: string; sections?: string[] }>
  format_templates?: Array<{ chapter?: string; title?: string; content?: string }>
  slot_list?: Array<{ chapter?: string; label?: string; type?: string; required?: boolean }>
  tender_chapter_content?: {
    parse_profile?: Record<string, any>
    framework_stage?: {
      meta?: { source?: string; fallback_used?: boolean; fallback_reason?: string }
      chapter_nodes?: Array<any>
      chapter_descriptions?: Array<any>
      framework_source?: Record<string, any>
    }
    slot_material_stage?: {
      meta?: { source?: string; fallback_used?: boolean; fallback_reason?: string }
      chapter_nodes?: Array<any>
      slot_list?: Array<any>
      template_records?: Array<any>
      slot_material_links?: Array<any>
      material_count?: number
      template_source?: string
      fragment_count?: number
    }
    workflow_trace?: {
      status?: string
      current_stage?: string | null
      events?: Array<{ event_type?: string; stage?: string | null; timestamp?: string }>
    }
    ralph_loop?: Record<string, RalphLoopTrace>
    parse_evaluation?: {
      summary?: { score?: number; passed_checks?: number; total_checks?: number }
      checks?: Array<{ check_id?: string; passed?: boolean }>
    }
    framework_evaluation?: {
      summary?: { score?: number; passed_checks?: number; total_checks?: number }
      checks?: Array<{ check_id?: string; passed?: boolean }>
    }
    slot_material_evaluation?: {
      summary?: { score?: number; passed_checks?: number; total_checks?: number }
      checks?: Array<{ check_id?: string; passed?: boolean }>
    }
    artifact_baseline?: Record<string, any>
  }
}

interface ComposerAttachment {
  id: string
  file: File
  kind: 'file' | 'image'
}

interface RecentAttachmentMessage {
  id: string
  text?: string
  attachments: Array<{ id: string; name: string; kind: 'file' | 'image' }>
  createdAt: string
}

interface PreviewSelection {
  type: 'document' | 'analysis' | 'framework' | 'material' | 'bid'
  title?: string
  subtitle?: string
  documentId?: string
  materialId?: string
  chapterId?: string
}

interface ChatCommandParseMeta {
  intent?: string
  mode?: string
  target_stage?: string | null
  chapter_ids?: string[]
  chapter_titles?: string[]
  chapter_ordinals?: number[]
  preserve_upstream?: boolean
  preserve_user_edits?: boolean
  reason?: string
  user_visible_summary?: string
  confidence?: number
}

interface ChatExecutionPlanMeta {
  executable?: boolean
  route?: string | null
  target_stage?: string | null
  chapter_ids?: string[]
  chapter_titles?: string[]
  summary?: string
  fallback_notice?: string | null
  blockers?: string[]
}

interface ChatExecutionResultMeta {
  [key: string]: any
}

function formatStageLabel(stage?: string | null) {
  const mapping: Record<string, string> = {
    parse_tender: '解析',
    build_framework: '投标书框架',
    build_slots_materials: '待补充材料',
    fill_slots: '内容生成',
    format_enforce: '格式检查',
    quality_check: '质量检查',
    export: '最终投标书',
  }
  return stage ? mapping[stage] || stage : '未指定'
}

function formatConfidence(value?: number) {
  if (typeof value !== 'number' || Number.isNaN(value)) return '未提供'
  return `${Math.round(value * 100)}%`
}

function collectFrameworkSubtree(nodes: any[], chapterId?: string) {
  if (!chapterId) return nodes
  const byParent = new Map<string, any[]>()
  nodes.forEach((node) => {
    const parentId = String(node?.parent_id || '')
    const bucket = byParent.get(parentId) || []
    bucket.push(node)
    byParent.set(parentId, bucket)
  })
  const selected = nodes.find((node) => String(node?.chapter_uid || node?.node_id || '') === chapterId)
  if (!selected) return nodes
  const result: any[] = []
  const queue = [selected]
  while (queue.length > 0) {
    const current = queue.shift()
    if (!current) continue
    result.push(current)
    const currentId = String(current?.chapter_uid || current?.node_id || '')
    const children = byParent.get(currentId) || []
    queue.push(...children)
  }
  return result
}

function renderCommandMetaCard(
  commandParse?: ChatCommandParseMeta,
  executionPlan?: ChatExecutionPlanMeta,
  executionResult?: ChatExecutionResultMeta,
  executionError?: string,
  onOpenStage?: (stage?: string | null) => void,
  onOpenChapter?: (stage?: string | null, chapterTitle?: string, chapterId?: string) => void,
) {
  const hasCard = commandParse || executionPlan || executionResult || executionError
  if (!hasCard) return null

  const commandChapters = [
    ...(commandParse?.chapter_titles || []),
    ...((commandParse?.chapter_ordinals || []).map((item) => `第${item}章`)),
  ]
  const planChapters = executionPlan?.chapter_titles || []

  return (
    <div className="mt-4 space-y-3 rounded-2xl border border-slate-200 bg-slate-50/90 p-4 text-sm text-slate-700 shadow-sm">
      {commandParse && (
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-3">
            <p className="font-medium text-slate-900">命令理解</p>
            <span className="rounded-full bg-blue-100 px-2.5 py-1 text-xs font-medium text-blue-700">
              置信度 {formatConfidence(commandParse.confidence)}
            </span>
          </div>
          <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
            <div>意图：{commandParse.intent || 'chat'}</div>
            <div>模式：{commandParse.mode || 'chat'}</div>
            <div>
              目标阶段：
              <button
                type="button"
                onClick={() => onOpenStage?.(commandParse.target_stage)}
                className="ml-1 text-blue-700 hover:text-blue-800"
              >
                {formatStageLabel(commandParse.target_stage)}
              </button>
            </div>
            <div>保留上游：{commandParse.preserve_upstream ? '是' : '否'}</div>
          </div>
          {!!commandParse.user_visible_summary && (
            <p className="rounded-xl bg-white px-3 py-2 text-sm text-slate-700">{commandParse.user_visible_summary}</p>
          )}
          {commandChapters.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {commandChapters.map((item, index) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => onOpenChapter?.(commandParse.target_stage, item, commandParse.chapter_ids?.[index])}
                  className="rounded-full bg-white px-3 py-1 text-xs text-slate-700 ring-1 ring-slate-200 transition hover:bg-blue-50 hover:text-blue-700 hover:ring-blue-200"
                >
                  {item}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {executionPlan && (
        <div className="space-y-2 border-t border-slate-200 pt-3">
          <p className="font-medium text-slate-900">执行计划</p>
          <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
            <div>可执行：{executionPlan.executable ? '是' : '否'}</div>
            <div>执行路由：{executionPlan.route || '未指定'}</div>
            <div>
              目标阶段：
              <button
                type="button"
                onClick={() => onOpenStage?.(executionPlan.target_stage)}
                className="ml-1 text-blue-700 hover:text-blue-800"
              >
                {formatStageLabel(executionPlan.target_stage)}
              </button>
            </div>
            <div>阻塞项：{executionPlan.blockers && executionPlan.blockers.length > 0 ? executionPlan.blockers.join('，') : '无'}</div>
          </div>
          {!!executionPlan.summary && (
            <p className="rounded-xl bg-white px-3 py-2 text-sm text-slate-700">{executionPlan.summary}</p>
          )}
          {!!executionPlan.fallback_notice && (
            <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-700 ring-1 ring-amber-200">{executionPlan.fallback_notice}</p>
          )}
          {planChapters.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {planChapters.map((item, index) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => onOpenChapter?.(executionPlan.target_stage, item, executionPlan.chapter_ids?.[index])}
                  className="rounded-full bg-white px-3 py-1 text-xs text-slate-700 ring-1 ring-slate-200 transition hover:bg-blue-50 hover:text-blue-700 hover:ring-blue-200"
                >
                  {item}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {(executionResult || executionError) && (
        <div className="space-y-2 border-t border-slate-200 pt-3">
          <p className="font-medium text-slate-900">执行结果</p>
          {executionError ? (
            <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 ring-1 ring-rose-200">{executionError}</p>
          ) : (
            <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
              {Object.entries(executionResult || {}).slice(0, 8).map(([key, value]) => (
                <div key={key} className="rounded-xl bg-white px-3 py-2 ring-1 ring-slate-200">
                  <span className="font-medium text-slate-800">{key}</span>
                  <span className="ml-2 break-all">
                    {Array.isArray(value)
                      ? value.join('，')
                      : typeof value === 'object' && value !== null
                      ? JSON.stringify(value)
                      : String(value)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

const STEP_ORDER: Step[] = ['upload', 'parse', 'materials', 'generate', 'edit']

function normalizeProjectStatus(status?: string): string {
  return (status || '').toLowerCase()
}

function inferStepFromData(params: {
  projectStatus?: string
  hasDocument: boolean
  hasAnalysis: boolean
  analysisStatus?: string
  documentStatus?: string
  hasBid: boolean
}): Step {
  const status = normalizeProjectStatus(params.projectStatus)
  const analysisStatus = normalizeProjectStatus(params.analysisStatus)
  const documentStatus = normalizeProjectStatus(params.documentStatus)
  if (params.hasBid || status === 'completed') return 'edit'
  if (status === 'generating') return 'generate'
  if (analysisStatus === 'completed' || status === 'analyzed') return 'materials'
  if (analysisStatus === 'processing' || documentStatus === 'processing') return 'parse'
  if (params.hasDocument || status === 'analyzing') return 'parse'
  return 'upload'
}

function maxStep(a: Step, b: Step): Step {
  return STEP_ORDER[Math.max(STEP_ORDER.indexOf(a), STEP_ORDER.indexOf(b))]
}

function mapStepToWorkflowStage(step: Step): WorkflowStageKey {
  switch (step) {
    case 'upload':
      return 'document'
    case 'parse':
      return 'analysis'
    case 'materials':
      return 'materials'
    case 'generate':
    case 'edit':
      return 'bid'
    default:
      return 'document'
  }
}

function mapPreviewToWorkflowStage(type: PreviewSelection['type']): WorkflowStageKey {
  switch (type) {
    case 'document':
      return 'document'
    case 'analysis':
      return 'analysis'
    case 'framework':
      return 'framework'
    case 'material':
      return 'materials'
    case 'bid':
      return 'bid'
    default:
      return 'document'
  }
}

function formatRelativeTime(value?: string) {
  if (!value) return '刚刚'
  const date = new Date(value)
  const diff = Date.now() - date.getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  return `${days} 天前`
}

function renderStageDebugCard(
  label: string,
  meta?: { source?: string; fallback_used?: boolean; fallback_reason?: string },
  evaluation?: {
    summary?: { score?: number; passed_checks?: number; total_checks?: number }
    checks?: Array<{ check_id?: string; passed?: boolean }>
  },
) {
  const failedChecks = (evaluation?.checks || []).filter((item) => item?.passed === false)
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
      <p className="font-medium text-slate-800">{label}</p>
      <div className="mt-2 grid gap-1 md:grid-cols-2">
        <p>来源：{meta?.source || 'unknown'}</p>
        <p>是否回退：{meta?.fallback_used ? '是' : '否'}</p>
        <p>得分：{evaluation?.summary?.score ?? '-'}</p>
        <p>通过检查：{evaluation?.summary?.passed_checks ?? '-'} / {evaluation?.summary?.total_checks ?? '-'}</p>
      </div>
      {meta?.fallback_reason && <p className="mt-2 text-amber-700">回退原因：{meta.fallback_reason}</p>}
      {failedChecks.length > 0 && (
        <p className="mt-2 text-amber-700">未通过项：{failedChecks.slice(0, 4).map((item) => item.check_id || 'unknown').join('、')}</p>
      )}
    </div>
  )
}

function normalizeHeadingTitle(value?: string | null) {
  return String(value || '')
    .replace(/[\s:：;；()（）.【】\[\]-]/g, '')
    .trim()
}

function stripRepeatedHeading(title: string, content?: string | null) {
  const raw = String(content || '').trim()
  if (!raw) return ''
  const titleNorm = normalizeHeadingTitle(title)
  const lines = raw.split('\n')
  while (lines.length > 0) {
    const current = lines[0]?.trim() || ''
    if (!current) {
      lines.shift()
      continue
    }
    if (normalizeHeadingTitle(current) === titleNorm) {
      lines.shift()
      continue
    }
    break
  }
  return lines.join('\n').trim()
}

function renderFrameworkDocument(
  nodes: any[],
  parentId: string | null = null,
  depth = 0,
): JSX.Element[] {
  return nodes
    .filter((item) => (item.parent_id || null) === parentId)
    .map((item, idx) => {
      const key = item.chapter_uid || item.node_id || `${parentId || 'root'}-${idx}`
      const title = item.title || item.chapter || `章节${idx + 1}`
      const children = renderFrameworkDocument(nodes, item.node_id || item.chapter_uid || null, depth + 1)
      const bodyText = stripRepeatedHeading(title, item.template_content)
      const hasBody = Boolean(item.template_html || item.template_image_uri || bodyText)
      const headingClass =
        depth === 0
          ? 'text-2xl font-semibold text-slate-900'
          : depth === 1
          ? 'text-xl font-semibold text-slate-900'
          : 'text-lg font-medium text-slate-900'

      return (
        <section key={key} className="space-y-3">
          <h3 className={headingClass}>{title}</h3>
          {item.template_image_uri && (
            <div className="overflow-auto rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
              <img src={item.template_image_uri} alt={title} className="max-w-full" />
            </div>
          )}
          {item.template_html ? (
            <div
              className="overflow-auto rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-700 shadow-sm"
              dangerouslySetInnerHTML={{ __html: item.template_html }}
            />
          ) : hasBody ? (
            <div className="whitespace-pre-wrap rounded-2xl border border-slate-200 bg-white p-4 text-sm leading-7 text-slate-700 shadow-sm">
              {bodyText}
            </div>
          ) : null}
          {children.length > 0 && <div className="space-y-6">{children}</div>}
        </section>
      )
    })
}

export default function ProjectWorkspace() {
  const { projectId } = useParams<{ projectId: string }>()
  const navigate = useNavigate()
  const {
    projects,
    currentProject,
    fetchProjects,
    createProject,
    isLoading,
    error,
  } = useProjectStore()
  const { user, logout } = useAuthStore()
  const {
    conversations,
    currentConversation,
    messages,
    isSending,
    sendingProjectId,
    fetchConversations,
    fetchMessages,
    sendMessage,
    cancelSending,
    setCurrentConversation,
  } = useChatStore()

  const [currentStep, setCurrentStep] = useState<Step>('upload')
  const [, setArtifactTab] = useState<ArtifactTab>('analysis')
  const [workflowMessage, setWorkflowMessage] = useState('')
  const [workflowError, setWorkflowError] = useState('')
  const [isWorking, setIsWorking] = useState(false)
  const [materialsExpanded, setMaterialsExpanded] = useState(true)
  const [selectedMaterialFocus, setSelectedMaterialFocus] = useState<{ materialId?: string; materialName?: string } | null>(null)
  const [previewSelection, setPreviewSelection] = useState<PreviewSelection>({ type: 'analysis' })

  const [documents, setDocuments] = useState<ProjectDocument[]>([])
  const [selectedDocumentContent, setSelectedDocumentContent] = useState<any>(null)
  const [analysisData, setAnalysisData] = useState<AnalysisData | null>(null)
  const [materials, setMaterials] = useState<MaterialItem[]>([])
  const [bidVersionId, setBidVersionId] = useState('')
  const [generatedChapters, setGeneratedChapters] = useState<BidChapter[]>([])
  const [, setBidContent] = useState<BidVersionContent | null>(null)

  const [autoGenerateTriggered, setAutoGenerateTriggered] = useState(false)
  const [leftCollapsed, setLeftCollapsed] = useState(false)
  const [rightCollapsed, setRightCollapsed] = useState(false)
  const [leftWidth, setLeftWidth] = useState(320)
  const [rightWidth, setRightWidth] = useState(460)
  const [taskQuery, setTaskQuery] = useState('')
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [newProjectName, setNewProjectName] = useState('')
  const [newProjectDesc, setNewProjectDesc] = useState('')
  const [composerText, setComposerText] = useState('')
  const [attachments, setAttachments] = useState<ComposerAttachment[]>([])
  const [recentAttachmentMessages, setRecentAttachmentMessages] = useState<RecentAttachmentMessage[]>([])
  const [pausedProjectId, setPausedProjectId] = useState<string | null>(null)

  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const imageInputRef = useRef<HTMLInputElement | null>(null)
  const resizeStateRef = useRef<{ side: 'left' | 'right'; startX: number; startWidth: number } | null>(null)
  const stageSectionRefs = useRef<Record<string, HTMLDivElement | null>>({})
  const messageStreamRef = useRef<HTMLDivElement | null>(null)
  const messageEndRef = useRef<HTMLDivElement | null>(null)
  const hydrateTokenRef = useRef(0)
  const taskAbortRef = useRef<AbortController | null>(null)
  const handledAsyncResultRef = useRef<string | null>(null)

  const stepStorageKey = projectId ? `project_step_${projectId}` : ''

  const filteredProjects = useMemo(() => {
    const query = taskQuery.trim().toLowerCase()
    const sortTime = (project: { created_at?: string; updated_at?: string }) => {
      const created = new Date(project.created_at || 0).getTime()
      const updated = new Date(project.updated_at || 0).getTime()
      return Number.isFinite(created) ? created : updated
    }
    const list = [...projects].sort((a, b) => sortTime(b) - sortTime(a) || new Date(b.updated_at || 0).getTime() - new Date(a.updated_at || 0).getTime())
    if (!query) return list
    return list.filter((item) => {
      const hay = `${item.name} ${item.tender_name || ''} ${item.status}`.toLowerCase()
      return hay.includes(query)
    })
  }, [projects, taskQuery])

  const projectConversations = useMemo(() => conversations.filter((item) => item.project_id === projectId), [conversations, projectId])
  const latestChatMessage = useMemo(() => messages[messages.length - 1] || null, [messages])
  const latestPendingAssistantMessage = useMemo(() => {
    if (!latestChatMessage || latestChatMessage.role !== 'assistant') return null
    return latestChatMessage.metadata_extra?.async_status === 'pending' ? latestChatMessage : null
  }, [latestChatMessage])

  const analysisArtifacts = analysisData?.tender_chapter_content || null
  const slotMaterialLinks = analysisArtifacts?.slot_material_stage?.slot_material_links || []
  const frameworkNodes =
    analysisArtifacts?.slot_material_stage?.chapter_nodes ||
    analysisArtifacts?.framework_stage?.chapter_nodes ||
    analysisData?.bid_directory_framework ||
    []
  const previewFrameworkNodes = useMemo(
    () => collectFrameworkSubtree(frameworkNodes as any[], previewSelection.type === 'framework' ? previewSelection.chapterId : undefined),
    [frameworkNodes, previewSelection.type, previewSelection.chapterId],
  )
  const previewBidChapters = useMemo(
    () =>
      previewSelection.type === 'bid' && previewSelection.chapterId
        ? generatedChapters.filter((chapter) => String(chapter.id || '') === previewSelection.chapterId)
        : generatedChapters,
    [generatedChapters, previewSelection.type, previewSelection.chapterId],
  )

  const persistStep = useCallback(
    (step: Step) => {
      if (!stepStorageKey) return
      localStorage.setItem(stepStorageKey, step)
    },
    [stepStorageKey],
  )

  const updateStep = useCallback(
    (step: Step) => {
      setCurrentStep(step)
      persistStep(step)
    },
    [persistStep],
  )

  const loadDocumentDetail = useCallback(
    async (docId: string) => {
      if (!projectId || !docId) return
      try {
        const res = await documentApi.get(projectId, docId)
        setSelectedDocumentContent(res.data?.parsed_content || res.data || null)
      } catch {
        setSelectedDocumentContent(null)
      }
    },
    [projectId],
  )

  const loadBidDetail = useCallback(
    async (bidId: string) => {
      if (!projectId || !bidId) return
      const detailResp = await bidApi.get(projectId, bidId)
      const content = (detailResp.data?.content || null) as BidVersionContent | null
      setBidContent(content)
      setGeneratedChapters((content?.chapters || []) as BidChapter[])
    },
    [projectId],
  )

  const openPreviewForStage = useCallback(
    (stage?: string | null) => {
      setSelectedMaterialFocus(null)
      switch (stage) {
        case 'parse_tender':
          setArtifactTab('analysis')
          setPreviewSelection({ type: 'analysis', title: 'AI解析结果' })
          break
        case 'build_framework':
          setArtifactTab('framework')
          setPreviewSelection({ type: 'framework', title: '投标书框架' })
          break
        case 'build_slots_materials':
          setArtifactTab('materials')
          setPreviewSelection({ type: 'material', title: '待补充材料' })
          break
        case 'fill_slots':
        case 'format_enforce':
        case 'quality_check':
        case 'export':
          setArtifactTab('bid')
          setPreviewSelection({ type: 'bid', title: '最终投标书', subtitle: `当前查看：${formatStageLabel(stage)}` })
          break
        default:
          break
      }
    },
    [],
  )

  const openPreviewForChapter = useCallback(
    (stage?: string | null, chapterTitle?: string, chapterId?: string) => {
      setSelectedMaterialFocus(null)
      if (stage === 'build_framework') {
        setArtifactTab('framework')
        setPreviewSelection({
          type: 'framework',
          title: chapterTitle || '投标书框架',
          subtitle: '已定位到对应框架章节',
          chapterId,
        })
        return
      }
      if (stage === 'build_slots_materials') {
        setArtifactTab('materials')
        setPreviewSelection({
          type: 'material',
          title: chapterTitle || '待补充材料',
          subtitle: '已定位到对应材料阶段产物',
        })
        return
      }
      setArtifactTab('bid')
      setPreviewSelection({
        type: 'bid',
        title: chapterTitle || '最终投标书',
        subtitle: '已定位到对应章节',
        chapterId,
      })
    },
    [],
  )

  const hydrateProject = useCallback(async () => {
    if (!projectId) return

    const hydrateToken = ++hydrateTokenRef.current

    const [projectRes, docRes, matRes, bidRes, analysisRes] = await Promise.all([
      projectApi.get(projectId).catch(() => ({ data: null })),
      documentApi.list(projectId).catch(() => ({ data: { items: [] } })),
      materialApi.list(projectId).catch(() => ({ data: { items: [] } })),
      bidApi.list(projectId).catch(() => ({ data: { items: [] } })),
      documentApi.analysis(projectId).catch(() => ({ data: null })),
    ])

    if (hydrateToken !== hydrateTokenRef.current) return

    await fetchProjects()
    if (projectRes.data) {
      useProjectStore.getState().setCurrentProject(projectRes.data)
    }

    const docs = (docRes.data?.items || []) as ProjectDocument[]
    setDocuments(docs)
    const latestDocId = docs[0]?.id || ''
    const latestDocStatus = docs[0]?.status || ''
    if (latestDocId) {
      await loadDocumentDetail(latestDocId)
      if (hydrateToken !== hydrateTokenRef.current) return
    } else {
      setSelectedDocumentContent(null)
    }

    setMaterials((matRes.data?.items || []) as MaterialItem[])

    const bids = bidRes.data?.items || []
    if (bids.length > 0) {
      const latestBid = bids[0]
      setBidVersionId(latestBid.id)
      await loadBidDetail(latestBid.id)
      if (hydrateToken !== hydrateTokenRef.current) return
    } else {
      setBidVersionId('')
      setBidContent(null)
      setGeneratedChapters([])
    }

    const aData = analysisRes.data || null
    setAnalysisData(aData)

    await fetchConversations(projectId)
    if (hydrateToken !== hydrateTokenRef.current) return

    const inferred = inferStepFromData({
      projectStatus: projectRes.data?.status,
      hasDocument: docs.length > 0,
      hasAnalysis: !!aData,
      analysisStatus: aData?.status,
      documentStatus: latestDocStatus,
      hasBid: bids.length > 0,
    })

    const saved = (stepStorageKey ? localStorage.getItem(stepStorageKey) : null) as Step | null
    if (saved && STEP_ORDER.includes(saved)) {
      updateStep(maxStep(saved, inferred))
    } else {
      updateStep(inferred)
    }
  }, [projectId, fetchProjects, loadDocumentDetail, loadBidDetail, fetchConversations, stepStorageKey, updateStep])

  useEffect(() => {
    setCurrentStep('upload')
    setWorkflowMessage('')
    setWorkflowError('')
    setAnalysisData(null)
    setDocuments([])
    setSelectedDocumentContent(null)
    setMaterials([])
    setBidVersionId('')
    setGeneratedChapters([])
    setBidContent(null)
    setPreviewSelection({ type: 'document' })
    setSelectedMaterialFocus(null)
    setAutoGenerateTriggered(false)
    setCurrentConversation(null)
    setComposerText('')
    setAttachments([])
    setRecentAttachmentMessages([])
    hydrateTokenRef.current += 1
    taskAbortRef.current?.abort()
    taskAbortRef.current = null
    cancelSending()
    setPausedProjectId(null)
  }, [projectId, setCurrentConversation])

  useEffect(() => {
    void hydrateProject()
  }, [hydrateProject])

  useEffect(() => {
    if (!projectConversations.length) return
    if (!currentConversation || currentConversation.project_id !== projectId) {
      const latest = projectConversations[0]
      setCurrentConversation(latest)
      if (projectId) {
        void fetchMessages(projectId, latest.id)
      }
      return
    }
    if (projectId) {
      void fetchMessages(projectId, currentConversation.id)
    }
  }, [projectConversations, currentConversation, setCurrentConversation, fetchMessages, projectId])

  useEffect(() => {
    if (!projectId || !currentConversation || currentConversation.project_id !== projectId || !latestPendingAssistantMessage) return
    const timer = window.setInterval(() => {
      void fetchMessages(projectId, currentConversation.id, true)
    }, 3000)
    return () => window.clearInterval(timer)
  }, [projectId, currentConversation, latestPendingAssistantMessage, fetchMessages])

  useEffect(() => {
    const latestAssistant = latestChatMessage?.role === 'assistant' ? latestChatMessage : null
    if (!projectId || !latestAssistant) return
    const asyncStatus = latestAssistant.metadata_extra?.async_status
    const shouldRefreshArtifacts =
      asyncStatus &&
      asyncStatus !== 'pending' &&
      Boolean(latestAssistant.metadata_extra?.bid_updated) &&
      handledAsyncResultRef.current !== latestAssistant.id

    if (!shouldRefreshArtifacts) return
    handledAsyncResultRef.current = latestAssistant.id
    void hydrateProject()
  }, [projectId, latestChatMessage, hydrateProject])

  useEffect(() => {
    if (!projectId) return
    const latestDocumentStatus = normalizeProjectStatus(documents[0]?.status)
    const analysisStatus = normalizeProjectStatus(analysisData?.status)
    const shouldPoll = pausedProjectId !== projectId && (currentStep === 'parse' || latestDocumentStatus === 'processing' || analysisStatus === 'processing')
    if (!shouldPoll) return
    const timer = window.setInterval(() => void hydrateProject(), 4000)
    return () => window.clearInterval(timer)
  }, [projectId, currentStep, documents, analysisData, hydrateProject, pausedProjectId])

  useEffect(() => {
    if (!projectId || !bidVersionId || currentStep !== 'generate' || pausedProjectId === projectId) return
    const timer = window.setInterval(() => {
      void loadBidDetail(bidVersionId)
      void hydrateProject()
    }, 4000)
    return () => window.clearInterval(timer)
  }, [projectId, bidVersionId, currentStep, loadBidDetail, hydrateProject, pausedProjectId])

  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, recentAttachmentMessages, isSending])

  useEffect(() => {
    const handleMouseMove = (event: MouseEvent) => {
      const state = resizeStateRef.current
      if (!state) return
      if (state.side === 'left') {
        const nextWidth = Math.min(420, Math.max(240, state.startWidth + (event.clientX - state.startX)))
        setLeftWidth(nextWidth)
      } else {
        const nextWidth = Math.min(640, Math.max(320, state.startWidth - (event.clientX - state.startX)))
        setRightWidth(nextWidth)
      }
    }

    const handleMouseUp = () => {
      resizeStateRef.current = null
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [])

  const startResize = (side: 'left' | 'right') => (event: ReactMouseEvent<HTMLDivElement>) => {
    resizeStateRef.current = {
      side,
      startX: event.clientX,
      startWidth: side === 'left' ? leftWidth : rightWidth,
    }
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }

  useEffect(() => {
    if (currentStep !== 'generate' || !projectId || bidVersionId || autoGenerateTriggered || isWorking) return
    setAutoGenerateTriggered(true)
    void handleGenerateBid()
  }, [currentStep, projectId, bidVersionId, autoGenerateTriggered, isWorking])

  const appendAttachments = (files: FileList | null, kind: 'file' | 'image') => {
    if (!files?.length) return
    const items = Array.from(files).map((file) => ({
      id: `${kind}-${file.name}-${file.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
      file,
      kind,
    }))
    setAttachments((prev) => [...prev, ...items])
    setWorkflowError('')
  }

  const handleUploadAndAnalyze = useCallback(async (uploadFile?: File, existingDocument?: { id: string; name: string }) => {
    const activeFile = uploadFile || attachments.find((item) => item.file.name.match(/\.(pdf|docx|doc)$/i))?.file
    const activeName = existingDocument?.name || activeFile?.name
    const existingDocumentId = existingDocument?.id
    if ((!activeFile && !existingDocumentId) || !projectId) return

    try {
      taskAbortRef.current?.abort()
      taskAbortRef.current = new AbortController()
      setPausedProjectId(null)
      setIsWorking(true)
      setWorkflowError('')
      updateStep('upload')
      let newDocumentId = existingDocumentId || ''
      if (!newDocumentId && activeFile) {
        setWorkflowMessage(`正在上传 ${activeName} ...`)
        const uploadResp = await documentApi.upload(projectId, activeFile, taskAbortRef.current.signal)
        newDocumentId = uploadResp.data?.data?.id || uploadResp.data?.id
        if (!newDocumentId) throw new Error('上传成功但未返回文档ID')
      }

      setArtifactTab('document')
      setPreviewSelection({ type: 'document', documentId: newDocumentId, title: activeName })
      await loadDocumentDetail(newDocumentId)

      updateStep('parse')
      setWorkflowMessage('正在解析招标文件...')
      await documentApi.analyze(projectId, newDocumentId, taskAbortRef.current.signal)

      setWorkflowMessage('解析完成，已进入材料准备阶段。')
      setArtifactTab('analysis')
      updateStep('materials')
      await hydrateProject()
    } catch (err: any) {
      const aborted = err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError'
      if (!aborted) {
        setWorkflowError(err.response?.data?.message || err.message || '上传或解析失败')
      }
    } finally {
      setIsWorking(false)
      taskAbortRef.current = null
    }
  }, [attachments, projectId, updateStep, hydrateProject, loadDocumentDetail])

  const handleGenerateBid = useCallback(async () => {
    if (!projectId) return
    try {
      taskAbortRef.current?.abort()
      taskAbortRef.current = new AbortController()
      setPausedProjectId(null)
      setIsWorking(true)
      setWorkflowError('')
      updateStep('generate')
      setWorkflowMessage('正在生成投标书，请稍候...')
      const generateResp = await bidApi.generate(projectId, undefined, taskAbortRef.current.signal)
      const newBidVersionId = generateResp.data?.bid_version_id
      if (!newBidVersionId) throw new Error('生成成功但未返回版本ID')
      setBidVersionId(newBidVersionId)
      await loadBidDetail(newBidVersionId)
      setArtifactTab('bid')
      setWorkflowMessage(generateResp.data?.message || '投标书生成完成，可继续在对话区优化。')
      updateStep('edit')
      await hydrateProject()
    } catch (err: any) {
      const aborted = err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError'
      if (!aborted) {
        setWorkflowError(err.response?.data?.message || err.message || '生成投标书失败')
      }
      setAutoGenerateTriggered(false)
    } finally {
      setIsWorking(false)
      taskAbortRef.current = null
    }
  }, [projectId, updateStep, loadBidDetail, hydrateProject])

  const handleCreateProject = async () => {
    if (!newProjectName.trim()) return
    try {
      setWorkflowError('')
      const newProject = await createProject(newProjectName.trim(), newProjectDesc.trim() || undefined)
      setNewProjectName('')
      setNewProjectDesc('')
      setShowCreateForm(false)
      navigate(`/project/${newProject.id}`)
    } catch (err: any) {
      setWorkflowError(err.response?.data?.detail || err.message || '创建任务失败')
    }
  }

  const handleComposerSend = async () => {
    const textValue = composerText.trim()
    const pendingAttachments = [...attachments]
    if (!projectId || (!textValue && pendingAttachments.length === 0)) return
    try {
      setWorkflowError('')
      taskAbortRef.current?.abort()
      taskAbortRef.current = new AbortController()
      setPausedProjectId(null)
      setIsWorking(true)

      if (pendingAttachments.length > 0) {
        setRecentAttachmentMessages((prev) => [
          ...prev,
          {
            id: `outgoing-${Date.now()}`,
            text: textValue || undefined,
            createdAt: new Date().toISOString(),
            attachments: pendingAttachments.map((item) => ({
              id: item.id,
              name: item.file.name,
              kind: item.kind,
            })),
          },
        ])
      }

      setComposerText('')
      setAttachments([])

      const uploadedDocs: Array<{ id: string; name: string }> = []
      for (const item of pendingAttachments) {
        const resp = await documentApi.upload(projectId, item.file, taskAbortRef.current.signal)
        const docId = resp.data?.data?.id || resp.data?.id
        if (docId) uploadedDocs.push({ id: docId, name: item.file.name })
      }

      if (uploadedDocs.length > 0) {
        setWorkflowMessage(`已上传 ${uploadedDocs.length} 个附件：${uploadedDocs.map((item) => item.name).join('、')}`)
        setArtifactTab('document')
        if (currentStep === 'upload') {
          const analyzable = pendingAttachments.find((item) => item.file.name.match(/\.(pdf|docx|doc)$/i))
          if (analyzable) {
            const uploadedAnalyzable = uploadedDocs.find((item) => item.name === analyzable.file.name)
            if (uploadedAnalyzable) {
              await handleUploadAndAnalyze(undefined, uploadedAnalyzable)
            } else {
              await hydrateProject()
            }
          } else {
            await hydrateProject()
          }
        } else {
          await hydrateProject()
        }
      }

      if (textValue) {
        const sendResult = await sendMessage(projectId, textValue, undefined, taskAbortRef.current.signal)
        if (sendResult.bidUpdated) {
          await hydrateProject()
        } else if (sendResult.conversationId) {
          await fetchMessages(projectId, sendResult.conversationId, true)
        }
        if (currentStep === 'materials') {
          setWorkflowMessage('对话信息已记录，你可以继续补材料或直接进入生成。')
        }
      }
    } catch (err: any) {
      const aborted = err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError'
      if (!aborted) {
        setWorkflowError(err.response?.data?.detail || err.message || '发送失败')
      }
    } finally {
      setIsWorking(false)
      taskAbortRef.current = null
    }
  }

  const handleFileInput = (event: ChangeEvent<HTMLInputElement>, kind: 'file' | 'image') => {
    appendAttachments(event.target.files, kind)
    event.target.value = ''
  }

  const hasConversationProgress = recentAttachmentMessages.length > 0 || messages.length > 0 || !!workflowMessage || !!workflowError || !!analysisData || frameworkNodes.length > 0 || materials.length > 0 || !!bidVersionId || generatedChapters.length > 0 || isWorking

  const latestDocumentStatus = normalizeProjectStatus(documents[0]?.status)
  const normalizedAnalysisStatus = normalizeProjectStatus(analysisData?.status || currentProject?.analysis_status)
  const isParseInProgress = pausedProjectId !== projectId && (latestDocumentStatus === 'processing' || normalizedAnalysisStatus === 'processing' || currentStep === 'parse') && normalizedAnalysisStatus !== 'completed'
  const isGenerateInProgress = pausedProjectId !== projectId && currentStep === 'generate' && !bidVersionId

  const canStopCurrentTask = Boolean(
    projectId && (
      (isWorking && !taskAbortRef.current?.signal.aborted) ||
      (isSending && sendingProjectId === projectId) ||
      ((isParseInProgress || isGenerateInProgress) && pausedProjectId !== projectId)
    ),
  )

  const handleStopCurrentTask = () => {
    taskAbortRef.current?.abort()
    taskAbortRef.current = null
    cancelSending()
    if (projectId) setPausedProjectId(projectId)
    setIsWorking(false)
    setAutoGenerateTriggered(false)
    setWorkflowMessage('已停止当前任务。')
  }

  const activityCards = useMemo(() => {
    const cards: Array<{ title: string; body: string; tone?: 'info' | 'warn' | 'success' }> = []
    if (isParseInProgress) cards.push({ title: '解析中', body: 'AI解析中...', tone: 'info' })
    if (isGenerateInProgress) cards.push({ title: '生成中', body: '最终投标书生成中...', tone: 'info' })
    if (workflowMessage && !isParseInProgress && !isGenerateInProgress) cards.push({ title: '系统提示', body: workflowMessage, tone: 'info' })
    if (workflowError) cards.push({ title: '异常提醒', body: workflowError, tone: 'warn' })
    if (analysisData?.status === 'completed') {
      cards.push({ title: '解析完成', body: `已识别 ${analysisData.bid_directory_framework?.length || 0} 个目录章节，${analysisData.slot_list?.length || 0} 个空位。`, tone: 'success' })
    }
    if (bidVersionId) {
      cards.push({ title: '最新投标版本', body: `当前版本 ${bidVersionId}。` })
    }
    return cards
  }, [workflowMessage, workflowError, analysisData, bidVersionId, isParseInProgress, isGenerateInProgress])

  const workflowStages = useMemo(() => {
    const activeStage = mapStepToWorkflowStage(currentStep)
    const selectedStage = mapPreviewToWorkflowStage(previewSelection.type)
    const orderedKeys: WorkflowStageKey[] = ['document', 'analysis', 'framework', 'materials', 'bid']
    const stages = [
      { key: 'document', label: '上传招标书', done: documents.length > 0, available: documents.length > 0, tab: 'document' as ArtifactTab },
      { key: 'analysis', label: 'AI解析', done: normalizeProjectStatus(analysisData?.status) === 'completed', available: !!analysisData, tab: 'analysis' as ArtifactTab },
      { key: 'framework', label: '投标书框架', done: frameworkNodes.length > 0, available: frameworkNodes.length > 0, tab: 'framework' as ArtifactTab },
      { key: 'materials', label: '补充材料', done: materials.length > 0 || !!bidVersionId, available: materials.length > 0, tab: 'materials' as ArtifactTab },
      { key: 'bid', label: '最终投标书', done: !!bidVersionId, available: !!bidVersionId, tab: 'bid' as ArtifactTab },
    ] as Array<{ key: WorkflowStageKey; label: string; done: boolean; available: boolean; tab: ArtifactTab }>
    return stages.map((stage) => {
      const stageIndex = orderedKeys.indexOf(stage.key)
      const activeIndex = orderedKeys.indexOf(activeStage)
      let status: 'pending' | 'completed' | 'in_progress' = 'pending'
      if (stage.done) status = 'completed'
      if (stageIndex === activeIndex && !stage.done) status = 'in_progress'
      return {
        ...stage,
        selected: stage.key === selectedStage,
        status,
      }
    })
  }, [documents.length, analysisData, frameworkNodes.length, materials.length, bidVersionId, currentStep, previewSelection.type])

  const jumpToStageCard = (stageKey: string, tab: ArtifactTab) => {
    setArtifactTab(tab)
    setPreviewSelection({ type: tab as PreviewSelection['type'] })
    setTimeout(() => {
      stageSectionRefs.current[stageKey]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 50)
  }

  useEffect(() => {
    if (previewSelection.type === 'document' && !previewSelection.documentId && documents[0]?.id) {
      setPreviewSelection({ type: 'document', documentId: documents[0].id, title: documents[0].name })
      return
    }
    if (previewSelection.type === 'analysis' && analysisData) return
    if (previewSelection.type === 'framework' && frameworkNodes.length > 0) return
    if (previewSelection.type === 'material' && materials[0]?.id) {
      setPreviewSelection({ type: 'material', materialId: materials[0].id, title: materials[0].name })
      return
    }
    if (previewSelection.type === 'bid' && bidVersionId) return
  }, [previewSelection, documents, analysisData, frameworkNodes, materials, bidVersionId])

  const previewPanelTitle = useMemo(() => {
    if (previewSelection.title) return previewSelection.title
    if (previewSelection.type === 'material') {
      return materials.find((item) => item.id === previewSelection.materialId)?.name || '补充材料'
    }
    switch (previewSelection.type) {
      case 'document':
        return selectedDocumentContent?.name || '招标书文件'
      case 'analysis':
        return 'AI解析结果'
      case 'framework':
        return selectedMaterialFocus?.materialName || '投标书框架'
      case 'bid':
        return '最终投标书'
      default:
        return '预览'
    }
  }, [previewSelection, materials, selectedDocumentContent, selectedMaterialFocus])

  if (isLoading && !currentProject) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#f5f7fb]">
        <Loader className="h-8 w-8 animate-spin text-slate-500" />
      </div>
    )
  }

  if (!currentProject) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#f5f7fb]">
        <div className="text-center">
          <p className="mb-2 text-gray-700">项目加载失败</p>
          <p className="text-sm text-gray-500">{error || '请返回后重试'}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#f5f7fb] text-slate-900">
      <aside
        className={`relative shrink-0 overflow-hidden bg-white transition-all duration-300 ${leftCollapsed ? 'border-r-0' : 'flex flex-col border-r border-slate-200'}`}
        style={{ width: leftCollapsed ? 0 : leftWidth }}
      >
        {!leftCollapsed && (
          <div className="flex items-center justify-between px-4 py-4">
            <div>
              <h1 className="text-xl font-semibold tracking-tight">智标AI</h1>
              <p className="text-xs text-slate-500">任务工作台</p>
            </div>
          </div>
        )}

        {!leftCollapsed ? (
          <>
            <div className="px-4">
              <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2">
                <Search className="h-4 w-4 text-slate-400" />
                <input
                  value={taskQuery}
                  onChange={(e) => setTaskQuery(e.target.value)}
                  placeholder="搜索任务"
                  className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400"
                />
              </div>
              <button
                onClick={() => setShowCreateForm((v) => !v)}
                className="mt-3 flex w-full items-center gap-2 rounded-2xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-700 hover:bg-blue-100"
              >
                <Plus className="h-4 w-4" />
                新建任务
              </button>
              {showCreateForm && (
                <div className="mt-3 rounded-2xl border border-slate-200 bg-slate-50 p-3">
                  <input
                    value={newProjectName}
                    onChange={(e) => setNewProjectName(e.target.value)}
                    placeholder="输入任务名称"
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-slate-300"
                  />
                  <textarea
                    value={newProjectDesc}
                    onChange={(e) => setNewProjectDesc(e.target.value)}
                    placeholder="补充说明（可选）"
                    className="mt-2 h-20 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-slate-300"
                  />
                  <div className="mt-2 flex gap-2">
                    <button onClick={handleCreateProject} className="flex-1 rounded-xl bg-slate-900 px-3 py-2 text-sm text-white">创建</button>
                    <button onClick={() => setShowCreateForm(false)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-600">取消</button>
                  </div>
                </div>
              )}
            </div>

            <div className="mt-5 flex-1 overflow-hidden px-4 pb-4">
              <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
                <span>历史任务</span>
                <span>{filteredProjects.length}</span>
              </div>
              <div className="h-full space-y-2 overflow-auto">
                {filteredProjects.map((project) => {
                  const active = project.id === projectId
                  return (
                    <button
                      key={project.id}
                      onClick={() => navigate(`/project/${project.id}`)}
                      className={`w-full rounded-lg border px-3 py-2 text-left transition ${active ? 'border-blue-200 bg-blue-50 text-blue-900' : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-sm font-medium">{project.name}</p>
                        <span className={`rounded-full px-2 py-0.5 text-[11px] ${active ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-500'}`}>{project.status}</span>
                      </div>
                      <div className={`mt-1 flex items-center justify-between gap-2 text-[11px] ${active ? 'text-blue-500' : 'text-slate-400'}`}>
                        <p className="truncate">{project.tender_name || project.description || project.name}</p>
                        <span className="shrink-0">{formatRelativeTime(project.updated_at)}</span>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="border-t border-slate-200 p-4">
              <div className="flex items-center gap-3 rounded-2xl bg-slate-50 px-3 py-3">
                <UserCircle2 className="h-9 w-9 text-slate-500" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">{user?.nickname || user?.email || '未登录'}</p>
                  <p className="truncate text-xs text-slate-500">{user?.email || '点击重新登录'}</p>
                </div>
                <button onClick={logout} className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-white">
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            </div>
          </>
        ) : null}
        {!leftCollapsed && (
          <div
            onMouseDown={startResize('left')}
            className="absolute right-0 top-0 hidden h-full w-1.5 translate-x-1/2 cursor-col-resize rounded-full bg-transparent transition hover:bg-slate-300 xl:block"
          />
        )}
      </aside>

      <main className="min-w-0 flex-1">
        <div className="flex h-full flex-col">
          <div className="border-b border-slate-200 bg-white px-4 py-3">
            <div className="relative flex items-start justify-between gap-4">
              <button
                onClick={() => setLeftCollapsed((v) => !v)}
                className="-ml-1 inline-flex items-center justify-center p-1 text-slate-400 transition hover:text-slate-700"
                title={leftCollapsed ? '展开左侧栏' : '收起左侧栏'}
              >
                {leftCollapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
              </button>
              <div className="min-w-0 flex-1">
                <h2 className="text-lg font-semibold tracking-tight text-slate-900">{currentProject.name}</h2>
                <div className="mt-2 flex items-center gap-0 overflow-x-auto whitespace-nowrap pb-1 pr-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                  {workflowStages.map((stage, index) => {
                    const nextReached = stage.done || stage.available
                    const stateStyles =
                      stage.status === 'completed'
                        ? 'bg-blue-50 text-blue-700'
                        : stage.status === 'in_progress'
                        ? 'bg-white text-blue-700 ring-1 ring-blue-200'
                        : 'bg-slate-100 text-slate-400'
                    return (
                      <div key={stage.key} className="flex items-center">
                        <button
                          onClick={() => nextReached && jumpToStageCard(stage.key, stage.tab)}
                          className={`group inline-flex shrink-0 items-center gap-2 rounded-full px-2.5 py-1.5 transition ${nextReached ? 'cursor-pointer' : 'cursor-default'} ${stage.selected ? 'bg-blue-100 text-blue-700' : ''}`}
                        >
                          <span className={`inline-flex h-7 w-7 items-center justify-center rounded-full ${stateStyles} ${stage.selected ? 'bg-blue-100 shadow-sm' : ''}`}>
                            {stage.status === 'completed' ? (
                              <Check className="h-3.5 w-3.5" />
                            ) : stage.status === 'in_progress' ? (
                              <Loader className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Circle className="h-3.5 w-3.5" />
                            )}
                          </span>
                          <span className={`whitespace-nowrap text-xs ${stage.selected ? 'font-medium text-blue-700' : 'text-slate-500'}`}>{stage.label}</span>
                        </button>
                        {index < workflowStages.length - 1 && (
                          <div className={`mx-0 h-px w-3 shrink-0 ${stage.done ? 'bg-blue-300' : 'bg-slate-200'}`} />
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
              <button
                onClick={() => setRightCollapsed((v) => !v)}
                className="-mr-1 inline-flex items-center justify-center p-1 text-slate-400 transition hover:text-slate-700"
                title={rightCollapsed ? '展开右侧栏' : '收起右侧栏'}
              >
                {rightCollapsed ? <PanelRightOpen className="h-4 w-4" /> : <PanelRightClose className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="min-h-0 flex-1 px-6 py-5">
            <div className="flex h-full flex-col bg-transparent">
              <div className="min-h-0 flex-1 overflow-auto py-1">
                <div className="mx-auto flex max-w-4xl flex-col gap-5">
                  {recentAttachmentMessages.length > 0 && (
                    <div className="space-y-5">
                      {recentAttachmentMessages.map((msg) => (
                        <div key={msg.id} className="ml-auto flex w-full max-w-4xl flex-row-reverse gap-3">
                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-100 text-sm font-semibold text-blue-700">你</div>
                          <div className="min-w-0 flex-1 text-right">
                            <p className="text-sm font-semibold text-slate-900">你</p>
                            <div className="mt-2 inline-block max-w-3xl px-1 py-1 text-left text-slate-700">
                              <div className="flex flex-wrap justify-end gap-2">
                                {msg.attachments.map((item) => (
                                  <div key={item.id} className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700">
                                    {item.kind === 'image' ? <ImagePlus className="h-3.5 w-3.5" /> : <Paperclip className="h-3.5 w-3.5" />}
                                    <span className="max-w-[180px] truncate">{item.name}</span>
                                  </div>
                                ))}
                              </div>
                              {msg.text && <p className="mt-3 whitespace-pre-wrap text-sm leading-7">{msg.text}</p>}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {(documents.length > 0 || !hasConversationProgress) && (
                  <div ref={(el) => (stageSectionRefs.current.document = el)} className="mr-auto flex w-full max-w-4xl gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900">智标AI</p>
                      <p className="mt-2 text-sm leading-7 text-slate-700">{documents.length > 0 ? '我已经收到招标书文件。' : '你可以先上传招标书文件，系统会在这里继续和你协作。'}</p>
                      <div className="mt-3 space-y-2">
                      {documents.length === 0 && <p className="text-sm text-slate-500">还没有上传招标书文件。</p>}
                      {Array.from(new Map(documents.map((doc) => [doc.id, doc])).values()).map((doc) => (
                        <button
                          key={doc.id}
                          onClick={() => {
                            setArtifactTab('document')
                            setPreviewSelection({ type: 'document', documentId: doc.id, title: doc.name })
                            void loadDocumentDetail(doc.id)
                          }}
                          className="flex w-full items-center justify-between rounded-2xl border border-slate-200 bg-white px-4 py-3 text-left hover:bg-slate-50"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium text-slate-800">{doc.name}</p>
                            <p className="mt-1 text-xs text-slate-500">{formatRelativeTime(doc.created_at)}</p>
                          </div>
                          <span className="text-xs text-slate-500">{doc.status}</span>
                        </button>
                      ))}
                      </div>
                    </div>
                  </div>
                  )}

                  {activityCards.map((card, idx) => (
                    <div key={`${card.title}-${idx}`} className="mr-auto flex w-full max-w-4xl gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-semibold text-slate-900">智标AI</p>
                        <div className={`mt-2 inline-flex items-center gap-2 whitespace-pre-wrap text-sm leading-7 ${
                          card.tone === 'warn'
                            ? 'text-amber-700'
                            : card.tone === 'success'
                            ? 'text-emerald-700'
                            : 'text-slate-600'
                        }`}>
                          {(card.title === '解析中' || card.title === '生成中') && <span className="inline-flex h-2.5 w-2.5 animate-pulse rounded-full bg-blue-500 shadow-[0_0_14px_rgba(59,130,246,0.65)]" />}
                          <span>{card.body}</span>
                        </div>
                      </div>
                    </div>
                  ))}

                  {!!analysisData && !isParseInProgress && (
                  <div ref={(el) => (stageSectionRefs.current.analysis = el)} className="mr-auto flex w-full max-w-4xl gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900">智标AI</p>
                      <p className="mt-2 text-sm leading-7 text-slate-700">AI解析已完成，下面是当前解析结果摘要。</p>
                      <button
                        onClick={() => {
                          setArtifactTab('analysis')
                          setPreviewSelection({ type: 'analysis', title: 'AI解析结果' })
                        }}
                        className="mt-3 block w-full rounded-3xl border border-slate-200 bg-white px-5 py-4 text-left text-sm text-slate-700 shadow-sm hover:bg-slate-50"
                      >
                        <p>解析状态：{analysisData?.status || currentProject.analysis_status || '未解析'}</p>
                        <p className="mt-1">目录章节数：{analysisData?.bid_directory_framework?.length || frameworkNodes.length || 0}</p>
                        <p className="mt-1">模板片段数：{analysisData?.format_templates?.length || analysisArtifacts?.slot_material_stage?.template_records?.length || 0}</p>
                        <p className="mt-1">待填空位数：{analysisData?.slot_list?.length || analysisArtifacts?.slot_material_stage?.slot_list?.length || 0}</p>
                      </button>
                    </div>
                  </div>
                  )}

                  {frameworkNodes.length > 0 && (
                  <div ref={(el) => (stageSectionRefs.current.framework = el)} className="mr-auto flex w-full max-w-4xl gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900">智标AI</p>
                      <p className="mt-2 text-sm leading-7 text-slate-700">投标书框架已经生成。</p>
                      <button
                        onClick={() => {
                          setArtifactTab('framework')
                          setPreviewSelection({ type: 'framework', title: '投标书框架' })
                        }}
                        className="mt-3 block w-full rounded-3xl border border-slate-200 bg-white px-5 py-4 text-left text-sm text-slate-700 shadow-sm hover:bg-slate-50"
                      >
                        {frameworkNodes.length === 0 ? (
                          <p className="text-sm text-slate-500">还没有生成投标书框架。</p>
                        ) : (
                          <>
                            <p className="font-medium text-slate-900">投标书框架</p>
                            <p className="mt-2 text-slate-600">章节数 {frameworkNodes.length} / 模板 {analysisArtifacts?.slot_material_stage?.template_records?.length || 0} / 空位 {analysisArtifacts?.slot_material_stage?.slot_list?.length || 0}</p>
                            
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                  )}

                  {materials.length > 0 && (
                  <div ref={(el) => (stageSectionRefs.current.materials = el)} className="mr-auto flex w-full max-w-4xl gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900">智标AI</p>
                      <p className="mt-2 text-sm leading-7 text-slate-700">待补充材料清单如下。</p>
                      <div className="mt-3 flex items-center gap-2">
                        <button onClick={() => setMaterialsExpanded((v) => !v)} className="text-sm text-blue-700 hover:text-blue-800">
                          {materialsExpanded ? '收起清单' : '展开清单'}
                        </button>
                      </div>
                    {materialsExpanded && (
                      <div className="mt-3 space-y-2">
                        {materials.length === 0 && <p className="text-sm text-slate-500">当前没有待补充材料。</p>}
                        {materials.map((item) => {
                          const relatedLinks = (slotMaterialLinks as any[]).filter((link) => link.material_id === item.id)
                          return (
                            <button
                              key={item.id}
                              onClick={() => {
                                setSelectedMaterialFocus({ materialId: item.id, materialName: item.name })
                                setArtifactTab('framework')
                                setPreviewSelection({ type: 'framework', title: item.name, subtitle: '与该材料相关的投标书框架与空位' })
                              }}
                              className="block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-left hover:bg-slate-50"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <p className="text-sm font-medium text-slate-800">{item.name}</p>
                                <span className="text-xs text-slate-500">{item.status}</span>
                              </div>
                              <p className="mt-1 text-xs text-slate-500">{item.category} / {item.material_type}</p>
                              {relatedLinks.length > 0 && (
                                <p className="mt-2 text-xs text-blue-600">关联空位 {relatedLinks.length} 处，点击后右侧将展示框架并定位相关信息</p>
                              )}
                            </button>
                          )
                        })}
                      </div>
                    )}
                    </div>
                  </div>
                  )}

                  {(bidVersionId || generatedChapters.length > 0) && (
                  <div ref={(el) => (stageSectionRefs.current.bid = el)} className="mr-auto flex w-full max-w-4xl gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">AI</div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900">智标AI</p>
                      <p className="mt-2 text-sm leading-7 text-slate-700">最终投标书已生成，当前版本与章节概览如下。</p>
                      <div className="mt-3 text-sm text-slate-700">
                      <p>当前版本：{bidVersionId || '暂无'}</p>
                      <p className="mt-1">已生成章节数：{generatedChapters.length}</p>
                      <p className="mt-1">状态：{generatedChapters.length > 0 ? '已生成部分内容' : '尚未生成'}</p>
                      </div>
                      <button onClick={() => {
                        setArtifactTab('bid')
                        setPreviewSelection({ type: 'bid', title: '最终投标书' })
                      }} className="mt-3 inline-flex rounded-2xl bg-blue-50 px-3 py-2 text-xs text-blue-700 hover:bg-blue-100">查看结果</button>
                    </div>
                  </div>
                  )}

                  {isSending && (
                    <div className="mr-auto max-w-3xl px-1 py-1 text-slate-500">
                      <div className="flex items-center gap-3 text-sm">
                        <Loader className="h-4 w-4 animate-spin" />
                        系统正在处理你的要求...
                      </div>
                    </div>
                  )}

                  {messages.length > 0 && (
                    <div ref={messageStreamRef} className="space-y-5">
                      {messages.map((msg) => (
                        <div
                          key={msg.id}
                          className={`flex w-full max-w-4xl gap-3 ${msg.role === 'user' ? 'ml-auto flex-row-reverse' : 'mr-auto'}`}
                        >
                          <div
                            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${
                              msg.role === 'user'
                                ? 'bg-blue-100 text-blue-700'
                                : 'bg-slate-200 text-slate-700'
                            }`}
                          >
                            {msg.role === 'user' ? '你' : 'AI'}
                          </div>
                          <div className={`min-w-0 flex-1 ${msg.role === 'user' ? 'text-right' : ''}`}>
                            <p className="text-sm font-semibold text-slate-900">{msg.role === 'user' ? '你' : '智标AI'}</p>
                            <div className="mt-2 inline-block max-w-3xl px-1 py-1 text-left text-slate-700">
                              <p className="whitespace-pre-wrap text-sm leading-7">{msg.content}</p>
                              {msg.role !== 'user' && msg.metadata_extra?.async_status === 'pending' && (
                                <div className="mt-3 inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1 text-xs text-blue-700 ring-1 ring-blue-200">
                                  <Loader className="h-3.5 w-3.5 animate-spin" />
                                  后台处理中，完成后会自动补发结果
                                </div>
                              )}
                              {msg.role !== 'user' &&
                                renderCommandMetaCard(
                                  msg.metadata_extra?.command_parse as ChatCommandParseMeta | undefined,
                                  msg.metadata_extra?.execution_plan as ChatExecutionPlanMeta | undefined,
                                  msg.metadata_extra?.execution_result as ChatExecutionResultMeta | undefined,
                                  msg.metadata_extra?.execution_error as string | undefined,
                                  openPreviewForStage,
                                  openPreviewForChapter,
                                )}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                  <div ref={messageEndRef} />
                </div>
              </div>

              <div className="pt-2">
                <div className="mx-auto max-w-4xl">
                  {attachments.length > 0 && (
                    <div className="mb-3 flex flex-wrap gap-2 px-1">
                      {attachments.map((item) => (
                        <div key={item.id} className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs text-slate-600 shadow-sm">
                          {item.kind === 'image' ? <ImagePlus className="h-3.5 w-3.5" /> : <Paperclip className="h-3.5 w-3.5" />}
                          <span className="max-w-[180px] truncate">{item.file.name}</span>
                          <button onClick={() => setAttachments((prev) => prev.filter((entry) => entry.id !== item.id))} className="text-slate-400 hover:text-slate-600">×</button>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="relative rounded-[28px] border border-slate-200 bg-white px-4 py-3 shadow-sm">
                    <textarea
                      value={composerText}
                      onChange={(e) => setComposerText(e.target.value)}
                      placeholder="输入你的补充要求、修改意见或下一步指令..."
                      className="h-24 w-full resize-none bg-transparent pb-10 pl-1 pr-1 pt-2 text-sm leading-6 outline-none placeholder:text-slate-400"
                    />
                    <input ref={fileInputRef} type="file" multiple accept=".pdf,.doc,.docx,.png,.jpg,.jpeg,.webp" className="hidden" onChange={(e) => handleFileInput(e, 'file')} />
                    <input ref={imageInputRef} type="file" multiple accept="image/*" className="hidden" onChange={(e) => handleFileInput(e, 'image')} />
                    <div className="absolute bottom-2 left-2 flex items-center gap-1">
                      <button title="上传文件" onClick={() => fileInputRef.current?.click()} className="inline-flex items-center justify-center rounded-xl p-2 text-slate-500 hover:bg-white hover:text-slate-700">
                        <Paperclip className="h-4 w-4" />
                      </button>
                      <button title="上传截图" onClick={() => imageInputRef.current?.click()} className="inline-flex items-center justify-center rounded-xl p-2 text-slate-500 hover:bg-white hover:text-slate-700">
                        <ImagePlus className="h-4 w-4" />
                      </button>
                      {currentStep === 'upload' && attachments.some((item) => item.file.name.match(/\.(pdf|docx|doc)$/i)) && (
                        <button title="上传并解析" onClick={() => void handleUploadAndAnalyze()} className="inline-flex items-center justify-center rounded-xl p-2 text-slate-500 hover:bg-white hover:text-slate-700">
                          <Upload className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                    <button
                      onClick={() => {
                        if (canStopCurrentTask) {
                          handleStopCurrentTask()
                          return
                        }
                        void handleComposerSend()
                      }}
                      disabled={(!canStopCurrentTask && !composerText.trim() && attachments.length === 0) || (isSending && sendingProjectId !== projectId)}
                      title={canStopCurrentTask ? '停止当前任务' : '发送'}
                      className="absolute bottom-2 right-2 inline-flex items-center justify-center rounded-full bg-slate-900 p-3 text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {canStopCurrentTask ? <Square className="h-4 w-4" /> : ((isSending && sendingProjectId === projectId) || isWorking) ? <Loader className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>

      <aside
        className={`${rightCollapsed ? '' : 'border-l'} relative hidden shrink-0 overflow-hidden border-slate-200 bg-white transition-all duration-300 xl:flex xl:flex-col`}
        style={{ width: rightCollapsed ? 0 : rightWidth }}
      >
        {!rightCollapsed && (
          <div
            onMouseDown={startResize('right')}
            className="absolute left-0 top-0 hidden h-full w-1.5 -translate-x-1/2 cursor-col-resize rounded-full bg-transparent transition hover:bg-slate-300 xl:block"
          />
        )}
        {!rightCollapsed ? (
          <>
            <div className="border-b border-slate-200 px-4 py-3">
              <p className="truncate pr-3 text-sm font-medium text-slate-900">{previewPanelTitle}</p>
            </div>
            <div className="min-h-0 flex-1 overflow-auto p-4">
              {previewSelection.type === 'document' && (
                <div className="whitespace-pre-wrap text-sm leading-7 text-slate-700">
                  {selectedDocumentContent?.full_text
                    ? selectedDocumentContent.full_text.slice(0, 8000)
                    : selectedDocumentContent?.name
                    ? `当前文件类型暂不支持文本预览：${selectedDocumentContent.name}`
                    : '暂无可预览内容'}
                </div>
              )}

              {previewSelection.type === 'analysis' && (
                <div className="space-y-4 text-sm text-slate-700">
                  <div className="whitespace-pre-wrap leading-7">
                    项目名：{analysisData?.project_name || currentProject.tender_name || '未识别'}{'\n'}
                    解析状态：{analysisData?.status || currentProject.analysis_status || '未解析'}{'\n'}
                    解析耗时：{analysisData?.analysis_duration || '-'} 秒{'\n'}
                    目录章节数：{analysisData?.bid_directory_framework?.length || frameworkNodes.length || 0}{'\n'}
                    模板片段数：{analysisData?.format_templates?.length || analysisArtifacts?.slot_material_stage?.template_records?.length || 0}{'\n'}
                    待填空位数：{analysisData?.slot_list?.length || analysisArtifacts?.slot_material_stage?.slot_list?.length || 0}
                  </div>
                  {renderStageDebugCard('解析阶段', (analysisData?.tender_chapter_content?.artifact_baseline as any)?.parse_stage?.meta, analysisData?.tender_chapter_content?.parse_evaluation)}
                  {renderStageDebugCard('目录阶段', (analysisData?.tender_chapter_content?.framework_stage as any)?.meta, analysisData?.tender_chapter_content?.framework_evaluation)}
                  {renderStageDebugCard('模板/空位阶段', (analysisData?.tender_chapter_content?.slot_material_stage as any)?.meta, analysisData?.tender_chapter_content?.slot_material_evaluation)}
                </div>
              )}

              {previewSelection.type === 'framework' && (
                <div className="space-y-3 text-sm">
                  {selectedMaterialFocus && (
                    <div className="rounded-2xl border border-blue-200 bg-blue-50 p-3 text-sm text-blue-700">
                      已根据材料「{selectedMaterialFocus.materialName}」切换到投标书框架，请重点查看对应空位与模板内容。
                    </div>
                  )}
                  {previewFrameworkNodes.length === 0 ? (
                    <p className="text-slate-500">暂无目录框架</p>
                  ) : (
                    <div className="rounded-[28px] border border-slate-200 bg-slate-50 p-5 shadow-sm">
                      <div className="space-y-8">{renderFrameworkDocument(previewFrameworkNodes as any[])}</div>
                    </div>
                  )}
                </div>
              )}

              {previewSelection.type === 'material' && (
                <div className="space-y-3 text-sm">
                  {materials.length === 0 && <p className="text-slate-500">当前项目暂无待补材料。</p>}
                  {materials
                    .filter((item) => !previewSelection.materialId || item.id === previewSelection.materialId)
                    .map((item) => (
                      <div key={item.id} className="rounded-2xl border border-slate-200 bg-slate-50 px-3 py-3">
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-medium text-slate-800">{item.name}</p>
                          <span className="text-xs text-slate-500">{item.status}</span>
                        </div>
                        <p className="mt-1 text-xs text-slate-500">{item.category} / {item.material_type}</p>
                        {item.description && <p className="mt-2 text-slate-600">{item.description}</p>}
                      </div>
                    ))}
                </div>
              )}

              {previewSelection.type === 'bid' && (
                <div className="space-y-3">
                  {previewBidChapters.length === 0 && <p className="text-sm text-slate-500">暂无投标书内容</p>}
                  {previewBidChapters.map((chapter) => (
                    <div key={chapter.id} className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
                      <div className="flex items-center justify-between gap-3">
                        <h4 className="font-medium text-slate-900">{chapter.title || chapter.chapter || chapter.id}</h4>
                        <span className="text-xs text-slate-500">{chapter.generation_status || 'unknown'} / {chapter.skill_id || 'no-skill'}</span>
                      </div>
                      {chapter.error_message && <p className="mt-2 text-xs text-amber-700">提示：{chapter.error_message}</p>}
                      <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-700">{chapter.content || '暂无内容'}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : null}
      </aside>
    </div>
  )
}
