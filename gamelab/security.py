"""Deny by default for target execution. Host mode is first-party local QA only."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit


class SecurityError(ValueError):
    pass


def validate_target(url: str, allowed_origins: set[str]) -> str:
    p = urlsplit(url)
    if p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password or p.fragment:
        raise SecurityError("Only explicit HTTP(S) targets without credentials or fragments are allowed")
    host = p.hostname.lower()
    # Host-mode benchmarks never contact remote sites, link-local metadata, or Tailscale services.
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host == "localhost"
    if not loopback:
        raise SecurityError("Host worker only accepts loopback first-party targets; customer execution is disabled")
    origin = f"{p.scheme}://{p.netloc}"
    if origin not in allowed_origins:
        raise SecurityError("Origin is not operator approved")
    return origin


def target_catalog(path: str | None = None) -> dict:
    path = path or os.environ.get("GAMELAB_TARGETS", "configs/targets.local.json")
    p = Path(path)
    return json.loads(p.read_text()) if p.is_file() else {"targets": []}


def resolve_target(target_id: str) -> dict:
    for target in target_catalog().get("targets", []):
        if target["id"] == target_id and target.get("trusted_first_party") is True:
            validate_target(target["url"], {target["origin"]})
            return target
    raise SecurityError("Target has not been approved as a first-party local benchmark")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    value = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return salt.hex() + ":" + value.hex()


def check_password(password: str, encoded: str) -> bool:
    try:
        salt, expected = encoded.split(":")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def safe_artifact(root: Path, relative: str) -> Path:
    raw = root / relative
    p = raw.resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_file() or any(x.is_symlink() for x in [raw, *raw.parents] if x != root):
        raise SecurityError("Invalid artifact")
    return p
