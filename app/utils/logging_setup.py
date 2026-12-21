"""Privacy-conscious logging.

Policy: log counts, IDs and error *types* — never usernames, bios, URLs of profiles or file
contents. A redaction filter additionally masks anything that looks like an @handle or an
instagram.com profile URL in case a message slips through.
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_PATTERNS = (
    re.compile(r"https?://(www\.)?instagram\.com/[^\s'\"]+", re.I),
    re.compile(r"(?<![\w.])@[A-Za-z0-9._]{1,30}"),
)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat in _PATTERNS:
            msg = pat.sub("[redacted]", msg)
        record.msg, record.args = msg, None
        return True


def configure_logging(log_dir: Path, level: int = logging.INFO) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level)
    for h in list(root.handlers):
        if getattr(h, "_instaclean", False):
            root.removeHandler(h)
    handler = RotatingFileHandler(
        log_dir / "instaclean.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    handler._instaclean = True  # type: ignore[attr-defined]
    root.addHandler(handler)
