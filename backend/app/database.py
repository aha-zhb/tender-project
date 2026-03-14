"""
智标AI招投标系统 - 数据库配置
使用 SQLAlchemy 2.0 异步模式
"""

from typing import AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy基类"""

    pass


# 全局引擎和会话工厂
engine: Optional[AsyncEngine] = None
async_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def get_engine():
    """获取数据库引擎（延迟初始化）"""
    global engine
    if engine is None:
        settings = get_settings()

        # 根据环境选择连接池策略
        if settings.is_production:
            # 生产环境：使用连接池
            engine = create_async_engine(
                settings.database_url,
                pool_size=settings.database_pool_size,
                max_overflow=settings.database_max_overflow,
                echo=settings.debug,
                pool_pre_ping=True,
            )
        else:
            # 开发环境：简化配置
            engine = create_async_engine(
                settings.database_url,
                echo=settings.debug,
                poolclass=NullPool,
            )

    return engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """获取会话工厂（延迟初始化）"""
    global async_session_factory
    if async_session_factory is None:
        engine = get_engine()
        async_session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            autocommit=False,
        )

    return async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    数据库会话依赖

    用法：
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            ...
    """
    session_factory = get_session_factory()

    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """初始化数据库（创建所有表）"""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db():
    """关闭数据库连接"""
    global engine
    if engine:
        await engine.dispose()
        engine = None
