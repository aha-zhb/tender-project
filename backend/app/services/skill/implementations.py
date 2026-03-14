"""
具体Skill实现
包括：封面目录、声明类、表格类、响应类、技术方案类
"""
import logging
import re
from datetime import datetime
from typing import Any

from .base import (
    BaseSkill,
    SkillConfig,
    SkillContext,
    SkillResult,
    SkillStatus,
    SkillType,
    FillMethod,
)
from ..llm.factory import get_llm_provider

logger = logging.getLogger(__name__)


class CoverTOCSkill(BaseSkill):
    """封面目录Skill - 自动生成封面和目录"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_00_cover_toc",
            skill_name="封面目录",
            skill_type=SkillType.COVER_TOC,
            fill_method=FillMethod.AUTO_GENERATE,
            timeout_seconds=60,
            priority=10,
            description="自动生成投标书封面和目录",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查：需要项目信息"""
        if not context.tender_info.get("project_name"):
            raise ValueError("缺少项目名称")
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行生成"""
        
        # 获取LLM Provider
        provider = get_llm_provider()
        
        # 构建Prompt
        project_info = context.tender_info
        prompt = f"""生成投标书封面和目录。

项目名称：{project_info.get('project_name', '')}
招标编号：{project_info.get('tender_no', '')}
投标人：{project_info.get('bidder_name', '')}
日期：{datetime.now().strftime('%Y年%m月%d日')}

请生成：
1. 封面信息
2. 目录结构（至少包含以下章节：投标函、授权书、报价表、技术方案、施工组织设计、售后服务承诺）

请以JSON格式输出：
{{
    "cover": "封面内容...",
    "toc": ["第一章 投标函", "第二章 授权书", ...]
}}
"""
        
        # 调用LLM
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        
        content = response.get("content", "")
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=content,
            tokens_used=response.get("tokens_used", 0),
            metadata={"type": "cover_toc"},
        )


class DeclarationSkill(BaseSkill):
    """声明类Skill - 投标函、授权书等"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_02_declaration",
            skill_name="声明类",
            skill_type=SkillType.DECLARATION,
            fill_method=FillMethod.TEMPLATE_ENFORCER,
            timeout_seconds=60,
            priority=20,
            description="生成投标函、授权书等声明类文件",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查"""
        if not context.template_content:
            logger.warning(f"[{self.skill_id}] 未提供模板，使用默认模板")
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行生成"""
        
        provider = get_llm_provider()
        
        project_info = context.tender_info
        template = context.template_content or self._get_default_template()
        
        prompt = f"""请根据以下模板生成投标声明文件。

模板：
{template}

项目信息：
- 项目名称：{project_info.get('project_name', '')}
- 招标编号：{project_info.get('tender_no', '')}
- 投标人：{project_info.get('bidder_name', '')}
- 招标代理机构：{project_info.get('agency_name', '')}

请直接输出完整的声明内容，保留模板格式。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
        )
    
    def _get_default_template(self) -> str:
        """获取默认模板"""
        return """投标函

{{招标人名称}}：

1、我方已仔细研究了{{项目名称}}招标文件的全部内容，愿意以人民币（大写）{{投标总价}}元（小写：{{小写金额}}元）的投标总价按招标文件的要求承包本项目的全部工作，并承担任何质量问题。

2、我方承诺在投标有效期内不修改、撤销投标文件。

3、如我方中标：
（1）我方承诺在收到中标通知书后，在中标通知书规定的期限内与你方签订合同。
（2）我方将按照招标文件要求提供履约担保。
（3）我方承诺在合同约定的期限内完成全部工程。

特此声明。

投标人：{{投标人名称}}（盖章）
法定代表人或其委托代理人：{{签字}}（签字或盖章）
日期：{{日期}}
"""


class TableSkill(BaseSkill):
    """表格类Skill - 报价表、偏离表等"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_03_table",
            skill_name="表格类",
            skill_type=SkillType.TABLE,
            fill_method=FillMethod.TEMPLATE_STRUCTURE,
            timeout_seconds=90,
            priority=30,
            description="生成报价表、偏离表等表格类内容",
            enable_fallback=True,
            fallback_skill_id="skill_05_technical",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查"""
        pass
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行生成"""
        
        provider = get_llm_provider()
        
        table_type = context.extra.get("table_type", "price")
        project_info = context.tender_info
        
        if table_type == "price":
            return await self._generate_price_table(provider, project_info, context)
        elif table_type == "deviation":
            return await self._generate_deviation_table(provider, project_info, context)
        else:
            return await self._generate_generic_table(provider, project_info, context)
    
    async def _generate_price_table(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成报价表"""
        
        prompt = f"""生成投标报价表。

项目名称：{project_info.get('project_name', '')}
招标编号：{project_info.get('tender_no', '')}

请生成一个详细的报价表，包含：
1. 分项报价（可参考：设备费、材料费、施工费、调试费、培训费、售后服务费）
2. 税率和税金
3. 总报价

请以表格形式输出，可以使用Markdown表格格式。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
            metadata={"table_type": "price"},
        )
    
    async def _generate_deviation_table(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成偏离表"""
        
        tender_requirements = context.tender_info.get("requirements", [])
        
        prompt = f"""生成技术偏离表。

项目名称：{project_info.get('project_name', '')}

招标要求：
{chr(10).join(['- ' + r for r in tender_requirements[:10]])}

请生成偏离表，格式：
| 序号 | 招标要求 | 投标响应 | 偏离情况 | 说明 |
|------|----------|----------|----------|------|

对于每条要求，明确标注：无偏离/正偏离/负偏离。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
            metadata={"table_type": "deviation"},
        )
    
    async def _generate_generic_table(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成通用表格"""
        
        table_name = context.extra.get("table_name", "表格")
        
        prompt = f"""生成{table_name}。

项目名称：{project_info.get('project_name', '')}

请根据项目特点和招标要求生成合适的表格内容。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": "prompt}],
            temperature=0.3,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
        )


class ResponseSkill(BaseSkill):
    """响应类Skill - 点对点应答"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_04_response",
            skill_name="响应类",
            skill_type=SkillType.RESPONSE,
            fill_method=FillMethod.POINT_RESPONSE,
            timeout_seconds=120,
            priority=40,
            description="根据招标要求逐条响应",
            enable_fallback=True,
            fallback_skill_id="skill_05_technical",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查：需要招标要求"""
        if not context.tender_info.get("requirements"):
            raise ValueError("缺少招标要求")
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行生成"""
        
        provider = get_llm_provider()
        
        requirements = context.tender_info.get("requirements", [])
        project_info = context.tender_info
        
        # 分批处理要求（每批10条）
        all_responses = []
        
        for i in range(0, len(requirements), 10):
            batch = requirements[i:i+10]
            batch_responses = await self._process_batch(
                provider, batch, project_info, i + 1
            )
            all_responses.extend(batch_responses)
        
        # 合并所有响应
        content = "\n\n".join(all_responses)
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=content,
            metadata={"response_count": len(all_responses)},
        )
    
    async def _process_batch(
        self,
        provider,
        requirements: list[dict],
        project_info: dict,
        batch_num: int,
    ) -> list[str]:
        """处理一批响应"""
        
        prompt = f"""请对以下招标要求进行逐条响应。

项目名称：{project_info.get('project_name', '')}

招标要求：
{chr(10).join([f'{i+1}. {r.get("content", r)}' for i, r in enumerate(requirements)])}

请按以下格式响应每一条要求：
**要求N：[原文]**
响应：[详细响应内容]
偏离情况：无偏离/正偏离/负偏离
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        
        return [response.get("content", "")]


class TechnicalSkill(BaseSkill):
    """技术方案类Skill - 施工组织设计、技术方案"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_05_technical",
            skill_name="技术方案",
            skill_type=SkillType.TECHNICAL,
            fill_method=FillMethod.GENERATE,
            timeout_seconds=180,
            priority=50,
            description="生成技术方案、施工组织设计等内容",
            enable_fallback=True,
            fallback_skill_id="skill_04_response",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查"""
        pass
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行生成"""
        
        provider = get_llm_provider()
        
        chapter_type = context.extra.get("chapter_type", "technical")
        project_info = context.tender_info
        
        if chapter_type == "construction":
            return await self._generate_construction_plan(provider, project_info, context)
        elif chapter_type == "organization":
            return await self._generate_org_structure(provider, project_info, context)
        else:
            return await self._generate_technical_solution(provider, project_info, context)
    
    async def _generate_technical_solution(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成技术方案"""
        
        # 构建四区上下文
        from ..context.manager import get_context_manager
        
        ctx_manager = get_context_manager()
        context_text = await ctx_manager.build_context(
            project_id=context.project_id,
            tender_id=context.tender_id,
            chapter_type="technical",
        )
        
        prompt = f"""{context_text}

请根据以上上下文信息，生成详细的技术方案章节。

技术方案应包含：
1. 项目概述
2. 实施方案
3. 技术路线
4. 质量保证措施
5. 进度计划
6. 应急预案

请生成专业、完整、可执行的技术方案内容。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
            commitments=response.get("commitments", []),
            metadata={"chapter_type": "technical"},
        )
    
    async def _generate_construction_plan(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成施工组织设计"""
        
        prompt = f"""生成施工组织设计方案。

项目名称：{project_info.get('project_name', '')}
项目地点：{project_info.get('location', '')}
工期要求：{project_info.get('duration', '')}

请生成完整的施工组织设计，包含：
1. 工程概况
2. 施工总体部署
3. 施工进度计划
4. 主要施工方案
5. 质量保证措施
6. 安全文明施工措施
7. 资源配置计划

请使用专业、正式的语言，内容详实可操作。
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
            metadata={"chapter_type": "construction"},
        )
    
    async def _generate_org_structure(
        self,
        provider,
        project_info: dict,
        context: SkillContext,
    ) -> SkillResult:
        """生成项目组织结构"""
        
        prompt = f"""生成项目管理组织结构方案。

项目名称：{project_info.get('project_name', '')}

请生成项目组织结构，包含：
1. 组织架构图（文字描述）
2. 岗位职责分工
3. 人员配置计划
4. 协调机制
"""
        
        response = await provider.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
        )
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.get("content", ""),
            tokens_used=response.get("tokens_used", 0),
            metadata={"chapter_type": "organization"},
        )


class AnalyzeSkill(BaseSkill):
    """分析类Skill - 招标书分析、需求分析"""
    
    def __init__(self):
        config = SkillConfig(
            skill_id="skill_10_analyze",
            skill_name="分析类",
            skill_type=SkillType.ANALYZE,
            fill_method=FillMethod.ANALYZE,
            timeout_seconds=180,
            priority=5,
            description="分析招标书、提取关键信息",
        )
        super().__init__(config)
    
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查：需要文档内容"""
        if not context.extra.get("document_content"):
            raise ValueError("缺少文档内容")
    
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行分析"""
        
        provider = get_llm_provider()
        
        doc_content = context.extra.get("document_content", "")
        project_info = context.tender_info
        
        # 分段分析长文档
        max_length = 8000
        if len(doc_content) > max_length:
            segments = [doc_content[i:i+max_length] 
                      for i in range(0, len(doc_content), max_length)]
        else:
            segments = [doc_content]
        
        all_results = []
        
        for i, segment in enumerate(segments):
            prompt = f"""请分析以下招标书内容，提取关键信息。

{'[第' + str(i+1) + '部分]' if len(segments) > 1 else ''}

招标书内容：
{segment}

请提取以下信息并以JSON格式输出：
{{
    "project_name": "项目名称",
    "tender_no": "招标编号",
    "budget": "预算金额",
    "timeline": "时间要求",
    "requirements": ["要求1", "要求2", ...],
    "qualifications": ["资质要求1", ...],
    "scoring_criteria": {{"技术标": 权重, "商务标": 权重}},
    "commitments": ["承诺1", "承诺2", ...],
    "keywords": ["关键词1", ...]
}}
"""
            
            response = await provider.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            
            try:
                import json
                result = json.loads(response.get("content", "{}"))
                all_results.append(result)
            except json.JSONDecodeError:
                # 尝试从文本中提取
                all_results.append({"raw_content": response.get("content", "")})
        
        # 合并结果
        merged_result = self._merge_results(all_results)
        
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(merged_result, ensure_ascii=False, indent=2),
            metadata={"segments": len(segments), "type": "tender_analysis"},
        )
    
    def _merge_results(self, results: list[dict]) -> dict:
        """合并多段分析结果"""
        
        merged = {
            "project_name": "",
            "tender_no": "",
            "budget": "",
            "timeline": "",
            "requirements": [],
            "qualifications": [],
            "scoring_criteria": {},
            "commitments": [],
            "keywords": [],
        }
        
        for result in results:
            if result.get("project_name"):
                merged["project_name"] = result["project_name"]
            if result.get("tender_no"):
                merged["tender_no"] = result["tender_no"]
            if result.get("budget"):
                merged["budget"] = result["budget"]
            if result.get("timeline"):
                merged["timeline"] = result["timeline"]
            
            merged["requirements"].extend(result.get("requirements", []))
            merged["qualifications"].extend(result.get("qualifications", []))
            merged["commitments"].extend(result.get("commitments", []))
            merged["keywords"].extend(result.get("keywords", []))
        
        # 去重
        merged["requirements"] = list(set(merged["requirements"]))
        merged["qualifications"] = list(set(merged["qualifications"]))
        merged["commitments"] = list(set(merged["commitments"]))
        merged["keywords"] = list(set(merged["keywords"]))
        
        return merged


# Skill注册函数
def register_all_skills() -> None:
    """注册所有Skill到注册中心"""
    
    skills = [
        CoverTOCSkill(),
        DeclarationSkill(),
        TableSkill(),
        ResponseSkill(),
        TechnicalSkill(),
        AnalyzeSkill(),
    ]
    
    for skill in skills:
        SkillRegistry.register(skill)
    
    logger.info(f"已注册 {len(skills)} 个Skill")
