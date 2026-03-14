"""
智标AI招投标系统 - 文档路由
"""

import uuid
from uuid import UUID
from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.document import Document
from app.schemas.document import (
    DocumentResponse,
    DocumentWithContent,
    DocumentListResponse,
)
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException, FileException
from app.config import get_settings
from app.constants import DocumentType

settings = get_settings()
router = APIRouter()

# 存储目录
STORAGE_DIR = Path(settings.storage_path)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取项目文档列表"""
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise NotFoundException("项目", project_id)

    # 获取文档列表
    result = await db.execute(
        select(Document).where(Document.project_id == project_id)
    )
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
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise NotFoundException("项目", project_id)

    # 验证文件类型
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in [".pdf", ".docx", ".doc"]:
        raise FileException(f"不支持的文件类型: {file_ext}")

    # 验证文件大小
    content = await file.read()
    if len(content) > settings.max_file_size:
        raise FileException(f"文件大小超出限制: {settings.max_file_size / 1024 / 1024}MB")

    # 保存文件
    project_dir = STORAGE_DIR / str(current_user.id) / str(project_id)
    project_dir.mkdir(parents=True, exist_ok=True)

    file_path = project_dir / f"{uuid.uuid4()}{file_ext}"
    file_path.write_bytes(content)

    # 创建文档记录
    document = Document(
        project_id=project_id,
        type=DocumentType.TENDER,
        name=file.filename,
        file_path=str(file_path),
        file_size=len(content),
        mime_type=file.content_type,
    )

    db.add(document)
    await db.commit()
    await db.refresh(document)

    return DataResponse(
        data=DocumentResponse.model_validate(document),
        message="文件上传成功",
    )


@router.get("/{document_id}", response_model=DocumentWithContent)
async def get_document(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取文档详情"""
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取文档
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.project_id == project_id,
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
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取文档
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.project_id == project_id,
        )
    )
    document = result.scalar_one_or_none()
    if not document:
        raise NotFoundException("文档", document_id)

    # 删除文件
    if document.file_path:
        file_path = Path(document.file_path)
        if file_path.exists():
            file_path.unlink()

    # 删除记录
    await db.delete(document)
    await db.commit()

    return SuccessResponse(message="文档删除成功")
