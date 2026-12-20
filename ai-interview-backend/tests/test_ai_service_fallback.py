import asyncio
from types import SimpleNamespace

import pytest

from app.exceptions.http_exceptions import ServerError
from app.infrastructure.ai import service as ai_service_module
from app.infrastructure.ai.service import AIService
from app.modules.interview.evaluation import DEFAULT_RUBRIC
from app.modules.interview.evaluation import evaluation_service
from app.modules.interview.metrics import interview_metrics
from app.utils.circuit_breaker import CircuitBreakerOpen


def _provider(provider_id, priority):
    return SimpleNamespace(
        id=provider_id,
        name=f"provider-{provider_id}",
        base_url=f"https://provider-{provider_id}.example/v1",
        api_key=f"key-{provider_id}",
        selected_model=f"model-{provider_id}",
        extra_headers={},
        extra_options={},
        priority=priority,
    )


def test_get_active_providers_uses_ordered_database_fallback_for_corrupt_cache(monkeypatch):
    class _DbResult:
        def scalars(self):
            return self

        def all(self):
            return [_provider(1, 1), _provider(2, 2)]

    class _Db:
        closed = False

        async def execute(self, query):
            return _DbResult()

        async def close(self):
            self.closed = True

    db = _Db()

    async def get_db():
        yield db

    async def corrupt_cache(key):
        return "not-json"

    async def cache_write_fails(*args):
        raise RuntimeError("redis unavailable")

    monkeypatch.setattr("app.infrastructure.database.session.get_db", get_db)
    monkeypatch.setattr("app.infrastructure.redis.client.redis_client.get", corrupt_cache)
    monkeypatch.setattr(
        "app.infrastructure.redis.client.redis_client.set_with_ttl", cache_write_fails
    )

    providers = asyncio.run(ai_service_module._get_active_providers("text", 1, 3))

    assert [provider["provider_id"] for provider in providers] == [1, 2]
    assert db.closed is True


def test_get_active_providers_reports_when_no_provider_is_available(monkeypatch):
    class _DbResult:
        def scalars(self):
            return self

        def all(self):
            return []

    class _Db:
        async def execute(self, query):
            return _DbResult()

        async def close(self):
            pass

    async def get_db():
        yield _Db()

    async def no_cache(key):
        return None

    monkeypatch.setattr("app.infrastructure.database.session.get_db", get_db)
    monkeypatch.setattr("app.infrastructure.redis.client.redis_client.get", no_cache)

    with pytest.raises(ServerError, match="未找到激活"):
        asyncio.run(ai_service_module._get_active_providers("text", 1, 3))


def test_chat_skips_open_primary_and_falls_back_by_priority(monkeypatch):
    providers = [
        {"name": "primary", "selected_model": "model-1", "priority": 1},
        {"name": "backup", "selected_model": "model-2", "priority": 2},
    ]
    called = []

    async def get_providers(*args, **kwargs):
        return providers

    async def allow_call(model):
        if model == "model-1":
            raise CircuitBreakerOpen("open")
        return True

    async def record_success(model):
        return None

    async def fake_call(messages, temperature, model, *, provider_config=None, **kwargs):
        called.append(provider_config["name"])
        return "backup response"

    monkeypatch.setattr(ai_service_module, "_get_active_providers", get_providers)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "allow_call", allow_call)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "record_success", record_success)
    monkeypatch.setattr(AIService, "_call_model", fake_call)
    interview_metrics.reset()

    result = asyncio.run(AIService._chat([]))

    assert result == "backup response"
    assert called == ["backup"]
    assert interview_metrics.snapshot()["counters"][interview_metrics.CIRCUIT_BREAKER_OPEN] == 1
    assert interview_metrics.snapshot()["counters"][interview_metrics.MULTI_PROVIDER_FALLBACK] == 1


def test_evaluate_answer_stream_returns_valid_cache_without_model_call(monkeypatch):
    cached = '回答结构清晰。__EVALUATION_JSON__{"score":8.0}'

    async def fake_rubric():
        return DEFAULT_RUBRIC

    async def get_cache(prefix, content):
        assert prefix == "evaluate_stream"
        return cached

    async def forbidden_stream(*args, **kwargs):
        raise AssertionError("cache hit must skip provider call")
        yield ""

    monkeypatch.setattr(evaluation_service, "get_current_rubric", fake_rubric)
    monkeypatch.setattr("app.infrastructure.redis.client.redis_client.get_llm_cache", get_cache)
    monkeypatch.setattr(AIService, "_chat_stream", forbidden_stream)

    async def collect():
        return [chunk async for chunk in AIService.evaluate_answer_stream(
            question="Q", answer="A", resume_context={}, chat_history=[]
        )]

    assert asyncio.run(collect()) == [cached]


def test_non_stream_evaluation_continues_when_redis_cache_is_unavailable(monkeypatch):
    async def fake_rubric():
        return DEFAULT_RUBRIC

    async def redis_down(*args, **kwargs):
        raise RuntimeError("redis unavailable")

    async def model_response(*args, **kwargs):
        return '{"score":8.0,"feedback":"ok"}'

    monkeypatch.setattr(evaluation_service, "get_current_rubric", fake_rubric)
    monkeypatch.setattr("app.infrastructure.redis.client.redis_client.get_llm_cache", redis_down)
    monkeypatch.setattr("app.infrastructure.redis.client.redis_client.set_llm_cache", redis_down)
    monkeypatch.setattr(AIService, "_chat", model_response)

    result = asyncio.run(
        AIService.evaluate_answer("Q", "A", {}, [], rubric=DEFAULT_RUBRIC)
    )

    assert result["score"] == 8.0


def test_provider_circuit_keys_are_isolated_even_for_same_model():
    assert ai_service_module._provider_circuit_key({"provider_id": 11, "selected_model": "shared-model"}) != ai_service_module._provider_circuit_key({"provider_id": 12, "selected_model": "shared-model"})
    assert ai_service_module._provider_circuit_key({"selected_model": "legacy-model"}) == "legacy-model"


def test_chat_uses_only_the_unique_priority_chain_and_stops_on_success(monkeypatch):
    providers = [
        {"provider_id": 11, "name": "primary", "selected_model": "m1", "priority": 1},
        {"provider_id": 12, "name": "backup-one", "selected_model": "m2", "priority": 2},
        {"provider_id": 13, "name": "backup-two", "selected_model": "m3", "priority": 3},
        {"provider_id": 14, "name": "later-backup", "selected_model": "m4", "priority": 4},
    ]
    called = []

    async def get_providers(*args, **kwargs):
        assert kwargs == {"min_priority": 1, "max_priority": 100}
        return providers

    async def allow_call(_key): return True
    async def record(_key): return None
    async def record_provider(provider, status): called.append(("outcome", provider["name"], status))

    async def fake_call(messages, temperature, model, *, provider_config=None, **kwargs):
        called.append(("call", provider_config["name"]))
        if provider_config["name"] in {"primary", "backup-one"}:
            raise RuntimeError("synthetic failure")
        return "synthetic success"

    monkeypatch.setattr(ai_service_module, "_get_active_providers", get_providers)
    monkeypatch.setattr(ai_service_module, "_record_provider_call", record_provider)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "allow_call", allow_call)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "record_success", record)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "record_failure", record)
    monkeypatch.setattr(AIService, "_call_model", fake_call)

    assert asyncio.run(AIService._chat([])) == "synthetic success"
    assert [item for item in called if item[0] == "call"] == [
        ("call", "primary"), ("call", "backup-one"), ("call", "backup-two")
    ]
    assert ("outcome", "backup-two", "success") in called
