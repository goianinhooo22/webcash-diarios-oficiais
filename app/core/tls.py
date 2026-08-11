from __future__ import annotations

import logging

import truststore

logger = logging.getLogger(__name__)

_configured = False


def configure_system_trust_store() -> None:
    """Make stdlib/Requests TLS validation use the operating-system trust store.

    This keeps certificate verification enabled while allowing Windows to use
    its native certificate store and intermediate-certificate handling.
    """
    global _configured
    if _configured:
        return

    truststore.inject_into_ssl()
    _configured = True
    logger.info("TLS configured to use the operating-system trust store")
