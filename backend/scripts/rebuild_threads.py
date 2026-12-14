import asyncio

from sqlalchemy import delete, select, update

from app.db import SessionLocal, engine
from app.mail.threads import assign_thread
from app.models import Message, Thread


async def main():
    async with SessionLocal() as session:
        # Start clean: un-thread everything, delete all threads
        await session.execute(update(Message).values(thread_id=None))
        await session.execute(delete(Thread))
        await session.commit()

        # Re-thread every message, oldest first
        result = await session.scalars(select(Message).order_by(Message.sent_at))
        messages = result.all()
        for message in messages:
            await assign_thread(session, message)

        await session.commit()
        print(f"Threaded {len(messages)} messages")


async def run():
    try:
        await main()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())