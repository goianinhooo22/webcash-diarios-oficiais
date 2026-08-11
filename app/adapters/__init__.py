"""Adapters de coleta de diários."""

from app.adapters.registry import get_adapter, get_adapters, list_sources

__all__ = ["get_adapter", "get_adapters", "list_sources"]
