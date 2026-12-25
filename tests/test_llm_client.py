import sys
import types
from typing import Literal
from unittest.mock import Mock, patch

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.anthropic_client import create_chat_model


def make_settings(
    *,
    llm_provider: Literal["ollama", "anthropic"] = "ollama",
    anthropic_api_key: str = "",
    ollama_base_url: str = "http://localhost:11434",
    ollama_model: str = "llama3.2",
):
    return Settings(
        anthropic_api_key=anthropic_api_key,
        neo4j_uri="bolt://localhost:7687",
        neo4j_username="neo4j",
        neo4j_password="password",
        redis_url="redis://localhost:6379",
        jwt_secret="test-secret-with-more-than-32-characters",
        llm_provider=llm_provider,
        ollama_base_url=ollama_base_url,
        ollama_model=ollama_model,
    )


def test_ollama_provider_uses_configured_local_model():
    constructor = Mock()
    ollama_module = types.ModuleType("langchain_ollama")
    setattr(ollama_module, "ChatOllama", constructor)

    with patch.dict(sys.modules, {"langchain_ollama": ollama_module}):
        model = create_chat_model(make_settings(
            llm_provider="ollama",
            ollama_base_url="http://localhost:11434",
            ollama_model="qwen3.5:4b",
        ))

    constructor.assert_called_once_with(
        model="qwen3.5:4b",
        base_url="http://localhost:11434",
        reasoning=False,
    )
    assert model is constructor.return_value


def test_anthropic_provider_keeps_api_key_switch_available():
    with patch("langchain_anthropic.ChatAnthropic") as constructor:
        model = create_chat_model(make_settings(
            llm_provider="anthropic",
            anthropic_api_key="test-key",
        ))

    constructor.assert_called_once_with(
        model_name="claude-haiku-5-5",
        timeout=None,
        stop=None,
        api_key=SecretStr("test-key"),
    )
    assert model is constructor.return_value


def test_anthropic_provider_requires_api_key():
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        create_chat_model(make_settings(llm_provider="anthropic"))
