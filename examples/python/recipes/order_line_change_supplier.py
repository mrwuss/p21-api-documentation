"""
Re-source a Saved Order Line to Another Supplier (Interactive API, Order window)

Cancels one line of a saved sales order and adds the same item again with a
different supplier, in one save. The order line's supplier is
TP_EXTDINFO.extd_info.supplier_id_by_item (oe_line.supplier_id); the items
grid has no supplier column.

Key rules (verified on a test tenant, 26.1.6004.0, December 2026):
    - supplier_id_by_item is disabled on a backorder (disposition B) line,
      new or saved: "Column is disabled: supplier_id_by_item". On a special
      order (S) or direct ship (D) line the change is accepted and saves.
    - extd_info.canceled_qty is disabled on an open line. disposition = C on
      the items grid cancels the line: after the save oe_line.disposition is
      C, qty_canceled equals qty_ordered and complete is Y.
    - The replacement line is added with POST v2/row. Its disposition goes on
      before the supplier. GET v2/data does not list the new grid row before
      the save, so the script checks the Extended Info form instead.
    - A new line starts with the item's primary supplier at its source
      location.
    - A replacement line with no po_cost raises "The order line does not have
      a PO Cost specified. Proceed with accepting the order line item?" at
      the save; the script answers Yes (cb_1). Pass --po-cost to set one.

The replacement line copies the item, quantity and unit price of the
cancelled line; every other field takes P21's default for a new line.

Mirrors: docs/recipes/order-line-change-supplier.md

Usage:
    python examples/python/recipes/order_line_change_supplier.py                    # dry run
    python examples/python/recipes/order_line_change_supplier.py --execute \\
        --order-no 1001234 --line-no 1 --supplier-id 10051 --po-cost 8
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
from common.auth import get_token, get_auth_headers, get_ui_server_url
from common.config import load_config
from common.interactive_session import BLOCKED, InteractiveSession, popup_ids

import warnings

warnings.filterwarnings("ignore")

LINE_COLUMNS = (
    "order_no,line_no,inv_mast_uid,disposition,supplier_id,qty_ordered,qty_canceled,"
    "qty_allocated,qty_on_pick_tickets,qty_invoiced,complete"
)


def odata(
    http: httpx.Client, base_url: str, table: str, flt: str, select: str = ""
) -> list[dict]:
    """Return the rows of an OData table query."""
    params = {"$filter": flt}
    if select:
        params["$select"] = select
    r = http.get(f"{base_url}/odataservice/odata/table/{table}", params=params)
    r.raise_for_status()
    return r.json()["value"]


def read_lines(
    http: httpx.Client, base_url: str, order_no: str, label: str
) -> dict[int, dict]:
    """Print the order's live lines; return them by line number."""
    print(f"\n{label}:")
    found = odata(
        http,
        base_url,
        "oe_line",
        f"order_no eq '{order_no}' and delete_flag eq 'N'",
        LINE_COLUMNS,
    )
    lines = {int(float(line["line_no"])): line for line in found}
    for number in sorted(lines):
        line = lines[number]
        print(
            f"  oe_line {number}: disposition={line['disposition']} supplier_id={line['supplier_id']} "
            f"qty_ordered={line['qty_ordered']} qty_canceled={line['qty_canceled']} complete={line['complete']}"
        )
    return lines


def whole(value: object) -> str:
    """A grid number as the string a change accepts: whole numbers without decimals."""
    number = float(str(value or 0))
    return str(int(number)) if number == int(number) else repr(number)


def answer(s: InteractiveSession, result: dict) -> dict:
    """Answer the prompts a change or save opened: a w_message gets Yes (cb_1).

    Raises:
        RuntimeError: When any other response window opens.
    """
    while result.get("Status") == BLOCKED:
        popup = popup_ids(result)[0]
        tools = s.tools(popup)
        if s.window_name(popup) != "w_message" or "cb_1" not in tools:
            raise RuntimeError(f"Unexpected response window: {tools}")
        print("  prompt answered Yes (cb_1)")
        result = s.run_tool(popup, "cb_1")
    return result


def main() -> None:
    """Entry point: dry run prints the plan; --execute cancels, re-adds and verifies."""
    p = argparse.ArgumentParser(
        description="Cancel a saved order line and add it again with another supplier (Interactive API)"
    )
    p.add_argument(
        "--execute", action="store_true", help="Run the session (default: dry run)"
    )
    p.add_argument("--order-no", default="1001234", help="The saved order")
    p.add_argument(
        "--line-no", default="1", help="The line to cancel (the window's line number)"
    )
    p.add_argument(
        "--supplier-id", default="10051", help="The replacement line's supplier"
    )
    p.add_argument(
        "--direct-ship",
        action="store_true",
        help="Add the replacement as direct ship (D) instead of special order (S)",
    )
    p.add_argument(
        "--po-cost", default="", help="The replacement line's PO cost, e.g. 8"
    )
    args = p.parse_args()
    disposition = "D" if args.direct_ship else "S"
    if not (
        args.order_no.isdigit()
        and args.line_no.isdigit()
        and args.supplier_id.isdigit()
    ):
        raise SystemExit("The order number, line number and supplier ID must be digits")

    print("Order line: change the supplier by cancel and re-add (Interactive API)")
    print("=" * 60)
    if not args.execute:
        print(f"""
DRY RUN - planned calls (nothing sent):
  OData: oe_line for order {args.order_no}; the line must be open, unallocated and unlinked
  POST sessions/ {{"ResponseWindowHandlingEnabled": true}}
  POST v2/window {{"ServiceName": "Order"}}
  PUT  v2/change TABPAGE_1/order: quote=OFF, then order_no={args.order_no}
  PUT  v2/tab    TP_ITEMS
  PUT  v2/row    items: the row whose user_line_no is {args.line_no}
  PUT  v2/change TP_ITEMS/items: disposition=C
  POST v2/row    items (new line)
  PUT  v2/change TP_ITEMS/items: oe_order_item_id, unit_quantity, unit_price (copied), disposition={disposition}{", po_cost=" + args.po_cost if args.po_cost else ""}
  PUT  v2/tab    TP_EXTDINFO
  PUT  v2/change TP_EXTDINFO/extd_info: supplier_id_by_item={args.supplier_id}
  PUT  v2/tab    TP_ITEMS
  PUT  v2/data   save
  OData: both lines read back
Re-run with --execute to save the change.""")
        return

    config = load_config()
    token = get_token(config)["AccessToken"]
    headers = get_auth_headers(token)
    ui_server = get_ui_server_url(config.base_url, token, config.verify_ssl)
    line_no = int(args.line_no)

    with httpx.Client(
        headers=headers, verify=config.verify_ssl, follow_redirects=True, timeout=60
    ) as http:
        before = read_lines(http, config.base_url, args.order_no, "Before")
        old = before.get(line_no)
        if old is None:
            raise SystemExit(f"Line {line_no} is not on order {args.order_no}")
        if old["complete"] == "Y" or float(old["qty_canceled"] or 0) > 0:
            raise SystemExit("The line is already complete or cancelled")
        if float(old["qty_allocated"] or 0) > 0:
            raise SystemExit(
                "The line holds allocated stock, which disables disposition -- release the allocation first"
            )
        if (
            float(old["qty_on_pick_tickets"] or 0) > 0
            or float(old["qty_invoiced"] or 0) > 0
        ):
            raise SystemExit("The line is on a pick ticket or an invoice")
        if odata(
            http,
            config.base_url,
            "oe_line_po",
            f"order_number eq '{args.order_no}' and line_number eq {line_no} and delete_flag eq 'N'",
        ):
            raise SystemExit(
                "The line is linked to a PO or a transfer -- cancelling a linked line is not covered here"
            )

        s = InteractiveSession(ui_server, headers, config.verify_ssl)
        s.start(response_windows=True)
        window = s.open_window("Order")
        try:
            s.change(window, "TABPAGE_1", "order", "quote", "OFF")
            s.change(window, "TABPAGE_1", "order", "order_no", args.order_no)
            s.select_tab(window, "TP_ITEMS")
            # The grid has no line_no column; the window's line number is user_line_no.
            grid = s.rows(window, "items")
            found = [
                i
                for i, r in enumerate(grid)
                if int(float(r.get("user_line_no") or 0)) == line_no
            ]
            if not found:
                raise SystemExit(f"Line {line_no} is not in the items grid")
            item_id = str(grid[found[0]]["oe_order_item_id"]).strip()
            # The checks above read oe_line by line_no; make sure this grid row is that line.
            checked = odata(
                http,
                config.base_url,
                "inv_mast",
                f"inv_mast_uid eq {int(float(old['inv_mast_uid']))}",
                "item_id",
            )
            if not checked or str(checked[0]["item_id"]).strip() != item_id:
                raise SystemExit(
                    f"Grid line {line_no} holds {item_id}, which is not the item on oe_line {line_no}"
                )
            s.select_row(window, "items", found[0] + 1)
            quantity = whole(grid[found[0]]["unit_quantity"])
            price = whole(grid[found[0]]["unit_price"])

            # 1. Cancel the line: disposition C on the grid (extd_info.canceled_qty is disabled).
            answer(s, s.change(window, "TP_ITEMS", "items", "disposition", "C"))
            if s.rows(window, "items")[found[0]].get("disposition") != "C":
                raise SystemExit("P21 did not take disposition C")
            print(f"\n  line {line_no} ({item_id}) set to disposition C")

            # 2. Add the replacement line. The disposition goes on before the supplier:
            #    supplier_id_by_item is disabled while the line is a backorder (B).
            answer(s, s.add_row(window, "items"))
            for field, value in (
                ("oe_order_item_id", item_id),
                ("unit_quantity", quantity),
                ("unit_price", price),
                ("disposition", disposition),
            ):
                answer(s, s.change(window, "TP_ITEMS", "items", field, value))
            if args.po_cost:
                answer(
                    s, s.change(window, "TP_ITEMS", "items", "po_cost", args.po_cost)
                )

            # 3. The supplier is on Extended Info, which shows the grid's active row.
            s.select_tab(window, "TP_EXTDINFO")
            form = s.active_row(window, "extd_info")
            if (
                str(form.get("oe_order_item_id")).strip() != item_id
                or form.get("disposition") != disposition
            ):
                raise SystemExit("Extended Info is not on the new line")
            print(
                f"  new line: P21 filled supplier {form.get('supplier_id_by_item')} "
                f"({form.get('supplier_name')})"
            )
            answer(
                s,
                s.change(
                    window,
                    "TP_EXTDINFO",
                    "extd_info",
                    "supplier_id_by_item",
                    args.supplier_id,
                ),
            )
            form = s.active_row(window, "extd_info")
            if whole(form.get("supplier_id_by_item")) != args.supplier_id:
                raise SystemExit(f"P21 kept supplier {form.get('supplier_id_by_item')}")
            print(
                f"  new line: supplier now {form.get('supplier_id_by_item')} "
                f"({form.get('supplier_name')}), disposition {form.get('disposition')}"
            )
            s.select_tab(window, "TP_ITEMS")
            answer(s, s.save(window))
            print("  saved")
        finally:
            s.close_window(window)
            s.end()

        after = read_lines(http, config.base_url, args.order_no, "After")
        cancelled = after[line_no]
        added = [after[n] for n in sorted(after) if n not in before]
        if (
            cancelled["disposition"] != "C"
            or cancelled["complete"] != "Y"
            or float(cancelled["qty_canceled"]) != float(cancelled["qty_ordered"])
        ):
            raise SystemExit("The line was not cancelled")
        if (
            len(added) != 1
            or added[0]["disposition"] != disposition
            or whole(added[0]["supplier_id"]) != args.supplier_id
        ):
            raise SystemExit("The replacement line did not land as asked")
        print(
            f"\nOK: line {line_no} cancelled; line {int(float(added[0]['line_no']))} added, "
            f"disposition {disposition}, supplier {args.supplier_id}"
        )


if __name__ == "__main__":
    main()
