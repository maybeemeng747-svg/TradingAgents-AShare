"""DeepSeek V4.1 Flash catalog and client compatibility checks."""

from pathlib import Path

from api.main import _canonicalize_runtime_model_aliases
from tradingagents.llm_clients.model_catalog import (
    MODEL_API_CATALOG,
    MODEL_API_CATALOG_VERSION,
    canonicalize_deepseek_model,
)
from tradingagents.llm_clients.openai_client import OpenAIClient, UnifiedChatOpenAI


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_catalog_uses_current_flash_model_for_both_tiers():
    item = next(entry for entry in MODEL_API_CATALOG if entry["id"] == "deepseek")
    assert MODEL_API_CATALOG_VERSION == "2026-09-15"
    assert item["quick_model"] == "deepseek-flash"
    assert item["deep_model"] == "deepseek-flash"


def test_current_and_legacy_v4_names_are_reasoning_models():
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-flash") is True
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-v4-flash") is True
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-v4-pro") is True


def test_legacy_names_are_only_migrated_on_official_deepseek_endpoint():
    for model in (
        "deepseek-chat",
        "deepseek-reasoner",
        "deepseek-v4-flash",
        "deepseek-v4-pro",
    ):
        assert canonicalize_deepseek_model(model, "https://api.deepseek.com/v1") == "deepseek-flash"
    assert (
        canonicalize_deepseek_model("deepseek-v4-pro", "https://openrouter.ai/api/v1")
        == "deepseek-v4-pro"
    )


def test_direct_client_migrates_saved_legacy_alias_without_network_call():
    client = OpenAIClient(
        model="deepseek-v4-pro",
        base_url="https://api.deepseek.com/v1",
    )
    assert client.model == "deepseek-flash"


def test_runtime_config_migrates_all_saved_model_tiers_without_db_write():
    config = {
        "backend_url": "https://api.deepseek.com/v1",
        "quick_think_llm": "deepseek-v4-flash",
        "deep_think_llm": "deepseek-v4-pro",
        "mid_think_llm": "deepseek-chat",
        "ultra_think_llm": "deepseek-reasoner",
    }

    result = _canonicalize_runtime_model_aliases(config)

    assert result is config
    assert {
        result["quick_think_llm"],
        result["deep_think_llm"],
        result["mid_think_llm"],
        result["ultra_think_llm"],
    } == {"deepseek-flash"}


def test_frontend_preset_matches_backend_catalog():
    source = (PROJECT_ROOT / "frontend/src/pages/Settings.tsx").read_text("utf-8")
    assert "defaultQuickModel: 'deepseek-flash'" in source
    assert "defaultDeepModel: 'deepseek-flash'" in source
    assert "defaultQuickModel: 'deepseek-chat'" not in source
    assert "defaultDeepModel: 'deepseek-reasoner'" not in source
