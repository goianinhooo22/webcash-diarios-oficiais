from __future__ import annotations

from threading import local
from typing import Any

import requests
from requests.adapters import HTTPAdapter

from app.core.config import settings


_thread_state = local()


def get_session() -> requests.Session:
    """Return one pooled HTTP session per worker thread.

    Requests' Session reuses TCP/TLS connections. Keeping it thread-local avoids
    sharing mutable session state between simultaneous searches.
    """
    session = getattr(_thread_state, "session", None)
    if session is None:
        session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=max(1, settings.http_pool_connections),
            pool_maxsize=max(1, settings.http_pool_maxsize),
            pool_block=True,
        )
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _thread_state.session = session
    return session


def get(url: str, **kwargs: Any) -> requests.Response:
    return get_session().get(url, **kwargs)
