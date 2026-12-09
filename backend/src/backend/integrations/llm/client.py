from functools import lru_cache
from langchain.chat_models import init_chat_model
from backend.core.config import settings


@lru_cache
def get_chat_model():
    s = settings()

    return init_chat_model(
        model=s.llm_model,
        model_provider="openai",
        api_key=s.openai_api_key,
        temperature=0.1,
        max_tokens=750
    )