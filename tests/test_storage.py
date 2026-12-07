from radar.storage.db import utcnow
from tests.conftest import make_post


async def test_dedup(storage):
    p = make_post(5)
    first = await storage.insert_post_if_new(p)
    assert first is not None
    assert await storage.insert_post_if_new(p) is None
    assert await storage.insert_post_if_new(make_post(5, channel="other")) is not None


async def test_transition_is_atomic(storage):
    rid = await storage.insert_post_if_new(make_post(1))
    await storage.set_status(rid, "sent")
    assert await storage.transition(rid, ("sent",), "taken")
    assert not await storage.transition(rid, ("sent",), "taken")  # двойное нажатие
    assert (await storage.get_post(rid))["status"] == "taken"


async def test_claim_owner_once(storage):
    assert await storage.get_owner() is None
    assert await storage.claim_owner(111)
    assert not await storage.claim_owner(222)
    assert await storage.get_owner() == 111


async def test_snoozed_due(storage):
    from datetime import timedelta

    rid = await storage.insert_post_if_new(make_post(1))
    await storage.set_status(rid, "sent")
    await storage.transition(rid, ("sent",), "snoozed", snooze_until=utcnow() - timedelta(minutes=1))
    assert [r["id"] for r in await storage.due_snoozed()] == [rid]
