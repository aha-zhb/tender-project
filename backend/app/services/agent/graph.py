"""
LangGraph状态图实现
包括：TenderAnalysisGraph、BidGenerationGraph、ChatModifyGraph
"""
import asyncio
import logging
from datetime import datetime
from typing import Callable, Literal

from .base import (
    BaseAgent,
    AgentConfig,
    AgentStatus,
    NodeName,
    TenderAnalysisState,
    BidGenerationState,
    ChatModifyState,
)

logger = logging.getLogger(__name__)


class StateGraph:
    """状态图"""
    
    def __init__(self):
        self.nodes: dict[str, Callable] = {}
        self.edges: dict[str, list[str]] = {}
        self.conditional_edges: dict[str, Callable] = {}
    
    def add_node(self, name: str, func: Callable) -> "StateGraph":
        """添加节点"""
        self.nodes[name] = func
        return self
    
    def add_edge(self, from_node: str, to_node: str) -> "StateGraph":
        """添加边"""
        if from_node not in self.edges:
            self.edges[from_node] = []
        self.edges[from_node].append(to_node)
        return self
    
    def add_conditional_edge(
        self,
        from_node: str,
        condition_func: Callable,
        mapping: dict,
    ) -> "StateGraph":
        """添加条件边"""
        self.conditional_edges[from_node] = {
            "func": condition_func,
            "mapping": mapping,
        }
        return self
    
    async def ainvoke(self, state: dict, node_names: list[str] = None) -> dict:
        """异步执行图"""
        
        # 从START节点开始，或者指定起始节点
        current = "START"
        visited = set()
        
        while current != "END":
            if current in visited:
                raise ValueError(f"检测到循环: {current}")
            visited.add(current)
            
            # 执行节点
            if current in self.nodes:
                logger.info(f"执行节点: {current}")
                state = await self.nodes[current](state)
            
            # 确定下一个节点
            if current in self.conditional_edges:
                cond = self.conditional_edges[current]
                condition_result = cond["func"](state)
                next_node = cond["mapping"].get(condition_result, "END")
            elif current in self.edges:
                next_node = self.edges[current][0]
            else:
                next_node = "END"
            
            current = next_node
            
            # 如果指定了节点列表，检查是否继续
            if node_names and current not in node_names and current != "END":
                break
        
        return state


class TenderAnalysisGraph:
    """招标解析状态图"""
    
    def __init__(self):
        self.graph = StateGraph()
        self._build_graph()
    
    def _build_graph(self):
        """构建状态图"""
        
        # 节点定义
        self.graph.add_node(NodeName.TENDER_UPLOAD, self._upload_tender)
        self.graph.add_node(NodeName.TENDER_PARSE, self._parse_tender)
        self.graph.add_node(NodeName.TENDER_EXTRACT, self._extract_info)
        self.graph.add_node(NodeName.TENDER_ANALYZE, self._analyze_deep)
        
        # 边定义
        self.graph.add_edge(NodeName.TENDER_UPLOAD, NodeName.TENDER_PARSE)
        self.graph.add_edge(NodeName.TENDER_PARSE, NodeName.TENDER_EXTRACT)
        self.graph.add_edge(NodeName.TENDER_EXTRACT, NodeName.TENDER_ANALYZE)
    
    async def _upload_tender(self, state: TenderAnalysisState) -> TenderAnalysisState:
        """上传招标文件"""
        
        logger.info("[TenderAnalysis] 上传招标文件")
        
        # TODO: 处理文件上传
        # 1. 保存文件
        # 2. 提取文本
        
        state["status"] = AgentStatus.RUNNING
        state["current_node"] = NodeName.TENDER_UPLOAD
        
        return state
    
    async def _parse_tender(self, state: TenderAnalysisState) -> TenderAnalysisState:
        """解析招标文件"""
        
        logger.info("[TenderAnalysis] 解析招标文件")
        
        # 使用Analyze Skill分析文档
        from ..skill.implementations import AnalyzeSkill
        from ..skill.base import SkillContext
        
        skill = AnalyzeSkill()
        
        context = SkillContext(
            project_id=state["project_id"],
            tender_id=state.get("document_id", ""),
            tender_info=state.get("tender_info", {}),
            extra={
                "document_content": state.get("document_content", ""),
            },
        )
        
        result = await skill.execute(context)
        
        if result.success:
            import json
            try:
                analysis = json.loads(result.content)
                state["tender_info"] = analysis
                state["requirements"] = analysis.get("requirements", [])
                state["qualifications"] = analysis.get("qualifications", [])
                state["scoring_criteria"] = analysis.get("scoring_criteria", {})
                state["commitments"] = analysis.get("commitments", [])
            except json.JSONDecodeError:
                state["tender_info"] = {"raw": result.content}
        
        state["current_node"] = NodeName.TENDER_PARSE
        
        return state
    
    async def _extract_info(self, state: TenderAnalysisState) -> TenderAnalysisState:
        """提取关键信息"""
        
        logger.info("[TenderAnalysis] 提取关键信息")
        
        tender_info = state.get("tender_info", {})
        
        # 提取关键章节
        key_chapters = self._extract_key_chapters(tender_info)
        state["key_chapters"] = key_chapters
        
        # 识别需要的章节列表
        chapters = self._identify_required_chapters(tender_info)
        state["chapters_to_process"] = chapters
        
        state["current_node"] = NodeName.TENDER_EXTRACT
        
        return state
    
    async def _analyze_deep(self, state: TenderAnalysisState) -> TenderAnalysisState:
        """深度分析"""
        
        logger.info("[TenderAnalysis] 深度分析")
        
        tender_info = state.get("tender_info", {})
        
        # 深度分析
        # 1. 提取评分标准
        # 2. 识别资格门槛
        # 3. 分析关键时间节点
        
        analysis_result = {
            "scoring_analysis": self._analyze_scoring(state.get("scoring_criteria", {})),
            "qualification_analysis": self._analyze_qualifications(
                state.get("qualifications", [])
            ),
            "risk_analysis": self._analyze_risks(tender_info),
            "recommendations": self._generate_recommendations(tender_info),
        }
        
        state["analysis_result"] = analysis_result
        state["status"] = AgentStatus.SUCCESS
        state["end_time"] = datetime.now()
        state["current_node"] = NodeName.TENDER_ANALYZE
        
        return state
    
    def _extract_key_chapters(self, tender_info: dict) -> dict:
        """提取关键章节"""
        
        # 从招标文件中识别关键章节
        # 实际实现需要根据文档结构提取
        
        return {
            "technical_requirements": [],
            "business_requirements": [],
            "qualification_requirements": [],
        }
    
    def _identify_required_chapters(self, tender_info: dict) -> list[str]:
        """识别需要的章节"""
        
        # 根据招标要求确定需要的章节
        requirements = tender_info.get("requirements", [])
        
        chapters = [
            "封面目录",
            "投标函",
            "授权书",
            "报价表",
            "技术方案",
            "施工组织设计",
            "售后服务承诺",
        ]
        
        # 检查是否需要偏离表
        if requirements:
            chapters.append("偏离表")
        
        # 检查是否需要点对点应答
        if len(requirements) > 10:
            chapters.append("点对点应答")
        
        return chapters
    
    def _analyze_scoring(self, criteria: dict) -> dict:
        """分析评分标准"""
        
        if not criteria:
            return {"type": "综合评分", "technical_weight": 0.6, "business_weight": 0.4}
        
        return {
            "type": criteria.get("type", "综合评分"),
            "technical_weight": criteria.get("技术标", 60) / 100,
            "business_weight": criteria.get("商务标", 40) / 100,
            "details": criteria,
        }
    
    def _analyze_qualifications(self, qualifications: list) -> dict:
        """分析资格要求"""
        
        return {
            "required": qualifications,
            "difficulty": "high" if len(qualifications) > 5 else "medium",
        }
    
    def _analyze_risks(self, tender_info: dict) -> list[dict]:
        """分析风险"""
        
        risks = []
        
        # 检查工期
        if tender_info.get("timeline"):
            risks.append({
                "type": "timeline",
                "description": "工期紧张",
                "level": "medium",
            })
        
        # 检查预算
        if tender_info.get("budget"):
            risks.append({
                "type": "budget",
                "description": "预算可能不足",
                "level": "low",
            })
        
        return risks
    
    def _generate_recommendations(self, tender_info: dict) -> list[str]:
        """生成建议"""
        
        recommendations = []
        
        recommendations.append("建议技术方案重点突出项目经验")
        recommendations.append("注意响应招标文件的每一项要求")
        recommendations.append("提前准备相关资质证明材料")
        
        return recommendations
    
    async def run(self, initial_state: dict) -> TenderAnalysisState:
        """运行招标解析"""
        
        state: TenderAnalysisState = {
            "status": AgentStatus.IDLE,
            "project_id": initial_state.get("project_id", ""),
            "user_id": initial_state.get("user_id", ""),
            "document_id": initial_state.get("document_id"),
            "document_content": initial_state.get("document_content"),
            "document_url": initial_state.get("document_url"),
            "tender_info": {},
            "requirements": [],
            "qualifications": [],
            "scoring_criteria": {},
            "commitments": [],
            "key_chapters": {},
            "analysis_result": None,
            "quality_score": None,
            "current_node": "START",
            "chapters_to_process": [],
            "processed_chapters": [],
            "error_message": None,
            "start_time": datetime.now(),
            "end_time": None,
            "metadata": {},
        }
        
        try:
            return await self.graph.ainvoke(state)
        except Exception as e:
            logger.error(f"TenderAnalysisGraph 执行失败: {str(e)}")
            state["status"] = AgentStatus.FAILED
            state["error_message"] = str(e)
            state["end_time"] = datetime.now()
            return state


class BidGenerationGraph:
    """投标生成状态图"""
    
    def __init__(self):
        self.graph = StateGraph()
        self._build_graph()
    
    def _build_graph(self):
        """构建状态图"""
        
        # 节点定义
        self.graph.add_node(NodeName.BID_INIT, self._init_bid)
        self.graph.add_node(NodeName.BID_PLAN, self._plan_chapters)
        self.graph.add_node(NodeName.BID_GENERATE, self._generate_chapter)
        self.graph.add_node(NodeName.BID_REVIEW, self._review_quality)
        self.graph.add_node(NodeName.BID_ITERATE, self._iterate_improve)
        self.graph.add_node(NodeName.BID_COMPLETE, self._complete_bid)
        
        # 边定义
        self.graph.add_edge(NodeName.BID_INIT, NodeName.BID_PLAN)
        self.graph.add_edge(NodeName.BID_PLAN, NodeName.BID_GENERATE)
        self.graph.add_edge(NodeName.BID_GENERATE, NodeName.BID_REVIEW)
        
        # 条件边
        self.graph.add_conditional_edge(
            NodeName.BID_REVIEW,
            self._should_iterate,
            {
                "iterate": NodeName.BID_ITERATE,
                "complete": NodeName.BID_COMPLETE,
            }
        )
        
        self.graph.add_edge(NodeName.BID_ITERATE, NodeName.BID_GENERATE)
    
    def _should_iterate(self, state: BidGenerationState) -> Literal["iterate", "complete"]:
        """判断是否需要迭代"""
        
        if state.get("need_regenerate") and state.get("retry_count", 0) < state.get("max_retries", 3):
            return "iterate"
        
        return "complete"
    
    async def _init_bid(self, state: BidGenerationState) -> BidGenerationState:
        """初始化投标"""
        
        logger.info("[BidGeneration] 初始化投标")
        
        state["status"] = AgentStatus.RUNNING
        state["current_node"] = NodeName.BID_INIT
        state["generated_chapters"] = {}
        state["current_chapter_index"] = 0
        state["retry_count"] = 0
        state["max_retries"] = 3
        state["bid_version"] = 1
        
        return state
    
    async def _plan_chapters(self, state: BidGenerationState) -> BidGenerationState:
        """规划章节"""
        
        logger.info("[BidGeneration] 规划章节")
        
        tender_info = state.get("tender_info", {})
        from ..skill.loader import SkillRuleLoader
        rule_loader = SkillRuleLoader()
        def _skill_id_for(chapter_type: str, title: str) -> str:
            resolved = rule_loader.resolve_skill_for_chapter(
                chapter_type,
                title,
                runtime_modes=["chapter_generate", "cover_toc_generate"],
            )
            return resolved.skill_id if resolved else "skill_08_other"
        
        # 根据招标要求和模板规划章节
        chapters = [
            {"id": "cover", "type": "cover", "name": "封面目录", "skill": _skill_id_for("cover", "封面目录")},
            {"id": "letter", "type": "declaration", "name": "投标函", "skill": _skill_id_for("declaration", "投标函")},
            {"id": "authorization", "type": "declaration", "name": "授权书", "skill": _skill_id_for("declaration", "授权书")},
            {"id": "price", "type": "table", "name": "报价表", "skill": _skill_id_for("table", "报价表"), "table_type": "price"},
            {"id": "deviation", "type": "table", "name": "偏离表", "skill": _skill_id_for("table", "偏离表"), "table_type": "deviation"},
            {"id": "response", "type": "response", "name": "点对点应答", "skill": _skill_id_for("response", "点对点应答")},
            {"id": "technical", "type": "technical", "name": "技术方案", "skill": _skill_id_for("technical", "技术方案")},
            {"id": "construction", "type": "technical", "name": "施工组织设计", "skill": _skill_id_for("construction", "施工组织设计"), "chapter_type": "construction"},
            {"id": "service", "type": "technical", "name": "售后服务", "skill": _skill_id_for("service", "售后服务")},
        ]
        
        # 根据模板筛选
        template_id = state.get("template_id")
        if template_id:
            # TODO: 根据模板筛选章节
            pass
        
        state["chapters"] = chapters
        
        return state
    
    async def _generate_chapter(self, state: BidGenerationState) -> BidGenerationState:
        """生成章节"""
        
        chapters = state.get("chapters", [])
        current_index = state.get("current_chapter_index", 0)
        
        if current_index >= len(chapters):
            return state
        
        chapter = chapters[current_index]
        logger.info(f"[BidGeneration] 生成章节: {chapter['name']}")
        
        # 调用Skill执行器生成章节
        from ..skill.executor import get_executor
        from ..skill.base import SkillContext
        from ..skill.loader import SkillRuleLoader
        
        executor = get_executor()
        rule_loader = SkillRuleLoader()
        
        context = SkillContext(
            project_id=state["project_id"],
            tender_id=state.get("tender_id", ""),
            bid_id=state.get("bid_id"),
            tender_info=state.get("tender_info", {}),
            extra={
                "chapter": chapter,
                "chapter_type": chapter.get("type"),
                "table_type": chapter.get("table_type"),
            },
        )
        
        result = await executor.execute_skill(chapter["skill"], context)
        
        if result.success:
            state["generated_chapters"][chapter["id"]] = {
                "content": result.content,
                "skill_id": result.skill_id,
                "tokens_used": result.tokens_used,
                "duration": result.duration_seconds,
            }
            state["processed_chapters"].append(chapter["id"])
        else:
            logger.warning(f"章节生成失败: {chapter['name']}, {result.error_message}")
            state["generated_chapters"][chapter["id"]] = {
                "error": result.error_message,
                "skill_id": result.skill_id,
            }
        
        # 移动到下一个章节
        state["current_chapter_index"] = current_index + 1
        
        return state
    
    async def _review_quality(self, state: BidGenerationState) -> BidGenerationState:
        """质量审查"""
        
        logger.info("[BidGeneration] 质量审查")
        
        generated = state.get("generated_chapters", {})
        
        # TODO: 调用质量检查服务
        # 1. 完整性检查
        # 2. 一致性检查
        # 3. 合规性检查
        
        quality_result = {
            "completeness": len(generated) / len(state.get("chapters", [])),
            "issues": [],
            "score": 0.85,
        }
        
        state["quality_check_result"] = quality_result
        state["quality_score"] = quality_result["score"]
        
        # 判断是否需要重新生成
        state["need_regenerate"] = quality_result["score"] < 0.8
        
        if state["need_regenerate"]:
            state["retry_count"] = state.get("retry_count", 0) + 1
        
        return state
    
    async def _iterate_improve(self, state: BidGenerationState) -> BidGenerationState:
        """迭代改进"""
        
        logger.info(f"[BidGeneration] 迭代改进 (第{state.get('retry_count', 1)}次)")
        
        # TODO: 根据质量问题改进
        
        return state
    
    async def _complete_bid(self, state: BidGenerationState) -> BidGenerationState:
        """完成投标"""
        
        logger.info("[BidGeneration] 完成投标")
        
        # 合并所有章节
        bid_content = self._merge_chapters(state.get("generated_chapters", {}))
        
        state["bid_content"] = bid_content
        state["status"] = AgentStatus.SUCCESS
        state["end_time"] = datetime.now()
        
        return state
    
    def _merge_chapters(self, chapters: dict) -> str:
        """合并章节内容"""
        
        # 按顺序合并
        order = ["cover", "letter", "authorization", "price", "deviation", 
                 "response", "technical", "construction", "service"]
        
        merged = []
        
        for chapter_id in order:
            if chapter_id in chapters:
                chapter = chapters[chapter_id]
                if "content" in chapter:
                    merged.append(f"\n\n=== {chapter_id.upper()} ===\n\n")
                    merged.append(chapter["content"])
        
        return "\n".join(merged)
    
    async def run(self, initial_state: dict) -> BidGenerationState:
        """运行投标生成"""
        
        state: BidGenerationState = {
            "status": AgentStatus.IDLE,
            "project_id": initial_state.get("project_id", ""),
            "user_id": initial_state.get("user_id", ""),
            "tender_id": initial_state.get("tender_id"),
            "tender_info": initial_state.get("tender_info", {}),
            "template_id": initial_state.get("template_id"),
            "chapters": [],
            "current_chapter_index": 0,
            "generated_chapters": {},
            "quality_check_result": None,
            "quality_score": None,
            "bid_id": None,
            "bid_content": None,
            "bid_version": 1,
            "retry_count": 0,
            "max_retries": 3,
            "need_regenerate": False,
            "error_message": None,
            "start_time": datetime.now(),
            "end_time": None,
            "metadata": {},
        }
        
        try:
            return await self.graph.ainvoke(state)
        except Exception as e:
            logger.error(f"BidGenerationGraph 执行失败: {str(e)}")
            state["status"] = AgentStatus.FAILED
            state["error_message"] = str(e)
            state["end_time"] = datetime.now()
            return state


class ChatModifyGraph:
    """对话修改状态图"""
    
    def __init__(self):
        self.graph = StateGraph()
        self._build_graph()
    
    def _build_graph(self):
        """构建状态图"""
        
        self.graph.add_node(NodeName.CHAT_RECEIVE, self._receive_message)
        self.graph.add_node(NodeName.CHAT_UNDERSTAND, self._understand_intent)
        self.graph.add_node(NodeName.CHAT_PLAN, self._plan_action)
        self.graph.add_node(NodeName.CHAT_EXECUTE, self._execute_action)
        self.graph.add_node(NodeName.CHAT_FEEDBACK, self._feedback_result)
        
        self.graph.add_edge(NodeName.CHAT_RECEIVE, NodeName.CHAT_UNDERSTAND)
        self.graph.add_edge(NodeName.CHAT_UNDERSTAND, NodeName.CHAT_PLAN)
        self.graph.add_edge(NodeName.CHAT_PLAN, NodeName.CHAT_EXECUTE)
        self.graph.add_edge(NodeName.CHAT_EXECUTE, NodeName.CHAT_FEEDBACK)
    
    async def _receive_message(self, state: ChatModifyState) -> ChatModifyState:
        """接收消息"""
        
        logger.info("[ChatModify] 接收消息")
        
        state["status"] = AgentStatus.RUNNING
        state["current_node"] = NodeName.CHAT_RECEIVE
        
        return state
    
    async def _understand_intent(self, state: ChatModifyState) -> ChatModifyState:
        """理解意图"""
        
        logger.info("[ChatModify] 理解意图")
        
        user_message = state.get("user_message", "")
        
        # 使用LLM理解用户意图
        from ..llm.factory import get_llm_provider
        
        provider = get_llm_provider()
        
        prompt = f"""分析用户消息的意图。

用户消息：{user_message}

请以JSON格式输出分析结果：
{{
    "intent": "意图类型：modify(修改)/add(新增)/delete(删除)/query(查询)/other",
    "target_chapter": "目标章节，如果可以识别",
    "modification_type": "修改类型：content(内容)/format(格式)/structure(结构)",
    "confidence": 0.0-1.0之间的置信度
}}
"""
        
        try:
            response = await provider.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            
            import json
            result = json.loads(response.get("content", "{}"))
            
            state["intent"] = result.get("intent")
            state["target_chapter"] = result.get("target_chapter")
            state["modification_type"] = result.get("modification_type")
            state["understanding_confidence"] = result.get("confidence", 0.5)
            
        except Exception as e:
            logger.warning(f"意图理解失败: {str(e)}")
            state["intent"] = "query"
            state["understanding_confidence"] = 0.3
        
        return state
    
    async def _plan_action(self, state: ChatModifyState) -> ChatModifyState:
        """规划动作"""
        
        logger.info("[ChatModify] 规划动作")
        
        # 根据意图规划执行动作
        intent = state.get("intent")
        
        if intent == "modify":
            # 修改动作：调用Skill执行修改
            state["metadata"]["action"] = "modify_chapter"
        elif intent == "add":
            state["metadata"]["action"] = "add_chapter"
        elif intent == "delete":
            state["metadata"]["action"] = "delete_chapter"
        else:
            state["metadata"]["action"] = "respond"
        
        return state
    
    async def _execute_action(self, state: ChatModifyState) -> ChatModifyState:
        """执行动作"""
        
        logger.info("[ChatModify] 执行动作")
        
        action = state.get("metadata", {}).get("action")
        target_chapter = state.get("target_chapter")
        user_message = state.get("user_message")
        
        from ..skill.executor import get_executor
        from ..skill.base import SkillContext
        
        executor = get_executor()
        
        if action == "modify_chapter":
            # 修改章节
            context = SkillContext(
                project_id=state["project_id"],
                tender_id=state.get("tender_id", ""),
                bid_id=state["bid_id"],
                tender_info=state.get("tender_info", {}),
                extra={
                    "chapter": target_chapter,
                    "user_instruction": user_message,
                },
            )
            
            resolved = rule_loader.resolve_skill_for_chapter(
                str((target_chapter or {}).get("type") or "technical"),
                str((target_chapter or {}).get("name") or (target_chapter or {}).get("title") or ""),
                runtime_modes=["chapter_generate", "cover_toc_generate"],
            )
            result = await executor.execute_skill(resolved.skill_id if resolved else "skill_08_other", context)
            state["skill_result"] = {
                "success": result.success,
                "content": result.content,
                "error": result.error_message,
            }
        
        # TODO: 其他动作实现
        
        return state
    
    async def _feedback_result(self, state: ChatModifyState) -> ChatModifyState:
        """反馈结果"""
        
        logger.info("[ChatModify] 反馈结果")
        
        # 生成反馈消息
        skill_result = state.get("skill_result", {})
        
        if skill_result.get("success"):
            state["modified_content"] = skill_result.get("content")
            state["metadata"]["response"] = "已完成修改"
        else:
            state["metadata"]["response"] = f"修改失败: {skill_result.get('error')}"
        
        state["status"] = AgentStatus.SUCCESS
        state["end_time"] = datetime.now()
        
        return state
    
    async def run(self, initial_state: dict) -> ChatModifyState:
        """运行对话修改"""
        
        state: ChatModifyState = {
            "status": AgentStatus.IDLE,
            "project_id": initial_state.get("project_id", ""),
            "user_id": initial_state.get("user_id", ""),
            "bid_id": initial_state.get("bid_id"),
            "user_message": initial_state.get("user_message", ""),
            "intent": None,
            "target_chapter": None,
            "modification_type": None,
            "original_content": None,
            "modified_content": None,
            "skill_result": None,
            "conversation_id": None,
            "messages": [],
            "understanding_confidence": 0.0,
            "error_message": None,
            "start_time": datetime.now(),
            "end_time": None,
            "metadata": {},
        }
        
        try:
            return await self.graph.ainvoke(state)
        except Exception as e:
            logger.error(f"ChatModifyGraph 执行失败: {str(e)}")
            state["status"] = AgentStatus.FAILED
            state["error_message"] = str(e)
            state["end_time"] = datetime.now()
            return state


# 全局实例
_tender_analysis_graph: TenderAnalysisGraph | None = None
_bid_generation_graph: BidGenerationGraph | None = None
_chat_modify_graph: ChatModifyGraph | None = None


def get_tender_analysis_graph() -> TenderAnalysisGraph:
    """获取招标解析图"""
    global _tender_analysis_graph
    if _tender_analysis_graph is None:
        _tender_analysis_graph = TenderAnalysisGraph()
    return _tender_analysis_graph


def get_bid_generation_graph() -> BidGenerationGraph:
    """获取投标生成图"""
    global _bid_generation_graph
    if _bid_generation_graph is None:
        _bid_generation_graph = BidGenerationGraph()
    return _bid_generation_graph


def get_chat_modify_graph() -> ChatModifyGraph:
    """获取对话修改图"""
    global _chat_modify_graph
    if _chat_modify_graph is None:
        _chat_modify_graph = ChatModifyGraph()
    return _chat_modify_graph
