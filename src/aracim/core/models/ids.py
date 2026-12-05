"""Kimlik ve zaman yardımcıları (spec 7.4)."""

from __future__ import annotations

import os
import time
import uuid
from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def uuid7() -> uuid.UUID:
    """RFC 9562 UUIDv7: 48 bit milisaniye zaman damgası + rastgele bitler.

    Zamana göre sıralanabilir; Python 3.14'teki ``uuid.uuid7`` ile uyumlu biçim.
    """
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    rand_a = (rand >> 62) & 0xFFF
    rand_b = rand & ((1 << 62) - 1)
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76  # sürüm
    value |= rand_a << 64
    value |= 0b10 << 62  # varyant
    value |= rand_b
    return uuid.UUID(int=value)


def new_id() -> str:
    return str(uuid7())
