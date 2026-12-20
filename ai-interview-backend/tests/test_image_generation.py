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
