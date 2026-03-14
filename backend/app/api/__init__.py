"""
智标AI招投标系统 - API路由初始化
"""

from app.api import (
    auth,
    projects,
    documents,
    materials,
    bids,
    chat,
    quality,
    knowledge,
    templates,
    websocket,
)

__all__ = [
    "auth",
    "projects",
    "documents",
    "materials",
    "bids",
    "chat",
    "quality",
    "knowledge",
    "templates",
    "websocket",
]
