"""Adapters de coleta de diários com resolução tardia do registro."""


def get_adapter(source_code: str):
    from app.adapters.registry import get_adapter as resolve

    return resolve(source_code)


def get_adapters():
    from app.adapters.registry import get_adapters as resolve

    return resolve()


def list_sources():
    from app.adapters.registry import list_sources as resolve

    return resolve()


__all__ = ["get_adapter", "get_adapters", "list_sources"]
