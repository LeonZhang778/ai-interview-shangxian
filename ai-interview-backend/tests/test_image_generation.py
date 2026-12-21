import asyncio
import base64
from types import SimpleNamespace

from app.infrastructure.ai import service as ai_service_module
from app.modules.media.service import ImageService


def _provider(name, model, priority):
    return {
        "provider_id": priority,
        "provider_type": "image",
        "name": name,
        "selected_model": model,
        "priority": priority,
        "extra_options": {},
    }


def _patch_breaker(monkeypatch):
    async def allow_call(_key):
        return True

    async def record(_key):
        return None

    monkeypatch.setattr(ai_service_module.circuit_breaker, "allow_call", allow_call)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "record_success", record)
    monkeypatch.setattr(ai_service_module.circuit_breaker, "record_failure", record)


def test_image_generation_uses_primary_and_records_actual_provider(monkeypatch):
    calls, outcomes = [], []
    image_bytes = b"generated image"

    async def get_providers(provider_type, **kwargs):
        assert provider_type == "image"
        assert kwargs == {"min_priority": 1, "max_priority": 100}
        return [_provider("primary", "image-model", 1), _provider("backup", "backup-model", 2)]

    async def record_provider(provider, status):
        outcomes.append((provider["name"], status))

    def get_client(provider):
        class Images:
            async def generate(self, **kwargs):
                calls.append((provider["name"], kwargs["model"], kwargs["prompt"]))
                return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(image_bytes).decode(), url=None)])
        return SimpleNamespace(images=Images())

    monkeypatch.setattr(ai_service_module, "_get_active_providers", get_providers)
    monkeypatch.setattr(ai_service_module, "_record_provider_call", record_provider)
    monkeypatch.setattr(ai_service_module, "_get_client", get_client)
    _patch_breaker(monkeypatch)

    result = asyncio.run(ImageService.generate_image("synthetic prompt"))

    assert result == image_bytes
    assert calls == [("primary", "image-model", "synthetic prompt")]
    assert outcomes == [("primary", "success")]


def test_image_generation_fails_over_to_next_unique_tier(monkeypatch):
    calls, outcomes = [], []
    image_bytes = b"backup image"

    async def get_providers(*args, **kwargs):
        return [_provider("primary", "same-name", 1), _provider("backup", "same-name", 2)]

    async def record_provider(provider, status):
        outcomes.append((provider["name"], status))

    def get_client(provider):
        class Images:
            async def generate(self, **kwargs):
                calls.append(provider["name"])
                if provider["name"] == "primary":
                    raise RuntimeError("synthetic upstream failure")
                return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(image_bytes).decode(), url=None)])
        return SimpleNamespace(images=Images())

    monkeypatch.setattr(ai_service_module, "_get_active_providers", get_providers)
    monkeypatch.setattr(ai_service_module, "_record_provider_call", record_provider)
    monkeypatch.setattr(ai_service_module, "_get_client", get_client)
    _patch_breaker(monkeypatch)

    result = asyncio.run(ImageService.generate_image("synthetic prompt"))

    assert result == image_bytes
    assert calls == ["primary", "backup"]
    assert outcomes == [("primary", "failed"), ("backup", "success")]


def test_image_worker_reuses_loop_between_tasks(monkeypatch):
    from app.core.async_runner import run_async
    from app.modules.media import image_tasks

    loops = []

    async def probe(task_id):
        loops.append(asyncio.get_running_loop())

    monkeypatch.setattr(image_tasks, "_process_task", probe)
    run_async(probe(0))
    image_tasks.generate_image_task.run(1)
    image_tasks.generate_image_task.run(2)
    assert loops[0] is loops[1] is loops[2] and not loops[2].is_closed()


def test_image_list_and_detail_hide_historical_errors(monkeypatch):
    from unittest.mock import AsyncMock
    from app.models import ImageTask
    from app.modules.media.service import image_task_repository

    raw = "Task <Task pending name='Task-99' coro=<_process_task()>> attached to a different loop"
    tasks = [ImageTask(id=i, status=status, error_message=raw) for i, status in enumerate(
        ("failed", "pending", "processing", "success"), start=1
    )]
    monkeypatch.setattr(image_task_repository, "list_for_user", AsyncMock(return_value=(tasks, 4)))
    monkeypatch.setattr(image_task_repository, "get_for_user", AsyncMock(return_value=tasks[0]))
    items = asyncio.run(ImageService.get_tasks(None, 1))["items"]
    detail = asyncio.run(ImageService.get_task(None, 1, 1))
    assert items[0] == detail
    assert detail["error_message"] == "图片生成服务暂时异常，请稍后重试。"
    assert all(item["error_message"] is None for item in items[1:])
    assert raw not in str(items)


def test_image_worker_rolls_back_and_stores_only_public_failure(monkeypatch, caplog):
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock
    from app.models import ImageTask
    from app.modules.media import image_tasks

    db = AsyncMock()
    db.get.return_value = ImageTask(id=7, status="pending", prompt="private prompt")

    @asynccontextmanager
    async def session():
        yield db

    failure = RuntimeError("Task <Task pending> upstream details")
    monkeypatch.setattr(image_tasks, "async_session", session)
    monkeypatch.setattr(image_tasks.image_service, "generate_image", AsyncMock(side_effect=failure))
    asyncio.run(image_tasks._process_task(7))
    db.rollback.assert_awaited_once()
    assert db.commit.await_count == 2
    values = db.execute.await_args.args[0].compile().params
    assert values["status"] == "failed"
    assert values["error_message"] == "图片生成服务暂时异常，请稍后重试。"
    assert "private prompt" not in caplog.text and str(failure) not in caplog.text


def test_image_queue_error_uses_same_public_message(monkeypatch):
    from unittest.mock import AsyncMock, Mock
    import pytest
    from app.api.client.v1 import image
    from app.modules.media.image_tasks import generate_image_task
    from app.modules.media.service import image_task_repository
    from app.models import ImageTask

    task = ImageTask(id=7, user_id=3, status="pending")
    monkeypatch.setattr(image, "get_setting_bool", AsyncMock(return_value=True))
    monkeypatch.setattr(image, "check_image_rate_limit", AsyncMock())
    monkeypatch.setattr(image.image_service, "create_task", AsyncMock(return_value={"task_id": 7}))
    monkeypatch.setattr(image_task_repository, "get_for_user", AsyncMock(return_value=task))
    monkeypatch.setattr(generate_image_task, "delay", Mock(side_effect=RuntimeError("queue internals")))
    with pytest.raises(image.APIException) as caught:
        asyncio.run(image.generate_image(image.ImageGenerate(prompt="test"), SimpleNamespace(id=3), AsyncMock()))
    assert caught.value.status_code == 503 and task.status == "failed"
    assert caught.value.detail == task.error_message == "图片生成服务暂时异常，请稍后重试。"
