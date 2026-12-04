import asyncio
import json
from pathlib import Path

import pytest

from investigator.provider_settings import SettingsStore, SettingsValidationError

KEY = "sk-proj-ABCDEFGHIJKLMNOP1234"


@pytest.fixture
async def store(tmp_path: Path) -> SettingsStore:
    s = SettingsStore(tmp_path / "data" / "settings.json", cli_model="opus")
    await s.load()
    return s


async def test_resolve_falls_back_to_cli_when_no_keys(store: SettingsStore) -> None:
    choice = store.resolve()
    assert choice.provider == "claude-cli"
    assert choice.model == "opus"


async def test_resolve_uses_first_in_priority_with_key_and_model(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key=KEY, model="gpt-x")
    await store.save_provider("google", api_key="g-key-123456789", model="gemini-x")
    await store.set_priority(["google", "openai", "anthropic"])
    assert store.resolve().provider == "google"
    await store.set_priority(["anthropic", "openai", "google"])
    assert store.resolve().provider == "openai"  # anthropic has no key


async def test_key_without_model_is_skipped(store: SettingsStore) -> None:
    await store.save_provider("anthropic", api_key=KEY)
    assert store.resolve().provider == "claude-cli"


async def test_public_view_masks_keys(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key=KEY, model="gpt-x")
    view = store.public_view()
    dumped = json.dumps(view)
    assert KEY not in dumped
    assert "ABCDEFGHIJKLMNOP" not in dumped
    assert view["providers"]["openai"]["key_masked"] == "sk-…1234"
    assert view["active"]["provider"] == "openai"


async def test_short_key_fully_masked(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key="short-key", model="m")
    assert store.public_view()["providers"]["openai"]["key_masked"] == "••••"


async def test_corrupt_file_uses_defaults(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    s = SettingsStore(path, cli_model="opus")
    await s.load()
    assert s.resolve().provider == "claude-cli"
    assert "unreadable" in caplog.text
    assert path.read_text(encoding="utf-8") == "{not json"  # not overwritten until next save


async def test_persists_and_reloads(store: SettingsStore, tmp_path: Path) -> None:
    await store.save_provider("openai", api_key=KEY, model="gpt-x")
    again = SettingsStore(tmp_path / "data" / "settings.json", cli_model="opus")
    await again.load()
    assert again.api_key("openai") == KEY
    assert again.resolve().model == "gpt-x"


async def test_concurrent_saves_leave_valid_json(store: SettingsStore, tmp_path: Path) -> None:
    values = [f"m-{i}" for i in range(50)]
    await asyncio.gather(*(store.save_provider("openai", model=v) for v in values))
    path = tmp_path / "data" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["providers"]["openai"]["model"] in values
    assert not list(path.parent.glob("*.tmp"))


async def test_new_key_resets_validation(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key=KEY)
    await store.mark_tested("openai", ["gpt-a", "gpt-b"])
    assert store.public_view()["providers"]["openai"]["valid"] is True
    await store.save_provider("openai", api_key=KEY + "X")
    view = store.public_view()["providers"]["openai"]
    assert view["valid"] is False and view["models"] == []


async def test_model_must_be_in_tested_list(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key=KEY)
    await store.mark_tested("openai", ["gpt-a"])
    with pytest.raises(SettingsValidationError):
        await store.save_provider("openai", model="gpt-zzz")
    await store.save_provider("openai", model="gpt-a")
    assert store.resolve().model == "gpt-a"


async def test_priority_must_be_permutation(store: SettingsStore) -> None:
    with pytest.raises(SettingsValidationError):
        await store.set_priority(["openai", "openai", "google"])  # type: ignore[list-item]


async def test_delete_provider_falls_back(store: SettingsStore) -> None:
    await store.save_provider("openai", api_key=KEY, model="gpt-x")
    await store.delete_provider("openai")
    assert store.resolve().provider == "claude-cli"
    assert store.api_key("openai") is None
