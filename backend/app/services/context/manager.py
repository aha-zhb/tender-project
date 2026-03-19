"""
智标AI招投标系统 - 上下文管理器
"""
from __future__ import annotations

from typing import Dict, List, Optional, Any
from loguru import logger

from app.services.context.zones import FourZoneContext, FourZoneContextBuilder, ZoneType
from app.services.context.token_counter import TokenCounter
from app.services.context.commitment import CommitmentExtractor, Commitment, CommitmentType


class ContextManager:
    """
    上下文管理器

    负责：
    - 构建四区上下文
    - 管理承诺记录
    - 上下文压缩
    """

    def __init__(self):
        self.token_counter = TokenCounter()
        self.commitment_extractor = CommitmentExtractor()

        # 承诺记录
        self._commitments: List[Commitment] = []

        # 术语表
        self._glossary: Dict[str, str] = {}

        # 已生成的章节摘要
        self._chapter_abstracts: List[Dict[str, str]] = []

        # 当前上下文
        self._current_context: Optional[FourZoneContext] = None

    def add_commitment(self, commitment: Commitment):
        """添加承诺"""
        self._commitments.append(commitment)

    def add_commitments(self, commitments: List[Commitment]):
        """批量添加承诺"""
        self._commitments.extend(commitments)

    def get_commitments(self, commitment_type: Optional[CommitmentType] = None) -> List[Commitment]:
        """获取承诺列表"""
        if commitment_type:
            return [c for c in self._commitments if c.type == commitment_type]
        return self._commitments

    def add_term(self, term: str, definition: str):
        """添加术语"""
        self._glossary[term] = definition

    def add_chapter_abstract(self, title: str, summary: str):
        """添加章节摘要（滑动窗口，最多10章）"""
        self._chapter_abstracts.append({
            "title": title,
            "summary": summary,
        })

        # 保持最多10章
        if len(self._chapter_abstracts) > 10:
            self._chapter_abstracts = self._chapter_abstracts[-10:]

    def build_context_for_chapter(
        self,
        project_info: Dict[str, Any],
        scoring_criteria: List[Dict],
        qualification: Dict[str, Any],
        chapter_title: str,
        chapter_type: str,
        template_content: Optional[str] = None,
        scoring_keywords: Optional[List[str]] = None,
        skill_sop: Optional[str] = None,
        forbidden: Optional[List[str]] = None,
        output_format: Optional[Dict] = None,
    ) -> FourZoneContext:
        """
        为特定章节构建四区上下文

        Args:
            project_info: 项目信息
            scoring_criteria: 评分标准
            qualification: 资格要求
            chapter_title: 章节标题
            chapter_type: 章节类型
            template_content: 模板内容
            scoring_keywords: 评分关键词
            skill_sop: Skill SOP
            forbidden: 禁止行为
            output_format: 输出格式

        Returns:
            FourZoneContext: 四区上下文
        """
        builder = FourZoneContextBuilder()

        # 构建约束区
        builder.build_constraint_zone(
            project_info=project_info,
            scoring_criteria=scoring_criteria,
            qualification=qualification,
        )

        # 构建焦点区
        builder.build_focus_zone(
            chapter_title=chapter_title,
            chapter_type=chapter_type,
            template_content=template_content,
            scoring_keywords=scoring_keywords,
        )

        # 构建关联区
        commitment_texts = [
            {"category": c.type.value, "content": c.content}
            for c in self._commitments
        ]

        builder.build_related_zone(
            commitments=commitment_texts if commitment_texts else None,
            glossary=self._glossary if self._glossary else None,
            chapter_abstracts=self._chapter_abstracts if self._chapter_abstracts else None,
        )

        # 构建规则区
        builder.build_rule_zone(
            skill_sop=skill_sop or "",
            forbidden=forbidden,
            output_format=output_format,
        )

        context = builder.build()
        self._current_context = context

        return context

    def extract_and_add_commitments(
        self,
        text: str,
        source: str,
    ) -> List[Commitment]:
        """
        从文本中提取承诺并添加

        Args:
            text: 待分析文本
            source: 来源章节

        Returns:
            提取的承诺列表
        """
        # 正则提取
        commitments = self.commitment_extractor.extract(text, source)

        # 关键词辅助提取
        keyword_commitments = self.commitment_extractor.extract_by_keywords(text, source)

        # 合并
        all_commitments = commitments + keyword_commitments

        # 去重
        merged = self.commitment_extractor.merge_commitments(all_commitments)

        # 添加
        self.add_commitments(merged)

        return merged

    def compress_context(self, max_tokens: int = 4000) -> FourZoneContext:
        """
        压缩上下文

        Args:
            max_tokens: 最大token数

        Returns:
            压缩后的上下文
        """
        if not self._current_context:
            return FourZoneContext()

        # 简单的压缩策略：减少关联区
        context = self._current_context
        total_tokens = context.get_total_tokens()

        if total_tokens <= max_tokens:
            return context

        # 计算需要压缩的比例
        ratio = max_tokens / total_tokens

        # 减少关联区（优先压缩）
        if context.related_tokens > 0:
            # 保留最近的承诺
            recent_commitments = self._commitments[-5:]
            related_text = "【已有承诺】\n"
            for c in recent_commitments:
                related_text += f"- [{c.type.value}] {c.content}\n"

            context.related = related_text
            context.related_tokens = self.token_counter.count(related_text)

        return context

    def reset(self):
        """重置上下文"""
        self._commitments = []
        self._glossary = {}
        self._chapter_abstracts = []
        self._current_context = None

    def get_summary(self) -> Dict[str, Any]:
        """获取上下文摘要"""
        return {
            "commitments_count": len(self._commitments),
            "commitments_by_type": {
                ctype.value: len([c for c in self._commitments if c.type == ctype])
                for ctype in CommitmentType
            },
            "glossary_count": len(self._glossary),
            "chapter_abstracts_count": len(self._chapter_abstracts),
            "current_context": self._current_context.get_summary() if self._current_context else None,
        }

    async def build_context(
        self,
        project_id: str,
        tender_id: str,
        chapter_type: str,
        chapter_title: str = "",
        project_info: Optional[Dict[str, Any]] = None,
        scoring_criteria: Optional[List[Dict]] = None,
        qualification: Optional[Dict[str, Any]] = None,
        template_content: Optional[str] = None,
        scoring_keywords: Optional[List[str]] = None,
        skill_sop: Optional[str] = None,
        forbidden: Optional[List[str]] = None,
        output_format: Optional[Dict] = None,
    ) -> str:
        """
        兼容接口：返回四区上下文拼接后的文本。
        """
        _ = project_id, tender_id  # 保留签名，便于后续扩展到持久化上下文
        context = self.build_context_for_chapter(
            project_info=project_info or {},
            scoring_criteria=scoring_criteria or [],
            qualification=qualification or {},
            chapter_title=chapter_title or chapter_type,
            chapter_type=chapter_type,
            template_content=template_content,
            scoring_keywords=scoring_keywords,
            skill_sop=skill_sop,
            forbidden=forbidden,
            output_format=output_format,
        )
        return context.build_prompt()


_context_manager: ContextManager | None = None


def get_context_manager() -> ContextManager:
    """获取全局上下文管理器单例"""
    global _context_manager
    if _context_manager is None:
        _context_manager = ContextManager()
    return _context_manager
