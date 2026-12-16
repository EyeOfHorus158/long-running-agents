"""Process-wide logging: one format, the request id on every line when there is one."""

import logging
from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def setup_logging(level: str) -> None:
    """Configure the root logger once, at import of `src.main`.

    Args:
        level: a standard level name such as "INFO" or "DEBUG".
    """
    ...


def get_logger(name: str) -> logging.Logger:
    """Return a module logger under the configured root.

    Args:
        name: usually the caller's `__name__`.

    Returns:
        logging.Logger: the named logger.
    """
    ...
