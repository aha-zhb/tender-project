import { useEffect } from 'react'
import { useProjectStore } from '@/stores/projectStore'

export default function DashboardPage() {
  const { projects, total, fetchProjects } = useProjectStore()

  useEffect(() => {
    fetchProjects()
  }, [fetchProjects])

  const completedCount = projects.filter(p => p.status === 'completed').length
  const generatingCount = projects.filter(p => p.status === 'generating').length
  const analyzingCount = projects.filter(p => p.status === 'analyzing' || p.status === 'analyzed').length

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <h1 className="text-2xl font-bold mb-8">数据概览</h1>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <div className="bg-white p-6 rounded-lg border">
          <div className="text-3xl font-bold text-primary">{total}</div>
          <div className="text-gray-600 mt-1">总项目数</div>
        </div>
        <div className="bg-white p-6 rounded-lg border">
          <div className="text-3xl font-bold text-green-600">{completedCount}</div>
          <div className="text-gray-600 mt-1">已完成</div>
        </div>
        <div className="bg-white p-6 rounded-lg border">
          <div className="text-3xl font-bold text-blue-600">{generatingCount}</div>
          <div className="text-gray-600 mt-1">生成中</div>
        </div>
        <div className="bg-white p-6 rounded-lg border">
          <div className="text-3xl font-bold text-yellow-600">{analyzingCount}</div>
          <div className="text-gray-600 mt-1">解析中</div>
        </div>
      </div>

      <div className="bg-white rounded-lg border p-6">
        <h2 className="text-lg font-semibold mb-4">快速开始</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="p-4 border rounded-lg hover:shadow-md transition-shadow cursor-pointer">
            <div className="font-medium mb-2">1. 上传招标书</div>
            <div className="text-sm text-gray-600">上传PDF或Word格式的招标书文件</div>
          </div>
          <div className="p-4 border rounded-lg hover:shadow-md transition-shadow cursor-pointer">
            <div className="font-medium mb-2">2. AI智能解析</div>
            <div className="text-sm text-gray-600">自动提取目录、模板、材料清单</div>
          </div>
          <div className="p-4 border rounded-lg hover:shadow-md transition-shadow cursor-pointer">
            <div className="font-medium mb-2">3. 生成投标书</div>
            <div className="text-sm text-gray-600">AI自动生成完整投标书内容</div>
          </div>
        </div>
      </div>
    </div>
  )
}
