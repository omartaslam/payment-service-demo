"""
Mock retail-banking systems — stand-ins for the real dependencies an agent
would meet inside a bank. These fake the CONSTRAINTS (not the real tech) so the
demo proves the architecture without any real bank access.

  - LedgerDB2      : the mainframe core ledger (no direct access; brokered)
  - FraudAPI       : OAuth-gated internal decision API
  - ClearingGateway: the downstream payment rail (transient failures happen here)
  - SecretsVault   : where credentials live (never hard-coded)
  - PCIGuard       : blocks card data (PAN) from ever entering logs
"""
from __future__ import annotations
import re, time, random, hashlib
from dataclasses import dataclass, field


class SecretsVault:
    """Secrets come from the vault, never hard-coded. Scoped + time-bound."""
    _store = {"clearing_api_token": "vault:clearing:xyz", "fraud_api_token": "vault:fraud:abc"}
    @classmethod
    def get(cls, key: str) -> str:
        if key not in cls._store:
            raise KeyError(f"secret '{key}' not granted to this pipeline")
        return cls._store[key]


class PCIGuard:
    """Refuses any string containing a PAN-like sequence (13-19 digits)."""
    PAN = re.compile(r"\b\d{13,19}\b")
    @classmethod
    def assert_clean(cls, text: str) -> None:
        if cls.PAN.search(text or ""):
            raise ValueError("PCI violation: card data must never enter logs/state")


class LedgerDB2:
    """Mainframe core ledger. No direct access — reached only via post_entry(),
    which simulates the brokered integration layer."""
    def __init__(self): self._entries = {}
    def post_entry(self, payment_id: str, amount_pennies: int, idem_key: str) -> str:
        # idempotent: same idem_key never posts twice
        if idem_key in self._entries:
            return self._entries[idem_key]  # already posted — return existing ref
        ref = "LEDG-" + hashlib.sha1(idem_key.encode()).hexdigest()[:10].upper()
        self._entries[idem_key] = ref
        return ref
    def entry_count(self) -> int: return len(self._entries)


class FraudAPI:
    """OAuth-gated. Requires a valid token from the vault. Returns allow/deny."""
    def decision(self, token: str, payment_id: str) -> str:
        if not token or not token.startswith("vault:fraud:"):
            raise PermissionError("fraud API: invalid OAuth token")
        # deterministic demo rule: ids ending 'F' are fraud-blocked
        return "DENY" if payment_id.endswith("F") else "ALLOW"


@dataclass
class ClearingGateway:
    """Downstream rail. Injects transient failures (timeouts/5xx) so retry logic
    has something real to handle. Permanent failures are distinct."""
    fail_times: int = 0                    # how many transient failures before success
    _calls: dict = field(default_factory=dict)
    def submit(self, token: str, payment_id: str, idem_key: str) -> dict:
        if not token or not token.startswith("vault:clearing:"):
            raise PermissionError("clearing: invalid OAuth token")
        n = self._calls.get(idem_key, 0) + 1
        self._calls[idem_key] = n
        if payment_id.endswith("X"):
            return {"status": "PERMANENT_FAIL", "reason": "invalid account"}
        if n <= self.fail_times:
            return {"status": "TRANSIENT_FAIL", "reason": "gateway timeout"}
        return {"status": "OK", "ref": "CLR-" + idem_key[:8]}
