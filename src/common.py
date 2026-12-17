"""Shared helpers for the AMSB scripts: load .env and config.yaml, and classify API errors.

Not run directly. Imported by generate_gemini.py and (later) run_models.py.
API keys are read into environment variables only; they are never printed or logged.
"""
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=ROOT / ".env"):
    """Copy KEY=VALUE lines from .env into os.environ (existing variables win). Prints nothing."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require_key(name):
    """Return the key from the environment, or stop with a message that names it (never shows it)."""
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is missing: add it to .env or the environment.")
    return value


def load_config():
    with open(ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class BillingError(Exception):
    """The provider says billing/payment is required. Never retried."""


class DailyQuotaError(Exception):
    """A per-day quota is used up. Stop and resume later."""


BILLING_PATTERNS = re.compile(r"billing (must|needs to) be enabled|enable billing|payment required|billing account", re.I)
DAILY_PATTERNS = re.compile(r"per ?day|perday|daily", re.I)


def classify_error(status, message):
    """Decide what to do with an API error.

    Returns "billing" (stop), "daily_quota" (stop, resume later), "retry" (429 / 5xx) or "fatal".
    Ordinary 429s are retried even if the text mentions plans or billing (user rule, 2026-12-17).
    """
    message = message or ""
    if status == 402 or (status != 429 and BILLING_PATTERNS.search(message)):
        return "billing"
    if status == 429:
        return "daily_quota" if DAILY_PATTERNS.search(message) else "retry"
    if status is not None and 500 <= status < 600:
        return "retry"
    return "fatal"


def retry_after_seconds(message, headers=None):
    """Read a server-suggested wait from a retry-after header or a 'retryDelay: 30s' / 'retry in 30s' text."""
    if headers:
        for k, v in headers.items():
            if k.lower() == "retry-after":
                try:
                    return float(v)
                except ValueError:
                    pass
    m = re.search(r"retry ?delay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", message or "", re.I) or \
        re.search(r"retry in (\d+(?:\.\d+)?)\s*s", message or "", re.I)
    return float(m.group(1)) if m else None
