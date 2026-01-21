# backend/app/core/logging.py

import logging
import sys


def setup_logging() -> None:
    """Configure root logger for the backend service."""
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return  # already configured

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        "%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)

    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(handler)
