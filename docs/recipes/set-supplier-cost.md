# Set a Supplier's Cost on an Item

Change one supplier's cost on an item (`inventory_supplier.cost`) through the Item window's Supplier Detail tab, then read every supplier row back.

**API:** Transaction · **Service:** `Item` · **Deep dive:** [Item Service -- Nested Location Edits](../03-Transaction-API.md#item-service-nested-location-edits), [Item Service Gotchas](../03-Transaction-API.md#item-service-gotchas), ["Item Issues Detected" root cause](../03-Transaction-API.md#item-issues-detected-popup-root-cause-and-data-fix) · **Full schema:** `GET /api/v2/definition/Item` on your tenant

Verified on a 26.1.6004.0 test tenant (December 2026). Every result below was read back from `inventory_supplier`.

## Prerequisites

- The supplier is already on the item. **Keyed on a supplier the item does not carry, the save adds that supplier** (see [Gotchas](#gotchas)), so check `inventory_supplier` first. The example below refuses an unknown supplier.
- OData read access to `inv_mast` and `inventory_supplier` for the check and the read-back.

## Payload

The Item window shows suppliers in two places. The Supplier List (`TABPAGE_6.tp_6_dw_6`, a `List` keyed `supplier_id`) selects the row. The Supplier Detail tab (`TABPAGE_7.tp_7_dw_7`, a `Form`) then edits the selected row, so it carries no keys and no `supplier_id`:

```json
{
    "Name": "Item",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["item_id"],
              "Rows": [{ "Edits": [ {"Name": "item_id", "Value": "WIDGET-001"} ] }] },
            { "Name": "TABPAGE_6.tp_6_dw_6", "Type": "List", "Keys": ["supplier_id"],
              "Rows": [{ "Edits": [ {"Name": "supplier_id", "Value": "10050"} ] }] },
            { "Name": "TABPAGE_7.tp_7_dw_7", "Type": "Form", "Keys": [],
              "Rows": [{ "Edits": [ {"Name": "cost", "Value": "12.50"} ] }] }
        ]
    }]
}
```

To change several suppliers, send one transaction per supplier. Several transactions can go in one POST.

## Complete example

Dry run by default: it prints the payload and the item's supplier rows. With `--execute` it writes the cost, then confirms that the cost landed and that no other supplier's cost changed.

<!-- tabs -->
```python
"""Set one supplier's cost on an item (Item window, Supplier Detail tab), then read every supplier row back.

    python set_supplier_cost.py [ITEM_ID SUPPLIER_ID COST] [--execute]

Without --execute it prints the payload and the current rows, and writes nothing.
The supplier must already be on the item: a supplier_id the item does not carry is
INSERTED as a new supplier row, so the program refuses one.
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
SUPPLIER_ID = "10050"                     # a supplier already on the item
COST = "12.50"                            # the new inventory_supplier.cost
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


def supplier_rows(client: httpx.Client, item_id: str) -> dict[int, dict]:
    """The item's live supplier rows, keyed by supplier_id."""
    quoted = item_id.replace("'", "''")
    items = odata(client, "inv_mast", f"item_id eq '{quoted}'", "inv_mast_uid,item_id")
    if not items:
        sys.exit(f"Item {item_id} not found")
    rows = odata(client, "inventory_supplier",
                 f"inv_mast_uid eq {items[0]['inv_mast_uid']} and delete_flag eq 'N'",
                 "supplier_id,division_id,cost,list_price,last_maintained_by,date_last_modified")
    return {int(row["supplier_id"]): row for row in rows}


def element(name: str, element_type: str, keys: list[str], edits: dict[str, str]) -> dict:
    """One DataElement with one row."""
    return {"Name": name, "Type": element_type, "Keys": keys,
            "Rows": [{"Edits": [{"Name": k, "Value": v} for k, v in edits.items()],
                      "RelativeDateEdits": []}]}


def build_payload(item_id: str, supplier_id: str, cost: str) -> dict:
    """Item header -> select the supplier row -> Supplier Detail cost. One supplier per transaction."""
    return {
        "Name": "Item",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                element("TABPAGE_1.tp_1_dw_1", "Form", ["item_id"], {"item_id": item_id}),
                # Supplier List: selects the row. Keyed on a supplier the item does not
                # carry, this row is INSERTED -- check the supplier first.
                element("TABPAGE_6.tp_6_dw_6", "List", ["supplier_id"], {"supplier_id": supplier_id}),
                # Supplier Detail: edits the selected row. No keys, no supplier_id
                # (supplier_id here is "Column is disabled").
                element("TABPAGE_7.tp_7_dw_7", "Form", [], {"cost": cost}),
            ],
        }],
    }


def main() -> None:
    """Check the supplier, write the cost, and read all supplier rows back."""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args and len(args) != 3:
        sys.exit("Pass ITEM_ID SUPPLIER_ID COST, or nothing to use the constants")
    item_id, supplier_id, cost = args if args else (ITEM_ID, SUPPLIER_ID, COST)
    execute = EXECUTE or "--execute" in sys.argv
    if not supplier_id.isdigit():
        sys.exit("SUPPLIER_ID must be digits")
    float(cost)  # refuse a cost that is not a number before anything is sent

    with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
        token = get_token(client)
        ui_server = get_ui_server(client, token)
        client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json"})

        before = supplier_rows(client, item_id)
        for sid, row in before.items():
            print(f"  before: supplier {sid} cost={row['cost']}")
        if int(supplier_id) not in before:
            sys.exit(f"Supplier {supplier_id} is not on item {item_id}; the save would add it")

        payload = build_payload(item_id, supplier_id, cost)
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
            sys.exit("The save failed -- nothing was written")

        after = supplier_rows(client, item_id)
        for sid, row in after.items():
            print(f"  after:  supplier {sid} cost={row['cost']}")
        if abs(float(after[int(supplier_id)]["cost"]) - float(cost)) > 1e-9:
            sys.exit("The cost did not land")
        changed = [sid for sid in before
                   if sid != int(supplier_id) and float(before[sid]["cost"]) != float(after[sid]["cost"])]
        if changed:
            sys.exit(f"Other supplier rows changed: {changed}")
        print("OK")


if __name__ == "__main__":
    main()
```

```csharp
// Set one supplier's cost on an item (Item window, Supplier Detail tab), then read
// every supplier row back.
//   dotnet run -- [ITEM_ID SUPPLIER_ID COST] [--execute]
// Without --execute it prints the payload and the current rows, and writes nothing.
// The supplier must already be on the item: a supplier_id the item does not carry is
// INSERTED as a new supplier row, so the program refuses one.
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string DefaultItemId = "WIDGET-001";           // the item
const string DefaultSupplierId = "10050";            // a supplier already on the item
const string DefaultCost = "12.50";                  // the new inventory_supplier.cost
const bool Execute = false;                          // true writes; false is a dry run
// ---------------------------------------------------------------------------

var positional = args.Where(a => !a.StartsWith("--")).ToArray();
if (positional.Length is not (0 or 3))
{
    Console.Error.WriteLine("Pass ITEM_ID SUPPLIER_ID COST, or nothing to use the constants");
    return 1;
}
var itemId = positional.Length == 3 ? positional[0] : DefaultItemId;
var supplierId = positional.Length == 3 ? positional[1] : DefaultSupplierId;
var cost = positional.Length == 3 ? positional[2] : DefaultCost;
var execute = Execute || args.Contains("--execute");
if (!supplierId.All(char.IsDigit) || !decimal.TryParse(cost, NumberStyles.Number, CultureInfo.InvariantCulture, out var costValue))
{
    Console.Error.WriteLine("SUPPLIER_ID must be digits and COST a number");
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

var before = await SupplierRowsAsync(client, itemId);
foreach (var (sid, rowCost) in before) Console.WriteLine($"  before: supplier {sid} cost={rowCost}");
if (!before.ContainsKey(supplierId))
{
    Console.Error.WriteLine($"Supplier {supplierId} is not on item {itemId}; the save would add it");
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

var payload = new
{
    Name = "Item",
    UseCodeValues = false,
    Transactions = new object[]
    {
        new
        {
            Status = "New",
            DataElements = new[]
            {
                Element("TABPAGE_1.tp_1_dw_1", "Form", new[] { "item_id" }, ("item_id", itemId)),
                // Supplier List: selects the row. Keyed on a supplier the item does not
                // carry, this row is INSERTED -- check the supplier first.
                Element("TABPAGE_6.tp_6_dw_6", "List", new[] { "supplier_id" }, ("supplier_id", supplierId)),
                // Supplier Detail: edits the selected row. No keys, no supplier_id
                // (supplier_id here is "Column is disabled").
                Element("TABPAGE_7.tp_7_dw_7", "Form", Array.Empty<string>(), ("cost", cost)),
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
    Console.Error.WriteLine("The save failed -- nothing was written");
    return 1;
}

var after = await SupplierRowsAsync(client, itemId);
foreach (var (sid, rowCost) in after) Console.WriteLine($"  after:  supplier {sid} cost={rowCost}");
if (after[supplierId] != costValue)
{
    Console.Error.WriteLine("The cost did not land");
    return 1;
}
var changed = before.Keys.Where(s => s != supplierId && before[s] != after[s]).ToList();
if (changed.Count > 0)
{
    Console.Error.WriteLine($"Other supplier rows changed: {string.Join(", ", changed)}");
    return 1;
}
Console.WriteLine("OK");
return 0;

// --- helpers ---------------------------------------------------------------

// The item's live supplier rows: supplier_id -> cost.
static async Task<SortedDictionary<string, decimal>> SupplierRowsAsync(HttpClient client, string itemId)
{
    var items = await ODataAsync(client, "inv_mast", $"item_id eq '{itemId.Replace("'", "''")}'", "inv_mast_uid");
    if (items.Count == 0) throw new InvalidOperationException($"Item {itemId} not found");
    var uid = items[0].GetProperty("inv_mast_uid").ToString();
    var rows = await ODataAsync(client, "inventory_supplier",
        $"inv_mast_uid eq {uid} and delete_flag eq 'N'", "supplier_id,cost");
    var map = new SortedDictionary<string, decimal>();
    foreach (var row in rows)
        map[row.GetProperty("supplier_id").ToString()] = row.GetProperty("cost").GetDecimal();
    return map;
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
```
<!-- /tabs -->

## Gotchas

- **A supplier the item does not carry is added, not refused.** `TABPAGE_6.tp_6_dw_6` follows the [upsert rule](../03-Transaction-API.md#upsert-semantics-keyed-rows-insert-when-absent): keyed on a supplier with no row on the item, the save inserted a new `inventory_supplier` row with the cost sent, and reported `Succeeded: 1`. Setting `delete_flag` `ON` on that `TABPAGE_6.tp_6_dw_6` row removed it again (a soft delete: `delete_flag` `Y`).
- **One supplier per transaction.** A transaction with three rows in each of the two elements reported `Succeeded: 1` and changed one cost, the last row's. Three transactions in one POST, one supplier each, changed all three.
- **`supplier_id` on the Supplier Detail tab is disabled.** `Keys: ["supplier_id"]` with `supplier_id` in the `TABPAGE_7.tp_7_dw_7` edits fails with *"Column is disabled: supplier_id"*. `IgnoreDisabled: true` gets past that error, and it is [the flag whose success proves nothing](../14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing). Leave the field out instead.
- **The save stamps every supplier row.** `last_maintained_by` and `date_last_modified` changed on all of the item's supplier rows, not only the edited one. Compare costs, not timestamps, to see what changed.
- **A cost of 0 can trip "Item Issues Detected".** That popup is a site [DynaChange rule](../03-Transaction-API.md#item-issues-detected-popup-root-cause-and-data-fix) that runs on every Item save, and a zero cost is one of its known triggers. The Transaction API cannot answer it; the [Interactive fallback](../04-Interactive-API.md#worked-example-item-issues-detected-rule-callback) can. On the test tenant, a consumer-key token with no username saved a cost of 0 with no prompt. The rule did not run for that identity. A user-login run could not be made the same day, because the tenant's rule service was failing every Item save for user logins.

## Verify

```http
GET /odataservice/odata/table/inv_mast?$filter=item_id eq 'WIDGET-001'&$select=inv_mast_uid
GET /odataservice/odata/table/inventory_supplier?$filter=inv_mast_uid eq {uid} and delete_flag eq 'N'&$select=supplier_id,cost
```

The edited supplier shows the new cost and the other suppliers keep theirs.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — the Supplier List / Supplier Detail path and the one-supplier-per-transaction rule, from production work (November–December 2026). Re-verified here on 26.1.6004.0, where the multi-row transaction changed the last row rather than the first, and where the insert of an unknown supplier and the disabled `supplier_id` were found. Both examples ran on the test tenant with a consumer-key token.
