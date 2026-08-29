"""Quick visual demo: retry recovery + the no-double-payment guarantee."""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
from mocks.bank_systems import LedgerDB2, FraudAPI, ClearingGateway
from src.payment_service import process_payment

print("\n1) Transient failures then success (retry works):")
ledger, fraud = LedgerDB2(), FraudAPI()
clearing = ClearingGateway(fail_times=2)
r = process_payment("PAY-1001", 2500, ledger, fraud, clearing)
print(f"   -> {r.status} after {r.attempts} attempts, ledger {r.ledger_ref}")

print("\n2) Same payment submitted twice (idempotency — no double charge):")
ledger, fraud = LedgerDB2(), FraudAPI()
clearing = ClearingGateway(fail_times=0)
a = process_payment("PAY-1002", 500, ledger, fraud, clearing, idem_key="K-42")
b = process_payment("PAY-1002", 500, ledger, fraud, clearing, idem_key="K-42")
print(f"   -> attempt A: {a.ledger_ref}")
print(f"   -> attempt B: {b.ledger_ref}")
print(f"   -> ledger entries total: {ledger.entry_count()}  (must be 1)")

print("\n3) Fraud-blocked payment (never retried):")
ledger, fraud = LedgerDB2(), FraudAPI()
r = process_payment("PAY-100F", 9000, ledger, fraud, ClearingGateway())
print(f"   -> {r.status} after {r.attempts} attempt\n")
