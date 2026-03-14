"""
智标AI招投标系统 - FastAPI 应用入口
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db, close_db
from app.exceptions import register_exception_handlers


def create_app() -> FastAPI:
    """创建并配置FastAPI应用"""

    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期管理"""
        # 启动时
        await init_db()
        yield
        # 关闭时
        await close_db()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="""
## 智标AI招投标系统 API

AI驱动的投标书智能生成系统

### 核心功能

- 📄 招标书解析 - 上传PDF/Word，AI提取关键信息
- 📋 目录框架生成 - 从招标书提取投标书目录结构
- ✍️ 投标书生成 - 按章节类型调用不同Skill生成内容
- 📦 材料清单管理 - AI提取招标书要求的投标材料
- 💬 AI对话修改 - 通过对话交互修改投标书内容
- 📚 知识库管理 - 管理企业资质、案例、技术方案
- 🔍 质量检查 - AI对生成的投标书进行质检
- 📥 导出下载 - 生成标准格式Word文档

### 认证

使用 JWT Bearer Token 认证。
        """,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ==================== 中间件配置 ====================

    # CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ==================== 异常处理 ====================
    register_exception_handlers(app)

    # ==================== 注册路由 ====================
    from app.api import auth, projects, documents, materials, bids, chat, quality, knowledge, templates, websocket

    # 健康检查
    @app.get("/health")
    async def health_check():
        return {"status": "healthy", "version": settings.app_version}

    # API路由
    api_prefix = "/api"
    app.include_router(auth.router, prefix=f"{api_prefix}/auth", tags=["认证"])
    app.include_router(projects.router, prefix=api_prefix, tags=["项目"])
    app.include_router(documents.router, prefix=api_prefix, tags=["文档"])
    app.include_router(materials.router, prefix=api_prefix, tags=["材料"])
    app.include_router(bids.router, prefix=api_prefix, tags=["投标书"])
    app.include_router(chat.router, prefix=api_prefix, tags=["对话"])
    app.include_router(quality.router, prefix=api_prefix, tags=["质量检查"])
    app.include_router(knowledge.router, prefix=api_prefix, tags=["知识库"])
    app.include_router(templates.router, prefix=api_prefix, tags=["模板"])

    # WebSocket路由
    app.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])

    return app


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
