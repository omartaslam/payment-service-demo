"""
Tests proving PAY-4821 acceptance criteria. This is what the agent's PR must pass.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from mocks.bank_systems import LedgerDB2, FraudAPI, ClearingGateway, PCIGuard
from src.payment_service import process_payment


def fresh():
    return LedgerDB2(), FraudAPI()


def test_transient_failure_is_retried_then_settles():
    ledger, fraud = fresh()
    clearing = ClearingGateway(fail_times=2)      # fails twice, ok on 3rd
    r = process_payment("PAY1", 1000, ledger, fraud, clearing)
    assert r.status == "SETTLED"
    assert r.attempts == 3                         # retried up to 3x with backoff


def test_idempotency_no_double_payment():
    """The critical one: same idem key must NEVER post to the ledger twice."""
    ledger, fraud = fresh()
    clearing = ClearingGateway(fail_times=0)
    r1 = process_payment("PAY2", 500, ledger, fraud, clearing, idem_key="FIXED-KEY")
    r2 = process_payment("PAY2", 500, ledger, fraud, clearing, idem_key="FIXED-KEY")
    assert r1.status == "SETTLED" and r2.status == "SETTLED"
    assert r1.ledger_ref == r2.ledger_ref          # same ref returned
    assert ledger.entry_count() == 1               # only ONE ledger entry, ever


def test_fraud_block_is_not_retried():
    ledger, fraud = fresh()
    clearing = ClearingGateway(fail_times=0)
    r = process_payment("PAYF", 1000, ledger, fraud, clearing)   # id ends F -> DENY
    assert r.status == "FRAUD_BLOCKED"
    assert r.attempts == 1                         # no retry on permanent failure


def test_permanent_fail_is_not_retried():
    ledger, fraud = fresh()
    clearing = ClearingGateway(fail_times=0)
    r = process_payment("PAYX", 1000, ledger, fraud, clearing)   # id ends X -> perm fail
    assert r.status == "PERMANENT_FAIL"
    assert r.attempts == 1


def test_retries_exhausted_returns_failed():
    ledger, fraud = fresh()
    clearing = ClearingGateway(fail_times=99)      # never succeeds
    r = process_payment("PAY3", 1000, ledger, fraud, clearing)
    assert r.status == "FAILED"
    assert r.attempts == 3


def test_pci_guard_blocks_card_data_in_logs():
    with pytest.raises(ValueError):
        PCIGuard.assert_clean("audit line with PAN 4111111111111111 leaked")
    PCIGuard.assert_clean("clean line, no card data")   # should not raise
