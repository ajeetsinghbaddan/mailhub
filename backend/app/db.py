from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings

# The engine keeps a pool of open connections to MySQL and reuses them.
engine = create_async_engine(
    settings.database_url,
    pool_size=10,         # keep up to 10 connections ready
    pool_pre_ping=True,   # check a connection is alive before using it
    pool_recycle=3600,    # replace connections every hour
    connect_args={"allow_public_key_retrieval": True},
)

# A factory that creates database sessions.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    """Give each API request its own session, then close it afterwards."""
    async with SessionLocal() as session:
        yield session