from functools import lru_cache
from langchain_openai import OpenAIEmbeddings
from backend.core.config import settings
from backend.observability.tracing import trace


@lru_cache
def get_embedding_model():
    s = settings()

    return OpenAIEmbeddings(
        model=s.embedding_model,
        api_key=s.openai_api_key
    )


@trace("embed")
def embed(text):
    return get_embedding_model().embed_query(text)