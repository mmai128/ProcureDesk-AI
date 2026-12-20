"""Fast Gemini and local PostgreSQL configuration."""
import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()

def database_url():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL in .env before starting.")
    return url

def model_name():
    return os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


@lru_cache
def get_llm():
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=model_name(),
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0,
        reasoning_effort="low",
        max_tokens=1400,
        timeout=30,
        max_retries=1,
    )