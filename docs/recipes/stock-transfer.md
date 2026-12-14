# Move Stock Between Locations with a Transfer

Create a transfer, print it, ship it, print its packing list, and receive it, all through the API. The stock leaves the source location and lands in the destination's primary bin.

**API:** Transaction + PDF reports · **Services:** `Transfer`, `m_transferforms`, `TransferShipping`, `m_transferpackinglist`, `TransferReceipt` · **Deep dive:** [PDF Report Generation](../03-Transaction-API.md#pdf-report-generation), [Response Format](../03-Transaction-API.md#response-format) · **Full schema:** `GET /api/v2/definition/{service}` on your tenant

Verified on a 26.1.6004.0 test tenant (December 2026), with a password login, on two-line transfers between two bin-tracked locations. Every result below was read back from `transfer_hdr`, `transfer_line`, `transfer_shipment_hdr`, `inventory_receipts_hdr` and `inv_loc`.

## Prerequisites

- The items are stocked at both locations, with free stock at the source.
- Each item's primary bin at the destination (`inv_loc.primary_bin`) is a bin that is not put-locked. The receipt puts the stock there, and a put-locked bin fails it (see [Receiving](#5-receive-it)).
- Your company ID for the two reports.

## The steps

| Step | Service | Endpoint | What it changes |
|---|---|---|---|
| 1. Create | `Transfer` | `/api/v2/transaction` | New transfer, approved. Source `qty_allocated` and destination `qty_in_transit` go up |
| 2. Print | `m_transferforms` | `/api/v2/process/pdfreport` | One PDF per unprinted transfer at the location; each is marked `printed` = `Y` |
| 3. Ship | `TransferShipping` | `/api/v2/transaction` | New shipment with the tracking number; `shipped_flag` = `Y` |
| 4. Packing list | `m_transferpackinglist` | `/api/v2/process/pdfreport` | Nothing; returns one PDF |
| 5. Receive | `TransferReceipt` | `/api/v2/transaction` | New receipt; stock moves from source on-hand to the destination's primary bin; the transfer is complete |

### 1. Create it

```json
{
    "Name": "Transfer",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
              "Rows": [{ "Edits": [ {"Name": "from_location_id", "Value": "10"},
                                    {"Name": "to_location_id", "Value": "20"},
                                    {"Name": "planned_recpt_date", "Value": "12/18/2026"},
                                    {"Name": "approved", "Value": "ON"} ] }] },
            { "Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": [],
              "Rows": [{ "Edits": [ {"Name": "item_id", "Value": "WIDGET-001"},
                                    {"Name": "units_requested", "Value": "2"} ] },
                       { "Edits": [ {"Name": "item_id", "Value": "WIDGET-002"},
                                    {"Name": "units_requested", "Value": "3"} ] }] }
        ]
    }]
}
```

The new `transfer_no` comes back in the response's `TABPAGE_1.tp_1_dw_1` edits. `units_requested` fills `transfer_line.units_requested`, `unit_quantity` and `qty_to_transfer`. Sending `unit_quantity` instead fails with *"Column is disabled: unit_quantity"*, and nothing is created.

The save allocates the stock at the source (`inv_loc.qty_allocated` up by each line's quantity) and shows it in transit at the destination (`qty_in_transit` up). On-hand does not change yet.

### 2. Print it

`m_transferforms` runs on `/api/v2/process/pdfreport` with one criteria element:

```json
{ "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
  "Rows": [{ "Edits": [ {"Name": "company_id", "Value": "ACME"},
                        {"Name": "location_id", "Value": "10"},
                        {"Name": "print_qty", "Value": "1"} ] }] }
```

**The report has no transfer-number criteria.** It prints every unprinted transfer whose source is `location_id`: a run with two unprinted transfers at the location returned two PDFs and marked both printed. Each PDF's `FileName` is `TR<nnn> TRANSFER.pdf`, where `<nnn>` is a document counter, not the transfer number. The print sets `transfer_hdr.printed` to `Y` with `printed_date`, and writes one `document_line_bin` row (`document_type` `TS`) per line with the source bin. A run with nothing left to print returned HTTP 200 and an empty list. Narrowing by date with `beg_sch_transfer_date` failed with HTTP 400 *"... Column is disabled: beg_sch_transfer_date"*.

The example below refuses to print when another unprinted transfer is waiting at the same location.

### 3. Ship it

```json
{ "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
  "Rows": [{ "Edits": [ {"Name": "transfer_no", "Value": "1000123"},
                        {"Name": "carrier_tracking_no", "Value": "TRK-0001"},
                        {"Name": "print_packing_list", "Value": "OFF"} ] }] }
```

With no line rows, every line ships its full quantity: `transfer_line.qty_transferred` = `qty_to_transfer`, and `transfer_hdr.shipped_flag` = `Y`. The response carries the new `transfer_shipment_no`; the tracking number is stored on `transfer_shipment_hdr.carrier_tracking_no`. `period` and `year_for_period` defaulted from the ship date, and the planned receipt date from the transfer. On-hand at the source does not change until the receipt.

**An unprinted transfer cannot ship:** *"This transfer has to be printed first. DataElement: tp_1_dw_1, Column: transfer_no, Value: 1000123"*.

### 4. Print the packing list

`m_transferpackinglist` runs on `/api/v2/process/pdfreport`. Its element is `CRITERIA.criteria` with `company_id`, `beg_transfer_no`, `end_transfer_no`, `beg_transfer_shipment_no`, `end_transfer_shipment_no` and `print_quantity`. It returned one PDF, `TPL<nnn> TRANSFER_SHIPMENT.pdf`, showing the transfer, shipment and tracking numbers, and wrote nothing.

### 5. Receive it

```json
{
    "Name": "TransferReceipt",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            { "Name": "TABPAGE_1.tp_1_dw_transfer", "Type": "Form", "Keys": [],
              "Rows": [{ "Edits": [ {"Name": "transfer_no", "Value": "1000123"} ] }] },
            { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
              "Rows": [{ "Edits": [ {"Name": "approved", "Value": "ON"} ] }] }
        ]
    }]
}
```

With no line rows, everything shipped is received. The response carries the `receipt_number`. The receipt is an `inventory_receipts_hdr` row with `receipt_type` `T` and the shipment number in `po_number`; `period` and `year_for_period` defaulted from the date, and `external_reference_no` on `TABPAGE_1.tp_1_dw_1` is stored when you send it. The transfer turns `complete_flag` = `Y`, the source's on-hand and allocation go down, the destination's on-hand goes up and its in-transit returns to 0, and the stock lands in each item's primary bin at the destination.

**A put-locked primary bin fails the receipt.** *"The bin quantity entered does not equal the received quantity for an item."* The transaction fails and nothing is received. On the test tenant this came from two put-locked bins, and the same payload with `allocate` = `Receive Only` on `TABPAGE_1.tp_1_dw_transfer` failed the same way. To recover, set the item's primary bin at the destination to an unlocked bin ([set-primary-bin-supplier](set-primary-bin-supplier.md)) and send the same receipt again: it passed, into the new bin, and completed the transfer. One earlier receipt the same day did pass into one of those bins; that was seen once and not reproduced. Treat a put-locked primary bin as a failure.

## Complete example

One program, one command per step. Without `--execute` each command prints its payload and writes nothing:

```text
python stock_transfer.py create 10 20 WIDGET-001 2 WIDGET-002 3 --execute
python stock_transfer.py print 1000123 --execute
python stock_transfer.py ship 1000123 TRK-0001 --execute
python stock_transfer.py packinglist 1000123 --execute
python stock_transfer.py receive 1000123 --execute
```

<!-- tabs -->
```python
"""Move stock between locations with a transfer: create it, print it, ship it, print the
packing list, and receive it. Each step is its own command, because in a warehouse they
happen at different times.

    python stock_transfer.py create FROM_LOC TO_LOC ITEM_ID QTY [ITEM_ID QTY ...] [--execute]
    python stock_transfer.py print TRANSFER_NO [--execute]
    python stock_transfer.py ship TRANSFER_NO TRACKING_NO [--execute]
    python stock_transfer.py packinglist TRANSFER_NO [--execute]
    python stock_transfer.py receive TRANSFER_NO [--execute]

Without --execute each command prints its payload and writes nothing. PDFs are saved in
the current folder. Printing prints EVERY unprinted transfer at the transfer's source
location, so the print command refuses when another one is waiting.
"""
import base64
import json
import re
import sys

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"                       # your company ID (the print criteria need it)
RECEIVE_DATE = "12/18/2026"               # the transfer's planned receipt date, MM/DD/YYYY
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


def element(name: str, keys: list[str], *rows: dict[str, str], element_type: str = "Form") -> dict:
    """One DataElement; each dict is a row."""
    return {"Name": name, "Type": element_type, "Keys": keys,
            "Rows": [{"Edits": [{"Name": k, "Value": v} for k, v in row.items()], "RelativeDateEdits": []}
                     for row in rows]}


def payload(service: str, *elements: dict) -> dict:
    return {"Name": service, "UseCodeValues": False,
            "Transactions": [{"Status": "New", "DataElements": list(elements)}]}


def returned(result: dict, field: str) -> str:
    """A value the save wrote back into the response (transfer_no, receipt_number, ...)."""
    for txn in result["Results"]["Transactions"]:
        for de in txn.get("DataElements") or []:
            for row in de.get("Rows") or []:
                for edit in row.get("Edits") or []:
                    if edit.get("Name") == field and edit.get("Value"):
                        return str(edit["Value"])
    return ""


def post(client: httpx.Client, url: str, body: dict) -> dict:
    """POST a transaction; stop on any failure. HTTP 200 does not mean the write succeeded."""
    r = client.post(url, json=body)
    r.raise_for_status()
    result = r.json()
    print("Summary:", result.get("Summary"))
    for message in result.get("Messages") or []:
        print("  Message:", message)
    if result["Summary"]["Failed"] or not result["Summary"]["Succeeded"]:
        sys.exit("Failed -- nothing was written")
    return result


def report(client: httpx.Client, url: str, body: dict, prefix: str) -> list[str]:
    """Run a report on /process/pdfreport and save each PDF it returns."""
    r = client.post(url, json=body)
    if r.status_code != 200:
        sys.exit(f"HTTP {r.status_code}: {r.text[:300]}")
    saved = []
    for doc in r.json() or []:  # an empty list means nothing was printed
        if not doc.get("DocumentData"):
            continue
        name = f"{prefix}-{doc.get('FileName', 'document.pdf')}".replace(" ", "_")
        with open(name, "wb") as handle:
            handle.write(base64.b64decode(doc["DocumentData"]))
        saved.append(name)
    return saved


def header(client: httpx.Client, transfer_no: str) -> dict:
    """The transfer header; stops when there is none."""
    found = odata(client, "transfer_hdr", f"transfer_no eq {transfer_no}",
                  "transfer_no,from_location_id,to_location_id,approved,printed,shipped_flag,complete_flag,delete_flag")
    if not found:
        sys.exit(f"Transfer {transfer_no} not found")
    print("  transfer_hdr:", found[0])
    return found[0]


def stock(client: httpx.Client, transfer_no: str, h: dict) -> None:
    """Each line and its item's on-hand, allocated and in-transit at both locations."""
    lines = odata(client, "transfer_line", f"transfer_no eq {transfer_no} and delete_flag eq 'N'",
                  "line_no,inv_mast_uid,qty_to_transfer,qty_transferred,qty_received")
    for line in lines:
        print("  transfer_line:", line)
        for loc in (h["from_location_id"], h["to_location_id"]):
            for row in odata(client, "inv_loc", f"inv_mast_uid eq {line['inv_mast_uid']} and location_id eq {loc}",
                             "location_id,qty_on_hand,qty_allocated,qty_in_transit,primary_bin"):
                print("    inv_loc:", row)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    execute = EXECUTE or "--execute" in sys.argv
    command = args[0] if args else ""
    counts = {"create": None, "print": 2, "ship": 3, "packinglist": 2, "receive": 2}
    if command not in counts or (counts[command] and len(args) != counts[command]) \
            or (command == "create" and (len(args) < 5 or len(args) % 2 == 0)):
        sys.exit(__doc__)
    numbers = args[1:3] if command == "create" else args[1:2]
    if not all(n.isdigit() for n in numbers):  # they go into an OData filter
        sys.exit("Locations and transfer numbers must be digits")

    with httpx.Client(verify=VERIFY_SSL, timeout=180, follow_redirects=True) as client:
        token = get_token(client)
        ui_server = get_ui_server(client, token)
        client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json",
                               "Content-Type": "application/json"})
        transaction_url = f"{ui_server}/api/v2/transaction"
        report_url = f"{ui_server}/api/v2/process/pdfreport"

        if command == "create":
            from_loc, to_loc = args[1], args[2]
            # units_requested, not unit_quantity (which is "Column is disabled").
            lines = [{"item_id": args[i].upper(), "units_requested": args[i + 1]} for i in range(3, len(args), 2)]
            body = payload("Transfer",
                           element("TABPAGE_1.tp_1_dw_1", [], {"from_location_id": from_loc, "to_location_id": to_loc,
                                                               "planned_recpt_date": RECEIVE_DATE, "approved": "ON"}),
                           element("TABPAGE_17.tp_17_dw_17", [], *lines, element_type="List"))
            if not execute:
                print(json.dumps(body, indent=2))
                print("Dry run: nothing written (pass --execute)")
                return
            transfer_no = returned(post(client, transaction_url, body), "transfer_no")
            print(f"Created transfer {transfer_no}")
            stock(client, transfer_no, header(client, transfer_no))
            return

        transfer_no = args[1]
        h = header(client, transfer_no)
        if h["delete_flag"] == "Y" or h["complete_flag"] == "Y":
            sys.exit("The transfer is deleted or complete")

        if command == "print":
            # m_transferforms has no transfer number: it prints every unprinted transfer at the
            # location. Refuse when another one would print too.
            waiting = odata(client, "transfer_hdr",
                            f"from_location_id eq {h['from_location_id']} and printed eq 'N' "
                            f"and complete_flag eq 'N' and delete_flag eq 'N'", "transfer_no")
            others = [str(w["transfer_no"]) for w in waiting if str(w["transfer_no"]) != transfer_no]
            if h["printed"] == "Y":
                sys.exit("The transfer is already printed")
            if others:
                sys.exit(f"Printing would also print transfers {others} at location {h['from_location_id']}")
            body = {"Name": "m_transferforms", "UseCodeValues": False, "Transactions": [{"Status": "New", "DataElements": [
                element("TABPAGE_1.tp_1_dw_1", [], {"company_id": COMPANY_ID,
                                                    "location_id": str(h["from_location_id"]), "print_qty": "1"})]}]}
            if not execute:
                print(json.dumps(body, indent=2))
                print("Dry run: nothing printed (pass --execute)")
                return
            print("Saved:", report(client, report_url, body, f"transfer-{transfer_no}"))
            header(client, transfer_no)

        elif command == "ship":
            if h["printed"] != "Y":
                sys.exit("Print the transfer first: shipping refuses an unprinted transfer")
            if h["shipped_flag"] == "Y":
                sys.exit("The transfer has already shipped")
            # No line rows: every line ships its full quantity. The period and year default
            # from today's date, and the planned receipt date from the transfer.
            body = payload("TransferShipping",
                           element("TABPAGE_1.tp_1_dw_1", [], {"transfer_no": transfer_no, "carrier_tracking_no": args[2],
                                                               "print_packing_list": "OFF"}))
            if not execute:
                print(json.dumps(body, indent=2))
                print("Dry run: nothing written (pass --execute)")
                return
            shipment = returned(post(client, transaction_url, body), "transfer_shipment_no")
            print(f"Shipment {shipment}")
            stock(client, transfer_no, header(client, transfer_no))

        elif command == "packinglist":
            shipments = odata(client, "transfer_shipment_hdr", f"transfer_no eq {transfer_no}",
                              "transfer_shipment_no,carrier_tracking_no")
            if not shipments:
                sys.exit("The transfer has no shipment")
            shipment = str(shipments[-1]["transfer_shipment_no"])
            body = {"Name": "m_transferpackinglist", "UseCodeValues": False, "Transactions": [{"Status": "New", "DataElements": [
                element("CRITERIA.criteria", [], {"company_id": COMPANY_ID,
                                                  "beg_transfer_no": transfer_no, "end_transfer_no": transfer_no,
                                                  "beg_transfer_shipment_no": shipment, "end_transfer_shipment_no": shipment,
                                                  "print_quantity": "1"})]}]}
            if not execute:
                print(json.dumps(body, indent=2))
                print("Dry run: nothing printed (pass --execute)")
                return
            print("Saved:", report(client, report_url, body, f"packing-list-{transfer_no}"))

        else:  # receive
            if h["shipped_flag"] != "Y":
                sys.exit("The transfer has not shipped")
            # No line rows: every shipped line is received, into the destination's primary bin.
            body = payload("TransferReceipt",
                           element("TABPAGE_1.tp_1_dw_transfer", [], {"transfer_no": transfer_no}),
                           element("TABPAGE_1.tp_1_dw_1", [], {"approved": "ON"}))
            if not execute:
                print(json.dumps(body, indent=2))
                print("Dry run: nothing written (pass --execute)")
                return
            receipt = returned(post(client, transaction_url, body), "receipt_number")
            print(f"Receipt {receipt}")
            stock(client, transfer_no, header(client, transfer_no))


if __name__ == "__main__":
    main()
```

```csharp
// Move stock between locations with a transfer: create it, print it, ship it, print the
// packing list, and receive it. Each step is its own command, because in a warehouse they
// happen at different times.
//
//   dotnet run -- create FROM_LOC TO_LOC ITEM_ID QTY [ITEM_ID QTY ...] [--execute]
//   dotnet run -- print TRANSFER_NO [--execute]
//   dotnet run -- ship TRANSFER_NO TRACKING_NO [--execute]
//   dotnet run -- packinglist TRANSFER_NO [--execute]
//   dotnet run -- receive TRANSFER_NO [--execute]
//
// Without --execute each command prints its payload and writes nothing. PDFs are saved in
// the current folder. Printing prints EVERY unprinted transfer at the transfer's source
// location, so the print command refuses when another one is waiting.
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CompanyId = "ACME";                     // your company ID (the print criteria need it)
const string ReceiveDate = "12/18/2026";             // the transfer's planned receipt date, MM/DD/YYYY
bool execute = false;                                // true writes; false is a dry run
// ---------------------------------------------------------------------------

const string Usage = "create FROM_LOC TO_LOC ITEM_ID QTY [ITEM_ID QTY ...] | print N | ship N TRACKING_NO | packinglist N | receive N  [--execute]";
var rest = new List<string>();
foreach (var arg in args)
{
    if (arg == "--execute") execute = true;
    else rest.Add(arg);
}
var command = rest.Count > 0 ? rest[0] : "";
var expected = new Dictionary<string, int> { ["print"] = 2, ["ship"] = 3, ["packinglist"] = 2, ["receive"] = 2 };
if (!(command == "create" && rest.Count >= 5 && rest.Count % 2 == 1)
    && !(expected.TryGetValue(command, out var n) && rest.Count == n))
{ Console.WriteLine(Usage); return 1; }
var numbers = command == "create" ? rest.Skip(1).Take(2) : rest.Skip(1).Take(1);
if (numbers.Any(v => v.Length == 0 || !v.All(char.IsAsciiDigit)))   // they go into an OData filter
{ Console.WriteLine("Locations and transfer numbers must be digits"); return 1; }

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
var transactionUrl = $"{uiServer}/api/v2/transaction";
var reportUrl = $"{uiServer}/api/v2/process/pdfreport";

if (command == "create")
{
    // units_requested, not unit_quantity (which is "Column is disabled").
    var lines = new List<(string, string)[]>();
    for (var i = 3; i < rest.Count; i += 2)
        lines.Add(new[] { ("item_id", rest[i].ToUpperInvariant()), ("units_requested", rest[i + 1]) });
    var body = Payload("Transfer",
        Element("TABPAGE_1.tp_1_dw_1", "Form", new[] { ("from_location_id", rest[1]), ("to_location_id", rest[2]),
            ("planned_recpt_date", ReceiveDate), ("approved", "ON") }),
        Element("TABPAGE_17.tp_17_dw_17", "List", lines.ToArray()));
    if (!execute) return DryRun(body);
    var transferNo = Returned(await PostAsync(transactionUrl, body), "transfer_no");
    Console.WriteLine($"Created transfer {transferNo}");
    await StockAsync(transferNo, (await HeaderAsync(transferNo))!);
    return 0;
}

var number = rest[1];
var h = await HeaderAsync(number);
if (h is null) { Console.WriteLine($"Transfer {number} not found"); return 1; }
if (h["delete_flag"] == "Y" || h["complete_flag"] == "Y") { Console.WriteLine("The transfer is deleted or complete"); return 1; }

switch (command)
{
    case "print":
    {
        // m_transferforms has no transfer number: it prints every unprinted transfer at the
        // location. Refuse when another one would print too.
        if (h["printed"] == "Y") { Console.WriteLine("The transfer is already printed"); return 1; }
        var waiting = await ODataAsync(client, "transfer_hdr",
            $"from_location_id eq {h["from_location_id"]} and printed eq 'N' and complete_flag eq 'N' and delete_flag eq 'N'", "transfer_no");
        var others = waiting.Select(w => w.GetProperty("transfer_no").ToString()).Where(t => t != number).ToList();
        if (others.Count > 0) { Console.WriteLine($"Printing would also print transfers {string.Join(", ", others)} at location {h["from_location_id"]}"); return 1; }
        var body = Payload("m_transferforms", Element("TABPAGE_1.tp_1_dw_1", "Form",
            new[] { ("company_id", CompanyId), ("location_id", h["from_location_id"]), ("print_qty", "1") }));
        if (!execute) return DryRun(body);
        Console.WriteLine("Saved: " + string.Join(", ", await ReportAsync(body, $"transfer-{number}")));
        await HeaderAsync(number);
        return 0;
    }
    case "ship":
    {
        if (h["printed"] != "Y") { Console.WriteLine("Print the transfer first: shipping refuses an unprinted transfer"); return 1; }
        if (h["shipped_flag"] == "Y") { Console.WriteLine("The transfer has already shipped"); return 1; }
        // No line rows: every line ships its full quantity. The period and year default
        // from today's date, and the planned receipt date from the transfer.
        var body = Payload("TransferShipping", Element("TABPAGE_1.tp_1_dw_1", "Form",
            new[] { ("transfer_no", number), ("carrier_tracking_no", rest[2]), ("print_packing_list", "OFF") }));
        if (!execute) return DryRun(body);
        Console.WriteLine($"Shipment {Returned(await PostAsync(transactionUrl, body), "transfer_shipment_no")}");
        await StockAsync(number, (await HeaderAsync(number))!);
        return 0;
    }
    case "packinglist":
    {
        var shipments = await ODataAsync(client, "transfer_shipment_hdr", $"transfer_no eq {number}", "transfer_shipment_no");
        if (shipments.Count == 0) { Console.WriteLine("The transfer has no shipment"); return 1; }
        var shipment = shipments[^1].GetProperty("transfer_shipment_no").ToString();
        var body = Payload("m_transferpackinglist", Element("CRITERIA.criteria", "Form",
            new[] { ("company_id", CompanyId), ("beg_transfer_no", number), ("end_transfer_no", number),
                    ("beg_transfer_shipment_no", shipment), ("end_transfer_shipment_no", shipment), ("print_quantity", "1") }));
        if (!execute) return DryRun(body);
        Console.WriteLine("Saved: " + string.Join(", ", await ReportAsync(body, $"packing-list-{number}")));
        return 0;
    }
    default:   // receive
    {
        if (h["shipped_flag"] != "Y") { Console.WriteLine("The transfer has not shipped"); return 1; }
        // No line rows: every shipped line is received, into the destination's primary bin.
        var body = Payload("TransferReceipt",
            Element("TABPAGE_1.tp_1_dw_transfer", "Form", new[] { ("transfer_no", number) }),
            Element("TABPAGE_1.tp_1_dw_1", "Form", new[] { ("approved", "ON") }));
        if (!execute) return DryRun(body);
        Console.WriteLine($"Receipt {Returned(await PostAsync(transactionUrl, body), "receipt_number")}");
        await StockAsync(number, (await HeaderAsync(number))!);
        return 0;
    }
}

// --- helpers ---------------------------------------------------------------

// One DataElement; each array of (field, value) pairs is a row.
static object Element(string name, string type, params (string Name, string Value)[][] rows) => new
{
    Name = name,
    Type = type,
    Keys = Array.Empty<string>(),
    Rows = rows.Select(r => new
    {
        Edits = r.Select(e => new { e.Name, e.Value }).ToArray(),
        RelativeDateEdits = Array.Empty<object>(),
    }).ToArray(),
};

static object Payload(string service, params object[] elements) => new
{
    Name = service,
    UseCodeValues = false,
    Transactions = new[] { new { Status = "New", DataElements = elements } },
};

static int DryRun(object body)
{
    Console.WriteLine(JsonSerializer.Serialize(body, new JsonSerializerOptions { WriteIndented = true }));
    Console.WriteLine("Dry run: nothing written (pass --execute)");
    return 0;
}

// A value the save wrote back into the response (transfer_no, receipt_number, ...).
static string Returned(JsonElement result, string field)
{
    static IEnumerable<JsonElement> Items(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var a) && a.ValueKind == JsonValueKind.Array
            ? a.EnumerateArray() : Enumerable.Empty<JsonElement>();
    var results = result.TryGetProperty("Results", out var r) ? r : default;
    foreach (var txn in Items(results, "Transactions"))
        foreach (var de in Items(txn, "DataElements"))
            foreach (var row in Items(de, "Rows"))
                foreach (var edit in Items(row, "Edits"))
                    if (edit.TryGetProperty("Name", out var n) && n.GetString() == field
                        && edit.TryGetProperty("Value", out var v) && v.ToString().Length > 0)
                        return v.ToString();
    return "";
}

// POST a transaction; stop on any failure. HTTP 200 does not mean the write succeeded.
async Task<JsonElement> PostAsync(string url, object body)
{
    using var response = await client.PostAsync(url,
        new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"));
    response.EnsureSuccessStatusCode();
    var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync()).RootElement.Clone();
    var summary = result.GetProperty("Summary");
    Console.WriteLine($"Summary: {summary}");
    if (result.TryGetProperty("Messages", out var messages) && messages.ValueKind == JsonValueKind.Array)
        foreach (var m in messages.EnumerateArray()) Console.WriteLine($"  Message: {m}");
    if (summary.GetProperty("Failed").GetInt32() > 0 || summary.GetProperty("Succeeded").GetInt32() == 0)
        throw new InvalidOperationException("Failed -- nothing was written");
    return result;
}

// Run a report on /process/pdfreport and save each PDF it returns.
async Task<List<string>> ReportAsync(object body, string prefix)
{
    using var response = await client.PostAsync(reportUrl,
        new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"));
    var text = await response.Content.ReadAsStringAsync();
    if (!response.IsSuccessStatusCode)
        throw new InvalidOperationException($"HTTP {(int)response.StatusCode}: {text[..Math.Min(300, text.Length)]}");
    var saved = new List<string>();
    foreach (var doc in JsonDocument.Parse(text).RootElement.EnumerateArray())   // an empty list means nothing was printed
    {
        if (!doc.TryGetProperty("DocumentData", out var data) || data.ValueKind != JsonValueKind.String) continue;
        var fileName = doc.TryGetProperty("FileName", out var f) ? f.GetString() : "document.pdf";
        var name = $"{prefix}-{fileName}".Replace(' ', '_');
        await File.WriteAllBytesAsync(name, Convert.FromBase64String(data.GetString()!));
        saved.Add(name);
    }
    return saved;
}

// The transfer header as strings; null when there is none.
async Task<Dictionary<string, string>?> HeaderAsync(string transferNo)
{
    var found = await ODataAsync(client, "transfer_hdr", $"transfer_no eq {transferNo}",
        "transfer_no,from_location_id,to_location_id,approved,printed,shipped_flag,complete_flag,delete_flag");
    if (found.Count == 0) return null;
    var row = found[0].EnumerateObject().ToDictionary(p => p.Name, p => p.Value.ToString());
    Console.WriteLine("  transfer_hdr: " + string.Join(", ", row.Select(p => $"{p.Key}={p.Value}")));
    return row;
}

// Each line and its item's on-hand, allocated and in-transit at both locations.
async Task StockAsync(string transferNo, Dictionary<string, string> header)
{
    var lines = await ODataAsync(client, "transfer_line", $"transfer_no eq {transferNo} and delete_flag eq 'N'",
        "line_no,inv_mast_uid,qty_to_transfer,qty_transferred,qty_received");
    foreach (var line in lines)
    {
        Console.WriteLine($"  transfer_line: {line}");
        foreach (var loc in new[] { header["from_location_id"], header["to_location_id"] })
            foreach (var row in await ODataAsync(client, "inv_loc",
                         $"inv_mast_uid eq {line.GetProperty("inv_mast_uid")} and location_id eq {loc}",
                         "location_id,qty_on_hand,qty_allocated,qty_in_transit,primary_bin"))
                Console.WriteLine($"    inv_loc: {row}");
    }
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

- **Printing is per location, not per transfer.** See [step 2](#2-print-it). Print a transfer soon after you create it, or another program's unprinted transfers print with it.
- **Deleting a transfer.** `Transfer` with `TABPAGE_1.tp_1_dw_1` keyed on `transfer_no` and `delete_flag` = `ON` set `delete_flag` and `complete_flag` to `Y` and released the allocation and the in-transit quantity. It was run on an unprinted, unshipped transfer.
- **The receipt follows the primary bin.** A header-only receipt does not ask for bins. Check `inv_loc.primary_bin` at the destination, and the bin's put lock, before the receipt.
- **Not tested:** partial ships or receipts with line rows, a second shipment on one transfer, lot or serial items, deleting one line.

## Verify

```text
GET /odataservice/odata/table/transfer_hdr?$filter=transfer_no eq 1000123&$select=printed,shipped_flag,complete_flag
GET /odataservice/odata/table/transfer_line?$filter=transfer_no eq 1000123&$select=line_no,qty_to_transfer,qty_transferred,qty_received
GET /odataservice/odata/table/transfer_shipment_hdr?$filter=transfer_no eq 1000123&$select=transfer_shipment_no,carrier_tracking_no
```

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — the create-print-ship-receive sequence, `units_requested`, the print-before-ship rule, the header-only ship, the put-locked bin failure and its recovery, and the packing list, from production work (November 2026). Re-verified here on 26.1.6004.0, where `period` and `year_for_period` were found to default on the ship and the receipt, and where printing was found to cover every unprinted transfer at the location.
