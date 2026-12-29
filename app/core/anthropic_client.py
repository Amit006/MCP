from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import SecretStr

from app.core.config import Settings, settings


def create_chat_model(config: Settings | None = None) -> BaseChatModel:
    config = config or settings
    if config.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=config.ollama_model,
            base_url=config.ollama_base_url,
            reasoning=config.ollama_reasoning,
        )

    if not config.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic")

    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model_name="claude-haiku-5-5",
        timeout=None,
        stop=None,
        api_key=SecretStr(config.anthropic_api_key),
    )


llm = create_chat_model()
