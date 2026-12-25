"""Shared transport. Harbor supplies its own connection at runtime."""
from openai import AsyncOpenAI, Timeout


def connect(url, key, retries=1):
    timeout = Timeout(connect=10.0, read=25.0, write=15.0, pool=10.0)
    return AsyncOpenAI(base_url=url, api_key=key, timeout=timeout, max_retries=retries)
