import json
from unittest.mock import AsyncMock

import httpx
import pytest

from radar.llm.gigachat_provider import GigaChatProvider

KEY = "aisk_" + "x" * 76


async def test_aisk_uses_aistudio_bearer_and_model_fallback():
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        calls.append((str(req.url), req.headers["authorization"], body["model"]))
        assert body["messages"][0] == {"role": "system", "content": "S"}
        if body["model"] == "GigaChat-2":
            return httpx.Response(404, json={"error": "model not found"})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

    p = GigaChatProvider(KEY, model="GigaChat-2")
    p._http = httpx.AsyncClient(base_url="https://api.aistudio.giga.chat/v1", headers={"Authorization": f"Bearer {KEY}"},
                                transport=httpx.MockTransport(handler))
    assert await p.complete("S", "U", 50) == "ok"
    assert calls[0][0] == "https://api.aistudio.giga.chat/v1/chat/completions"
    assert calls[0][1] == f"Bearer {KEY}"
    assert [c[2] for c in calls] == ["GigaChat-2", "GigaChat"]
    assert p._models[0] == "GigaChat"
    await p.aclose()


async def test_classic_key_sends_dict_messages_no_validation_error():
    pytest.importorskip("gigachat")
    from gigachat.models import Chat

    p = GigaChatProvider("YmFzZTY0OmtleQ==", verify_ssl=False)
    resp = type("R", (), {"choices": [type("C", (), {"message": type("M", (), {"content": "hi"})()})()]})()
    p._client = AsyncMock()
    p._client.achat = AsyncMock(return_value=resp)
    assert await p.complete("S", "U", 50) == "hi"
    payload = p._client.achat.await_args.args[0]
    assert isinstance(payload, Chat)
    assert [m.role for m in payload.messages] == ["system", "user"]
