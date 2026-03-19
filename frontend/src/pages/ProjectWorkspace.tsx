import { useCallback, useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useProjectStore } from '@/stores/projectStore'
import { useChatStore } from '@/stores/chatStore'
import { bidApi, documentApi, materialApi } from '@/lib/api'
import {
  CheckCircle,
  Clock3,
  FolderOpen,
  Loader,
  Send,
  Sparkles,
  Upload,
  ListTree,
  BookOpen,
} from 'lucide-react'

type Step = 'upload' | 'parse' | 'materials' | 'generate' | 'edit'
type ArtifactTab = 'document' | 'analysis' | 'framework' | 'materials' | 'bid'

interface BidChapter {
  id: string
  title?: string
  chapter?: string
  type?: string
  content?: string
}

interface ProjectDocument {
  id: string
  name: string
  status: string
  created_at: string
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
      chapter_nodes?: Array<{
        chapter_uid?: string
        node_id?: string
        parent_id?: string | null
        level?: number
        node_type?: string
        chapter?: string
        title?: string
        type?: string
        sections?: string[]
        slot_ids?: string[]
        template_ids?: string[]
        template_content?: string
        template_title?: string
        template_html?: string
        template_image_uri?: string
        source_span?: Record<string, any>
      }>
      chapter_descriptions?: Array<{
        chapter_uid?: string
        chapter?: string
        description?: string
      }>
      framework_source?: Record<string, any>
    }
    slot_material_stage?: {
      chapter_nodes?: Array<{
        chapter_uid?: string
        node_id?: string
        parent_id?: string | null
        level?: number
        node_type?: string
        chapter?: string
        title?: string
        type?: string
        sections?: string[]
        slot_ids?: string[]
        template_ids?: string[]
        template_content?: string
        template_title?: string
        template_html?: string
        template_image_uri?: string
      }>
      slot_list?: Array<{ chapter_uid?: string; chapter?: string; label?: string; type?: string; required?: boolean }>
      template_records?: Array<{
        template_id?: string
        chapter_uid?: string
        chapter?: string
        title?: string
        content?: string
        slot_ids?: string[]
      }>
      slot_material_links?: Array<{
        link_id?: string
        slot_id?: string
        chapter_uid?: string
        material_names?: string[]
      }>
      material_count?: number
    }
    workflow_trace?: {
      status?: string
      current_stage?: string | null
      events?: Array<{ event_type?: string; stage?: string | null; timestamp?: string }>
    }
  }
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

function renderFrameworkNodes(
  nodes: any[],
  descriptionMap: Map<string, string>,
  parentId: string | null = null,
  depth = 0,
): JSX.Element[] {
  return nodes
    .filter((item) => (item.parent_id || null) === parentId)
    .map((item, idx) => {
      const key = item.chapter_uid || item.node_id || `${parentId || 'root'}-${idx}`
      const title = item.title || item.chapter || `章节${idx + 1}`
      const children = renderFrameworkNodes(nodes, descriptionMap, item.node_id || item.chapter_uid || null, depth + 1)
      return (
        <div
          key={key}
          className="rounded-lg bg-slate-50 px-3 py-2"
          style={{ marginLeft: depth * 20 }}
        >
          <div className="flex items-center justify-between gap-3">
            <span className="font-medium text-slate-800">{title}</span>
            <span className="text-xs text-slate-500">{item.type || item.node_type || 'unknown'}</span>
          </div>
          {descriptionMap.get(item.chapter_uid || item.node_id || item.chapter) && (
            <p className="mt-1 text-xs text-slate-500">{descriptionMap.get(item.chapter_uid || item.node_id || item.chapter)}</p>
          )}
          <p className="mt-1 text-[11px] text-slate-400">
            层级 {item.level || depth + 1} / 模板 {item.template_ids?.length || 0} / 空位 {item.slot_ids?.length || 0}
          </p>
          {item.template_content && (
            <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
              <p className="mb-2 text-xs font-medium text-slate-700">{item.template_title || title}</p>
              {item.template_image_uri && (
                <div className="mb-3 overflow-auto rounded border border-slate-200 bg-white p-2">
                  <img src={item.template_image_uri} alt={item.template_title || title} className="max-w-full" />
                </div>
              )}
              {item.template_html ? (
                <div
                  className="overflow-auto rounded border border-slate-200 bg-white p-2 text-xs text-slate-700"
                  dangerouslySetInnerHTML={{ __html: item.template_html }}
                />
              ) : (
                <p className="whitespace-pre-wrap text-xs leading-6 text-slate-700">{item.template_content}</p>
              )}
            </div>
          )}
          {children.length > 0 && <div className="mt-2 space-y-2">{children}</div>}
        </div>
      )
    })
}

function maxStep(a: Step, b: Step): Step {
  return STEP_ORDER[Math.max(STEP_ORDER.indexOf(a), STEP_ORDER.indexOf(b))]
}

export default function ProjectWorkspace() {
  const { projectId } = useParams<{ projectId: string }>()
  const { currentProject, fetchProject, isLoading, error } = useProjectStore()
  const { messages, sendMessage, isSending } = useChatStore()

  const [currentStep, setCurrentStep] = useState<Step>('upload')
  const [artifactTab, setArtifactTab] = useState<ArtifactTab>('document')

  const [userMessage, setUserMessage] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [isWorking, setIsWorking] = useState(false)
  const [workflowMessage, setWorkflowMessage] = useState<string>('')
  const [workflowError, setWorkflowError] = useState<string>('')

  const [documents, setDocuments] = useState<ProjectDocument[]>([])
  const [selectedDocumentId, setSelectedDocumentId] = useState<string>('')
  const [selectedDocumentContent, setSelectedDocumentContent] = useState<any>(null)

  const [analysisData, setAnalysisData] = useState<AnalysisData | null>(null)
  const [materials, setMaterials] = useState<MaterialItem[]>([])

  const [bidVersionId, setBidVersionId] = useState<string>('')
  const [generatedChapters, setGeneratedChapters] = useState<BidChapter[]>([])

  const [autoGenerateTriggered, setAutoGenerateTriggered] = useState(false)

  const stepStorageKey = projectId ? `project_step_${projectId}` : ''

  const steps: Array<{ key: Step; label: string; icon: any }> = useMemo(
    () => [
      { key: 'upload', label: '上传文件', icon: Upload },
      { key: 'parse', label: 'AI解析', icon: Sparkles },
      { key: 'materials', label: '材料准备', icon: FolderOpen },
      { key: 'generate', label: 'AI生成', icon: ListTree },
      { key: 'edit', label: '对话修改', icon: BookOpen },
    ],
    []
  )

  const getStepIndex = (step: Step) => STEP_ORDER.indexOf(step)

  const persistStep = useCallback(
    (step: Step) => {
      if (!stepStorageKey) return
      localStorage.setItem(stepStorageKey, step)
    },
    [stepStorageKey]
  )

  const updateStep = useCallback(
    (step: Step) => {
      setCurrentStep(step)
      persistStep(step)
    },
    [persistStep]
  )

  const loadDocumentDetail = useCallback(
    async (docId: string) => {
      if (!projectId || !docId) return
      try {
        const res = await documentApi.get(projectId, docId)
        setSelectedDocumentContent(res.data?.parsed_content || null)
      } catch {
        setSelectedDocumentContent(null)
      }
    },
    [projectId]
  )

  const loadBidDetail = useCallback(
    async (bidId: string) => {
      if (!projectId || !bidId) return
      const detailResp = await bidApi.get(projectId, bidId)
      const chapters = (detailResp.data?.content?.chapters || []) as BidChapter[]
      setGeneratedChapters(chapters)
    },
    [projectId]
  )

  const hydrateProject = useCallback(async () => {
    if (!projectId) return

    await fetchProject(projectId)

    const [docRes, matRes, bidRes, analysisRes] = await Promise.all([
      documentApi.list(projectId).catch(() => ({ data: { items: [] } })),
      materialApi.list(projectId).catch(() => ({ data: { items: [] } })),
      bidApi.list(projectId).catch(() => ({ data: { items: [] } })),
      documentApi.analysis(projectId).catch(() => ({ data: null })),
    ])

    const docs = (docRes.data?.items || []) as ProjectDocument[]
    setDocuments(docs)
    const latestDocId = docs[0]?.id || ''
    const latestDocStatus = docs[0]?.status || ''
    if (latestDocId) {
      setSelectedDocumentId(latestDocId)
      await loadDocumentDetail(latestDocId)
    }

    const mList = (matRes.data?.items || []) as MaterialItem[]
    setMaterials(mList)

    const bids = bidRes.data?.items || []
    if (bids.length > 0) {
      const latestBid = bids[0]
      setBidVersionId(latestBid.id)
      await loadBidDetail(latestBid.id)
    }

    const aData = analysisRes.data || null
    setAnalysisData(aData)

    const inferred = inferStepFromData({
      projectStatus: currentProject?.status,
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
  }, [projectId, fetchProject, loadDocumentDetail, loadBidDetail, currentProject?.status, stepStorageKey, updateStep])

  useEffect(() => {
    void hydrateProject()
  }, [hydrateProject])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0])
      setWorkflowError('')
      setWorkflowMessage('')
    }
  }

  const handleUploadAndAnalyze = useCallback(async () => {
    if (!file || !projectId) return

    try {
      setIsWorking(true)
      setWorkflowError('')
      updateStep('upload')
      setWorkflowMessage('正在上传招标文件...')

      const uploadResp = await documentApi.upload(projectId, file)
      const newDocumentId = uploadResp.data?.data?.id || uploadResp.data?.id
      if (!newDocumentId) throw new Error('上传成功但未返回文档ID')

      setSelectedDocumentId(newDocumentId)
      setArtifactTab('document')

      updateStep('parse')
      setWorkflowMessage('正在解析招标文件...')
      await documentApi.analyze(projectId, newDocumentId)

      setWorkflowMessage('解析完成，已进入材料准备阶段。')
      setArtifactTab('analysis')
      updateStep('materials')
      await hydrateProject()
    } catch (err: any) {
      setWorkflowError(err.response?.data?.message || err.message || '上传或解析失败')
    } finally {
      setIsWorking(false)
    }
  }, [file, projectId, updateStep, hydrateProject])

  const handleGenerateBid = useCallback(async () => {
    if (!projectId) return

    try {
      setIsWorking(true)
      setWorkflowError('')
      updateStep('generate')
      setWorkflowMessage('正在生成投标书，请稍候...')

      const generateResp = await bidApi.generate(projectId)
      const newBidVersionId = generateResp.data?.bid_version_id
      if (!newBidVersionId) throw new Error('生成成功但未返回版本ID')

      setBidVersionId(newBidVersionId)
      await loadBidDetail(newBidVersionId)
      setArtifactTab('bid')
      setWorkflowMessage(generateResp.data?.message || '投标书生成完成，可在右侧继续对话优化。')
      updateStep('edit')
      await hydrateProject()
    } catch (err: any) {
      setWorkflowError(err.response?.data?.message || err.message || '生成投标书失败')
      setAutoGenerateTriggered(false)
    } finally {
      setIsWorking(false)
    }
  }, [projectId, updateStep, loadBidDetail, hydrateProject])

  useEffect(() => {
    if (currentStep !== 'generate' || !projectId || bidVersionId || autoGenerateTriggered || isWorking) return
    setAutoGenerateTriggered(true)
    void handleGenerateBid()
  }, [currentStep, projectId, bidVersionId, autoGenerateTriggered, isWorking, handleGenerateBid])

  useEffect(() => {
    if (!projectId) return

    const latestDocumentStatus = normalizeProjectStatus(documents[0]?.status)
    const analysisStatus = normalizeProjectStatus(analysisData?.status)
    const shouldPoll =
      currentStep === 'parse' ||
      latestDocumentStatus === 'processing' ||
      analysisStatus === 'processing'

    if (!shouldPoll) return

    const timer = window.setInterval(() => {
      void hydrateProject()
    }, 4000)

    return () => window.clearInterval(timer)
  }, [projectId, currentStep, documents, analysisData, hydrateProject])

  const handleSendMessage = async () => {
    if (!userMessage.trim() || !projectId) return
    await sendMessage(projectId, userMessage)
    setUserMessage('')
  }

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Loader className="h-8 w-8 animate-spin text-primary" />
      </div>
    )
  }

  if (!currentProject) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="text-center">
          <p className="mb-2 text-gray-700">项目加载失败</p>
          <p className="text-sm text-gray-500">{error || '请返回首页后重试'}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white px-6 py-5">
      <div className="rounded-2xl border border-slate-200 bg-white/90 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">{currentProject.name}</h1>
            <p className="mt-1 text-sm text-slate-500">{currentProject.tender_name || '未命名招标项目'}</p>
          </div>
          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">
            <Clock3 className="h-4 w-4" />
            当前状态：{currentProject.status}
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          {steps.map((step, index) => {
            const Icon = step.icon
            const done = getStepIndex(currentStep) > index
            const active = getStepIndex(currentStep) === index
            return (
              <button
                key={step.key}
                onClick={() => updateStep(step.key)}
                className={`inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm transition ${
                  done
                    ? 'bg-emerald-50 text-emerald-700'
                    : active
                    ? 'bg-primary text-white shadow-sm'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {done ? <CheckCircle className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
                {step.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-5">
        <div className="xl:col-span-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            {workflowMessage && <div className="mb-4 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-700">{workflowMessage}</div>}
            {workflowError && <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{workflowError}</div>}

            {currentStep === 'upload' && (
              <div className="rounded-2xl border-2 border-dashed border-slate-300 p-8 text-center">
                <Upload className="mx-auto mb-3 h-10 w-10 text-slate-400" />
                <h3 className="text-lg font-medium text-slate-900">上传招标书</h3>
                <p className="mt-1 text-sm text-slate-500">支持 PDF、Word 格式，最大 50MB</p>
                <input type="file" accept=".pdf,.docx,.doc" onChange={handleFileChange} className="hidden" id="file-upload" />
                <label htmlFor="file-upload" className="mt-4 inline-block cursor-pointer rounded-xl bg-primary px-4 py-2 text-sm text-white hover:bg-primary/90">
                  选择文件
                </label>
                {file && <p className="mt-3 text-sm text-slate-700">已选择：{file.name}</p>}
                <button
                  onClick={handleUploadAndAnalyze}
                  disabled={!file || isWorking}
                  className="mt-5 w-full rounded-xl bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {isWorking ? '处理中...' : '上传并自动解析'}
                </button>
              </div>
            )}

            {currentStep === 'parse' && (
              <div className="py-14 text-center">
                <Loader className="mx-auto mb-3 h-10 w-10 animate-spin text-primary" />
                <h3 className="text-lg font-medium">AI 解析中</h3>
                <p className="text-sm text-slate-500">完成后会自动进入材料准备</p>
              </div>
            )}

            {currentStep === 'materials' && (
              <div className="py-10">
                <h3 className="text-lg font-medium text-slate-900">材料准备</h3>
                <p className="mt-2 text-sm text-slate-600">右侧可查看待补材料、招标要求与目录框架。确认后进入 AI 生成。</p>
                <button
                  onClick={() => {
                    setAutoGenerateTriggered(false)
                    updateStep('generate')
                  }}
                  className="mt-5 w-full rounded-xl border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50"
                >
                  下一步：开始生成投标书
                </button>
              </div>
            )}

            {currentStep === 'generate' && (
              <div className="py-12 text-center">
                <Loader className="mx-auto mb-3 h-10 w-10 animate-spin text-primary" />
                <p className="text-sm text-slate-600">系统正在生成投标书，右侧可实时查看已生成内容。</p>
                <button
                  onClick={handleGenerateBid}
                  disabled={isWorking}
                  className="mt-4 rounded-xl bg-primary px-4 py-2 text-sm text-white hover:bg-primary/90 disabled:opacity-50"
                >
                  {isWorking ? '生成中...' : '手动重试生成'}
                </button>
              </div>
            )}

            {currentStep === 'edit' && (
              <div>
                <h3 className="text-lg font-medium text-slate-900">对话优化</h3>
                <div className="mt-4 space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  {messages.length === 0 && <p className="text-sm text-slate-500">暂无消息，输入需求开始优化。</p>}
                  {messages.map((msg) => (
                    <div key={msg.id} className={`rounded-xl p-3 text-sm ${msg.role === 'user' ? 'ml-8 bg-primary text-white' : 'mr-8 bg-white text-slate-700'}`}>
                      {msg.content}
                    </div>
                  ))}
                  {isSending && (
                    <div className="mr-8 rounded-xl bg-white p-3 text-sm text-slate-500">
                      <Loader className="h-4 w-4 animate-spin" />
                    </div>
                  )}
                </div>
                <div className="mt-3 flex gap-2">
                  <input
                    type="text"
                    value={userMessage}
                    onChange={(e) => setUserMessage(e.target.value)}
                    placeholder="输入修改要求..."
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  />
                  <button
                    onClick={handleSendMessage}
                    disabled={!userMessage.trim() || isSending}
                    className="rounded-xl bg-primary p-2 text-white hover:bg-primary/90 disabled:opacity-50"
                  >
                    <Send className="h-5 w-5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="xl:col-span-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-base font-medium text-slate-900">过程产物（透明可追溯）</h3>
            <div className="mb-4 flex flex-wrap gap-2">
              {[
                { key: 'document', label: '招标文件' },
                { key: 'analysis', label: '解析结果' },
                { key: 'framework', label: '投标框架' },
                { key: 'materials', label: '待补材料' },
                { key: 'bid', label: '最终投标书' },
              ].map((tab) => (
                <button
                  key={tab.key}
                  onClick={() => setArtifactTab(tab.key as ArtifactTab)}
                  className={`rounded-xl px-3 py-1.5 text-sm ${artifactTab === tab.key ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {artifactTab === 'document' && (
              <div className="space-y-3">
                <div className="rounded-xl border border-slate-200 p-3">
                  <h4 className="mb-2 text-sm font-medium text-slate-800">已上传文档</h4>
                  {documents.length === 0 && <p className="text-sm text-slate-500">暂无文档</p>}
                  {documents.map((doc) => (
                    <button
                      key={doc.id}
                      onClick={() => {
                        setSelectedDocumentId(doc.id)
                        void loadDocumentDetail(doc.id)
                      }}
                      className={`mb-2 flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm ${selectedDocumentId === doc.id ? 'bg-blue-50 text-blue-700' : 'bg-slate-50 text-slate-700 hover:bg-slate-100'}`}
                    >
                      <span>{doc.name}</span>
                      <span className="text-xs">{doc.status}</span>
                    </button>
                  ))}
                </div>
                <div className="max-h-[420px] overflow-auto rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
                  {selectedDocumentContent?.full_text
                    ? selectedDocumentContent.full_text.slice(0, 5000)
                    : '暂无可预览的解析文本'}
                </div>
              </div>
            )}

            {artifactTab === 'analysis' && (
              <div className="space-y-3 text-sm">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <p>项目名：{analysisData?.project_name || currentProject.tender_name || '未识别'}</p>
                  <p>解析状态：{analysisData?.status || currentProject.analysis_status || '未解析'}</p>
                  <p>解析耗时：{analysisData?.analysis_duration || '-'} 秒</p>
                  <p>目录章节数：{analysisData?.bid_directory_framework?.length || 0}</p>
                  <p>模板片段数：{analysisData?.format_templates?.length || 0}</p>
                  <p>待填空位数：{analysisData?.slot_list?.length || 0}</p>
                  <p>工作流状态：{analysisData?.tender_chapter_content?.workflow_trace?.status || 'unknown'}</p>
                  <p>工作流事件数：{analysisData?.tender_chapter_content?.workflow_trace?.events?.length || 0}</p>
                </div>
                <div className="rounded-xl border border-slate-200 p-3">
                  <h4 className="mb-2 font-medium text-slate-800">结构化字段（解析阶段）</h4>
                  {(() => {
                    const profile = analysisData?.tender_chapter_content?.parse_profile || {}
                    const groups = [
                      { key: 'project_basic_info', label: '项目基本信息' },
                      { key: 'tender_org_info', label: '招标人及招标代理信息' },
                      { key: 'registration_info', label: '报名时间及要求' },
                      { key: 'qualification_and_rejection', label: '投标资格及废标项' },
                      { key: 'pricing_and_business_terms', label: '报价要求及商务条款' },
                      { key: 'bid_document_composition', label: '投标文件组成要求' },
                      { key: 'evaluation_requirements', label: '评审要求' },
                      { key: 'signature_seal_and_packaging', label: '签字盖章及封标要求' },
                    ]
                    const fieldLabelMap: Record<string, string> = {
                      project_name: '项目名称',
                      project_no: '项目编号',
                      project_location: '项目地点',
                      tender_method: '招标方式',
                      funding_source_and_status: '资金来源及落实情况',
                      bid_open_time: '开标时间',
                      bid_deadline: '投标截止时间',
                      bid_open_location: '开标地点',
                      bid_submission_location: '投标文件递交地点',
                      tenderer_name: '招标人名称',
                      tenderer_address: '招标人地址',
                      tenderer_contact: '招标人联系方式',
                      agency_name: '招标代理名称',
                      agency_address: '招标代理地址',
                      agency_contact: '招标代理联系方式',
                      bid_bond_amount: '投标保证金金额',
                      agency_fee: '招标代理费',
                      registration_deadline: '报名/递交截止时间',
                      registration_requirements: '报名/文件获取要求',
                      bidder_qualification_requirements: '投标资格要求',
                      deviation_requirements: '偏离要求',
                      rejection_conditions: '废标/否决项',
                      pricing_requirements: '报价要求',
                      business_terms: '商务条款',
                      composition_form: '投标文件组成形式',
                      has_bid_directory_or_chapter_template: '是否给出投标文件格式/目录',
                      format_chapter_location: '投标文件格式所在章节',
                      scoring_summary: '评审规则摘要',
                      signature_and_seal_requirements: '签字盖章要求',
                      packaging_and_sealing_requirements: '封标密封要求',
                    }

                    if (Object.keys(profile).length === 0) {
                      return <p className="text-slate-500">暂无结构化字段数据（请重新执行解析）。</p>
                    }

                    const renderObject = (obj: Record<string, any>) => {
                      return Object.entries(obj || {}).map(([fieldKey, fieldValue]) => {
                        const fieldLabel = fieldLabelMap[fieldKey] || fieldKey
                        if (Array.isArray(fieldValue)) {
                          return (
                            <div key={fieldKey} className="mb-2 rounded-lg bg-slate-50 p-2">
                              <p className="text-xs font-medium text-slate-700">{fieldLabel}</p>
                              {fieldValue.length === 0 ? (
                                <p className="mt-1 text-xs text-slate-400">未识别</p>
                              ) : (
                                <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">
                                  {fieldValue.slice(0, 6).map((item, idx) => <li key={`${fieldKey}-${idx}`}>{String(item)}</li>)}
                                </ul>
                              )}
                            </div>
                          )
                        }

                        if (fieldValue && typeof fieldValue === 'object' && 'value' in fieldValue) {
                          const val = fieldValue.value
                          const evidence = fieldValue.evidence
                          const displayVal = typeof val === 'boolean' ? (val ? '是' : '否') : val
                          return (
                            <div key={fieldKey} className="mb-2 rounded-lg bg-slate-50 p-2">
                              <p className="text-xs font-medium text-slate-700">{fieldLabel}</p>
                              <p className={`mt-1 text-xs ${displayVal ? 'text-slate-700' : 'text-slate-400'}`}>{displayVal ? String(displayVal) : '未识别'}</p>
                              {evidence && <p className="mt-1 text-[11px] text-slate-500">证据：{String(evidence).slice(0, 120)}</p>}
                            </div>
                          )
                        }

                        if (fieldValue && typeof fieldValue === 'object') {
                          return (
                            <div key={fieldKey} className="mb-2 rounded-lg border border-slate-200 p-2">
                              <p className="mb-1 text-xs font-medium text-slate-700">{fieldLabel}</p>
                              {renderObject(fieldValue)}
                            </div>
                          )
                        }

                        return (
                          <div key={fieldKey} className="mb-2 rounded-lg bg-slate-50 p-2">
                            <p className="text-xs font-medium text-slate-700">{fieldLabel}</p>
                            <p className="mt-1 text-xs text-slate-600">{fieldValue ? String(fieldValue) : '未识别'}</p>
                          </div>
                        )
                      })
                    }

                    return (
                      <div className="space-y-3">
                        {groups.map((group) => (
                          <div key={group.key} className="rounded-lg border border-slate-200 p-2">
                            <p className="mb-2 text-xs font-semibold text-slate-800">{group.label}</p>
                            {renderObject((profile as any)[group.key] || {})}
                          </div>
                        ))}
                      </div>
                    )
                  })()}
                </div>
                <div className="rounded-xl border border-slate-200 p-3">
                  <h4 className="mb-2 font-medium text-slate-800">关键要求</h4>
                  {(analysisData?.key_requirements || []).slice(0, 6).map((group, idx) => (
                    <div key={idx} className="mb-2 rounded-lg bg-slate-50 p-2">
                      <p className="font-medium">{group.category || `分类${idx + 1}`}</p>
                      <ul className="mt-1 list-disc pl-5 text-slate-600">
                        {(group.requirements || []).slice(0, 4).map((req, i) => <li key={i}>{req}</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {artifactTab === 'framework' && (
              <div className="space-y-3 rounded-xl border border-slate-200 p-3 text-sm">
                <div>
                  <h4 className="mb-2 font-medium text-slate-800">目录框架</h4>
                  {(() => {
                    const chapterNodes =
                      analysisData?.tender_chapter_content?.slot_material_stage?.chapter_nodes ||
                      analysisData?.tender_chapter_content?.framework_stage?.chapter_nodes ||
                      analysisData?.bid_directory_framework ||
                      []
                    const descriptions = analysisData?.tender_chapter_content?.framework_stage?.chapter_descriptions || []
                    const descriptionMap = new Map<string, string>(
                      descriptions
                        .filter((item) => Boolean(item.chapter_uid || item.chapter))
                        .map((item) => [String(item.chapter_uid || item.chapter), item.description || '']),
                    )
                    if (chapterNodes.length === 0) return <p className="text-slate-500">暂无目录框架</p>
                    return <div className="space-y-2">{renderFrameworkNodes(chapterNodes as any[], descriptionMap)}</div>
                  })()}
                </div>

                <div>
                  <h4 className="mb-2 font-medium text-slate-800">待填空位</h4>
                  {(
                    analysisData?.tender_chapter_content?.slot_material_stage?.slot_list ||
                    analysisData?.slot_list ||
                    []
                  ).length === 0 && <p className="text-slate-500">暂无空位清单</p>}
                  {(
                    analysisData?.tender_chapter_content?.slot_material_stage?.slot_list ||
                    analysisData?.slot_list ||
                    []
                  ).slice(0, 30).map((slot, idx) => (
                    <div key={idx} className="mb-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                      <p className="font-medium">{slot.chapter || '未归类章节'}</p>
                      <p>{slot.label || '未识别空位'}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {artifactTab === 'materials' && (
              <div className="space-y-2 rounded-xl border border-slate-200 p-3 text-sm">
                {materials.length === 0 && <p className="text-slate-500">当前项目暂无待补材料。</p>}
                {materials.map((item) => (
                  <div key={item.id} className="rounded-lg bg-slate-50 px-3 py-2">
                    <div className="flex items-center justify-between">
                      <p className="font-medium text-slate-800">{item.name}</p>
                      <span className="text-xs text-slate-500">{item.status}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{item.category} / {item.material_type}</p>
                    {item.description && <p className="mt-1 text-slate-600">{item.description}</p>}
                  </div>
                ))}
              </div>
            )}

            {artifactTab === 'bid' && (
              <div className="space-y-3">
                <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">当前版本：{bidVersionId || '暂无'}</div>
                <div className="max-h-[460px] space-y-3 overflow-auto rounded-xl border border-slate-200 p-3">
                  {generatedChapters.length === 0 && <p className="text-sm text-slate-500">暂无投标书内容</p>}
                  {generatedChapters.map((chapter) => (
                    <div key={chapter.id} className="rounded-xl border border-slate-200 bg-white p-3">
                      <h4 className="font-medium text-slate-900">{chapter.title || chapter.chapter || chapter.id}</h4>
                      <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{chapter.content || '暂无内容'}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
