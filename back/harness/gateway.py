"""Shared transport. Harbor supplies its own connection at runtime."""
from openai import AsyncOpenAI


def connect(url, key, retries=1):
    return AsyncOpenAI(base_url=url, api_key=key, timeout=60, max_retries=retries)

