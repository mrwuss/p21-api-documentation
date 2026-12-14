# Move Stock Between Bins

Move a quantity of an item from one bin to another at a location through the Bin Inventory Movement window, then read both bins and the location totals back.

**API:** Transaction · **Service:** `BinInventoryMovement` · **Deep dive:** [Keys and the collapse trap](../03-Transaction-API.md#keys-row-identity-and-the-collapse-trap), [What Failed guarantees](../03-Transaction-API.md#what-failed-actually-guarantees) · **REST alternative:** [15 § inventory/inventorymovement](../15-Other-REST-Families.md#inventoryinventorymovement) · **Full schema:** `GET /api/v2/definition/BinInventoryMovement` on your tenant

Verified on a 26.1.6004.0 test tenant (December 2026), with a password login and with a consumer-key token. Every result below was read back from `inv_bin`, `inv_loc` and `document_line_bin`.

## Prerequisites

- The location tracks bins for the item (`inv_loc.track_bins` = `Y`).
- The destination bin is defined at the location and is not put-locked. It does not need to hold the item already (see [Gotchas](#gotchas)).
- OData read access to `inv_mast`, `inv_loc` and `inv_bin` for the check and the read-back. The `bin` table itself is [not reachable over OData](../02-OData-API.md#one-object-name-is-unreachable-regardless-of-surface-bin).

## Payload

`FORM.form` names the item and the location. `BIN.line` is a `List` keyed on the source bin, `bin_cd`, with the destination and the quantity on the same row:

```json
{
    "Name": "BinInventoryMovement",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            { "Name": "FORM.form", "Type": "Form", "Keys": ["location_id", "item_id"],
              "Rows": [{ "Edits": [ {"Name": "location_id", "Value": "10"},
                                    {"Name": "item_id", "Value": "WIDGET-001"} ] }] },
            { "Name": "BIN.line", "Type": "List", "Keys": ["bin_cd"],
              "Rows": [{ "Edits": [ {"Name": "bin_cd", "Value": "A01-01-01"},
                                    {"Name": "to_bin_cd", "Value": "A01-01-02"},
                                    {"Name": "qty_to_move", "Value": "5"} ] }] }
        ]
    }]
}
```

Send one move per transaction. Several transactions can go in one POST; they ran in order.

## What happens to allocated stock

The window moves free stock first. When the quantity is larger than the source bin's free stock, the allocation moves with it, and the pick ticket's bin rows (`document_line_bin`, `document_type` `PT`) follow the stock. The location totals never change.

Each row below starts where the one before ended. The source bin started with 10 on hand, 2 of them allocated to one pick ticket line:

| Move from source to destination | Source bin (on hand / allocated) | Destination bin (on hand / allocated) | Pick ticket bin rows |
|---|---|---|---|
| Start | 10 / 2 | 0 / 0 | source 2 |
| 5 (all free) | 5 / 2 | 5 / 0 | source 2 (unchanged) |
| 4 (3 free, then 1 allocated) | 1 / 1 | 9 / 1 | source 1, new row for the destination 1 |
| 1 (allocated only) | 0 / 0 | 10 / 2 | source 0, destination 2 |
| 11 from a bin holding 10 | Refused: *"The amount entered is greater than the quantity on hand. DataElement: line, Column: qty_to_move, Value: 11"* | | |

`inv_loc.qty_on_hand` and `qty_allocated` stayed at 10 and 2 throughout. No `inv_tran` rows were written; each move wrote `inv_bin_audit` update rows stamped with the token's user. A move of the whole bin back to where it came from restored the start, and left a pick ticket bin row with quantity 0 for the bin the stock left.

## Complete example

Dry run by default: it prints the payload, the location totals and both bins. With `--execute` it moves the stock, then confirms that exactly that quantity left the source and reached the destination, and that the location totals did not change.

<!-- tabs -->
```python
"""Move stock from one bin to another at a location (Bin Inventory Movement window),
then read both bins and the location totals back.

    python move_bin_stock.py [ITEM_ID LOCATION_ID FROM_BIN TO_BIN QTY] [--execute]

Without --execute it prints the payload and the current bins, and writes nothing.
Free stock moves first. Once the move is larger than the bin's free quantity, the
allocation moves with it (and the pick ticket's bin rows follow).
"""
import json
import re
import sys

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "WIDGET-001"                    # the item
LOCATION_ID = "10"                        # a bin-tracked location
FROM_BIN = "A01-01-01"                    # the bin the stock is in now
TO_BIN = "A01-01-02"                      # the bin it goes to
QTY = "5"                                 # how many to move, in the stocking unit
EXECUTE = False                           # True writes; False is a dry run
# ---------------------------------------------------------------------------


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


def odata(client: httpx.Client, table: str, where: str, select: str) -> list[dict]:
    """One OData table read."""
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}",
                   params={"$filter": where, "$select": select})
    r.raise_for_status()
    return r.json()["value"]


def element(name: str, element_type: str, keys: list[str], edits: dict[str, str]) -> dict:
    """One DataElement with one row."""
    return {"Name": name, "Type": element_type, "Keys": keys,
            "Rows": [{"Edits": [{"Name": k, "Value": v} for k, v in edits.items()],
                      "RelativeDateEdits": []}]}


def bin_state(client: httpx.Client, item_id: str, location_id: str, bins: list[str]) -> tuple[dict, dict]:
    """(inv_loc on-hand and allocated, {bin: inv_bin row}) for the item at the location."""
    quoted = item_id.replace("'", "''")
    items = odata(client, "inv_mast", f"item_id eq '{quoted}'", "inv_mast_uid")
    if not items:
        sys.exit(f"Item {item_id} not found")
    uid = items[0]["inv_mast_uid"]
    loc = odata(client, "inv_loc", f"inv_mast_uid eq {uid} and location_id eq {location_id}",
                "qty_on_hand,qty_allocated,primary_bin")
    if not loc:
        sys.exit(f"Item {item_id} is not stocked at location {location_id}")
    rows = {}
    for b in bins:
        found = odata(client, "inv_bin",
                      f"inv_mast_uid eq {uid} and location_id eq {location_id} and bin eq '{b.replace(chr(39), chr(39) * 2)}'",
                      "bin,quantity,qty_allocated")
        rows[b] = found[0] if found else {"bin": b, "quantity": 0, "qty_allocated": 0}
    return loc[0], rows


def build_payload(item_id: str, location_id: str, from_bin: str, to_bin: str, qty: str) -> dict:
    """One move per transaction: the form names the item and location, the line names the bins."""
    return {
        "Name": "BinInventoryMovement",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                element("FORM.form", "Form", ["location_id", "item_id"],
                        {"location_id": location_id, "item_id": item_id}),
                # bin_cd is the source bin; leave unit_of_measure out (the stocking unit).
                element("BIN.line", "List", ["bin_cd"],
                        {"bin_cd": from_bin, "to_bin_cd": to_bin, "qty_to_move": qty}),
            ],
        }],
    }


def show(label: str, loc: dict, rows: dict) -> None:
    """Print the location totals and the two bins."""
    print(f"  {label}: location on hand={float(loc['qty_on_hand']):g} allocated={float(loc['qty_allocated']):g}")
    for b, row in rows.items():
        print(f"    bin {b}: quantity={float(row['quantity']):g} allocated={float(row['qty_allocated']):g}")


def main() -> None:
    """Check the source bin, move the stock, and read both bins back."""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args and len(args) != 5:
        sys.exit("Pass ITEM_ID LOCATION_ID FROM_BIN TO_BIN QTY, or nothing to use the constants")
    item_id, location_id, from_bin, to_bin, qty = args if args else (ITEM_ID, LOCATION_ID, FROM_BIN, TO_BIN, QTY)
    execute = EXECUTE or "--execute" in sys.argv
    if not location_id.isdigit():
        sys.exit("LOCATION_ID must be digits")
    if from_bin.upper() == to_bin.upper():
        sys.exit("FROM_BIN and TO_BIN must differ")
    if float(qty) <= 0:
        sys.exit("QTY must be more than zero")

    with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
        token = get_token(client)
        ui_server = get_ui_server(client, token)
        client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json"})

        loc_before, before = bin_state(client, item_id, location_id, [from_bin, to_bin])
        show("before", loc_before, before)
        if float(qty) > float(before[from_bin]["quantity"]):
            sys.exit(f"Bin {from_bin} holds {float(before[from_bin]['quantity']):g}; P21 refuses a larger move")

        payload = build_payload(item_id, location_id, from_bin, to_bin, qty)
        if not execute:
            print(json.dumps(payload, indent=2))
            print("Dry run: nothing written (set EXECUTE = True or pass --execute)")
            return

        r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
        r.raise_for_status()                 # HTTP 200 does not mean the write succeeded
        result = r.json()
        print("Summary:", result.get("Summary"))
        for message in result.get("Messages") or []:
            print("  Message:", message)
        if result["Summary"]["Failed"] or not result["Summary"]["Succeeded"]:
            sys.exit("The move failed -- nothing was written")

        loc_after, after = bin_state(client, item_id, location_id, [from_bin, to_bin])
        show("after", loc_after, after)
        moved_out = float(before[from_bin]["quantity"]) - float(after[from_bin]["quantity"])
        moved_in = float(after[to_bin]["quantity"]) - float(before[to_bin]["quantity"])
        if abs(moved_out - float(qty)) > 1e-9 or abs(moved_in - float(qty)) > 1e-9:
            sys.exit(f"Expected {qty} to move; {moved_out:g} left {from_bin}, {moved_in:g} reached {to_bin}")
        if (float(loc_after["qty_on_hand"]), float(loc_after["qty_allocated"])) != \
                (float(loc_before["qty_on_hand"]), float(loc_before["qty_allocated"])):
            sys.exit("The location totals changed")
        print("OK")


if __name__ == "__main__":
    main()
```

```csharp
// Move stock from one bin to another at a location (Bin Inventory Movement window),
// then read both bins and the location totals back.
//   dotnet run -- [ITEM_ID LOCATION_ID FROM_BIN TO_BIN QTY] [--execute]
// Without --execute it prints the payload and the current bins, and writes nothing.
// Free stock moves first. Once the move is larger than the bin's free quantity, the
// allocation moves with it (and the pick ticket's bin rows follow).
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string DefaultItemId = "WIDGET-001";           // the item
const string DefaultLocationId = "10";               // a bin-tracked location
const string DefaultFromBin = "A01-01-01";           // the bin the stock is in now
const string DefaultToBin = "A01-01-02";             // the bin it goes to
const string DefaultQty = "5";                       // how many to move, in the stocking unit
const bool Execute = false;                          // true writes; false is a dry run
// ---------------------------------------------------------------------------

var positional = args.Where(a => !a.StartsWith("--")).ToArray();
if (positional.Length is not (0 or 5))
{
    Console.Error.WriteLine("Pass ITEM_ID LOCATION_ID FROM_BIN TO_BIN QTY, or nothing to use the constants");
    return 1;
}
var itemId = positional.Length == 5 ? positional[0] : DefaultItemId;
var locationId = positional.Length == 5 ? positional[1] : DefaultLocationId;
var fromBin = positional.Length == 5 ? positional[2] : DefaultFromBin;
var toBin = positional.Length == 5 ? positional[3] : DefaultToBin;
var qty = positional.Length == 5 ? positional[4] : DefaultQty;
var execute = Execute || args.Contains("--execute");
if (!locationId.All(char.IsDigit) ||
    !decimal.TryParse(qty, NumberStyles.Number, CultureInfo.InvariantCulture, out var qtyValue) || qtyValue <= 0)
{
    Console.Error.WriteLine("LOCATION_ID must be digits and QTY a number above zero");
    return 1;
}
if (string.Equals(fromBin, toBin, StringComparison.OrdinalIgnoreCase))
{
    Console.Error.WriteLine("FROM_BIN and TO_BIN must differ");
    return 1;
}

var handler = new HttpClientHandler
{
    // Test tenants often present a self-signed cert. Delete this line in production.
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));

var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

var before = await StateAsync(client, itemId, locationId, fromBin, toBin);
Show("before", before);
if (qtyValue > before.Bins[fromBin].Quantity)
{
    Console.Error.WriteLine($"Bin {fromBin} holds {N(before.Bins[fromBin].Quantity)}; P21 refuses a larger move");
    return 1;
}

static object Element(string name, string type, string[] keys, params (string Name, string Value)[] edits) => new
{
    Name = name,
    Type = type,
    Keys = keys,
    Rows = new object[]
    {
        new { Edits = edits.Select(e => new { e.Name, e.Value }).ToArray(), RelativeDateEdits = Array.Empty<object>() },
    },
};

// One move per transaction: the form names the item and location, the line names the bins.
var payload = new
{
    Name = "BinInventoryMovement",
    UseCodeValues = false,
    Transactions = new object[]
    {
        new
        {
            Status = "New",
            DataElements = new[]
            {
                Element("FORM.form", "Form", new[] { "location_id", "item_id" },
                    ("location_id", locationId), ("item_id", itemId)),
                // bin_cd is the source bin; leave unit_of_measure out (the stocking unit).
                Element("BIN.line", "List", new[] { "bin_cd" },
                    ("bin_cd", fromBin), ("to_bin_cd", toBin), ("qty_to_move", qty)),
            },
        },
    },
};

var body = JsonSerializer.Serialize(payload);
if (!execute)
{
    Console.WriteLine(body);
    Console.WriteLine("Dry run: nothing written (set Execute = true or pass --execute)");
    return 0;
}

using var resp = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(body, Encoding.UTF8, "application/json"));
resp.EnsureSuccessStatusCode();                       // HTTP 200 does not mean the write succeeded
using var result = JsonDocument.Parse(await resp.Content.ReadAsStringAsync());
var summary = result.RootElement.GetProperty("Summary");
Console.WriteLine($"Summary: {summary}");
if (result.RootElement.TryGetProperty("Messages", out var messages) && messages.ValueKind == JsonValueKind.Array)
    foreach (var m in messages.EnumerateArray()) Console.WriteLine($"  Message: {m}");
if (summary.GetProperty("Failed").GetInt32() > 0 || summary.GetProperty("Succeeded").GetInt32() == 0)
{
    Console.Error.WriteLine("The move failed -- nothing was written");
    return 1;
}

var after = await StateAsync(client, itemId, locationId, fromBin, toBin);
Show("after", after);
var movedOut = before.Bins[fromBin].Quantity - after.Bins[fromBin].Quantity;
var movedIn = after.Bins[toBin].Quantity - before.Bins[toBin].Quantity;
if (movedOut != qtyValue || movedIn != qtyValue)
{
    Console.Error.WriteLine($"Expected {qty} to move; {N(movedOut)} left {fromBin}, {N(movedIn)} reached {toBin}");
    return 1;
}
if (after.OnHand != before.OnHand || after.Allocated != before.Allocated)
{
    Console.Error.WriteLine("The location totals changed");
    return 1;
}
Console.WriteLine("OK");
return 0;

// --- helpers ---------------------------------------------------------------

// 10.000000000 -> 10
static string N(decimal d) => d.ToString("G29", CultureInfo.InvariantCulture);

static void Show(string label, State s)
{
    Console.WriteLine($"  {label}: location on hand={N(s.OnHand)} allocated={N(s.Allocated)}");
    foreach (var (bin, row) in s.Bins)
        Console.WriteLine($"    bin {bin}: quantity={N(row.Quantity)} allocated={N(row.Allocated)}");
}

// inv_loc on-hand and allocated, and the inv_bin row for each bin (zero when the item has none).
static async Task<State> StateAsync(HttpClient client, string itemId, string locationId, params string[] bins)
{
    var items = await ODataAsync(client, "inv_mast", $"item_id eq '{itemId.Replace("'", "''")}'", "inv_mast_uid");
    if (items.Count == 0) throw new InvalidOperationException($"Item {itemId} not found");
    var uid = items[0].GetProperty("inv_mast_uid").ToString();
    var loc = await ODataAsync(client, "inv_loc", $"inv_mast_uid eq {uid} and location_id eq {locationId}",
        "qty_on_hand,qty_allocated");
    if (loc.Count == 0) throw new InvalidOperationException($"Item {itemId} is not stocked at location {locationId}");
    var map = new Dictionary<string, BinRow>();
    foreach (var bin in bins)
    {
        var found = await ODataAsync(client, "inv_bin",
            $"inv_mast_uid eq {uid} and location_id eq {locationId} and bin eq '{bin.Replace("'", "''")}'",
            "quantity,qty_allocated");
        map[bin] = found.Count == 0
            ? new BinRow(0m, 0m)
            : new BinRow(found[0].GetProperty("quantity").GetDecimal(), found[0].GetProperty("qty_allocated").GetDecimal());
    }
    return new State(loc[0].GetProperty("qty_on_hand").GetDecimal(), loc[0].GetProperty("qty_allocated").GetDecimal(), map);
}

static async Task<List<JsonElement>> ODataAsync(HttpClient client, string table, string filter, string select)
{
    using var response = await client.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/{table}" +
        $"?$filter={Uri.EscapeDataString(filter)}&$select={select}");
    response.EnsureSuccessStatusCode();
    using var doc = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    return doc.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
}

// v2 token endpoint -- credentials go in the body, never in headers.
static async Task<string> GetTokenAsync(HttpClient client)
{
    var payload = JsonSerializer.Serialize(new { username = Username, password = Password });
    var response = await client.PostAsync($"{BaseUrl}/api/security/token/v2",
        new StringContent(payload, Encoding.UTF8, "application/json"));
    response.EnsureSuccessStatusCode();
    return ReadField(await response.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient client, string token)
{
    using var request = new HttpRequestMessage(HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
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
        throw new InvalidOperationException($"No {field} in response: {payload[..Math.Min(200, payload.Length)]}");
    return match.Groups[1].Value;
}

record BinRow(decimal Quantity, decimal Allocated);
record State(decimal OnHand, decimal Allocated, Dictionary<string, BinRow> Bins);
```
<!-- /tabs -->

## Gotchas

- **Two rows on the same source bin collapse into one.** `BIN.line` is keyed on `bin_cd`, so two rows for the same source bin in one transaction follow the [collapse rule](../03-Transaction-API.md#keys-row-identity-and-the-collapse-trap): the save reported `Succeeded: 1` and made only the last row's move. Send one transaction per move.
- **A bin defined at the location but new to the item is accepted.** The move created the item's `inv_bin` row for that bin. A bin code that is not defined at the location fails with *"A valid inventory bin must be entered. DataElement: line, Column: to_bin_cd, Value: ..."*.
- **A put-locked destination fails.** The window asks a question that the Transaction API answers No, so the transaction fails with *"This bin is Put Locked.  Do you want to continue? [Response: No] DataElement: line, Column: to_bin_cd, Value: ..."* and nothing moves.
- **Leave `unit_of_measure` out.** The quantity is in the stocking unit. On 26.1.6004.0, `unit_of_measure` `EA` on the line was accepted; an earlier report saw *"Column is disabled: unit_of_measure"* on the same row. Omitting it worked here.
- **No prompt about allocated stock.** Moving allocated stock raised no question and no message. Check `qty_allocated` on the source bin first when the pick ticket's bin matters to the warehouse.

## Verify

```http
GET /odataservice/odata/table/inv_mast?$filter=item_id eq 'WIDGET-001'&$select=inv_mast_uid
GET /odataservice/odata/table/inv_bin?$filter=inv_mast_uid eq {uid} and location_id eq 10&$select=bin,quantity,qty_allocated
GET /odataservice/odata/table/inv_loc?$filter=inv_mast_uid eq {uid} and location_id eq 10&$select=qty_on_hand,qty_allocated
```

The two bins show the move and the location totals are unchanged.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — the `BinInventoryMovement` payload and how it treats allocated stock, from production work (November–December 2026). Re-verified here on 26.1.6004.0, where `unit_of_measure` on the line was accepted, and where the collapse of same-bin rows, the new bin row for the item and the put-lock refusal were found.
