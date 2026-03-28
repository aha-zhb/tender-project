import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.skill.assets import (
    build_strategy_guidance,
    build_skill_asset_index,
    get_issue_policy,
    recommend_assets_for_chapter,
    recommend_assets_for_issue,
)
from app.services.skill.loader import SkillRuleLoader


def test_skill_assets_index_has_genes_and_capsules():
    index = build_skill_asset_index()
    assert len(index["genes"]) >= 3
    assert len(index["capsules"]) >= 2


def test_issue_can_recommend_gene_or_capsule_assets():
    result = recommend_assets_for_issue("slot_stage_table_preserved")
    assert result["genes"] or result["capsules"]


def test_issue_policy_is_loaded_from_external_skill_rules():
    policy = get_issue_policy("framework_is_multilevel")
    assert policy["next_action"] == "repair_directory_tree"
    assert "CAPSULE_目录框架构建" in policy["recommended_capsules"]


def test_chapter_can_recommend_assets_by_type():
    result = recommend_assets_for_chapter("table", "（二）投标人基本情况表")
    gene_ids = {item["asset_id"] for item in result["genes"]}
    capsule_ids = {item["asset_id"] for item in result["capsules"]}
    assert "GENE_表格结构保真" in gene_ids
    assert "CAPSULE_表格模板继承" in capsule_ids


def test_strategy_guidance_contains_asset_titles():
    result = recommend_assets_for_chapter("table", "（二）投标人基本情况表")
    guidance = build_strategy_guidance(result)
    assert "表格结构保真" in guidance
    assert "表格模板继承" in guidance


def test_loader_infers_chapter_type_from_external_manifest_rules():
    loader = SkillRuleLoader()
    assert loader.infer_chapter_type_from_title("（二）投标人基本情况表", default="technical") == "table"
    assert loader.infer_chapter_type_from_title("（十）人员、财务、信誉及其它资格审查资料", default="technical") == "material"
    assert loader.infer_chapter_type_from_title("投标函", default="technical") == "declaration"
