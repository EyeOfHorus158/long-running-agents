"""Process-wide logging: one format, the request id on every line when there is one."""

import logging
from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s [%(request_id)s] %(message)s"


class _RequestIdFilter(logging.Filter):
    """Copy the current request id onto each record, or "-" outside a request."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


def setup_logging(level: str) -> None:
    """Configure the root logger once, at import of `src.main`.

    Repeated calls replace the handler instead of adding a second one.

    Args:
        level: a standard level name such as "INFO" or "DEBUG".
    """
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(_RequestIdFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())


def get_logger(name: str) -> logging.Logger:
    """Return a module logger under the configured root.

    Args:
        name: usually the caller's `__name__`.

    Returns:
        logging.Logger: the named logger.
    """
    return logging.getLogger(name)
