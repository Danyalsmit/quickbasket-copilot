"""Try the QuickBasket store tools and privacy masking with sample calls."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from copilot.safety import mask_pii
from copilot.store import Store


def main() -> None:
    """Print the requested sample call results for today 2026-12-21."""
    store = Store(data_dir=str(ROOT / "data"), today="2026-12-21")
    calls = [
        ('get_order("qb1001")', store.get_order("qb1001")),
        ('get_order("QB-1018")', store.get_order("QB-1018")),
        (
            'check_refund("QB-1003", "E-401", "damaged")',
            store.check_refund("QB-1003", "E-401", "damaged"),
        ),
        (
            'check_refund("QB-1004", "H-301", "damaged")',
            store.check_refund("QB-1004", "H-301", "damaged"),
        ),
        (
            'check_refund("QB-1002", "F-104", "damaged")',
            store.check_refund("QB-1002", "F-104", "damaged"),
        ),
        ('mask_pii("Call 0300-1234567")', mask_pii("Call 0300-1234567")),
    ]
    for label, result in calls:
        print(f"{label} -> {result!r}")


if __name__ == "__main__":
    main()
