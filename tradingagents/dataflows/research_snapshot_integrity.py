"""Read-only integrity checks for the ZCode formal snapshot contract."""

# [SCORE-006] research_score_integration_e2e
import hashlib
import hmac
import json
import os
from datetime import datetime
from pathlib import Path


def _canonical(payload: dict) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def formal_timestamp(value: object) -> datetime:
    if isinstance(value, str):
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            return stamp
    raise ValueError("FORMAL_TIMESTAMP_INVALID")


def verify_formal_snapshot(data: dict, raw: bytes, path: Path) -> None:
    """Verify the body, sidecar, and approval binding using process-local trust."""
    if data.get("contract_version") != "1.0.0" or data.get("schema_version") != "1.2.0":
        raise ValueError("FORMAL_VERSION_UNSUPPORTED")
    if data.get("snapshot_status") != "PUBLISHED" or data.get("consumable") is not True:
        raise ValueError("FORMAL_NOT_CONSUMABLE")
    if data.get("signature_algorithm") != "HMAC-SHA256":
        raise ValueError("FORMAL_SIGNATURE_INVALID")

    key_id = data.get("key_id")
    if not isinstance(key_id, str) or not key_id.strip():
        raise ValueError("FORMAL_KEY_UNAVAILABLE")
    keyring = os.environ.get("ZCODE_SNAPSHOT_HMAC_KEYRING")
    if keyring:
        trusted = json.loads(keyring)
        key = trusted.get(key_id) if isinstance(trusted, dict) else None
    elif key_id == os.environ.get("ZCODE_SNAPSHOT_HMAC_KEY_ID", "local-hmac-v1"):
        key = os.environ.get("ZCODE_SNAPSHOT_HMAC_KEY")
    else:
        key = None
    if not isinstance(key, str) or len(key.encode("utf-8")) < 32:
        raise ValueError("FORMAL_KEY_UNAVAILABLE")

    sidecar_path = path.with_suffix(".json.hmac")
    if path.is_symlink() or path.parent.is_symlink() or sidecar_path.is_symlink():
        raise ValueError("FORMAL_PATH_UNSAFE")
    sidecar = json.loads(sidecar_path.read_bytes())
    unsigned = dict(data)
    signature = unsigned.pop("signature", None)
    expected = "hmac-sha256:" + hmac.new(key.encode("utf-8"), _canonical(unsigned), "sha256").hexdigest()
    if not isinstance(signature, str) or not hmac.compare_digest(expected.encode("ascii"), signature.encode("utf-8")):
        raise ValueError("FORMAL_SIGNATURE_INVALID")
    if sidecar != {
        "payload_sha256": _sha256(raw),
        "signature_algorithm": "HMAC-SHA256",
        "key_id": key_id,
        "signature": signature,
    }:
        raise ValueError("FORMAL_SIDECAR_MISMATCH")

    receipt = unsigned.get("approval_receipt")
    if not isinstance(receipt, dict) or not all(
        isinstance(receipt.get(field), str) and receipt[field].strip()
        for field in ("approval_id", "approved_by", "approved_at", "approved_snapshot_sha256")
    ):
        raise ValueError("FORMAL_APPROVAL_INVALID")
    unsigned["approval_receipt"] = dict(receipt)
    approved_hash = unsigned["approval_receipt"].pop("approved_snapshot_sha256")
    if _sha256(_canonical(unsigned)) != approved_hash:
        raise ValueError("FORMAL_APPROVAL_INVALID")


def effective_revocations(root: Path, analysis_time: datetime) -> set[str]:
    directory = root / "revocations"
    if directory.is_symlink():
        raise ValueError("FORMAL_REVOCATION_STORE_INVALID")
    try:
        paths = list(directory.iterdir())
    except FileNotFoundError:
        return set()
    revoked = set()
    targets = set()
    ids = set()
    for path in paths:
        if path.suffix != ".json":
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("FORMAL_REVOCATION_STORE_INVALID")
        record = json.loads(path.read_bytes())
        if not isinstance(record, dict) or not all(
            isinstance(record.get(field), str) and record[field].strip()
            for field in ("revoke_id", "target_snapshot_id", "target_path", "reason", "revoked_by")
        ):
            raise ValueError("FORMAL_REVOCATION_STORE_INVALID")
        target, revoke_id = record["target_snapshot_id"], record["revoke_id"]
        if target in targets or revoke_id in ids:
            raise ValueError("FORMAL_REVOCATION_STORE_INVALID")
        targets.add(target)
        ids.add(revoke_id)
        if formal_timestamp(record.get("revoked_at")) <= analysis_time:
            revoked.add(target)
    return revoked
