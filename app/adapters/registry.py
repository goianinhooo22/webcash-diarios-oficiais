from __future__ import annotations

from typing import Type

from app.adapters.base import BaseDiarioAdapter
from app.adapters.palmas.diario import PalmasAdapter
from app.core.config import settings


SOURCE_ADAPTERS: dict[str, Type[BaseDiarioAdapter]] = {
    "PALMAS_PREF": PalmasAdapter,
}


def get_enabled_adapter_codes() -> list[str]:
    return [code for code in settings.enabled_source_codes if code in SOURCE_ADAPTERS]


def get_adapter(source_code: str) -> BaseDiarioAdapter:
    try:
        adapter_class = SOURCE_ADAPTERS[source_code]
    except KeyError as exc:
        raise ValueError(f"Source adapter not registered: {source_code}") from exc
    return adapter_class()


def get_adapters() -> list[BaseDiarioAdapter]:
    return [SOURCE_ADAPTERS[code]() for code in get_enabled_adapter_codes()]


def list_sources() -> list[dict[str, object]]:
    return [adapter.get_source_info() for adapter in get_adapters()]
