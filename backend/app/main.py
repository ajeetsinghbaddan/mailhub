import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import accounts, auth, mail, send
from app.mail.worker import SyncManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager = SyncManager()
    app.state.sync_manager = manager   # makes it reachable from every endpoint
    await manager.start()
    yield
    await manager.stop()


app = FastAPI(title="MailHub", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(mail.router)
app.include_router(send.router)


@app.get("/health")
async def health():
    return {"status": "ok"}