import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useProjectStore } from '@/stores/projectStore'
import { useChatStore } from '@/stores/chatStore'
import { Upload, FileText, Send, CheckCircle, Loader } from 'lucide-react'

type Step = 'upload' | 'parse' | 'materials' | 'generate' | 'edit'

export default function ProjectWorkspace() {
  const { projectId } = useParams<{ projectId: string }>()
  const { currentProject, fetchProject, isLoading } = useProjectStore()
  const { messages, sendMessage, isSending } = useChatStore()
  const [currentStep, setCurrentStep] = useState<Step>('upload')
  const [userMessage, setUserMessage] = useState('')
  const [file, setFile] = useState<File | null>(null)

  useEffect(() => {
    if (projectId) {
      fetchProject(projectId)
    }
  }, [projectId, fetchProject])

  const steps: { key: Step; label: string }[] = [
    { key: 'upload', label: '上传文件' },
    { key: 'parse', label: 'AI解析' },
    { key: 'materials', label: '材料准备' },
    { key: 'generate', label: 'AI生成' },
    { key: 'edit', label: '对话修改' },
  ]

  const getStepIndex = (step: Step) => steps.findIndex(s => s.key === step)

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0])
    }
  }

  const handleSendMessage = async () => {
    if (!userMessage.trim() || !projectId) return
    await sendMessage(projectId, userMessage)
    setUserMessage('')
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSendMessage()
    }
  }

  if (isLoading || !currentProject) {
    return (
      <div className="flex items-center justify-center h-screen">
        <Loader className="w-8 h-8 animate-spin text-primary" />
      </div>
    )
  }

  return (
    <div className="h-screen flex flex-col">
      {/* Header */}
      <div className="border-b px-6 py-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold">{currentProject.name}</h1>
            <p className="text-sm text-gray-600">
              {currentProject.tender_name || '未命名项目'}
            </p>
          </div>
        </div>

        {/* 步骤条 */}
        <div className="flex items-center mt-4">
          {steps.map((step, index) => (
            <div key={step.key} className="flex items-center">
              <button
                onClick={() => setCurrentStep(step.key)}
                className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-sm ${
                  getStepIndex(currentStep) >= index
                    ? 'bg-primary text-white'
                    : 'bg-gray-100 text-gray-600'
                }`}
              >
                {getStepIndex(currentStep) > index ? (
                  <CheckCircle className="w-4 h-4" />
                ) : (
                  <span className="w-4 h-4 text-center">{index + 1}</span>
                )}
                {step.label}
              </button>
              {index < steps.length - 1 && (
                <div className="w-8 h-0.5 bg-gray-300 mx-2" />
              )}
            </div>
          ))}
        </div>
      </div>

      {/* 主内容区 */}
      <div className="flex-1 flex overflow-hidden">
        {/* 左侧工作区 */}
        <div className="flex-1 p-6 overflow-auto">
          {currentStep === 'upload' && (
            <div className="border-2 border-dashed rounded-lg p-12 text-center">
              <Upload className="w-12 h-12 text-gray-400 mx-auto mb-4" />
              <h3 className="text-lg font-medium mb-2">上传招标书</h3>
              <p className="text-gray-600 mb-4">支持 PDF、Word 格式，最大 50MB</p>
              <input
                type="file"
                accept=".pdf,.docx,.doc"
                onChange={handleFileChange}
                className="hidden"
                id="file-upload"
              />
              <label
                htmlFor="file-upload"
                className="inline-block px-4 py-2 bg-primary text-white rounded-lg cursor-pointer hover:bg-primary/90"
              >
                选择文件
              </label>
              {file && (
                <div className="mt-4 p-3 bg-gray-50 rounded-lg inline-block">
                  <FileText className="w-5 h-5 inline-block mr-2" />
                  {file.name}
                </div>
              )}
            </div>
          )}

          {currentStep === 'parse' && (
            <div className="text-center py-12">
              <Loader className="w-12 h-12 text-primary mx-auto mb-4 animate-spin" />
              <h3 className="text-lg font-medium mb-2">AI 正在解析招标书</h3>
              <p className="text-gray-600">请稍候...</p>
            </div>
          )}

          {currentStep === 'materials' && (
            <div className="text-center py-12">
              <h3 className="text-lg font-medium mb-2">材料准备</h3>
              <p className="text-gray-600">请上传或填写以下材料</p>
            </div>
          )}

          {currentStep === 'generate' && (
            <div className="text-center py-12">
              <button className="px-6 py-3 bg-primary text-white rounded-lg hover:bg-primary/90">
                开始生成投标书
              </button>
            </div>
          )}

          {currentStep === 'edit' && (
            <div className="h-full flex flex-col">
              <h3 className="text-lg font-medium mb-4">投标书内容</h3>
              <div className="flex-1 border rounded-lg p-4 overflow-auto bg-gray-50">
                <p className="text-gray-500 text-center mt-12">
                  投标书生成后将在此显示内容
                </p>
              </div>
            </div>
          )}
        </div>

        {/* 右侧面板 */}
        {currentStep === 'edit' && (
          <div className="w-96 border-l flex flex-col bg-white">
            <div className="p-4 border-b">
              <h3 className="font-medium">AI 对话</h3>
            </div>
            
            {/* 消息列表 */}
            <div className="flex-1 overflow-auto p-4 space-y-4">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`${
                    msg.role === 'user' ? 'ml-8' : 'mr-8'
                  }`}
                >
                  <div
                    className={`p-3 rounded-lg ${
                      msg.role === 'user'
                        ? 'bg-primary text-white'
                        : 'bg-gray-100'
                    }`}
                  >
                    {msg.content}
                  </div>
                </div>
              ))}
              {isSending && (
                <div className="mr-8">
                  <div className="bg-gray-100 p-3 rounded-lg">
                    <Loader className="w-4 h-4 animate-spin" />
                  </div>
                </div>
              )}
            </div>

            {/* 输入框 */}
            <div className="p-4 border-t">
              <div className="flex gap-2">
                <input
                  type="text"
                  value={userMessage}
                  onChange={(e) => setUserMessage(e.target.value)}
                  onKeyPress={handleKeyPress}
                  placeholder="输入您的修改要求..."
                  className="flex-1 px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <button
                  onClick={handleSendMessage}
                  disabled={!userMessage.trim() || isSending}
                  className="p-2 bg-primary text-white rounded-lg hover:bg-primary/90 disabled:opacity-50"
                >
                  <Send className="w-5 h-5" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
