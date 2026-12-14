# Allocate, Re-Source or Delete a Saved Order Line

Change one saved sales order line in the Order window: set its allocation, source it from another location, or delete it. Then read the line back.

**API:** Interactive (`Order` window) + OData read-back · **Service:** `Order` · **Deep dive:** [04 § Allocating, re-sourcing and deleting a saved line](../04-Interactive-API.md#allocating-re-sourcing-and-deleting-a-saved-line) · **Full schema:** [Order.json](../../definitions/Order.json)

Verified on a 26.1.6004.0 test tenant (December 2026). Both examples ran all three changes with a password login.

## Prerequisites

- P21 credentials — the complete example below authenticates itself; nothing to install but `httpx` (Python) or a bare `net8.0`-or-later console project (C#).
- A saved order whose line is open: not deleted, complete or cancelled, not on a pick ticket or an invoice, and not linked to a PO or a transfer. The example checks each of these and stops; those states were not tested.
- To re-source: the item is stocked at the new location (`inv_loc`).

## The rules

| Change | Field or tool | Rule |
|---|---|---|
| Allocation | `allocated_qty` on `TP_EXTDINFO` / `extd_info` | Saved to `oe_line.qty_allocated`. Refused on a transfer (`T`) line |
| Source location | `source_loc_id` on `TP_ITEMS` / `items` | Disabled while the line holds stock. Release it first (`allocated_qty` = `0`); the line then becomes `T` |
| Delete | tool `m_deletelline`, `DatawindowName` `items` | Acts on the active row and asks *"Do you want to delete the item from the order permanently?"*; Yes is `cb_1` |

## Call sequence

Open the `Order` window, set `quote` = `OFF`, load the order and switch to `TP_ITEMS`. Select the line in the `items` grid by `user_line_no` (the grid has no `line_no` column). Then:

- **Allocate:** switch to `TP_EXTDINFO`, change `allocated_qty`, switch back, save.
- **Re-source:** if the line holds stock, set `allocated_qty` to `0` on `TP_EXTDINFO` first; change `source_loc_id` on `items`; save.
- **Delete:** `POST /v2/tools` with `ToolName` `m_deletelline` and `DatawindowName` `items`; answer the prompt `cb_1`; save.

## Complete example

`python order_line_edit.py 1001234 1 allocate 2 --execute` sets line 1's allocation to 2; `source 20` sources it from location 20; `delete` deletes it. Without `--execute` the program makes the change in the window and closes it without saving.

<!-- tabs -->
```python
"""Edit a SAVED sales-order line in the Order window: change its allocation, source it from
another location, or delete it. Then read the line back.

    python order_line_edit.py ORDER_NO LINE_NO allocate QTY [--execute]
    python order_line_edit.py ORDER_NO LINE_NO source LOCATION_ID [--execute]
    python order_line_edit.py ORDER_NO LINE_NO delete [--execute]

Without --execute it makes the change in the window and closes it without saving (dry run).
Sourcing from another location releases the line's allocation first: source_loc_id is
disabled while the line holds allocated stock. The line is then a transfer line (T).
"""
import re
import sys

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
EXECUTE = False                           # True saves; False is a dry run
# ---------------------------------------------------------------------------

BLOCKED = 3  # ResultStatus: a prompt is waiting for an answer
LINE_COLUMNS = ("order_no,line_no,inv_mast_uid,disposition,source_loc_id,ship_loc_id,qty_ordered,qty_allocated,"
                "qty_canceled,qty_on_pick_tickets,qty_invoiced,complete,cancel_flag,delete_flag")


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

    def press(self, window: str, tool: str, dw: str = "") -> dict:
        """Run a tool. A grid tool such as m_deletelline needs the grid's DatawindowName."""
        body = {"WindowId": window, "ToolName": tool}
        if dw:
            body["DatawindowName"] = dw
        return self.call("POST", "/v2/tools", f"tool {tool}", json=body)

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

    A w_message, such as "Do you want to delete the item from the order permanently?", is
    answered Yes (cb_1). Any other window stops the run.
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


def odata(client: httpx.Client, table: str, where: str, select: str = "") -> list[dict]:
    """One OData table read."""
    params = {"$filter": where}
    if select:
        params["$select"] = select
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}", params=params)
    r.raise_for_status()
    return r.json()["value"]


def read_line(client: httpx.Client, order_no: str, line_no: str) -> dict:
    """The oe_line row, deleted or not."""
    found = odata(client, "oe_line", f"order_no eq '{order_no}' and line_no eq {line_no}", LINE_COLUMNS)
    if not found:
        sys.exit(f"Line {line_no} is not on order {order_no}")
    print("  oe_line:", found[0])
    return found[0]


def main() -> None:
    """Make one change to one saved line, save, and read the line back."""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 3 or args[2] not in ("allocate", "source", "delete") \
            or len(args) != (3 if args[2] == "delete" else 4):
        sys.exit(__doc__)
    order_no, line_no, action = args[:3]
    value = args[3] if len(args) == 4 else ""
    execute = EXECUTE or "--execute" in sys.argv
    if not (order_no.isdigit() and line_no.isdigit()):  # they go into an OData filter
        sys.exit("The order number and line number must be digits")
    if action == "source" and not value.isdigit():
        sys.exit("LOCATION_ID must be digits")
    if action == "allocate" and not value.replace(".", "", 1).isdigit():
        sys.exit("QTY must be a number")

    with httpx.Client(verify=VERIFY_SSL, timeout=180, follow_redirects=True) as client:
        token = get_token(client)
        ui_server = get_ui_server(client, token)
        client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json"})
        print("Before:")
        line = read_line(client, order_no, line_no)
        if line["delete_flag"] == "Y" or line["complete"] == "Y" or float(line["qty_canceled"] or 0) > 0:
            sys.exit("The line is deleted, complete or cancelled")
        if float(line["qty_on_pick_tickets"] or 0) > 0 or float(line["qty_invoiced"] or 0) > 0:
            sys.exit("The line is on a pick ticket or an invoice")
        if odata(client, "oe_line_po",
                 f"order_number eq '{order_no}' and line_number eq {line_no} and delete_flag eq 'N'"):
            sys.exit("The line is linked to a PO or a transfer -- not covered here")
        uid = int(float(line["inv_mast_uid"]))
        if action == "source":
            if int(float(line["source_loc_id"])) == int(value):
                sys.exit(f"The line is already sourced from {value}")
            if not odata(client, "inv_loc", f"inv_mast_uid eq {uid} and location_id eq {value}", "location_id"):
                sys.exit(f"The item is not stocked at location {value}")

        session = Session(client, ui_server)
        session.call("POST", "/sessions/", "start session", json={"ResponseWindowHandlingEnabled": True})
        window = ""
        try:
            window = session.call("POST", "/v2/window", "open Order", json={"ServiceName": "Order"})["WindowId"]
            session.change(window, "TABPAGE_1", "order", "quote", "OFF")
            session.change(window, "TABPAGE_1", "order", "order_no", order_no)
            session.tab(window, "TP_ITEMS")
            # The grid has no line_no column; the window's line number is user_line_no. Some
            # logins get a shorter grid without it -- see Gotchas.
            grid = session.rows(window, "items")
            if grid and "user_line_no" not in grid[0]:
                sys.exit("This login's items grid has no user_line_no column")
            found = [i for i, r in enumerate(grid) if int(float(r.get("user_line_no") or 0)) == int(line_no)]
            if not found:
                sys.exit(f"Line {line_no} is not in the items grid")
            item_id = str(grid[found[0]]["oe_order_item_id"]).strip()
            checked = odata(client, "inv_mast", f"inv_mast_uid eq {uid}", "item_id")
            if not checked or str(checked[0]["item_id"]).strip() != item_id:
                sys.exit(f"Grid line {line_no} holds {item_id}, which is not the item on oe_line {line_no}")
            session.row(window, "items", found[0] + 1)

            if action == "allocate":
                # The allocation is on Extended Info, which shows the grid's active row.
                session.tab(window, "TP_EXTDINFO")
                answer(session, session.change(window, "TP_EXTDINFO", "extd_info", "allocated_qty", value))
                print(f"  allocated_qty now {session.rows(window, 'extd_info')[0].get('allocated_qty')}")
                session.tab(window, "TP_ITEMS")
            elif action == "source":
                # source_loc_id (and ship_loc_id) are disabled while the line holds stock.
                if float(line["qty_allocated"] or 0) > 0:
                    session.tab(window, "TP_EXTDINFO")
                    answer(session, session.change(window, "TP_EXTDINFO", "extd_info", "allocated_qty", "0"))
                    session.tab(window, "TP_ITEMS")
                    print("  allocation released")
                answer(session, session.change(window, "TP_ITEMS", "items", "source_loc_id", value))
                disposition = session.rows(window, "items")[found[0]].get("disposition")
                print(f"  source_loc_id {value}; disposition now {disposition}")
            else:
                # m_deletelline acts on the active row of the grid named in DatawindowName and
                # asks "Do you want to delete the item from the order permanently?".
                answer(session, session.press(window, "m_deletelline", "items"))
                print("  line deleted in the window (the grid lists it until the save)")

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
        after = read_line(client, order_no, line_no)
        if action == "allocate" and float(after["qty_allocated"]) != float(value):
            sys.exit("The allocation did not land")
        if action == "source" and (int(float(after["source_loc_id"])) != int(value) or after["disposition"] != "T"):
            sys.exit("The line was not re-sourced")
        if action == "delete" and after["delete_flag"] != "Y":
            sys.exit("The line was not deleted")
        print("OK")


if __name__ == "__main__":
    main()
```

```csharp
// Edit a SAVED sales-order line in the Order window: change its allocation, source it from
// another location, or delete it. Then read the line back.
//
//   dotnet run -- ORDER_NO LINE_NO allocate QTY [--execute]
//   dotnet run -- ORDER_NO LINE_NO source LOCATION_ID [--execute]
//   dotnet run -- ORDER_NO LINE_NO delete [--execute]
//
// Without --execute it makes the change in the window and closes it without saving (dry run).
// Sourcing from another location releases the line's allocation first: source_loc_id is
// disabled while the line holds allocated stock. The line is then a transfer line (T).
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
bool execute = false;                                // true saves; false is a dry run
// ---------------------------------------------------------------------------

const int Blocked = 3;                               // ResultStatus: a prompt is waiting
const string LineColumns = "order_no,line_no,inv_mast_uid,disposition,source_loc_id,ship_loc_id,qty_ordered,qty_allocated,qty_canceled,qty_on_pick_tickets,qty_invoiced,complete,cancel_flag,delete_flag";
const string Usage = "Pass ORDER_NO LINE_NO allocate QTY | source LOCATION_ID | delete [--execute]";

var rest = new List<string>();
foreach (var arg in args)
{
    if (arg == "--execute") execute = true;
    else rest.Add(arg);
}
if (rest.Count < 3 || !new[] { "allocate", "source", "delete" }.Contains(rest[2])
    || rest.Count != (rest[2] == "delete" ? 3 : 4))
{ Console.WriteLine(Usage); return; }
var (orderNo, lineNo, action) = (rest[0], rest[1], rest[2]);
var value = rest.Count == 4 ? rest[3] : "";
if (new[] { orderNo, lineNo }.Any(v => v.Length == 0 || !v.All(char.IsAsciiDigit)))
{ Console.WriteLine("The order number and line number must be digits"); return; }   // they go into an OData filter
if (action == "source" && (value.Length == 0 || !value.All(char.IsAsciiDigit))) { Console.WriteLine("LOCATION_ID must be digits"); return; }
if (action == "allocate" && !decimal.TryParse(value, NumberStyles.Number, CultureInfo.InvariantCulture, out _)) { Console.WriteLine("QTY must be a number"); return; }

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
var line = await ReadLineAsync();
if (line is null) { Console.WriteLine($"Line {lineNo} is not on order {orderNo}"); return; }
if (Cell(line, "delete_flag") == "Y" || Cell(line, "complete") == "Y" || Num(line, "qty_canceled") > 0)
{ Console.WriteLine("The line is deleted, complete or cancelled"); return; }
if (Num(line, "qty_on_pick_tickets") > 0 || Num(line, "qty_invoiced") > 0) { Console.WriteLine("The line is on a pick ticket or an invoice"); return; }
if ((await ODataAsync("oe_line_po", $"order_number eq '{orderNo}' and line_number eq {lineNo} and delete_flag eq 'N'", "")).Count > 0)
{ Console.WriteLine("The line is linked to a PO or a transfer -- not covered here"); return; }
var uid = (long)Num(line, "inv_mast_uid");
if (action == "source")
{
    if ((long)Num(line, "source_loc_id") == long.Parse(value)) { Console.WriteLine($"The line is already sourced from {value}"); return; }
    if ((await ODataAsync("inv_loc", $"inv_mast_uid eq {uid} and location_id eq {value}", "location_id")).Count == 0)
    { Console.WriteLine($"The item is not stocked at location {value}"); return; }
}

await CallAsync(HttpMethod.Post, "/sessions/", "start session", new { ResponseWindowHandlingEnabled = true });
var window = "";
try
{
    window = (await CallAsync(HttpMethod.Post, "/v2/window", "open Order", new { ServiceName = "Order" })).GetProperty("WindowId").GetString()!;
    await ChangeAsync(window, "TABPAGE_1", "order", "quote", "OFF");
    await ChangeAsync(window, "TABPAGE_1", "order", "order_no", orderNo);
    await TabAsync(window, "TP_ITEMS");

    // The grid has no line_no column; the window's line number is user_line_no. Some
    // logins get a shorter grid without it -- see Gotchas.
    var grid = await RowsAsync(window, "items");
    if (grid.Count > 0 && !grid[0].ContainsKey("user_line_no")) { Console.WriteLine("This login's items grid has no user_line_no column"); return; }
    var found = grid.FindIndex(r => int.TryParse(Cell(r, "user_line_no").Split('.')[0], out var n) && n == int.Parse(lineNo));
    if (found < 0) { Console.WriteLine($"Line {lineNo} is not in the items grid"); return; }
    var itemId = Cell(grid[found], "oe_order_item_id").Trim();
    var checkedItem = await ODataAsync("inv_mast", $"inv_mast_uid eq {uid}", "item_id");
    if (checkedItem.Count == 0 || (checkedItem[0].GetProperty("item_id").GetString() ?? "").Trim() != itemId)
    { Console.WriteLine($"Grid line {lineNo} holds {itemId}, which is not the item on oe_line {lineNo}"); return; }
    await CallAsync(HttpMethod.Put, "/v2/row", "select row", new { WindowId = window, DatawindowName = "items", Row = found + 1 });

    if (action == "allocate")
    {
        // The allocation is on Extended Info, which shows the grid's active row.
        await TabAsync(window, "TP_EXTDINFO");
        await AnswerAsync(await ChangeAsync(window, "TP_EXTDINFO", "extd_info", "allocated_qty", value));
        Console.WriteLine($"  allocated_qty now {Cell((await RowsAsync(window, "extd_info"))[0], "allocated_qty")}");
        await TabAsync(window, "TP_ITEMS");
    }
    else if (action == "source")
    {
        // source_loc_id (and ship_loc_id) are disabled while the line holds stock.
        if (Num(line, "qty_allocated") > 0)
        {
            await TabAsync(window, "TP_EXTDINFO");
            await AnswerAsync(await ChangeAsync(window, "TP_EXTDINFO", "extd_info", "allocated_qty", "0"));
            await TabAsync(window, "TP_ITEMS");
            Console.WriteLine("  allocation released");
        }
        await AnswerAsync(await ChangeAsync(window, "TP_ITEMS", "items", "source_loc_id", value));
        Console.WriteLine($"  source_loc_id {value}; disposition now {Cell((await RowsAsync(window, "items"))[found], "disposition")}");
    }
    else
    {
        // m_deletelline acts on the active row of the grid named in DatawindowName and
        // asks "Do you want to delete the item from the order permanently?".
        await AnswerAsync(await CallAsync(HttpMethod.Post, "/v2/tools", "tool m_deletelline",
            new { WindowId = window, ToolName = "m_deletelline", DatawindowName = "items" }));
        Console.WriteLine("  line deleted in the window (the grid lists it until the save)");
    }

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
var after = (await ReadLineAsync())!;
if (action == "allocate" && Num(after, "qty_allocated") != double.Parse(value, CultureInfo.InvariantCulture))
{ Console.WriteLine("The allocation did not land"); return; }
if (action == "source" && ((long)Num(after, "source_loc_id") != long.Parse(value) || Cell(after, "disposition") != "T"))
{ Console.WriteLine("The line was not re-sourced"); return; }
if (action == "delete" && Cell(after, "delete_flag") != "Y") { Console.WriteLine("The line was not deleted"); return; }
Console.WriteLine("OK");

// The oe_line row, deleted or not; null when there is none.
async Task<Dictionary<string, string>?> ReadLineAsync()
{
    var found = await ODataAsync("oe_line", $"order_no eq '{orderNo}' and line_no eq {lineNo}", LineColumns);
    if (found.Count == 0) return null;
    var row = found[0].EnumerateObject().ToDictionary(p => p.Name, p => p.Value.ValueKind == JsonValueKind.Null ? "" : p.Value.ToString());
    Console.WriteLine("  oe_line: " + string.Join(", ", row.Select(p => $"{p.Key}={p.Value}")));
    return row;
}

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

// Answer the prompts a change or save opened. A w_message, such as "Do you want to delete
// the item from the order permanently?", is answered Yes (cb_1). Any other window stops the run.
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

## Gotchas (verified on a test tenant, 26.1.6004.0, December 2026)

- **Re-sourcing releases the allocation and creates no transfer.** The saved line is `T` with `qty_allocated` 0 and no `oe_line_po` row. To create the transfer, see [04 § Creating a Transfer from a Sales Order](../04-Interactive-API.md#creating-a-transfer-from-a-sales-order).
- **A `T` line cannot be allocated.** `allocated_qty` on a transfer line is `Status: 2`: *"The quantity allocated cannot be incremented manually for order based transfers."* The example stops with that message.
- **The first location change locks the other.** After `source_loc_id` changes, `ship_loc_id` is disabled, and the other way round. Changing `ship_loc_id` first asks *"Update sales tax jurisdictions based on new ship location?"*.
- **A deleted line stays in the grid until the save,** and in `oe_line` after it: `delete_flag` `Y`, `complete` `Y`, `qty_ordered` 0. Filter read-backs on `delete_flag eq 'N'`.
- **The grid's columns depend on the login.** A consumer-key token with a username (a different P21 user) got an `items` grid without `user_line_no`. The example stops when the column is missing.

## Verify

```text
GET /odataservice/odata/table/oe_line?$filter=order_no eq '1001234' and line_no eq 1&$select=disposition,source_loc_id,qty_ordered,qty_allocated,delete_flag
```

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — `m_deletelline`, the allocation field and the disabled location columns, from production work (November–December 2026). Re-verified here on 26.1.6004.0.
