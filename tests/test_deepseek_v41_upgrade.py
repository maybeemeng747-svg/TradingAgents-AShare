"""[UPSTREAM-1215-004] deepseek_v4_pro_selectable — DeepSeek V4.1 Flash catalog, retired aliases
and V4 Pro compatibility checks.

deepseek-v4-pro is a model of its own and is passed through instead of being mapped; only the
retired aliases deepseek-chat, deepseek-reasoner and deepseek-v4-flash become deepseek-flash,
and only on the official DeepSeek endpoints. Both are matched without regard to case and
surrounding whitespace and answered in the official spelling, so that the settings-page warmup
and the analysis path send the provider the same name.
"""

from pathlib import Path

import pytest

from api.main import _canonicalize_runtime_model_aliases
from tradingagents.llm_clients.model_catalog import (
    MODEL_API_CATALOG,
    MODEL_API_CATALOG_VERSION,
    canonicalize_deepseek_model,
)
from tradingagents.llm_clients.openai_client import OpenAIClient, UnifiedChatOpenAI


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RETIRED_ALIASES = ("deepseek-chat", "deepseek-reasoner", "deepseek-v4-flash")
OFFICIAL_BASE_URLS = ("https://api.deepseek.com", "https://api.deepseek.com/v1")
OTHER_BASE_URLS = ("https://openrouter.ai/api/v1", "https://example.invalid/v1", "", None)
TIER_KEYS = ("quick_think_llm", "deep_think_llm", "mid_think_llm", "ultra_think_llm")


def test_catalog_uses_current_flash_model_for_both_tiers():
    item = next(entry for entry in MODEL_API_CATALOG if entry["id"] == "deepseek")
    assert MODEL_API_CATALOG_VERSION == "2026-12-16"
    assert item["quick_model"] == "deepseek-flash"
    assert item["deep_model"] == "deepseek-flash"


def test_current_and_legacy_v4_names_are_reasoning_models():
    # The name-based branch V4 Pro relies on: no temperature is sent for it.
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-flash") is True
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-v4-flash") is True
    assert UnifiedChatOpenAI._is_reasoning_model("deepseek-v4-pro") is True
    assert UnifiedChatOpenAI._is_reasoning_model("DeepSeek-V4-Pro") is True


@pytest.mark.parametrize("model", RETIRED_ALIASES)
@pytest.mark.parametrize("base_url", OFFICIAL_BASE_URLS + ("https://API.DEEPSEEK.COM/v1/",))
def test_retired_names_are_migrated_on_official_deepseek_endpoint(model, base_url):
    assert canonicalize_deepseek_model(model, base_url) == "deepseek-flash"


@pytest.mark.parametrize("model", RETIRED_ALIASES)
@pytest.mark.parametrize("base_url", OTHER_BASE_URLS)
def test_retired_names_are_left_alone_elsewhere(model, base_url):
    assert canonicalize_deepseek_model(model, base_url) == model


@pytest.mark.parametrize("model", ["DeepSeek-Chat", "DEEPSEEK-REASONER", "  deepseek-v4-flash  "])
def test_retired_alias_matching_ignores_case_and_surrounding_space(model):
    assert canonicalize_deepseek_model(model, "https://api.deepseek.com/v1") == "deepseek-flash"


@pytest.mark.parametrize(
    "model",
    ["deepseek-chat-v2", "deepseek-reasoner-2", "deepseek-v4-flash-1101", "deepseek-chatbot", "prefix-deepseek-chat"],
)
def test_retired_aliases_are_matched_exactly_not_by_prefix(model):
    assert canonicalize_deepseek_model(model, "https://api.deepseek.com/v1") == model


@pytest.mark.parametrize("base_url", OFFICIAL_BASE_URLS)
@pytest.mark.parametrize(
    "model",
    ["deepseek-v4-pro", "DeepSeek-V4-Pro", "DEEPSEEK-V4-PRO", " deepseek-v4-pro ", "\u3000deepseek-v4-pro\t"],
)
def test_v4_pro_is_passed_through_in_the_official_spelling_on_official_endpoints(model, base_url):
    assert canonicalize_deepseek_model(model, base_url) == "deepseek-v4-pro"


@pytest.mark.parametrize("model", ["deepseek-v4-prox", "deepseek-v4-pro-2", "my-deepseek-v4-pro", "v4-pro"])
@pytest.mark.parametrize("base_url", OFFICIAL_BASE_URLS)
def test_only_the_exact_v4_pro_name_counts(model, base_url):
    assert canonicalize_deepseek_model(model, base_url) == model


@pytest.mark.parametrize("base_url", OTHER_BASE_URLS)
def test_v4_pro_is_left_alone_elsewhere(base_url):
    assert canonicalize_deepseek_model("deepseek-v4-pro", base_url) == "deepseek-v4-pro"


def test_lookalike_of_the_official_host_is_not_an_official_endpoint():
    for base_url in ("https://api.deepseek.com.example.invalid/v1", "https://api.deepseek.community/v1"):
        assert canonicalize_deepseek_model("deepseek-chat", base_url) == "deepseek-chat"


def test_direct_client_migrates_saved_retired_alias_without_network_call():
    client = OpenAIClient(model="deepseek-v4-flash", base_url="https://api.deepseek.com/v1")
    assert client.model == "deepseek-flash"


def test_direct_client_keeps_v4_pro_without_network_call():
    client = OpenAIClient(model="deepseek-v4-pro", base_url="https://api.deepseek.com/v1")
    assert client.model == "deepseek-v4-pro"
    llm = client.get_llm()
    assert llm.model_name == "deepseek-v4-pro"
    assert llm.temperature is None  # built as a reasoning model, like deepseek-flash


def test_a_padded_or_capitalised_v4_pro_reaches_the_provider_as_the_official_name():
    # The settings page strips the name before warming up; the analysis path used to send it as typed.
    client = OpenAIClient(model="  DeepSeek-V4-Pro \n", base_url="https://api.deepseek.com/v1")
    llm = client.get_llm()

    assert client.model == "deepseek-v4-pro"
    assert llm.model_name == "deepseek-v4-pro"
    assert llm.temperature is None  # recognised as a reasoning model once the whitespace is gone


def test_runtime_config_migrates_retired_aliases_in_every_tier_without_db_write():
    config = {
        "backend_url": "https://api.deepseek.com/v1",
        "quick_think_llm": "deepseek-v4-flash",
        "deep_think_llm": "deepseek-v4-flash",
        "mid_think_llm": "deepseek-chat",
        "ultra_think_llm": "deepseek-reasoner",
    }

    result = _canonicalize_runtime_model_aliases(config)

    assert result is config
    assert {result[key] for key in TIER_KEYS} == {"deepseek-flash"}


@pytest.mark.parametrize("key", TIER_KEYS)
def test_runtime_config_keeps_a_saved_v4_pro_in_whichever_tier(key):
    config = {"backend_url": "https://api.deepseek.com/v1", key: "deepseek-v4-pro"}
    for other in TIER_KEYS:
        config.setdefault(other, "deepseek-flash")

    result = _canonicalize_runtime_model_aliases(config)

    assert result is config
    assert result[key] == "deepseek-v4-pro"
    assert {result[other] for other in TIER_KEYS if other != key} == {"deepseek-flash"}


def test_runtime_config_keeps_v4_pro_next_to_a_retired_alias():
    config = {
        "backend_url": "https://api.deepseek.com",
        "quick_think_llm": "deepseek-v4-pro",
        "deep_think_llm": "deepseek-v4-pro",
        "mid_think_llm": "deepseek-chat",
        "ultra_think_llm": "deepseek-v4-flash",
    }

    result = _canonicalize_runtime_model_aliases(config)

    assert result["quick_think_llm"] == "deepseek-v4-pro"
    assert result["deep_think_llm"] == "deepseek-v4-pro"
    assert result["mid_think_llm"] == "deepseek-flash"
    assert result["ultra_think_llm"] == "deepseek-flash"


def test_frontend_preset_matches_backend_catalog():
    source = (PROJECT_ROOT / "frontend/src/pages/Settings.tsx").read_text("utf-8")
    assert "defaultQuickModel: 'deepseek-flash'" in source
    assert "defaultDeepModel: 'deepseek-flash'" in source
    assert "defaultQuickModel: 'deepseek-chat'" not in source
    assert "defaultDeepModel: 'deepseek-reasoner'" not in source
    assert "defaultDeepModel: 'deepseek-v4-pro'" not in source  # the preset stays Flash
