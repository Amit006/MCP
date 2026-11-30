from langchain_anthropic import ChatAnthropic
from app.core.config import settings

llm = ChatAnthropic(
    model="claude-haiku-5-5",
    api_key=settings.anthropic_api_key,
)
