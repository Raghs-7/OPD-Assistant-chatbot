"""Online migration runner. No database credentials are read from alembic.ini."""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from app.core.config import Settings
from app.db.engine import make_engine
from app.db.models import Base


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    engine = make_engine(Settings())
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
    await engine.dispose()


asyncio.run(run())
