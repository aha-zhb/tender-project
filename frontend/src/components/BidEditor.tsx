/**
 * 投标书编辑器组件
 * 章节预览、编辑、导出功能
 */
import React, { useEffect, useState } from 'react';
import { 
  FileText, 
  Download, 
  Edit3, 
  Save, 
  Check,
  ChevronDown,
  ChevronRight,
  RefreshCw,
  AlertTriangle
} from 'lucide-react';
import { apiCompat as api } from '../lib/api';

interface Chapter {
  id: string;
  name: string;
  type: string;
  status: 'pending' | 'generating' | 'completed' | 'error';
  content?: string;
  quality_score?: number;
  word_count?: number;
}

interface BidEditorProps {
  projectId: string;
  bidId: string;
  onChapterSelect?: (chapter: Chapter) => void;
}

export const BidEditor: React.FC<BidEditorProps> = ({
  projectId,
  bidId,
  onChapterSelect,
}) => {
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [selectedChapter, setSelectedChapter] = useState<Chapter | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [editContent, setEditContent] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [expandedChapters, setExpandedChapters] = useState<Set<string>>(new Set());

  useEffect(() => {
    loadChapters();
  }, [projectId, bidId]);

  const loadChapters = async () => {
    setIsLoading(true);
    try {
      const data = await api.getBidChapters(bidId);
      setChapters(data.chapters || []);
    } catch (error) {
      console.error('加载章节失败:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleChapterClick = (chapter: Chapter) => {
    setSelectedChapter(chapter);
    setEditContent(chapter.content || '');
    setIsEditing(false);
    onChapterSelect?.(chapter);
  };

  const toggleExpand = (chapterId: string) => {
    setExpandedChapters((prev: Set<string>) => {
      const next = new Set(prev);
      if (next.has(chapterId)) {
        next.delete(chapterId);
      } else {
        next.add(chapterId);
      }
      return next;
    });
  };

  const handleSave = async () => {
    if (!selectedChapter) return;

    try {
      await api.updateChapter({
        bid_id: bidId,
        chapter_id: selectedChapter.id,
        content: editContent,
      });

      setChapters((prev: Chapter[]) =>
        prev.map((c: Chapter) =>
          c.id === selectedChapter.id
            ? { ...c, content: editContent }
            : c
        )
      );
      setSelectedChapter((prev: Chapter | null) => prev ? { ...prev, content: editContent } : null);
      setIsEditing(false);
    } catch (error) {
      console.error('保存失败:', error);
    }
  };

  const handleRegenerate = async (chapter: Chapter) => {
    try {
      setChapters((prev: Chapter[]) =>
        prev.map((c: Chapter) =>
          c.id === chapter.id ? { ...c, status: 'generating' } : c
        )
      );

      await api.regenerateChapter({
        bid_id: bidId,
        chapter_id: chapter.id,
      });

      // 轮询状态
      const pollStatus = async () => {
        const data = await api.getBidChapters(bidId);
        const updated = data.chapters?.find((c: Chapter) => c.id === chapter.id);
        if (updated?.status === 'generating') {
          setTimeout(pollStatus, 2000);
        } else if (updated) {
          setChapters((prev: Chapter[]) =>
            prev.map((c: Chapter) => c.id === chapter.id ? updated : c)
          );
        }
      };

      setTimeout(pollStatus, 2000);
    } catch (error) {
      console.error('重新生成失败:', error);
    }
  };

  const handleExport = async (format: 'docx' | 'pdf') => {
    try {
      const blob = await api.exportBid({ bid_id: bidId, format });
      
      // 下载文件
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `投标书_${bidId}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error('导出失败:', error);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <Check className="h-4 w-4 text-green-500" />;
      case 'generating':
        return <RefreshCw className="h-4 w-4 animate-spin text-blue-500" />;
      case 'error':
        return <AlertTriangle className="h-4 w-4 text-red-500" />;
      default:
        return <FileText className="h-4 w-4 text-gray-400" />;
    }
  };

  const getTypeColor = (type: string) => {
    const colors: Record<string, string> = {
      cover: 'bg-purple-100 text-purple-800',
      declaration: 'bg-blue-100 text-blue-800',
      table: 'bg-yellow-100 text-yellow-800',
      response: 'bg-green-100 text-green-800',
      technical: 'bg-indigo-100 text-indigo-800',
    };
    return colors[type] || 'bg-gray-100 text-gray-800';
  };

  // 按类型分组章节
  const groupedChapters = chapters.reduce((acc: Record<string, Chapter[]>, chapter: Chapter) => {
    const type = chapter.type || 'other';
    if (!acc[type]) acc[type] = [];
    acc[type].push(chapter);
    return acc;
  }, {} as Record<string, Chapter[]>);

  const typeNames: Record<string, string> = {
    cover: '封面目录',
    declaration: '声明类',
    table: '表格类',
    response: '响应类',
    technical: '技术方案',
  };

  return (
    <div className="flex h-full">
      {/* 左侧章节列表 */}
      <div className="w-72 border-r bg-gray-50 flex flex-col">
        <div className="p-4 border-b bg-white">
          <h3 className="font-medium text-gray-900">投标书章节</h3>
          <p className="text-sm text-gray-500 mt-1">
            {chapters.filter(c => c.status === 'completed').length} / {chapters.length} 已完成
          </p>
        </div>

        <div className="flex-1 overflow-y-auto">
          {isLoading ? (
            <div className="p-4 text-center text-gray-500">加载中...</div>
          ) : (
            Object.entries(groupedChapters).map(([type, items]: [string, Chapter[]]) => (
              <div key={type} className="border-b">
                <button
                  onClick={() => toggleExpand(type)}
                  className="w-full flex items-center justify-between p-3 hover:bg-gray-100"
                >
                  <span className="font-medium text-sm text-gray-700">
                    {typeNames[type] || type}
                  </span>
                  {expandedChapters.has(type) ? (
                    <ChevronDown className="h-4 w-4 text-gray-500" />
                  ) : (
                    <ChevronRight className="h-4 w-4 text-gray-500" />
                  )}
                </button>
                {expandedChapters.has(type) && (
                  <div className="bg-white">
                    {items.map((chapter: Chapter) => (
                      <button
                        key={chapter.id}
                        onClick={() => handleChapterClick(chapter)}
                        className={`w-full flex items-center justify-between p-3 pl-6 hover:bg-gray-50 ${
                          selectedChapter?.id === chapter.id ? 'bg-blue-50' : ''
                        }`}
                      >
                        <div className="flex items-center space-x-2">
                          {getStatusIcon(chapter.status)}
                          <span className="text-sm text-gray-700">
                            {chapter.name}
                          </span>
                        </div>
                        {chapter.quality_score && (
                          <span
                            className={`text-xs px-2 py-0.5 rounded ${
                              chapter.quality_score >= 0.8
                                ? 'bg-green-100 text-green-800'
                                : 'bg-yellow-100 text-yellow-800'
                            }`}
                          >
                            {Math.round(chapter.quality_score * 100)}%
                          </span>
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        {/* 导出按钮 */}
        <div className="p-4 border-t bg-white space-y-2">
          <button
            onClick={() => handleExport('docx')}
            className="w-full flex items-center justify-center space-x-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
          >
            <Download className="h-4 w-4" />
            <span>导出 Word</span>
          </button>
          <button
            onClick={() => handleExport('pdf')}
            className="w-full flex items-center justify-center space-x-2 px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            <Download className="h-4 w-4" />
            <span>导出 PDF</span>
          </button>
        </div>
      </div>

      {/* 右侧内容区 */}
      <div className="flex-1 flex flex-col bg-white">
        {selectedChapter ? (
          <>
            {/* 章节标题栏 */}
            <div className="flex items-center justify-between px-6 py-4 border-b">
              <div>
                <h2 className="text-lg font-medium text-gray-900">
                  {selectedChapter.name}
                </h2>
                <div className="flex items-center space-x-4 mt-1">
                  <span
                    className={`text-xs px-2 py-1 rounded ${getTypeColor(selectedChapter.type)}`}
                  >
                    {typeNames[selectedChapter.type] || selectedChapter.type}
                  </span>
                  {selectedChapter.word_count && (
                    <span className="text-xs text-gray-500">
                      {selectedChapter.word_count} 字
                    </span>
                  )}
                  {selectedChapter.quality_score && (
                    <span className="text-xs text-gray-500">
                      质量评分: {Math.round(selectedChapter.quality_score * 100)}%
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center space-x-2">
                {isEditing ? (
                  <>
                    <button
                      onClick={handleSave}
                      className="flex items-center space-x-1 px-3 py-1.5 bg-green-600 text-white rounded hover:bg-green-700"
                    >
                      <Save className="h-4 w-4" />
                      <span>保存</span>
                    </button>
                    <button
                      onClick={() => {
                        setIsEditing(false);
                        setEditContent(selectedChapter.content || '');
                      }}
                      className="px-3 py-1.5 border rounded hover:bg-gray-50"
                    >
                      取消
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      onClick={() => setIsEditing(true)}
                      className="flex items-center space-x-1 px-3 py-1.5 border rounded hover:bg-gray-50"
                    >
                      <Edit3 className="h-4 w-4" />
                      <span>编辑</span>
                    </button>
                    <button
                      onClick={() => handleRegenerate(selectedChapter)}
                      className="flex items-center space-x-1 px-3 py-1.5 border rounded hover:bg-gray-50"
                    >
                      <RefreshCw className="h-4 w-4" />
                      <span>重新生成</span>
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* 内容区 */}
            <div className="flex-1 overflow-y-auto p-6">
              {isEditing ? (
                <textarea
                  value={editContent}
                  onChange={e => setEditContent(e.target.value)}
                  className="w-full h-full p-4 border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder="在此编辑内容..."
                />
              ) : selectedChapter.content ? (
                <div className="prose max-w-none">
                  {selectedChapter.content.split('\n').map((line: string, i: number) => (
                    <p key={i} className="mb-2">
                      {line || <br />}
                    </p>
                  ))}
                </div>
              ) : selectedChapter.status === 'generating' ? (
                <div className="flex items-center justify-center h-full text-gray-500">
                  <RefreshCw className="h-6 w-6 animate-spin mr-2" />
                  正在生成内容...
                </div>
              ) : (
                <div className="flex items-center justify-center h-full text-gray-500">
                  <AlertTriangle className="h-6 w-6 mr-2" />
                  该章节尚未生成
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="flex-1 flex items-center justify-center text-gray-500">
            <div className="text-center">
              <FileText className="h-16 w-16 mx-auto mb-4 text-gray-300" />
              <p>选择一个章节查看内容</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default BidEditor;
