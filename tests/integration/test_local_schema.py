"""An existing local SQLite file gets the columns that were added to the code later."""

from pathlib import Path

from sqlalchemy import text

from polybot.data import repo
from polybot.data.db import create_schema, make_engine, make_sessionmaker


async def test_old_sqlite_file_is_updated_and_keeps_its_data(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'old.db'}")
    try:
        await create_schema(engine)
        async with engine.begin() as conn:  # back to the table from before the bot languages
            await conn.execute(text("ALTER TABLE subscriptions DROP COLUMN language"))
            await conn.execute(
                text(
                    "INSERT INTO subscriptions (chat_id, user_id, active, budget, filters, created_at, updated_at) "
                    "VALUES (1, 1, 1, 100, '{}', '2026-12-01', '2026-12-01')"
                )
            )
        await create_schema(engine)
        await create_schema(engine)  # repeating it changes nothing
        async with make_sessionmaker(engine)() as s:
            assert [(x.chat_id, x.language) for x in await repo.active_subscriptions(s)] == [(1, "en")]
    finally:
        await engine.dispose()
