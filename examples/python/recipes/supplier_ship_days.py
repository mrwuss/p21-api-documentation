"""Update Ship Days on one existing supplier in a test tenant."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import tapi


def build_payload(supplier_id: int, days: int) -> dict:
    """Key the supplier on the first tab and set the purchasing field."""
    def form(name: str, field: str, value: int, keys: list[str]) -> dict:
        return {
            "Name": name,
            "Type": "Form",
            "Keys": keys,
            "Rows": [{"Edits": [tapi.edit(field, str(value))], "RelativeDateEdits": []}],
        }

    return {
        "Name": "Supplier",
        "UseCodeValues": False,
        "IgnoreDisabled": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                form("TABPAGE_1.tp_1_dw_1", "supplier_id", supplier_id, ["supplier_id"]),
                form("TABPAGE_2.purchase", "ship_days", days, []),
            ],
        }],
    }


def read_supplier(session: tapi.Session, supplier_id: int) -> dict:
    """Require a unique active supplier. Never use this upsert to create one."""
    rows = tapi.odata(session, "supplier", f"supplier_id eq {supplier_id}",
                      "supplier_id,ship_days,transit_days,delete_flag,date_last_modified")
    if len(rows) != 1 or rows[0]["delete_flag"] != "N":
        raise RuntimeError("Expected one active supplier")
    return rows[0]


def apply(session: tapi.Session, supplier_id: int, days: int, expected: int | None) -> None:
    """Check the expected value, submit once and independently read back."""
    before = read_supplier(session, supplier_id)
    if before["ship_days"] != expected:
        raise RuntimeError("Ship Days has changed. Review the current record.")
    if expected == days:
        print("No change needed")
        return
    result = tapi.post_transaction(session, build_payload(supplier_id, days))
    after = read_supplier(session, supplier_id)
    if (not tapi.succeeded(result) or after["ship_days"] != days
            or after["transit_days"] != before["transit_days"]):
        raise RuntimeError("Verification failed. Inspect the supplier before retrying.")
    print(f"Verified Ship Days: {before['ship_days']} -> {after['ship_days']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplier-id", required=True, type=int)
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument("--expect", type=int, help="Omit to require a blank Ship Days field")
    parser.add_argument("--execute", action="store_true", help="Send to your configured test tenant")
    args = parser.parse_args()
    if args.supplier_id <= 0 or args.days < 0:
        parser.error("Supply a positive supplier ID and nonnegative days")
    if not args.execute:
        print(json.dumps(build_payload(args.supplier_id, args.days), indent=2))
        return
    apply(tapi.connect(), args.supplier_id, args.days, args.expect)


if __name__ == "__main__":
    main()
