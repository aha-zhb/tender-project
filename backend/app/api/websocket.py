"""
智标AI招投标系统 - WebSocket路由
"""

import json
from uuid import UUID
from typing import Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.deps import get_current_user_optional
from app.models.user import User

router = APIRouter()


class ConnectionManager:
    """WebSocket连接管理器"""

    def __init__(self):
        # project_id -> set of websockets
        self.active_connections: Dict[UUID, set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, project_id: UUID):
        """建立连接"""
        await websocket.accept()
        if project_id not in self.active_connections:
            self.active_connections[project_id] = set()
        self.active_connections[project_id].add(websocket)

    def disconnect(self, websocket: WebSocket, project_id: UUID):
        """断开连接"""
        if project_id in self.active_connections:
            self.active_connections[project_id].discard(websocket)
            if not self.active_connections[project_id]:
                del self.active_connections[project_id]

    async def send_message(self, project_id: UUID, message: dict):
        """发送消息到项目所有连接"""
        if project_id in self.active_connections:
            for connection in self.active_connections[project_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    # 连接已断开，移除
                    self.active_connections[project_id].discard(connection)

    async def broadcast_progress(self, project_id: UUID, progress: int, message: str):
        """广播进度"""
        await self.send_message(
            project_id,
            {
                "type": "progress",
                "data": {"progress": progress, "message": message},
            }
        )

    async def broadcast_generation_status(
        self, project_id: UUID, chapter: str, status: str
    ):
        """广播生成状态"""
        await self.send_message(
            project_id,
            {
                "type": "generation_status",
                "data": {"chapter": chapter, "status": status},
            }
        )


manager = ConnectionManager()


@router.websocket("/{project_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    project_id: UUID,
):
    """
    WebSocket端点
    用于实时推送投标书生成进度
    """
    await manager.connect(websocket, project_id)

    try:
        # 保持连接，监听消息
        while True:
            data = await websocket.receive_text()
            # 可以处理客户端发来的消息
            # 暂时不需要
            pass

    except WebSocketDisconnect:
        manager.disconnect(websocket, project_id)
    except Exception:
        manager.disconnect(websocket, project_id)


async def notify_project_progress(project_id: UUID, progress: int, message: str):
    """推送项目进度（供内部调用）"""
    await manager.broadcast_progress(project_id, progress, message)


async def notify_chapter_status(project_id: UUID, chapter: str, status: str):
    """推送章节状态（供内部调用）"""
    await manager.broadcast_generation_status(project_id, chapter, status)
