from functools import lru_cache

from groq import Groq

from backend.core.config import settings


@lru_cache(maxsize=1)
def get_groq_client() -> Groq:
    return Groq(
        api_key=settings.groq_api_key,
        timeout=60.0,
        max_retries=2,
    )
