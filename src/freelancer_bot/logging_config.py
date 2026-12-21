import logging
import os
import sys
import threading
from logging.handlers import TimedRotatingFileHandler

FORMATTER = logging.Formatter(
    "%(asctime)s - %(name)s: %(lineno)d - %(levelname)s - %(message)s"
)
_ROOT_NAME = "freelancer_bot"
_lock = threading.Lock()


def configure_logging(log_file=None, level=None, console=True):
    root = logging.getLogger(_ROOT_NAME)
    log_file = log_file or os.environ.get("LOG_FILE") or "my_app.log"
    level = (level or os.environ.get("LOG_LEVEL") or "INFO").upper()
    with _lock:
        root.setLevel(getattr(logging, level, logging.INFO))
        root.propagate = False
        if not any(getattr(h, "_fln_file", False) for h in root.handlers):
            file_handler = TimedRotatingFileHandler(log_file, when="midnight")
            file_handler.setFormatter(FORMATTER)
            file_handler._fln_file = True
            root.addHandler(file_handler)
        if console and not any(getattr(h, "_fln_console", False) for h in root.handlers):
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(FORMATTER)
            console_handler._fln_console = True
            root.addHandler(console_handler)
    return root


def get_logger(name, to_console=False):
    configure_logging(console=to_console)
    logger = logging.getLogger(name)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True
    return logger
