import logging
from typing import Any


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_event(event_type: str, **kwargs: Any) -> None:
    logger = get_logger("event")
    logger.info("%s %s", event_type, kwargs)
