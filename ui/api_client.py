import os

import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
_client = httpx.Client(base_url=API_URL, timeout=120)


def get(path: str, **params):
    r = _client.get(path, params=params)
    r.raise_for_status()
    return r.json()


def post(path: str, payload: dict | None = None):
    r = _client.post(path, json=payload or {})
    r.raise_for_status()
    return r.json()
