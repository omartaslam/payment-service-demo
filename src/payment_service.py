"""
payment-service — the code under the PAY-4821 ticket.

PAY-4821: Add retry logic to failed outbound payment instructions.
  - transient failures (timeout/5xx) retried up to 3x with exponential backoff
  - idempotent: a payment can NEVER execute twice (idem key end-to-end)
  - permanent failures (validation, fraud block) are NOT retried
  - every attempt audit-logged with correlation id; NO card data in logs (PCI)
"""
from __future__ import annotations
import time, uuid, logging
from dataclasses import dataclass
from mocks.bank_systems import SecretsVault, PCIGuard, LedgerDB2, FraudAPI, ClearingGateway

log = logging.getLogger("payment-service")

MAX_RETRIES = 3
BASE_BACKOFF = 0.05  # seconds (small for tests)


@dataclass
class PaymentResult:
    payment_id: str
    status: str            # SETTLED | FRAUD_BLOCKED | PERMANENT_FAIL | FAILED
    ledger_ref: str | None
    attempts: int
    correlation_id: str


def _audit(correlation_id: str, payment_id: str, msg: str) -> None:
    line = f"[{correlation_id}] payment={payment_id} {msg}"
    PCIGuard.assert_clean(line)          # PCI gate: refuses PAN in logs
    log.info(line)


def process_payment(payment_id: str, amount_pennies: int,
                    ledger: LedgerDB2, fraud: FraudAPI, clearing: ClearingGateway,
                    idem_key: str | None = None) -> PaymentResult:
    """Process one outbound payment with retry + idempotency."""
    correlation_id = str(uuid.uuid4())[:8]
    idem_key = idem_key or f"{payment_id}-{uuid.uuid4().hex[:8]}"

    # secrets come from the vault, never hard-coded
    clearing_token = SecretsVault.get("clearing_api_token")
    fraud_token = SecretsVault.get("fraud_api_token")

    # 1) fraud check first — a DENY is a PERMANENT failure, never retried
    if fraud.decision(fraud_token, payment_id) == "DENY":
        _audit(correlation_id, payment_id, "fraud=DENY -> blocked (no retry)")
        return PaymentResult(payment_id, "FRAUD_BLOCKED", None, 1, correlation_id)

    # 2) submit to clearing, with retry on TRANSIENT failures only
    attempts = 0
    for attempt in range(1, MAX_RETRIES + 1):
        attempts = attempt
        resp = clearing.submit(clearing_token, payment_id, idem_key)
        status = resp["status"]

        if status == "OK":
            # idempotent ledger post — same idem_key can never post twice
            ref = ledger.post_entry(payment_id, amount_pennies, idem_key)
            _audit(correlation_id, payment_id, f"cleared on attempt {attempt} -> {ref}")
            return PaymentResult(payment_id, "SETTLED", ref, attempts, correlation_id)

        if status == "PERMANENT_FAIL":
            _audit(correlation_id, payment_id, f"permanent fail: {resp['reason']} (no retry)")
            return PaymentResult(payment_id, "PERMANENT_FAIL", None, attempts, correlation_id)

        # transient — back off and retry
        _audit(correlation_id, payment_id, f"transient fail attempt {attempt}: {resp['reason']}")
        if attempt < MAX_RETRIES:
            time.sleep(BASE_BACKOFF * (2 ** (attempt - 1)))

    _audit(correlation_id, payment_id, f"exhausted {MAX_RETRIES} retries -> failed")
    return PaymentResult(payment_id, "FAILED", None, attempts, correlation_id)
