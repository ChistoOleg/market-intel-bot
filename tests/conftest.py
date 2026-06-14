from __future__ import annotations

import pytest_asyncio

from app.storage.db import Database


@pytest_asyncio.fixture
async def db(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    await database.connect()
    await database.initialize()
    try:
        yield database
    finally:
        await database.close()
