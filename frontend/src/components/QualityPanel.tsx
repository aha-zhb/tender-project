/**
 * 质量检查面板组件
 * 显示投标书质量评分和改进建议
 */
import React, { useState, useEffect } from 'react';
import { 
  CheckCircle, 
  AlertTriangle, 
  XCircle, 
  RefreshCw,
  ArrowRight,
  ChevronDown,
  ChevronUp
} from 'lucide-react';
import { apiCompat as api } from '../lib/api';

interface QualityIssue {
  category: string;
  severity: 'high' | 'medium' | 'low';
  description: string;
  suggestion: string;
  chapter_id?: string;
}

interface QualityReport {
  overall_score: number;
  completeness: number;
  consistency: number;
  compliance: number;
  issues: QualityIssue[];
  recommendations: string[];
}

interface QualityPanelProps {
  bidId: string;
  onRefresh?: () => void;
}

export const QualityPanel: React.FC<QualityPanelProps> = ({
  bidId,
  onRefresh,
}) => {
  const [report, setReport] = useState<QualityReport | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [expandedIssues, setExpandedIssues] = useState<Set<number>>(new Set());

  useEffect(() => {
    loadQualityReport();
  }, [bidId]);

  const loadQualityReport = async () => {
    setIsLoading(true);
    try {
      const data = await api.checkQuality(bidId);
      setReport(data);
    } catch (error) {
      console.error('加载质量报告失败:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const toggleIssue = (index: number) => {
    setExpandedIssues(prev => {
      const next = new Set(prev);
      if (next.has(index)) {
        next.delete(index);
      } else {
        next.add(index);
      }
      return next;
    });
  };

  const getScoreColor = (score: number) => {
    if (score >= 0.8) return 'text-green-600';
    if (score >= 0.6) return 'text-yellow-600';
    return 'text-red-600';
  };

  const getScoreBgColor = (score: number) => {
    if (score >= 0.8) return 'bg-green-100';
    if (score >= 0.6) return 'bg-yellow-100';
    return 'bg-red-100';
  };

  const getSeverityIcon = (severity: string) => {
    switch (severity) {
      case 'high':
        return <XCircle className="h-5 w-5 text-red-500" />;
      case 'medium':
        return <AlertTriangle className="h-5 w-5 text-yellow-500" />;
      default:
        return <CheckCircle className="h-5 w-5 text-blue-500" />;
    }
  };

  const scoreCategories = report ? [
    { name: '完整性', score: report.completeness, description: '章节是否齐全' },
    { name: '一致性', score: report.consistency, description: '内容是否一致' },
    { name: '合规性', score: report.compliance, description: '是否符合要求' },
  ] : [];

  return (
    <div className="bg-white rounded-lg shadow p-6">
      {/* 标题栏 */}
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-medium text-gray-900">质量检查</h3>
        <button
          onClick={() => {
            loadQualityReport();
            onRefresh?.();
          }}
          disabled={isLoading}
          className="flex items-center space-x-1 px-3 py-1.5 border rounded hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
          <span>重新检查</span>
        </button>
      </div>

      {isLoading && !report ? (
        <div className="text-center py-8 text-gray-500">
          <RefreshCw className="h-8 w-8 mx-auto mb-2 animate-spin" />
          <p>正在检查质量...</p>
        </div>
      ) : report ? (
        <>
          {/* 总体评分 */}
          <div className="mb-8">
            <div className="flex items-center justify-center mb-4">
              <div className={`relative w-32 h-32 ${getScoreBgColor(report.overall_score)} rounded-full flex items-center justify-center`}>
                <span className={`text-4xl font-bold ${getScoreColor(report.overall_score)}`}>
                  {Math.round(report.overall_score * 100)}
                </span>
                <span className="absolute text-sm text-gray-500 bottom-4">分</span>
              </div>
            </div>
            <p className="text-center text-gray-600">
              {report.overall_score >= 0.8
                ? '质量良好，符合投标要求'
                : report.overall_score >= 0.6
                ? '质量一般，建议优化'
                : '质量较差，需要修改'}
            </p>
          </div>

          {/* 分类评分 */}
          <div className="grid grid-cols-3 gap-4 mb-8">
            {scoreCategories.map(cat => (
              <div key={cat.name} className="text-center p-4 bg-gray-50 rounded-lg">
                <div className="text-2xl font-bold mb-1">
                  <span className={getScoreColor(cat.score)}>
                    {Math.round(cat.score * 100)}
                  </span>
                </div>
                <div className="text-sm font-medium text-gray-700">{cat.name}</div>
                <div className="text-xs text-gray-500 mt-1">{cat.description}</div>
              </div>
            ))}
          </div>

          {/* 问题列表 */}
          {report.issues.length > 0 && (
            <div className="mb-8">
              <h4 className="font-medium text-gray-900 mb-4">
                发现问题 ({report.issues.length})
              </h4>
              <div className="space-y-2">
                {report.issues.map((issue, index) => (
                  <div
                    key={index}
                    className="border rounded-lg overflow-hidden"
                  >
                    <button
                      onClick={() => toggleIssue(index)}
                      className="w-full flex items-center justify-between p-4 hover:bg-gray-50"
                    >
                      <div className="flex items-center space-x-3">
                        {getSeverityIcon(issue.severity)}
                        <div className="text-left">
                          <div className="font-medium text-gray-900">
                            {issue.category}
                          </div>
                          <div className="text-sm text-gray-500">
                            {issue.description}
                          </div>
                        </div>
                      </div>
                      {expandedIssues.has(index) ? (
                        <ChevronUp className="h-5 w-5 text-gray-400" />
                      ) : (
                        <ChevronDown className="h-5 w-5 text-gray-400" />
                      )}
                    </button>
                    {expandedIssues.has(index) && (
                      <div className="px-4 pb-4 pt-2 bg-gray-50 border-t">
                        <div className="flex items-start space-x-2">
                          <ArrowRight className="h-4 w-4 text-blue-500 mt-1" />
                          <div>
                            <div className="text-sm font-medium text-gray-700">
                              建议:
                            </div>
                            <div className="text-sm text-gray-600">
                              {issue.suggestion}
                            </div>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 改进建议 */}
          {report.recommendations.length > 0 && (
            <div>
              <h4 className="font-medium text-gray-900 mb-4">改进建议</h4>
              <ul className="space-y-2">
                {report.recommendations.map((rec, index) => (
                  <li key={index} className="flex items-start space-x-2">
                    <ArrowRight className="h-4 w-4 text-blue-500 mt-1 flex-shrink-0" />
                    <span className="text-sm text-gray-600">{rec}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      ) : (
        <div className="text-center py-8 text-gray-500">
          <AlertTriangle className="h-8 w-8 mx-auto mb-2 text-yellow-500" />
          <p>暂无质量报告</p>
          <button
            onClick={loadQualityReport}
            className="mt-2 text-blue-600 hover:underline"
          >
            点击生成
          </button>
        </div>
      )}
    </div>
  );
};

export default QualityPanel;
