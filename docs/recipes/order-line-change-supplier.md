# Change a Saved Order Line's Supplier (Cancel and Re-Add)

Re-source one line of a saved sales order to another supplier: cancel the line (`disposition = C`) and add the same item again as a special order (`S`) or direct ship (`D`) line with the supplier you want, in one save.

**API:** Interactive (`Order` window) + OData read-back · **Service:** `Order` · **Deep dive:** [04 § Order line supplier and cancelling a line](../04-Interactive-API.md#order-line-supplier-and-cancelling-a-line) · **Full schema:** [Order.json](../../definitions/Order.json)

## Prerequisites

- P21 credentials — the complete example below authenticates itself; nothing to install but `httpx` (Python) or a bare `net8.0`-or-later console project (C#).
- A saved order whose line is open: nothing allocated, not on a pick ticket, not invoiced, and not linked to a PO or a transfer. The example checks each of these and stops; those states were not tested.
- The new supplier's ID. In the verified runs it was already one of the item's suppliers at the line's source location.

## The rule: the supplier is locked on a backorder line

The order line's supplier is `supplier_id_by_item` on the Extended Info form (`TP_EXTDINFO` / `extd_info`), stored as `oe_line.supplier_id`. The `items` grid has no supplier column.

| Line state | Change | Result |
|---|---|---|
| `disposition = B` (backorder), new or saved | `supplier_id_by_item` | `Column is disabled: supplier_id_by_item` |
| `disposition = S` or `D`, new or saved | `supplier_id_by_item` | accepted, saved to `oe_line.supplier_id` |
| Open line | `extd_info.canceled_qty` | `Column is disabled: canceled_qty` |
| Open line | `disposition = C` on the `items` grid | the line is cancelled: `qty_canceled` = `qty_ordered`, `complete = 'Y'` |

So there are two ways to change a line's supplier. On a line you can keep, set `disposition` to `S` or `D` and then set `supplier_id_by_item`. To leave the old line on the order as cancelled and start a clean one, cancel and re-add; that is what the example does.

- **Set the disposition before the supplier.** In the verified runs a new line, with no stock to allocate, started as `B` with the item's primary supplier at its source location, and `supplier_id_by_item` stayed disabled until the line was `S` or `D`.
- **Set `po_cost` to save without a prompt.** In the verified runs a new line with no PO cost raised *"The order line does not have a PO Cost specified. Proceed with accepting the order line item?"* at the save, and a new line with `po_cost` `8` did not. The example answers the prompt Yes (`cb_1`).

## Call sequence

The step table is in [04 § Order line supplier and cancelling a line](../04-Interactive-API.md#order-line-supplier-and-cancelling-a-line). In short: open the `Order` window, set `quote` = `OFF`, load the order, select the line in the `items` grid by `user_line_no` (the grid has no `line_no` column) and change `disposition` to `C`. Then `POST /v2/row` on `items`, enter `oe_order_item_id`, `unit_quantity`, `unit_price` and `disposition` on the new row, switch to `TP_EXTDINFO`, set `supplier_id_by_item`, and save.

## Complete example

Cancel one line and re-add it with another supplier. The order, line number and supplier ID are arguments (`python order_line_change_supplier.py 1001234 1 10051 --execute --po-cost 8`); `--direct-ship` adds the replacement as `D` instead of `S`. Without `--execute` the program makes the changes in the window and stops without saving. The replacement line copies the item, quantity and unit price of the cancelled line; every other field takes P21's default for a new line. After a save it reads the order's lines back from OData.

<!-- tabs -->
```python
"""Re-source a SAVED sales-order line to another supplier: cancel it and add a replacement line.

The order line's supplier is TP_EXTDINFO.extd_info.supplier_id_by_item, and P21 disables it on
a backorder (disposition B) line. This program cancels the line (disposition C on the `items`
grid) and adds the same item again as a special order (S) or direct ship (D) line, where the
supplier can be set -- both in one save.

    python order_line_change_supplier.py [ORDER_NO LINE_NO SUPPLIER_ID] [--execute] [--direct-ship] [--po-cost 8]

Without --execute it makes the changes in the window and stops (dry run). The replacement line
copies the item, quantity and unit price of the cancelled line; every other field takes P21's
default for a new line.
"""
import re
import sys

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
ORDER_NO = "1001234"                      # the saved order
LINE_NO = "1"                             # the line to cancel (the window's line number)
SUPPLIER_ID = "10051"                     # the replacement line's supplier (one of the item's suppliers)
EXECUTE = False                           # True saves; False is a dry run
DIRECT_SHIP = False                       # True adds the replacement as direct ship (D), not special order (S)
PO_COST = ""                              # e.g. "8" -- the replacement line's PO cost
# ---------------------------------------------------------------------------

BLOCKED = 3  # ResultStatus: a prompt is waiting for an answer
LINE_COLUMNS = ("order_no,line_no,inv_mast_uid,disposition,supplier_id,qty_ordered,qty_canceled,qty_allocated,"
                "qty_on_pick_tickets,qty_invoiced,complete")


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint -- credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):  # some middleware answers in XML
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",  # trailing slash avoids a 307
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in router response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


class Session:
    """The few Interactive v2 calls this task needs."""

    def __init__(self, client: httpx.Client, ui_server: str) -> None:
        self.http = client
        self.base = f"{ui_server}/api/ui/interactive"

    def call(self, method: str, path: str, what: str, **kwargs) -> dict | list:
        """One call; refuses HTTP errors and Status 2 (failure). Status 3 is returned."""
        r = self.http.request(method, f"{self.base}{path}", **kwargs)
        if r.status_code >= 400:  # "Column is disabled: ..." arrives here as HTTP 400
            raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
        body = r.json() if r.content else {}
        if isinstance(body, dict) and body.get("Status") == 2:
            raise RuntimeError(f"{what}: refused: {body.get('Messages')}")
        return body

    def change(self, window: str, tab: str, dw: str, field: str, value: str) -> dict:
        """Change one field on the active row of a datawindow."""
        return self.call("PUT", "/v2/change", f"change {field}", json={
            "WindowId": window,
            "List": [{"TabName": tab, "DatawindowName": dw, "FieldName": field, "Value": value}]})

    def tab(self, window: str, page: str) -> dict:
        return self.call("PUT", "/v2/tab", f"tab {page}", json={"WindowId": window, "PageName": page})

    def row(self, window: str, dw: str, number: int) -> dict:
        """Make a row (1-based) the active row; changes land on it."""
        return self.call("PUT", "/v2/row", f"row {number}",
                         json={"WindowId": window, "DatawindowName": dw, "Row": number})

    def add_row(self, window: str, dw: str) -> dict:
        """Append a row to a grid and make it the active row."""
        return self.call("POST", "/v2/row", "add row", json={"WindowId": window, "DatawindowName": dw})

    def datawindows(self, window: str) -> list[dict]:
        return self.call("GET", "/v2/data", "data", params={"id": window})  # type: ignore[return-value]

    def rows(self, window: str, dw: str) -> list[dict]:
        """All rows of one datawindow as column -> value dicts."""
        for found in self.datawindows(window):
            if found.get("Name") == dw:
                return [dict(zip(found["Columns"], row)) for row in found.get("Data") or []]
        return []

    def tools(self, window: str) -> list[str]:
        found = self.call("GET", "/v2/tools", "tools", params={"windowId": window})
        return [t.get("ToolName") for t in found]  # type: ignore[union-attr]

    def press(self, window: str, tool: str) -> dict:
        return self.call("POST", "/v2/tools", f"tool {tool}", json={"WindowId": window, "ToolName": tool})

    def window_class(self, window: str) -> str:
        found = self.call("GET", "/v2/window", "window", params={"id": window})
        return ((found or {}).get("Definition") or {}).get("Name") or ""  # type: ignore[union-attr]

    def popups(self, result: dict) -> list[str]:
        """Window ids of the response windows the last call opened (windowopened events)."""
        return [kv["Value"] for event in result.get("Events") or []
                if event.get("Name") == "windowopened"
                for kv in event.get("Data") or [] if kv.get("Key") == "windowid"]


def answer(session: Session, result: dict) -> dict:
    """Answer the prompts a change or save opened.

    A w_message, such as "The order line does not have a PO Cost specified. Proceed with
    accepting the order line item?", is answered Yes (cb_1). Any other window stops the run.
    """
    while result.get("Status") == BLOCKED:
        popup = session.popups(result)[0]
        tools = session.tools(popup)  # includes the parent's ribbon -- look for names
        if session.window_class(popup) == "w_message" and "cb_1" in tools:
            print("  prompt answered Yes (cb_1)")
            result = session.press(popup, "cb_1")
        else:
            raise RuntimeError(f"Unexpected response window: {tools}")
    return result


def whole(value: object) -> str:
    """A grid number as the string a change accepts: whole numbers without decimals."""
    number = float(str(value or 0))
    return str(int(number)) if number == int(number) else repr(number)


def odata(client: httpx.Client, table: str, where: str, select: str = "") -> list[dict]:
    """One OData table read."""
    params = {"$filter": where}
    if select:
        params["$select"] = select
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}", params=params)
    r.raise_for_status()
    return r.json()["value"]


def read_lines(client: httpx.Client, order_no: str) -> dict[int, dict]:
    """Print the order's live lines; return them by line number."""
    found = odata(client, "oe_line", f"order_no eq '{order_no}' and delete_flag eq 'N'", LINE_COLUMNS)
    lines = {int(float(line["line_no"])): line for line in found}
    for number in sorted(lines):
        print("  oe_line:", lines[number])
    return lines


def main() -> None:
    """Cancel the line, add its replacement with the new supplier, save, and read both back."""
    args, po_cost = [], PO_COST
    rest = iter(sys.argv[1:])
    for arg in rest:
        if arg == "--po-cost":
            po_cost = next(rest, "")
            if not po_cost:
                sys.exit("--po-cost needs a value")
        elif not arg.startswith("--"):
            args.append(arg)
    if args and len(args) != 3:
        sys.exit("Pass the order number, the line number and the supplier ID, or none to use the constants")
    order_no, line_no, supplier_id = args if args else (ORDER_NO, LINE_NO, SUPPLIER_ID)
    execute = EXECUTE or "--execute" in sys.argv
    disposition = "D" if DIRECT_SHIP or "--direct-ship" in sys.argv else "S"
    if not (order_no.isdigit() and line_no.isdigit() and supplier_id.isdigit()):  # they go into an OData filter
        sys.exit("The order number, line number and supplier ID must be digits")

    with httpx.Client(verify=VERIFY_SSL, timeout=180, follow_redirects=True) as client:
        token = get_token(client)
        ui_server = get_ui_server(client, token)
        client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json"})
        print("Before:")
        before = read_lines(client, order_no)
        old = before.get(int(line_no))
        if old is None:
            sys.exit(f"Line {line_no} is not on order {order_no}")
        if old["complete"] == "Y" or float(old["qty_canceled"] or 0) > 0:
            sys.exit("The line is already complete or cancelled")
        if float(old["qty_allocated"] or 0) > 0:
            sys.exit("The line holds allocated stock, which disables disposition -- release the allocation first")
        if float(old["qty_on_pick_tickets"] or 0) > 0 or float(old["qty_invoiced"] or 0) > 0:
            sys.exit("The line is on a pick ticket or an invoice")
        if odata(client, "oe_line_po", f"order_number eq '{order_no}' and line_number eq {line_no} and delete_flag eq 'N'"):
            sys.exit("The line is linked to a PO or a transfer -- cancelling a linked line is not covered here")

        session = Session(client, ui_server)
        session.call("POST", "/sessions/", "start session", json={"ResponseWindowHandlingEnabled": True})
        window = ""
        try:
            window = session.call("POST", "/v2/window", "open Order", json={"ServiceName": "Order"})["WindowId"]
            session.change(window, "TABPAGE_1", "order", "quote", "OFF")
            session.change(window, "TABPAGE_1", "order", "order_no", order_no)
            session.tab(window, "TP_ITEMS")
            # The grid has no line_no column; the window's line number is user_line_no.
            grid = session.rows(window, "items")
            found = [i for i, r in enumerate(grid) if int(float(r.get("user_line_no") or 0)) == int(line_no)]
            if not found:
                sys.exit(f"Line {line_no} is not in the items grid")
            item_id = str(grid[found[0]]["oe_order_item_id"]).strip()
            # The checks above read oe_line by line_no; make sure this grid row is that line.
            checked = odata(client, "inv_mast", f"inv_mast_uid eq {int(float(old['inv_mast_uid']))}", "item_id")
            if not checked or str(checked[0]["item_id"]).strip() != item_id:
                sys.exit(f"Grid line {line_no} holds {item_id}, which is not the item on oe_line {line_no}")
            session.row(window, "items", found[0] + 1)
            quantity, price = whole(grid[found[0]]["unit_quantity"]), whole(grid[found[0]]["unit_price"])

            # 1. Cancel the line: disposition C on the grid (extd_info.canceled_qty is disabled).
            answer(session, session.change(window, "TP_ITEMS", "items", "disposition", "C"))
            if session.rows(window, "items")[found[0]].get("disposition") != "C":
                sys.exit("P21 did not take disposition C")
            print(f"  line {line_no} ({item_id}) set to disposition C")

            # 2. Add the replacement line. The disposition goes on before the supplier:
            #    supplier_id_by_item is disabled while the line is a backorder (B).
            answer(session, session.add_row(window, "items"))
            for field, value in (("oe_order_item_id", item_id), ("unit_quantity", quantity),
                                 ("unit_price", price), ("disposition", disposition)):
                answer(session, session.change(window, "TP_ITEMS", "items", field, value))
            if po_cost:
                answer(session, session.change(window, "TP_ITEMS", "items", "po_cost", po_cost))

            # 3. The supplier is on Extended Info, which shows the grid's active row -- the new line.
            #    GET /v2/data does not list the new grid row before the save, so check the form.
            session.tab(window, "TP_EXTDINFO")
            form = session.rows(window, "extd_info")[0]
            if str(form.get("oe_order_item_id")).strip() != item_id or form.get("disposition") != disposition:
                sys.exit(f"Extended Info is not on the new line: {form.get('oe_order_item_id')} {form.get('disposition')}")
            print(f"  new line: P21 filled supplier {form.get('supplier_id_by_item')} ({form.get('supplier_name')})")
            answer(session, session.change(window, "TP_EXTDINFO", "extd_info", "supplier_id_by_item", supplier_id))
            form = session.rows(window, "extd_info")[0]
            if whole(form.get("supplier_id_by_item")) != supplier_id:
                sys.exit(f"P21 kept supplier {form.get('supplier_id_by_item')}")
            print(f"  new line: supplier now {form.get('supplier_id_by_item')} ({form.get('supplier_name')}), "
                  f"disposition {form.get('disposition')}")
            session.tab(window, "TP_ITEMS")
            if not execute:
                print("Dry run: not saved (set EXECUTE = True or pass --execute)")
                return
            answer(session, session.call("PUT", "/v2/data", "save", json=window))
            print("  saved")
        finally:
            if window:
                client.delete(f"{session.base}/v2/window", params={"id": window})
            client.delete(f"{session.base}/sessions/")

        print("After:")
        after = read_lines(client, order_no)
        cancelled = after[int(line_no)]
        added = [after[n] for n in sorted(after) if n not in before]
        if (cancelled["disposition"] != "C" or cancelled["complete"] != "Y"
                or float(cancelled["qty_canceled"]) != float(cancelled["qty_ordered"])):
            sys.exit("The line was not cancelled")
        if len(added) != 1 or added[0]["disposition"] != disposition or whole(added[0]["supplier_id"]) != supplier_id:
            sys.exit("The replacement line did not land as asked")
        print(f"OK: line {line_no} cancelled; line {int(float(added[0]['line_no']))} added, "
              f"disposition {disposition}, supplier {supplier_id}")


if __name__ == "__main__":
    main()
```

```csharp
// Re-source a SAVED sales-order line to another supplier: cancel it and add a replacement line.
// The order line's supplier is TP_EXTDINFO.extd_info.supplier_id_by_item, and P21 disables it on
// a backorder (disposition B) line. This program cancels the line (disposition C on the `items`
// grid) and adds the same item again as a special order (S) or direct ship (D) line, where the
// supplier can be set -- both in one save.
//
//   dotnet run -- [ORDER_NO LINE_NO SUPPLIER_ID] [--execute] [--direct-ship] [--po-cost 8]
//
// Without --execute it makes the changes in the window and stops (dry run). The replacement line
// copies the item, quantity and unit price of the cancelled line; every other field takes P21's
// default for a new line.
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
string orderNo = "1001234";                          // the saved order
string lineNo = "1";                                 // the line to cancel (the window's line number)
string supplierId = "10051";                         // the replacement line's supplier (one of the item's suppliers)
bool execute = false;                                // true saves; false is a dry run
bool directShip = false;                             // true adds the replacement as direct ship (D), not special order (S)
string poCost = "";                                  // e.g. "8" -- the replacement line's PO cost
// ---------------------------------------------------------------------------

const int Blocked = 3;                               // ResultStatus: a prompt is waiting
const string LineColumns = "order_no,line_no,inv_mast_uid,disposition,supplier_id,qty_ordered,qty_canceled,qty_allocated,qty_on_pick_tickets,qty_invoiced,complete";

var rest = new List<string>();
for (var i = 0; i < args.Length; i++)
{
    if (args[i] == "--execute") execute = true;
    else if (args[i] == "--direct-ship") directShip = true;
    else if (args[i] == "--po-cost" && i + 1 < args.Length) poCost = args[++i];
    else rest.Add(args[i]);
}
if (rest.Count is not (0 or 3)) { Console.WriteLine("Pass the order number, the line number and the supplier ID, or none to use the constants"); return; }
if (rest.Count == 3) { orderNo = rest[0]; lineNo = rest[1]; supplierId = rest[2]; }
if (new[] { orderNo, lineNo, supplierId }.Any(v => v.Length == 0 || !v.All(char.IsAsciiDigit)))
{ Console.WriteLine("The order number, line number and supplier ID must be digits"); return; }   // they go into an OData filter
var disposition = directShip ? "D" : "S";

var handler = new HttpClientHandler
{
    // Test tenants often present a self-signed cert. Delete this line in production.
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(3) };
client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));

var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
var iapi = $"{uiServer}/api/ui/interactive";

Console.WriteLine("Before:");
var before = await ReadLinesAsync();
if (!before.TryGetValue(int.Parse(lineNo), out var old)) { Console.WriteLine($"Line {lineNo} is not on order {orderNo}"); return; }
if (Cell(old, "complete") == "Y" || Num(old, "qty_canceled") > 0) { Console.WriteLine("The line is already complete or cancelled"); return; }
if (Num(old, "qty_allocated") > 0) { Console.WriteLine("The line holds allocated stock, which disables disposition -- release the allocation first"); return; }
if (Num(old, "qty_on_pick_tickets") > 0 || Num(old, "qty_invoiced") > 0) { Console.WriteLine("The line is on a pick ticket or an invoice"); return; }
if ((await ODataAsync("oe_line_po", $"order_number eq '{orderNo}' and line_number eq {lineNo} and delete_flag eq 'N'", "")).Count > 0)
{ Console.WriteLine("The line is linked to a PO or a transfer -- cancelling a linked line is not covered here"); return; }

await CallAsync(HttpMethod.Post, "/sessions/", "start session", new { ResponseWindowHandlingEnabled = true });
var window = "";
try
{
    window = (await CallAsync(HttpMethod.Post, "/v2/window", "open Order", new { ServiceName = "Order" })).GetProperty("WindowId").GetString()!;
    await ChangeAsync(window, "TABPAGE_1", "order", "quote", "OFF");
    await ChangeAsync(window, "TABPAGE_1", "order", "order_no", orderNo);
    await TabAsync(window, "TP_ITEMS");

    // The grid has no line_no column; the window's line number is user_line_no.
    var grid = await RowsAsync(window, "items");
    var found = grid.FindIndex(r => int.TryParse(Cell(r, "user_line_no").Split('.')[0], out var n) && n == int.Parse(lineNo));
    if (found < 0) { Console.WriteLine($"Line {lineNo} is not in the items grid"); return; }
    var itemId = Cell(grid[found], "oe_order_item_id").Trim();
    // The checks above read oe_line by line_no; make sure this grid row is that line.
    var checkedItem = await ODataAsync("inv_mast", $"inv_mast_uid eq {(long)Num(old, "inv_mast_uid")}", "item_id");
    if (checkedItem.Count == 0 || (checkedItem[0].GetProperty("item_id").GetString() ?? "").Trim() != itemId)
    { Console.WriteLine($"Grid line {lineNo} holds {itemId}, which is not the item on oe_line {lineNo}"); return; }
    await CallAsync(HttpMethod.Put, "/v2/row", "select row", new { WindowId = window, DatawindowName = "items", Row = found + 1 });
    var quantity = Whole(Cell(grid[found], "unit_quantity"));
    var price = Whole(Cell(grid[found], "unit_price"));

    // 1. Cancel the line: disposition C on the grid (extd_info.canceled_qty is disabled).
    await AnswerAsync(await ChangeAsync(window, "TP_ITEMS", "items", "disposition", "C"));
    if (Cell((await RowsAsync(window, "items"))[found], "disposition") != "C") { Console.WriteLine("P21 did not take disposition C"); return; }
    Console.WriteLine($"  line {lineNo} ({itemId}) set to disposition C");

    // 2. Add the replacement line. The disposition goes on before the supplier:
    //    supplier_id_by_item is disabled while the line is a backorder (B).
    await AnswerAsync(await CallAsync(HttpMethod.Post, "/v2/row", "add row", new { WindowId = window, DatawindowName = "items" }));
    foreach (var (field, value) in new[] { ("oe_order_item_id", itemId), ("unit_quantity", quantity), ("unit_price", price), ("disposition", disposition) })
        await AnswerAsync(await ChangeAsync(window, "TP_ITEMS", "items", field, value));
    if (poCost.Length > 0) await AnswerAsync(await ChangeAsync(window, "TP_ITEMS", "items", "po_cost", poCost));

    // 3. The supplier is on Extended Info, which shows the grid's active row -- the new line.
    //    GET /v2/data does not list the new grid row before the save, so check the form.
    await TabAsync(window, "TP_EXTDINFO");
    var form = (await RowsAsync(window, "extd_info"))[0];
    if (Cell(form, "oe_order_item_id").Trim() != itemId || Cell(form, "disposition") != disposition)
    { Console.WriteLine($"Extended Info is not on the new line: {Cell(form, "oe_order_item_id")} {Cell(form, "disposition")}"); return; }
    Console.WriteLine($"  new line: P21 filled supplier {Cell(form, "supplier_id_by_item")} ({Cell(form, "supplier_name")})");
    await AnswerAsync(await ChangeAsync(window, "TP_EXTDINFO", "extd_info", "supplier_id_by_item", supplierId));
    form = (await RowsAsync(window, "extd_info"))[0];
    if (Whole(Cell(form, "supplier_id_by_item")) != supplierId) { Console.WriteLine($"P21 kept supplier {Cell(form, "supplier_id_by_item")}"); return; }
    Console.WriteLine($"  new line: supplier now {Cell(form, "supplier_id_by_item")} ({Cell(form, "supplier_name")}), disposition {Cell(form, "disposition")}");
    await TabAsync(window, "TP_ITEMS");
    if (!execute) { Console.WriteLine("Dry run: not saved (set execute = true or pass --execute)"); return; }
    await AnswerAsync(await CallAsync(HttpMethod.Put, "/v2/data", "save", window));
    Console.WriteLine("  saved");
}
finally
{
    if (window.Length > 0) await client.DeleteAsync($"{iapi}/v2/window?id={window}");
    await client.DeleteAsync($"{iapi}/sessions/");
}

Console.WriteLine("After:");
var after = await ReadLinesAsync();
var cancelled = after[int.Parse(lineNo)];
var added = after.Where(p => !before.ContainsKey(p.Key)).OrderBy(p => p.Key).ToList();
if (Cell(cancelled, "disposition") != "C" || Cell(cancelled, "complete") != "Y" || Num(cancelled, "qty_canceled") != Num(cancelled, "qty_ordered"))
{ Console.WriteLine("The line was not cancelled"); return; }
if (added.Count != 1 || Cell(added[0].Value, "disposition") != disposition || Whole(Cell(added[0].Value, "supplier_id")) != supplierId)
{ Console.WriteLine("The replacement line did not land as asked"); return; }
Console.WriteLine($"OK: line {lineNo} cancelled; line {added[0].Key} added, disposition {disposition}, supplier {supplierId}");

// --- helpers ---------------------------------------------------------------

// One Interactive call; refuses HTTP errors and Status 2 (failure). Status 3 is returned.
async Task<JsonElement> CallAsync(HttpMethod method, string path, string what, object? body = null)
{
    using var request = new HttpRequestMessage(method, $"{iapi}{path}");
    if (body is not null)
        request.Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
    var response = await client.SendAsync(request);
    var text = await response.Content.ReadAsStringAsync();
    if ((int)response.StatusCode >= 400)   // "Column is disabled: ..." arrives here as HTTP 400
        throw new InvalidOperationException($"{what}: HTTP {(int)response.StatusCode} {text[..Math.Min(300, text.Length)]}");
    var answer = text.Length == 0 ? JsonDocument.Parse("{}").RootElement : JsonDocument.Parse(text).RootElement.Clone();
    if (answer.ValueKind == JsonValueKind.Object && answer.TryGetProperty("Status", out var s)
        && s.ValueKind == JsonValueKind.Number && s.GetInt32() == 2)
        throw new InvalidOperationException($"{what}: refused: {answer.GetProperty("Messages")}");
    return answer;
}

Task<JsonElement> ChangeAsync(string win, string tab, string dw, string field, string value) =>
    CallAsync(HttpMethod.Put, "/v2/change", $"change {field}", new
    {
        WindowId = win,
        List = new[] { new { TabName = tab, DatawindowName = dw, FieldName = field, Value = value } },
    });

Task<JsonElement> TabAsync(string win, string page) =>
    CallAsync(HttpMethod.Put, "/v2/tab", $"tab {page}", new { WindowId = win, PageName = page });

// Datawindows on the window's active surface, as column -> value maps per row.
async Task<List<Dictionary<string, string>>> RowsAsync(string win, string dwName)
{
    var data = await CallAsync(HttpMethod.Get, $"/v2/data?id={win}", "data");
    var rows = new List<Dictionary<string, string>>();
    foreach (var dw in data.EnumerateArray())
    {
        if (dw.GetProperty("Name").GetString() != dwName) continue;
        var columns = dw.GetProperty("Columns").EnumerateArray().Select(c => c.GetString()!).ToList();
        if (!dw.TryGetProperty("Data", out var rowData) || rowData.ValueKind != JsonValueKind.Array) continue;
        foreach (var row in rowData.EnumerateArray())
        {
            var cells = row.EnumerateArray().ToList();
            var map = new Dictionary<string, string>();
            for (var i = 0; i < columns.Count && i < cells.Count; i++)
                map[columns[i]] = cells[i].ValueKind == JsonValueKind.Null ? "" : cells[i].ToString();
            rows.Add(map);
        }
    }
    return rows;
}

// Answer the prompts a change or save opened. A w_message, such as "The order line does not
// have a PO Cost specified. Proceed with accepting the order line item?", is answered Yes
// (cb_1). Any other window stops the run.
async Task<JsonElement> AnswerAsync(JsonElement result)
{
    while (result.ValueKind == JsonValueKind.Object && result.TryGetProperty("Status", out var s)
           && s.ValueKind == JsonValueKind.Number && s.GetInt32() == Blocked)
    {
        var popup = result.GetProperty("Events").EnumerateArray()
            .Where(e => e.GetProperty("Name").GetString() == "windowopened")
            .SelectMany(e => e.GetProperty("Data").EnumerateArray())
            .First(kv => kv.GetProperty("Key").GetString() == "windowid").GetProperty("Value").GetString()!;
        var tools = (await CallAsync(HttpMethod.Get, $"/v2/tools?windowId={popup}", "tools"))
            .EnumerateArray().Select(t => t.GetProperty("ToolName").GetString()).ToList();   // includes the parent's ribbon
        var cls = (await CallAsync(HttpMethod.Get, $"/v2/window?id={popup}", "window")).GetProperty("Definition").GetProperty("Name").GetString();
        if (cls != "w_message" || !tools.Contains("cb_1"))
            throw new InvalidOperationException($"Unexpected response window: {string.Join(", ", tools)}");
        Console.WriteLine("  prompt answered Yes (cb_1)");
        result = await CallAsync(HttpMethod.Post, "/v2/tools", "tool cb_1", new { WindowId = popup, ToolName = "cb_1" });
    }
    return result;
}

// Print the order's live lines; return them by line number.
async Task<SortedDictionary<int, Dictionary<string, string>>> ReadLinesAsync()
{
    var lines = new SortedDictionary<int, Dictionary<string, string>>();
    foreach (var row in await ODataAsync("oe_line", $"order_no eq '{orderNo}' and delete_flag eq 'N'", LineColumns))
    {
        var line = row.EnumerateObject().ToDictionary(p => p.Name, p => p.Value.ValueKind == JsonValueKind.Null ? "" : p.Value.ToString());
        lines[(int)Num(line, "line_no")] = line;
    }
    foreach (var line in lines.Values)
        Console.WriteLine("  oe_line: " + string.Join(", ", line.Select(p => $"{p.Key}={p.Value}")));
    return lines;
}

// One OData table read.
async Task<List<JsonElement>> ODataAsync(string table, string filter, string select)
{
    var url = $"{BaseUrl}/odataservice/odata/table/{table}?$filter={Uri.EscapeDataString(filter)}";
    if (select.Length > 0) url += $"&$select={select}";
    var response = await client.GetAsync(url);
    response.EnsureSuccessStatusCode();
    return JsonDocument.Parse(await response.Content.ReadAsStringAsync())
        .RootElement.GetProperty("value").EnumerateArray().Select(e => e.Clone()).ToList();
}

static string Cell(Dictionary<string, string> row, string column) => row.TryGetValue(column, out var v) ? v : "";
static double Num(Dictionary<string, string> row, string column) =>
    double.TryParse(Cell(row, column), NumberStyles.Float, CultureInfo.InvariantCulture, out var n) ? n : 0;

// A grid number as the string a change accepts: whole numbers without decimals.
static string Whole(string value)
{
    var number = double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var n) ? n : 0;
    return number == Math.Floor(number) ? ((long)number).ToString(CultureInfo.InvariantCulture) : number.ToString(CultureInfo.InvariantCulture);
}

// v2 token endpoint — credentials go in the body, never in headers.
static async Task<string> GetTokenAsync(HttpClient client)
{
    var payload = JsonSerializer.Serialize(new { username = Username, password = Password });
    var response = await client.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(payload, Encoding.UTF8, "application/json"));
    response.EnsureSuccessStatusCode();
    return ReadField(await response.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient client, string token)
{
    using var request = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    var response = await client.SendAsync(request);
    response.EnsureSuccessStatusCode();
    return ReadField(await response.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string payload, string field)
{
    try
    {
        var value = JsonDocument.Parse(payload).RootElement.GetProperty(field).GetString();
        if (!string.IsNullOrEmpty(value)) return value;
    }
    catch (Exception ex) when (ex is JsonException or KeyNotFoundException) { }

    var match = System.Text.RegularExpressions.Regex.Match(payload, $"<{field}>([^<]+)</{field}>");
    if (!match.Success)
        throw new InvalidOperationException(
            $"No {field} in response: {payload[..Math.Min(200, payload.Length)]}");
    return match.Groups[1].Value;
}
```
<!-- /tabs -->

The same flow against your `.env`, dry run by default: [`order_line_change_supplier.py`](../../examples/python/recipes/order_line_change_supplier.py).

## Gotchas (verified on a test tenant, 26.1.6004.0, 2026-12-08)

- **The new grid row is not in `GET /v2/data` before the save.** After `POST /v2/row` the `items` datawindow still returned only the saved rows, with `ActiveRow` one past the last of them. The Extended Info form does show the new line (`oe_order_item_id`, `disposition`, `unit_quantity`), so the example checks the form before it sets the supplier.
- **Cancelling resets the line's supplier.** Setting `disposition` to `C` fills `extd_info.canceled_qty` with the line quantity and puts `supplier_id_by_item` back to the item's primary supplier. A line saved as `S` or `D` with another supplier shows the primary supplier in `oe_line.supplier_id` once it is cancelled.
- **A cancelled line stays on the order.** It keeps its line number and its row in the `items` grid with `disposition` `C`; `oe_line.cancel_flag` and `delete_flag` stay `N`. Filter on `disposition` or `complete`, not on `cancel_flag`, to leave cancelled lines out.
- **The same item twice is accepted.** Adding the item again while its earlier line was open, or being cancelled in the same save, raised no duplicate-item prompt.
- **No PO is created.** The saves left no `oe_line_po` row for the order. To create the PO for a direct-ship line, see [order-line-to-direct-ship](order-line-to-direct-ship.md).
- **A dry run still stamps the order.** A run without `--execute` left every column of `oe_hdr` and of the order's `oe_line` rows as it was, except `date_last_modified` on the header and on the line that was edited in the window; the unsaved new line left no row. A sync keyed on `date_last_modified` picks the order up.
- **The grid's line number is `user_line_no`; the read-back uses `oe_line.line_no`.** They were the same number on the order in the runs. The example compares the grid row's item with the item on the `oe_line` it checked and stops when they differ.
- **Not tested:** an allocated line (allocated stock [disables `disposition`](../04-Interactive-API.md#changing-a-saved-line-to-direct-ship)), a line on a pick ticket or an invoice, a line linked to a PO or a transfer, an approved order, and a supplier that is not on the item. The order in the runs was unapproved.

## Verify

```text
GET /odataservice/odata/table/oe_line?$filter=order_no eq '1001234' and delete_flag eq 'N'&$select=line_no,disposition,supplier_id,qty_ordered,qty_canceled,complete
```

Expect the old line with `disposition = 'C'`, `qty_canceled` equal to `qty_ordered` and `complete = 'Y'`, and one new line with `disposition = 'S'` (or `'D'`) and the `supplier_id` you sent. The example prints the lines and exits with an error if either check fails.
