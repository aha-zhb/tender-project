import { useEffect, useState } from 'react'
import { knowledgeApi } from '@/lib/api'
import { Plus, Search, FileText, Folder, Tag } from 'lucide-react'

interface KnowledgeItem {
  id: string
  category: string
  title: string
  content: string
  tags?: string[]
  created_at: string
}

const defaultCategories = ['资质证书', '业绩案例', '技术方案', '其他']

export default function KnowledgePage() {
  const [items, setItems] = useState<KnowledgeItem[]>([])
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [newItem, setNewItem] = useState({
    category: '资质证书',
    title: '',
    content: '',
    tags: '',
  })

  useEffect(() => {
    fetchItems()
  }, [selectedCategory])

  const fetchItems = async () => {
    setIsLoading(true)
    try {
      const response = await knowledgeApi.list(selectedCategory || undefined)
      setItems(response.data.items)
    } catch (error) {
      console.error('获取知识库失败', error)
    } finally {
      setIsLoading(false)
    }
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await knowledgeApi.create({
        ...newItem,
        tags: newItem.tags ? newItem.tags.split(',').map(t => t.trim()) : undefined,
      })
      setShowCreateModal(false)
      setNewItem({ category: '资质证书', title: '', content: '', tags: '' })
      fetchItems()
    } catch (error) {
      console.error('创建失败', error)
    }
  }

  const filteredItems = items.filter(item => 
    !searchQuery || 
    item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
    item.content.toLowerCase().includes(searchQuery.toLowerCase())
  )

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">知识库</h1>
        <button
          onClick={() => setShowCreateModal(true)}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg hover:bg-primary/90"
        >
          <Plus className="w-5 h-5" />
          添加知识
        </button>
      </div>

      <div className="flex gap-6">
        {/* 侧边栏 */}
        <div className="w-64">
          <div className="bg-white rounded-lg border p-4">
            <h3 className="font-medium mb-3">分类</h3>
            <div className="space-y-1">
              <button
                onClick={() => setSelectedCategory(null)}
                className={`w-full text-left px-3 py-2 rounded-lg ${
                  !selectedCategory ? 'bg-primary/10 text-primary' : 'hover:bg-gray-100'
                }`}
              >
                <Folder className="w-4 h-4 inline-block mr-2" />
                全部
              </button>
              {defaultCategories.map(category => (
                <button
                  key={category}
                  onClick={() => setSelectedCategory(category)}
                  className={`w-full text-left px-3 py-2 rounded-lg ${
                    selectedCategory === category ? 'bg-primary/10 text-primary' : 'hover:bg-gray-100'
                  }`}
                >
                  <Folder className="w-4 h-4 inline-block mr-2" />
                  {category}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* 主内容 */}
        <div className="flex-1">
          {/* 搜索 */}
          <div className="mb-4 relative">
            <Search className="w-5 h-5 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索知识库..."
              className="w-full pl-10 pr-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>

          {/* 列表 */}
          {isLoading ? (
            <div className="text-center py-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary mx-auto"></div>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="text-center py-12 bg-white rounded-lg border">
              <FileText className="w-12 h-12 text-gray-400 mx-auto mb-4" />
              <h3 className="text-lg font-medium">暂无知识条目</h3>
              <p className="text-gray-600 mt-1">添加您的第一个知识条目</p>
            </div>
          ) : (
            <div className="space-y-4">
              {filteredItems.map(item => (
                <div key={item.id} className="bg-white rounded-lg border p-4 hover:shadow-md transition-shadow">
                  <div className="flex justify-between items-start">
                    <div>
                      <h3 className="font-medium">{item.title}</h3>
                      <p className="text-sm text-gray-600 mt-1 line-clamp-2">{item.content}</p>
                    </div>
                    <span className="px-2 py-1 bg-gray-100 text-xs rounded">
                      {item.category}
                    </span>
                  </div>
                  {item.tags && item.tags.length > 0 && (
                    <div className="flex gap-1 mt-3">
                      {item.tags.map((tag, i) => (
                        <span key={i} className="flex items-center gap-1 px-2 py-0.5 bg-primary/10 text-primary text-xs rounded">
                          <Tag className="w-3 h-3" />
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 创建弹窗 */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-lg">
            <h2 className="text-xl font-bold mb-4">添加知识</h2>
            <form onSubmit={handleCreate}>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">分类</label>
                <select
                  value={newItem.category}
                  onChange={(e) => setNewItem({ ...newItem, category: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  {defaultCategories.map(cat => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">标题</label>
                <input
                  type="text"
                  required
                  value={newItem.title}
                  onChange={(e) => setNewItem({ ...newItem, title: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">内容</label>
                <textarea
                  required
                  value={newItem.content}
                  onChange={(e) => setNewItem({ ...newItem, content: e.target.value })}
                  rows={4}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">标签（逗号分隔）</label>
                <input
                  type="text"
                  value={newItem.tags}
                  onChange={(e) => setNewItem({ ...newItem, tags: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder="标签1, 标签2"
                />
              </div>
              <div className="flex gap-3 justify-end">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg"
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-primary text-white rounded-lg hover:bg-primary/90"
                >
                  保存
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
