"""
智标AI招投标系统 - 文档路由
"""

import asyncio
import base64
import json
import re
import time
import uuid
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.constants import DocumentType, MaterialStatus, MaterialType, ProjectStatus
from app.core.deps import get_current_user
from app.database import get_db
from app.exceptions import FileException, NotFoundException
from app.models.document import Document
from app.models.material_checklist import MaterialChecklist
from app.models.project import Project
from app.models.tender_analysis import TenderAnalysis
from app.models.user import User
from app.schemas.common import DataResponse, SuccessResponse
from app.schemas.document import DocumentListResponse, DocumentResponse, DocumentWithContent
from app.schemas.tender_analysis import TenderAnalysisResponse
from app.services.skill.base import SkillContext
from app.services.skill.executor import get_executor
from app.services.llm.factory import get_llm_provider
from app.services.llm.base import LLMMessage
from app.services.workflow import BidWorkflowOrchestrator

settings = get_settings()
router = APIRouter()

# 存储目录
STORAGE_DIR = Path(settings.storage_path)


def _extract_text_from_file(file_path: Path, file_ext: str) -> str:
    if file_ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            texts = [(page.extract_text() or "") for page in reader.pages]
            return "\n".join(texts).strip()
        except Exception:
            import pdfplumber

            texts = []
            with pdfplumber.open(str(file_path)) as pdf:
                for page in pdf.pages:
                    texts.append(page.extract_text() or "")
            return "\n".join(texts).strip()

    if file_ext in {".docx", ".doc"}:
        from docx import Document as DocxDocument

        doc = DocxDocument(str(file_path))
        texts = [p.text for p in doc.paragraphs if p.text]
        return "\n".join(texts).strip()

    raise FileException(f"不支持的文件类型: {file_ext}")


def _fallback_analysis(text: str, project_name: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    requirements = []
    for line in lines:
        if any(key in line for key in ("要求", "应", "需", "必须")):
            requirements.append(line[:200])
        if len(requirements) >= 20:
            break

    if not requirements:
        requirements = ["请根据招标文件逐条响应技术、商务和资质要求。"]

    return {
        "project_name": project_name,
        "budget": None,
        "key_requirements": [
            {
                "category": "关键要求",
                "requirements": requirements,
                "priority": 1,
            }
        ],
        "scoring_criteria": [],
    }


def _infer_chapter_type(title: str) -> str:
    t = (title or "").strip()
    if not t:
        return "technical"
    if any(k in t for k in ("投标函", "授权", "声明", "承诺函", "保证金", "法定代表人")):
        return "declaration"
    if any(k in t for k in ("报价表", "一览表", "偏离表", "明细表", "业绩表", "人员表", "表")):
        return "table"
    if any(k in t for k in ("响应", "应答", "对照", "偏离")):
        return "response"
    if any(k in t for k in ("售后", "服务", "运维", "培训")):
        return "service"
    if any(k in t for k in ("资质", "证书", "证明材料", "附件", "资格")):
        return "material"
    if any(k in t for k in ("目录", "封面")):
        return "directory"
    return "technical"


def _find_bid_format_section(text: str) -> str:
    """
    通用提取“投标文件格式/模板”相关章节：
    - 不依赖固定章号（避免硬编码“第八章”）
    - 基于章节标题语义+正文特征打分，选最像“格式模板章”的章节
    """
    normalized = text.replace("\u3000", " ")
    lines = [line.rstrip() for line in normalized.splitlines()]
    if not lines:
        return normalized[:120000]

    heading_pattern = re.compile(r"^\s*第\s*[一二三四五六七八九十百0-9]+\s*章[^\n]{0,80}$")
    chapter_indices: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        line_norm = re.sub(r"\s+", " ", line).strip()
        if line_norm and heading_pattern.match(line_norm):
            chapter_indices.append((idx, line_norm))

    positive_keywords = [
        "投标文件格式",
        "投标文件组成",
        "投标文件内容",
        "投标文件",
        "格式",
        "模板",
        "第一信封",
        "第二信封",
        "商务文件",
        "技术文件",
        "报价文件",
        "投标函",
        "授权委托书",
        "偏离表",
        "资格审查资料",
        "附件",
    ]
    negative_keywords = [
        "招标公告",
        "投标人须知",
        "评标办法",
        "合同条款",
        "工程量清单",
        "图纸",
        "技术规范",
        "开标",
        "资格预审",
    ]

    def _score_window(start_idx: int, end_idx: int, title: str) -> float:
        score = 0.0
        title_score_text = title or ""
        for k in positive_keywords:
            if k in title_score_text:
                score += 4.0
        for k in negative_keywords:
            if k in title_score_text:
                score -= 5.0

        window_text = "\n".join(lines[start_idx:end_idx])
        compact = re.sub(r"\s+", " ", window_text)
        # 正向证据：模板和空位特征
        score += 1.2 * len(re.findall(r"(投标函|授权|偏离表|一览表|目录|格式)", compact))
        score += 1.5 * len(re.findall(r"(\[[^\]]+\]|\{[^}]+\}|_{3,}|（\s*）)", compact))
        score += 0.8 * len(re.findall(r"\S\s{4,}\S", window_text))
        # 负向证据：目录页常见点线和页码
        score -= 1.0 * len(re.findall(r"\.{8,}", window_text))
        score -= 0.6 * len(re.findall(r"\b\d{1,3}\b", "\n".join(lines[start_idx:start_idx + 20])))
        return score

    # 有明确章节标题时，按章节候选打分
    if chapter_indices:
        candidates: list[tuple[float, int, int]] = []
        for i, (start, title) in enumerate(chapter_indices):
            end = chapter_indices[i + 1][0] if i + 1 < len(chapter_indices) else len(lines)
            # 过短章节直接跳过
            if end - start < 20:
                continue
            score = _score_window(start, end, title)
            candidates.append((score, start, end))

        if candidates:
            best = max(candidates, key=lambda x: x[0])
            best_score, best_start, best_end = best
            # 低分候选回退到关键词窗口策略
            if best_score >= 2:
                return "\n".join(lines[best_start:best_end])[:120000]

    # 无明确章节或评分不足时：关键词窗口兜底
    window = 240
    step = 60
    best_score = float("-inf")
    best_range = (0, min(len(lines), window))
    for s in range(0, max(1, len(lines) - window + 1), step):
        e = min(len(lines), s + window)
        text_block = "\n".join(lines[s:e])
        score = 0.0
        score += sum(text_block.count(k) for k in positive_keywords)
        score -= sum(text_block.count(k) for k in negative_keywords) * 1.3
        score += len(re.findall(r"(\[[^\]]+\]|\{[^}]+\}|_{3,}|（\s*）|\S\s{4,}\S)", text_block))
        if score > best_score:
            best_score = score
            best_range = (s, e)
    s, e = best_range
    return "\n".join(lines[s:e])[:120000]


def _extract_section_by_heading(text: str, heading: str) -> str:
    """
    基于已知章节标题精准定位章节正文（优先策略）：
    - 从 heading 行开始
    - 到下一个“第X章”标题前结束
    """
    if not text or not heading:
        return ""

    lines = [line.rstrip() for line in text.replace("\u3000", " ").splitlines()]
    heading_norm = re.sub(r"\s+", "", heading)
    if not heading_norm:
        return ""

    candidate_indices = []
    for i, line in enumerate(lines):
        line_norm = re.sub(r"\s+", "", line)
        if not line_norm or heading_norm not in line_norm:
            continue
        candidate_indices.append(i)

    if not candidate_indices:
        return ""

    # 优先选择“正文中的真实章标题”，避开目录页的点线+页码行和前部目录区。
    best_idx = None
    best_score = float("-inf")
    chapter_pattern = re.compile(r"^\s*第\s*[一二三四五六七八九十百0-9]+\s*章")
    for i in candidate_indices:
        line = lines[i]
        score = 0.0
        if chapter_pattern.match(line):
            score += 4.0
        if not _is_toc_like_line(line):
            score += 2.0
        if "................................................................" in line:
            score -= 4.0
        if re.search(r"\s\d{1,4}\s*$", line):
            score -= 3.0
        if i > max(50, len(lines) // 5):
            score += 3.0
        if i > max(100, len(lines) // 3):
            score += 2.0
        if score > best_score:
            best_score = score
            best_idx = i

    start_idx = best_idx
    if start_idx is None:
        return ""

    chapter_pattern = re.compile(r"^\s*第\s*[一二三四五六七八九十百0-9]+\s*章")
    end_idx = len(lines)
    for j in range(start_idx + 1, len(lines)):
        if chapter_pattern.match(lines[j]):
            end_idx = j
            break

    block = "\n".join(lines[start_idx:end_idx]).strip()
    return block[:160000]


def _extract_directory_from_format_section(section_text: str) -> list[dict]:
    lines = [re.sub(r"\s+", " ", line).strip() for line in section_text.splitlines()]
    lines = [line for line in lines if line]

    def _is_noise(line: str) -> bool:
        if _is_toc_like_line(line):
            return True
        if re.search(r"\s\d{1,4}$", line):
            return True
        if len(line) > 100:
            return True
        if any(p in line for p in ("。", "；", "，")):
            return True
        if any(k in line for k in ("万元", "净资产", "流动资产", "现金流量")):
            return True
        return False

    # 目录结构优先：一级（中文数字+顿号） + 二级（（一））
    top_pattern = re.compile(r"^[一二三四五六七八九十百]+、\s*[^。；，]{1,60}$")
    sub_pattern = re.compile(r"^（[一二三四五六七八九十百]+）\s*[^。；，]{1,80}$")

    top_entries: list[dict] = []
    current_top: dict | None = None
    for line in lines:
        if _is_noise(line):
            continue
        if top_pattern.match(line):
            if current_top:
                top_entries.append(current_top)
            current_top = {"chapter": line.rstrip("：:"), "sections": [], "type": _infer_chapter_type(line)}
            continue
        if sub_pattern.match(line) and current_top is not None:
            current_top["sections"].append(line)

    if current_top:
        top_entries.append(current_top)

    # 若识别到标准层级目录，优先返回一级目录（含子目录）
    if top_entries:
        # 去重
        seen = set()
        uniq = []
        for item in top_entries:
            key = item["chapter"]
            if key in seen:
                continue
            seen.add(key)
            # section 去重
            sec_seen = set()
            sec_uniq = []
            for sec in item.get("sections", []):
                if sec not in sec_seen:
                    sec_seen.add(sec)
                    sec_uniq.append(sec)
            item["sections"] = sec_uniq[:50]
            uniq.append(item)
        return uniq[:20]

    # 回退：章级标题提取
    chapter_lines: list[str] = []
    chapter_patterns = [
        r"^第[一二三四五六七八九十百0-9]+章\s*.+$",
        r"^[一二三四五六七八九十百]+、\s*.+$",
    ]
    for line in lines:
        if _is_noise(line):
            continue
        if any(re.match(p, line) for p in chapter_patterns):
            chapter_lines.append(line.rstrip("：:"))

    seen = set()
    unique_titles: list[str] = []
    for line in chapter_lines:
        if line not in seen:
            seen.add(line)
            unique_titles.append(line)
    unique_titles = unique_titles[:40]
    return [{"chapter": title, "sections": [], "type": _infer_chapter_type(title)} for title in unique_titles]


def _extract_templates_and_slots(section_text: str, directory: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    template_items: list[dict] = []
    slot_list: list[dict] = []
    fragments: list[dict] = []

    placeholder_pattern = re.compile(
        r"(\[[^\]]{1,40}\]|\{[^}]{1,40}\}|_{3,}|（\s*）|〔\s*〕|【\s*】)"
    )
    blank_span_pattern = re.compile(r"\S\s{4,}\S")
    lines = section_text.splitlines()
    line_count = len(lines)

    def _normalize_for_match(s: str) -> str:
        return re.sub(r"[\s:：()（）]", "", s or "").strip()

    def _collect_window(idx: int, before: int = 2, after: int = 10) -> str:
        s = max(0, idx - before)
        e = min(line_count, idx + after + 1)
        block = "\n".join(lines[s:e]).strip()
        return block[:2400]

    # 优先按目录标题就近抽取模板片段
    for item in directory:
        title = str(item.get("chapter") or "").strip()
        if not title:
            continue
        norm_title = _normalize_for_match(title)
        candidate_indices: list[int] = []
        for i, line in enumerate(lines):
            if _is_toc_like_line(line):
                continue
            norm_line = _normalize_for_match(line)
            if title in line or (norm_title and norm_title in norm_line):
                candidate_indices.append(i)
        if not candidate_indices:
            continue

        # 从多个候选中选“最像模板正文”的位置，避免误命中目录页首条
        best_block = ""
        best_score = float("-inf")
        for idx in candidate_indices[:12]:
            block = _collect_window(idx)
            if not block:
                continue
            score = 0.0
            score += 2.0 * len(placeholder_pattern.findall(block))
            score += 1.5 * len(re.findall(r"(投标函|附录|授权委托书|报价表|偏离表|声明|承诺)", block))
            score += 1.2 * len(re.findall(r"(\[[^\]]+\]|\{[^}]+\}|_{3,}|（\s*）)", block))
            score -= 2.0 * len(re.findall(r"\.{6,}\s*\d{1,4}", block))
            score -= 0.8 * len(re.findall(r"^\s*\d+\s*$", block, flags=re.M))
            if score > best_score:
                best_score = score
                best_block = block

        block = best_block
        if not block:
            continue
        # 仅保留更像模板/表格/应答结构的片段
        chapter_type = _infer_chapter_type(title)
        if not (
            placeholder_pattern.search(block)
            or "|" in block
            or "招标要求" in block
            or "投标响应" in block
            or "偏离" in block
            or chapter_type in {"declaration", "table", "response"}
        ):
            continue

        template_items.append({"chapter": title, "title": title, "content": block})
        fragments.append({"chapter": title, "title": title, "content": block})

        for m in placeholder_pattern.finditer(block):
            label = m.group(1).strip()
            slot_list.append(
                {
                    "chapter": title,
                    "slot_id": f"slot_{len(slot_list)+1}",
                    "label": label,
                    "type": "placeholder",
                    "required": True,
                }
            )
        # 处理“空格留白”型坑位（PDF常见）
        for line in block.splitlines():
            if blank_span_pattern.search(line):
                label = re.sub(r"\s{4,}", "[待填]", line.strip())
                slot_list.append(
                    {
                        "chapter": title,
                        "slot_id": f"slot_{len(slot_list)+1}",
                        "label": label[:120],
                        "type": "placeholder",
                        "required": True,
                    }
                )

    # 去重
    def _uniq_dicts(items: list[dict], key_fields: tuple[str, ...]) -> list[dict]:
        seen_keys = set()
        result = []
        for it in items:
            key = tuple(str(it.get(k) or "") for k in key_fields)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            result.append(it)
        return result

    template_items = _uniq_dicts(template_items, ("chapter", "content"))
    fragments = _uniq_dicts(fragments, ("chapter", "content"))
    slot_list = _uniq_dicts(slot_list, ("chapter", "label"))
    return template_items, slot_list, fragments


def _extract_directory_listing_block(section_text: str) -> str:
    lines = [line.rstrip() for line in section_text.splitlines()]
    if not lines:
        return section_text[:4000]

    start_idx = None
    end_idx = None
    for idx, line in enumerate(lines):
        normalized = re.sub(r"\s+", "", line)
        if "目录" in normalized:
            start_idx = idx
            break

    if start_idx is None:
        for idx, line in enumerate(lines):
            normalized = re.sub(r"\s+", "", line)
            if re.match(r"^[一二三四五六七八九十百]+、", normalized):
                start_idx = idx
                break

    if start_idx is None:
        return section_text[:5000]

    for idx in range(start_idx + 1, len(lines)):
        normalized = re.sub(r"\s+", "", lines[idx])
        if re.match(r"^[一二三四五六七八九十百]+、", normalized) and idx > start_idx + 3:
            window = "\n".join(lines[start_idx:idx + 20])
            if "投标函" in window or "基本情况表" in window or "施工组织设计" in window:
                end_idx = idx + 20
                break
        if re.match(r"^\d{3,}$", normalized) and idx > start_idx + 20:
            end_idx = idx
            break

    block = "\n".join(lines[start_idx:end_idx]).strip() if end_idx else "\n".join(lines[start_idx:start_idx + 120]).strip()
    return block[:8000]


def _normalize_heading_text(value: str) -> str:
    return re.sub(r"[\s:：;；()（）.【】\[\]-]", "", value or "").strip()


def _extract_node_window_text(section_text: str, chapter_nodes: list[dict], target_node: dict) -> str:
    lines = [line.rstrip() for line in section_text.splitlines()]
    if not lines:
        return ""

    ordered_nodes = [node for node in chapter_nodes if isinstance(node, dict) and str(node.get("chapter") or node.get("title") or "").strip()]
    title = str(target_node.get("title") or target_node.get("chapter") or "").strip()
    level = int(target_node.get("level") or 1)
    normalized_title = _normalize_heading_text(title)
    if not normalized_title:
        return ""

    candidate_indices: list[int] = []
    for idx, line in enumerate(lines):
        if normalized_title and normalized_title in _normalize_heading_text(line):
            candidate_indices.append(idx)
    if not candidate_indices:
        return ""

    def _score_candidate(idx: int) -> float:
        score = 0.0
        line = lines[idx]
        if not _is_toc_like_line(line):
            score += 2.0
        if idx > 30:
            score += 1.5
        if idx > 80:
            score += 1.5
        block_preview = "\n".join(lines[idx : min(len(lines), idx + 25)])
        score += 1.2 * len(re.findall(r"(\[[^\]]+\]|\{[^}]+\}|_{3,}|（\s*）|\S\s{4,}\S)", block_preview))
        score += 0.5 * len(re.findall(r"(投标人：|法定代表人：|地址：|电话：|附：|注：|说明|序号)", block_preview))
        if "目录" in re.sub(r"\s+", "", "\n".join(lines[max(0, idx - 3) : idx + 3])):
            score -= 3.0
        return score

    start_idx = max(candidate_indices, key=_score_candidate)
    if start_idx is None:
        return ""

    target_idx = next((i for i, node in enumerate(ordered_nodes) if str(node.get("chapter_uid") or node.get("node_id") or "") == str(target_node.get("chapter_uid") or target_node.get("node_id") or "")), -1)
    end_idx = len(lines)
    for next_node in ordered_nodes[target_idx + 1 :] if target_idx >= 0 else ordered_nodes:
        next_title = str(next_node.get("title") or next_node.get("chapter") or "").strip()
        next_level = int(next_node.get("level") or 1)
        if not next_title or next_level < level:
            continue
        if next_level <= level:
            normalized_next = _normalize_heading_text(next_title)
            for idx in range(start_idx + 1, len(lines)):
                if normalized_next and normalized_next in _normalize_heading_text(lines[idx]):
                    end_idx = idx
                    break
            break

    window = "\n".join(lines[start_idx:end_idx]).strip()
    return window[:12000]


def _extract_requirements_from_text(text: str, limit: int = 60) -> list[str]:
    reqs: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if len(line) < 6 or len(line) > 180:
            continue
        if re.search(r"\.{6,}\s*\d{1,4}$", line):
            continue
        if re.search(r"^第?\s*\d+\s*页", line):
            continue
        if re.search(r"^\d+$", line):
            continue
        if line.count("。") > 2:
            continue
        if any(k in line for k in ("要求", "应", "需", "必须", "不得", "满足")):
            reqs.append(line)
        if len(reqs) >= limit:
            break
    # 去重
    seen = set()
    uniq = []
    for r in reqs:
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    return uniq


def _extract_header_value(line: str) -> Optional[str]:
    """
    从“字段名：字段值”或“字段名 字段值”类文本中抽取值。
    """
    if not line:
        return None
    m = re.search(r"[：:]\s*(.+)$", line)
    if m:
        value = m.group(1).strip()
        return value[:200] if value else None
    # 兼容“字段名  字段值”
    m2 = re.search(r"\s{2,}(.+)$", line)
    if m2:
        value = m2.group(1).strip()
        return value[:200] if value else None
    return None


def _is_toc_like_line(line: str) -> bool:
    """
    判断是否目录页噪声行（点线 + 页码）。
    """
    if re.search(r"\.{6,}\s*\d{1,4}$", line):
        return True
    return False


def _find_field_value(lines: list[str], keywords: list[str], max_len: int = 200) -> tuple[Optional[str], Optional[str]]:
    """
    通用字段抽取：按关键词扫描，优先取“键值对”格式，回退整行。
    返回 (value, evidence_line)。
    """
    for i, line in enumerate(lines):
        if _is_toc_like_line(line):
            continue
        normalized = re.sub(r"\s+", "", line)
        if any(k in normalized for k in keywords):
            value = _extract_header_value(line)
            if value:
                return value[:max_len], line[:220]
            # 回退尝试下一行
            if i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if 2 <= len(nxt) <= max_len and "第" not in nxt[:3]:
                    return nxt[:max_len], f"{line[:120]} -> {nxt[:120]}"
            return line[:max_len], line[:220]
    return None, None


def _extract_time_like_fields(text: str, label_keywords: list[str]) -> tuple[Optional[str], Optional[str]]:
    lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]
    dt_pattern = re.compile(
        r"(\d{4}\s*[年\-/]\s*\d{1,2}\s*[月\-/]\s*\d{1,2}\s*(?:日)?(?:\s*\d{1,2}[:：]\d{2})?|"
        r"\d{1,2}\s*月\s*\d{1,2}\s*日(?:\s*\d{1,2}[:：]\d{2})?|"
        r"\d{1,2}\s*[-/]\s*\d{1,2}(?:\s+\d{1,2}[:：]\d{2})?)"
    )
    for line in lines:
        if _is_toc_like_line(line):
            continue
        normalized = re.sub(r"\s+", "", line)
        if any(k in normalized for k in label_keywords):
            if any(x in line for x in ("￥", "元", "万元")) and not any(y in line for y in ("年", "月", "日", "-", "/")):
                continue
            m = dt_pattern.search(line)
            if m:
                return m.group(1).strip(), line[:220]
            value = _extract_header_value(line)
            if value:
                return value[:120], line[:220]
            return line[:120], line[:220]
    return None, None


def _collect_lines_by_keywords(
    lines: list[str],
    include_keywords: list[str],
    exclude_keywords: Optional[list[str]] = None,
    max_items: int = 8,
) -> list[str]:
    items: list[str] = []
    exclude_keywords = exclude_keywords or []
    for line in lines:
        if _is_toc_like_line(line):
            continue
        if len(line) > 240:
            continue
        nline = re.sub(r"\s+", "", line)
        if any(k in nline for k in include_keywords):
            if any(k in nline for k in exclude_keywords):
                continue
            items.append(line[:220])
        if len(items) >= max_items:
            break
    seen: set[str] = set()
    uniq: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq


def _extract_list_block(lines: list[str], heading_keywords: list[str], stop_keywords: list[str], max_items: int = 10) -> list[str]:
    """
    从某类标题下抓取若干条要点，不依赖固定章节号。
    """
    items: list[str] = []
    collecting = False
    for raw in lines:
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if _is_toc_like_line(line):
            continue
        nline = re.sub(r"\s+", "", line)
        if any(k in nline for k in heading_keywords):
            collecting = True
            continue
        if collecting and any(k in nline for k in stop_keywords):
            break
        if collecting:
            if len(line) > 220 or re.search(r"\.{6,}\s*\d{1,4}$", line):
                continue
            if re.match(r"^[（(]?[一二三四五六七八九十0-9]+[）).、]", line) or any(k in line for k in ("应", "须", "不得", "必须", "满足", "提供")):
                items.append(line[:220])
            if len(items) >= max_items:
                break
    # 去重
    seen: set[str] = set()
    uniq: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq


def _find_format_chapter_info(text: str) -> dict:
    """
    定位“投标文件格式”章节信息（通用，不依赖固定章号）。
    """
    lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]
    chapter_pattern = re.compile(r"^(第\s*[一二三四五六七八九十百0-9]+\s*章)\s*(.+)$")
    for line in lines:
        if _is_toc_like_line(line):
            continue
        m = chapter_pattern.match(line)
        if not m:
            continue
        title = line
        if any(k in title for k in ("投标文件格式", "投标文件构成", "投标文件组成", "文件格式")):
            return {"value": title[:120], "evidence": line[:220]}
    # 兜底：匹配任意出现“投标文件格式”的行
    for line in lines:
        if _is_toc_like_line(line):
            continue
        if "投标文件格式" in line:
            return {"value": line[:120], "evidence": line[:220]}
    return {"value": None, "evidence": None}


def _extract_composition_form(lines: list[str], bid_deadline_value: Optional[str]) -> dict:
    """
    提取“投标文件组成形式”摘要：如第一/第二信封、份数、正副本、电子版、密封分册等。
    """
    hits: list[str] = []
    keywords = ("第一信封", "第二信封", "正本", "副本", "份数", "电子版", "电子文件", "分册", "分卷", "密封", "投标文件组成")
    for line in lines:
        if _is_toc_like_line(line):
            continue
        if len(line) > 220:
            continue
        nline = re.sub(r"\s+", "", line)
        if any(k in nline for k in keywords):
            hits.append(line[:160])
        if len(hits) >= 8:
            break

    # 去重并拼接摘要
    uniq: list[str] = []
    seen: set[str] = set()
    for h in hits:
        if h not in seen:
            seen.add(h)
            uniq.append(h)
    if uniq:
        return {"value": "；".join(uniq[:4])[:260], "evidence": uniq[0][:220]}

    # 回退：至少保留“投标递交截止时间”上下文，避免空白
    if bid_deadline_value:
        return {"value": f"未直接识别到份数/正副本，已识别投标文件递交截止时间：{bid_deadline_value}", "evidence": None}
    return {"value": None, "evidence": None}


def _extract_parse_profile(text: str) -> dict:
    """
    解析阶段固定字段框架（通用）：
    按字段模板逐项填充，缺失字段显式返回 null，便于前端展示“已识别/未识别”。
    """
    lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]

    def _field(keywords: list[str], max_len: int = 200) -> dict:
        value, evidence = _find_field_value(lines, keywords, max_len=max_len)
        return {"value": value, "evidence": evidence}

    def _time_field(keywords: list[str]) -> dict:
        value, evidence = _extract_time_like_fields(text, keywords)
        return {"value": value, "evidence": evidence}

    project_basic_info = {
        "project_name": _field(["项目名称", "招标项目名称"]),
        "project_no": _field(["项目编号", "招标编号", "标段编号", "采购编号"]),
        "project_location": _field(["项目地点", "建设地点", "实施地点", "服务地点"]),
        "tender_method": _field(["招标方式", "采购方式", "招标组织形式"]),
        "funding_source_and_status": _field(["资金来源", "资金落实", "资金情况"]),
        "bid_open_time": _time_field(["开标时间", "开标日期"]),
        "bid_deadline": _time_field(["投标截止时间", "递交截止时间", "提交截止时间"]),
        "bid_open_location": _field(["开标地点"]),
        "bid_submission_location": _field(["投标地点", "递交地点", "提交地点"]),
    }

    tender_org_info = {
        "tenderer_name": _field(["招标人", "采购人"]),
        "tenderer_address": _field(["招标人地址", "采购人地址"]),
        "tenderer_contact": _field(["招标人联系方式", "采购人联系方式", "联系人", "联系电话"]),
        "agency_name": _field(["招标代理", "采购代理", "代理机构"]),
        "agency_address": _field(["招标代理地址", "采购代理地址", "代理机构地址"]),
        "agency_contact": _field(["招标代理联系方式", "采购代理联系方式", "代理机构联系方式"]),
        "bid_bond_amount": _field(["投标保证金", "保证金金额", "投标担保金额"]),
        "agency_fee": _field(["招标代理费", "代理服务费", "中标服务费"]),
    }

    registration_deadline = _time_field(
        [
            "报名截止",
            "报名时间",
            "获取招标文件截止",
            "获取采购文件截止",
            "投标文件递交截止时间",
            "投标截止时间",
            "递交截止时间",
        ]
    )
    if not registration_deadline.get("value"):
        registration_deadline = project_basic_info["bid_deadline"]

    registration_requirements_list = _collect_lines_by_keywords(
        lines,
        include_keywords=[
            "报名",
            "获取招标文件",
            "获取采购文件",
            "购买招标文件",
            "投标文件递交",
            "递交投标文件",
            "投标截止",
        ],
        exclude_keywords=["保证金", "投标总报价", "评标价"],
        max_items=10,
    )
    registration_info = {
        "registration_deadline": registration_deadline,
        "registration_requirements": {
            "value": "；".join(registration_requirements_list[:4])[:260] if registration_requirements_list else (_field(["报名要求", "报名条件", "获取招标文件", "获取采购文件"], max_len=260).get("value")),
            "evidence": registration_requirements_list[0][:220] if registration_requirements_list else (_field(["报名要求", "报名条件", "获取招标文件", "获取采购文件"], max_len=260).get("evidence")),
        },
    }

    qualification_rejection = {
        "bidder_qualification_requirements": _extract_list_block(
            lines,
            heading_keywords=["资格要求", "资质要求", "投标人资格", "申请人资格"],
            stop_keywords=["评标办法", "报价要求", "投标文件格式", "投标文件组成"],
            max_items=12,
        ),
        "deviation_requirements": _extract_list_block(
            lines,
            heading_keywords=["偏离", "偏差", "响应要求"],
            stop_keywords=["评标办法", "报价要求", "签字", "盖章"],
            max_items=8,
        ),
        "rejection_conditions": _extract_list_block(
            lines,
            heading_keywords=["废标", "否决投标", "无效投标", "不予受理"],
            stop_keywords=["评标办法", "合同条款", "技术规范"],
            max_items=12,
        ),
    }

    business_terms = {
        "pricing_requirements": _extract_list_block(
            lines,
            heading_keywords=["报价要求", "投标报价", "报价方式", "最高投标限价", "控制价"],
            stop_keywords=["评标办法", "投标文件组成", "签字", "盖章"],
            max_items=10,
        ),
        "business_terms": _extract_list_block(
            lines,
            heading_keywords=["商务条款", "合同条款", "付款方式", "履约期限", "工期要求"],
            stop_keywords=["技术要求", "投标文件格式", "评标办法"],
            max_items=12,
        ),
    }

    format_chapter_info = _find_format_chapter_info(text)
    document_composition = {
        "composition_form": _extract_composition_form(lines, project_basic_info["bid_deadline"]["value"]),
        "has_bid_directory_or_chapter_template": {
            "value": bool(format_chapter_info.get("value")) or bool(re.search(r"(目录|投标文件格式|投标文件组成)", text)),
            "evidence": format_chapter_info.get("evidence") or ("命中目录/格式章节关键词" if re.search(r"(目录|投标文件格式|投标文件组成)", text) else None),
        },
        "format_chapter_location": format_chapter_info,
    }

    scoring_requirements = {
        "scoring_summary": _extract_list_block(
            lines,
            heading_keywords=["评标办法", "评分标准", "评审标准", "打分"],
            stop_keywords=["合同条款", "投标文件格式", "技术规范"],
            max_items=12,
        ),
    }

    sign_seal_packaging = {
        "signature_and_seal_requirements": _extract_list_block(
            lines,
            heading_keywords=["签字", "盖章", "签署"],
            stop_keywords=["开标", "评标办法", "合同条款"],
            max_items=8,
        ),
        "packaging_and_sealing_requirements": _extract_list_block(
            lines,
            heading_keywords=["封标", "密封", "封套", "包装要求", "递交方式"],
            stop_keywords=["开标", "评标办法", "合同条款"],
            max_items=8,
        ),
    }

    return {
        "project_basic_info": project_basic_info,
        "tender_org_info": tender_org_info,
        "registration_info": registration_info,
        "qualification_and_rejection": qualification_rejection,
        "pricing_and_business_terms": business_terms,
        "bid_document_composition": document_composition,
        "evaluation_requirements": scoring_requirements,
        "signature_seal_and_packaging": sign_seal_packaging,
    }


def _merge_deep_dict(base: dict, patch: dict) -> dict:
    result = dict(base or {})
    for k, v in (patch or {}).items():
        old = result.get(k)
        if isinstance(old, dict) and isinstance(v, dict):
            result[k] = _merge_deep_dict(old, v)
            continue
        if isinstance(v, list):
            current = old if isinstance(old, list) else []
            merged = list(current)
            for item in v:
                if item not in merged:
                    merged.append(item)
            result[k] = merged
            continue
        if old in (None, "", [], {}):
            result[k] = v
        else:
            result[k] = old
    return result


def _collect_empty_paths(profile: dict) -> list[str]:
    empty_paths: list[str] = []

    def _walk(node: object, path: str) -> None:
        if isinstance(node, dict):
            if "value" in node:
                if node.get("value") in (None, "", [], {}):
                    empty_paths.append(path)
                return
            if not node:
                empty_paths.append(path)
                return
            for key, value in node.items():
                nxt = f"{path}.{key}" if path else key
                _walk(value, nxt)
            return
        if isinstance(node, list):
            if len(node) == 0:
                empty_paths.append(path)
            return
        if node in (None, "", [], {}):
            empty_paths.append(path)

    _walk(profile or {}, "")
    return [p for p in empty_paths if p]


def _verify_parse_profile(parse_profile: dict) -> dict:
    """
    解析质量校验（Verifier）：
    - 计算字段覆盖率
    - 给出缺失路径
    - 给出建议补抽任务
    """
    empty_paths = _collect_empty_paths(parse_profile or {})
    total_fields = 1
    try:
        total_fields = len(empty_paths) + len([x for x in json.dumps(parse_profile or {}, ensure_ascii=False) if x == ":"]) // 3
    except Exception:
        total_fields = max(1, len(empty_paths))
    total_fields = max(total_fields, len(empty_paths), 1)
    covered = max(0, total_fields - len(empty_paths))
    coverage = round(covered / total_fields, 3)

    task_map = {
        "registration_info.registration_deadline": "announcement_timeline",
        "registration_info.registration_requirements": "announcement_timeline",
        "project_basic_info.bid_deadline": "announcement_timeline",
        "project_basic_info.bid_open_time": "announcement_timeline",
        "bid_document_composition.composition_form": "composition_and_format",
        "bid_document_composition.has_bid_directory_or_chapter_template": "composition_and_format",
        "bid_document_composition.format_chapter_location": "composition_and_format",
        "qualification_and_rejection.bidder_qualification_requirements": "qualification_rejection",
        "qualification_and_rejection.deviation_requirements": "qualification_rejection",
        "qualification_and_rejection.rejection_conditions": "qualification_rejection",
        "evaluation_requirements.scoring_summary": "evaluation_rules",
        "tender_org_info.tenderer_name": "organization_info",
    }

    suggested_tasks: list[str] = []
    for path in empty_paths:
        for key, task in task_map.items():
            if path == key or path.startswith(key):
                if task not in suggested_tasks:
                    suggested_tasks.append(task)

    critical_checks = [
        "registration_info.registration_deadline",
        "bid_document_composition.format_chapter_location",
        "bid_document_composition.has_bid_directory_or_chapter_template",
    ]
    critical_missing = [x for x in critical_checks if x in empty_paths]

    return {
        "coverage": coverage,
        "missing_paths": empty_paths[:120],
        "critical_missing": critical_missing,
        "suggested_tasks": suggested_tasks,
    }


async def _route_repair_tasks_via_llm(document_text: str, verify_result: dict) -> list[str]:
    """
    LLM 路由器：基于缺失字段，动态选择需要补抽的任务（Skill级任务）。
    """
    allowed_tasks = [
        "announcement_timeline",
        "composition_and_format",
        "qualification_rejection",
        "evaluation_rules",
        "organization_info",
    ]
    try:
        provider = get_llm_provider()
        prompt = f"""你是招标解析任务路由器。根据解析缺失情况，选择最需要补抽的任务。

允许任务：
{json.dumps(allowed_tasks, ensure_ascii=False)}

当前校验结果：
{json.dumps(verify_result, ensure_ascii=False)[:4000]}

招标书片段（前12000字）：
{document_text[:12000]}

返回JSON：
{{"tasks": ["announcement_timeline", "composition_and_format"]}}

规则：
1) 仅从允许任务中选；
2) 最多返回3个任务；
3) 若信息已足够，可返回空数组。
"""
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=220,
        )
        m = re.search(r"\{[\s\S]*\}", response.content or "")
        parsed = json.loads(m.group(0) if m else response.content)
        tasks = parsed.get("tasks") if isinstance(parsed, dict) else []
        if not isinstance(tasks, list):
            return []
        result = []
        for t in tasks:
            ts = str(t).strip()
            if ts in allowed_tasks and ts not in result:
                result.append(ts)
            if len(result) >= 3:
                break
        return result
    except Exception:
        return []


def _extract_structured_from_document(text: str) -> dict:
    """
    非LLM结构化提取：目录框架、模板片段、坑位清单。
    """
    section_text = _find_bid_format_section(text)
    directory = _extract_directory_from_format_section(section_text)
    templates, slots, fragments = _extract_templates_and_slots(section_text, directory)
    return {
        "bid_directory_framework": directory,
        "format_templates": templates,
        "slot_list": slots,
        "original_template_fragments": fragments,
    }


def _build_material_items_from_analysis(analysis_payload: dict) -> list[dict]:
    """
    基于解析结果生成“待补充材料”清单（通用逻辑）：
    优先使用 slot_list；不足时从目录推断材料类条目。
    """
    items: list[dict] = []
    slot_list = analysis_payload.get("slot_list") or []
    directory = analysis_payload.get("bid_directory_framework") or []

    for idx, slot in enumerate(slot_list, 1):
        chapter = str(slot.get("chapter") or "待补章节").strip()
        label = str(slot.get("label") or f"待补充项{idx}").strip()
        slot_type = str(slot.get("type") or "placeholder")
        items.append(
            {
                "category": chapter[:100],
                "name": label[:200],
                "description": f"来源章节：{chapter}；类型：{slot_type}",
                "is_required": bool(slot.get("required", True)),
                "material_type": MaterialType.FILL if slot_type == "placeholder" else MaterialType.UPLOAD,
                "status": MaterialStatus.PENDING,
                "sort_order": idx,
                "extra": {"source": "slot_list", "slot": slot},
            }
        )

    # 若 slot_list 为空或太少，从目录补推一些材料项
    if len(items) < 5:
        extra_idx = len(items)
        material_keywords = ("材料", "资质", "证书", "证明", "附件", "业绩", "人员", "保证金")
        for entry in directory:
            title = str(entry.get("chapter") or "").strip()
            if not title:
                continue
            if entry.get("type") == "material" or any(k in title for k in material_keywords):
                extra_idx += 1
                items.append(
                    {
                        "category": "材料补充",
                        "name": title[:200],
                        "description": "从目录识别的待补材料项，请上传对应证明文件",
                        "is_required": True,
                        "material_type": MaterialType.UPLOAD,
                        "status": MaterialStatus.PENDING,
                        "sort_order": extra_idx,
                        "extra": {"source": "directory", "chapter": title},
                    }
                )
            if len(items) >= 30:
                break

    # 去重
    seen = set()
    uniq: list[dict] = []
    for item in items:
        key = (item.get("category"), item.get("name"))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    return uniq


def _parse_skill_json_content(content: str) -> dict:
    text = (content or "").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            return {}
        try:
            return json.loads(match.group(0))
        except Exception:
            return {}


def _build_requirements_text(key_requirements: list[dict]) -> str:
    lines: list[str] = []
    for item in key_requirements or []:
        category = str(item.get("category") or "").strip()
        requirements = item.get("requirements") or []
        if category:
            lines.append(f"[{category}]")
        for req in requirements:
            req_text = str(req).strip()
            if req_text:
                lines.append(f"- {req_text}")
    return "\n".join(lines[:80])


def _normalize_search_text(value: str) -> str:
    return re.sub(r"[\s:：;；、,.，。()（）]", "", str(value or "")).strip()


def _clean_table_rows(rows: list[list[object]]) -> list[list[str]]:
    if not rows:
        return []

    normalized = [[str(cell or "").strip() for cell in row] for row in rows]
    normalized = [row for row in normalized if any(cell for cell in row)]
    if not normalized:
        return []

    max_cols = max(len(row) for row in normalized)
    normalized = [row + [""] * (max_cols - len(row)) for row in normalized]

    keep_cols = []
    for col_idx in range(max_cols):
        if any((row[col_idx] or "").strip() for row in normalized):
            keep_cols.append(col_idx)

    if not keep_cols:
        return []

    compact = [[row[col_idx] for col_idx in keep_cols] for row in normalized]
    return compact


def _table_rows_to_html(rows: list[list[str]]) -> str:
    if not rows:
        return ""

    parts = ['<table style="width:100%; border-collapse:collapse; table-layout:fixed; font-size:12px;">']
    for row in rows:
        parts.append("<tr>")
        for cell in row:
            text = (
                str(cell or "")
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
            )
            parts.append(
                '<td style="border:1px solid #cbd5e1; padding:6px 8px; vertical-align:middle; text-align:center; word-break:break-word;">'
                f"{text or '&nbsp;'}"
                "</td>"
            )
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)


def _extract_table_artifact_from_pdf(file_path: str, node_title: str) -> dict:
    target = _normalize_search_text(node_title)
    if not file_path or not target or not str(file_path).lower().endswith(".pdf"):
        return {}

    try:
        import pdfplumber
    except Exception:
        return {}

    title_pattern = re.compile(re.escape(target))
    best_page = None
    best_tables = None
    best_score = float("-inf")

    try:
        with pdfplumber.open(file_path) as pdf:
            for page_index, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                compact = _normalize_search_text(text)
                if not compact or not title_pattern.search(compact):
                    continue

                title_pos = compact.find(target)
                tables = page.extract_tables(
                    table_settings={"vertical_strategy": "lines", "horizontal_strategy": "lines"}
                ) or []
                score = len(tables) * 10
                if 0 <= title_pos < 200:
                    score += 8
                elif title_pos >= 0:
                    score += 3
                if page_index > 50:
                    score += 2

                if score > best_score:
                    best_score = score
                    best_page = page
                    best_tables = tables

            if not best_page or not best_tables:
                return {}

            cleaned_tables = [_clean_table_rows(table) for table in best_tables]
            cleaned_tables = [table for table in cleaned_tables if table]
            if not cleaned_tables:
                return {}

            primary = max(cleaned_tables, key=len)
            html = _table_rows_to_html(primary)

            image_uri = ""
            try:
                found_tables = best_page.find_tables(
                    table_settings={"vertical_strategy": "lines", "horizontal_strategy": "lines"}
                ) or []
                if found_tables:
                    bbox = max(found_tables, key=lambda tb: (tb.bbox[2] - tb.bbox[0]) * (tb.bbox[3] - tb.bbox[1])).bbox
                    cropped = best_page.crop(bbox)
                    image = cropped.to_image(resolution=144)
                    from io import BytesIO

                    buf = BytesIO()
                    image.save(buf, format="PNG")
                    image_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
            except Exception:
                image_uri = ""

            return {
                "table_html": html,
                "table_image_uri": image_uri,
                "table_rows": primary,
            }
    except Exception:
        return {}


def _normalize_directory_nodes(
    raw_tree: list[dict],
    format_section_heading: str,
    scoring: list[dict],
    framework_strategy: str,
) -> tuple[list[dict], list[dict]]:
    chapter_nodes: list[dict] = []
    chapter_descriptions: list[dict] = []
    sorted_tree = sorted(
        [item for item in raw_tree if isinstance(item, dict) and str(item.get("title") or "").strip()],
        key=lambda item: (
            int(item.get("level") or 99),
            str(item.get("node_id") or ""),
        ),
    )

    children_by_parent: dict[str, list[str]] = {}
    for item in sorted_tree:
        parent_id = str(item.get("parent_id") or "").strip()
        title = str(item.get("title") or "").strip()
        if parent_id and title:
            children_by_parent.setdefault(parent_id, []).append(title)

    for idx, item in enumerate(sorted_tree, 1):
        node_id = str(item.get("node_id") or f"node_{idx:03d}")
        title = str(item.get("title") or "").strip()
        chapter_type = str(item.get("chapter_type_suggestion") or _infer_chapter_type(title))
        level = int(item.get("level") or 1)
        node_type = str(item.get("node_type") or ("group" if children_by_parent.get(node_id) else "leaf"))
        sections = children_by_parent.get(node_id, [])
        source_span = {
            "strategy": framework_strategy,
            "format_section_heading": format_section_heading or None,
            "anchor_title": title,
            "source_text": str(item.get("source_text") or title)[:500],
            "level": level,
        }
        description = f"本节点继承自投标文件格式目录，层级 {level}，类型为 {chapter_type}。"
        if sections:
            description += f" 下含子项 {len(sections)} 个。"
        if scoring and level == 1:
            description += " 后续需结合评审规则补齐得分点对应子目录。"

        chapter_nodes.append(
            {
                "chapter_uid": node_id,
                "node_id": node_id,
                "parent_id": item.get("parent_id"),
                "level": level,
                "node_type": node_type,
                "chapter": title,
                "title": title,
                "type": chapter_type,
                "sections": sections,
                "source_span": source_span,
                "template_ids": [],
                "slot_ids": [],
                "material_link_ids": [],
            }
        )
        chapter_descriptions.append(
            {
                "chapter_uid": node_id,
                "chapter": title,
                "type": chapter_type,
                "description": description,
                "section_count": len(sections),
            }
        )

    return chapter_nodes, chapter_descriptions


async def _build_framework_stage_artifact_skill_first(parse_payload: dict, full_text: str = "") -> dict:
    parse_profile = parse_payload.get("parse_profile") or {}
    format_location = (
        parse_profile.get("bid_document_composition", {})
        .get("format_chapter_location", {})
        .get("value")
    )
    format_section_heading = str(format_location or "")
    located_section = _extract_section_by_heading(full_text, format_section_heading) if full_text and format_location else ""
    if not located_section:
        return _build_framework_stage_artifact(parse_payload, full_text=full_text)

    executor = get_executor()
    scoring = parse_payload.get("scoring_criteria") or []
    key_requirements = parse_payload.get("key_requirements") or []
    context = SkillContext(
        project_id="framework_stage",
        tender_id="framework_stage",
        tender_info={"project_name": parse_payload.get("project_name") or ""},
        extra={
            "format_section_text": located_section,
            "directory_listing_text": _extract_directory_listing_block(located_section),
            "format_section_heading": format_section_heading,
            "scoring_criteria": scoring,
            "requirements_text": _build_requirements_text(key_requirements),
        },
    )
    result = await executor.execute_skill("skill_01_directory", context, timeout=120)
    parsed = _parse_skill_json_content(result.content or "")
    raw_tree = parsed.get("directory_tree") or []
    if not result.success or not raw_tree:
        return _build_framework_stage_artifact(parse_payload, full_text=full_text)

    chapter_nodes, chapter_descriptions = _normalize_directory_nodes(
        raw_tree,
        format_section_heading=format_section_heading,
        scoring=scoring,
        framework_strategy="skill_01_directory",
    )
    if not chapter_nodes:
        return _build_framework_stage_artifact(parse_payload, full_text=full_text)

    framework_source = {
        "source": "skill_01_directory",
        "chapter_count": len(chapter_nodes),
        "raw_chapter_count": len(raw_tree),
        "from_tender_format": True,
        "filter_rule": "preserve_full_directory_tree",
        "framework_strategy": "skill_01_directory",
        "format_chapter_location": format_location,
        "validation": parsed.get("validation") or {},
        "source_location": parsed.get("source_location") or {},
    }
    return {
        "bid_directory_framework": chapter_nodes,
        "chapter_nodes": chapter_nodes,
        "chapter_descriptions": chapter_descriptions,
        "framework_source": framework_source,
        "format_section_heading": format_section_heading or None,
    }


async def _build_slot_material_stage_artifact_skill_first(
    parse_payload: dict,
    framework_payload: dict,
    full_text: str = "",
    source_file_path: str = "",
) -> dict:
    chapter_nodes = framework_payload.get("chapter_nodes") or framework_payload.get("bid_directory_framework") or []
    format_section_heading = str(framework_payload.get("format_section_heading") or "")
    located_section = _extract_section_by_heading(full_text, format_section_heading) if full_text and format_section_heading else ""
    if not located_section or not chapter_nodes:
        return _build_slot_material_stage_artifact(parse_payload, framework_payload, full_text=full_text)

    executor = get_executor()
    key_requirements = parse_payload.get("key_requirements") or []
    template_records: list[dict] = []
    slot_list: list[dict] = []
    parent_ids = {
        str(node.get("chapter_uid") or node.get("node_id") or ""): str(node.get("parent_id") or "")
        for node in chapter_nodes
        if str(node.get("chapter_uid") or node.get("node_id") or "")
    }
    leaf_nodes = [node for node in chapter_nodes if str(node.get("node_type") or "leaf") != "group"]
    process_nodes = leaf_nodes or chapter_nodes

    for idx, node in enumerate(process_nodes, 1):
        chapter_uid = str(node.get("chapter_uid") or node.get("node_id") or "")
        node_window_text = _extract_node_window_text(located_section, chapter_nodes, node)
        if not node_window_text and leaf_nodes:
            continue
        node_type_name = str(node.get("type") or "")
        context = SkillContext(
            project_id="slot_material_stage",
            tender_id="slot_material_stage",
            tender_info={"project_name": parse_payload.get("project_name") or ""},
            extra={
                "format_section_text": located_section,
                "node_window_text": node_window_text or located_section,
                "chapter_node": node,
                "requirements_text": _build_requirements_text(key_requirements),
            },
        )
        result = await executor.execute_skill("skill_11_template_slots", context, timeout=90)
        parsed = _parse_skill_json_content(result.content or "")
        if not result.success or not isinstance(parsed, dict):
            continue

        template_record = parsed.get("template_record")
        template_content = ""
        if isinstance(template_record, dict):
            template_content = str(template_record.get("content") or "").strip()
            if node_window_text and (
                not template_content
                or len(template_content) < max(120, int(len(node_window_text) * 0.6))
            ):
                template_content = node_window_text.strip()
            if template_content:
                template_records.append(
                    {
                        "template_id": str(template_record.get("template_id") or f"template_{idx:03d}"),
                        "chapter_uid": str(template_record.get("chapter_uid") or chapter_uid),
                        "chapter": str(template_record.get("chapter") or node.get("chapter") or ""),
                        "title": str(template_record.get("title") or node.get("chapter") or ""),
                        "content": template_content,
                        "source_span": template_record.get("source_span") or {
                            "strategy": "skill_11_template_slots",
                            "anchor_title": node.get("chapter"),
                        },
                        "slot_ids": [],
                    }
                )
        if not template_content and node_window_text and str(node.get("node_type") or "leaf") != "group":
            template_records.append(
                {
                    "template_id": f"template_fallback_{idx:03d}",
                    "chapter_uid": chapter_uid,
                    "chapter": str(node.get("chapter") or ""),
                    "title": str(node.get("chapter") or ""),
                    "content": node_window_text.strip(),
                    "source_span": {
                        "strategy": "node_window_fallback",
                        "anchor_title": node.get("chapter"),
                    },
                    "slot_ids": [],
                }
            )

        created_slot_count = 0
        for raw_slot in parsed.get("slot_list") or []:
            if not isinstance(raw_slot, dict):
                continue
            label = str(raw_slot.get("label") or "").strip()
            if not label:
                continue
            slot_id = str(raw_slot.get("slot_id") or f"slot_{len(slot_list)+1:03d}")
            slot_list.append(
                {
                    "slot_id": slot_id,
                    "chapter_uid": str(raw_slot.get("chapter_uid") or chapter_uid),
                    "chapter": str(raw_slot.get("chapter") or node.get("chapter") or ""),
                    "label": label[:160],
                    "type": str(raw_slot.get("type") or "placeholder"),
                    "required": bool(raw_slot.get("required", True)),
                    "description": str(raw_slot.get("description") or f"章节「{node.get('chapter') or '未归类'}」中的待填项").strip(),
                    "material_link_ids": list(raw_slot.get("material_link_ids") or []),
                }
            )
            created_slot_count += 1

        if created_slot_count == 0 and node_window_text and node_type_name == "table":
            slot_list.append(
                {
                    "slot_id": f"slot_table_fallback_{idx:03d}",
                    "chapter_uid": chapter_uid,
                    "chapter": str(node.get("chapter") or ""),
                    "label": str(node.get("chapter") or ""),
                    "type": "table",
                    "required": True,
                    "description": f"表格类节点「{node.get('chapter') or ''}」需按原模板结构填充。",
                    "material_link_ids": [],
                }
            )

    if not template_records and not slot_list:
        return _build_slot_material_stage_artifact(parse_payload, framework_payload, full_text=full_text)

    template_id_by_chapter_uid: dict[str, list[str]] = {}
    for record in template_records:
        chapter_uid = str(record.get("chapter_uid") or "")
        if chapter_uid:
            template_id_by_chapter_uid.setdefault(chapter_uid, []).append(str(record.get("template_id") or ""))

    slot_ids_by_chapter_uid: dict[str, list[str]] = {}
    for slot in slot_list:
        chapter_uid = str(slot.get("chapter_uid") or "")
        if chapter_uid:
            slot_ids_by_chapter_uid.setdefault(chapter_uid, []).append(str(slot.get("slot_id") or ""))

    analysis_payload = dict(parse_payload or {})
    analysis_payload["slot_list"] = slot_list
    analysis_payload["bid_directory_framework"] = chapter_nodes
    material_items = _build_material_items_from_analysis(analysis_payload)

    slot_material_links: list[dict] = []
    material_keywords = ("资质", "证书", "证明", "身份证", "合同", "业绩", "扫描件", "附件")
    for idx, slot in enumerate(slot_list, 1):
        label = str(slot.get("label") or "")
        chapter = str(slot.get("chapter") or "")
        if any(k in label for k in material_keywords) or any(k in chapter for k in material_keywords):
            link_id = f"slot_material_link_{idx:03d}"
            matched = [
                str(item.get("name") or "")
                for item in material_items
                if chapter and chapter[:8] in str(item.get("category") or "")
            ][:5]
            slot_material_links.append(
                {
                    "link_id": link_id,
                    "slot_id": slot.get("slot_id"),
                    "chapter_uid": slot.get("chapter_uid"),
                    "chapter": chapter,
                    "slot_label": label[:160],
                    "material_names": matched,
                }
            )
            slot.setdefault("material_link_ids", []).append(link_id)

    link_ids_by_chapter_uid: dict[str, list[str]] = {}
    for link in slot_material_links:
        chapter_uid = str(link.get("chapter_uid") or "")
        if chapter_uid:
            link_ids_by_chapter_uid.setdefault(chapter_uid, []).append(str(link.get("link_id") or ""))

    for record in template_records:
        chapter_uid = str(record.get("chapter_uid") or "")
        record["slot_ids"] = slot_ids_by_chapter_uid.get(chapter_uid, [])

    primary_template_by_uid: dict[str, dict] = {}
    for record in template_records:
        chapter_uid = str(record.get("chapter_uid") or "")
        if chapter_uid and chapter_uid not in primary_template_by_uid:
            primary_template_by_uid[chapter_uid] = record

    def _inherit_to_ancestors(target_map: dict[str, list[str]]) -> dict[str, list[str]]:
        aggregated = {key: list(value) for key, value in target_map.items()}
        for key, values in list(target_map.items()):
            current = parent_ids.get(key) or ""
            while current:
                bucket = aggregated.setdefault(current, [])
                for value in values:
                    if value not in bucket:
                        bucket.append(value)
                current = parent_ids.get(current) or ""
        return aggregated

    template_ids_aggregated = _inherit_to_ancestors(template_id_by_chapter_uid)
    slot_ids_aggregated = _inherit_to_ancestors(slot_ids_by_chapter_uid)
    link_ids_aggregated = _inherit_to_ancestors(link_ids_by_chapter_uid)

    for node in chapter_nodes:
        chapter_uid = str(node.get("chapter_uid") or node.get("node_id") or "")
        node["template_ids"] = template_ids_aggregated.get(chapter_uid, [])
        node["slot_ids"] = slot_ids_aggregated.get(chapter_uid, [])
        node["material_link_ids"] = link_ids_aggregated.get(chapter_uid, [])
        primary_template = primary_template_by_uid.get(chapter_uid)
        node["template_content"] = str((primary_template or {}).get("content") or "")
        node["template_title"] = str((primary_template or {}).get("title") or node.get("chapter") or "")
        node["template_html"] = ""
        node["template_image_uri"] = ""
        if str(node.get("type") or "") == "table" and source_file_path:
            table_artifact = _extract_table_artifact_from_pdf(source_file_path, node.get("chapter") or node.get("title") or "")
            node["template_html"] = str(table_artifact.get("table_html") or "")
            node["template_image_uri"] = str(table_artifact.get("table_image_uri") or "")
            if table_artifact.get("table_rows"):
                node["template_rows"] = table_artifact.get("table_rows")

    return {
        "chapter_nodes": chapter_nodes,
        "slot_list": slot_list,
        "template_records": template_records,
        "material_items": material_items,
        "slot_material_links": slot_material_links,
        "template_source": "skill_11_template_slots",
        "fragment_count": len(template_records),
    }


def _build_framework_stage_artifact(parse_payload: dict, full_text: str = "") -> dict:
    """
    二阶段-目录框架构建：
    - 输入：解析阶段产物
    - 输出：目录框架 + 章节描述 + 来源说明
    """
    parse_profile = parse_payload.get("parse_profile") or {}
    format_location = (
        parse_profile.get("bid_document_composition", {})
        .get("format_chapter_location", {})
        .get("value")
    )

    directory = parse_payload.get("bid_directory_framework") or _build_default_directory()
    framework_strategy = "fallback_from_parse_directory"
    format_section_heading = str(format_location or "")

    # 优先：直接基于“投标文件格式所在章节”定位并抽取目录
    if full_text and format_location:
        located_section = _extract_section_by_heading(full_text, str(format_location))
        if located_section:
            direct_directory = _extract_directory_from_format_section(located_section)
            if direct_directory:
                directory = direct_directory
                framework_strategy = "direct_from_format_chapter_location"

    scoring = parse_payload.get("scoring_criteria") or []

    chapter_nodes: list[dict] = []
    chapter_descriptions: list[dict] = []
    for idx, item in enumerate(directory, 1):
        chapter = str(item.get("chapter") or f"章节{idx}")
        chapter_type = str(item.get("type") or _infer_chapter_type(chapter))
        sections = item.get("sections") or []
        chapter_uid = str(item.get("chapter_uid") or f"chapter_{idx:03d}")
        source_span = {
            "strategy": framework_strategy,
            "format_section_heading": format_section_heading or None,
            "anchor_title": chapter,
            "order_index": idx,
        }

        desc = f"本章节用于完成「{chapter}」要求，类型为 {chapter_type}。"
        if sections:
            desc += f" 已识别子项 {len(sections)} 个。"
        if scoring:
            desc += " 需结合评审规则确保得分点覆盖。"

        chapter_node = {
            "chapter_uid": chapter_uid,
            "chapter": chapter,
            "type": chapter_type,
            "sections": sections,
            "source_span": source_span,
            "template_ids": [],
            "slot_ids": [],
            "material_link_ids": [],
        }
        chapter_nodes.append(chapter_node)

        chapter_descriptions.append(
            {
                "chapter_uid": chapter_uid,
                "chapter": chapter,
                "type": chapter_type,
                "description": desc,
                "section_count": len(sections),
            }
        )

    framework_source = {
        "source": "parse_artifact.bid_directory_framework",
        "chapter_count": len(directory),
        "raw_chapter_count": len(directory),
        "from_tender_format": any("投标文件格式" in str(x.get("chapter") or "") for x in directory),
        "filter_rule": "preserve_full_directory_tree",
        "framework_strategy": framework_strategy,
        "format_chapter_location": format_location,
    }
    return {
        "bid_directory_framework": chapter_nodes,
        "chapter_nodes": chapter_nodes,
        "chapter_descriptions": chapter_descriptions,
        "framework_source": framework_source,
        "format_section_heading": format_section_heading or None,
    }


def _build_slot_material_stage_artifact(parse_payload: dict, framework_payload: dict, full_text: str = "") -> dict:
    """
    二阶段-空位&待补材料清单构建：
    - 输入：目录框架 + 解析模板/空位
    - 输出：slot_list + material_items + slot_material_links
    """
    chapter_nodes = framework_payload.get("chapter_nodes") or framework_payload.get("bid_directory_framework") or []
    chapter_uid_by_title = {
        str(node.get("chapter") or "").strip(): str(node.get("chapter_uid") or "")
        for node in chapter_nodes
        if str(node.get("chapter") or "").strip()
    }
    format_section_heading = str(framework_payload.get("format_section_heading") or "")
    direct_templates = []
    direct_slots = []
    direct_fragments = []
    if full_text and format_section_heading:
        located_section = _extract_section_by_heading(full_text, format_section_heading)
        if located_section:
            direct_templates, direct_slots, direct_fragments = _extract_templates_and_slots(
                located_section,
                [{"chapter": node.get("chapter"), "type": node.get("type"), "sections": node.get("sections") or []} for node in chapter_nodes],
            )

    template_source_items = direct_templates or (parse_payload.get("format_templates") or [])
    slot_list = direct_slots or (parse_payload.get("slot_list") or [])
    if not slot_list:
        # 回退：从模板内容推导最基本占位
        format_templates = template_source_items
        placeholder_pattern = re.compile(r"(\[[^\]]{1,40}\]|\{[^}]{1,40}\}|_{3,}|（\s*）|〔\s*〕|【\s*】)")
        for tpl in format_templates:
            chapter = str(tpl.get("chapter") or tpl.get("title") or "未归类章节")
            content = str(tpl.get("content") or "")
            for m in placeholder_pattern.finditer(content):
                label = m.group(1).strip()
                slot_list.append(
                    {
                        "chapter": chapter,
                        "slot_id": f"slot_{len(slot_list)+1}",
                        "label": label[:120],
                        "type": "placeholder",
                        "required": True,
                    }
                )

    normalized_slots: list[dict] = []
    for idx, slot in enumerate(slot_list, 1):
        chapter = str(slot.get("chapter") or "").strip()
        chapter_uid = str(slot.get("chapter_uid") or chapter_uid_by_title.get(chapter) or "")
        slot_id = str(slot.get("slot_id") or f"slot_{idx:03d}")
        slot_type = str(slot.get("type") or "placeholder")
        label = str(slot.get("label") or "").strip()
        normalized_slots.append(
            {
                **slot,
                "slot_id": slot_id,
                "chapter": chapter,
                "chapter_uid": chapter_uid,
                "type": slot_type,
                "label": label[:160],
                "description": str(slot.get("description") or f"章节「{chapter or '未归类'}」中的待填项：{label[:80]}").strip(),
                "material_link_ids": list(slot.get("material_link_ids") or []),
            }
        )
    slot_list = normalized_slots

    template_records: list[dict] = []
    for idx, tpl in enumerate(template_source_items, 1):
        chapter = str(tpl.get("chapter") or tpl.get("title") or "").strip()
        if not chapter:
            continue
        chapter_uid = chapter_uid_by_title.get(chapter) or ""
        template_id = str(tpl.get("template_id") or f"template_{idx:03d}")
        slot_ids = [
            str(slot.get("slot_id"))
            for slot in slot_list
            if str(slot.get("chapter_uid") or "") == chapter_uid and str(slot.get("slot_id") or "")
        ]
        template_records.append(
            {
                "template_id": template_id,
                "chapter_uid": chapter_uid,
                "chapter": chapter,
                "title": str(tpl.get("title") or chapter),
                "content": str(tpl.get("content") or ""),
                "source_span": {
                    "strategy": "template_extract_from_format_section",
                    "anchor_title": chapter,
                },
                "slot_ids": slot_ids,
            }
        )

    # material items 优先基于 slot 生成
    analysis_payload = dict(parse_payload or {})
    analysis_payload["slot_list"] = slot_list
    analysis_payload["bid_directory_framework"] = framework_payload.get("bid_directory_framework") or []
    material_items = _build_material_items_from_analysis(analysis_payload)

    # 建立 slot-material 关系（便于后续补料后快速回填）
    slot_material_links: list[dict] = []
    material_keywords = ("资质", "证书", "证明", "身份证", "合同", "业绩", "扫描件", "附件")
    for idx, slot in enumerate(slot_list, 1):
        label = str(slot.get("label") or "")
        chapter = str(slot.get("chapter") or "")
        if any(k in label for k in material_keywords) or any(k in chapter for k in material_keywords):
            matched = []
            for m in material_items:
                if chapter and chapter[:8] in str(m.get("category") or ""):
                    matched.append(str(m.get("name") or ""))
            link_id = f"slot_material_link_{idx:03d}"
            slot_material_links.append(
                {
                    "link_id": link_id,
                    "slot_id": slot.get("slot_id"),
                    "chapter_uid": slot.get("chapter_uid"),
                    "chapter": chapter,
                    "slot_label": label[:160],
                    "material_names": matched[:5],
                }
            )
            slot.setdefault("material_link_ids", []).append(link_id)

    template_id_by_chapter_uid = {
        str(record.get("chapter_uid") or ""): str(record.get("template_id") or "")
        for record in template_records
        if str(record.get("chapter_uid") or "")
    }
    slot_ids_by_chapter_uid: dict[str, list[str]] = {}
    link_ids_by_chapter_uid: dict[str, list[str]] = {}
    for slot in slot_list:
        key = str(slot.get("chapter_uid") or "")
        if key:
            slot_ids_by_chapter_uid.setdefault(key, []).append(str(slot.get("slot_id") or ""))
    for link in slot_material_links:
        key = str(link.get("chapter_uid") or "")
        if key:
            link_ids_by_chapter_uid.setdefault(key, []).append(str(link.get("link_id") or ""))
    for node in chapter_nodes:
        chapter_uid = str(node.get("chapter_uid") or "")
        if not chapter_uid:
            continue
        template_id = template_id_by_chapter_uid.get(chapter_uid)
        node["template_ids"] = [template_id] if template_id else []
        node["slot_ids"] = slot_ids_by_chapter_uid.get(chapter_uid, [])
        node["material_link_ids"] = link_ids_by_chapter_uid.get(chapter_uid, [])

    return {
        "chapter_nodes": chapter_nodes,
        "slot_list": slot_list,
        "template_records": template_records,
        "material_items": material_items,
        "slot_material_links": slot_material_links,
        "template_source": "direct_format_section" if direct_templates else "parse_stage_fallback",
        "fragment_count": len(direct_fragments or (parse_payload.get("original_template_fragments") or [])),
    }


def _safe_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "")
    match = re.search(r"-?\\d+(?:\\.\\d+)?", text)
    return float(match.group(0)) if match else None


def _normalize_skill_analysis(raw: dict, project_name: str) -> dict:
    project = raw.get("project_name") or project_name
    budget = _safe_float(raw.get("budget"))

    requirements = raw.get("requirements") or []
    if isinstance(requirements, list):
        req_list = [str(item).strip() for item in requirements if str(item).strip()]
    else:
        req_list = []

    key_requirements = raw.get("key_requirements")
    if not key_requirements:
        key_requirements = [
            {
                "category": "关键要求",
                "requirements": req_list or ["请根据招标文件逐条响应技术、商务和资质要求。"],
                "priority": 1,
            }
        ]

    scoring_criteria = raw.get("scoring_criteria") or []
    if isinstance(scoring_criteria, dict):
        scoring_criteria = [scoring_criteria]
    if not isinstance(scoring_criteria, list):
        scoring_criteria = []

    parse_profile = raw.get("parse_profile")
    if not parse_profile and isinstance(raw.get("parse_profile_patch"), dict):
        parse_profile = raw.get("parse_profile_patch")

    return {
        "project_name": project,
        "budget": budget,
        "key_requirements": key_requirements,
        "scoring_criteria": scoring_criteria,
        "bid_directory_framework": raw.get("bid_directory_framework") or _build_default_directory(),
        "format_templates": raw.get("format_templates") or [],
        "slot_list": raw.get("slot_list") or [],
        "original_template_fragments": raw.get("original_template_fragments") or [],
        "scoring_table_detail": raw.get("scoring_table_detail") or [],
        "parse_profile": parse_profile or {},
    }


def _merge_analysis(skill_result: dict, structured_result: dict, full_text: str, project_name: str) -> dict:
    merged = dict(skill_result or {})

    structured_dir = structured_result.get("bid_directory_framework") or []
    if structured_dir:
        merged["bid_directory_framework"] = structured_dir

    if structured_result.get("format_templates"):
        merged["format_templates"] = structured_result["format_templates"]
    if structured_result.get("slot_list"):
        merged["slot_list"] = structured_result["slot_list"]
    if structured_result.get("original_template_fragments"):
        merged["original_template_fragments"] = structured_result["original_template_fragments"]

    # 关键要求不足时用规则提取补强
    key_requirements = merged.get("key_requirements") or []
    req_count = 0
    for group in key_requirements:
        req_count += len((group or {}).get("requirements") or [])
    if req_count < 10:
        reqs = _extract_requirements_from_text(full_text, limit=60)
        if reqs:
            merged["key_requirements"] = [
                {
                    "category": "关键要求",
                    "requirements": reqs,
                    "priority": 1,
                }
            ]

    merged["project_name"] = merged.get("project_name") or project_name
    merged["budget"] = _safe_float(merged.get("budget"))
    merged["scoring_criteria"] = merged.get("scoring_criteria") or []
    if not merged.get("parse_profile"):
        merged["parse_profile"] = _extract_parse_profile(full_text)
    return merged


async def _analyze_with_skill(
    project_id: str,
    text: str,
    project_name: str,
    extra: Optional[dict] = None,
) -> dict:
    executor = get_executor()
    ext = {"document_content": text[:200000]}
    if extra:
        ext.update(extra)
    context = SkillContext(
        project_id=project_id,
        tender_id="",
        tender_info={"project_name": project_name},
        extra=ext,
    )

    result = await executor.execute_skill("skill_10_analyze", context)
    if not result.success or not result.content:
        raise ValueError(result.error_message or "AnalyzeSkill执行失败")

    raw = result.content.strip()
    match = re.search(r"\{[\s\S]*\}", raw)
    payload = match.group(0) if match else raw
    parsed = _normalize_skill_analysis(json.loads(payload), project_name)
    return parsed


def _build_default_directory() -> list[dict]:
    return [
        {"chapter": "第一章 投标函", "sections": [], "type": "declaration"},
        {"chapter": "第二章 商务响应", "sections": [], "type": "response"},
        {"chapter": "第三章 技术方案", "sections": [], "type": "technical"},
        {"chapter": "第四章 实施计划", "sections": [], "type": "technical"},
        {"chapter": "第五章 售后服务与承诺", "sections": [], "type": "service"},
    ]


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取项目文档列表"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    result = await db.execute(select(Document).where(Document.project_id == project_id_str))
    documents = result.scalars().all()

    return DocumentListResponse(
        total=len(documents),
        items=[DocumentResponse.model_validate(d) for d in documents],
    )


@router.post("/upload", response_model=DataResponse)
async def upload_document(
    project_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """上传文档"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in [".pdf", ".docx", ".doc"]:
        raise FileException(f"不支持的文件类型: {file_ext}")

    content = await file.read()
    if len(content) > settings.max_file_size:
        raise FileException(f"文件大小超出限制: {settings.max_file_size / 1024 / 1024}MB")

    project_dir = STORAGE_DIR / str(current_user.id) / project_id_str
    project_dir.mkdir(parents=True, exist_ok=True)

    file_path = project_dir / f"{uuid.uuid4()}{file_ext}"
    file_path.write_bytes(content)

    document = Document(
        project_id=project_id_str,
        type=DocumentType.TENDER,
        name=file.filename,
        file_path=str(file_path),
        file_size=len(content),
        mime_type=file.content_type or "application/octet-stream",
        status="pending",
    )

    db.add(document)
    await db.commit()
    await db.refresh(document)

    return DataResponse(
        data=DocumentResponse.model_validate(document),
        message="文件上传成功",
    )


@router.post("/{document_id}/analyze", response_model=DataResponse)
async def analyze_document(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """解析招标文档并生成分析结果"""
    project_id_str = str(project_id)
    document_id_str = str(document_id)

    project_result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = project_result.scalar_one_or_none()
    if not project:
        raise NotFoundException("项目", project_id)

    document_result = await db.execute(
        select(Document).where(
            Document.id == document_id_str,
            Document.project_id == project_id_str,
        )
    )
    document = document_result.scalar_one_or_none()
    if not document:
        raise NotFoundException("文档", document_id)

    start_time = time.time()
    analysis = None
    try:
        project.status = ProjectStatus.ANALYZING
        document.status = "processing"

        analysis_result = await db.execute(
            select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
        )
        analysis = analysis_result.scalar_one_or_none()
        if not analysis:
            analysis = TenderAnalysis(project_id=project_id_str)
            db.add(analysis)

        analysis.status = "processing"
        analysis.error_message = None
        analysis.project_name = project.name
        analysis.tender_chapter_content = {
            "workflow_trace": {
                "status": "running",
                "current_stage": "parse",
                "events": [
                    {
                        "event_type": "analysis_started",
                        "stage": "parse",
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                ],
            }
        }
        await db.commit()

        file_path = Path(document.file_path)
        if not file_path.exists():
            raise FileException("文档文件不存在，请重新上传")

        file_ext = file_path.suffix.lower()
        full_text = _extract_text_from_file(file_path, file_ext)
        if not full_text.strip():
            raise FileException("文档解析后内容为空")

        orchestrator = BidWorkflowOrchestrator(project_id_str)

        async def _parse_stage_handler() -> dict:
            structured = _extract_structured_from_document(full_text)
            parse_agent_trace: dict = {"mode": "router_skill_verifier", "repair_attempted": False}
            try:
                llm_extracted = await asyncio.wait_for(
                    _analyze_with_skill(project_id_str, full_text, project.name),
                    timeout=90,
                )
            except Exception:
                llm_extracted = _fallback_analysis(full_text, project.name)

            extracted_local = _merge_analysis(llm_extracted, structured, full_text, project.name)
            if not extracted_local.get("key_requirements"):
                extracted_local = _merge_analysis(_fallback_analysis(full_text, project.name), structured, full_text, project.name)

            # Agent闭环：Verifier -> Router -> Targeted Skill Repair
            verify_result = _verify_parse_profile(extracted_local.get("parse_profile") or {})
            parse_agent_trace["initial_verify"] = verify_result
            need_repair = (
                verify_result.get("coverage", 0) < 0.72
                or len(verify_result.get("critical_missing", [])) > 0
            )
            if need_repair:
                parse_agent_trace["repair_attempted"] = True
                routed_tasks = await _route_repair_tasks_via_llm(full_text, verify_result)
                if not routed_tasks:
                    routed_tasks = verify_result.get("suggested_tasks", [])[:3]
                parse_agent_trace["routed_tasks"] = routed_tasks

                if routed_tasks:
                    try:
                        patch_result = await asyncio.wait_for(
                            _analyze_with_skill(
                                project_id_str,
                                full_text,
                                project.name,
                                extra={
                                    "analyze_mode": "targeted_extract",
                                    "target_tasks": routed_tasks,
                                    "current_profile": extracted_local.get("parse_profile") or {},
                                },
                            ),
                            timeout=55,
                        )
                        if patch_result:
                            extracted_local["parse_profile"] = _merge_deep_dict(
                                extracted_local.get("parse_profile") or {},
                                patch_result.get("parse_profile") or {},
                            )
                            for lk in ("key_requirements", "scoring_criteria"):
                                val = patch_result.get(lk)
                                if isinstance(val, list) and val:
                                    base = extracted_local.get(lk) or []
                                    for item in val:
                                        if item not in base:
                                            base.append(item)
                                    extracted_local[lk] = base
                    except Exception as repair_exc:
                        parse_agent_trace["repair_error"] = str(repair_exc)

            parse_agent_trace["final_verify"] = _verify_parse_profile(extracted_local.get("parse_profile") or {})
            extracted_local["parse_agent_trace"] = parse_agent_trace
            return extracted_local

        parse_artifact = await orchestrator.run_parse_stage(_parse_stage_handler)
        extracted = parse_artifact.model_dump()
        parse_agent_trace = extracted.get("parse_agent_trace") or {}

        async def _framework_stage_handler() -> dict:
            return await _build_framework_stage_artifact_skill_first(extracted, full_text=full_text)

        framework_artifact = await orchestrator.run_framework_stage(_framework_stage_handler)
        framework_payload = framework_artifact.model_dump()
        extracted["bid_directory_framework"] = framework_payload.get("bid_directory_framework") or extracted.get(
            "bid_directory_framework"
        )

        async def _slot_material_stage_handler() -> dict:
            return await _build_slot_material_stage_artifact_skill_first(
                extracted,
                framework_payload,
                full_text=full_text,
                source_file_path=str(file_path),
            )

        slot_material_artifact = await orchestrator.run_slot_material_stage(_slot_material_stage_handler)
        slot_material_payload = slot_material_artifact.model_dump()
        extracted["bid_directory_framework"] = slot_material_payload.get("chapter_nodes") or extracted.get("bid_directory_framework") or []
        extracted["slot_list"] = slot_material_payload.get("slot_list") or extracted.get("slot_list") or []
        extracted["format_templates"] = slot_material_payload.get("template_records") or extracted.get("format_templates") or []

        analysis.project_name = extracted.get("project_name") or project.name
        analysis.budget = extracted.get("budget")
        analysis.key_requirements = extracted.get("key_requirements") or []
        analysis.scoring_criteria = extracted.get("scoring_criteria") or []
        analysis.bid_directory_framework = extracted.get("bid_directory_framework") or _build_default_directory()
        analysis.format_templates = extracted.get("format_templates") or []
        analysis.slot_list = extracted.get("slot_list") or []
        analysis.original_template_fragments = extracted.get("original_template_fragments") or []
        analysis.scoring_table_detail = extracted.get("scoring_table_detail") or []
        orchestrator.complete()
        workflow_trace = orchestrator.get_trace()

        analysis.tender_chapter_content = {
            "full_text_preview": full_text[:5000],
            "parse_profile": extracted.get("parse_profile") or _extract_parse_profile(full_text),
            "parse_fields_version": "v1",
            "parse_agent_trace": parse_agent_trace,
            "framework_stage": framework_payload,
            "slot_material_stage": {
                "chapter_nodes": slot_material_payload.get("chapter_nodes") or framework_payload.get("chapter_nodes") or [],
                "template_records": slot_material_payload.get("template_records") or [],
                "slot_list": slot_material_payload.get("slot_list") or [],
                "slot_material_links": slot_material_payload.get("slot_material_links") or [],
                "material_count": len(slot_material_payload.get("material_items") or []),
                "template_source": slot_material_payload.get("template_source"),
                "fragment_count": slot_material_payload.get("fragment_count"),
            },
            "workflow_trace": workflow_trace,
        }
        analysis.total_sections = len(analysis.bid_directory_framework or [])
        analysis.total_tables = 0
        analysis.analysis_duration = int(time.time() - start_time)
        analysis.status = "completed"
        analysis.error_message = None

        document.parsed_content = {
            "full_text": full_text[:200000],
            "text_length": len(full_text),
        }
        document.status = "completed"
        document.error_message = None

        project.status = ProjectStatus.ANALYZED
        project.tender_name = analysis.project_name
        if extracted.get("budget") is not None:
            project.budget_amount = extracted.get("budget")

        # 同步更新“待补充材料”清单
        existing_materials_result = await db.execute(
            select(MaterialChecklist).where(MaterialChecklist.project_id == project_id_str)
        )
        for material in existing_materials_result.scalars().all():
            await db.delete(material)
        material_items = slot_material_payload.get("material_items") or _build_material_items_from_analysis(extracted)
        for material in material_items:
            db.add(
                MaterialChecklist(
                    project_id=project_id_str,
                    category=material["category"],
                    name=material["name"],
                    description=material["description"],
                    is_required=material["is_required"],
                    material_type=material["material_type"],
                    status=material["status"],
                    sort_order=material["sort_order"],
                    extra=material["extra"],
                )
            )

        await db.commit()
        await db.refresh(analysis)

        return DataResponse(
            data={
                "project_id": project_id_str,
                "document_id": document_id_str,
                "analysis_id": str(analysis.id),
                "status": "completed",
                "project_status": project.status,
                "workflow_status": workflow_trace.get("status"),
            },
            message="招标文件解析完成",
        )
    except Exception as exc:
        await db.rollback()

        analysis_result = await db.execute(
            select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
        )
        analysis = analysis_result.scalar_one_or_none()
        if not analysis:
            analysis = TenderAnalysis(project_id=project_id_str)
            db.add(analysis)

        analysis.status = "failed"
        analysis.error_message = str(exc)
        analysis.project_name = project.name
        project.status = ProjectStatus.DRAFT
        document.status = "failed"
        document.error_message = str(exc)
        await db.commit()
        raise FileException(f"解析失败: {str(exc)}")


@router.get("/analysis", response_model=TenderAnalysisResponse)
async def get_project_analysis(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取项目解析结果"""
    project_id_str = str(project_id)

    project_result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not project_result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    analysis_result = await db.execute(
        select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
    )
    analysis = analysis_result.scalar_one_or_none()
    if not analysis:
        raise NotFoundException("解析结果", project_id)

    return TenderAnalysisResponse.model_validate(analysis)


@router.get("/{document_id}", response_model=DocumentWithContent)
async def get_document(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取文档详情"""
    project_id_str = str(project_id)
    document_id_str = str(document_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    result = await db.execute(
        select(Document).where(
            Document.id == document_id_str,
            Document.project_id == project_id_str,
        )
    )
    document = result.scalar_one_or_none()
    if not document:
        raise NotFoundException("文档", document_id)

    return DocumentWithContent.model_validate(document)


@router.delete("/{document_id}", response_model=SuccessResponse)
async def delete_document(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除文档"""
    project_id_str = str(project_id)
    document_id_str = str(document_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    result = await db.execute(
        select(Document).where(
            Document.id == document_id_str,
            Document.project_id == project_id_str,
        )
    )
    document = result.scalar_one_or_none()
    if not document:
        raise NotFoundException("文档", document_id)

    if document.file_path:
        file_path = Path(document.file_path)
        if file_path.exists():
            file_path.unlink()

    await db.delete(document)
    await db.commit()

    return SuccessResponse(message="文档删除成功")
