"""Read-only loading of Inspect ``.eval`` (and ``.json``) logs.

This module never writes to, moves, or mutates a source log. It uses
``inspect_ai.log.read_eval_log``, which opens logs read-only.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from zipfile import ZipFile

from inspect_ai.log import read_eval_log


class LogLoadError(Exception):
    pass


@dataclass
class Target:
    """One loaded log plus the checks' view onto it."""

    path: str
    log: Any  # inspect_ai.log.EvalLog
    samples_available: bool  # True if per-sample records were logged and read
    # Sample records in the .eval archive by member name. A name counted twice is a
    # sample stored twice; recent inspect_ai readers return only the last of them.
    stored_samples: Counter[str] = field(default_factory=Counter)

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


def _stored_samples(path: str) -> Counter[str]:
    if not path.endswith(".eval"):
        return Counter()
    with ZipFile(path) as z:
        return Counter(
            n for n in z.namelist() if n.startswith("samples/") and n.endswith(".json")
        )


def load_target(path: str, header_only: bool = False) -> Target:
    """Load a single log. Raises LogLoadError with a clean message on failure.

    A load failure is itself audit-relevant (a truncated/corrupt log), so callers
    convert it into a FAIL finding rather than a crash.
    """
    if not os.path.exists(path):
        raise LogLoadError(f"file not found: {path}")
    try:
        log = read_eval_log(path, header_only=header_only)
        stored = _stored_samples(path)
    except Exception as e:  # noqa: BLE001 - surface any decode/zip error as load failure
        # Keep the headline message clean; stash the raw cause for --json detail.
        raise LogLoadError(
            f"not a readable Inspect log (.eval/.json): {path}"
        ) from e

    samples = getattr(log, "samples", None)
    samples_available = bool(samples) and not header_only
    return Target(
        path=path, log=log, samples_available=samples_available, stored_samples=stored
    )
