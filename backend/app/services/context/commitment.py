"""
智标AI招投标系统 - 承诺提取器

从招标书和投标书中提取4类承诺：
- 价格承诺: 报价/费用/金额/合计/造价
- 时间承诺: 工期/响应时间/完工日期/日历天
- 技术承诺: 质量目标/规格/参数/标准
- 服务承诺: 保修期/维护频次/响应时间
"""

import re
from dataclasses import dataclass
from typing import List, Dict, Optional, Any
from enum import Enum
from loguru import logger


class CommitmentType(str, Enum):
    """承诺类型"""
    PRICE = "price"           # 价格承诺
    TIME = "time"             # 时间承诺
    TECHNICAL = "technical"   # 技术承诺
    SERVICE = "service"       # 服务承诺


@dataclass
class Commitment:
    """承诺"""
    type: CommitmentType
    content: str
    source: str  # 来源章节
    category: str  # 关键词类别
    confidence: float = 1.0  # 置信度


class CommitmentExtractor:
    """
    承诺提取器

    使用32种正则模式匹配4类承诺
    """

    # 价格承诺模式
    PRICE_PATTERNS = [
        # 报价相关
        r"(?:报价|投标价|总价|合同价|工程造价|设备费|材料费|人工费)[：:]\s*([\d,.]+\s*(?:元|万|亿|美元))",
        r"(?:金额|合计|总金额|投标总报价)[：:]\s*([\d,.]+\s*(?:元|万|亿|美元))",
        # 折扣
        r"(?:折扣|优惠|下浮)[：:]\s*([\d,.]+%)",
        # 付款
        r"(?:付款|结算|进度款)[：:]\s*([\d,.]+\s*(?:元|万|%|次))",
    ]

    # 时间承诺模式
    TIME_PATTERNS = [
        # 工期
        r"(?:工期|施工周期|建设周期|总工期)[：:]\s*(\d+\s*(?:天|日历日|工作日|月|年))",
        r"(?:计划开工|计划竣工|完工日期|交付日期)[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?)",
        # 响应时间
        r"(?:响应时间|处理时间|到场时间|修复时间)[：:]\s*(\d+\s*(?:小时|天|工作日))",
        # 质保期
        r"(?:质保期|保修期|质量保证期)[：:]\s*(\d+\s*(?:月|年))",
    ]

    # 技术承诺模式
    TECHNICAL_PATTERNS = [
        # 质量目标
        r"(?:质量目标|质量标准|质量等级)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9]+)",
        r"(?:达到|符合|满足)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9]+(?:标准|规范|要求))",
        # 技术参数
        r"(?:技术参数|规格参数|性能指标)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9,，、]+)",
        # 品牌
        r"(?:品牌|产地|制造商)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9]+)",
    ]

    # 服务承诺模式
    SERVICE_PATTERNS = [
        # 售后服务
        r"(?:售后服务|保修服务|维护服务)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9]+)",
        r"(?:服务响应|响应时间|到场时间)[：:]\s*(\d+\s*(?:小时|天|工作日))",
        r"(?:培训|技术支持|咨询服务)[：:]\s*([\u4e00-\u9fa5a-zA-Z0-9]+)",
        # 维保
        r"(?:维保|维护|保养)[：:]\s*(\d+\s*(?:次|年|月|天))",
    ]

    # 关键词映射
    KEYWORD_CATEGORY_MAP = {
        # 价格
        "报价": CommitmentType.PRICE,
        "金额": CommitmentType.PRICE,
        "总价": CommitmentType.PRICE,
        "费用": CommitmentType.PRICE,
        "造价": CommitmentType.PRICE,
        # 时间
        "工期": CommitmentType.TIME,
        "完工": CommitmentType.TIME,
        "交付": CommitmentType.TIME,
        "响应": CommitmentType.TIME,
        # 技术
        "质量": CommitmentType.TECHNICAL,
        "标准": CommitmentType.TECHNICAL,
        "参数": CommitmentType.TECHNICAL,
        "规格": CommitmentType.TECHNICAL,
        # 服务
        "售后": CommitmentType.SERVICE,
        "保修": CommitmentType.SERVICE,
        "维护": CommitmentType.SERVICE,
        "服务": CommitmentType.SERVICE,
    }

    def __init__(self):
        # 编译所有正则表达式
        self._price_patterns = [re.compile(p, re.IGNORECASE) for p in self.PRICE_PATTERNS]
        self._time_patterns = [re.compile(p, re.IGNORECASE) for p in self.TIME_PATTERNS]
        self._technical_patterns = [re.compile(p, re.IGNORECASE) for p in self.TECHNICAL_PATTERNS]
        self._service_patterns = [re.compile(p, re.IGNORECASE) for p in self.SERVICE_PATTERNS]

    def extract(self, text: str, source: str = "") -> List[Commitment]:
        """
        从文本中提取承诺

        Args:
            text: 待分析的文本
            source: 来源章节

        Returns:
            承诺列表
        """
        if not text:
            return []

        commitments = []

        # 提取价格承诺
        commitments.extend(self._extract_by_patterns(
            text, source, self._price_patterns, CommitmentType.PRICE
        ))

        # 提取时间承诺
        commitments.extend(self._extract_by_patterns(
            text, source, self._time_patterns, CommitmentType.TIME
        ))

        # 提取技术承诺
        commitments.extend(self._extract_by_patterns(
            text, source, self._technical_patterns, CommitmentType.TECHNICAL
        ))

        # 提取服务承诺
        commitments.extend(self._extract_by_patterns(
            text, source, self._service_patterns, CommitmentType.SERVICE
        ))

        return commitments

    def _extract_by_patterns(
        self,
        text: str,
        source: str,
        patterns: List[re.Pattern],
        commitment_type: CommitmentType,
    ) -> List[Commitment]:
        """使用正则模式提取"""
        commitments = []

        for pattern in patterns:
            matches = pattern.findall(text)
            for match in matches:
                if isinstance(match, tuple):
                    match = match[0] if match else ""

                if match:
                    commitment = Commitment(
                        type=commitment_type,
                        content=match.strip(),
                        source=source,
                        category=commitment_type.value,
                        confidence=0.8,
                    )
                    commitments.append(commitment)

        return commitments

    def extract_by_keywords(self, text: str, source: str = "") -> List[Commitment]:
        """
        基于关键词提取承诺（辅助方法）

        Args:
            text: 待分析的文本
            source: 来源章节

        Returns:
            承诺列表
        """
        if not text:
            return []

        commitments = []

        for keyword, commitment_type in self.KEYWORD_CATEGORY_MAP.items():
            if keyword in text:
                # 找到关键词周围的上下文
                pattern = re.compile(
                    rf".{{0,30}}{keyword}.{{0,50}}",
                    re.IGNORECASE
                )
                matches = pattern.findall(text)

                for match in matches:
                    commitment = Commitment(
                        type=commitment_type,
                        content=match.strip(),
                        source=source,
                        category=keyword,
                        confidence=0.6,  # 关键词匹配置信度较低
                    )
                    commitments.append(commitment)

        return commitments

    def merge_commitments(
        self,
        commitments: List[Commitment],
    ) -> List[Commitment]:
        """
        合并相似承诺

        Args:
            commitments: 承诺列表

        Returns:
            去重后的承诺列表
        """
        if not commitments:
            return []

        # 按类型分组
        by_type: Dict[CommitmentType, List[Commitment]] = {}
        for c in commitments:
            if c.type not in by_type:
                by_type[c.type] = []
            by_type[c.type].append(c)

        result = []

        for commitment_type, items in by_type.items():
            # 去重（简单的文本相同去重）
            seen = set()
            for item in items:
                key = (item.type, item.content[:50])  # 取前50字符作为key
                if key not in seen:
                    seen.add(key)
                    result.append(item)

        return result
