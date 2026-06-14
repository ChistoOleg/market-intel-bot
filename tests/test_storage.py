from __future__ import annotations

from app.storage.repositories import (
    AlertsRepo,
    SentAlertsRepo,
    SnapshotRepo,
    UsersRepo,
    WhitelistRepo,
)


async def test_users(db):
    users = UsersRepo(db)
    await users.register(1)
    await users.register(1)
    assert await users.exists(1) is True
    assert await users.active_ids() == [1]


async def test_whitelist(db):
    users, wl = UsersRepo(db), WhitelistRepo(db)
    await users.register(1)
    await users.register(2)
    assert await wl.add(1, "aapl") is True
    assert await wl.add(1, "AAPL") is False
    assert await wl.list_for(1) == ["AAPL"]
    await wl.add(1, "TST")
    await wl.add(2, "TST")
    assert await wl.union_active() == {"AAPL", "TST"}
    assert sorted(await wl.holders_of("TST")) == [1, 2]
    assert await wl.count_for(1) == 2
    assert await wl.remove(1, "AAPL") is True
    assert await wl.remove(1, "AAPL") is False


async def test_sent_alerts(db):
    users, sa = UsersRepo(db), SentAlertsRepo(db)
    await users.register(1)
    assert await sa.was_sent(1, "TST", "a1") is False
    await sa.mark_sent(1, "TST", "a1")
    await sa.mark_sent(1, "TST", "a1")
    assert await sa.was_sent(1, "TST", "a1") is True


async def test_snapshots(db):
    snap = SnapshotRepo(db)
    await snap.upsert_many({"^GSPC": 5000.0})
    await snap.upsert_many({"^GSPC": 5100.0})
    assert await snap.get("^GSPC") == 5100.0
    assert await snap.get_all() == {"^GSPC": 5100.0}


async def test_alerts(db):
    users, al = UsersRepo(db), AlertsRepo(db)
    await users.register(1)
    aid = await al.add(1, "AAPL", "price", ">", 200.0, repeat=False)
    assert len(await al.list_for(1)) == 1
    assert await al.active_tickers() == {"AAPL"}
    await al.set_cooldown(aid, "2999-01-01T00:00:00+00:00")
    await al.deactivate(aid)
    assert await al.active() == []
    assert await al.remove(aid, 1) is True
    assert await al.remove(aid, 1) is False
