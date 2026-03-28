"""
智标AI招投标系统 - 文档路由
"""

from __future__ import annotations

import uuid
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.constants import DocumentType
from app.core.deps import get_current_user
from app.database import get_db
from app.exceptions import FileException, NotFoundException
from app.models.document import Document
from app.models.project import Project
from app.models.tender_analysis import TenderAnalysis
from app.models.user import User
from app.schemas.common import DataResponse, SuccessResponse
from app.schemas.document import DocumentListResponse, DocumentResponse, DocumentWithContent
from app.schemas.tender_analysis import TenderAnalysisResponse
from app.services.parse_pipeline import analyze_tender_document

settings = get_settings()
router = APIRouter()
STORAGE_DIR = Path(settings.storage_path)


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
    if file_ext not in [".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".webp"]:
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

    result = await analyze_tender_document(project=project, document=document, db=db)
    return DataResponse(data=result, message="招标文件解析完成")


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
