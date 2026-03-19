"""
Stage artifact schemas for workflow IO contracts.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class ParseStageArtifact(BaseModel):
    project_name: Optional[str] = None
    budget: Optional[float] = None
    key_requirements: List[dict] = Field(default_factory=list)
    scoring_criteria: List[dict] = Field(default_factory=list)
    bid_directory_framework: List[dict] = Field(default_factory=list)
    format_templates: List[dict] = Field(default_factory=list)
    slot_list: List[dict] = Field(default_factory=list)
    original_template_fragments: List[dict] = Field(default_factory=list)
    scoring_table_detail: List[dict] = Field(default_factory=list)
    parse_profile: Dict[str, Any] = Field(default_factory=dict)
    parse_agent_trace: Dict[str, Any] = Field(default_factory=dict)


class FrameworkStageArtifact(BaseModel):
    bid_directory_framework: List[dict] = Field(default_factory=list)
    chapter_nodes: List[dict] = Field(default_factory=list)
    chapter_descriptions: List[dict] = Field(default_factory=list)
    framework_source: Dict[str, Any] = Field(default_factory=dict)
    format_section_heading: Optional[str] = None


class SlotMaterialStageArtifact(BaseModel):
    chapter_nodes: List[dict] = Field(default_factory=list)
    slot_list: List[dict] = Field(default_factory=list)
    template_records: List[dict] = Field(default_factory=list)
    material_items: List[dict] = Field(default_factory=list)
    slot_material_links: List[dict] = Field(default_factory=list)
    template_source: Optional[str] = None
    fragment_count: int = 0


class FillStageArtifact(BaseModel):
    filled_slots: List[dict] = Field(default_factory=list)
    pending_slots: List[dict] = Field(default_factory=list)
    chapter_outputs: List[dict] = Field(default_factory=list)
