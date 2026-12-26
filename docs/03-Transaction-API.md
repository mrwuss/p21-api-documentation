# Transaction API

> **Disclaimer:** This is unofficial, community-created documentation for Epicor Prophet 21 APIs. It is not affiliated with, endorsed by, or supported by Epicor Software Corporation. All product names, trademarks, and registered trademarks are property of their respective owners. Use at your own risk.

> **Original source:** a large share of what this document verifies — upsert semantics and the `Keys` rules, `IgnoreDisabled`, report-service discovery, the Item window's nested location edits, the buy-side build → receive → vouch cycle — originates in [Alex Westemeier](https://github.com/AWestemeier)'s process work, re-verified here before publication. Section-level credits appear throughout.

---

## Overview

The Transaction API is a **stateless RESTful** web service for bulk data manipulation in P21. It allows creating and updating records across any P21 window without maintaining session state.

### Key Characteristics

- **Stateless** - No session management required
- **Bulk operations** - Process multiple records in single request
- **Service-based** - Each P21 window maps to a service
- **JSON or XML** - Supports both formats
- **Async support** - Long operations can run asynchronously

### When to Use

- Creating multiple records (orders, invoices, etc.)
- Bulk updates
- Automated data import
- Integration with external systems

---

## Endpoints

All Transaction API endpoints use the UI Server URL. First, obtain the UI Server URL:

```http
GET https://{hostname}/api/ui/router/v1/?urlType=external
```

Note that the no-trailing-slash form can return a 307 redirect and the response may be XML on some middleware — use the trailing-slash form (`/api/ui/router/v1/`) and follow redirects; see [00-Authentication § UI Server URL](00-Authentication.md#ui-server-url).

Then use the returned URL as base:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v2/services` | GET | List available services (transaction business objects only — all `m_*` services, reports and `m_storedprocedureexecutor` alike, are hidden from the list but still callable via `definition`/`defaults`; see [PDF Report Generation](#pdf-report-generation)) |
| `/api/v2/definition/{name}` | GET | Get service schema and template |
| `/api/v2/defaults/{name}` | GET | Get default values for a service |
| `/api/v2/basics/{name}` | GET | Abbreviated field list for a service, as a ready-to-fill payload skeleton (see note below) |
| `/api/v2/transaction/get` | POST | Retrieve existing records |
| `/api/v2/transaction` | POST | Create or update records (sync) |
| `/api/v2/transaction/async` | POST | Async create/update (returns RequestId) |
| `/api/v2/transaction/async/callback` | POST | Async with callback URL |
| `/api/v2/transaction/async?id={id}` | GET | Check async request status |
| `/api/v2/commands` | POST | Process special commands (see [Commands Endpoint](#commands-endpoint)) |
| `/api/v2/process/pdfreport` | POST | Generate PDF reports (see [PDF Report Generation](#pdf-report-generation)) |

> **The three discovery endpoints, and which one answers your question.** `definition`, `defaults` and `basics` take the same `{service_name}` path segment and are the routine way to learn a window's shape without opening P21. Between them: **`definition`** returns the full schema — every DataElement, field, `DataType`, `KeyFields`, and the accepted values for dropdown/code fields, which is where valid values for site-specific fields such as `carrier_id` come from (see [Get Service Definition](#get-service-definition)); **`defaults`** returns the service's default values and a payload template you can fill in and post back; **`basics`** returns the same element list carrying only each element's headline fields, already shaped as a `Status: "New"` TransactionSet with `Keys` prefilled from the element's `KeyFields` and `IgnoreIfEmpty: true` on every edit — fill in the values and POST it. The abbreviation is severe and that is the point: on `Order` all three return the same **102** elements, but `basics` carries **103** fields against `definition`/`defaults`' **1,266**.
>
> The community session's warning about `basics` holds in both directions, so treat it as a starting point rather than a contract — verified on 26.1 with `Order`:
>
> - **It omits fields you need.** Its header element lists `order_no`, `sales_loc_id`, `contact_id`, `po_no`, `order_date`, `company_id`, `taker`, `requested_date` — but a create also needs `customer_id`, `source_loc_id` and `ship_to_id`, none of which appear. Omitting `ship_to_id` fails the save with the unattributed message `This column is required.` (no column named).
>
> - **It includes fields you cannot write.** `company_id` is in that same list and is refused on save with `Column is disabled: company_id`.
>
> `basics` also answers for **report services** (`m_*`) — and there it shines: a report window carries only a handful of criteria fields, so `basics` returns a ready-to-fill criteria skeleton in a few hundred bytes (`m_picktickets`: 601 bytes against `definition`'s 15.8 KB), the API-side equivalent of reading the criteria names out of *SQL Help* (see [PDF Report Generation](#pdf-report-generation)). An unknown service name returns an **empty HTTP 500**, the same shape `definition` and `defaults` give. *(Endpoint and behavior verified against a 26.1 tenant, August 2026; originally surfaced in a community session, Felipe Maurer, 2026.)*
>
> **`basics` is computed, not curated — and that explains both of its flaws.** For every element it returns exactly the element's **`KeyFields` ∪ the fields the definition marks `Required: true`**. Verified across **220 elements in four services** (`Order`, `Item`, `JobContractPricing`, `PurchaseOrder`) with zero mismatches.
>
> So `basics` inherits the `Required` flag's unreliability wholesale (see [What `Required` actually means](#what-required-actually-means)): it lists `company_id` on `Order` because the definition marks it required — and `company_id` is a **disabled column** that fails the save. It omits `customer_id`, `source_loc_id` and `ship_to_id` because the definition doesn't mark them required, even though a create needs all three. The endpoint isn't wrong; it is faithfully reflecting metadata that is.
>
> Practical consequence: **`basics` tells you nothing the definition doesn't** — you can generate it offline from `definitions/*.json` and save the round-trip. Its value is the *shape* (a ready-to-fill skeleton with `Keys` prefilled), not the field selection.

> **Service Explorer:** The P21 middleware includes a web-based Transaction API Service Explorer tool for browsing available services and their definitions interactively. Access it from the SOA Middleware admin pages.

> **Definition endpoint 500s for unavailable windows:** `GET /api/v2/definition/{name}` can return HTTP 500 with *"Window &lt;&lt;X&gt;&gt; is not available or user does not have permission to open it"* for a service that `/api/v2/services` lists. Despite the wording, this is usually **not a grantable permission problem** — the same window fails for fully-privileged users in the Service Explorer. It means the window isn't available in that environment (unlicensed or undeployed module), and which services fail differs per environment. On one 25.2 test system, 238 of the 299 listed services had fetchable definitions. *(Credit: [Alex Westemeier](https://github.com/AWestemeier))*

> **Read-after-write verification:** `POST /api/v2/transaction/get` is also the recommended way to verify that an Interactive API write actually persisted — a save can report success without persisting a sub-record, and the read-back is the only way to recover a server-generated key. See [Verifying Writes](04-Interactive-API.md#verifying-writes-dont-trust-save-status-alone) in the Interactive API guide.

---

## Authentication

Include the Bearer token in the Authorization header:

```http
POST /api/v2/transaction HTTP/1.1
Host: {ui-server-host}
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
Accept: application/json
```

See [Authentication](00-Authentication.md) for token generation.

---

## Request Structure

### TransactionSet

The main request body for create/update operations:

> Payload shape only. Full runnable version: [Create Order](#create-order).

```json
{
    "Name": "ServiceName",
    "UseCodeValues": false,
    "Transactions": [
        {
            "Status": "New",
            "DataElements": [
                {
                    "Name": "TABPAGE_1.table_name",
                    "Type": "Form",
                    "Keys": [],
                    "Rows": [
                        {
                            "Edits": [
                                {"Name": "field_name", "Value": "field_value"}
                            ],
                            "RelativeDateEdits": []
                        }
                    ]
                }
            ]
        }
    ]
}
```

### TransactionSet Fields

| Field | Required | Description |
|-------|----------|-------------|
| `Name` | Yes | Service name (e.g., "Order", "SalesPricePage") |
| `UseCodeValues` | No | If `true`, use code values; if `false` (default), use display values |
| `Transactions` | Yes | Array of Transaction objects to process |
| `IgnoreDisabled` | No | If `true`, allow the transaction to proceed past disabled fields (see [IgnoreDisabled](#ignoredisabled) below) |
| `Query` | No | Optional query filter for the service |
| `FieldMap` | No | Optional field name mappings |
| `TransactionSplitMethod` | No | `"Standard"` (default) or `"NoSplit"` |
| `Parameters` | No | Additional service-specific parameters |
| `OnBehalfOf` | No | Present in the service-definition template on 26.1.5950.0 (absent from definitions fetched on earlier 26.1 builds). **No observed effect:** a real username, a nonexistent username and an empty string were all accepted with `Succeeded: 1` and no message, and the record's `last_maintained_by` stayed the token's own user every time. Whether it changes permission checks (Buyer ID, user-gated columns) is untested. Don't rely on it to act as another user — use that user's token. *(play, 26.1.5950.0, 2026-10-11 — @mrwuss)* |

### Transaction Fields

| Field | Description |
|-------|-------------|
| `Status` | `"New"` for create **and** update — [it is the only string the enum accepts](#status-new-is-the-only-value-the-enum-accepts); responses echo `"Passed"`/`"Failed"` |
| `DataElements` | Array of tabs/sections in the window |
| `Documents` | Optional array of file attachments |

#### `Status: "New"` is the only value the enum accepts

`Status` looks like it should have a create/update/delete vocabulary. It does not. `P21.Transactions.Model.V2.TransactionStatus` has **exactly one string member — `New`** — and the API's create/update distinction is carried by the keys, not by this field (see [Upsert Semantics](#upsert-semantics-keyed-rows-insert-when-absent)).

Enumerated on 26.1.5940.0 by posting each candidate with an **empty `DataElements` list**, so the probe measures only whether the model binder accepts the value and nothing can be written, and re-run unchanged on 26.1.5950.0:

| Sent | Result |
|---|---|
| `"New"`, `"new"`, `"NEW"` | Accepted — **case-insensitive** |
| `"Existing"`, `"Update"`, `"Updated"`, `"Delete"`, `"Deleted"`, `"Modified"`, `"Insert"`, `"Change"`, `"Upsert"`, `"None"`, `"Unchanged"`, `"Current"`, … | **HTTP 400**, every one |
| Any integer (`-1`, `0`, `1`, `2`, `3`, …) | Accepted by the binder — see the warning below |

The rejection is a clean model-binding failure that names the type, which is worth recognising on sight:

```jsonc
// POST /api/v2/transaction  with  "Status": "Existing"
HTTP 400
{"errors": {
   "Transactions[0].Status": [
     "Error converting value \"Existing\" to type 'P21.Transactions.Model.V2.TransactionStatus'. ..."]},
 "title": "One or more validation errors occurred.", "status": 400}
```

> **This used to be an HTTP 500.** On builds before 26.1.5940.0 the same payload produced a `NullReferenceException` at `ToInternalBeSpecification` with no indication of the cause — a 500 that looked like a server fault rather than a bad request, and sent more than one integration hunting for a middleware bug. If you are on an older build you will still see the 500; the fix is the same either way. The 400 shape is unchanged on 26.1.5950.0.

> **The 400 body carries two errors, and the useful one is second.** Alongside `Transactions[0].Status` the response also lists `content: ["The content field is required."]` — an artifact of the body failing to bind as a whole, not a separate problem with your payload. A client that logs only the first `errors` entry will report a missing body for what is actually a bad enum value.

> **Do not send `Status` as an integer.** The binder accepts any integer because that is how .NET binds enums — it does not range-check, so out-of-range values bind silently to an undefined member rather than erroring. Every integer we probed returned HTTP 200. **Send the string `"New"`**, which is the only value with defined behavior, and let a wrong value fail loudly at the binder instead of undefined-behaving inside the transaction.

> **The rule holds on `/api/v2/process/pdfreport` too.** Report payloads bind to the same `TransactionStatus` enum, and the report services' own definition templates carry `"Status": "New"` and `"Type": "Form"`. Verified on play 26.1.5950.0, 2026-10-10, with `m_reprintpurchaseorders`: `"New"`, `"new"`, `0`, `1` and an omitted `Status` all returned the same PDF, `"Type": "Form"` and `"Type": 0` returned byte-identical documents, and `"Existing"` returned the same HTTP 400 shown above. Earlier versions of this repo sent integer `0` on report payloads; it worked because `0` binds to `New`, but it is the unchecked integer path. Every report payload here now sends `"New"`; the Python and C# PO reprint examples ([`reprint_purchase_order.py`](../examples/python/recipes/reprint_purchase_order.py), `ReprintPurchaseOrder.cs`) were re-run with it on the same build and date.

### DataElement Fields

| Field | Description |
|-------|-------------|
| `Name` | Tab and table name (e.g., `"TABPAGE_1.order"`) |
| `Type` | `"Form"` for single record, `"List"` for grid/multiple rows |
| `Keys` | Key field names for List-type elements (used to identify rows) |
| `Rows` | Array of Row objects |

### Row / Edit Fields

| Field | Description |
|-------|-------------|
| `Edits` | Array of `{Name, Value}` pairs for field values |
| `RelativeDateEdits` | Array of date edits using relative offsets (e.g., "today + 30 days") instead of absolute dates |

Each **Edit** object supports:

| Field | Required | Description |
|-------|----------|-------------|
| `Name` | Yes | Field name |
| `Value` | Yes | Field value |
| `IgnoreIfEmpty` | No | If `true`, skip this edit when Value is empty instead of sending a blank |

> **What a blank stores depends on the field.** A `Value` of `null`, `""` or a single space returned `Succeeded: 1` on all three fields tested, with or without `IgnoreIfEmpty: false`, but each field stored something different:
>
> | Field (service) | `null`, `""` or `" "` stores |
> |---|---|
> | `inv_mast.extended_desc` (`Item`) | **SQL NULL**: OData `eq null` finds the row and `eq ''` does not |
> | `oe_hdr.delivery_instructions` (`Order`) | an **empty string**: `eq ''` finds the row and `eq null` does not |
> | `oe_hdr.po_no` (`Order`) | nothing: the **old value stays** |
> | `prod_order_hdr.comment` (`ProductionOrder`, `prod_order_hdr_comment`) | nothing: the **old value stays**, and the Interactive window cannot clear it either |
>
> A blank is not a reliable way to clear a field, and you can't predict the result from the request. Read the field back, and filter with both `eq ''` and `eq null` when you look for empty values. *(Verified on play 26.1.5950.0, 2026-10-29, on a test item and a test order, each restored afterward; other fields not checked.)*

**A production order's comment can be overwritten but not cleared.** On a test tenant, 26.1.6004.0 (November 2026), this POST stored a text comment on an open order; the same POST with `""`, `" "` and `null` each answered `Succeeded: 1`, transaction `Passed`, no message, and the text stayed. In the Interactive `ProductionOrder` window, a change of `prod_order_hdr_comment` to `""` answered `Status: 1`, the window still showed the old text, and the save kept it. To blank a comment in practice, overwrite it with text that says so.

```json
{"Name": "ProductionOrder", "UseCodeValues": false, "Transactions": [{"Status": "New", "DataElements": [
  {"Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["prod_order_number"],
   "Rows": [{"Edits": [{"Name": "prod_order_number", "Value": "500100"},
                       {"Name": "prod_order_hdr_comment", "Value": "Rush: customer pickup Friday"}]}]}]}]}
```

*(Lead from an integration; verified @mrwuss, [#305](https://github.com/mrwuss/p21-api-documentation/issues/305).)*

---

## Payload Anatomy -- Types, Nesting, and Common Mistakes

Most first-integration failures are payload **shape** mistakes, not wrong endpoints: a string where an array is expected, a field at the wrong nesting level, or a boolean in quotes. JSON indentation is cosmetic -- what matters is the **nesting** and the **type at every level**. This skeleton annotates both:

```jsonc
{                                       // ROOT: object
  "Name": "JobContractPricing",         // string  — the service name
  "UseCodeValues": false,               // boolean — NOT the string "false"
  "IgnoreDisabled": true,               // boolean — ONLY valid at THIS level
  "Transactions": [                     // ARRAY of Transaction objects
    {
      "Status": "New",                  // string — "New" for create AND update
      "DataElements": [                 // ARRAY of DataElement objects
        {
          "Name": "FORM.d_dw_job_price_hdr",  // string — "ELEMENT.datawindow"
          "Type": "Form",               // string — "Form" or "List"
          "Keys": ["item_id"],          // ARRAY of strings — even for ONE key
          "Rows": [                     // ARRAY of Row objects — even for ONE row
            {
              "Edits": [                // ARRAY of Edit objects
                { "Name": "item_id", "Value": "WIDGET-001" }   // Value: STRING
              ],
              "RelativeDateEdits": []   // array (may be empty)
            }
          ]
        }
      ]
    }
  ]
}
```

### Common mistakes and their symptoms

| Mistake | Wrong | Right | Symptom |
|---------|-------|-------|---------|
| `Keys` as a string | `"Keys": "item_id"` | `"Keys": ["item_id"]` | Deserialization/validation error, or keys ignored |
| `IgnoreDisabled` inside a Transaction | `Transactions[0].IgnoreDisabled` | Top level, beside `Name` | **Silently ignored** — `Column is disabled: ...` persists ([details](#ignoredisabled)) |
| Boolean in quotes | `"UseCodeValues": "false"` | `"UseCodeValues": false` | The string `"false"` is truthy-ish to some binders — behavior undefined |
| `Rows`/`Edits` as an object | `"Rows": { "Edits": ... }` | `"Rows": [ { "Edits": [...] } ]` | Deserialization error or empty save |
| `Value` as a number | `"Value": 36.58` | `"Value": "36.58"` | Every verified example sends **strings**; other types are untested territory |
| `Status: "Existing"` | — | `"Status": "New"` | Rejected — HTTP 400 on 26.1.5940.0 and later, HTTP 500 `NullReferenceException` on earlier builds. [`"New"` is the only accepted value](#status-new-is-the-only-value-the-enum-accepts) |
| Report payload to `/transaction` | — | `POST /api/v2/process/pdfreport` | Returns `Succeeded`, emits **nothing** ([details](#pdf-report-generation)) |
| Wrong property case | `"transactions": [...]` | `"Transactions": [...]` | Property silently unbound — behaves like it was never sent |
| Body wrapped in its template key | `{"TransactionSet": {"Name": ..., "Transactions": [...]}}` | `{"Name": ..., "Transactions": [...]}` | **HTTP 200, no messages, `Summary` 0/0/0 — nothing written.** An all-zero `Summary` means the body was not parsed |
| Body starts at the transaction | `{"Status": "New", "DataElements": [...]}` | Wrap it in `Name` + `Transactions` | Same: HTTP 200, 0/0/0, nothing written |
| No `Name` | `{"Transactions": [...]}` | `"Name": "Order"` | HTTP 500, empty body |
| Fields in UI-cascade-breaking order | `price` before `pricing_method` | Match the UI order | Value silently cleared while reporting Succeeded ([details](#field-order-matters)) |

Two tools take the guesswork out:

- **Start from the service's `Template`** — `GET /api/v2/definition/{Service}` (or the committed [`definitions/{Service}.json`](../definitions/README.md)) contains a `Template.TransactionSet` skeleton with every element and field already correctly shaped. Copy the **object inside** `TransactionSet`, not the key itself: a body that still starts with `"TransactionSet":` is accepted and does nothing (see the table above). Fill the `Edits` you need, delete the rest.
- **Validate before you POST** — [`scripts/validate_payload.py`](../scripts/validate_payload.py) checks a payload file (JSON **or** XML) offline against these rules and the `definitions/` schema, with exact paths to each problem:

  ```bash
  python scripts/validate_payload.py my_payload.json
  python scripts/validate_payload.py my_payload.xml
  ```

---

## Keys -- Row Identity and the Collapse Trap

The `Keys` array on a DataElement is **not** an authentication key, a consumer key, or a database primary key. It is how the Transaction API decides **which rows in a `List` element are the same row**. Most payloads never need it, which is why it goes unnoticed — but when it matters, the failure is silent: the API returns `Succeeded`, and the record is simply not what you sent.

> **Provenance:** first described in a community conference session on the P21 APIs (*Felipe Maurer*, 2026), then **verified end-to-end against a 26.1 tenant** (August 2026) — the collapse, the `Keys` fix, the over-keying failure and the stable-key update below are each a live `Order` create or update with a `/transaction/get` read-back. It is the same rule as the independently verified [Upsert Semantics](#upsert-semantics-keyed-rows-insert-when-absent) and [contract bin](#editing-bin-quantities-on-an-existing-contract) behavior, seen from the row-identity side.

### The collapse: two rows in, one row out

Send an order with the same item twice at different quantities and no `Keys`:

```json
{
    "Name": "TP_ITEMS.items",
    "Type": "List",
    "Keys": [],
    "Rows": [
        {"Edits": [{"Name": "oe_order_item_id", "Value": "WIDGET-001"},
                   {"Name": "unit_quantity",    "Value": "5"}]},
        {"Edits": [{"Name": "oe_order_item_id", "Value": "WIDGET-001"},
                   {"Name": "unit_quantity",    "Value": "10"}]}
    ]
}
```

You do not get two lines of `WIDGET-001`. You get **one line, quantity 10** — the two rows were treated as one row and the **last** value written for each field won. No error, no warning, `Succeeded: 1`.

Two *different* item IDs in the same payload behave exactly as you expect, which is why this trap stays hidden until the day a real order legitimately carries the same item on more than one line (different lengths cut from one stock item, separate scheduled releases, split shipping dates).

### Keys are a `GROUP BY`

If you know SQL, the model is straightforward: the API is grouping the rows you send, and `Keys` is the `GROUP BY` list. Rows that agree on every key field are one row; name a field whose value **differs** between the rows and they split apart.

For the payload above, the field that actually differs is the quantity:

```json
    "Keys": ["unit_quantity"],
```

Now the same two rows produce two lines — quantity 5 as `user_line_no` 001 and quantity 10 as 002. Two *different* item IDs need no `Keys` at all: with `Keys: []` they already come back as two lines.

### Choosing a key

- **You cannot invent one, and you must send it.** A key must be a real column on that element *and* appear in every row's `Edits` — there is no synthetic row-id or ascending-integer you can supply. Both failures are hard, not silent, and their messages are worth recognizing: naming a column you did not put in `Edits` fails the transaction with the opaque `General Exception: Sequence contains no matching element`; naming something that is not a column at all fails with the clearer `Invalid column name: {name}`. Either way `Failed: 1`, nothing is written.
- **Pick the column that differs.** On an order line, `oe_order_item_id` is a *bad* key for this problem precisely because it is the value that is the same. Fields that commonly work: quantity, a customer/user line number (`user_line_no` on `TP_ITEMS.items`), or a date field where the rows genuinely differ.
- **Timestamp columns are a last resort.** Some elements have no natural discriminator, leaving `date_created`-style columns as the only option. They usually differ, but rows written in the same operation — or loaded by an import — can share a timestamp, and then the collapse comes back.
- **Compound keys are allowed** — as many columns as it takes to make the rows unique.
- **Surplus keys are accepted silently.** A key that is real and sent but doesn't discriminate is not an error — `Keys: ["unit_quantity", "oe_order_item_id"]` splits the two rows above exactly as `["unit_quantity"]` alone does, with no warning that the second key separated nothing. Adding keys until the behavior changes is a legitimate debugging tactic, but it means a wrong key set looks exactly like a right one.
- **Deleted rows are still rows.** Keying on a positional or UID-style line identifier read from the UI can miss soft-deleted lines that the window doesn't show, so the key you send points at a different row than the one you counted.

### Over-keying breaks updates

Keys make rows unique in **both** directions. Because a keyed `Status: "New"` row is an [upsert](#upsert-semantics-keyed-rows-insert-when-absent) — update when the key matches, insert when it doesn't — a key set that is *too* specific stops matching the row you meant to change, and the "update" silently becomes a new line.

The classic case: keying on the quantity (the fix above) and then trying to change that quantity from 10 to 20. The new value doesn't match the existing row's key, so P21 appends a line instead of editing one. Verified against the two-line order created above:

```json
{"Name": "TP_ITEMS.items", "Type": "List",
 "Keys": ["unit_quantity"],
 "Rows": [{"Edits": [{"Name": "oe_order_item_id", "Value": "WIDGET-001"},
                     {"Name": "unit_quantity",    "Value": "20"}]}]}
```

`Succeeded: 1`, no messages — and the order now has **three** lines (5, 10, 20) instead of two. Key on something **stable** when updating: the same edit keyed on `user_line_no`, with `user_line_no` sent in `Edits`, changes that line in place and leaves the line count alone.

```json
{"Name": "TP_ITEMS.items", "Type": "List",
 "Keys": ["user_line_no"],
 "Rows": [{"Edits": [{"Name": "user_line_no",     "Value": "003"},
                     {"Name": "oe_order_item_id", "Value": "WIDGET-001"},
                     {"Name": "unit_quantity",    "Value": "33"}]}]}
```

Key on the discriminator when creating; key on something stable when updating.

### Design for updates: assign your own line handles

`user_line_no` is **caller-assignable at create time**, which turns the stable-key advice from a debugging move into a design: give every line a handle you chose, and every later update is deterministic. Verified on 26.1 — an order created with the same item on handles `010` and `020` (`Keys: ["user_line_no"]`, so it also solves the collapse), then updated by handle:

```json
{"Name": "TP_ITEMS.items", "Type": "List",
 "Keys": ["user_line_no"],
 "Rows": [{"Edits": [{"Name": "user_line_no",     "Value": "020"},
                     {"Name": "oe_order_item_id", "Value": "WIDGET-001"},
                     {"Name": "unit_quantity",    "Value": "9"}]}]}
```

changes exactly that line in place — no phantom inserts, no dependence on P21's own numbering. Integrations that create-then-maintain order lines should assign handles on day one (gapped values like `010`/`020` leave room to insert between).

### What the definition already tells you

Every element in [`definitions/{Service}.json`](../definitions/README.md) carries a `KeyFields` array — the key fields P21 declares for that element. Read it before sending repeated rows: in the cases below the declared fields line up exactly with the behavior described above, which makes `KeyFields` the best available predictor of what your rows will be folded on. (Confirm with a read-back on a service you haven't tried — the correspondence is consistent across the services documented here, but the collapse itself was exercised live only on `Order`.) Across the committed definitions, **214 of 335 `List` elements declare key fields**; the remaining third declare none.

| Service | Element | Declared `KeyFields` |
|---------|---------|----------------------|
| `Order` | `TP_ITEMS.items` | `["oe_order_item_id"]` |
| `JobContractPricing` | `JOBPRICELINE.jobpriceline` | `["item_id", "line_no"]` |
| `Item` | `TABPAGE_17.invloclist` | `["location_id"]` |
| `ConvertPOToVoucher` | `TABPAGE_17.tp_17_dw_17` | `["receipt_number", "line_number", "po_no"]` |

`Order`'s item grid declaring `oe_order_item_id` is exactly why the collapse above happens on the item ID. And `JOBPRICELINE` declaring `["item_id", "line_no"]` is the same rule from the other side — which is why the verified contract-line guidance says to select by `item_id` and to **add `line_no` as a second key when the same item appears on multiple lines** (see [Editing Bin Quantities](#editing-bin-quantities-on-an-existing-contract)).

Read them straight out of the JSON:

```bash
python -c "import json;d=json.load(open('definitions/Order.json'));[print(e['Name'],e.get('KeyFields')) for e in d['TransactionDefinition']['DataElementDefinitions'] if e['Type']=='List']"
```

The live endpoint carries the same field — see [Get Service Definition](#get-service-definition), which prints `KeyFields` per element.

**Elements that declare no `KeyFields` never fold.** The collapse runs on the element's *declared* key fields, so on the ~third of `List` elements that declare none, repeated rows simply append in order. Verified on `Order` → `TABPAGE_RELEASE.tabpage_release` (scheduled releases — declared keys: none): two release rows with `Keys: []` landed as **two rows**, and re-sending the *same* row twice was treated as a second new row — it failed business validation (`The release date must be after the previous release date`) rather than folding into the first. So the collapse trap lives only on keyed elements; on keyless ones the trap inverts — nothing deduplicates for you, and a retried payload appends duplicates instead of matching existing rows.

**On a grid the service fills for you, a row with no key edits the last row.** Some services load their lines from the record you name (a return, a PO), so your `List` rows edit existing lines rather than add new ones. Sent with `Keys: []`, every row landed on the **last** loaded line on both services tested on play 26.1.6004.0: `ConvertInventoryReturnToVoucher` → `LIST.list` and `DirectShipConfirmation` → `TABPAGE_17.tp_17_dw_17`. The key that picks the line is not always in `KeyFields`: `line_number` on the voucher grid is not even a field of the element. See [partial inventory-return vouchers](#a-partial-voucher-must-key-listlist-on-line_number) and [partial direct-ship confirmations](04-Interactive-API.md#a-partial-confirmation-through-the-transaction-api).

### Debugging a key problem

The symptom is always the same shape: **the write succeeded and the data is wrong** — a line missing, a quantity belonging to a different line, or an update that appeared as a new row. When that happens:

1. Read the record back with [`POST /api/v2/transaction/get`](#endpoints) and compare it to what you sent, row for row.
2. Look up the element's `KeyFields` in its definition — that is what your rows were folded on.
3. Add the column that genuinely differs between your rows to `Keys`, resend, read back again.

Do this deliberately on a test system before you need it: send ten rows of the same item at ten quantities, predict the result, then compare. It is a fast way to build the instinct, and it is the one Transaction-API behavior that reads as the API being broken when it is doing exactly what it was told.

---

## XML Payloads (Content Negotiation)

The Transaction API endpoints speak **XML as well as JSON**, in both directions, negotiated per-request with standard headers (verified live on 25.2, July 2026):

| You want | Headers |
|----------|---------|
| JSON in, JSON out | `Content-Type: application/json`, `Accept: application/json` |
| XML in, XML out | `Content-Type: application/xml`, `Accept: application/xml` |
| XML in, JSON out | `Content-Type: application/xml`, `Accept: application/json` |
| JSON in, XML out | `Content-Type: application/json`, `Accept: application/xml` |

All four combinations are verified working on `GET /definition`, `GET /services`, `POST /transaction`, and `POST /transaction/get`. Error responses follow the Accept header too (RFC-7807 `application/problem+xml` / `+json`).

### The XML request shape (DataContract)

The same TransactionSet as above, as a working XML body:

```xml
<?xml version="1.0" encoding="utf-8"?>
<TransactionSet xmlns="http://schemas.datacontract.org/2004/07/P21.Transactions.Model.V2">
  <IgnoreDisabled>false</IgnoreDisabled>
  <Name>JobContractPricing</Name>
  <Transactions>
    <Transaction>
      <DataElements>
        <DataElement>
          <Keys xmlns:a="http://schemas.microsoft.com/2003/10/Serialization/Arrays">
            <a:string>item_id</a:string>
          </Keys>
          <Name>JOBPRICELINE.jobpriceline</Name>
          <Rows>
            <Row>
              <Edits>
                <Edit><Name>item_id</Name><Value>WIDGET-001</Value></Edit>
                <Edit><Name>pricing_method</Name><Value>Price</Value></Edit>
                <Edit><Name>price</Name><Value>36.58</Value></Edit>
              </Edits>
              <RelativeDateEdits />
            </Row>
          </Rows>
          <Type>List</Type>
        </DataElement>
      </DataElements>
      <Status>New</Status>
    </Transaction>
  </Transactions>
  <UseCodeValues>false</UseCodeValues>
</TransactionSet>
```

Three rules make or break XML bodies — all verified live:

1. **The root namespace is mandatory.** Without `xmlns="http://schemas.datacontract.org/2004/07/P21.Transactions.Model.V2"` the body deserializes to null and the server returns 400 *"The content field is required."*
2. **Element order is ALPHABETICAL within each parent** (WCF DataContract ordering) — note `<Name>` before `<Transactions>` before `<UseCodeValues>`, `<Keys>` before `<Name>` inside a DataElement, `<Name>` before `<Value>` inside an Edit. Violations are **not** politely rejected: a misordered top-level element returns HTTP 500, and a misordered element deeper down is **silently dropped** — the transaction then fails with *"Object reference not set to an instance of an object."*
3. **`Keys` items use the arrays namespace**: `<a:string>` with `xmlns:a="http://schemas.microsoft.com/2003/10/Serialization/Arrays"`.

**Don't hand-build the shape — ask the server for it.** `GET /api/v2/definition/{Service}` with `Accept: application/xml` returns the service's `Template` as XML *in exactly the required element order*. Fill in the `<Value>`s and post it back.

Other verified XML specifics:

- `POST /api/v2/transaction/get` XML bodies use the root `<TransactionStateRequest>` (same namespace).
- Response roots: `<TransactionSetResult>` from `/transaction`, `<ServiceDefinition>` from `/definition`, `<ArrayOfServiceInfo>` from `/services`.
- [`scripts/validate_payload.py`](../scripts/validate_payload.py) checks XML payloads offline — namespace, element order, `Keys` item namespace, and all the JSON-level semantic rules.

---

## Common Services

| Service | P21 Window | Purpose |
|---------|------------|---------|
| `Order` | Order Entry | Create/edit sales orders |
| `Invoice` | Invoice Entry | Create/edit invoices |
| `Customer` | Customer Maintenance | Customer records |
| `ShipTo` | Ship To Maintenance | Ship-to records and their salesrep grid (see [ShipTo Service — Creating a Ship-To](#shipto-service-creating-a-ship-to)) |
| `Supplier` | Supplier Maintenance | Supplier records |
| `ProductGroup` | Product Group Maintenance | Product groups and their GL accounts; a `New` on an existing ID overwrites it. See [create-product-group](recipes/create-product-group.md) |
| `SalesPricePage` | Sales Price Page Maintenance | Price page management — also drivable through the Transaction API, see [08 § Transaction API Alternative](08-SalesPricePage-Codes.md#transaction-api-alternative) |
| `PurchaseOrder` | Purchase Order Entry | Create POs (Regular). Pick a non-Regular PO type via a **type-specific service**, not by setting `po_hdr_po_type` — see [Purchase Order Types](#purchase-order-types-and-the-disabled-po_hdr_po_type-column) |
| `RequisitionPurchaseOrder` | Purchase Order Entry (type preset to Requisition) | Create requisition (internal / not-for-resale) POs — `po_hdr.po_type = 'R'`. Same window as PO Entry; easy to miss in `/api/v2/services`. See [create-requisition-po](recipes/create-requisition-po.md) |
| `Shipping` | Shipping | Confirm shipments and set the carrier tracking number — the only service that writes `oe_pick_ticket.tracking_no`, and it refuses an already-invoiced pick ticket. See [Shipping Service — Carrier Tracking Number](#shipping-service-carrier-tracking-number). Its `delete_flag` cannot reach orphaned tickets on completed orders — see [Deleting a Pick Ticket](#shipping-service-deleting-a-pick-ticket). |
| `InventoryMaster` | Inventory Maintenance | Item records |
| `Transfer`, `TransferShipping`, `TransferReceipt` | Transfer Entry, Transfer Shipping, Transfer Receipts | Move stock between locations: create, ship (only once printed) and receive a transfer. See [stock-transfer](recipes/stock-transfer.md) |
| `BinInventoryMovement` | Bin Inventory Movement | Move stock from one bin to another at a location; allocated stock moves once free stock runs out. See [move-stock-between-bins](recipes/move-stock-between-bins.md) |
| `Task` | Task Entry | Create tasks/activities |
| `m_storedprocedureexecutor` | Stored Procedure Executor | Load and execute stored procedure definitions (see [Stored Procedure Executor](#stored-procedure-executor)) (hidden from `/api/v2/services` — see the [PDF Report Generation](#pdf-report-generation) discovery note) |
| `m_itemmerge` / `m_customermerge` | Item Merge / Customer Merge | Merge one item or customer into another (hidden from `/api/v2/services`). A successful customer merge reports `Failed: 1` — see [Item Merge and Customer Merge](#item-merge-and-customer-merge-m_itemmerge-m_customermerge) |

### Report Services

| Service | P21 Window | Purpose |
|---------|------------|---------|
| `m_reprintpurchaseorders` | PO Reprint | Purchase order PDF prints and reprints; `reprint_flag` must equal `po_hdr.printed` (see [PDF Report Generation](#reprint_flag-must-match-the-pos-po_hdrprinted)) |
| `m_reprintpicktickets` | Pick Ticket Reprint | Pick ticket PDF reprints |
| `m_transferforms` | Transfer Forms | Prints **every** unprinted transfer at a location (no transfer-number criteria) and marks them printed; see [stock-transfer](recipes/stock-transfer.md#2-print-it) |
| `m_transferpackinglist` | Transfer Packing List | Packing list for one transfer shipment (`CRITERIA.criteria`) |
| `m_picktickets` | Pick Ticket generation | Creates the pick ticket and returns its PDF (see [PDF Report Generation](#pdf-report-generation)) |

### Production, Assembly & Labor Services

| Service | P21 Window | Purpose |
|---------|------------|---------|
| `ProductionOrder` | Production Order Entry | Create and manage production orders |
| `Assembly` | Assembly Maintenance | Assembly/BOM definitions for items (see [Assembly Service](#assembly-service)) |
| `JobContractPricing` | Job Contract Pricing | Job contract price pages with quantity breaks (see [JobContractPricing Service](#jobcontractpricing-service)) |
| `TimeEntry` | Time Entry | Record labor hours against production orders |
| `TimeEntrySO` | Time Entry (Service Order) | Record labor hours against service orders |
| `Labor` | Labor Maintenance | Labor code definitions and rates |
| `LaborProcess` | Labor Process Maintenance | Labor process templates |
| `WorkCenter` | Work Center Maintenance | Work center definitions |
| `Operation` | Operation Maintenance | Operation definitions |
| `PredefinedRouting` | Predefined Routing | Routing templates |
| `ProductionOrderProcessing` | Production Order Processing | Process/complete production orders |

See [Production & Labor API](12-Production-Labor-API.md) for detailed field definitions and examples.

### Purchase Order Types and the disabled `po_hdr_po_type` column

You **cannot** choose a PO type by setting `po_hdr_po_type` on the `PurchaseOrder` service — it is a **disabled column** and sending it fails with `Column is disabled: po_hdr_po_type`. The PO type is selected by choosing the **type-specific service** instead (each maps to the same PO Entry window, `w_purchase_order_entry_sheet`, with the type preset). `RequisitionPurchaseOrder` is the verified example; see [create-requisition-po](recipes/create-requisition-po.md).

The `po_hdr_po_type` `ValidValues` in the definition carry **display names only, no code list** — the stored `po_hdr.po_type` letters are not in the definition. The mapping below comes from P21's own report views (which label each letter) and `po_hdr.source_type`, which records the program that created the PO:

| Letter | Display name | Usual `source_type` | What it is |
|--------|-------------|---------------------|------------|
| `B` | Regular | 948 PO Entry | A regular PO **keyed by a buyer** in PO Entry. Not "Backorder" — few `B` lines link to a sales order |
| `S` | Regular | 949 PO Generation | A system-generated stock-replenishment PO. `B` and `S` both display "Regular"; the difference is manual vs generated |
| `D` | Direct Ship | 951 Order Entry | Ships from the supplier straight to the customer on a sales order |
| `P` | Special | 951 Order Entry | Bought for a specific sales order, received at your warehouse, then shipped |
| `X` | Process PO | 950 Process Transactions | Outside processing |
| `Q` | Vendor RFQ | 951 Order Entry | Request for quote; rarely used |
| `N` | Non-Stock | — | Exists in older data |
| `R` | **Requisition** | — | **verified** via `RequisitionPurchaseOrder` create + DB read-back |

`source_type` stores a `code_p21` number: **948** PO Entry, **949** PO Generation, **950** Process Transactions, **951** Order Entry. Don't confuse `po_type` with `oe_line.disposition`, the sales-line field where `B` really is Backorder and `S` is Special Order.

**A deleted PO stays in the table.** Deleting a PO sets `po_hdr.delete_flag = 'Y'` and `po_hdr.complete = 'Y'`, and sets `cancel_flag = 'Y'` and `complete = 'Y'` on each of its `po_line` rows. Filter on `delete_flag` when you count open or historical POs. The PO's links to sales-order lines are soft-deleted too — see [02 § `oe_line_po`](02-OData-API.md#oe_line_po-filter-connection_type-join-on-both-keys-and-filter-delete_flag).

> **Credit:** *@mrwuss* — `R` verified end to end on play 26.1.5894.1, July 2026. The other letters, `source_type` codes and the deleted-PO flags verified against production data 26.1, September 2026 ([#178](https://github.com/mrwuss/p21-api-documentation/issues/178)).

---

## Response Format

### Success Response

```json
{
    "Messages": ["Transaction 1:: "],
    "Results": {
        "Name": "Order",
        "Transactions": [
            {
                "DataElements": [
                    {
                        "Name": "TABPAGE_1.order",
                        "Rows": [{
                            "Edits": [
                                {"Name": "order_no", "Value": "1001234"}
                            ]
                        }]
                    }
                ],
                "Status": "Passed"
            }
        ]
    },
    "Summary": {
        "Succeeded": 1,
        "Failed": 0,
        "Other": 0
    }
}
```

### Error Response

```json
{
    "Messages": [
        "Transaction 1:: Customer ID is required"
    ],
    "Results": null,
    "Summary": {
        "Succeeded": 0,
        "Failed": 1,
        "Other": 0
    }
}
```

> **Transactions pass/fail independently.** In a bulk POST, each Transaction in the array is processed on its own: one failing does not roll back the others (no cascade), and `Summary` tallies the outcomes (`Succeeded`/`Failed`/`Other`). Check `Results.Transactions[].Status` (`"Passed"`/`"Failed"`) to see which specific transactions landed — never the HTTP status, which is 200 either way. (Exception: transactions that each re-save the same shared header record can collide — see [Upsert Semantics](#upsert-semantics-keyed-rows-insert-when-absent).)

### What `Failed` actually guarantees

"Check `Summary`" is the rule this documentation repeats everywhere, and it is right — but it is worth being exact about what a failure count does and does not promise, because two different things get conflated. Verified on a 26.1 tenant (August 2026), each with a `/transaction/get` read-back:

| Scope | Behavior | Verified by |
|---|---|---|
| **Within one Transaction** | **Atomic for edits to existing values.** A failure anywhere rolls the whole Transaction back — including edits that already validated. **Not atomic for creates:** a failed create can leave soft-deleted rows and consume a document number — see [A failed create leaves rows behind](#a-failed-create-leaves-rows-behind). | A valid line-quantity edit paired with a disabled column, both in the same element and in a later element: `Failed: 1`, and the quantity was **unchanged** both times. |
| **Across Transactions in one POST** | **Independent.** Earlier Transactions commit and stay committed. | Transaction 1 (valid) + Transaction 2 (poisoned) → `Summary: {"Failed": 1, "Succeeded": 1}` and Transaction 1's quantity change **persisted**. |
| **Downstream work a service triggers** | **Not covered by either.** Cascading business processes can complete before the Transaction's own validation fails. | See the warning below. |

The practical trap is the second row. **A `Summary` with `Failed ≥ 1` does not mean "nothing happened"** — if `Succeeded` is also non-zero, part of your batch is live. A client that reads only `Failed` and retries the whole POST will re-apply everything that already worked. Branch on `Results.Transactions[].Status` per transaction, not on the tally.

> **⚠️ Atomicity covers the record, not the consequences.** Some services do substantial downstream work on save — writing related records, completing linked documents, generating invoices. Those side effects are **not** rolled back by a later validation failure in the same Transaction.
>
> The reported case is `DirectShipConfirmation`, which returned `Summary: {"Failed": 1}` — tripped by a disabled `c_email_invoice` column — **after it had already written** the inventory receipt, completed the purchase-order line, invoiced the sales-order line, and created the customer AR invoice. The failure was real; so was everything it had done first. *(Reported by [Alex Westemeier](https://github.com/AWestemeier); not reproduced here — ordinary `Order` edits are atomic as the table above shows, so this is specific to services that cascade; failed `Order` *creates* are a separate case, [below](#a-failed-create-leaves-rows-behind).)*
>
> The same shape appears in the Interactive API, where an in-window wizard can commit at an intermediate step: the PO/RFQ generation wizard creates and links the PO at `cb_next`, **before** `cb_finish`, so an abandoned wizard is not a no-op.
>
> **On any write that triggers downstream documents, read the record back — `Failed` is a reason to go and look, not proof that nothing landed.**

#### A failed create leaves rows behind

The atomicity row above holds for **edits** to existing records. A Transaction that **creates** a document and then fails does not vanish: rows it already wrote stay in the table, flagged deleted, and the document number it drew is used up. Verified on the `Order` service on 26.1.5950.0:

| How the create failed | What is left in the database |
|---|---|
| **Line 2** failed — *"Ambiguous data detected (PopUp encountered)…"* on its item ID | An order number is consumed. `oe_hdr` with `delete_flag = 'Y'`, `completed = 'Y'`; line 1 in `oe_line` with `delete_flag = 'Y'`, `disposition = 'C'`, `qty_canceled` = its quantity; one `oe_hdr_salesrep` row |
| **Line 2** tripped a margin popup — *"…profit percentage … greater than the acceptable limit … [Response: No]"* | The same pattern |
| **Save-time** required-column failure — `source_loc_id` omitted, *"This column is required."* | The same pattern |
| **Line 1** failed — *"Contact Id is required"* | **Nothing** |

The Interactive API behaves the same way once rows are committed mid-session:

- A never-saved session with **one** line leaves nothing.
- **`add_row` commits the header and line 1 mid-session** (`delete_flag = 'N'`, `completed = 'T'` — the in-edit state that [blocks other writes](#oe_hdrcompleted-t-is-what-blocks-the-write)). Ending the session without saving then flips them to `delete_flag = 'Y'`. An unsaved multi-line session is **not** a dry run.

What to do about it:

- **Filter every read-back on `delete_flag = 'N'`** (and `cancel_flag = 'N'` where the table has one). Unfiltered, the leftovers count as real lines.
- **Before retrying a failed create, look for the stray document** — it already has a number, and a blind retry creates a second one. Expect gaps in the order-number sequence.
- A failed multi-row **append** to a saved order leaves its rows soft-deleted the same way.

> **Credit:** verified here by the maintainer on 26.1.5950.0 (October 2026), originally reported by [Alex Westemeier](https://github.com/AWestemeier) (soft-deleted residue from failed appends and unsaved sessions) and in [#169](https://github.com/mrwuss/p21-api-documentation/issues/169) (a stray header after a failed create).

---

## Field Order Matters

For some services, the order of fields in the request is significant. The API processes fields sequentially and mirrors the window's UI cascades — some fields trigger validation, auto-population, or **clearing** of other fields, exactly as they would when typed into the window in that order.

### Example: SalesPricePage

Fields must be set in this order:
1. `price_page_type_cd` - Triggers type-specific validation
2. `company_id` - Required before product group
3. `product_group_id` or `discount_group_id`
4. `supplier_id`
5. Other fields...

### Example: JobContractPricing — `pricing_method` before `price`

Changing `pricing_method` **clears the typed price**, just like in the UI. If a line row's Edits send `price` before `pricing_method`, the line is created/updated with **price = $0** — and the transaction still reports `Succeeded`. Order the Edits `item_id`, `pricing_method`, `price`. Verified live: reversing the order silently zeroes the price.

> **Rule of thumb:** when a write "succeeds" but a value doesn't stick, suspect a field-order cascade. Order Edits the way a user would fill in the window, and verify written values with OData or `POST /api/v2/transaction/get` after the first run.
>
> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) for the JobContractPricing ordering discovery.

---

## `Column is disabled` Can Mean "Disabled For You"

This is the most-seen error in the whole API surface, and its wording invites the wrong conclusion. **`Column is disabled: <column>` is not always a property of the field.** The same payload, against the same tenant, at the same moment, can be accepted for one user and refused for another.

Verified on 26.1 (August 2026) with a controlled A/B — identical request sequence, identical field order, two consumer-key tokens differing only in the `username` they carried:

| User | `disposition = 'D'` on a line being entered |
|---|---|
| A real CSR login | **Accepted** (`Status: 1`) |
| A service account | **Refused** — `Column is disabled: disposition` |

Both users could open the window, load the order, and set every other field on the line. Only this column differed, and nothing in the response says *why*.

> **Check allocation first.** A re-test on play 26.1.5950.0 (2026-10-17) found a stronger cause for this particular refusal: `disposition` is disabled on any line that holds allocated stock, for every user. The same service account set `D` on unallocated lines, and on allocated lines after `TP_EXTDINFO.extd_info.allocated_qty = 0`. The general rule in this section still stands: `Column is disabled` can come from roles and DynaChange rules. Rule out the record's own state before you change a role. See [Changing a saved line to direct ship](04-Interactive-API.md#changing-a-saved-line-to-direct-ship).

**What makes a column disabled for a user:** DynaChange data-change rules scoped to a role, Application Security settings, window-level permissions, and **screen versions**, including the web client's Version Manager versions, which are stored apart from the classic ones (see [04 § The locked Units of Measure grid](04-Interactive-API.md#the-locked-units-of-measure-grid-a-web-screen-version) for where they live and a query that finds them) — the same machinery documented under [DynaChange and Popup Handling](#dynachange-and-popup-handling) and [Application Security settings](00-Authentication.md#application-security-settings-that-affect-api-access). The API surfaces all of it as one undifferentiated message.

> **Check the record's other flags.** Another field on the same record can disable a column for every user. `customer.job_pricing` is disabled while `customer.use_vendor_contracts_flag` is `Y`; see [Customer Service — Turning On Job/Contract Pricing](#customer-service-turning-on-jobcontract-pricing).

**What this means in practice:**

- **A payload that works in development can fail in production** purely because the service account there has a different role. The error will look like a schema problem and send you hunting through definitions.
- **`Required: true` in the definition tells you nothing about this.** Disabled-ness is evaluated per session (see [What `Required` actually means](#what-required-actually-means)). The definition is not the same for every user either: its user-defined `ufc_*` fields can differ by identity ([below](#invalid-column-name-ufc_-the-user-defined-fields-differ-by-user)).
- **Test with the account that will run the integration**, not with an admin login or your own. This is the single cheapest way to avoid a class of late surprise.
- When a column is refused for your service account and you need it, the fix is a **P21 configuration change** — a role permission or a DynaChange rule exemption — not a payload change. `IgnoreDisabled: true` is not a substitute and [can silently write nothing](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing).

> **A worked example of the split.** Granting a service account a **Buyer ID** in User Maintenance cleared the `To create a PO, you must have a valid Buyer ID.` gate on `c_create_po` — but the *same* account still could not set `disposition`, which a CSR login set without trouble. One permission was configuration; the other is a different gate entirely. Do not assume a single setting unlocks a whole workflow — see [Driving an In-Window Wizard](04-Interactive-API.md#driving-an-in-window-wizard-direct-ship-po-generation).

### `Invalid column name: ufc_...`: the user-defined fields differ by user

A DynaChange user-defined field (`ufc_*`) is not part of a service's schema for every caller. On one tenant at one moment, two identities can get different `ufc_*` field lists from `GET /api/v2/definition/{Service}`, and a write that names a field your identity does not get fails:

```text
Transaction 1:: General Exception: Invalid column name: ufc_<field>
Transaction 1: SHIP_TOS.ship_tos: Error processing data element: ship_tos : Invalid column name: ufc_<field>
```

Verified on play 26.1.6004.0 (November 2026), with three tokens taken at the same time:

| Identity | `Customer` `ufc_*` fields in `/definition` | The extra `SHIP_TOS.ship_tos` field in `/transaction/get` | Same-value write naming that field |
|---|---|---|---|
| Password user | 9 | absent | `Failed: 1`, *Invalid column name* |
| Consumer key, token minted **with** a `username` | 9 | absent | `Failed: 1`, *Invalid column name* |
| Consumer key, token minted **without** a `username` | 10 | present | `Succeeded: 1` |

`Order` (5) and `PurchaseOrder` (7) matched for all three. On 26.1.5950.0 (2026-10-29) the three identities matched on all three services; the difference appeared the day a web-client screen version (Version Manager) was created on the Customer ship-to grid that places this field as a field-chooser column.

**Which version or role decides was not established.** The version is assigned to the roles of both named users, and those are the two identities that did **not** get the field. A token minted without a `username` carries no user claim, so its identity could not be checked. Treat the field list as per identity, and do not rely on a role-to-field rule from this page.

What to do:

- **Read `/definition` with the identity that will write**, and build payloads from that list. A `ufc_*` field copied from another user's definition, or from a committed definition file, can be one your integration does not have. (The [`definitions/`](../definitions/README.md) files drop every `ufc_*` field for this reason.)
- **A consumer-key token minted with and without `username` are different identities.** The schema can differ between them, not only the audit user.
- `Invalid column name: ufc_*` on a field you can see in the window is this case, not a typo.

<!-- tabs -->

```python
"""Compare the user-defined (ufc_) fields one service's definition shows to two identities."""
import json
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"                     # identity A: a password user
PASSWORD = "api_pass"
CONSUMER_KEY = "00000000-0000-0000-0000-000000000000"  # identity B: a consumer key
CONSUMER_USERNAME = ""                    # "" mints the key's token without a username
VERIFY_SSL = False                        # True once you trust the cert chain
SERVICE = "Customer"                      # the service to compare
# ---------------------------------------------------------------------------


def read_field(text: str, field: str) -> str:
    """Read a field from a JSON or DataContract XML response."""
    try:
        return json.loads(text)[field]
    except (ValueError, KeyError):
        match = re.search(rf"<{field}>([^<]+)</{field}>", text)
        if not match:
            raise ValueError(f"No {field} in response: {text[:200]}") from None
        return match.group(1)


def token(client: httpx.Client, body: dict) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(f"{BASE_URL}/api/security/token/v2", json=body,
                    headers={"Accept": "application/json"})
    r.raise_for_status()
    return read_field(r.text, "AccessToken")


def ui_server(client: httpx.Client, bearer: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(f"{BASE_URL}/api/ui/router/v1/?urlType=external",
                   headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"})
    r.raise_for_status()
    return read_field(r.text, "Url").rstrip("/")


def ufc_fields(client: httpx.Client, ui: str, bearer: str) -> set[tuple[str, str]]:
    """(element, field) for every ufc_ field in the service definition this identity gets."""
    r = client.get(f"{ui}/api/v2/definition/{SERVICE}",
                   headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"})
    r.raise_for_status()
    elements = r.json()["TransactionDefinition"]["DataElementDefinitions"]
    return {(e["Name"], f["Name"]) for e in elements
            for f in e.get("FieldDefinitions") or [] if f["Name"].startswith("ufc_")}


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    a = token(client, {"username": USERNAME, "password": PASSWORD})
    key_body = {"ClientSecret": CONSUMER_KEY, "GrantType": "client_credentials"}
    if CONSUMER_USERNAME:
        key_body["username"] = CONSUMER_USERNAME
    b = token(client, key_body)
    ui = ui_server(client, a)
    fields_a, fields_b = ufc_fields(client, ui, a), ufc_fields(client, ui, b)
    print(f"{SERVICE}: {len(fields_a)} ufc_ fields for A, {len(fields_b)} for B")
    # A field one identity lacks is "Invalid column name: ufc_..." when that
    # identity writes it, even though the other identity writes it fine.
    for element, field in sorted(fields_b - fields_a):
        print(f"  only B: {element}.{field}")
    for element, field in sorted(fields_a - fields_b):
        print(f"  only A: {element}.{field}")
    if fields_a == fields_b:
        print("  same set for both")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";                  // identity A: a password user
const string Password = "api_pass";
const string ConsumerKey = "00000000-0000-0000-0000-000000000000"; // identity B: a consumer key
const string ConsumerUsername = "";                  // "" mints the key's token without a username
const string Service = "Customer";                   // the service to compare
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));

var a = await TokenAsync(client, new Dictionary<string, string> { ["username"] = Username, ["password"] = Password });
var keyBody = new Dictionary<string, string> { ["ClientSecret"] = ConsumerKey, ["GrantType"] = "client_credentials" };
if (ConsumerUsername.Length > 0)
{
    keyBody["username"] = ConsumerUsername;
}
var b = await TokenAsync(client, keyBody);
var ui = await UiServerAsync(client, a);
var fieldsA = await UfcFieldsAsync(client, ui, a);
var fieldsB = await UfcFieldsAsync(client, ui, b);
Console.WriteLine($"{Service}: {fieldsA.Count} ufc_ fields for A, {fieldsB.Count} for B");
// A field one identity lacks is "Invalid column name: ufc_..." when that
// identity writes it, even though the other identity writes it fine.
foreach (var f in fieldsB.Except(fieldsA).Order())
{
    Console.WriteLine($"  only B: {f}");
}
foreach (var f in fieldsA.Except(fieldsB).Order())
{
    Console.WriteLine($"  only A: {f}");
}
if (fieldsA.SetEquals(fieldsB))
{
    Console.WriteLine("  same set for both");
}

// element.field for every ufc_ field in the service definition this identity gets.
static async Task<HashSet<string>> UfcFieldsAsync(HttpClient c, string ui, string bearer)
{
    using var q = new HttpRequestMessage(HttpMethod.Get, $"{ui}/api/v2/definition/{Service}");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", bearer);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var set = new HashSet<string>();
    foreach (var e in d.RootElement.GetProperty("TransactionDefinition").GetProperty("DataElementDefinitions").EnumerateArray())
    {
        if (!e.TryGetProperty("FieldDefinitions", out var fields) || fields.ValueKind != JsonValueKind.Array)
        {
            continue;
        }
        foreach (var f in fields.EnumerateArray())
        {
            var name = f.GetProperty("Name").GetString() ?? "";
            if (name.StartsWith("ufc_", StringComparison.Ordinal))
            {
                set.Add($"{e.GetProperty("Name").GetString()}.{name}");
            }
        }
    }
    return set;
}

// v2 token endpoint — credentials go in the body, never in headers.
static async Task<string> TokenAsync(HttpClient c, Dictionary<string, string> body)
{
    using var r = await c.PostAsync($"{BaseUrl}/api/security/token/v2",
        new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> UiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against `Customer` (one field only for the token without a `username`) and `Order` (same set). With `CONSUMER_USERNAME` set, the Python program reported the same nine fields for both identities.

> **Credit:** Kevin Green ([Topic227758](https://forums.p21ww.org/Topic227758.aspx)) and Caleb Monteil, P21WWUG Forum104: `ufc_*` fields fail with *Invalid column name* and are missing from the API user's `/definition` when that user does not have the screen version. The symptom is verified here; the screen-version-and-role cause is not. *Verified by @mrwuss* ([#233](https://github.com/mrwuss/p21-api-documentation/issues/233)).

---

## IgnoreDisabled

`IgnoreDisabled: true` does more than suppress errors — it is the documented unlock for writing through **system-disabled columns** and **disabled sub-tabs** that the Transaction API otherwise cannot touch:

- Forms whose defaults carry read-only/system columns (e.g. bin maintenance flags) fail with `General Exception: Column is disabled: <column>` unless the flag is set.
- Some grids that live on a disabled sub-tab (e.g. job contract **BINS** quantities) accept keyed edits once the flag is set — see [Editing Bin Quantities](#editing-bin-quantities-on-an-existing-contract).

Two placement rules:

1. **`IgnoreDisabled` goes at the payload top level** — alongside `Name` and `Transactions`. Placed inside a Transaction object it is **silently ignored**, and every transaction fails with `Column is disabled: <column>`.
2. It applies to the whole TransactionSet — there is no per-transaction form.

```json
{
    "Name": "JobContractPricing",
    "UseCodeValues": false,
    "IgnoreDisabled": true,
    "Transactions": [ ... ]
}
```

> **Caution:** the flag lets edits through columns P21 normally protects. Only send fields you intend to change, and verify results after the first run.
>
> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) for mapping the placement failure mode and the disabled-tab unlock behavior.

> **It is not a universal unlock — and it can hide the failure.** On P21 26.1, writes to the JobContractPricing `VALUES.values` element are refused with `General Exception: Tab page is disabled and cannot be selected`. Adding `IgnoreDisabled: true` flips the response to `Summary: {"Failed": 0, "Succeeded": 1}` / `Status: "Passed"` and **writes nothing** — the echoed response even drops the affected DataElements, so the omission is invisible in the response body. The same false success reproduces on the JobContractPricing header column `corp_address_id`, on `Order`'s `LINE_NOTE.line_note`, on `ProductionOrder`'s header-note grid (`PROD_ORDER_HDR_NOTE_TAB.prod_order_hdr_note_tab`), and on `SalesPricePage`'s `USED BY.price_book_x_page` link. That is five surfaces across four services, which marks it as platform behavior. **Always read back after a write that used this flag.** Detail: [VALUES Writes Are Refused on 26.1](#values-writes-are-refused-on-261) and [Breaking Changes entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing).

---

## UseCodeValues

This setting controls how dropdown/checkbox values are interpreted:

| UseCodeValues | Pass | Example |
|---------------|------|---------|
| `false` (default) | Display value | `"Cancelled": "ON"` |
| `true` | Code value | `"Cancelled": "Y"` |

**Recommendation**: Use `false` (display values) for better readability — this is also Epicor's own guidance: *"It is recommended to use display value using UseCodeValues = false (which is the default)."* The accepted display values for a field are published as `ValidValues` in its [service definition](#get-service-definition). (Exception: some report services require code values — see [PDF Report Generation](#pdf-report-generation).)

### Labels vs What the Database Stores (code_p21)

For enum-style columns, the API's display labels come from the **`code_p21`** table (`language_id = 9`), but the database stores the integer **`code_no`** — which is what OData reads return. When you verify a write via OData, map the numbers back to labels with:

```sql
SELECT code_no, code_description
FROM code_p21
WHERE language_id = '9';
```

Verified examples (JobContractPricing cost/pricing enums):

| Enum | Label → code_no |
|------|-----------------|
| Cost type (`*_cost_type_cd`) | `Order`=222, `Source`=220, `Value`=227, `None`=300 |
| Pricing method (`job_price_line.pricing_method`) | `Price`=221, `Source`=220, `Pricing Libraries`=234, `None`=300 |
| Calc method (`*_calc_method_cd`) | `Multiplier`=211, `Percentage`=230, `Difference`=228, `Mark up`=229 |
| Row status (`row_status_flag`) | `Active`=704, `Delete`=700 |

*(Credit: [Alex Westemeier](https://github.com/AWestemeier) — maps verified against `code_p21`.)*

> **The mapping is for reading, not writing.** `row_status_flag` is typed `Long`, which invites sending the integer — but under `UseCodeValues: false` the API rejects `"700"` and `"704"` alike with `Invalid row_status_flag value`. Use these numbers to interpret an OData read; send the label. See [Customer Service — Removing a Salesrep Grid Row](#customer-service-removing-a-salesrep-grid-row).

---

## Reading One Record -- POST /transaction/get

`POST /api/v2/transaction/get` is the Transaction API's read side. It is a **POST despite being called "get"** — the key you are looking up travels in the body, not the query string, so a GET against this path is not the call you want.

Give it a service name and the key identifying one record, and it returns **that record as a complete TransactionSet** — every populated field across every tab of the window, in the same shape you would POST back to `/transaction`. Examples throughout this doc use it as the read-back after a write; the same call is also the fastest way to see what a window actually holds.

### When this, and when OData

Both read data and neither writes. They differ in shape, and the choice is usually obvious once stated:

| | `POST /transaction/get` | OData |
|---|---|---|
| **Scope** | One record | Many records |
| **Breadth** | The whole window — every tab assembled for you | One table or view per query |
| **Joins** | Already done, exactly as the window does them | Yours to do — chain queries by `_uid` or build a view |
| **Use it for** | Inspecting or cloning a single order/item/customer, verifying a write | Reporting, exports, bulk lookups, dashboards |

The practical difference is the assembly. Pulling one item's full picture over OData means knowing that `inv_mast`, `inv_loc`, `inventory_supplier` and friends go together and querying each; `/transaction/get` returns what the window shows, already joined. Past one record, that advantage inverts and OData wins outright.

### Clone an existing record

Because the response is shaped like a request, the read output is a ready-made template: **read one record, change the key field, POST the result to `/transaction`.** It is the practical way to duplicate a well-configured record rather than reconstructing it field by field — a "standard CSR" user copied to a new hire, a customer or location modeled on an existing one, an item cloned from its nearest sibling.

Expect to edit the payload rather than replaying it verbatim, and budget for these:

- **Disabled and auto-generated fields come back in the response** even though you cannot write them. On `Order` the replay stops one field at a time — `Column is disabled: customer_name`, then `Column is disabled: company_id` — because the read returns display columns the window computes rather than accepts. `IgnoreDisabled: true` is the usual reach, but it is **not a reliable unlock** and it can report success while writing nothing; see [IgnoreDisabled](#ignoredisabled) and [Breaking Changes entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing). Deleting the offending fields is the cleaner fix, and **[`GET /api/v2/basics/{name}`](#endpoints) is a good filter to delete them by** — intersecting the read-back with the `basics` field list (then adding back the keys `basics` omits) turned a failing verbatim replay of a two-line order into a clean clone in one pass.
- **Popups, locked tabs and stale references** (a location that no longer exists, say) stop the replay the same way they would stop any other transaction. So does ordinary cross-field validation on values that were fine on the original record: a verbatim replay of a same-day order failed on `The Expedite Date must be on or before the Required Date`, because the read hands back both dates and the window re-validates them on the way in.
- **Read the clone back** before treating it as done. A partially-applied clone reports success like any other transaction.

### Reading several records in one call

`TransactionStates` is a list, and it behaves like one: give it *N* key sets and the response carries *N* `Transactions`, each a complete record.

```json
{
  "ServiceName": "Order",
  "TransactionStates": [
    {"DataElementName": "TABPAGE_1.order", "Keys": [{"Name": "order_no", "Value": "1000001"}]},
    {"DataElementName": "TABPAGE_1.order", "Keys": [{"Name": "order_no", "Value": "1000002"}]}
  ]
}
```

Size the request with that in mind — one `Order` record is a few hundred KB of JSON, so this is a way to fetch a handful of records, not a bulk export. For anything wider, use OData.

**There is no server-side subsetting** (probed on 26.1): the response envelope's `Query`, `FieldMap` and `TransactionSplitMethod` fields are echo-only on this endpoint — sending them back populated, or adding element-list fields, changes nothing (byte-identical response). Keying a `TransactionState` on a `List` element (`TP_ITEMS.items` by `oe_order_item_id`) fails the read outright. You always get the whole window; filter client-side.

*(Section contributed from a community session, Felipe Maurer, 2026; verified against a 26.1 tenant, August 2026 — 102 elements returned for one `Order`, and two `TransactionStates` returning two `Transactions`.)*

---

## Async Operations

For long-running operations, use the async endpoint. Async requests run in a dedicated session (avoiding session pool contamination) but have a limited queue.

> **Queue capacity:** The server defaults to only **2 concurrent async requests** (`AsyncRequests.QueueCapacity` in Web.config). Additional requests are queued and may time out under heavy load. Plan batch operations accordingly.

### Submit Async Request

```http
POST /api/v2/transaction/async
```

The body is the same TransactionSet you would POST to `/transaction`. The response (verified 26.1, August 2026 — HTTP **200**, not the 202 documented for earlier versions) is a **status wrapper**, the same shape the status GET returns:

```json
{
    "RequestId": "c27a95d8-4a4e-4183-9d86-7be1dd242f92",
    "RequestType": "V2 Transaction",
    "Key": "N/A",
    "StartDate": "2026-08-19T19:55:58.78-05:00",
    "CompletedDate": null,
    "Status": 3,
    "CallbackResult": null,
    "Messages": null
}
```

### Check Status

```http
GET /api/v2/transaction/async?id={RequestId}
```

Once the run finishes, `CompletedDate` is set and `Status` flips to `2`:

```json
{
    "RequestId": "c27a95d8-...",
    "CompletedDate": "2026-08-19T19:56:00.317",
    "Status": 2,
    "Messages": "{\"Results\": {...}, \"Messages\": [], \"Summary\": {\"Failed\": 0, \"Succeeded\": 1, \"Other\": 0}}"
}
```

Two traps in this wrapper, both verified by running a valid and an invalid transaction side by side:

- **`Status` is queue state, not outcome.** `3` = queued/running, `2` = completed — and it is `2` for a transaction that **failed** exactly as for one that succeeded. Do not branch on it.

  *(Epicor's SDK describes this field as the strings `Active`, `Complete` or `Failed`. On 26.1 it is an integer, and there is no `Failed` state — a failed transaction completes as `2` and reports its failure only in the inner envelope. Handle both spellings if you support older builds.)*
- **The outcome is double-encoded.** `Messages` is a **JSON string** containing the complete synchronous-style envelope (`Results` / `Messages` / `Summary`) — parse the wrapper, then `json.loads(wrapper["Messages"])`, and read `Summary.Failed` and the inner `Messages` there. The failed run's business-rule text appears only at that inner level.

**What the immediate response does and does not tell you.** The submit returns in milliseconds with a request ID, and that is an acknowledgement of *queueing only* — not of validation, and not of success. A transaction that the synchronous endpoint would have rejected returns a perfectly normal request ID here. The status GET is where the outcome lives, and it carries the same `Messages` the synchronous call would have returned — a request that failed shows its `Failed` count and the business-rule text (*"You cannot cancel an order that is fully invoiced"*, for instance) only once you go and read it. Treat the request ID as something you must persist and follow up on; work submitted and never checked is work whose outcome nobody knows.

### Callbacks instead of polling

`/async` makes you poll. **`/async/callback` doesn't** — it takes a webhook spec alongside the transaction and calls you when the work finishes. This is the endpoint to reach for when "persist the request ID and follow up" is awkward, which is most of the time.

The body wraps the ordinary TransactionSet in an envelope:

```json
POST /api/v2/transaction/async/callback
{
  "Content": { "Name": "Order", "UseCodeValues": false, "Transactions": [ ... ] },
  "Callback": {
    "Url": "https://your-listener.example.com/p21-hook",
    "Method": "POST",
    "ContentType": "application/json",
    "Headers": [ {"Name": "X-Api-Key", "Value": "..."} ]
  }
}
```

- `ContentType` is `application/xml` or `application/json`
- `Headers` is a list — use it to authenticate the call *into* your own receiver
- **What P21 posts to your URL is the `AsyncRequest`** — the same object the status GET returns, so parse it exactly as described above (including the double-encoded `Messages` string)

`CallbackResult` on the status object then tells you how *your* endpoint responded — e.g. `Success : 200 (OK)`. On a plain `/async` submit it stays `null`, which is why it looks like a dead field until you use callbacks.

*(Envelope from the Epicor SDK Transaction API reference guide, served at `{middleware}/docs/p21sdk/index.html#/transaction/reference-guide`. Not exercised here — it needs a P21-reachable listener.)*

> **There is no cancel.** Once transactions are queued there is no endpoint to stop them — probed on a 26.1 tenant, every cancel-shaped route 404s (`DELETE /api/v2/transaction/async/{id}`, `DELETE /api/v2/transaction/{id}`, `POST /api/v2/transaction/async/cancel`), and `DELETE /api/v2/transaction/async` returns 405: the route exists, for POST only — a loop that submits 50,000 wrong requests will run all 50,000, and every one fires the same DynaChange rules, alerts and event rules a synchronous call would. This is the endpoint's real hazard: it removes the natural backpressure of waiting for each response, so a payload bug that a synchronous run would have surfaced on record one instead surfaces after the whole batch has landed. Validate the payload synchronously against a single record before submitting a batch async. *(Community session, Felipe Maurer, 2026.)*

### With Callback

Use the callback endpoint to receive notification when complete:

```json
{
    "Content": {
        "Name": "Order",
        "Transactions": [...]
    },
    "Callback": {
        "Url": "https://p21.example.com/webhook",
        "Method": "POST",
        "ContentType": "application/json",
        "Headers": [
            {"Name": "X-API-Key", "Value": "your-key"}
        ]
    }
}
```

---

## Commands Endpoint

Some P21 services **cannot** use the standard `/api/v2/transaction` endpoint. These must use the commands endpoint instead:

```http
POST /api/v2/commands
```

### Services Requiring Commands Endpoint

| Service | Purpose |
|---------|---------|
| `TransferPalletShipping` | Pallet transfer shipping |
| `SupplierNotepad` | Supplier notes |
| `VendorNotepad` | Vendor notes |
| `ItemNotepad` | Item notes |
| `CustomerPartNumberNotes` | Customer part number notes |
| `RestateForeignCurrencyAccount` | Foreign currency restatement |
| `ServiceNoteTemplate` | Service note templates |
| `ReverseARPayment` | AR payment reversal |
| `VATReturnWorksheet` | VAT return processing |
| `SlabAdjustment` | Slab adjustments |
| `ContainerBuilding` | Container building |

> **Important:** If you send these services to the standard `/transaction` endpoint, they will fail. Always check the service documentation or test with the Service Explorer to determine which endpoint to use.

### Request Shape

`/commands` does not take a TransactionSet. It takes an **ordered list of interactive commands** — it is the Interactive API's window-driving model exposed as one stateless POST. That is exactly why these services live here: they need row selection, tool clicks and drag-and-drop controls that a declarative TransactionSet cannot express.

```json
POST /api/v2/commands
{
  "Requests": [
    {"Action": 0, "DetailLevel": 0, "Args": {"ServiceName": "ItemNotepad"}},
    {"Action": 2, "DetailLevel": 0, "Args": {"List": [
        {"DatawindowName": "tp_1_dw_1", "FieldName": "inv_mast_item_id", "Value": "WIDGET-001"},
        {"DatawindowName": "tp_1_dw_1", "FieldName": "topic",            "Value": "API NOTE"},
        {"DatawindowName": "tp_1_dw_1", "FieldName": "note",             "Value": "Note text"}]}},
    {"Action": 5, "DetailLevel": 0, "Args": {"DatawindowName": "tp_17_dw_dragdrop", "Row": 2}},
    {"Action": 9, "DetailLevel": 0, "Args": {"ToolName": "cb_select", "Row": 0}},
    {"Action": 6, "DetailLevel": 0},
    {"Action": 1, "DetailLevel": 0}
  ]
}
```

Each entry runs in order against one implicit window; the response returns one `Result` per request, carrying the same `Events` the Interactive API emits:

```json
{"Status": 1, "Results": [
  {"Result": {"WindowId": "...", "Status": 1, "Events": [{"Name": "windowopened", ...}], "Messages": []}, "Data": null},
  ...
]}
```

Watch the **save** entry's events for `savesucceeded`, and read the record back — `Status: 1` on the envelope is not proof, exactly as on `/transaction`.

#### Action codes

Verified against a 26.1 tenant (August 2026) by running each value and reading the response:

| `Action` | Meaning | `Args` |
|---|---|---|
| `0` | Open the window | `ServiceName` |
| `1` | Close the window | — |
| `2` | Change data (batched) | `List[]` of `DatawindowName` / `FieldName` / `Value` |
| `5` | Select a row | `DatawindowName`, `Row` |
| `6` | Save | — |
| `9` | Run a tool (button) | `ToolName`, `Row` |

`3` and `4` are real but unmapped: `4` with a `DatawindowName` returns `Status: 2` (Failure), while `3` with any argument shape — and `4` with none — returns **HTTP 204**. `7`, `8`, and `10`+ return an **empty HTTP 500**, the not-implemented signature seen elsewhere on 26.1.

> **A `204` empties the entire response, not just that step.** One unrecognised action mid-batch and you get a zero-length body — no `Results` array, no per-step statuses, nothing to inspect about the steps that *did* run. Parse defensively: check for a body before calling `.json()`, and treat a 204 as "the batch told you nothing", not as success. `DetailLevel` was `0`/`1`/`2` across these probes with no observable difference; its effect is undocumented.

> **This is the sanctioned path for notepads.** Verified end-to-end on 26.1 (August 2026): the payload above wrote an item note — including satisfying the mandatory **drag-and-drop area selector** via `Action 5` (select a row in `tp_17_dw_dragdrop`) then `Action 9` (`cb_select`) — returned `savesucceeded`, and the row was confirmed in the `note` table. See [Limitations](#limitations) for how this relates to the `/transaction` endpoint's refusal of the same services.

#### Adding many item notes

One POST per note is enough. The interactive route needs a session and about 15 calls for the same note. Send the steps above with every date in the `Action 2` list:

```json
{"Action": 2, "DetailLevel": 0, "Args": {"List": [
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "inv_mast_item_id", "Value": "WIDGET-001"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "topic",            "Value": "API NOTE"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "note",             "Value": "Note text"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "activation_date",  "Value": "2026-12-25 00:00:00"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "expiration_date",  "Value": "2049-12-31"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "mandatory",        "Value": "N"},
    {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "entry_date",       "Value": "2026-12-25"}]}}
```

- **Always send `entry_date`.** Left out, P21 fills it, and the default can be wrong: 55 of 112 notes were stored with a date 34 days in the past, and the save still reported `savesucceeded`. With the field sent, 28 of 28 notes held the right date. The likely cause is a pooled worker that keeps the date it started with; that was not traced. Do not trust a defaulted date from this endpoint.
- **Find the area's row first.** `Action 5` takes a row number, not an area name. Read `tp_17_dw_dragdrop` once from an open `ItemNotepad` window, take the row of the area you want, and check `note_area` after each save.
- **A refused field empties the whole answer.** An invalid value in the `Action 2` list returned HTTP 204 with no body, and nothing was saved. The interactive window returns HTTP 400 and the reason for the same value, so use it to find out what was refused.
- **After any failure, look for the note before you retry.** P21 accepts duplicate notes.
- **To delete a note**, send `inv_mast_item_id`, then `note_id`, then `delete_flag` = `Y`, and save. It is a soft delete: `note.row_status_flag` becomes `700`. The window shows the field as `704` or `700`, but `Delete`, `Deleted` and `700` are refused as `Invalid delete_flag value`.

Several requests can run at once on one token, with no interactive session to share:

| Requests at once | Notes | Notes a minute | Mean seconds a request |
|---|---|---|---|
| 1 | 27 | 122 | 0.30 |
| 2 | 27 | 385 | 0.20 |
| 4 | 27 | 658 | 0.20 |
| 6 | 27 | 923 | 0.21 |

The rates include a SQL read before and after each note, and leave out the first note of each step. No request failed, and no note was lost, doubled or given a wrong area. Each step lasted 2 to 14 seconds on an otherwise idle tenant, so measure your own before you rely on a long run. More than 6 at once was not tried.

> **Verified** on a 26.1 test tenant, 2026-12-25 ([#356](https://github.com/mrwuss/p21-api-documentation/issues/356)): 140 notes on 28 items, each read back from `note` and `note_area`, then all 140 deleted the same way.

---

## Special Scenarios

### Field and DataElement Ordering

Some services require specific ordering of DataElements or Edits within a request. The API processes them sequentially, and some fields trigger validation or auto-population of other fields.

#### The general rule: repeat the element pair, don't batch it

The Transaction API replays a payload the way an operator would work the window: it applies elements top to bottom, and a child element attaches to **whichever parent row is current at that point in the sequence**. So when several parent rows each need child data on another tab, repeat the pair per row rather than sending all the parents and then all the children:

```text
Correct:  item A → its detail A → item B → its detail B
Wrong:    item A → item B → detail A → detail B
```

The second form doesn't error — it applies both details to whatever row was current, which is the last one. Verified on a 26.1 tenant with a two-line order and `TP_EXTDINFO.extd_info`: sending `item A → item B → extd "EXT-FOR-A" → extd "EXT-FOR-B"` returns `Succeeded: 1` with no messages and lands **both** descriptions on line 2, last one winning, leaving line 1's `extended_desc` null. The interleaved sequence puts each description on its own line. An element may appear **as many times as you need** in a single transaction; a ten-line order that also sets extended info per line is ten repetitions of the pair, in order. This is the same rule the lot-item and break-line cases below are specific instances of. *(General statement of the rule: community session, Felipe Maurer, 2026; verified August 2026.)*

**Credit Card Payment Orders:**
DataElements must appear in this order — the two payment elements go **after every other element in the request**, not in window order:
1. Order header (`TABPAGE_1.order`)
2. Items (`TP_ITEMS.items`)
3. Remittances (`TP_REMITTANCES.remittances`) — `payment_type_id`, `payment_amount`, `payment_desc`
4. CC Transaction Response (`TP_CCTRANSACTIONRESPONSE.cctransactionresponse`)

The CC element carries the result of an authorization performed **elsewhere** — the API takes the outcome, never card entry (see [Limitations](#limitations)). Its fields: `auth_amount`, `cc_authorized_number`, `cc_authorized_date`, `retrieval_ref_number`, **`payment_account_id`** (the stored-payment token), `cc_number` (masked, e.g. `************6781`), `cc_expiration_date`, `payment_number`. The token plausibly originates from the `api/cardstorage` REST family listed on the middleware's [API Reference page](05-Entity-API.md#discovering-what-your-tenant-actually-exposes); that link is unverified here.

**Task — `target_date` before `start_date`:**
The Task window validates that start ≤ target, and **both default to today**. Setting `start_date` first validates it against a target that is still the default, and the transaction fails. Put `target_date` (and `target_minute`) **earlier in the `Edits` array** than `start_date`. Same class of bug as `pricing_method` before `price` — the API replays edits in order and each one validates as it lands.

The Task service form is `Form.form`, keyed on `activity_trans_no`, carrying `subject`, `target_date`/`target_minute`, `start_date`/`start_minute`, `completed_flag`, `reminder_time_offset` + `reminder_time_offset_cd` (e.g. `"Minute(s)"`), `activity_id`, `assigned_to_id`, `contact_id`, `transaction_type_cd`. *(From the Epicor SDK Transaction API reference guide; the ordering rule is Epicor's own, not re-tested here.)* A create with `transaction_type_cd` = `Inventory Return` and `transaction_no`, and a keyed update, are verified on play 26.1.6004.0: see [04 § A task linked to the return stays writable](04-Interactive-API.md#a-task-linked-to-the-return-stays-writable) (`company_id` is a disabled column on create).

**Customer — `use_vendor_contracts_flag` before `job_pricing`:**
On `TABPAGE_7.tp_7_dw_7`, `job_pricing` is disabled until `use_vendor_contracts_flag` is `N`. Put `use_vendor_contracts_flag = N` earlier in the `Edits` array than `job_pricing = Y`; see [Customer Service — Turning On Job/Contract Pricing](#customer-service-turning-on-jobcontract-pricing).

**Multiple Lot Items:**
When creating items with lot tracking, interleave item and lot DataElements:
1. Item 1 → Lot 1
2. Item 2 → Lot 2
3. *(not: Item 1 → Item 2 → Lot 1 → Lot 2)*


**SalesPricePage Fields:**
1. `price_page_type_cd` — triggers type-specific validation
2. `company_id` — required before product group
3. `product_group_id` or `discount_group_id`
4. `supplier_id`
5. Other fields...

---

## Examples

### Get Service Definition

#### What `Required` actually means

The definition is the authoritative field map — element names, `DataType`, `KeyFields`, and the `ValidValues` behind dropdowns are all reliable. **`Required` is not.** It reflects the *window's* field metadata, not the API's contract, and it is wrong in both directions:

**Marked required, must be omitted.** `Order`'s `TABPAGE_1.order` marks **`company_id`** as `Required: true` — and `company_id` is a [disabled column](#order-service-gotchas) that fails the whole transaction with `Column is disabled: company_id`. The same pattern is reported on `PurchaseOrder` (`division_id`) and `ConvertPOToVoucher` (`company_id`, `branch_id`, `period`, `year_for_period`), all of which default correctly when left out. Across the committed definitions, **571 of 7,539 fields (7.6%) carry the flag**, so this is not a rare mislabel.

**Marked optional, actually required.** The reverse also happens — `JobContractPricing`'s `contract_no` is marked optional and a create without it fails outright (see [its service entry](#jobcontractpricing-service)).

> **Derive the minimum payload empirically.** Start from a known-good example, add fields until the write passes, and stop. Padding a payload to satisfy `Required` is a reliable way to hit `Column is disabled` — and because a Transaction is [atomic](#what-failed-actually-guarantees), one padded field fails the entire thing.
>
> This is also why [`GET /api/v2/basics/{name}`](#endpoints) both omits fields you need and includes fields you cannot write: it is generated as `KeyFields ∪ Required`, so it inherits every one of these errors.

> **Probing a field in isolation can give a false negative.** Whether a column is disabled is decided **after the window loads its record**, so a minimal probe that fails validation earlier never reaches the check. Sending `company_id` to `ConvertPOToVoucher` with no valid PO fails on `No receipts have been selected` — looking, misleadingly, like an accepted field. Send the same field in a *complete, otherwise-valid* payload and you get the truth: `Column is disabled: company_id`. Both observed here on the same tenant an hour apart. **Test disabled-ness in context, never in isolation.**

*(Verified on a 26.1 tenant, August 2026. The `PurchaseOrder` / `ConvertPOToVoucher` cases were reported by [Alex Westemeier](https://github.com/AWestemeier) and are confirmed here — including the `company_id` refusal, once probed in a full voucher payload.)*

<!-- tabs -->
```python
"""Print a Transaction API service definition -- elements, keys, and field names."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SERVICE_NAME = "Order"                    # any name from GET /api/v2/services
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    response = client.get(
        f"{ui_server}/api/v2/definition/{SERVICE_NAME}", headers=headers
    )
    response.raise_for_status()
    definition = response.json()

    # definition["Template"] is a blank payload template for creating records.
    # The elements live under TransactionDefinition.DataElementDefinitions.
    elements = definition["TransactionDefinition"]["DataElementDefinitions"]
    print(f"{SERVICE_NAME}: {len(elements)} DataElements")
    for element in elements:
        print(f"  {element.get('Name')}"
              f"  Type={element.get('Type')}"
              f"  Datawindow={element.get('DatawindowName')}"
              f"  Keys={element.get('KeyFields')}")

    # The API field Name is frequently NOT the underlying column name --
    # DbColumnName is what maps a field back to the table you know.
    first = elements[0]
    print(f"\nFirst 10 fields on {first.get('Name')}:")
    for field in first.get("FieldDefinitions", [])[:10]:
        print(f"  {str(field.get('Name')):<30}"
              f" db={str(field.get('DbColumnName')):<30}"
              f" type={field.get('DataType')} required={field.get('Required')}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string ServiceName = "Order";                    // any name from GET /api/v2/services
// ---------------------------------------------------------------------------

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

var response = await client.GetAsync($"{uiServer}/api/v2/definition/{ServiceName}");
response.EnsureSuccessStatusCode();

using var definition = JsonDocument.Parse(await response.Content.ReadAsStringAsync());

// definition.RootElement.GetProperty("Template") is a blank payload template for
// creating records. The elements live under TransactionDefinition.DataElementDefinitions.
var elements = definition.RootElement
    .GetProperty("TransactionDefinition")
    .GetProperty("DataElementDefinitions");

Console.WriteLine($"{ServiceName}: {elements.GetArrayLength()} DataElements");
foreach (var element in elements.EnumerateArray())
{
    Console.WriteLine(
        $"  {element.GetProperty("Name")}" +
        $"  Type={element.GetProperty("Type")}" +
        $"  Datawindow={element.GetProperty("DatawindowName")}" +
        $"  Keys={element.GetProperty("KeyFields")}");
}

// The API field Name is frequently NOT the underlying column name --
// DbColumnName is what maps a field back to the table you know.
var first = elements[0];
Console.WriteLine($"\nFirst 10 fields on {first.GetProperty("Name")}:");
foreach (var field in first.GetProperty("FieldDefinitions").EnumerateArray().Take(10))
{
    Console.WriteLine(
        $"  {field.GetProperty("Name"),-30}" +
        $" db={field.GetProperty("DbColumnName"),-30}" +
        $" type={field.GetProperty("DataType")} required={field.GetProperty("Required")}");
}

// --- helpers ---------------------------------------------------------------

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

The definition is the **authoritative schema map** for a service. The response shape is `{"Name": ..., "TransactionDefinition": {"KeyDefinitions": [...], "DataElementDefinitions": [...]}, "Template": {...}}` — the elements live under `TransactionDefinition.DataElementDefinitions`. Each element carries:

| Field | Description |
|-------|-------------|
| `Name` | DataElement name used in payloads (e.g., `TABPAGE_7.tp_7_dw_7`) |
| `DatawindowName` | Underlying datawindow (e.g., `d_update_po_hdr_notes_po_entry`) |
| `Type` | `Form` or `List` |
| `KeyFields` | Fields that identify a row in `Keys` (e.g., `["note_id"]`) |
| `FieldDefinitions[]` | Every writable field — `Name`, `DbColumnName`, `DataType`, `Required` |
| `ParentText`, `BusinessObjectName` | Display/back-end context for the element |

Use it to discover which tab/datawindow a given table lives on and exactly which column names and required fields a write needs. The API field `Name` is frequently **not** what you'd guess from the underlying table column — check `DbColumnName` in `FieldDefinitions` to map between the two.

> **Warning — don't derive `TABPAGE_N` from the visible tab order:** `TABPAGE_N` names are **not** sequential with the tabs visible in the P21 UI — windows carry many disabled/hidden tab pages (PurchaseOrder has 37), so the grid that *looks* like the second tab can be `TABPAGE_17` (`tp_17_dw_17`). When cross-referencing the definition against live Interactive calls, match on the **datawindow name** (`tp_N_dw_N` / `d_...`) or read the Interactive window's `TabPageList` (`GET /api/ui/interactive/v2/window?id={windowId}`) — never count tabs on screen. On the servers tested (25.2/26.x), the Interactive window's `TABPAGE_N` names matched the definition's 1:1.

### Create Order

<!-- tabs -->
```python
"""Create a sales order, then read the created order back by its order_no."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
CUSTOMER_ID = "100198"                    # customer the order is placed for
SOURCE_LOC_ID = "100"                     # effectively required -- see the gotchas below
SALES_LOC_ID = "100"                      # selling location
ITEM_ID = "WIDGET-001"                    # item on the first line
QUANTITY = "1"                            # unit quantity for that line
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def walk(node):
    """Yield every {"Name": ..., "Value": ...} pair anywhere in a response."""
    if isinstance(node, dict):
        if "Name" in node and "Value" in node:
            yield node["Name"], node["Value"]
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    payload = {
        "Name": "Order",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                {
                    "Name": "TABPAGE_1.order",
                    "Type": "Form",
                    "Keys": [],
                    "Rows": [{
                        "Edits": [
                            {"Name": "customer_id", "Value": CUSTOMER_ID},
                            # Omit source_loc_id and the save fails with a
                            # "Jurisdiction ID for Order Header Tax" error.
                            {"Name": "sales_loc_id", "Value": SALES_LOC_ID},
                            {"Name": "source_loc_id", "Value": SOURCE_LOC_ID},
                        ],
                        "RelativeDateEdits": []
                    }]
                },
                {
                    "Name": "TP_ITEMS.items",
                    "Type": "List",
                    "Keys": [],
                    "Rows": [{
                        "Edits": [
                            {"Name": "oe_order_item_id", "Value": ITEM_ID},
                            {"Name": "unit_quantity", "Value": QUANTITY}
                        ],
                        "RelativeDateEdits": []
                    }]
                }
            ]
        }]
    }

    response = client.post(f"{ui_server}/api/v2/transaction", headers=headers, json=payload)
    response.raise_for_status()          # HTTP 200 does NOT mean the write succeeded
    result = response.json()
    print("Summary:", result.get("Summary"))
    for transaction in result.get("Results", {}).get("Transactions", []):
        print("  Transaction status:", transaction.get("Status"))
    for message in result.get("Messages") or []:
        print("  Message:", message)

    # ---- read-back: the only proof the order landed -------------------------
    # The generated order_no comes back in the result rows.
    order_no = next((value for name, value in walk(result) if name == "order_no"), None)
    print("Created order_no:", order_no)

    if order_no:
        read_back = client.post(
            f"{ui_server}/api/v2/transaction/get",
            headers=headers,
            json={
                "ServiceName": "Order",
                "TransactionStates": [{
                    "DataElementName": "TABPAGE_1.order",   # KeyFields: ["order_no"]
                    "Keys": [{"Name": "order_no", "Value": order_no}],
                }],
            },
        )
        read_back.raise_for_status()

        wanted = {"order_no", "customer_id", "order_date"}
        for name, value in walk(read_back.json()):
            if name in wanted:
                print(f"  {name} = {value}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CustomerId = "100198";                    // customer the order is for
const string SourceLocId = "100";                      // effectively required -- see gotchas
const string SalesLocId = "100";                       // selling location
const string ItemId = "WIDGET-001";                    // item on the first line
const string Quantity = "1";                           // unit quantity for that line
// ---------------------------------------------------------------------------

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

var payload = new
{
    Name = "Order",
    UseCodeValues = false,
    Transactions = new[] {
        new {
            Status = "New",
            DataElements = new object[] {
                new {
                    Name = "TABPAGE_1.order",
                    Type = "Form",
                    Keys = Array.Empty<string>(),
                    Rows = new[] {
                        new { Edits = new[] {
                            new { Name = "customer_id", Value = CustomerId },
                            // Omit source_loc_id and the save fails with a
                            // "Jurisdiction ID for Order Header Tax" error.
                            new { Name = "sales_loc_id", Value = SalesLocId },
                            new { Name = "source_loc_id", Value = SourceLocId },
                        }}
                    }
                },
                new {
                    Name = "TP_ITEMS.items",
                    Type = "List",
                    Keys = Array.Empty<string>(),
                    Rows = new[] {
                        new { Edits = new[] {
                            new { Name = "oe_order_item_id", Value = ItemId },
                            new { Name = "unit_quantity", Value = Quantity }
                        }}
                    }
                }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();     // HTTP 200 does NOT mean the write succeeded

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
Console.WriteLine($"Summary: {result.RootElement.GetProperty("Summary")}");
if (result.RootElement.TryGetProperty("Results", out var results)
    && results.TryGetProperty("Transactions", out var resultTransactions))
{
    foreach (var transaction in resultTransactions.EnumerateArray())
        Console.WriteLine($"  Transaction status: {transaction.GetProperty("Status")}");
}
if (result.RootElement.TryGetProperty("Messages", out var messages))
{
    foreach (var message in messages.EnumerateArray())
        Console.WriteLine($"  Message: {message}");
}

// ---- read-back: the only proof the order landed ---------------------------
// The generated order_no comes back in the result rows.
string? orderNo = null;
foreach (var (name, value) in Walk(result.RootElement))
{
    if (name == "order_no") { orderNo = value; break; }
}
Console.WriteLine($"Created order_no: {orderNo}");

if (!string.IsNullOrEmpty(orderNo))
{
    var getPayload = new
    {
        ServiceName = "Order",
        TransactionStates = new[]
        {
            new
            {
                DataElementName = "TABPAGE_1.order",     // KeyFields: ["order_no"]
                Keys = new[] { new { Name = "order_no", Value = orderNo } },
            }
        }
    };

    var readBackResponse = await client.PostAsync(
        $"{uiServer}/api/v2/transaction/get",
        new StringContent(JsonSerializer.Serialize(getPayload), Encoding.UTF8, "application/json"));
    readBackResponse.EnsureSuccessStatusCode();

    using var readBack = JsonDocument.Parse(await readBackResponse.Content.ReadAsStringAsync());
    var wanted = new HashSet<string> { "order_no", "customer_id", "order_date" };
    foreach (var (name, value) in Walk(readBack.RootElement))
    {
        if (wanted.Contains(name))
            Console.WriteLine($"  {name} = {value}");
    }
}

// --- helpers ---------------------------------------------------------------

// Yield every {"Name": ..., "Value": ...} pair anywhere in a response.
static IEnumerable<(string Name, string Value)> Walk(JsonElement node)
{
    if (node.ValueKind == JsonValueKind.Object)
    {
        if (node.TryGetProperty("Name", out var name) && node.TryGetProperty("Value", out var value))
            yield return (name.ToString(), value.ToString());
        foreach (var property in node.EnumerateObject())
            foreach (var pair in Walk(property.Value))
                yield return pair;
    }
    else if (node.ValueKind == JsonValueKind.Array)
    {
        foreach (var item in node.EnumerateArray())
            foreach (var pair in Walk(item))
                yield return pair;
    }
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

#### Order Service Gotchas

All verified live (credit: [Alex Westemeier](https://github.com/AWestemeier)):

- **Send `quote` = `OFF` as the first header edit.** On play 26.1.5950.0, 2026-10-10, an `Order` create without it saved a **quote** (`oe_hdr.projected_order = 'Y'`) for the password user, and a pick ticket for it was then refused. With `quote = OFF` the same payload saved a real order (`projected_order = 'N'`). This is the Transaction API side of [Set `quote` to `OFF` first](04-Interactive-API.md#set-quote-to-off-first-the-window-can-open-in-quote-mode); read `projected_order` back after the save.
- **`source_loc_id` is effectively required.** Omitting it fails with a *"Jurisdiction ID for Order Header Tax"* error — the tax jurisdiction does not auto-populate through the API the way it does in the UI. A ship-to with no tax jurisdiction fails the same way even with `source_loc_id` set, once the order is real (`quote = OFF`) and a line is taxable; a quote saves without it. A realistic header sets `quote`, `customer_id`, `sales_loc_id`, `source_loc_id`, `order_date`, `requested_date`, `po_no`, `taker`, `ship_to_id`, and `contact_id`. **Fix:** send the jurisdiction yourself as a `TP_TAX.tp_tax` List row keyed `jurisdiction_id` (for example the ship-to's state code) in the same transaction — the order then saves with the matching `oe_hdr_tax` row. The header's own `taxable` column is disabled (`Column is disabled: taxable`), so you can't switch tax off instead. *(play, 26.1.5950.0, 2026-10-11 — closes [#197](https://github.com/mrwuss/p21-api-documentation/issues/197))*

  ```json
  {"Name": "TP_TAX.tp_tax", "Type": "List", "Keys": ["jurisdiction_id"],
   "Rows": [{"Edits": [{"Name": "jurisdiction_id", "Value": "KS"}], "RelativeDateEdits": []}]}
  ```

  Add it to the order's `DataElements` after the header element; the value is any valid `tax_jurisdiction.jurisdiction_id`.
- **`requested_date` must be after `order_date`.** The same date trips a date-cascade prompt, which the stateless API can't answer.
- **`company_id` is a disabled column** on the Order window — don't send it.
- **DynaChange prompts are auto-answered with the default** (usually "No"), which silently discards the affected line — e.g. *"order line does not have a PO Cost… proceed? [No]"*. On multi-item orders the remaining lines then cascade-fail. This is a P21 configuration matter (exempt the rule for the API user, or fix the data), not something a payload change can work around — see [DynaChange and Popup Handling](#dynachange-and-popup-handling).
- **Assembly items explode through the Transaction API on 26.1.5950.0.** There is no prompt to answer: an assembly item on `TP_ITEMS.items` is saved the way the Interactive *"add as assembly?"* **Yes** answer saves it. On play 26.1.5950.0, 2026-10-10, a `quote = OFF` Order create with one kit item (`production_order_processing = N`) saved a `B` parent line plus `N` component lines, and one with a production-order assembly (`production_order_processing = Y`, `auto_create_prod_order = N`) saved an `assembly = 'P'` line (`disposition = 'P'`) plus its component lines. Earlier versions of this page said the prompt is auto-answered **No** and the explode is lost; that is not what this build does. What you cannot do here is choose: a plain stock line for an assembly item (the Interactive **No**, `cb_2`) needs the Interactive API — see [Sales Order Entry with Assembly Lines](04-Interactive-API.md#sales-order-entry-with-assembly-lines). Whether an `auto_create_prod_order = Y` item also creates and links its production order on this path was not tested.
- **RMAs are not `Order` records.** An order with `rma_flag = 'Y'` is refused outright: `General Exception: You cannot retrieve an RMA from the Order Entry/Front Counter window.` Use the [`RMA` service](#rma-service-orders-the-order-service-refuses).
- **The same item on two lines collapses to one** with `Keys: []` — `TP_ITEMS.items` folds rows on its declared key (`oe_order_item_id`), last value wins, `Succeeded: 1`, no warning. Add `Keys: ["unit_quantity"]` (or another differing column) when an order legitimately repeats an item — see [Keys — Row Identity and the Collapse Trap](#keys-row-identity-and-the-collapse-trap).
- The created `order_no` comes back in the result rows; check `Summary.Succeeded`, not the HTTP status.
- **A document with `oe_hdr.completed = 'T'` refuses every write** — the record-lock prompt fires and the stateless API answers it `No`. See [Order Service — Reassigning the Salesrep](#order-service-reassigning-the-salesrep) for the pre-screen. The holder can be **your own API user**: a client that was killed mid-request, or an Interactive session that was never ended, keeps the order locked until the server finishes — see [Locks and orphaned sessions](06-Error-Handling.md#locks-and-orphaned-sessions).

#### Order Service — Line Appends, Cancels, Holds, and Item Lookup

Field-verified on the `Order` service. Unless marked otherwise, credit [Alex Westemeier](https://github.com/AWestemeier) — verified on play and production, September 2026. The append, cancel and Hold-release bullets were **re-run here** with the examples below (play 26.1.5950.0, 2026-10-10); the others were not.

- **Append many lines to a saved order in one Transaction, not one per line.** Key the header on `order_no` (`TABPAGE_1.order`, `Keys: ["order_no"]`) and send the new lines as multiple rows of one `TP_ITEMS.items` element (`Keys: []`). One Transaction per line fails: the rows collide with the existing line and the server answers *"Item ID X has been saved; therefore, the Item ID cannot be edited"*. (The same message also appears, transiently, when an orphaned Interactive session for the same user is still open — end it first; see [Locks and orphaned sessions](06-Error-Handling.md#locks-and-orphaned-sessions).) *Re-run:* a two-row `TP_ITEMS.items` element appended lines 2 and 3 to a saved one-line order (`Succeeded: 1`). Two single-row Transactions in one POST came back `Failed: 1, Succeeded: 1` — the first refused with the message above, the second appended — so per-line Transactions are not even consistently wrong.
- **A row whose item is already on the order edits that line instead of adding one.** `TP_ITEMS.items` folds rows on its declared key `oe_order_item_id`: appending an item ID the order already carries changed the existing line's `qty_ordered` and reported `Succeeded: 1`. Check the order's live lines before an append, as the examples do; to add a genuine second line for the same item, over-key the rows ([Keys — Row Identity and the Collapse Trap](#keys-row-identity-and-the-collapse-trap)).
- **Per-line cost grows with the size of the order.** P21 re-reads the whole document after every Transaction, so appending to a large order slows down as it grows. Split very large line lists into orders of about 100 lines — measured numbers and the pattern are in [Batch Processing § Large Sales Orders](09-Batch-Processing-Patterns.md#large-sales-orders-split-at-about-100-lines).
- **A failed append soft-deletes its rows.** Filter read-backs on `delete_flag = 'N' AND cancel_flag = 'N'` — see [A failed create leaves rows behind](#a-failed-create-leaves-rows-behind).
- **Cancel an order through the header `cancel_flag`.** `TABPAGE_1.order` keyed on `order_no` with the edit `cancel_flag = "ON"` sets `oe_hdr.cancel_flag = 'Y'` and `completed = 'Y'` and releases every line's allocation. P21 reloads the whole order first, so cancelling a very large order takes minutes. *Re-run:* on a three-line order the header went to `cancel_flag = 'Y'`, `completed = 'Y'` and every `oe_line` to `cancel_flag = 'Y'`, with `delete_flag` still `N` and `qty_canceled` left at 0 — so a cancel read-back must check `cancel_flag`, not `qty_canceled`. The throwaway items had no stock, so allocation release was not exercised.
- **Release a Hold through Ship Info when the header copy is disabled.** On some tenants the header `packing_basis` is a disabled column for the API user (*"Column is disabled: packing_basis"*). The same field on `TP_SHIPINFO.shipinfo` (`Type: Form`, `Keys: []`, after the keyed `TABPAGE_1.order` row) is enabled: set it to `Partial` to release the Hold. Allocation is untouched. *Re-run:* the `TP_SHIPINFO` edit moved `oe_hdr.packing_basis` from `Hold` to `Partial`. On the test tenant the header copy was enabled too (an order was created with header `packing_basis = Hold`), so the `TP_SHIPINFO` path is the one that works on either kind of tenant.
- **`TP_SALESREPS` on a *new* order adds rows; it does not replace the default.** The customer's default rep row is created at save, after the element is processed (a keyed edit finds *"row 0 not found"*), and any rep row you send is added on top of it. Two 100% rows then trip the *"Do not use the Full Commission flag"* rule and the create fails. Rep changes on a new order need either a customer or ship-to whose default rep already satisfies your rules, or the Interactive window (`TP_SALESREPS`, select row 1, set `salesrep_id`). [Add-then-retire on a saved order](#order-service-reassigning-the-salesrep) is unaffected.
- **Item IDs are prefix-matched.** An ID that matches more than one item fails with *"Ambiguous data detected (PopUp encountered)"* — check for near-duplicates that differ only in spacing (`ITEM-001 3/8 NPT` versus `ITEM-001 3/8NPT`) and send the exact ID.
- **A merged-away item fails with *"'X' has been deleted"*.** After an item merge the old ID stays in `inv_mast` with `delete_flag = 'Y'`, and `inv_mast.extended_desc` names the survivor. Build line lists from live data at run time, not from a saved spreadsheet.
- **A failed create consumes an order number and can leave a soft-deleted header and lines.** Look for the stray order before retrying — see [A failed create leaves rows behind](#a-failed-create-leaves-rows-behind) (verified by the maintainer on 26.1.5950.0).

The append, keyed on the saved order, with every new line a row of one element:

```json
{ "Name": "Order", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "TABPAGE_1.order", "Type": "Form", "Keys": ["order_no"],
      "Rows": [{ "Edits": [ {"Name": "order_no", "Value": "1001234"} ], "RelativeDateEdits": [] }] },
    { "Name": "TP_ITEMS.items", "Type": "List", "Keys": [],
      "Rows": [
        { "Edits": [ {"Name": "oe_order_item_id", "Value": "ITEM-001"},
                     {"Name": "unit_quantity",    "Value": "2"} ], "RelativeDateEdits": [] },
        { "Edits": [ {"Name": "oe_order_item_id", "Value": "ITEM-002"},
                     {"Name": "unit_quantity",    "Value": "3"} ], "RelativeDateEdits": [] }
      ] }
  ]}]
}
```

The Hold release swaps the second element for `TP_SHIPINFO.shipinfo` (`Form`, `Keys: []`, edit `packing_basis` = `Partial`); the cancel drops it and adds `cancel_flag` = `ON` to the header row.

**Runnable:** [`order_append_hold_cancel.py`](../examples/python/recipes/order_append_hold_cancel.py) · [`OrderAppendHoldCancel.cs`](../examples/csharp/Recipes/OrderAppendHoldCancel.cs) (Recipes menu 24) · payloads [`order-append-lines.json`](../examples/payloads/json/order-append-lines.json), [`order-release-hold.json`](../examples/payloads/json/order-release-hold.json), [`order-cancel.json`](../examples/payloads/json/order-cancel.json). Modes `append`, `release-hold`, `cancel`. Before writing they refuse an order that is deleted, canceled or held open (`completed = 'T'`), and an append item that is not an exact live item ID or is already on the order; afterwards they read `oe_hdr` and the live (`delete_flag = 'N'`) `oe_line` rows back over OData. Python and C# examples run on play 26.1.5950.0, 2026-10-10, each on its own throwaway order (created on Hold): append two lines, release the Hold, cancel.

#### Order Service — Reassigning the Salesrep

**There is no salesrep column on `oe_hdr`.** The rep on a sales order or quote lives in the `oe_hdr_salesrep` grid, which the `Order` service exposes as `TP_SALESREPS.tp_salesreps` — `Type: List`, keyed on `salesrep_id` in the service definition. Per-line splits live in `oe_line_salesrep`. Verified live on production 26.1 across 66 successful writes (sales orders and quotes).

Add-then-retire works the way it does for ship-tos, and this grid has a real `delete_flag` — unlike [`customer_salesrep`](#customer-service-removing-a-salesrep-grid-row), which needs `row_status_flag: "Delete"`:

```json
{
  "Name": "Order",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {
        "Name": "TABPAGE_1.order",
        "Type": "Form",
        "Keys": ["order_no"],
        "Rows": [{"Edits": [{"Name": "order_no", "Value": "123456"}], "RelativeDateEdits": []}]
      },
      {
        "Name": "TP_SALESREPS.tp_salesreps",
        "Type": "List",
        "Keys": ["salesrep_id"],
        "Rows": [
          {"Edits": [
            {"Name": "salesrep_id", "Value": "1001"},
            {"Name": "primary_salesrep", "Value": "Y"},
            {"Name": "commission_split", "Value": "100"}
          ], "RelativeDateEdits": []},
          {"Edits": [
            {"Name": "salesrep_id", "Value": "1002"},
            {"Name": "delete_flag", "Value": "Y"}
          ], "RelativeDateEdits": []}
        ]
      }
    ]
  }]
}
```

`TABPAGE_1.order` only loads the document — `order_no` is its sole edit and nothing on the order itself is modified. **Have the incoming rep inherit the outgoing row's `primary_salesrep` and `commission_split`** rather than hardcoding `100`, or a split-commission order silently becomes a single-rep order.

##### "Do not use the Full Commission flag": send `exclude_split_validation_flag` first

Besides `salesrep_id`, `primary_salesrep`, `commission_split` and `delete_flag`, the grid has a fifth editable field the example above leaves out: `exclude_split_validation_flag`, which the window labels **Full Commission** (`oe_hdr_salesrep.exclude_split_validation_flag`, ValidValues `ON`/`OFF`). On a tenant with a business rule on `d_oe_hdr_salesrep.salesrep_id`, adding some reps failed with:

```
Transaction 1:: General Exception: DynaChange Rules Notification: Do not use the Full Commission flag.
DataElement: tp_salesreps, Column: salesrep_id, Value: 1001
```

The position of the flag decides the result (table below). The likely mechanism is that the rule fires as soon as `salesrep_id` lands, before later edits in the row apply: edits replay in order, as with [`pricing_method` before `price`](#order-service-line-appends-cancels-holds-and-item-lookup) and `target_date` before `start_date` on tasks. So the fix is the position of the field, not just its value:

| New row's `Edits` | Result |
|---|---|
| `salesrep_id`, `primary_salesrep`, `commission_split` | Failed: *Do not use the Full Commission flag* |
| `salesrep_id`, `primary_salesrep`, `commission_split`, `exclude_split_validation_flag` = `N` | Failed: same message |
| `exclude_split_validation_flag` = `N`, `salesrep_id`, `primary_salesrep`, `commission_split` | Passed; the row reads back with the flag `N` |

```json
{"Edits": [
  {"Name": "exclude_split_validation_flag", "Value": "N"},
  {"Name": "salesrep_id", "Value": "1001"},
  {"Name": "primary_salesrep", "Value": "Y"},
  {"Name": "commission_split", "Value": "100"}
], "RelativeDateEdits": []}
```

- The message is the site rule's text, so yours may read differently. The pattern to look for is a rule refusal that names `Column: salesrep_id` on a rep that people add in the window without trouble.
- Only `N` is verified: every outgoing row in the run was `N`, and so was every incoming one. The column's name suggests `Y` excludes the row from split validation; sending `Y` was not tested.
- A row that only retires a rep (`delete_flag` `Y`) needs no flag. Deleting a 0% secondary without adding anyone passed on its own.
- On the test tenant one transaction returned *"Error executing rule at .../rules/api/rules/execute ... failed with status 500"*. That is the rules server, not the payload: the same transaction passed on retry.

Verified on a 26.1 test tenant (December 2026) on orders and quotes, then on production, each write read back from `oe_hdr_salesrep` ([#346](https://github.com/mrwuss/p21-api-documentation/issues/346)).

##### Failure detail is in the top-level `Messages`, not on the transaction

`Results.Transactions[0]` comes back `Status: "Failed"` with its own `Messages` set to **null**. The reason is in the *sibling* top-level `Messages` array on the response object. Read the wrong one and the API looks like it failed for no stated reason, which sends you hunting for a payload bug that isn't there.

##### `oe_hdr.completed = 'T'` is what blocks the write

If the document is in an in-progress editing state, the write raises a record-lock prompt that the stateless API auto-answers `No`:

```
Transaction 1:: General Exception: Order 123456 may currently be edited by JSMITH.
Please verify with that user first, otherwise your change to this order may not be saved
successfully. Do you want to continue to retrieve? [Response: No]
```

`completed` is **not a boolean** — it has a rarely-seen third state. Company-wide on production (September 2026): `Y` 639,247 · `N` 184,408 · **`T` 308**. In a 66-write run, the single failure was the single `T`.

- **Pre-screen with `WHERE completed <> 'T'`.** This is the check that works; `process_in_progress_lock` is the wrong table and was empty throughout (0 rows) while the prompt fired, so it cannot be used to screen a batch.
- **These locks are usually abandoned, not live.** The `T` rows on production were last modified across every year from **2011 to 2026**, only 31 of the 308 in the current year, under usernames that in many cases have long since left. "Wait for the user to finish" is generally wrong advice, and retrying never clears it on its own.
- **To clear one:** have someone open and properly close the document in P21, or drive it through the Interactive API, which *can* answer the response window.
- Both `<> 'Y'` and `= 'N'` filters treat `T` differently — pick deliberately.

> **Credit:** *@mrwuss* — filed as [#156](https://github.com/mrwuss/p21-api-documentation/issues/156); element name, keys, `delete_flag`, and the `completed` distribution re-verified here against the service definition and the production catalogue.

---

## Service Reference

### JobContractPricing Service

The `JobContractPricing` service creates **and updates** job contract price pages -- customer-specific pricing agreements with optional quantity breaks. It has 25 DataElements; the key ones are documented below.

#### Service Definition

```http
GET /api/v2/definition/JobContractPricing
```

#### Header -- `FORM.d_dw_job_price_hdr` (Form)

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `company_id` | Char | Yes | Company ID |
| `contract_no` | Char | **Yes** | Contract number. The definition marks it optional, but a create without it fails: `Required value missing for Contract No (for Job/Contract Hdr) on row 1.` P21 does not assign one on this path — see [Example: Create a Job Contract](#example-create-a-job-contract-with-break-and-non-break-lines) |
| `customer_id` | Decimal | Yes | Customer ID |
| `taker` | Char | No | Order taker / salesperson |
| `end_date` | Datetime | No | Contract end date |
| `corp_address_id` | Long | No | Corporate address ID (read-only after initial save) |
| `ship_to_id` | Long | No | Ship-to address ID |
| `job_no` | Char | No | Associated job number |
| `approved` | Char | No | Approval flag |
| `cancelled` | Char | No | Cancellation flag |
| `consignment_flag` | Char | No | Consignment contract flag |

> **Important:** `corp_address_id` must be set during initial creation — it is read-only once the contract is saved. Verified on 26.1.5910.3 (2026-08-11): changing it on a saved contract fails with `General Exception: Column is disabled: corp_address_id`, and adding `IgnoreDisabled: true` does **not** unlock it — the transaction then reports `Succeeded: 1` while leaving the value untouched (see [entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing)).

#### Customer/Ship To -- `CUSTOMER_SHIP_TO.customer_ship_to` (List)

| Field | Type | Description |
|-------|------|-------------|
| `customer_id` | Decimal | Customer ID |
| `ship_to_id` | Long | Ship-to address ID |
| `activation_date` | Datetime | Ship-to activation date |
| `expiration_date` | Datetime | Ship-to expiration date |
| `address_name` | Char | Ship-to address name |

##### Attaching a ship-to to an existing contract

**Contract pricing follows this grid, not the header.** On a saved contract, `job_price_hdr.customer_id` and `ship_to_id` are NULL; the customers and ship-tos the contract serves are rows in `job_price_customer_shipto`. A sales order line gets the contract price only when the order's customer **and ship-to** are a row here — a ship-to missing from the grid prices as if the contract did not exist.

To add one, load the header by `job_no` + `contract_no` (header `Keys: []`, both in `Edits`, no `end_date`) and send a `CUSTOMER_SHIP_TO.customer_ship_to` row keyed on `customer_id` + `ship_to_id`:

> Runnable: [`contract_shipto_line_no.py attach-ship-to`](../examples/python/recipes/contract_shipto_line_no.py) · [`ContractShipToLineNo.cs`](../examples/csharp/Recipes/ContractShipToLineNo.cs) (Recipes menu 23) · payload [`contract-attach-ship-to.json`](../examples/payloads/json/contract-attach-ship-to.json). Both read the grid and the header back over OData before and after.

```json
{
  "Name": "JobContractPricing", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "FORM.d_dw_job_price_hdr", "Type": "Form", "Keys": [],
      "Rows": [{ "Edits": [
        {"Name": "job_no",      "Value": "1001"},
        {"Name": "contract_no", "Value": "JOB-1001"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "CUSTOMER_SHIP_TO.customer_ship_to", "Type": "List",
      "Keys": ["customer_id", "ship_to_id"],
      "Rows": [{ "Edits": [
        {"Name": "customer_id", "Value": "100198"},
        {"Name": "ship_to_id",  "Value": "100199"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

Read back `job_price_customer_shipto` for the contract (the new row has `row_status_flag` 704), then confirm on a test order: a blank-price line for that ship-to should now fill in the contract price.

**`IgnoreDisabled` is not needed on 26.1.5950.0** — the grid row landed without it, and the header was not re-saved (`job_price_hdr.date_last_modified` unchanged). The run credited below sent `IgnoreDisabled: true`; if your build refuses the row as disabled, add it at the payload top level and then [never trust `Passed` alone](#ignoredisabled).

**The customer must have Job/Contract Pricing enabled.** A ship-to whose customer has `customer.job_pricing = 'N'` fails *"Job/Contract Pricing is not enabled for Customer ID …"*. Turn it on through the `Customer` service, and send `use_vendor_contracts_flag = N` before `job_pricing = Y`: while the customer uses vendor contracts, `job_pricing` is `Column is disabled`. A customer created through the API usually has `use_vendor_contracts_flag = Y` from the defaults. See [Customer Service — Turning On Job/Contract Pricing](#customer-service-turning-on-jobcontract-pricing).

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — verified on play, September 2026 (a blank-price order to the newly added ship-to auto-priced from the contract). **Re-run here:** Python and C# examples run on play 26.1.5950.0, 2026-10-10 — a ship-to attached to each of two throwaway contracts, confirmed by the `job_price_customer_shipto` read-back. The order-pricing step was not re-run.

#### Line Items -- `JOBPRICELINE.jobpriceline` (List, 29 fields)

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `item_id` | Char | Yes | Item ID |
| `uom` | Char | Yes | Unit of measure |
| `pricing_method` | Char | Yes | Pricing method (see valid values below) |
| `price` | Decimal | Conditional | Fixed price (for non-break lines only) |
| `multiplier` | Decimal | Conditional | Price multiplier (for break lines only) |
| `source_price` | Char | Conditional | Source price reference (for break lines only) |
| `customer_part_no` | Char | No | Customer's part number |
| `source_location_id` | Decimal | No | The line's source location (label *Src Location ID*). See [Setting a Line's Source Location](#setting-a-lines-source-location-source_location_id) |

**`pricing_method` valid values:**

| Value | Use Case |
|-------|----------|
| `Pricing Libraries` | Use pricing library rules |
| `Source` | Source-based pricing with quantity breaks |
| `Price` | Fixed price (no breaks) |
| `None` | No pricing |

**Non-break vs break lines:**

- **Non-break (fixed price):** Set `pricing_method` to `"Price"` and `price` to the value. Do NOT send `source_price` or `multiplier`.
- **Break (quantity-based):** Set `pricing_method` to `"Source"`, `source_price` to `"Supplier List Price"` (or other source), and `multiplier` to `1` (or desired multiplier). Do NOT send `price`.

#### Values/Breaks -- `VALUES.values` (Form, 46 fields)

The VALUES DataElement defines quantity break tiers for a line item.

> **Stop before you build a payload around this element.** On P21 26.1 every attempt to write `VALUES.values` through the Transaction API is refused, and `IgnoreDisabled: true` turns that refusal into a silent no-op. Read [VALUES Writes Are Refused on 26.1](#values-writes-are-refused-on-261) first — the field reference below is accurate, but the write path is not currently usable.

| Field | Type | Description |
|-------|------|-------------|
| `calculation_method_cd` | Long | Calculation method (see valid values below). `definitions/JobContractPricing.json` types this **Long**, not Char — with `UseCodeValues: false` you still send the display label |
| `break1` through `break14` | Decimal | Break threshold quantities |
| `calculation_value1` through `calculation_value15` | Decimal | Price/value at each tier |
| `other_cost1` through `other_cost15` | Decimal | Other cost at each tier |

**`calculation_method_cd` valid values:** `Difference`, `Multiplier`, `Mark up`, `Percentage`, `Fixed Price`

> **Every tier field is numbered from 1.** There is no unsuffixed `calculation_value` or `other_cost` — the first tier is `calculation_value1` / `other_cost1`. Verified against `definitions/JobContractPricing.json` (both `FieldDefinitions` and the payload `Template`) and the live `GET /api/v2/definition/JobContractPricing`. The element also has **no per-tier `uom` field** — that is `SalesPricePage`, not this service.

##### Break Tier Structure

The service supports 15 price levels: 14 break thresholds (`break1`-`break14`) plus one catch-all tier. Break values represent the **starting quantity of the next tier** (advance thresholds).

Rules:
- `break1` should NOT be 0 -- it defines where the second tier starts
- The last active tier has its break set to `0`, signaling no further advance
- `calculation_value1` is the first tier; `calculation_value2` through `calculation_value14` are tiers 2-14; `calculation_value15` is the 15th tier, which has no break threshold (there is no `break15`)

**Example -- 3 tiers with Fixed Price method:**

| Tier | Quantity Range | Field | Value | Break Field | Break Value |
|------|---------------|-------|-------|-------------|-------------|
| 1 | 1-9 | `calculation_value1` | `10.00` | `break1` | `10` |
| 2 | 10-49 | `calculation_value2` | `8.50` | `break2` | `50` |
| 3 | 50+ | `calculation_value3` | `7.00` | `break3` | `0` |

Tier 1 applies for quantities 1-9 (below `break1`=10). Tier 2 applies for 10-49 (below `break2`=50). Tier 3 applies for 50+ (`break3`=0 means no further advance).

##### Multi-Line Break Interleaving

VALUES is `Type: Form` (single row), so it applies to the **current JOBPRICELINE cursor position**. For contracts with multiple break lines, you must send a SEPARATE `JOBPRICELINE` DataElement (1 row) followed by its own `VALUES` DataElement for each line. Putting all lines in a single multi-row `JOBPRICELINE` causes only the last line to receive breaks.

**Correct interleaving:**
```text
DataElements:
  1. FORM.d_dw_job_price_hdr (header)
  2. JOBPRICELINE.jobpriceline (Line A -- 1 row)
  3. VALUES.values (breaks for Line A)
  4. JOBPRICELINE.jobpriceline (Line B -- 1 row)
  5. VALUES.values (breaks for Line B)
```

**Incorrect (only Line B gets breaks):**
```text
DataElements:
  1. FORM.d_dw_job_price_hdr (header)
  2. JOBPRICELINE.jobpriceline (Lines A and B -- 2 rows)
  3. VALUES.values (breaks -- applies only to last row)
```

##### VALUES Writes Are Refused on 26.1

> **Warning -- verified live on a P21 26.1 tenant, 2026-08-11.** Every write path to `VALUES.values` is refused by the server, and `IgnoreDisabled: true` converts the refusal into a **silent no-op that reports success**. The break-tier documentation above describes the element's real schema; it does not currently describe a working write.

All three paths fail with the same error:

```text
General Exception: Tab page is disabled and cannot be selected
```

which also surfaces per-element as:

```text
VALUES.values: Error processing data element: values : Tab page is disabled and cannot be selected
```

| Path attempted | Result |
|----------------|--------|
| Update `VALUES` on a line of an **existing** contract | Refused |
| Insert a new line (keyed upsert on `item_id`) onto an existing contract, with `VALUES` in the same transaction | Refused — **atomically**; the line is not created either |
| Create a brand-new contract (header + fully specified `Source` line + `VALUES`) in one transaction | Refused — **atomically**; the contract is not created either |

**The control, so you can size the damage.** The identical create transaction with the `VALUES.values` DataElement **removed** succeeds: `Summary: {"Succeeded": 1}`, the contract is created, the `Source`-priced line is created, both confirmed by read-back. Contract and line creation through the Transaction API work fine. It is specifically the `VALUES.values` DataElement that is refused.

Other things checked, all on the same tenant:

- **Resending the line's `pricing_method` / `source_price` / `multiplier`** in the same transaction — an attempt to make the window "select" the tab the way a user would — does **not** help. Identical failure.
- **Both `calculation_value` and `calculation_value1` fail identically**, so this is not a field-naming problem. (`calculation_value1` is nonetheless the correct name — see [above](#break-tier-structure).)
- **`IgnoreDisabled: true` at payload top level makes it worse.** The response flips to `Summary: {"Failed": 0, "Succeeded": 1}` with `Status: "Passed"` — and **nothing is written**. Read-back shows the row unchanged (an existing tier value of `42.50` survived a `"Passed"` response) or still absent. The echoed response also **silently drops the `JOBPRICELINE` and `VALUES` DataElements**, echoing only the header, so even the echo does not reveal the omission.

**Whether this is a 26.1 regression or long-standing behavior is unknown** — no earlier build was available to compare against. Do not read it as a regression; read it as the behavior of the build in front of you, and re-test on yours.

**Takeaway beyond this element:** `IgnoreDisabled: true` is not a universal unlock. It genuinely unlocks some disabled columns and tabs (see [IgnoreDisabled](#ignoredisabled)), but on this path it only converts a loud failure into a quiet one. **Always read back after a write that used it** — via `POST /api/v2/transaction/get` or OData — rather than trusting `Succeeded`.

#### Commission Costs

The `JOBPRICECOST` DataElement includes `commission_cost_value` and related commission fields. These columns are **disabled by default** -- without special handling the API returns "Column is disabled: commission_cost_value".

**They are writable with `IgnoreDisabled: true`** at the payload top level (see [IgnoreDisabled](#ignoredisabled)). Key the element by `item_id` and set the cost type before the value -- verified live, including in the same transaction as a line insert:

> Payload shape only -- drop this DataElement into a full program. Full runnable version: [Updating an Existing Contract](#updating-an-existing-contract).

```json
{
    "Name": "JOBPRICECOST.jobpricecost",
    "Type": "Form",
    "Keys": ["item_id"],
    "Rows": [{
        "Edits": [
            {"Name": "item_id", "Value": "WIDGET-001"},
            {"Name": "commission_cost_type_cd", "Value": "Value"},
            {"Name": "commission_cost_value", "Value": "17.19"}
        ]
    }]
}
```

`commission_cost_type_cd` accepts the display labels `Order`, `Source`, `Value`, `None` (with `UseCodeValues: false`). Setting only the commission cost leaves the element's `other_cost_*` fields (`other_cost_type_cd`, `other_cost_value`, `other_cost_source_cd`, `other_cost_calc_method_cd`, `other_cost_calc_value`) untouched.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) verified the `IgnoreDisabled` commission-cost write path. The Interactive API (JobContractPricing window) remains an alternative.

**`commission_cost_value` is disabled unless the type is `Value`.** Switching a line back to type `Order` while still sending the value fails with `Column is disabled: commission_cost_value`. Drop the value field when you restore type `Order`. *(@mrwuss, play 26.1, October 2026.)*

**Duplicate `item_id`s on one contract: key the line by `line_no`.** `JOBPRICECOST.jobpricecost` has no `line_no` key, so it binds to whichever line `JOBPRICELINE` selected. Key `JOBPRICELINE` by `item_id` on a contract that carries the same item twice and both elements silently hit the **first** matching line. Select the line with `Keys: ["line_no"]` (and `line_no` in `Edits`) first; the cost form then binds to that line. *(Credit: [Alex Westemeier](https://github.com/AWestemeier) — verified on production, July 2026.)*

```json
{
  "Name": "JobContractPricing", "UseCodeValues": false, "IgnoreDisabled": true,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "FORM.d_dw_job_price_hdr", "Type": "Form", "Keys": [],
      "Rows": [{ "Edits": [
        {"Name": "job_no",      "Value": "1001"},
        {"Name": "contract_no", "Value": "JOB-1001"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "JOBPRICELINE.jobpriceline", "Type": "List", "Keys": ["line_no"],
      "Rows": [{ "Edits": [
        {"Name": "line_no",      "Value": "2"},
        {"Name": "qty_maximum",  "Value": "50"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "JOBPRICECOST.jobpricecost", "Type": "Form", "Keys": ["item_id"],
      "Rows": [{ "Edits": [
        {"Name": "item_id",                 "Value": "WIDGET-001"},
        {"Name": "commission_cost_type_cd", "Value": "Value"},
        {"Name": "commission_cost_value",   "Value": "7.50"}
      ] }] }
  ]}]
}
```

**Re-run here** on play 26.1.5950.0, 2026-10-10, against a throwaway contract carrying one item on lines 1 and 2: a `qty_maximum` edit keyed by `item_id` changed **line 1** only; keyed by `line_no` = `2` it changed line 2 only, with and without `IgnoreDisabled`; and the payload above set line 2's quantity and `Value` commission cost while line 1 stayed untouched. `IgnoreDisabled` is there only for the commission cost. `line_no` works as a **selector** but cannot insert: a `line_no` the contract does not have fails *"Column is disabled: line_no"*. To add a second line for an item already on the contract, over-key the row (for example `Keys: ["item_id", "price"]` with a price no existing line has) — see [Keys — Row Identity and the Collapse Trap](#keys-row-identity-and-the-collapse-trap). Runnable: [`contract_shipto_line_no.py update-line`](../examples/python/recipes/contract_shipto_line_no.py) · [`ContractShipToLineNo.cs`](../examples/csharp/Recipes/ContractShipToLineNo.cs) · payload [`contract-update-line-by-line-no.json`](../examples/payloads/json/contract-update-line-by-line-no.json) — both resolve the line's `item_id` for the cost row and print which lines changed.

#### How Contract Costs Reach the Order and the Invoice

The contract's cost settings are not copied to an order once and forgotten, and they are not re-read every time either. Which one happens depends on the cost type and on whether the order line was bound to the contract when it was entered.

##### Binding happens once, at line entry

A sales order line picks up the contract when it is **entered**: P21 fills the contract price and stamps `oe_line.job_price_hdr_uid`. That binding is permanent for the line.

- **A bound line re-reads its contract cost at invoicing.** `oe_line.other_cost` is only an entry-time snapshot; after the contract's other cost was changed, the invoice booked the new contract value. No delete and re-add is needed. The price stays as entered.
- **An unbound line never binds later.** A line entered before its item was on the contract (`job_price_hdr_uid` NULL) kept average cost on the invoice even after the contract line was added. Delete the order line and re-enter it.
- Contract pricing at entry needs the customer **and ship-to** on the contract ([Attaching a ship-to](#attaching-a-ship-to-to-an-existing-contract)), an approved contract, and an order date inside its window. Leave `unit_price` unset on the order line so P21 can fill it.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — binding rules verified on play, September 2026. **Partly re-run here:** the Python and C# [rebate runbook](recipes/rebate-assembly-program.md) (play 26.1.5950.0, 2026-10-10) entered a Transaction API order line with `unit_price` unset, for a customer and ship-to already on an approved contract. The line read back with `oe_line.job_price_hdr_uid` = the contract, and its invoice line carried the contract price and, as `cogs_amount`, the contract's other cost. Not re-run: changing the contract cost after entry (the re-read at invoicing) and the unbound line that never binds.

##### Order-entry effect of each commission cost setting

Verified on play 26.1 by entering real (non-quote) order lines interactively against one contract line, then invoicing them. The line in the first table had a sales price above both costs, a location moving average cost (MAC) and a lower supplier PO cost.

| Contract line setting | Order line result |
|---|---|
| Default: `commission_cost_type_cd` = `Order`, multiplier 1.02 | `sales_cost` = MAC; `commission_cost` = MAC × 1.02 |
| `JOBPRICELINE.po_cost` set to the PO cost | **No effect** on a stock or blank-disposition line: `sales_cost` = MAC, `po_cost` 0, `commission_cost` = MAC × 1.02 |
| `JOBPRICECOST` type **`Value`**, `commission_cost_value` = the PO cost, multiplier 1.02 | `commission_cost` = value × 1.02, independent of `sales_cost` |
| Same, then `sales_cost` edited down to the PO cost through the `Order` service | `commission_cost` unchanged (value × 1.02); `order_cost_edited` = `Y`; `other_cost` stays MAC |
| `JOBPRICECOST` type **`Source`**, source `Primary Supplier Cost`, multiplier 1.02 | `commission_cost` **0.00** when `inventory_supplier.cost` is 0 — there is no fallback, so a blank supplier cost gives a zero commission cost |

And at invoicing:

| Line | Contract commission cost | `invoice_line.commission_cost` |
|---|---|---|
| Stock line | **`Value`** × 1.02 | value × 1.02 — **not** based on COGS |
| Stock line (control) | **`Order`** × 1.02 | COGS × 1.02 — recalculated at invoicing |
| Direct-ship line | **`Value`** × 1.02 | value × 1.02 |

So a `Value` commission cost **is** multiplied by `commission_cost_calc_value`; a multiplier of 1.00 cannot show the difference. An `Order`-type commission cost on the order line is computed once at entry and is **not** recalculated when the order cost changes later (for example a disposition change that replaces MAC with the PO cost) — but the invoice recalculates it from COGS.

> **Credit:** *@mrwuss* — verified on play 26.1, October 2026 (entry and invoice), with supporting production observations ([#169](https://github.com/mrwuss/p21-api-documentation/issues/169)). An earlier round of this test ran in quote mode by accident — see [Set `quote` to `OFF` first](04-Interactive-API.md#set-quote-to-off-first-the-window-can-open-in-quote-mode); only the results re-confirmed on real orders are shown here.

##### Rebate prerequisites (other cost below actual + a rebate-tracking vendor)

For a contract-priced line to write a supplier rebate at invoice, both of these must hold:

1. The bound contract line carries an **other cost below the line's actual cost**. Two settings do this: other cost type `Value` (`other_cost_type_cd` = `Value`, `other_cost_value` = the rebated cost), or type `Source` with source `Average Cost` and method `Difference`, which gives a fixed rebate per unit ([below](#a-fixed-per-unit-rebate-source-average-cost-difference)).
2. The **line's supplier** belongs to a vendor with **Track Rebates** on. `vendor_rebate.vendor_id` is `oe_line.supplier_id`, which P21 usually stamps at entry from the item's primary supplier at the line's **source location** (`oe_line.source_loc_id`). On a transfer line, the source location differs from the ship location (`ship_loc_id`). The sales location's primary supplier does not normally decide it, and on a transfer line neither does the ship location's. Read `oe_line.supplier_id` back after entry rather than assuming it.

> **The source-location rule.** On a play transfer line (`disposition` `T`, set by P21; sales and ship location `10`, source `20`), `supplier_id` was location `20`'s primary supplier and `sales_cost` was location `20`'s moving average. In a read-only review of production lines whose ship and source locations have different primary suppliers, most lines, not all, carried the source location's primary. That review compared today's primaries, not the primaries at entry. Not tested: a line-level supplier override, and a transfer line carried through to an invoice (the transfer has to ship and be received first).

Then at invoice, `invoice_line.cogs_amount` = the contract's other cost, a `vendor_rebate` row is written for the difference, and GL posts the sale at moving average plus a Rebate Journal entry that moves the difference to the vendor's rebate receivable ([GL flow](#the-gl-flow-of-a-contract-rebate)). Setting only the other cost, with a supplier that does not track rebates, lowers COGS but writes no rebate. Creating the vendor: [Vendor Service](#vendor-service-creating-a-vendor-and-its-supplier). The end-to-end setup: [recipe: rebate-assembly-program](recipes/rebate-assembly-program.md).

`vendor_rebate` amounts are **extended for the line**, not per unit. On a two-unit line, `base_cost`, `after_rebate_cost` and `rebate_due` were each twice the one-unit values, and `rebate_due` = `base_cost` − `after_rebate_cost`.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — rebate trigger proven end to end on play, September 2026. **Re-run here** with the Python and C# [rebate runbook](recipes/rebate-assembly-program.md) (play 26.1.5950.0, 2026-10-10). Checked again on 2026-10-17 with separate Interactive order entries whose source location differed from the sales location, not the runbooks ([#201](https://github.com/mrwuss/p21-api-documentation/issues/201)): across nine invoices for three different suppliers, every `vendor_rebate.vendor_id` equalled its `oe_line.supplier_id`. Not re-run: the other-cost-only case with a non-tracking supplier.

##### Rebates on assembled parents: production orders, build-to-stock and kits

The contract line goes on the **parent** item, and the accrual follows the parent line, whether the unit was built for the order, built to stock, or is a kit:

| Parent line | How the unit came to exist | Parent `vendor_rebate` at invoice |
|---|---|---|
| `assembly = 'P'`, production order linked to the sales line (`prod_order_line_link` row) | Built for the order | Yes |
| `assembly = 'P'`, sold from stock | Built to stock (no `prod_order_line_link` row) | Yes |
| `assembly = 'N'` (plain stock line of the assembled item) | Built to stock | Yes |
| `assembly = 'B'` (kit), parent's supplier **does not** track rebates | Exploded at order entry | No — the components accrue from their own rebate pages |

On the production-order and stock lines, the rebate row sits on the parent invoice line with the parent's supplier as vendor, and `cogs_amount` is the contract's other cost. The contract's `Value` costs also replace the rollup on the parent: `commission_cost` and `other_cost` read the contract values, not the [pre-rebate rollup](02-OData-API.md#kit-and-assembly-lines-parent-cost-ignores-rebates-and-component-lines-carry-cogs-too) an assembly line carries without a contract cost.

**Kit parent on a contract.** With a contract line on an `assembly = 'B'` parent whose own supplier does not track rebates:

- The parent's `commission_cost` is the contract's commission value, **not** the pre-rebate rollup, and its `cogs_amount` is the contract's other cost.
- Each component that has a rebate price page and a rebate-tracking supplier writes its own `vendor_rebate` row, and those rows sum to the rollup minus the contract's other cost.
- The parent writes no `vendor_rebate` row, so the rebate is not counted twice.

Not tested: a kit whose **parent** primary supplier also tracks rebates (whether parent and components then both accrue). The Transaction `Item` flip of the parent's primary supplier stopped on *Item Issues Detected*, and the Interactive `Item` window's `PUT /v2/change` of `primary_supplier` on the location supplier grid did not stage.

> **Components consumed by a production order do not accrue.** In a read-only review of a production tenant's data (26.1, October 2026), component rebate pages accrued only on kit components. A production order issues its components at moving average, the finished good receives the pre-rebate rollup, and no component reaches an invoice line at the page cost. That is why a production-order or build-to-stock assembly needs its rebate on the **parent's** contract line. *(Reported in [#201](https://github.com/mrwuss/p21-api-documentation/issues/201); a production observation, not re-run on play.)*

> **Verified** on play 26.1.5950.0, 2026-10-17 ([#201](https://github.com/mrwuss/p21-api-documentation/issues/201)), by reading the invoices back over OData: three build-to-stock production orders with no `prod_order_line_link` row, whose units were later sold on contract-bound lines (`assembly = 'P'` and `'N'`), and one linked production order. Each invoice wrote a parent `vendor_rebate` row. The kit case was a fresh order and invoice with the parent added to the contract — *@mrwuss*

##### A fixed per-unit rebate: Source + Average Cost + Difference

When the supplier pays a fixed amount per unit rather than bringing cost down to a fixed price, set the contract line's other cost to **`Source`**, source **`Average Cost`**, method **`Difference`**, with the rebate as the calculation value. The other cost is then the moving average at the line's source location (`source_loc_id`) minus the rebate, and the accrual stays exactly the rebate as moving average drifts.

**Send the rebate as a positive number.** `Difference` *subtracts* the calculation value: `20.00` gives moving average − 20.00; `-20.00` gives moving average **+** 20.00, a cost above actual.

> Payload shape only — drop this DataElement into a full program. Full runnable version: [Updating an Existing Contract](#updating-an-existing-contract). `item_id` is disabled on this element, so send `IgnoreDisabled: true` and read the line back.

```json
{
    "Name": "JOBPRICECOST.jobpricecost",
    "Type": "Form",
    "Keys": ["item_id"],
    "Rows": [{
        "Edits": [
            {"Name": "item_id", "Value": "WIDGET-001"},
            {"Name": "other_cost_type_cd", "Value": "Source"},
            {"Name": "other_cost_source_cd", "Value": "Average Cost"},
            {"Name": "other_cost_calc_method_cd", "Value": "Difference"},
            {"Name": "other_cost_calc_value", "Value": "20.00"}
        ]
    }]
}
```

With `UseCodeValues: false` on the write, `job_price_line` reads back the system code values:

| Column | Value |
|---|---|
| `other_cost_type_cd` | `220` (Source) |
| `other_cost_source_cd` | `203` (Average Cost) |
| `other_cost_calc_method_cd` | `228` (Difference) |
| `other_cost_calc_value` | `20` |

Effect, for one unit at a source-location moving average of 50.00:

| Where | Value |
|---|---|
| `oe_line.other_cost` at entry | 30.00 (50.00 − 20.00) |
| `invoice_line.cogs_amount` | 30.00 |
| `vendor_rebate.base_cost` / `after_rebate_cost` / `rebate_due` | 50.00 / 30.00 / **20.00** |

A bound line re-reads the contract at invoice, as [above](#binding-happens-once-at-line-entry): a line entered while the value was `-20.00` (entry `other_cost` 70.00) invoiced at 30.00 once the contract was corrected to `20.00`. To restore the line to a `Value` type, send `other_cost_type_cd` = `Value` and `other_cost_value`; P21 resets the source and method codes.

> **Verified** on play 26.1.5950.0, 2026-10-17 ([#201](https://github.com/mrwuss/p21-api-documentation/issues/201)): a fresh order and invoice on a contract line set this way. The moving average had risen by nearly half since earlier invoices on the same contract line, and the accrual was still exactly the calculation value. The negative-value case is from the first run the same day (entry `other_cost` = moving average + the value) — *@mrwuss*

##### The GL flow of a contract rebate

One invoice line, one unit, sold at 15.00 on a sale booked at location `10` (`oe_hdr.location_id`), with location `20` as both the source and the ship location; moving average 50.00, contract other cost 30.00, rebate 20.00. The invoice's GL entry (one `transaction_number`, `source` = the invoice number) held:

| Journal | Account | Amount | What it is |
|---|---|---|---|
| SJ | Accounts receivable (location 10) | +15.00 | The sale |
| SJ | Sales (location 10) | −15.00 | |
| SJ | COGS (location 10) | **+50.00** | Full moving average |
| SJ | Inventory (location 20) | −50.00 | Stock relieved at location 20 |
| SJ | Inter-location clearing (location 20) | +50.00 | Present because location 20 is not the sales location |
| SJ | Inter-location clearing (location 10) | −50.00 | |
| RJ | Rebate receivable (location 10) | **+20.00** | The `vendor_rebate.rebate_due` |
| RJ | COGS (location 10) | **−20.00** | |

Net COGS = 30.00 = `invoice_line.cogs_amount` = `vendor_rebate.after_rebate_cost`. The Sales Journal books COGS at the full moving average; the Rebate Journal (`journal_id` `RJ`) brings it down, and it posts only with a `vendor_rebate` row. Without a rebate-tracking supplier there is no RJ pair and no receivable. The receivable posts at the order's sales location (`oe_hdr.location_id`), not the source location. `customer.default_rebate_location_id`, empty for this customer, is reported to override that location; the override was not tested. Read the whole entry with [`GET /api/accounting/gl/{transactionNumber}`](15-Other-REST-Families.md#accountinggl), or over OData with `gl?$filter=source eq '{invoice_no}'`.

> **Verified** on play 26.1.5950.0, 2026-10-17: the GL rows for the fixed-rebate invoice above, read over OData and through `accounting/gl`, matched line for line, and the RJ pair equalled `rebate_due` — *@mrwuss*

#### Updating Supplier Ship Days

Use the `Supplier` service to set **Ship Days** on the Purchasing tab. This writes `supplier.ship_days`, the days from supplier shipment to expected receipt. The separate `supplier.transit_days` column stayed unchanged in both tests.

Read the active record first with `GET /odataservice/odata/table/supplier?$filter=supplier_id eq 12345&$select=supplier_id,delete_flag,ship_days,transit_days,date_last_modified`. Require exactly one active row. Compare the old value and modification timestamp with your reviewed snapshot before writing. This is an upsert and the read is not an atomic concurrency guard.

Send a single transaction to `POST /api/v2/transaction` on the routed UI server. Replace the illustrative ID with an existing test supplier.

```json
{
  "Name": "Supplier",
  "UseCodeValues": false,
  "IgnoreDisabled": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {
        "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["supplier_id"],
        "Rows": [{"Edits": [{"Name": "supplier_id", "Value": "12345"}], "RelativeDateEdits": []}]
      },
      {
        "Name": "TABPAGE_2.purchase", "Type": "Form", "Keys": [],
        "Rows": [{"Edits": [{"Name": "ship_days", "Value": "3"}], "RelativeDateEdits": []}]
      }
    ]
  }]
}
```

Check the transaction summary and read the row again through OData. Require the requested value and unchanged `transit_days`. If a request times out or the result is ambiguous, read back before retrying. To restore a previous number, submit that number as a string. To restore a previous null, use `{"Name":"ship_days","Value":"","IgnoreIfEmpty":false}` in the purchasing row. Verify null on read-back.

The [Python recipe](../examples/python/recipes/supplier_ship_days.py) prints the payload by default. With test credentials configured, add `--execute` to submit. Omit `--expect` for a blank field or supply the expected previous number.

```bash
python examples/python/recipes/supplier_ship_days.py --supplier-id 12345 --days 3
```

**Verified on test build 26.1.6004.0.** Tested both null → 3 → null and 3 → 4 → 3. Only Ship Days and audit fields changed in the supplier OData row. Restoring the value did not restore the prior audit fields.

#### Updating an Existing Contract

Use `Status = "New"` to update existing contracts -- there is no separate "Update" or "Existing" status. The Transaction API distinguishes create from update by whether the FORM key fields land on an existing record:

- Leave the FORM `Keys` array empty.
- Send the FORM key fields (`company_id`, `contract_no`, `job_no`) inside `Edits`.
- **Leave `end_date` out unless you are changing it.** `job_no` + `contract_no` in `Edits` identify the header; with only those and a keyed `JOBPRICELINE` row, the line changes and the header is not re-saved (its `date_last_modified` stays put). Sending `end_date` — even unchanged — re-saves the header and runs its date validations, which is where both errors below come from:
  - *"The end date must be equal to or greater than today"* fires **only when `end_date` is sent**. An **expired** contract accepted a header edit and a line `qty_maximum` edit through the Transaction API with `end_date` omitted.
  - *"You may not change the end date of this record. The customer defined on the Customer/Ship To tab, {customer}, has an associated corporate address ID of {corp}. This is different from the corporate address id of the Job/Contract header, {header}."* fires **only when `end_date` is sent and** the header's `corp_address_id` differs from the corporate address of the customer on the Customer/Ship To tab. Cancellation is not the cause.
- Batching many line-field **updates** in one POST is fine (25 Transactions per POST in production use); the one-Transaction-per-POST rule applies to **inserts**, where `line_no` allocation and the header re-save collide.
- On `JOBPRICELINE`, set `Keys: ["item_id"]` and put the `item_id` value in `Edits` alongside the fields you're changing.

> **Credit:** verified here by the maintainer on 26.1.5950.0 (October 2026), originally reported by [Alex Westemeier](https://github.com/AWestemeier). This replaces earlier guidance in this section that `end_date` had to be sent on every update. Re-checked on play 26.1.5950.0, 2026-10-10: with `end_date` omitted, line edits left `job_price_hdr.date_last_modified` unchanged; the same edit with the unchanged `end_date` added moved the header's `date_last_modified` **and every line's**. The [`contract_shipto_line_no.py`](../examples/python/recipes/contract_shipto_line_no.py) / [`ContractShipToLineNo.cs`](../examples/csharp/Recipes/ContractShipToLineNo.cs) examples send no `end_date` and print `Header re-saved: no` after the write.

> Empirically verified 2026-05-14: 173 successful price updates against contract `JOB-1001` on a production tenant. Each call returned HTTP 200 with `Summary.Succeeded = 1`, and OData confirmed each `job_price_line.price` matched the submitted value.

**Example -- update one line's price:**

<!-- tabs -->
```python
"""Update one line's price on an existing job contract, then read it back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"                       # FORM key fields go in Edits, not Keys
CONTRACT_NO = "JOB-1001"
JOB_NO = "1001"                             # unique per header; survives renewals
ITEM_ID = "WIDGET-001"                    # the line to update
UOM = "EA"
PRICE = "36.58"
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def walk(node):
    """Yield every {"Name": ..., "Value": ...} pair anywhere in a response."""
    if isinstance(node, dict):
        if "Name" in node and "Value" in node:
            yield node["Name"], node["Value"]
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    payload = {
        "Name": "JobContractPricing",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",                          # still "New" for updates
            "DataElements": [
                {
                    "Name": "FORM.d_dw_job_price_hdr",
                    "Type": "Form",
                    "Keys": [],                       # empty
                    "Rows": [{
                        "Edits": [
                            {"Name": "company_id",  "Value": COMPANY_ID},
                            {"Name": "contract_no", "Value": CONTRACT_NO},
                            {"Name": "job_no",      "Value": JOB_NO},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
                {
                    "Name": "JOBPRICELINE.jobpriceline",
                    "Type": "List",
                    "Keys": ["item_id"],
                    "Rows": [{
                        "Edits": [
                            # pricing_method BEFORE price -- reversing them zeroes the price
                            {"Name": "item_id",        "Value": ITEM_ID},
                            {"Name": "uom",            "Value": UOM},
                            {"Name": "pricing_method", "Value": "Price"},
                            {"Name": "price",          "Value": PRICE},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
            ],
        }],
    }

    response = client.post(f"{ui_server}/api/v2/transaction", headers=headers, json=payload)
    response.raise_for_status()          # HTTP 200 does NOT mean the write succeeded
    result = response.json()
    print("Summary:", result.get("Summary"))
    for transaction in result.get("Results", {}).get("Transactions", []):
        print("  Transaction status:", transaction.get("Status"))
    for message in result.get("Messages") or []:
        print("  Message:", message)

    # ---- read-back: the only proof the price landed -------------------------
    read_back = client.post(
        f"{ui_server}/api/v2/transaction/get",
        headers=headers,
        json={
            "ServiceName": "JobContractPricing",
            "TransactionStates": [
                {
                    "DataElementName": "FORM.d_dw_job_price_hdr",
                    "Keys": [{"Name": "contract_no", "Value": CONTRACT_NO}],
                },
                {"DataElementName": "JOBPRICELINE.jobpriceline", "Keys": []},
            ],
        },
    )
    read_back.raise_for_status()

    wanted = {"contract_no", "job_no", "item_id", "pricing_method", "price"}
    for name, value in walk(read_back.json()):
        if name in wanted:
            print(f"  {name} = {value}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CompanyId = "ACME";              // FORM key fields go in Edits, not Keys
const string ContractNo = "JOB-1001";
const string JobNo = "1001";                    // unique per header; survives renewals
const string ItemId = "WIDGET-001";           // the line to update
const string Uom = "EA";
const string Price = "36.58";
// ---------------------------------------------------------------------------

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

var payload = new
{
    Name = "JobContractPricing",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",                          // still "New" for updates
            DataElements = new object[]
            {
                new
                {
                    Name = "FORM.d_dw_job_price_hdr",
                    Type = "Form",
                    Keys = Array.Empty<string>(),     // empty
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "company_id", Value = CompanyId },
                                new { Name = "contract_no", Value = ContractNo },
                                new { Name = "job_no", Value = JobNo },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                },
                new
                {
                    Name = "JOBPRICELINE.jobpriceline",
                    Type = "List",
                    Keys = new[] { "item_id" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                // pricing_method BEFORE price -- reversing them zeroes the price
                                new { Name = "item_id", Value = ItemId },
                                new { Name = "uom", Value = Uom },
                                new { Name = "pricing_method", Value = "Price" },
                                new { Name = "price", Value = Price },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();     // HTTP 200 does NOT mean the write succeeded

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
Console.WriteLine($"Summary: {result.RootElement.GetProperty("Summary")}");
if (result.RootElement.TryGetProperty("Results", out var results)
    && results.TryGetProperty("Transactions", out var resultTransactions))
{
    foreach (var transaction in resultTransactions.EnumerateArray())
        Console.WriteLine($"  Transaction status: {transaction.GetProperty("Status")}");
}
if (result.RootElement.TryGetProperty("Messages", out var messages))
{
    foreach (var message in messages.EnumerateArray())
        Console.WriteLine($"  Message: {message}");
}

// ---- read-back: the only proof the price landed ---------------------------
var getPayload = new
{
    ServiceName = "JobContractPricing",
    TransactionStates = new object[]
    {
        new
        {
            DataElementName = "FORM.d_dw_job_price_hdr",
            Keys = new[] { new { Name = "contract_no", Value = ContractNo } },
        },
        new { DataElementName = "JOBPRICELINE.jobpriceline", Keys = Array.Empty<object>() },
    }
};

var readBackResponse = await client.PostAsync(
    $"{uiServer}/api/v2/transaction/get",
    new StringContent(JsonSerializer.Serialize(getPayload), Encoding.UTF8, "application/json"));
readBackResponse.EnsureSuccessStatusCode();

using var readBack = JsonDocument.Parse(await readBackResponse.Content.ReadAsStringAsync());
var wanted = new HashSet<string>
{
    "contract_no", "job_no", "item_id", "pricing_method", "price"
};
foreach (var (name, value) in Walk(readBack.RootElement))
{
    if (wanted.Contains(name))
        Console.WriteLine($"  {name} = {value}");
}

// --- helpers ---------------------------------------------------------------

// Yield every {"Name": ..., "Value": ...} pair anywhere in a response.
static IEnumerable<(string Name, string Value)> Walk(JsonElement node)
{
    if (node.ValueKind == JsonValueKind.Object)
    {
        if (node.TryGetProperty("Name", out var name) && node.TryGetProperty("Value", out var value))
            yield return (name.ToString(), value.ToString());
        foreach (var property in node.EnumerateObject())
            foreach (var pair in Walk(property.Value))
                yield return pair;
    }
    else if (node.ValueKind == JsonValueKind.Array)
    {
        foreach (var item in node.EnumerateArray())
            foreach (var pair in Walk(item))
                yield return pair;
    }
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

**Notes:**

- **Converting `pricing_method` from `"Source"` to `"Price"`** works in the same call. The previously-set `source_price` and `multiplier` are NOT auto-cleared on the row, but become dormant since the `"Price"` method only reads `price`.
- **Use `POST /api/v2/transaction/get`** to retrieve the existing FORM values (`company_id`, `job_no`, `end_date`) before submitting the update:

  ```json
  {
    "ServiceName": "JobContractPricing",
    "TransactionStates": [{
      "DataElementName": "FORM.d_dw_job_price_hdr",
      "Keys": [{"Name": "contract_no", "Value": "JOB-1001"}]
    }]
  }
  ```
- **Per-line latency** observed at ~0.8s. For bulk updates, single-line calls are easier to retry on failure than batches.
- **Expired contracts are editable here** as long as you do not send `end_date` — the *"end date must be equal to or greater than today"* check runs only when `end_date` is in the payload. See the `end_date` bullet above.
- **Identify renewals by `job_no`.** Contract renewals can leave the same `contract_no` on two header rows; `job_no` is unique. Include it in the FORM Edits whenever it's known.

#### Upsert Semantics -- Keyed Rows Insert When Absent

`Status: "New"` with a keyed List row is an **upsert**: if the key matches an existing row it updates that row, and if it doesn't match, P21 **inserts a new row**. This means the Transaction API can add brand-new lines to an existing contract -- no Interactive API needed. Verified live: 81 new lines added to an existing contract in one run (price, pricing_method, and commission cost all confirmed in the database with unique `line_no` values).

The payload is identical to the update example above -- the only difference is whether `item_id` already exists on the contract.

**Concurrency gotcha -- one transaction per POST when inserting lines.** Every transaction re-saves the shared FORM header. If you batch several line-insert transactions into one POST:

- all but one fail with an optimistic-concurrency error (*"Your changes could not be saved because changes to this information have been made outside of..."*), and
- the transactions that do land can get **duplicate `line_no`** values, because `line_no` is not incremented across transactions within a single POST.

Submit each insert as its own POST -- each one then sees the current max `line_no` and increments it correctly. (This applies to **inserts that re-save the same header**; editing existing keyed rows -- prices, bin quantities -- batches fine in one POST.)

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) verified the upsert behavior and the header-collision failure mode.

#### Setting a Line's Source Location (`source_location_id`)

A contract line carries its own source location, `job_price_line.source_location_id` (label *Src Location ID* on the line grid). Set it with the same keyed line edit as a price change: select the line by `item_id` and send `source_location_id` with the location ID.

```json
{
  "Name": "JobContractPricing",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      { "Name": "FORM.d_dw_job_price_hdr", "Type": "Form", "Keys": [],
        "Rows": [{ "Edits": [ {"Name": "job_no", "Value": "1001"},
                              {"Name": "contract_no", "Value": "JOB-1001"} ] }] },
      { "Name": "JOBPRICELINE.jobpriceline", "Type": "List", "Keys": ["item_id"],
        "Rows": [{ "Edits": [ {"Name": "item_id", "Value": "WIDGET-001"},
                              {"Name": "source_location_id", "Value": "20"} ] }] }
    ]
  }]
}
```

Verified on a 26.1.6004.0 test tenant (December 2026), each result read back from `job_price_line`:

- **The value is written as sent.** `source_location_id` went from NULL to `20`, and the line's `last_maintained_by` and `date_last_modified` were stamped with the token's user.
- **An empty value clears it.** `"Value": ""` set the column back to NULL. The result was the same with and without `"IgnoreIfEmpty": false` on the edit.
- **A location that does not exist is refused.** The whole transaction fails with *"The location "99999" could not be retrieved."* and nothing is written.
- **The item does not have to be stocked at the location.** A location with no `inv_loc` row for the line's item was accepted.
- **The header is not re-saved.** With `end_date` left out, `job_price_hdr.date_last_modified` did not change. See [Updating an Existing Contract](#updating-an-existing-contract).
- **Send `job_no` before `contract_no`.** The test contract number was on two headers (a renewal). Sent first, `contract_no` loaded the other header and `job_no` was then refused: *"Column is disabled: job_no"*. With `job_no` first, the edit landed on the intended header.

Not tested: whether order entry uses the line's source location when a sales order line is priced from the contract. Read `oe_line.source_loc_id` after entry before you rely on it.

Full runnable version: [Example -- update one line's price](#updating-an-existing-contract) above. Replace the `uom`, `pricing_method` and `price` edits with `source_location_id`, and move `job_no` ahead of `contract_no` ([#334](https://github.com/mrwuss/p21-api-documentation/issues/334)). That program, changed this way, set the value on the test tenant (confirmed in `job_price_line`). Its read-back is keyed by `contract_no` alone, so on a shared contract number it reads the other header.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — the line edit, used on a test tenant (December 2026). Re-verified here on 26.1.6004.0, with the refusal, clearing and header checks added.

#### Editing Bin Quantities on an Existing Contract

Contract bin quantities (`BINS.bins` -- `min_qty`, `max_qty`, `reorder_qty`, `capacity`) live on a sub-tab that is normally disabled until a parent row is selected, which the stateless Transaction API cannot do. **`IgnoreDisabled: true` unlocks it** (see [IgnoreDisabled](#ignoredisabled)). One POST, batchable across many bins:

> Payload shape only. Full runnable version -- same POST, same response checks: [Updating an Existing Contract](#updating-an-existing-contract).

```json
{
    "Name": "JobContractPricing",
    "UseCodeValues": false,
    "IgnoreDisabled": true,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {
                "Name": "FORM.d_dw_job_price_hdr", "Type": "Form", "Keys": [],
                "Rows": [{"Edits": [
                    {"Name": "job_no", "Value": "1001"},
                    {"Name": "customer_id", "Value": "100198"},
                    {"Name": "ship_to_id", "Value": "200"}
                ]}]
            },
            {
                "Name": "JOBPRICELINE.jobpriceline", "Type": "List", "Keys": ["item_id"],
                "Rows": [{"Edits": [
                    {"Name": "item_id", "Value": "WIDGET-001"}
                ]}]
            },
            {
                "Name": "BINS.bins", "Type": "List",
                "Keys": ["contract_bin_id", "customer_id", "ship_to_id"],
                "Rows": [{"Edits": [
                    {"Name": "contract_bin_id", "Value": "A01-02"},
                    {"Name": "customer_id", "Value": "100198"},
                    {"Name": "ship_to_id", "Value": "200"},
                    {"Name": "min_qty", "Value": "30"},
                    {"Name": "max_qty", "Value": "100"},
                    {"Name": "reorder_qty", "Value": "40"},
                    {"Name": "capacity", "Value": "100"}
                ]}]
            }
        ]
    }]
}
```

Gotchas (all verified live):

- **`IgnoreDisabled: true` is mandatory** -- without it the defaults template trips *"Column is disabled: ..."* and the BINS tab stays locked.
- **Select the line by `item_id`** (the JOBPRICELINE key). Selecting by `line_no` alone fails with *"Sequence contains no matching element."* If the same item appears on multiple lines, add `line_no` as a second key.
- **Batching is fine here**: repeat the `JOBPRICELINE` + `BINS.bins` pair per bin inside the same Transaction. Unlike line inserts, bin edits don't collide on the header.
- **No `end_date` required** on this path -- it works on expired contracts too, as line-field updates do when `end_date` is omitted.
- HTTP 200 can still carry `Summary.Failed > 0` -- check `Summary` and `Messages`.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) discovered and verified the `IgnoreDisabled` bins path (single and multi-bin batches, database-confirmed). The Interactive API (select ship-to row, then line, then BINS tab) also works as a slower fallback.

#### Known Limitations

- **Commission fields disabled by default:** require `IgnoreDisabled: true` (see [Commission Costs](#commission-costs) above).
- **`corp_address_id` read-only after save:** Must be set during initial creation.
- **Status `"Existing"` is not a valid Transaction status:** Setting `Transactions[0].Status = "Existing"` (or `"Update"`, `"Change"`) is rejected — a clean HTTP 400 on 26.1.5940.0, an HTTP 500 `NullReferenceException` at `ToInternalBeSpecification` on earlier builds. Use `"New"` for both create and update -- see [Updating an Existing Contract](#updating-an-existing-contract) and [`Status: "New"` is the only value the enum accepts](#status-new-is-the-only-value-the-enum-accepts).

#### Example: Create a Job Contract with Break and Non-Break Lines

> **This example cannot succeed on P21 26.1.** It sends a `VALUES.values` DataElement, and every write to that element is refused — atomically, so the transaction creates **no contract and no lines**. See [VALUES Writes Are Refused on 26.1](#values-writes-are-refused-on-261). The example is kept because it is the correct payload *shape* (header → line → its VALUES, interleaved per break line) and because the same transaction **with the `VALUES.values` element deleted** does succeed. Delete DataElement 4 to get a runnable version.

Separately -- and unrelated to that hazard -- two ordinary validation requirements that this example originally got wrong, both verified on 26.1:

- **`contract_no` is required on the header.** A header submitted without it fails with `Required value missing for Contract No (for Job/Contract Hdr) on row 1.` P21 does not assign the number for you on this path, so it is included in the payload below. Reading `contract_no` back out of the response (as the code at the end of each tab does) is only meaningful as a confirmation of the number **you** supplied.
- **A contract cannot be created as a bare header.** The transaction must include a fully specified line, `uom` included; a header sent with no line element at all fails with `Required value missing for Uom (for Job/Contract Line) on row 1.` You cannot create the header first and add lines in a later call.

<!-- tabs -->
```python
"""Create a job contract with a fixed-price line and a break line (VALUES refused on 26.1)."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"
CONTRACT_NO = "JOB-1001"                  # required -- P21 does not assign it here
CUSTOMER_ID = "100198"
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def walk(node):
    """Yield every {"Name": ..., "Value": ...} pair anywhere in a response."""
    if isinstance(node, dict):
        if "Name" in node and "Value" in node:
            yield node["Name"], node["Value"]
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Create a contract with one fixed-price line and one break line
    payload = {
        "Name": "JobContractPricing",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                # 1. Contract header
                {
                    "Name": "FORM.d_dw_job_price_hdr",
                    "Type": "Form",
                    "Keys": [],
                    "Rows": [{
                        "Edits": [
                            {"Name": "company_id", "Value": COMPANY_ID},
                            {"Name": "contract_no", "Value": CONTRACT_NO},   # required
                            {"Name": "customer_id", "Value": CUSTOMER_ID},
                            {"Name": "corp_address_id", "Value": "1"},
                            {"Name": "end_date", "Value": "2027-12-31"},
                            {"Name": "approved", "Value": "ON"},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
                # 2. Fixed-price line (no breaks)
                {
                    "Name": "JOBPRICELINE.jobpriceline",
                    "Type": "List",
                    "Keys": ["item_id"],
                    "Rows": [{
                        "Edits": [
                            {"Name": "item_id", "Value": "WIDGET-001"},
                            {"Name": "uom", "Value": "EA"},
                            {"Name": "pricing_method", "Value": "Price"},
                            {"Name": "price", "Value": "25.00"},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
                # 3. Break line -- JOBPRICELINE (1 row)
                {
                    "Name": "JOBPRICELINE.jobpriceline",
                    "Type": "List",
                    "Keys": ["item_id"],
                    "Rows": [{
                        "Edits": [
                            {"Name": "item_id", "Value": "WIDGET-002"},
                            {"Name": "uom", "Value": "EA"},
                            {"Name": "pricing_method", "Value": "Source"},
                            {"Name": "source_price", "Value": "Supplier List Price"},
                            {"Name": "multiplier", "Value": "1"},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
                # 4. Break tiers for WIDGET-002 (must follow its JOBPRICELINE).
                #    DELETE THIS ELEMENT to get a version that succeeds on 26.1.
                {
                    "Name": "VALUES.values",
                    "Type": "Form",
                    "Keys": [],
                    "Rows": [{
                        "Edits": [
                            {"Name": "calculation_method_cd", "Value": "Fixed Price"},
                            # Tier 1: qty 1-9 @ $10.00
                            {"Name": "calculation_value1", "Value": "10.00"},
                            {"Name": "break1", "Value": "10"},
                            # Tier 2: qty 10-49 @ $8.50
                            {"Name": "calculation_value2", "Value": "8.50"},
                            {"Name": "break2", "Value": "50"},
                            # Tier 3: qty 50+ @ $7.00
                            {"Name": "calculation_value3", "Value": "7.00"},
                            {"Name": "break3", "Value": "0"},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
            ],
        }],
    }

    response = client.post(f"{ui_server}/api/v2/transaction", headers=headers, json=payload)
    response.raise_for_status()          # HTTP 200 does NOT mean the write succeeded
    result = response.json()
    print("Summary:", result.get("Summary"))
    for transaction in result.get("Results", {}).get("Transactions", []):
        print("  Transaction status:", transaction.get("Status"))
    for message in result.get("Messages") or []:
        print("  Message:", message)

    if (result.get("Summary") or {}).get("Succeeded", 0) > 0:
        txn = result["Results"]["Transactions"][0]
        for edit in txn["DataElements"][0]["Rows"][0]["Edits"]:
            if edit["Name"] == "contract_no":
                # Only a confirmation of the number YOU supplied above.
                print(f"Contract #: {edit['Value']}")
                break

    # ---- read-back: on 26.1 this prints nothing -- the VALUES refusal is
    # atomic, so no contract and no lines were created.
    read_back = client.post(
        f"{ui_server}/api/v2/transaction/get",
        headers=headers,
        json={
            "ServiceName": "JobContractPricing",
            "TransactionStates": [{
                "DataElementName": "FORM.d_dw_job_price_hdr",
                "Keys": [{"Name": "contract_no", "Value": CONTRACT_NO}],
            }],
        },
    )
    read_back.raise_for_status()

    wanted = {"contract_no", "job_no", "customer_id", "end_date"}
    for name, value in walk(read_back.json()):
        if name in wanted:
            print(f"  {name} = {value}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CompanyId = "ACME";
const string ContractNo = "JOB-1001";       // required -- P21 does not assign it here
const string CustomerId = "100198";
// ---------------------------------------------------------------------------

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

// Create a contract with one fixed-price line and one break line
var payload = new
{
    Name = "JobContractPricing",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                // 1. Contract header
                new
                {
                    Name = "FORM.d_dw_job_price_hdr",
                    Type = "Form",
                    Keys = Array.Empty<string>(),
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "company_id", Value = CompanyId },
                                new { Name = "contract_no", Value = ContractNo },
                                new { Name = "customer_id", Value = CustomerId },
                                new { Name = "corp_address_id", Value = "1" },
                                new { Name = "end_date", Value = "2027-12-31" },
                                new { Name = "approved", Value = "ON" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                },
                // 2. Fixed-price line (no breaks)
                new
                {
                    Name = "JOBPRICELINE.jobpriceline",
                    Type = "List",
                    Keys = new[] { "item_id" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "item_id", Value = "WIDGET-001" },
                                new { Name = "uom", Value = "EA" },
                                new { Name = "pricing_method", Value = "Price" },
                                new { Name = "price", Value = "25.00" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                },
                // 3. Break line -- JOBPRICELINE (1 row)
                new
                {
                    Name = "JOBPRICELINE.jobpriceline",
                    Type = "List",
                    Keys = new[] { "item_id" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "item_id", Value = "WIDGET-002" },
                                new { Name = "uom", Value = "EA" },
                                new { Name = "pricing_method", Value = "Source" },
                                new { Name = "source_price", Value = "Supplier List Price" },
                                new { Name = "multiplier", Value = "1" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                },
                // 4. Break tiers for WIDGET-002 (must follow its JOBPRICELINE).
                //    DELETE THIS ELEMENT to get a version that succeeds on 26.1.
                new
                {
                    Name = "VALUES.values",
                    Type = "Form",
                    Keys = Array.Empty<string>(),
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "calculation_method_cd", Value = "Fixed Price" },
                                // Tier 1: qty 1-9 @ $10.00
                                new { Name = "calculation_value1", Value = "10.00" },
                                new { Name = "break1", Value = "10" },
                                // Tier 2: qty 10-49 @ $8.50
                                new { Name = "calculation_value2", Value = "8.50" },
                                new { Name = "break2", Value = "50" },
                                // Tier 3: qty 50+ @ $7.00
                                new { Name = "calculation_value3", Value = "7.00" },
                                new { Name = "break3", Value = "0" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();     // HTTP 200 does NOT mean the write succeeded

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
Console.WriteLine($"Summary: {result.RootElement.GetProperty("Summary")}");
if (result.RootElement.TryGetProperty("Results", out var results)
    && results.TryGetProperty("Transactions", out var resultTransactions))
{
    foreach (var transaction in resultTransactions.EnumerateArray())
        Console.WriteLine($"  Transaction status: {transaction.GetProperty("Status")}");

    if (result.RootElement.GetProperty("Summary").GetProperty("Succeeded").GetInt32() > 0)
    {
        var edits = resultTransactions[0]
            .GetProperty("DataElements")[0]
            .GetProperty("Rows")[0]
            .GetProperty("Edits");
        foreach (var edit in edits.EnumerateArray())
        {
            if (edit.GetProperty("Name").GetString() == "contract_no")
            {
                // Only a confirmation of the number YOU supplied above.
                Console.WriteLine($"Contract #: {edit.GetProperty("Value")}");
                break;
            }
        }
    }
}
if (result.RootElement.TryGetProperty("Messages", out var messages))
{
    foreach (var message in messages.EnumerateArray())
        Console.WriteLine($"  Message: {message}");
}

// ---- read-back: on 26.1 this prints nothing -- the VALUES refusal is
// atomic, so no contract and no lines were created.
var getPayload = new
{
    ServiceName = "JobContractPricing",
    TransactionStates = new[]
    {
        new
        {
            DataElementName = "FORM.d_dw_job_price_hdr",
            Keys = new[] { new { Name = "contract_no", Value = ContractNo } },
        }
    }
};

var readBackResponse = await client.PostAsync(
    $"{uiServer}/api/v2/transaction/get",
    new StringContent(JsonSerializer.Serialize(getPayload), Encoding.UTF8, "application/json"));
readBackResponse.EnsureSuccessStatusCode();

using var readBack = JsonDocument.Parse(await readBackResponse.Content.ReadAsStringAsync());
var wanted = new HashSet<string> { "contract_no", "job_no", "customer_id", "end_date" };
foreach (var (name, value) in Walk(readBack.RootElement))
{
    if (wanted.Contains(name))
        Console.WriteLine($"  {name} = {value}");
}

// --- helpers ---------------------------------------------------------------

// Yield every {"Name": ..., "Value": ...} pair anywhere in a response.
static IEnumerable<(string Name, string Value)> Walk(JsonElement node)
{
    if (node.ValueKind == JsonValueKind.Object)
    {
        if (node.TryGetProperty("Name", out var name) && node.TryGetProperty("Value", out var value))
            yield return (name.ToString(), value.ToString());
        foreach (var property in node.EnumerateObject())
            foreach (var pair in Walk(property.Value))
                yield return pair;
    }
    else if (node.ValueKind == JsonValueKind.Array)
    {
        foreach (var item in node.EnumerateArray())
            foreach (var pair in Walk(item))
                yield return pair;
    }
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

---

### Assembly Service

The `Assembly` service creates assembly/BOM (bill of materials) definitions for existing inventory items. It defines which components make up an assembled product, along with routing steps and cost estimates. It has 15 DataElements; the key ones are documented below.

See also: [Production & Labor API](12-Production-Labor-API.md) for production order workflows that consume assembly definitions.

#### Service Definition

```http
GET /api/v2/definition/Assembly
```

#### Header -- `TABPAGE_1.assemblyhdr` (Form, 36 fields)

Key: `inv_mast_item_id`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `inv_mast_item_id` | Char | Yes | Item ID (must exist in inventory) |
| `pricing_option` | Char | No | Pricing option for the assembly |
| `default_disposition` | Char | No | Default disposition code |
| `production_order_processing` | Char | No | Production order processing flag |
| `copy_item_id` | Char | No | Copy BOM from existing assembly (`cc_` prefix = computed/client column) |
| `revision_level` | Char | No | Assembly revision level |
| `allow_disassembly` | Char | No | Allow disassembly flag |
| `hose_assembly_flag` | Char | No | Hose assembly indicator |

> **Important:** `inv_mast_item_id` must reference an existing inventory item. Non-existent items return "This item ID is not valid". Items that already have assembly definitions are blocked from re-creation.

#### Components/BOM -- `TABPAGE_17.tp_17_dw_17` (List, 20 fields)

Key: `item_id_service_labor_id`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `item_id_service_labor_id` | Char | Yes | Component item ID or labor ID |
| `quantity` (`qty_needed`) | Decimal | No | Quantity needed per assembly |
| `component_type` | Char | No | Component type (see valid values below) |
| `operation_cd` | Char | No | Operation code |
| `unit_of_measure` | Char | No | UOM (auto-populated from item master if omitted) |
| `backflush_flag` | Char | No | Backflush flag |

**`component_type` valid values:** `Hose fitting/adaptor`, `Hose sleeve`, `Hose/cable`, `None`

These values are hose-assembly-specific. For non-hose assemblies, omit `component_type` entirely -- it defaults to empty (`IgnoreIfEmpty: true`).

**`unit_of_measure`:** Not required (`IgnoreIfEmpty: true`). When omitted, P21 auto-populates from the item master -- standard P21 behavior.

#### Routing -- `ROUTING_TABPAGE.process` (Form) + `ROUTING_TABPAGE.stage_x_process` (List, 22 fields)

| Field | Type | Description |
|-------|------|-------------|
| `process_code` | Char | Process/routing code |
| `sequence_no` | Long | Operation sequence number |
| `cost` | Decimal | Cost for this routing step |
| `cost_type` | Char | Cost type classification |
| `estimated_hours` | Decimal | Estimated hours for this step |

#### Part + Assembly Creation Workflow

Assembly definitions are metadata attached to existing inventory items. Creating a new assembly-item from scratch requires two steps:

1. **Create the item** via Inventory REST API (`POST /api/inventory/parts`)
2. **Create the assembly definition** via Transaction API (`Assembly` service)

The Assembly service does NOT create new inventory items -- it adds BOM metadata to an item that already exists.

**Create through the Transaction API works on a plain item, and fails on an item that is already a component of another assembly.**

| Case | Result |
|---|---|
| Item is not a component anywhere | Header `TABPAGE_1.assemblyhdr` with `inv_mast_item_id` + component rows on `TABPAGE_17.tp_17_dw_17` → `Succeeded: 1`; `assembly_hdr` and one `assembly_line` per component written |
| Item is already a component of an existing assembly | The window asks *"…is a component of an existing assembly, continue?"*; the Transaction API answers **No** and the save throws `Cannot insert the value NULL into column 'inv_mast_uid', table '…assembly_hdr'` (SQL error 3621, "No changes made to database"). Nothing is left behind |
| Same, with `production_order_processing` = `OFF` | Refused earlier and more clearly, on the header element: *"This item is another assembly item's component. You cannot change it to be a bypass assembly item."* Nothing is left behind |

For the second case use the **Interactive** `Assembly` window: set `TABPAGE_1.assemblyhdr.inv_mast_item_id`, answer the popup **Yes** (`cb_1`), fill row 1 of `tp_17_dw_17` (it already exists — `add_row` + `select_row` for each further component), set the header flags, save. Check `assembly_line` before the first write: a `component_inv_mast_uid` match tells you which path the item needs. Leave `copy_item_id` out — it was not tested.

**Edits to an existing assembly work through the Transaction API**, with keyed `Status: "New"` and **no `IgnoreDisabled`**: a header flag keyed on `inv_mast_item_id`; a component's `quantity` keyed on `item_id_service_labor_id`; and removing a component with `delete_flag` = `ON` on its row.

```json
{ "Name": "Assembly", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "TABPAGE_1.assemblyhdr", "Type": "Form", "Keys": ["inv_mast_item_id"],
      "Rows": [{ "Edits": [ {"Name": "inv_mast_item_id", "Value": "ITEM-001"} ],
                 "RelativeDateEdits": [] }] },
    { "Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": ["item_id_service_labor_id"],
      "Rows": [{ "Edits": [
        {"Name": "item_id_service_labor_id", "Value": "COMP-A"},
        {"Name": "quantity",                 "Value": "5"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

- The component quantity lands in **`assembly_line.quantity`**. `assembly_line.qty_needed` is a different column and stays `0` — read `quantity` back.
- A deleted component stays in `assembly_line` with `delete_flag = 'Y'`.
- **`allow_disassembly` is disabled while `production_order_processing` is `OFF`** (*"Column is disabled: allow_disassembly"*). With `production_order_processing` = `ON` it is writable, and setting `production_order_processing` back to `OFF` resets `allow_disassembly` to `N`.

**Runnable:** [`assembly_create_edit.py`](../examples/python/recipes/assembly_create_edit.py) · [`AssemblyCreateEdit.cs`](../examples/csharp/Recipes/AssemblyCreateEdit.cs) (Recipes menu 22) · payloads [`assembly-create.json`](../examples/payloads/json/assembly-create.json), [`assembly-edit-component.json`](../examples/payloads/json/assembly-edit-component.json), [`assembly-delete-component.json`](../examples/payloads/json/assembly-delete-component.json). Modes `create`, `set-flag`, `set-qty`, `delete-component`; `create` checks `assembly_hdr` and `assembly_line` first and stops on an item that already has an assembly or is already a component. Every mode reads `assembly_hdr` and `assembly_line` back over OData.

> **Credit:** verified here by the maintainer on 26.1.5950.0 (October 2026), originally reported by [Alex Westemeier](https://github.com/AWestemeier). **Python and C# examples run on play 26.1.5950.0, 2026-10-10:** each created an assembly (two components, `production_order_processing` `OFF`) on a throwaway item made with the Inventory REST API, set `production_order_processing` to `ON`, changed one component's quantity from 2 to 5, and deleted the other component — every step confirmed by the OData read-back. The component-of-another-assembly refusals above were re-run on the same build.

#### Assembly defaults on create: print flags and the creating user

A create that sends only `inv_mast_item_id` and the components stores the window's defaults for every print flag. On a test tenant, 26.1.6004.0 (November 2026), the new `assembly_hdr` matched `GET /api/v2/defaults/Assembly` exactly:

| Field (label) | Default | Stored |
|---|---|---|
| `print_compnts_on_pick_ticket` (*Pick Tickets*) | `ON` | `Y` — components print on pick tickets |
| `print_components_on_invoice` (*Invoices*) | `OFF` | `N` |
| `print_return_to_stock_components` | `ON` | `Y` |
| `print_incomplete_assemblies` | `ON` | `Y` |
| `print_traveler_with_prodorder` | `OFF` | `N` |
| `production_order_processing` | `ON` | `Y` |

The defaults are the tenant's, so read `/defaults` on yours and send any flag you need set the other way. `assembly_hdr` and `assembly_line` record the token's user in both `created_by` and `last_maintained_by`, in upper case, unlike the [Inventory REST item create](11-Inventory-REST-API.md#who-a-create-is-recorded-as-created_by-is-admin), which records `Admin` as the creator; the program there reads both.

> **Credit:** *@mrwuss* — lead from an integration, verified on a test tenant, November 2026 ([#307](https://github.com/mrwuss/p21-api-documentation/issues/307)).

#### Defaults and Disabled Fields on Create

**Send `production_order_processing` explicitly.** On a create that omits it, the new assembly came back with `production_order_processing` = `ON`, which makes it a production-order assembly rather than a kit (see [12 § Assembly Behavior Flags](12-Production-Labor-API.md#assembly-behavior-flags)). The `ON` default may come from a system setting rather than the service, so it can differ on your tenant. The field is writable on create — send `ON` or `OFF` deliberately and read `assembly_hdr` back.

**`item_desc` and `prorate_cost_by` are disabled on create.** Sending either aborts the transaction:

```text
TABPAGE_1.assemblyhdr: Error processing data element: assemblyhdr : Column is disabled: item_desc
```

`item_desc` comes from the item itself (`inv_mast.item_desc`); change it on the item. The service fails on the first disabled field it meets, so a payload copied from an existing assembly's read fails one field at a time. Create with the minimum — header `inv_mast_item_id` plus `production_order_processing`, and `item_id_service_labor_id` + `quantity` per component row — then set other header fields with a second keyed `Status: "New"` Transaction on `inv_mast_item_id`. A follow-up Transaction is also how you change `production_order_processing` on an assembly created with the wrong value.

> **Credit:** *@mrwuss* — verified on production 26.1, May 2026 ([#180](https://github.com/mrwuss/p21-api-documentation/issues/180)).

#### Known Limitations

- **Status "Existing" is rejected:** Same as every other service — HTTP 400 on 26.1.5940.0, `NullReferenceException` HTTP 500 on earlier builds. Modify an existing assembly with keyed `Status: "New"` Transactions instead (see above).
- **An item that is already a component of another assembly** cannot be given its own assembly through the Transaction API — use the Interactive window (see above).
- **Item must exist first:** `inv_mast_item_id` must reference an existing item.
- **No re-creation:** Items that already have assembly definitions cannot have a second assembly created.

#### Example: Create an Assembly Definition

<!-- tabs -->
```python
"""Create an assembly/BOM definition on an existing inventory item, then read it back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "WIDGET-001"                    # must ALREADY exist in inventory
COMPONENT_A = "COMPONENT-A"               # component items, also pre-existing
COMPONENT_B = "COMPONENT-B"
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def walk(node):
    """Yield every {"Name": ..., "Value": ...} pair anywhere in a response."""
    if isinstance(node, dict):
        if "Name" in node and "Value" in node:
            yield node["Name"], node["Value"]
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Create assembly definition for an existing item.
    # The Assembly service does NOT create the inventory item itself.
    payload = {
        "Name": "Assembly",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [
                # Assembly header
                {
                    "Name": "TABPAGE_1.assemblyhdr",
                    "Type": "Form",
                    "Keys": ["inv_mast_item_id"],
                    "Rows": [{
                        "Edits": [
                            {"Name": "inv_mast_item_id", "Value": ITEM_ID},
                            {"Name": "allow_disassembly", "Value": "ON"},
                        ],
                        "RelativeDateEdits": [],
                    }],
                },
                # BOM components
                {
                    "Name": "TABPAGE_17.tp_17_dw_17",
                    "Type": "List",
                    "Keys": ["item_id_service_labor_id"],
                    "Rows": [
                        {
                            "Edits": [
                                {
                                    "Name": "item_id_service_labor_id",
                                    "Value": COMPONENT_A,
                                },
                                {"Name": "quantity", "Value": "2"},
                                {"Name": "operation_cd", "Value": "ASSY"},
                            ],
                            "RelativeDateEdits": [],
                        },
                        {
                            "Edits": [
                                {
                                    "Name": "item_id_service_labor_id",
                                    "Value": COMPONENT_B,
                                },
                                {"Name": "quantity", "Value": "1"},
                                {"Name": "operation_cd", "Value": "ASSY"},
                            ],
                            "RelativeDateEdits": [],
                        },
                    ],
                },
            ],
        }],
    }

    response = client.post(f"{ui_server}/api/v2/transaction", headers=headers, json=payload)
    response.raise_for_status()          # HTTP 200 does NOT mean the write succeeded
    result = response.json()
    print("Summary:", result.get("Summary"))
    for transaction in result.get("Results", {}).get("Transactions", []):
        print("  Transaction status:", transaction.get("Status"))
    for message in result.get("Messages") or []:
        print("  Message:", message)

    # ---- read-back: the only proof the definition landed --------------------
    read_back = client.post(
        f"{ui_server}/api/v2/transaction/get",
        headers=headers,
        json={
            "ServiceName": "Assembly",
            "TransactionStates": [
                {
                    "DataElementName": "TABPAGE_1.assemblyhdr",  # Keys: inv_mast_item_id
                    "Keys": [{"Name": "inv_mast_item_id", "Value": ITEM_ID}],
                },
                {"DataElementName": "TABPAGE_17.tp_17_dw_17", "Keys": []},
            ],
        },
    )
    read_back.raise_for_status()

    wanted = {"inv_mast_item_id", "allow_disassembly",
              "item_id_service_labor_id", "quantity"}
    for name, value in walk(read_back.json()):
        if name in wanted:
            print(f"  {name} = {value}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string ItemId = "WIDGET-001";                    // must ALREADY exist in inventory
const string ComponentA = "COMPONENT-A";               // components, also pre-existing
const string ComponentB = "COMPONENT-B";
// ---------------------------------------------------------------------------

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

// Create assembly definition for an existing item.
// The Assembly service does NOT create the inventory item itself.
var payload = new
{
    Name = "Assembly",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                // Assembly header
                new
                {
                    Name = "TABPAGE_1.assemblyhdr",
                    Type = "Form",
                    Keys = new[] { "inv_mast_item_id" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "inv_mast_item_id", Value = ItemId },
                                new { Name = "allow_disassembly", Value = "ON" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                },
                // BOM components
                new
                {
                    Name = "TABPAGE_17.tp_17_dw_17",
                    Type = "List",
                    Keys = new[] { "item_id_service_labor_id" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "item_id_service_labor_id", Value = ComponentA },
                                new { Name = "quantity", Value = "2" },
                                new { Name = "operation_cd", Value = "ASSY" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "item_id_service_labor_id", Value = ComponentB },
                                new { Name = "quantity", Value = "1" },
                                new { Name = "operation_cd", Value = "ASSY" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();     // HTTP 200 does NOT mean the write succeeded

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
Console.WriteLine($"Summary: {result.RootElement.GetProperty("Summary")}");
if (result.RootElement.TryGetProperty("Results", out var results)
    && results.TryGetProperty("Transactions", out var resultTransactions))
{
    foreach (var transaction in resultTransactions.EnumerateArray())
        Console.WriteLine($"  Transaction status: {transaction.GetProperty("Status")}");
}
if (result.RootElement.TryGetProperty("Messages", out var messages))
{
    foreach (var message in messages.EnumerateArray())
        Console.WriteLine($"  Message: {message}");
}

// ---- read-back: the only proof the definition landed ----------------------
var getPayload = new
{
    ServiceName = "Assembly",
    TransactionStates = new object[]
    {
        new
        {
            DataElementName = "TABPAGE_1.assemblyhdr",       // Keys: inv_mast_item_id
            Keys = new[] { new { Name = "inv_mast_item_id", Value = ItemId } },
        },
        new { DataElementName = "TABPAGE_17.tp_17_dw_17", Keys = Array.Empty<object>() },
    }
};

var readBackResponse = await client.PostAsync(
    $"{uiServer}/api/v2/transaction/get",
    new StringContent(JsonSerializer.Serialize(getPayload), Encoding.UTF8, "application/json"));
readBackResponse.EnsureSuccessStatusCode();

using var readBack = JsonDocument.Parse(await readBackResponse.Content.ReadAsStringAsync());
var wanted = new HashSet<string>
{
    "inv_mast_item_id", "allow_disassembly", "item_id_service_labor_id", "quantity"
};
foreach (var (name, value) in Walk(readBack.RootElement))
{
    if (wanted.Contains(name))
        Console.WriteLine($"  {name} = {value}");
}

// --- helpers ---------------------------------------------------------------

// Yield every {"Name": ..., "Value": ...} pair anywhere in a response.
static IEnumerable<(string Name, string Value)> Walk(JsonElement node)
{
    if (node.ValueKind == JsonValueKind.Object)
    {
        if (node.TryGetProperty("Name", out var name) && node.TryGetProperty("Value", out var value))
            yield return (name.ToString(), value.ToString());
        foreach (var property in node.EnumerateObject())
            foreach (var pair in Walk(property.Value))
                yield return pair;
    }
    else if (node.ValueKind == JsonValueKind.Array)
    {
        foreach (var item in node.EnumerateArray())
            foreach (var pair in Walk(item))
                yield return pair;
    }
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

### Item Service -- Nested Location Edits

The `Item` service (Item Maintenance window) supports **nested DataElement navigation** that mirrors the UI: select the item, select a location row, then edit that location's detail. This is the Transaction-API equivalent of "select parent row → edit child detail," and it works because the Item window's tabs aren't gated behind row selection. It's a good template for any nested edit.

> The two payloads below are shapes, not programs -- swap either into the `payload` of a complete example. Full runnable version: [Create Order](#create-order).

#### Set an item's primary bin at a location (Form → List → Form)

```json
{
    "Name": "Item",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["item_id"],
              "Rows": [{ "Edits": [ {"Name": "item_id", "Value": "WIDGET-001"} ] }] },
            { "Name": "TABPAGE_17.invloclist", "Type": "List", "Keys": ["location_id"],
              "Rows": [{ "Edits": [ {"Name": "location_id", "Value": "10"} ] }] },
            { "Name": "TABPAGE_18.inv_loc_detail", "Type": "Form", "Keys": ["location_id"],
              "Rows": [{ "Edits": [ {"Name": "bin", "Value": "A01-02"} ] }] }
        ]
    }]
}
```

`Status: "New"` with populated `Keys` updates the existing keyed record (it does not create a new item).

> **Do not repeat `location_id` in the detail form's `Edits`.** It identifies the row and belongs in `Keys` only; as an edit it is a disabled column and fails the whole transaction — `General Exception: Column is disabled: location_id`, `Failed: 1` (verified 26.1.5940.0, August 2026). `IgnoreDisabled: true` silences the error, which is the wrong fix: it is [the flag whose success proves nothing](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing). Drop the field instead. The same applies to `track_bins` and every other edit on this form.

#### Set an item's primary supplier at a location (Form → List → List)

Same window, one level different — the third element is the supplier list:

```json
{ "Name": "SUPPLIER_X_LOCATION.supplier_x_location", "Type": "List", "Keys": ["supplier_id"],
  "Rows": [{ "Edits": [
      {"Name": "supplier_id", "Value": "10050"},
      {"Name": "primary_supplier", "Value": "ON"}
  ] }] }
```

What this writes, and the cascade (verified on a 68-item production run):

- `primary_supplier` maps to `inventory_supplier_x_loc.primary_supplier` (a Y/N flag) — **not** `inv_loc.primary_supplier_id`.
- Setting it `ON` makes P21 auto-unset the previous primary at that location **and** update `inv_loc.primary_supplier_id` to the new supplier. So the flag is the field to **write**; `inv_loc.primary_supplier_id` is the field to **read** when verifying.

#### Adding a Location Supplier Row (the Prerequisite Insert)

The flip above promotes a supplier that is **already** on the location's supplier list. When the row does not exist there is nothing to promote, and the transaction reports success while doing nothing — the [silent no-op](#item-service-gotchas) below. This is the payload that creates the missing row, verified on 26.1.5940.0 (August 2026):

```json
{ "Name": "SUPPLIER_X_LOCATION.supplier_x_location", "Type": "List",
  "Keys": ["location_id", "supplier_id"],
  "Rows": [{ "Edits": [
      {"Name": "location_id", "Value": "10"},
      {"Name": "supplier_id", "Value": "10050"}
  ] }] }
```

Two differences from the flip, and both are load-bearing:

- **Key on `location_id` *and* `supplier_id`.** With both keys and no matching row, the [keyed upsert](#upsert-semantics-keyed-rows-insert-when-absent) inserts one. Keyed on `supplier_id` alone, the write targets the wrong identity — see [Keys — Row Identity and the Collapse Trap](#keys-row-identity-and-the-collapse-trap).
- **Send `IgnoreDisabled: true` at the payload top level.** `location_id` and `supplier_id` are disabled columns on this grid, so without the flag the edits are refused outright: `General Exception: Column is disabled: location_id`, `Failed: 1`, nothing written (verified control run).

P21 creates the item-level `inventory_supplier` record too when it is missing, so one call covers both. The new row lands with `primary_supplier = 'N'`; promote it with the [flip payload](#set-an-items-primary-supplier-at-a-location-form-list-list) afterwards.

> **This is the flag's *other* outcome.** The same `IgnoreDisabled: true` that genuinely inserts here is the one that reports success while writing nothing on other elements — see [Breaking Changes entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing). Nothing in either response tells you which you got. Read the row back.
>
> **Reading it back:** `inventory_supplier_x_loc` is not necessarily exposed over OData (404 on the tested tenant). [`POST /api/v2/transaction/get`](#reading-one-record-post-transactionget) on `Item` returns `SUPPLIER_X_LOCATION.supplier_x_location` with every location's rows, which is the reliable check.

#### Enabling Bin Tracking at a Location (`track_bins`)

`inv_loc.track_bins` is a checkbox on the same location detail form, so it takes the checkbox spelling — `"ON"` / `"OFF"`, not `Y`/`N`:

```json
{ "Name": "TABPAGE_18.inv_loc_detail", "Type": "Form", "Keys": ["location_id"],
  "Rows": [{ "Edits": [ {"Name": "track_bins", "Value": "ON"} ] }] }
```

Verified on 26.1.5940.0 (August 2026), and at scale across ~14,700 item-locations in a test environment. What to expect:

- **Enabling it assigns a primary bin when the item has none.** P21 fills `inv_loc.primary_bin` from the location's default as part of the flip — `NEEDS_BIN` on the tested tenant, `0` on another. Treat the value as environment-specific; treat the *assignment* as certain, and snapshot the old `primary_bin` before a bulk run.
- **`"OFF"` reverts cleanly**, and clears that auto-assigned bin back to NULL.
- **Other-charge items are refused** — `Other charge items cannot track bins.` — as are subtotal/total pseudo-items. `inv_mast.other_charge_item = 'Y'` pre-filters the first group; there is no equivalent flag for the second, so those simply error out harmlessly.
- **A different location's row can block the save.** `Required value missing for primary bin on row N` refers to another `invloclist` row on the same item, not the one being edited.
- **Items with stock on hand deserve a decision, not a batch.** The on-hand quantity goes into the bin the flip assigns. On a 26.1.6004.0 test tenant (December 2026), an item with 6 on hand, all 6 allocated, and no primary bin came out with `primary_bin` `0` and one `inv_bin` row: bin `0`, quantity 6, `qty_allocated` 6. Alex Westemeier saw the same on production: the on-hand landed in bin `0`. Plan where the stock goes before the flip, and exclude these items from a batch.
- **Allocated stock blocks turning it off again.** `"OFF"` on that item was refused: *"Track bins cannot be turned off while this item has allocated quantity at this location."* The clean revert above holds only for a location with nothing allocated.
- **Items that trip the ["Item Issues Detected" popup](#item-issues-detected-popup-root-cause-and-data-fix) fail here**, as they do for every Item write. The Interactive API answers that popup (`cb_1`); the Transaction API cannot.

#### Item Window Element Map (Locations)

The location-side elements chain Form → List → Form/List, and the tab numbers are not guessable:

| Data element | Type | Carries |
|---|---|---|
| `TABPAGE_1.tp_1_dw_1` | Form | the item header — `item_id` |
| `TABPAGE_17.invloclist` | List | the location rows; selects which location the elements below apply to |
| `TABPAGE_18.inv_loc_detail` | Form | that location's detail — `bin`, `track_bins`, … |
| `TABPAGE_23.tp_23_dw_23` | Form | that location's `purchase_class_id` (ABC class) |
| `SUPPLIER_X_LOCATION.supplier_x_location` | List | that location's supplier rows — `supplier_id`, `primary_supplier` |
| `TABPAGE_24.inv_loc_accounts` | List | that location's `gl_account_no`, `revenue_account_no`, `cos_account_no` — **disabled under the Transaction API** (see below) |

#### Changing a Location's Product Group Re-Syncs Its GL Accounts

Editing `product_group_id` on `TABPAGE_18.inv_loc_detail` also rewrites that location's inventory (asset), revenue, and COS accounts to the **target product group's defaults** (`product_group.asset_account_no`, `revenue_account_no`, `cos_account_no`). Nothing in the payload asks for it, nothing in the response mentions it, and `Summary.Succeeded` is `1`.

```json
{ "Name": "TABPAGE_18.inv_loc_detail", "Type": "Form", "Keys": ["location_id"],
  "Rows": [{ "Edits": [ {"Name": "product_group_id", "Value": "PG-B"} ] }] }
```

| Step | `inv_loc.product_group_id` | `gl_account_no` / `revenue_account_no` / `cos_account_no` |
|---|---|---|
| Before | `PG-A` | `11110-01` / `33300-01` / `44400-01` (the `PG-A` defaults) |
| Move to `PG-B` | `PG-B` | **`11110-02` / `33300-02` / `44400-02`** (the `PG-B` defaults) |
| Move back to `PG-A` | `PG-A` | `11110-01` / `33300-01` / `44400-01` |

`audit_trail` records all four columns in the same second, with `created_by` set to the acting user.

> ⚠️ **The re-sync compares the target group's defaults with the location's *current* accounts, not with the source group's defaults.** A location that carries its own accounts (for example, branch-specific accounts where the product group holds one default set) can be reset to the group defaults by a move between two groups whose defaults are **identical**. In that test the reset hit some of the items moved, not all; what decides which was not determined. When the location's accounts already equal the target defaults, only `product_group_id` changes.

This is the Transaction API counterpart of the Item window's *"update GL accounts?"* prompt. The Transaction API answers it with its default (Yes), and there is no way to answer No. In the Interactive API the prompt is a `w_message` you can drive yourself with `ResponseWindowHandlingEnabled: true` — see [04 § Response Windows](04-Interactive-API.md#response-windows).

**You cannot restore the accounts in the same transaction.** The location accounts element `TABPAGE_24.inv_loc_accounts` (keys `location_id`; fields `gl_account_no`, `revenue_account_no`, `cos_account_no`) is in the `Item` definition, but any edit to it fails and aborts the whole transaction, product-group edit included:

```text
General Exception: Column is disabled: gl_account_no
```

To move product groups without losing location accounts:

1. Before the move, snapshot `inv_loc.gl_account_no`, `revenue_account_no`, and `cos_account_no` for every location you will touch.
2. Compare the source and target groups' default accounts in `product_group`. If they differ, the move changes where revenue and COS post; get accounting sign-off first.
3. Make the move.
4. Read the three columns back. Where they changed and the change was not intended, write the snapshot values back by SQL, then read them back again to confirm. The SQL write is unsupported by Epicor and leaves no application-level audit record, so test it on a non-production tenant first and log the before-image yourself.

Whether the [Inventory REST API's `ProductGroupId` update](11-Inventory-REST-API.md#updating-existing-location-fields) re-syncs accounts the same way was not tested.

> **Credit:** *@mrwuss* — verified on play 26.1, September 2026, with a consumer-key token acting as a named user; the SQL restore in step 4 left no location differing from its snapshot ([#166](https://github.com/mrwuss/p21-api-documentation/issues/166)).

#### Item Service Gotchas

- **Silent no-op — the big one.** The target supplier must already have a *location-level* row (`inventory_supplier_x_loc`) at that location. If it doesn't, the transaction still returns `Succeeded = 1` but **nothing flips** — there is no row to promote. (P21 allows cutting a PO to a supplier without location setup, so a supplier can appear in PO history yet be absent from the location's supplier list.) **Always verify `inv_loc.primary_supplier_id` after writing** — do not trust `Succeeded`. Fix: [add the location supplier row first](#adding-a-location-supplier-row-the-prerequisite-insert), then set the flag.
- **"Item Issues Detected" popup — a data defect you can fix, not an API limitation.** Affected items return an `Unexpected response window: Item Issues Detected` (`w_rule_callback_response`) in the response `Messages`. The Transaction API cannot answer the popup, so the transaction aborts and the edit is discarded. The popup comes from a **site-configured DynaChange business rule with `apply_during_save_flag = 'Y'`**, which fires on *every* save of the Item window — so it blocks **all** Item-service writes, not just `product_group_id` changes. The behavior is **deterministic, not per-run session state**: retries fail every time until the underlying data is corrected, and once it is corrected the identical transaction succeeds. Identify the rule and its trigger, fix the data, re-run — see [Item Issues Detected Popup Root Cause and Data Fix](#item-issues-detected-popup-root-cause-and-data-fix). For items you cannot data-fix, fall back to the Interactive API and answer the popup with `cb_1` ("Yes, Proceed Anyway") — see [Item window popups](04-Interactive-API.md#worked-example-item-issues-detected-rule-callback).
- **Uppercase your `item_id` yourself — the API will not.** The P21 client folds a typed item ID to uppercase before it saves, so lowercase item IDs cannot be created through the UI. **The Transaction API applies no such conversion**: a lowercase `item_id` is accepted and the item is created successfully. The resulting record is then effectively unusable — opening it in **Item Maintenance / Item Master Inquiry crashes the client** (reported by maintainers as crashing the browser in the web client), and it is not clear that item-repair tooling detects it. Normalize `item_id` to uppercase in your own code before every create; there is no API-side guard. This is the one place where the Transaction API is known to accept input the application itself would reject. *(Community session, Felipe Maurer, 2026; independently confirmed from production experience. Deliberately **not** re-tested for this documentation — the item it creates cannot be cleaned up through the UI, so do not reproduce it to check, on production or anywhere else.)*
- `SUPPLIER_X_LOCATION` is keyed by `supplier_id` scoped to the selected location row in the Transaction API, so the nested pattern is safe **for updating a row that exists**. It is not enough to *create* one: an insert has to key on both `location_id` and `supplier_id`, and carry `IgnoreDisabled` — see [Adding a Location Supplier Row](#adding-a-location-supplier-row-the-prerequisite-insert). (The equivalent *interactive* flow must match rows on both columns too — the grid holds every location's rows.)

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — patterns and gotchas verified in production (July–August 2026).

- **Supplier cost is written on the Supplier Detail tab.** Select the row on `TABPAGE_6.tp_6_dw_6` (keyed `supplier_id`), then send `cost` on `TABPAGE_7.tp_7_dw_7` with no keys, one supplier per transaction. A `supplier_id` the item does not carry is inserted as a new supplier row. See the [set-supplier-cost recipe](recipes/set-supplier-cost.md).
- **A brand-new item can be created with one raw `Item` POST on 26.1.6004.0**, when the payload carries the units, a supplier, the location, the product group and the discount groups together. See [Creating a New Item in One `Item` POST](#creating-a-new-item-in-one-item-post). The [Inventory REST create](11-Inventory-REST-API.md#minimum-create-payload) is the other route, and the [Interactive `Item` window](04-Interactive-API.md#creating-an-item-in-the-item-window) a third.
- **A soft-deleted item is terminal for the raw `Item` service — not just for a second `delete_flag=ON`.** Setting `delete_flag=ON` (`ValidValues: ["ON", "OFF"]`, column `inv_mast.delete_flag`) on an item succeeds the first time; OData then shows `delete_flag = 'Y'` and the row is still returned (soft delete, not hidden — same pattern as the [Customer salesrep grid](#customer-service-removing-a-salesrep-grid-row)). **Any** subsequent `Item`-service write against that item is then `Blocked` — not only a repeated `delete_flag=ON`, but an unrelated field like `item_desc` fails identically:
  ```
  Null filter expression passed to of_Retrieve for Discount Group.
   A valid discount group ID must be entered.
   'Purchase Group' is a required column.
  Transaction 1: TABPAGE_1.tp_1_dw_1, row 1: Blocked DataElement: tp_1_dw_1, Column: item_id, Value: <item_id>
  ```
  The message's exact missing-column list varies by request (sometimes `'Purchase Group'`, sometimes `Location ID`), which is itself the tell: deleting the item invalidates the location/discount-group context the form revalidates on *every* subsequent save, and the Transaction API has no wizard session to re-sequence it. There is no undelete or repair path through this service; treat `delete_flag=ON` as one-shot. Callers that need idempotent delete should read `inv_mast.delete_flag` over OData first and skip the `Item` POST entirely when it is already `Y`. Verified live, 26.1 (September 2026), against throwaway items created through `POST /api/inventory/parts`. *(Filed as [#160](https://github.com/mrwuss/p21-api-documentation/issues/160).)*
- **A REST-created item can silently end up with no default unit of measure at all**, not just the [40-character description cap](11-Inventory-REST-API.md#character-set-and-whitespace-verified) and other quirks below — observed once in seven otherwise-identical [minimum-payload](11-Inventory-REST-API.md#minimum-create-payload) creates (26.1, September 2026): `DefaultSellingUnit`/`DefaultPurchasingUnit` came back `null` and `UnitsOfMeasure` came back empty, where the other six got `EA` auto-assigned. An item in this state hits the `A Default Sales Unit... Must Each Be Specified` block that a [create without a `TABPAGE_2` row](#creating-a-new-item-in-one-item-post) returns, on *any* later `Item`-service write, even though the item already exists. Check `DefaultSellingUnit` on the create response (or a follow-up `GET`) before assuming the item is usable; if it's `null`, set `UnitsOfMeasure` explicitly via a REST `PUT`.
- **A `product_group_id` edit on a location silently rewrites its GL, revenue, and COS accounts** to the target group's defaults, including branch-specific accounts, and `TABPAGE_24.inv_loc_accounts` is disabled, so you cannot send the originals back in the same payload. Snapshot before, restore after — see [Changing a Location's Product Group Re-Syncs Its GL Accounts](#changing-a-locations-product-group-re-syncs-its-gl-accounts).
- **The item header's `default_product_group` cannot be written through any API.** `TABPAGE_1.tp_1_dw_1` rejects both `default_product_group` and `product_group_id`; the service's only `product_group_id` belongs to the location (`TABPAGE_18.inv_loc_detail`). The Inventory REST API ignores the header product group on create and PUT as well ([11 § Known Limitations](11-Inventory-REST-API.md#known-limitations)). The location product group is the one sales, GL and pricing read, and it is writable — see [Changing a Location's Product Group](#changing-a-locations-product-group-re-syncs-its-gl-accounts). Verified on production and play 26.1, May and August 2026 ([#177](https://github.com/mrwuss/p21-api-documentation/issues/177)).

#### Creating a New Item in One `Item` POST

Verified on play 26.1.6004.0 (November 2026): one `POST /api/v2/transaction` to the `Item` service created a new item with its unit, location and supplier rows, read back over OData (`inv_mast`, `item_uom`, `inv_loc`, `inventory_supplier`). Every throwaway item was soft-deleted afterwards.

| Element | Keys | Edits |
|---|---|---|
| `TABPAGE_1.tp_1_dw_1` | `["item_id"]` | `item_id` (uppercase), `item_desc`, `sales_discount_group_id`, `purchase_discount_group_id` |
| `TABPAGE_2.tp_2_dw_2` | `["unit_id"]` | `unit_id` (`EA`), `default_sales_unit`, `sales_pricing_unit`, `default_purchasing_unit`, `purchase_pricing_unit`, all `ON`; **no `unit_size`** |
| `TABPAGE_6.tp_6_dw_6` | `["supplier_id", "division_id"]` | `supplier_id`, `division_id` |
| `TABPAGE_17.invloclist` | `["location_id"]` | `location_id` |
| `TABPAGE_18.inv_loc_detail` | `[]` | `product_group_id` |

The read-back: `inv_mast.base_unit`, `default_selling_unit`, `default_purchasing_unit`, `sales_pricing_unit` and `purchase_pricing_unit` all `EA`; one `item_uom` row (`EA`, size 1); an `inv_loc` row at the location with the product group and the supplier as `primary_supplier_id`; one `inventory_supplier` row. `SUPPLIER_X_LOCATION.supplier_x_location` (`location_id`, `supplier_id`, `division_id`, `primary_supplier` `ON`) can stand in for `TABPAGE_6`, or ride with it; the create passed with either one alone and with both.

What each missing or extra piece returned (each one `Failed: 1`, nothing written):

| Change from the shape above | Message |
|---|---|
| No `TABPAGE_2` row | *A Default Sales Unit, Sales Pricing Unit, Default Purchasing Unit And Purchase Pricing Unit Must Each Be Specified.* |
| `unit_size` on the `TABPAGE_2` row | `Column is disabled: unit_size` (the base unit's size is fixed at 1) |
| No `TABPAGE_18` | *Product Group ID is a required column.* |
| `location_id` on `TABPAGE_18` (as its key) | `Column is disabled: location_id` |
| Discount groups on `TABPAGE_18` instead of the header | *'Sales Group' is a required column.* |
| Neither `TABPAGE_6` nor `SUPPLIER_X_LOCATION` | *'Supplier ID' is a required column.* |

**On 26.1.5950.0 (2026-10-29) the forum's shape failed** at `TABPAGE_2` with `Column is disabled: unit_id`, and the docs used to say a raw create cannot work. On 6004.0 the forum's shape got past `TABPAGE_2` and stopped at the `TABPAGE_18` and discount-group errors above, which the shape in the table fixes. The web-client screen version that locks the Interactive window's units grid ([04 § The locked Units of Measure grid](04-Interactive-API.md#the-locked-units-of-measure-grid-a-web-screen-version)) was still in place on 6004.0, so whether the build or something else changed is not established. Check your own build before you depend on this path.

The first attempt of the day failed with *"A valid customer ID must first be entered."* on `item_id`, an Order Entry message; the same payload sent again got past it. That fits the [session pool contamination](07-Session-Pool-Troubleshooting.md) pattern; if you see it, retry once before you change the payload.

Payload: [`item-create.json`](../examples/payloads/json/item-create.json).

<!-- tabs -->

```python
"""Create a new item with one Item-service POST (units, location, supplier), then read it back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "WIDGET-001"                    # new item ID, UPPERCASE (see the gotcha above)
ITEM_DESC = "Example widget"
UNIT = "EA"                               # the base unit; no unit_size for it
LOCATION_ID = "10"
SUPPLIER_ID = "99001"
DIVISION_ID = "1"                         # the supplier's division
PRODUCT_GROUP_ID = "PG01"
SALES_DISCOUNT_GROUP = "SDG01"
PURCHASE_DISCOUNT_GROUP = "PDG01"
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def element(name: str, typ: str, keys: list[str], edits: list[tuple[str, str]]) -> dict:
    return {"Name": name, "Type": typ, "Keys": keys, "Rows": [{
        "Edits": [{"Name": n, "Value": v} for n, v in edits],
        "RelativeDateEdits": [],
    }]}


def odata(client: httpx.Client, table: str, flt: str, select: str) -> list[dict]:
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}",
                   params={"$filter": flt, "$select": select})
    r.raise_for_status()
    return r.json()["value"]


payload = {
    "Name": "Item",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            element("TABPAGE_1.tp_1_dw_1", "Form", ["item_id"],
                    [("item_id", ITEM_ID), ("item_desc", ITEM_DESC),
                     # Required on the header: "'Sales Group' is a required column."
                     ("sales_discount_group_id", SALES_DISCOUNT_GROUP),
                     ("purchase_discount_group_id", PURCHASE_DISCOUNT_GROUP)]),
            # All four unit flags ON; sending unit_size fails "Column is disabled".
            element("TABPAGE_2.tp_2_dw_2", "List", ["unit_id"],
                    [("unit_id", UNIT), ("default_sales_unit", "ON"),
                     ("sales_pricing_unit", "ON"), ("default_purchasing_unit", "ON"),
                     ("purchase_pricing_unit", "ON")]),
            element("TABPAGE_6.tp_6_dw_6", "List", ["supplier_id", "division_id"],
                    [("supplier_id", SUPPLIER_ID), ("division_id", DIVISION_ID)]),
            element("TABPAGE_17.invloclist", "List", ["location_id"],
                    [("location_id", LOCATION_ID)]),
            # No location_id here: it is disabled ("Column is disabled: location_id").
            element("TABPAGE_18.inv_loc_detail", "Form", [],
                    [("product_group_id", PRODUCT_GROUP_ID)]),
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Create failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    # Read every table the create should have written.
    item = odata(client, "inv_mast", f"item_id eq '{ITEM_ID}'",
                 "inv_mast_uid,item_id,base_unit,default_selling_unit,"
                 "default_purchasing_unit,sales_pricing_unit,purchase_pricing_unit")[0]
    uid = item["inv_mast_uid"]
    print("inv_mast:", item)
    print("item_uom:", odata(client, "item_uom", f"inv_mast_uid eq {uid}",
                             "unit_of_measure,unit_size"))
    print("inv_loc: ", odata(client, "inv_loc", f"inv_mast_uid eq {uid}",
                             "location_id,product_group_id,primary_supplier_id"))
    print("inventory_supplier:", odata(client, "inventory_supplier",
                                       f"inv_mast_uid eq {uid}", "supplier_id,division_id"))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string ItemId = "WIDGET-001";                  // new item ID, UPPERCASE (see the gotcha above)
const string ItemDesc = "Example widget";
const string Unit = "EA";                            // the base unit; no unit_size for it
const string LocationId = "10";
const string SupplierId = "99001";
const string DivisionId = "1";                       // the supplier's division
const string ProductGroupId = "PG01";
const string SalesDiscountGroup = "SDG01";
const string PurchaseDiscountGroup = "PDG01";
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

static object Element(string name, string type, string[] keys, params (string Name, string Value)[] edits) => new
{
    Name = name,
    Type = type,
    Keys = keys,
    Rows = new[]
    {
        new
        {
            Edits = edits.Select(e => new { e.Name, e.Value }).ToArray(),
            RelativeDateEdits = Array.Empty<object>(),
        },
    },
};

var payload = new
{
    Name = "Item",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new[]
            {
                Element("TABPAGE_1.tp_1_dw_1", "Form", new[] { "item_id" },
                    ("item_id", ItemId), ("item_desc", ItemDesc),
                    // Required on the header: "'Sales Group' is a required column."
                    ("sales_discount_group_id", SalesDiscountGroup),
                    ("purchase_discount_group_id", PurchaseDiscountGroup)),
                // All four unit flags ON; sending unit_size fails "Column is disabled".
                Element("TABPAGE_2.tp_2_dw_2", "List", new[] { "unit_id" },
                    ("unit_id", Unit), ("default_sales_unit", "ON"), ("sales_pricing_unit", "ON"),
                    ("default_purchasing_unit", "ON"), ("purchase_pricing_unit", "ON")),
                Element("TABPAGE_6.tp_6_dw_6", "List", new[] { "supplier_id", "division_id" },
                    ("supplier_id", SupplierId), ("division_id", DivisionId)),
                Element("TABPAGE_17.invloclist", "List", new[] { "location_id" },
                    ("location_id", LocationId)),
                // No location_id here: it is disabled ("Column is disabled: location_id").
                Element("TABPAGE_18.inv_loc_detail", "Form", Array.Empty<string>(),
                    ("product_group_id", ProductGroupId)),
            },
        },
    },
};

using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Create failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}

// Read every table the create should have written.
var item = (await ODataAsync(client, "inv_mast", $"item_id eq '{ItemId}'",
    "inv_mast_uid,item_id,base_unit,default_selling_unit,default_purchasing_unit,sales_pricing_unit,purchase_pricing_unit"))[0];
var uid = item.GetProperty("inv_mast_uid").GetRawText();
Console.WriteLine($"inv_mast: {item}");
Console.WriteLine($"item_uom: {string.Join(", ", await ODataAsync(client, "item_uom", $"inv_mast_uid eq {uid}", "unit_of_measure,unit_size"))}");
Console.WriteLine($"inv_loc:  {string.Join(", ", await ODataAsync(client, "inv_loc", $"inv_mast_uid eq {uid}", "location_id,product_group_id,primary_supplier_id"))}");
Console.WriteLine($"inventory_supplier: {string.Join(", ", await ODataAsync(client, "inventory_supplier", $"inv_mast_uid eq {uid}", "supplier_id,division_id"))}");

static async Task<List<JsonElement>> ODataAsync(HttpClient c, string table, string filter, string select)
{
    using var r = await c.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/{table}?$select={select}&$filter=" + Uri.EscapeDataString(filter));
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0, each creating its own throwaway item with the read-back shown above; both items were soft-deleted afterwards.

> **Credit:** Felipe Maurer, P21WWUG Forum104 ([Topic225120](https://forums.p21ww.org/Topic225120.aspx)), confirmed there by Jim Atwood; the `unit_size` explanation by David Sokoloski. Re-verified here on 26.1.6004.0 by @mrwuss, with the header discount groups and the `TABPAGE_18` key added ([#230](https://github.com/mrwuss/p21-api-documentation/issues/230)).

### Item Service — Alternate Codes (`TABPAGE_3`)

An item's alternate codes live in **`alternate_code`**: any number of codes per item, item-level, with no supplier column. Its columns are `alternate_code`, `inv_mast_uid`, `alternate_code_desc`, `default_uom`, `exclude_from_b2b_flag`, `delete_flag`, `source_type_cd` and the audit columns, and its primary key is `(inv_mast_uid, alternate_code)`. On the test tenant every row carried `source_type_cd` `2051` (*P21 Application*), many items held dozens of active codes, and thousands of active codes were shared by more than one item.

A supplier's own part number is a different thing: `inventory_supplier.supplier_part_no`, **one per item, supplier and division** (the table's unique key is `inv_mast_uid`, `supplier_id`, `division_id`). Do not look for supplier part numbers in `alternate_code`, or for an item's other codes in `inventory_supplier`.

**Add or remove a code with one `Item` POST.** `TABPAGE_1.tp_1_dw_1` names the item; `TABPAGE_3.tp_3_dw_3` (a `List`; send `Keys: ["alternate_code"]`, which is also its declared `KeyFields`) carries `alternate_code` and `delete_flag` (`ON`/`OFF`). Payload: [`item-alternate-code.json`](../examples/payloads/json/item-alternate-code.json).

Verified on play 26.1.6004.0 (November 2026) on throwaway items, with `alternate_code` read back over OData after every POST:

| What you send | Result |
|---|---|
| A new code | `Succeeded: 1`; a row with `delete_flag` `N`, `source_type_cd` `2051` |
| The same code again | `Succeeded: 1`; **no duplicate row** |
| A second code | a second row |
| `delete_flag` `ON` | the row stays, with `delete_flag` `Y` (soft delete) |
| The deleted code again, without `delete_flag` | `Succeeded: 1`, and the row **stays deleted** (`Y`) |
| The deleted code with `delete_flag` `OFF` | the row is active again (`N`) |
| A code another item already has | `Succeeded: 1`; both items now carry it. Nothing checks uniqueness across items |
| A code equal to an existing item ID | `Failed: 1`, *"This alternate code has already been set up as an item ID."* |

What a reader trips on:

- **Always send `delete_flag`.** A re-add of a soft-deleted code reports success and changes nothing; only `delete_flag` `OFF` revives it. Read the row back.
- **Check other items yourself** if a code must point at one item. P21 accepted the same code on two items.
- A repeat add is safe: it does not add a second row.

<!-- tabs -->

```python
"""Add or remove an item's alternate code through the Item service, then read the codes back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "WIDGET-001"
ALTERNATE_CODE = "WIDGET-ONE"
REMOVE = False                            # True soft-deletes the code instead
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def alternate_codes(client: httpx.Client) -> list[dict]:
    """The item's alternate codes, deleted ones included, over OData."""
    item = client.get(f"{BASE_URL}/odataservice/odata/table/inv_mast",
                      params={"$filter": f"item_id eq '{ITEM_ID}'", "$select": "inv_mast_uid"})
    item.raise_for_status()
    uid = item.json()["value"][0]["inv_mast_uid"]
    r = client.get(f"{BASE_URL}/odataservice/odata/table/alternate_code",
                   params={"$filter": f"inv_mast_uid eq {uid}",
                           "$select": "alternate_code,delete_flag"})
    r.raise_for_status()
    return r.json()["value"]


payload = {
    "Name": "Item",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {"Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["item_id"],
             "Rows": [{"Edits": [{"Name": "item_id", "Value": ITEM_ID}],
                       "RelativeDateEdits": []}]},
            {"Name": "TABPAGE_3.tp_3_dw_3", "Type": "List", "Keys": ["alternate_code"],
             "Rows": [{"Edits": [
                 {"Name": "alternate_code", "Value": ALTERNATE_CODE},
                 # Always send delete_flag: without OFF, re-adding a code that was
                 # soft-deleted reports success and leaves it deleted.
                 {"Name": "delete_flag", "Value": "ON" if REMOVE else "OFF"},
             ], "RelativeDateEdits": []}]},
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    print("before:", alternate_codes(client))
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Write failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    print("after: ", alternate_codes(client))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string ItemId = "WIDGET-001";
const string AlternateCode = "WIDGET-ONE";
var remove = false;                                  // true soft-deletes the code instead
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

var payload = new
{
    Name = "Item",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                new
                {
                    Name = "TABPAGE_1.tp_1_dw_1", Type = "Form", Keys = new[] { "item_id" },
                    Rows = new[] { new { Edits = new[] { new { Name = "item_id", Value = ItemId } }, RelativeDateEdits = Array.Empty<object>() } },
                },
                new
                {
                    Name = "TABPAGE_3.tp_3_dw_3", Type = "List", Keys = new[] { "alternate_code" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "alternate_code", Value = AlternateCode },
                                // Always send delete_flag: without OFF, re-adding a code that was
                                // soft-deleted reports success and leaves it deleted.
                                new { Name = "delete_flag", Value = remove ? "ON" : "OFF" },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                    },
                },
            },
        },
    },
};

Console.WriteLine($"before: {await AlternateCodesAsync(client)}");
using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Write failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}
Console.WriteLine($"after:  {await AlternateCodesAsync(client)}");

// The item's alternate codes, deleted ones included, over OData.
static async Task<string> AlternateCodesAsync(HttpClient c)
{
    using var i = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/inv_mast?$select=inv_mast_uid&$filter=" +
        Uri.EscapeDataString($"item_id eq '{ItemId}'"));
    i.EnsureSuccessStatusCode();
    using var id = JsonDocument.Parse(await i.Content.ReadAsStringAsync());
    var uid = id.RootElement.GetProperty("value")[0].GetProperty("inv_mast_uid").GetRawText();
    using var r = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/alternate_code?$select=alternate_code,delete_flag&$filter=" +
        Uri.EscapeDataString($"inv_mast_uid eq {uid}"));
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").ToString();
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against one throwaway item: Python added a code, removed it and added it back; C# added a second code and removed it. Every read-back matched the table above, and the item and its codes were soft-deleted afterwards.

*Verified by @mrwuss* ([#263](https://github.com/mrwuss/p21-api-documentation/issues/263)).

### Location Service — Creating a Warehouse

`Location` / `TABPAGE_1.tp_1_dw_1` (business object `location`, datawindow `d_location`) is **Warehouse/Location Maintenance**. Keys are `id` (→ `location.location_id`) + `company_id`; `id` also fans out to a shared-keyspace `address` row (same [`mail_`-prefix convention](02-OData-API.md#common-tables) as everywhere else `address` is joined).

#### Creating a new warehouse — `id` is server-generated, and you cannot request one

A `location_id` is **never** supplied by the caller — every way of trying lands on a different failure mode:

| What you send | Result |
|---|---|
| `Keys: ["id", "company_id"]`, `id` = a specific new number (e.g. `99999`) | **Refused**: `General Exception: Enter a valid ID or leave ID blank. DataElement: tp_1_dw_1, Column: id, Value: 99999` |
| `Keys: ["id", "company_id"]`, `id` = `""` (blank) | **False success** — `Succeeded: 1`, the response even echoes back `id: "0"` — but nothing is created *or* updated. `location_id` **0** is a pre-existing reserved row on every tenant tested; the write silently no-ops against it (confirmed by re-reading both `location` and `address` before and after — neither changed) |
| `Keys: []` (no key fields at all — `id` absent from the payload entirely, not just blank) | **Succeeds**, and P21 assigns a real, unused `location_id` (verified on a test tenant), with `location_type` auto-set to `1330` |

The working create, in full:

```json
{
  "Name": "Location",
  "UseCodeValues": false,
  "IgnoreDisabled": false,
  "Transactions": [
    {
      "Status": "New",
      "DataElements": [
        {
          "Name": "TABPAGE_1.tp_1_dw_1",
          "Type": "Form",
          "Keys": [],
          "Rows": [
            {
              "Edits": [
                {"Name": "location_name",         "Value": "New Warehouse"},
                {"Name": "central_phone_number",  "Value": "5155550100"},
                {"Name": "company_id",            "Value": "ACME"},
                {"Name": "branch_id",             "Value": "10"}
              ]
            }
          ]
        }
      ]
    }
  ]
}
```

`id`, `central_phone_number`, `company_id`, and `branch_id` are the four `Required: true` fields on this element — `location_name` is not required by the definition but is the only human-readable identifier, so treat it as required in practice. `branch_id` must be an existing `branch.branch_id`. The generated `location_id` comes back the same way a [Customer create's generated key](recipes/create-customer.md) does — as an `Edits` entry named `id` inside the `Passed` transaction's own `DataElements[].Rows[].Edits[]`, not a separate event.

#### Updating an existing location — `company_id` is disabled after create

Once a location exists, re-keying on `id` alone (`Keys: ["id"]`, or `Keys: ["id", "company_id"]` with `company_id` simply absent from `Edits`) updates it normally. Including `company_id` **in `Edits`** on an update — even unchanged, even still listed in `Keys` — is refused:

```
General Exception: Column is disabled: company_id
```

`company_id` is accepted only on the initial create; keep it out of every subsequent `Edits` list. `delete_flag` (`ValidValues: ["ON", "OFF"]`, column `location.delete_flag`) soft-deletes a location the same way — omit `company_id` from that request too.

`GET /api/entity/locations` 404s (not one of the [Entity API's four entities](05-Entity-API.md)), and the Interactive Location window's tools are Save/Clear/Close — no `New` — so the `Keys: []` create above is the only verified path to a new warehouse number. Out of scope here: `inv_loc` (item-at-location, see [Item Service — Nested Location Edits](#item-service-nested-location-edits)) and location-append via the [Inventory REST API](11-Inventory-REST-API.md). *(Filed as [#161](https://github.com/mrwuss/p21-api-documentation/issues/161).)*

### BinLocation Service -- Creating Bins

The `BinLocation` service *is* the **Bin Location Maintenance** window: its form element `FORM.form` is business object `bin` (datawindow `d_dw_bin_form`), and every field in the payload is a real field on that screen. Bulk bin creation is a clean Transaction API use case — verified in production at hundreds of bins per run.

> Payload shape only. Full runnable version -- same endpoint and response checks: [Create Order](#create-order). A complete bin-creation walkthrough lives in [recipes/create-bins.md](recipes/create-bins.md).

```json
{
  "Name": "BinLocation",
  "UseCodeValues": false,
  "IgnoreDisabled": true,
  "Transactions": [
    {
      "Status": "New",
      "DataElements": [
        { "Name": "FORM.form", "Type": "Form",
          "Keys": ["company_id", "location_id", "bin_id"],
          "Rows": [ { "Edits": [
            {"Name": "company_id",      "Value": "ACME"},
            {"Name": "location_id",     "Value": "10"},
            {"Name": "bin_id",          "Value": "A01-02-03"},
            {"Name": "bin_type",        "Value": "SHELF"},
            {"Name": "putaway_zone_id", "Value": "ZONE-A"},
            {"Name": "pick_zone_id",    "Value": "ZONE-A"},
            {"Name": "bin_length", "Value": "10"}, {"Name": "bin_width", "Value": "10"}, {"Name": "bin_height", "Value": "11"},
            {"Name": "warehouse_sequence", "Value": "1"}, {"Name": "putaway_zone_sequence", "Value": "1"}, {"Name": "pick_zone_sequence", "Value": "1"},
            {"Name": "max_unique_items", "Value": "0"},
            {"Name": "pick_locked_flag", "Value": "OFF"}, {"Name": "put_locked_flag", "Value": "OFF"},
            {"Name": "full_flag", "Value": "OFF"}, {"Name": "frozen_flag", "Value": "OFF"},
            {"Name": "consolidation_bin_flag", "Value": "OFF"}, {"Name": "stage_bin_flag", "Value": "OFF"}, {"Name": "door_bin_flag", "Value": "OFF"}
          ] } ] }
      ]
    }
  ]
}
```

`Status: "New"` with the three-field key makes this a create when the `(company_id, location_id, bin_id)` combination doesn't exist yet.

#### BinLocation Gotchas

- **`IgnoreDisabled: true` is mandatory — and it must be at the payload top level.** `frozen_flag` and other system columns are disabled on the bin form; without the flag every transaction fails with `General Exception: Column is disabled: frozen_flag`. Placed inside a Transaction object instead of the top level, the flag is silently ignored and you get the same failure (see [IgnoreDisabled](#ignoredisabled)).
- **Pass codes, not uids.** `bin_type` and the zone fields take the **code** (`SHELF`, `ZONE-A`), not the internal uid. The zone code is the same across stocking locations; only the internal uid differs, and P21 resolves it from code + location.
- **Flags are `ON`/`OFF` on the form but stored `Y`/`N` in `dbo.bin`.** When cloning field values from an existing bin, convert (`Y`→`ON`, `N`→`OFF`).
- **Don't send `master_bin_flag`** — P21 auto-sets it.
- **Clone the constants from a "twin," don't invent them.** Query an existing bin of the same `bin_type` and copy the type, both zone codes, dimensions, sequences, `max_unique_items`, and flags — that guarantees new bins match what the warehouse already uses. Zone codes come from joining `bin.putaway_zone_uid` / `bin.pick_zone_uid` → `bin_zone.bin_zone_uid` → `bin_zone.bin_zone_id`.
- **HTTP 200 ≠ success.** Check `Results.Transactions[].Status == "Passed"` (or `Summary`) — in a bulk POST each transaction passes/fails independently.
- **Bulk is fine and fast** (tens of transactions per POST). Re-running is safe if you skip `(bin_id, location_id)` pairs that already exist.
- **Read-back:** the raw `bin` table isn't always exposed via OData — verify through the `p21_view_bin` view instead, and compare field-for-field against the twin after the first run.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — pattern verified in production (July 2026), including the `IgnoreDisabled` placement failure mode.

#### Locking, Unlocking, and Deleting Bins

Same service, same element, same three-field key — the keyed `Status: "New"` upsert edits the existing bin.

| Operation | Edits | `IgnoreDisabled` |
|---|---|---|
| Lock | `pick_locked_flag` and/or `put_locked_flag` = `ON` | **Not needed** — both flags are enabled columns. Creation only needs it because it sends system columns such as `frozen_flag` |
| Unlock | the same flags = `OFF` | Not needed |
| Delete | `delete_flag` = `ON` | Not needed on 26.1.5950.0 — the delete and its restore both landed without it. The production run credited below sent it at the payload top level; if your build answers `Column is disabled: delete_flag`, add it there and read back |
| Restore | `delete_flag` = `OFF` | Not needed |

```json
{ "Name": "BinLocation", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "FORM.form", "Type": "Form",
      "Keys": ["company_id", "location_id", "bin_id"],
      "Rows": [{ "Edits": [
        {"Name": "company_id",       "Value": "ACME"},
        {"Name": "location_id",      "Value": "10"},
        {"Name": "bin_id",           "Value": "A01-02-03"},
        {"Name": "pick_locked_flag", "Value": "ON"},
        {"Name": "put_locked_flag",  "Value": "ON"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

- **Verify a delete by reading it back.** A skipped delete reports no error. Read `delete_flag` after the run and treat any bin still at `N` as a failure. No SQL is needed: the raw `bin` table is [unreachable over OData](02-OData-API.md#one-object-name-is-unreachable-regardless-of-surface-bin), but the **`p21_view_bin` view** (`/odataservice/odata/view/p21_view_bin`) carries `delete_flag`, `pick_locked_flag` and `put_locked_flag` as `Y`/`N`. The delete is a soft delete: flipping `delete_flag` back to `OFF` restores the bin.
- **Only lock or delete a bin that is not in use**: no `inv_bin` row with `quantity > 0`, and no `inv_loc.primary_bin` pointing at it. Locking or deleting a bin in active use strands stock and putaways. Clear primary-bin claims first ([set-primary-bin-supplier](recipes/set-primary-bin-supplier.md)).
- Many Transactions per POST is fine, as with creation. Take a backup of the current flag values before a bulk run.

**Runnable:** [`bin_lock_delete.py`](../examples/python/recipes/bin_lock_delete.py) · [`BinLockDelete.cs`](../examples/csharp/Recipes/BinLockDelete.cs) (Recipes menu 20) · payloads [`bin-lock.json`](../examples/payloads/json/bin-lock.json), [`bin-delete.json`](../examples/payloads/json/bin-delete.json). Modes `lock`, `unlock`, `delete`, `restore`; the scripts print the current flags first, refuse to lock or delete a bin that holds stock or is a primary bin, and read every bin back through `p21_view_bin`.

> **Verified here:** Python and C# examples run on play 26.1.5950.0, 2026-10-10 — lock, unlock, delete and restore on throwaway bins, each confirmed by the `p21_view_bin` read-back, none with `IgnoreDisabled`.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — lock and delete verified on play and production, July 2026 (thousands of bins, zero silent skips after SQL verification). The examples above re-ran lock, unlock, delete and restore on single throwaway bins; the bulk run, the production result and the silent-skip count rest on that report.

### PutawayZone / PickZone Services — Creating Bin Zones

A freshly created P21 location has **no bin zones**, and `BinLocation` (above) requires `putaway_zone_id`/`pick_zone_id` codes that resolve within the location — so on a new location the bin recipe fails until zones exist. The `PutawayZone` and `PickZone` services create them (verified in production, August 2026).

Both are single-form services — business object `bin_zone`, element `FORM.form`, keys `location_id` + `bin_zone_id`:

```json
{
  "Name": "PutawayZone",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      { "Name": "FORM.form", "Type": "Form",
        "Keys": ["location_id", "bin_zone_id"],
        "Rows": [ { "Edits": [
          {"Name": "company_id",  "Value": "ACME"},
          {"Name": "location_id", "Value": "10"},
          {"Name": "bin_zone_id", "Value": "ZONE-A"},
          {"Name": "zone_desc",   "Value": "Zone A"}
        ] } ] }
    ]
  }]
}
```

- **The zone type is set by which service you call** — `PutawayZone` writes `zone_type_cd` 1406, `PickZone` writes 1407. The same `bin_zone_id` code can exist as both types.
- **Fresh-location sequence that works end-to-end:** `PutawayZone` create → `PickZone` create → `BinLocation` create (per the recipe above, `IgnoreDisabled: true` at top level, codes not uids). Verified: zones and bin land with correct `zone_type_cd` and uid wiring in `bin_zone`/`bin`.
- For setting an item's **primary bin**, the Inventory REST API is the lighter path — `Locations.list[].PrimaryBin` is writable via GET → modify → PUT; see [11 § Location-Append & Update Gotchas](11-Inventory-REST-API.md#location-append-update-gotchas-verified-at-scale).

*(From [issue #112](https://github.com/mrwuss/p21-api-documentation/issues/112), verified in production 2026-08-14.)*

### Shipping Service -- Carrier Tracking Number

**`Shipping` is the only service that writes `oe_pick_ticket.tracking_no`.** A scan of all **299** services returned by `GET /api/v2/services` (240 returned a definition; the rest answer with the unavailable-window HTTP 500) found the column in exactly one writable place. *Verified on a P21 26.1 tenant, 2026-08-11.*

#### The element

| Property | Value |
|----------|-------|
| DataElement | `TABPAGE_1.tp_1_dw_1` |
| BusinessObjectName | `oe_pick_ticket` |
| DatawindowName | `d_ship` |
| KeyFields | `['pick_ticket_no']` |

| Field | DataType | Label | Notes |
|-------|----------|-------|-------|
| `tracking_no` | Char | Carrier Tracking Number | Writes `oe_pick_ticket.tracking_no` |
| `carrier_id` | Decimal | Carrier | Carries `ValidValues` — with `UseCodeValues: false` you send the carrier's **display name**, not the id |
| `create_invoice` | Char | Confirm Shipment | `ValidValues`: `ON` / `OFF` |
| `delete_flag` | Char | Delete | `ValidValues`: `ON` / `OFF` — see [Deleting a Pick Ticket](#shipping-service-deleting-a-pick-ticket) |

#### The limitation: invoiced pick tickets refuse the write

Once the pick ticket has been **invoiced**, the write is refused:

```text
Summary: {"Failed": 1, "Succeeded": 0}
General Exception: This pick ticket has already been invoiced.
```

The error is attributed to `DataElement: tp_1_dw_1, Column: pick_ticket_no` — **not** to `tracking_no`. That attribution is the tell: the gate fires at **record selection**, before any field-level validation, so **there is no edit you can drop from the payload to get past it.** Sending `tracking_no` alone fails exactly the same way. It is not a screen version either: the only web-client screen version on the Shipping window that names `tracking_no` changes its color, not its enabled state (checked with the [screen-version query](04-Interactive-API.md#check-for-a-web-screen-version-on-the-grid), filtered on `m.object_name`).

#### Other services expose a tracking column, but none writes this one

Each of these writes a *different* column — none of them reaches `oe_pick_ticket.tracking_no`:

- **`Shipping`** — `tracking_no` on `TP_SCANPACK.scan_pack_container_hdr`, which is the scan-pack container's own number (`scan_pack_container_hdr.tracking_no`), not the pick ticket's.
- **`Order`, `FrontCounter`, `RMA`, `ServiceOrder`, `ServiceOrderRMA`, `ConsignmentReplenishmentOrder`** — `c_tracking_no` on `TP_SHIPMENTS.tp_shipments` and `TABPAGE_LINESHIPMENT.tabpage_lineshipment`. **Computed and disabled** — a display of the pick ticket's value, not a write path.
- **`DirectShipConfirmation`** — `tracking_no` on `TABPAGE_1.tp_1_dw_po`, also backed by the computed `c_tracking_no`.
- **`Transfer`, `TransferShipping`** — `carrier_tracking_no` on `ITEM_SHIPMENTS.item_shipments`, `SHIPMENTS.shipments` and `TABPAGE_1.tp_1_dw_1`, writing `transfer_shipment_hdr.carrier_tracking_no` — the *transfer's* tracking number.
- **`ProcessPOShipping`** — `tracking_number` on `FORM.form`, writing `process_po_shipment_hdr.tracking_number`.

#### The Order shipment grids are not a post-invoice back door

They look like one — both are keyed grids on the `Order` service that survive invoicing:

- `TABPAGE_LINESHIPMENT.tabpage_lineshipment` — List, `d_oe_line_pick_tickets`, KeyFields `['invoice_no']`
- `TP_SHIPMENTS.tp_shipments` — List, `d_dw_pick_ticket_oe`, KeyFields `[]`

Editing `c_tracking_no` on either returns `General Exception: Column is disabled: c_tracking_no`. It is a **computed display column**, not storage. Keying on `invoice_no` does not help.

#### Workarounds

1. **Set `tracking_no` in the same transaction that sets `create_invoice`** ("Confirm Shipment"). This is the normal path and it works — but only when the tracking number already exists at confirm time. The example below does exactly this.
2. **A user-defined field on `oe_pick_ticket_ud`,** writable through the [UDT Service API](13-UDT-Service-API.md). **Caveat:** it does **not** populate the native `oe_pick_ticket.tracking_no`, so customer portals, EDI, and third-party shipping integrations that read the native column will not see it.

#### Open question: `company.edit_tracking_number_flag`

`company.edit_tracking_number_flag` (`varchar(1)`) is P21's own switch for tracking-number editing. **Treat this as unproven, not as a finding.** On the system under test it was `'N'`; flipping it to `'Y'` and retrying produced identical errors. That is **not** a disproof — the SOA middleware pools PowerBuilder sessions and reads company settings at session creation, so the change plausibly requires a middleware restart, which the test environment could not perform. If you can restart middleware, this is the first thing to re-test.

#### Example: set the tracking number while confirming a shipment

<!-- tabs -->
```python
"""Set carrier + tracking number on a pick ticket while confirming its shipment."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
PICK_TICKET_NO = "123456"                 # must NOT be invoiced yet
CARRIER = "ACME FREIGHT"                  # carrier DISPLAY name (UseCodeValues: false)
TRACKING_NO = "TRACK-0000000000001"       # the carrier's tracking number
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def walk(node):
    """Yield every {"Name": ..., "Value": ...} pair anywhere in a response."""
    if isinstance(node, dict):
        if "Name" in node and "Value" in node:
            yield node["Name"], node["Value"]
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Status "New" with a populated Keys array updates the keyed pick ticket.
    payload = {
        "Name": "Shipping",
        "UseCodeValues": False,
        "Transactions": [{
            "Status": "New",
            "DataElements": [{
                "Name": "TABPAGE_1.tp_1_dw_1",
                "Type": "Form",
                "Keys": ["pick_ticket_no"],
                "Rows": [{
                    "Edits": [
                        {"Name": "pick_ticket_no", "Value": PICK_TICKET_NO},
                        {"Name": "carrier_id", "Value": CARRIER},
                        {"Name": "tracking_no", "Value": TRACKING_NO},
                        {"Name": "create_invoice", "Value": "ON"},   # Confirm Shipment
                    ],
                    "RelativeDateEdits": [],
                }],
            }],
        }],
    }

    response = client.post(f"{ui_server}/api/v2/transaction", headers=headers, json=payload)
    response.raise_for_status()          # HTTP 200 does NOT mean the write succeeded
    result = response.json()
    print("Summary:", result.get("Summary"))
    for message in result.get("Messages") or []:
        print("  Message:", message)

    # ---- read-back: the only proof the value landed -------------------------
    read_back = client.post(
        f"{ui_server}/api/v2/transaction/get",
        headers=headers,
        json={
            "ServiceName": "Shipping",
            "TransactionStates": [{
                "DataElementName": "TABPAGE_1.tp_1_dw_1",
                "Keys": [{"Name": "pick_ticket_no", "Value": PICK_TICKET_NO}],
            }],
        },
    )
    read_back.raise_for_status()

    wanted = {"pick_ticket_no", "carrier_id", "tracking_no", "invoice_no"}
    for name, value in walk(read_back.json()):
        if name in wanted:
            print(f"  {name} = {value}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string PickTicketNo = "123456";                  // must NOT be invoiced yet
const string Carrier = "ACME FREIGHT";                 // carrier DISPLAY name
const string TrackingNo = "TRACK-0000000000001";       // the carrier's tracking number
// ---------------------------------------------------------------------------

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

// Status "New" with a populated Keys array updates the keyed pick ticket.
var payload = new
{
    Name = "Shipping",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new[]
            {
                new
                {
                    Name = "TABPAGE_1.tp_1_dw_1",
                    Type = "Form",
                    Keys = new[] { "pick_ticket_no" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "pick_ticket_no", Value = PickTicketNo },
                                new { Name = "carrier_id", Value = Carrier },
                                new { Name = "tracking_no", Value = TrackingNo },
                                new { Name = "create_invoice", Value = "ON" },   // Confirm Shipment
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        }
                    }
                }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();     // HTTP 200 does NOT mean the write succeeded

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
Console.WriteLine($"Summary: {result.RootElement.GetProperty("Summary")}");
if (result.RootElement.TryGetProperty("Messages", out var messages))
{
    foreach (var message in messages.EnumerateArray())
        Console.WriteLine($"  Message: {message}");
}

// ---- read-back: the only proof the value landed ---------------------------
var getPayload = new
{
    ServiceName = "Shipping",
    TransactionStates = new[]
    {
        new
        {
            DataElementName = "TABPAGE_1.tp_1_dw_1",
            Keys = new[] { new { Name = "pick_ticket_no", Value = PickTicketNo } },
        }
    }
};

var readBackResponse = await client.PostAsync(
    $"{uiServer}/api/v2/transaction/get",
    new StringContent(JsonSerializer.Serialize(getPayload), Encoding.UTF8, "application/json"));
readBackResponse.EnsureSuccessStatusCode();

using var readBack = JsonDocument.Parse(await readBackResponse.Content.ReadAsStringAsync());
var wanted = new HashSet<string> { "pick_ticket_no", "carrier_id", "tracking_no", "invoice_no" };
foreach (var (name, value) in Walk(readBack.RootElement))
{
    if (wanted.Contains(name))
        Console.WriteLine($"  {name} = {value}");
}

// --- helpers ---------------------------------------------------------------

// Yield every {"Name": ..., "Value": ...} pair anywhere in a response.
static IEnumerable<(string Name, string Value)> Walk(JsonElement node)
{
    if (node.ValueKind == JsonValueKind.Object)
    {
        if (node.TryGetProperty("Name", out var name) && node.TryGetProperty("Value", out var value))
            yield return (name.ToString(), value.ToString());
        foreach (var property in node.EnumerateObject())
            foreach (var pair in Walk(property.Value))
                yield return pair;
    }
    else if (node.ValueKind == JsonValueKind.Array)
    {
        foreach (var item in node.EnumerateArray())
            foreach (var pair in Walk(item))
                yield return pair;
    }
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

### Shipping Service — Deleting a Pick Ticket

The same `Shipping` header element carries the window's **Delete** checkbox: `delete_flag` (`oe_pick_ticket.delete_flag`, `ValidValues` `ON`/`OFF`), beside `create_invoice` (Confirm Shipment). Send `delete_flag = ON` with `create_invoice = OFF`:

```json
{
  "Name": "Shipping",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [{
      "Name": "TABPAGE_1.tp_1_dw_1",
      "Type": "Form",
      "Keys": ["pick_ticket_no"],
      "Rows": [{ "Edits": [
        {"Name": "pick_ticket_no", "Value": "123456"},
        {"Name": "create_invoice", "Value": "OFF"},
        {"Name": "delete_flag", "Value": "ON"}
      ] }]
    }]
  }]
}
```

This works only on a ticket the Shipping window can still retrieve. It cannot reach an **orphaned** pick ticket: one that was printed but never invoiced, left behind on an order that is now complete.

| Orphaned ticket | Response |
|---|---|
| Order completed; the line closed (partially invoiced, the rest canceled) | `Record specified was not found. Try again.` on `tp_1_dw_1.pick_ticket_no` |
| Order completed; the line fully invoiced | Same |
| Order completed; the ticket lists assembly components whose parent order line was deleted | `Parent line cannot be found for item ITEM-001; parent item <line_no> may not exist at location %s.` (the unformatted `%s` is in P21's own message) |

Each returns `Summary.Failed = 1` and changes nothing: no delete, no invoice. Both refusals fire before any edit is applied, so no change to the payload gets past them:

- `Record specified was not found` is raised at **record selection**, the same gate as the [invoiced-ticket refusal](#the-limitation-invoiced-pick-tickets-refuse-the-write) above. The window retrieves only tickets it still considers shippable, and a ticket on a completed order is outside that set.
- The parent-line error comes from assembly and kit validation when the ticket loads.

The P21 client uses the same window logic, so it cannot delete these tickets either. The remaining route is a soft delete in SQL on the `oe_pick_ticket` header row (`delete_flag = 'Y'`). A direct SQL write is unsupported by Epicor, bypasses P21's business logic, and leaves no application-level audit record — try it on a non-production tenant first. Guard it to tickets with `invoice_no IS NULL` whose order has `oe_hdr.completed = 'Y'`, and keep a before-image so you can roll it back. On tickets for completed orders, this had no allocation, inventory, or invoice effect.

> **Credit:** *@mrwuss* — verified on play 26.1, September 2026, with a SQL read-back after each call; production held tickets in the same states ([#165](https://github.com/mrwuss/p21-api-documentation/issues/165)).

---

### PurchaseOrder Service — Creating a PO

The buy-side counterpart to `Order`, and just as clean: one stateless POST, no session. Verified on a 26.1 tenant (August 2026) — PO **500101**, confirmed in `po_hdr`/`po_line`.

```json
{
  "Name": "PurchaseOrder", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
      "Rows": [{ "Edits": [
        {"Name": "location_id",    "Value": "40"},
        {"Name": "vendor_id",      "Value": "99001"},
        {"Name": "buyer_id",       "Value": "829"},
        {"Name": "order_date",     "Value": "08/20/2026"},
        {"Name": "required_date",  "Value": "08/25/2026"},
        {"Name": "external_po_no", "Value": "TAG-ME"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": ["item_id"],
      "Rows": [{ "Edits": [
        {"Name": "item_id",            "Value": "WIDGET-001"},
        {"Name": "unit_quantity",      "Value": "2"},
        {"Name": "unit_of_measure",    "Value": "EA"},
        {"Name": "pricing_unit",       "Value": "EA"},
        {"Name": "unit_price_display", "Value": "6.55"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

Field mappings, each confirmed by read-back:

| You send | Lands in | Note |
|---|---|---|
| `unit_price_display` | `po_line.unit_price` | **Not `unit_price`.** The field is labelled "PO Price" |
| `buyer_id` | `po_hdr.requested_by` | An employee/user **number** (`829`), not a login name |
| *(omitted)* `division_id` | defaults — mirrored `supplier_id` | Marked `Required: true`; see [What `Required` actually means](#what-required-actually-means) |
| *(omitted)* `company_id` | defaults | Also marked required; also omitted |
| `external_po_no` | `po_hdr.external_po_no` | Useful for tagging test POs. **A value already on another PO is saved as NULL** ([why](#purchaseorder-service-a-duplicate-external_po_no)) |

- **`required_date` genuinely is required** — order date plus a few days.
- The PO landed **`approved='Y'`** immediately (config-dependent), so it is receivable straight away.
- **`po_type` is not settable here** — ours defaulted to `'B'`. Direct-ship (`'D'`) POs cannot be built by this service at all; they come from the Order-window wizard.
- **A deleted supplier is refused on the header.** A `vendor_id` whose supplier has `supplier.delete_flag` `Y` returns `Failed: 1` with *"Supplier information was not successfully retrieved. Either the supplier ID is not valid or the supplier ID is not valid for the specified vendor ID."* (`Column: vendor_id`), with or without `supplier_id`. On that tenant every deleted supplier's `vendor_supplier` link was deleted too, which is what the message describes. Verified on a test tenant, 26.1.6004.0 (November 2026) ([#307](https://github.com/mrwuss/p21-api-documentation/issues/307)). A refusal worded *"The selected Supplier [id] has been disabled"* is not P21's: it comes from a site's own DynaChange business rule, and its text arrives in `Messages` the same way.

### PurchaseOrder Service — Editing a Completed PO

A header edit on a completed PO (`po_hdr.complete = 'Y'`) fails with `Failed: 1` and *"Save is not enabled."*: the window's Save is greyed out, as it is in the client. The client's workaround works through the API too. Add one blank row to the lines grid in the same transaction, and the header edit saves; the blank row is thrown away.

```json
{
  "Name": "PurchaseOrder",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {"Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["po_no"],
       "Rows": [{"Edits": [{"Name": "po_no", "Value": "500100"}]}]},
      {"Name": "TABPAGE_3.tp_3_dw_3", "Type": "Form", "Keys": [],
       "Rows": [{"Edits": [{"Name": "po_desc", "Value": "Revised description"}]}]},
      {"Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": [],
       "Rows": [{"Edits": [{"Name": "line_no", "Value": ""}, {"Name": "item_id", "Value": ""}]}]}
    ]
  }]
}
```

| Payload | Result |
|---|---|
| `po_no` + `po_desc` only | `Failed: 1`, *"Save is not enabled."*, nothing written |
| The same + the blank `TABPAGE_17.tp_17_dw_17` row | `Succeeded: 1`; `po_hdr.po_desc` updated, `po_line` count unchanged |

*(Verified on play 26.1.5950.0, 2026-10-29, on a completed test PO. Community lead: John Kennedy and Spencer Smith, P21WWUG forum.)*

### PurchaseOrder Service — A Duplicate `external_po_no`

`po_hdr.external_po_no` holds 40 characters ([Field Length Limits](06-Error-Handling.md#field-length-limits-a-write-that-fails-on-size)), and P21 checks it for duplicates. When the value is already on another PO, the PurchaseOrder window asks:

```text
w_message: This is a duplicate external PO number.  Do you wish to continue?
```

**The Transaction API cannot answer that prompt, and it reports success either way.** Verified on play 26.1.6004.0 (November 2026) on throwaway POs, `po_hdr.external_po_no` read back over OData after every call:

| Call | Response | `external_po_no` after |
|---|---|---|
| `PurchaseOrder` create with a value already on another PO | `Succeeded: 1` | **NULL**; the PO is created without it |
| `PurchaseOrder` update (keyed `po_no`) from a unique value to a duplicate | `Succeeded: 1` | **NULL**; the old value is gone too |
| Interactive window, `PUT /v2/change` with a duplicate | `Status: 3`, the `w_message` above | (prompt open) |
| … answer **Yes** (`cb_1`), save | `Status: 1` | the duplicate value |
| … answer **No** (`cb_2`), save | `cb_2` returns `Status: 2`; the save `Status: 1` | **`''`** (empty); the PO's previous value is not restored |
| Interactive window, a unique value, save | no prompt; `Status: 1` | the new value |

What a reader trips on:

- **A Transaction API write of a duplicate erases the field.** On an update it also wipes the value that was there. Check for the value on other POs first (`po_hdr?$filter=external_po_no eq '...'`), or write through the window and read back.
- **To keep a duplicate on purpose, use the window and answer Yes.** Identify the prompt by its text before you answer: the text of a `w_message` is not in `GET /v2/data`; it is in the HTTP 400 that any call blocked by the open prompt returns ([why](04-Interactive-API.md#worked-example-w_message-save-changes-before-closing)). The programs below answer only this prompt and stop on any other.
- **Answering No blanks the field.** The value the PO held before the change is not put back.

<!-- tabs -->

```python
"""Set a PO's external_po_no through the PurchaseOrder window, answering only the duplicate prompt."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = "500100"
EXTERNAL_PO_NO = "ACME-REF-001"           # 40 characters at most
ALLOW_DUPLICATE = True                    # answer the duplicate prompt Yes (True) or No (False)
# ---------------------------------------------------------------------------

TAB, DW = "TABPAGE_1", "tp_1_dw_1"
DUPLICATE_PROMPT = "This is a duplicate external PO number"


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def change(client: httpx.Client, base: str, window_id: str, field: str, value: str) -> httpx.Response:
    return client.put(f"{base}/v2/change", json={
        "WindowId": window_id,
        "List": [{"TabName": TAB, "DatawindowName": DW, "FieldName": field, "Value": value}],
    })


def popup_id(result: dict) -> str | None:
    """The response window a call opened (Status 3, windowopened event)."""
    for event in result.get("Events") or []:
        if event.get("Name") == "windowopened":
            for item in event.get("Data") or []:
                if item.get("Key") == "windowid":
                    return item.get("Value")
    return None


def read_external(client: httpx.Client) -> list[dict]:
    r = client.get(f"{BASE_URL}/odataservice/odata/table/po_hdr",
                   params={"$filter": f"po_no eq {PO_NO}", "$select": "po_no,external_po_no"})
    r.raise_for_status()
    return r.json()["value"]


if len(EXTERNAL_PO_NO) > 40:
    raise SystemExit("external_po_no holds 40 characters; P21 refuses a longer value")

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    base = f"{ui_server}/api/ui/interactive"
    print("before:", read_external(client))
    client.post(f"{base}/sessions/", json={"ResponseWindowHandlingEnabled": True}).raise_for_status()
    try:
        window = client.post(f"{base}/v2/window", json={"ServiceName": "PurchaseOrder"}).json()["WindowId"]
        try:
            loaded = change(client, base, window, "po_no", PO_NO).json()
            if loaded.get("Status") != 1:
                raise RuntimeError(f"PO did not load: {loaded.get('Messages')}")
            result = change(client, base, window, "external_po_no", EXTERNAL_PO_NO).json()
            popup = popup_id(result) if result.get("Status") == 3 else None
            if popup:
                # A w_message's text is not in GET /v2/data; it is in the 400 that
                # any call blocked by the open prompt returns.
                blocked = change(client, base, window, "external_po_no", EXTERNAL_PO_NO)
                text = blocked.json().get("ErrorMessage", "") if blocked.status_code >= 400 else ""
                if DUPLICATE_PROMPT not in text:
                    raise RuntimeError(f"Unexpected prompt, not answered: {text[:300]}")
                button = "cb_1" if ALLOW_DUPLICATE else "cb_2"   # Yes / No
                answered = client.post(f"{base}/v2/tools", json={"WindowId": popup, "ToolName": button}).json()
                print(f"duplicate prompt answered {button}: Status {answered.get('Status')}")
            saved = client.put(f"{base}/v2/data", json=window).json()
            if saved.get("Status") != 1:
                raise RuntimeError(f"Save failed: {saved.get('Messages')}")
        finally:
            client.delete(f"{base}/v2/window", params={"id": window})
    finally:
        client.delete(f"{base}/sessions/")
    # Answering No saves the PO with external_po_no blank: read it back.
    print("after: ", read_external(client))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string PoNo = "500100";
const string ExternalPoNo = "ACME-REF-001";          // 40 characters at most
var allowDuplicate = true;                           // answer the duplicate prompt Yes (true) or No (false)
// ---------------------------------------------------------------------------

const string Tab = "TABPAGE_1";
const string Dw = "tp_1_dw_1";
const string DuplicatePrompt = "This is a duplicate external PO number";
if (ExternalPoNo.Length > 40)
{
    throw new InvalidOperationException("external_po_no holds 40 characters; P21 refuses a longer value");
}

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);
var api = $"{uiServer}/api/ui/interactive";

Console.WriteLine($"before: {await ReadExternalAsync(client)}");
(await SendAsync(HttpMethod.Post, $"{api}/sessions/", new { ResponseWindowHandlingEnabled = true })).Dispose();
try
{
    string window;
    using (var opened = await SendAsync(HttpMethod.Post, $"{api}/v2/window", new { ServiceName = "PurchaseOrder" }))
    {
        window = opened.RootElement.GetProperty("WindowId").GetString()!;
    }
    try
    {
        using (var loaded = await ChangeAsync(window, "po_no", PoNo))
        {
            if (loaded.RootElement.GetProperty("Status").GetInt32() != 1)
            {
                throw new InvalidOperationException($"PO did not load: {loaded.RootElement.GetProperty("Messages")}");
            }
        }
        using var result = await ChangeAsync(window, "external_po_no", ExternalPoNo);
        var popup = result.RootElement.GetProperty("Status").GetInt32() == 3 ? PopupId(result.RootElement) : null;
        if (popup is not null)
        {
            // A w_message's text is not in GET /v2/data; it is in the 400 that
            // any call blocked by the open prompt returns.
            using var blocked = await ChangeAsync(window, "external_po_no", ExternalPoNo);
            var text = blocked.RootElement.TryGetProperty("ErrorMessage", out var e) ? e.GetString() ?? "" : "";
            if (!text.Contains(DuplicatePrompt, StringComparison.Ordinal))
            {
                throw new InvalidOperationException($"Unexpected prompt, not answered: {text[..Math.Min(300, text.Length)]}");
            }
            var button = allowDuplicate ? "cb_1" : "cb_2";   // Yes / No
            using var answered = await SendAsync(HttpMethod.Post, $"{api}/v2/tools", new { WindowId = popup, ToolName = button });
            Console.WriteLine($"duplicate prompt answered {button}: Status {answered.RootElement.GetProperty("Status")}");
        }
        using var saved = await SendAsync(HttpMethod.Put, $"{api}/v2/data", window);
        if (saved.RootElement.GetProperty("Status").GetInt32() != 1)
        {
            throw new InvalidOperationException($"Save failed: {saved.RootElement.GetProperty("Messages")}");
        }
    }
    finally
    {
        await client.DeleteAsync($"{api}/v2/window?id={window}");
    }
}
finally
{
    await client.DeleteAsync($"{api}/sessions/");
}
// Answering No saves the PO with external_po_no blank: read it back.
Console.WriteLine($"after:  {await ReadExternalAsync(client)}");

Task<JsonDocument> ChangeAsync(string windowId, string field, string value) =>
    SendAsync(HttpMethod.Put, $"{api}/v2/change", new
    {
        WindowId = windowId,
        List = new[] { new { TabName = Tab, DatawindowName = Dw, FieldName = field, Value = value } },
    });

// Returns the body as JSON whatever the status: a blocked call's 400 carries the prompt text.
async Task<JsonDocument> SendAsync(HttpMethod method, string url, object body)
{
    using var q = new HttpRequestMessage(method, url)
    {
        Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"),
    };
    using var r = await client.SendAsync(q);
    var text = await r.Content.ReadAsStringAsync();
    return JsonDocument.Parse(string.IsNullOrEmpty(text) ? "{}" : text);
}

// The response window a call opened (Status 3, windowopened event).
static string? PopupId(JsonElement result)
{
    if (!result.TryGetProperty("Events", out var events) || events.ValueKind != JsonValueKind.Array)
    {
        return null;
    }
    foreach (var ev in events.EnumerateArray())
    {
        if (ev.GetProperty("Name").GetString() != "windowopened" || !ev.TryGetProperty("Data", out var data))
        {
            continue;
        }
        foreach (var item in data.EnumerateArray())
        {
            if (item.GetProperty("Key").GetString() == "windowid")
            {
                return item.GetProperty("Value").GetString();
            }
        }
    }
    return null;
}

static async Task<string> ReadExternalAsync(HttpClient c)
{
    using var r = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/po_hdr?$select=po_no,external_po_no&$filter=" +
        Uri.EscapeDataString($"po_no eq {PoNo}"));
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").ToString();
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against a throwaway PO, with a second throwaway PO holding the duplicate value: Python answered No (value `''`) and then Yes (the duplicate); C# set a unique value with no prompt, then the duplicate with Yes. Both POs were deleted afterwards (`delete_flag` `Y`).

*Verified by @mrwuss* ([#267](https://github.com/mrwuss/p21-api-documentation/issues/267)).

### PurchaseOrder Service — Acknowledging a Line and Its Ship Date

A supplier's acknowledgement lives on the PO **line**: `po_line.acknowledged` and `po_line.acknowledged_date` (*Acknowledged*, *Acknowledged Date*) and the supplier's ship date, `po_line.supplier_ship_date` (*Ack Ship Date*). The PO header has no acknowledgement field in the service ([why `po_hdr.ack_date` is not it](02-OData-API.md#a-po-has-no-freight-amount-and-po_hdrack_date-is-not-used)). All three are on the line detail form, `TABPAGE_18.extended_info`, and one POST writes them: select the line through `TABPAGE_17.tp_17_dw_17` keyed on `line_no`, then edit the form.

```json
{
  "Name": "PurchaseOrder",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {"Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["po_no"],
       "Rows": [{"Edits": [{"Name": "po_no", "Value": "500100"}]}]},
      {"Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": ["line_no"],
       "Rows": [{"Edits": [{"Name": "line_no", "Value": "2"}]}]},
      {"Name": "TABPAGE_18.extended_info", "Type": "Form", "Keys": [],
       "Rows": [{"Edits": [
         {"Name": "c_shipped_flag", "Value": "ON"},
         {"Name": "supplier_ship_date", "Value": "2026-12-02"},
         {"Name": "acknowledged", "Value": "ON"},
         {"Name": "acknowledged_date", "Value": "2026-11-17"}]}]}
    ]
  }]
}
```

Verified on a test tenant, 26.1.6004.0 (November 2026), on an open stock PO, every result read back over OData:

| Payload | Result |
|---|---|
| `supplier_ship_date` alone, on a line with no ship date | `Failed: 1`: `Column is disabled: supplier_ship_date`; nothing written |
| `c_shipped_flag` `ON` + `supplier_ship_date` + `acknowledged` `ON` + `acknowledged_date` | `Succeeded: 1`; all three columns written, and `date_due` moved from 2026-11-13 to 2026-12-07 |
| `supplier_ship_date` alone, on a line that already has one | `Succeeded: 1`; ship date replaced, `date_due` moved again |
| The full payload again, on a line already acknowledged | `Succeeded: 1`; the new dates replace the old |
| `c_shipped_flag` `OFF` + `acknowledged` `OFF` + `acknowledged_date` empty + `date_due` | `Succeeded: 1`; ship date and acknowledged date cleared, `acknowledged` `N`, `date_due` as sent |

What the table shows:

- **`c_shipped_flag` (*Ack'd*) is a gate, not a column.** The window computes it from the ship date (`CASE WHEN supplier_ship_date IS NULL THEN 'N' ELSE 'Y' END`), so it is not on `po_line` and an OData `$select` of it 404s. While it is off, `supplier_ship_date` is disabled. Turning it on fills the ship date with today's date, so send the date you want in the same row; turning it off clears the ship date.
- **A ship date moves the expected date.** Each new `supplier_ship_date` recomputed `date_due` (*Expected Date*), to three working days later on the PO tested; where the offset comes from was not traced. `date_due` is the column [docs/02 recommends](02-OData-API.md#po_linesupplier_ship_date-is-last-shipment-observed-on-direct-ship-pos-not-a-supplier-promise) as the live expected date, so after acknowledging a ship date it reflects the supplier's date, not the buyer's. Send `date_due` in the same row to keep a value of your own.
- **Every save stamps the line.** `last_maintained_by` becomes the token's user and `date_last_modified` moves; a restore cannot put them back.
- **A fully received line refuses** `acknowledged`, `acknowledged_date` and `date_due` (`Column is disabled`). A partly received line accepted all of them. Both were checked in the window without saving.

<!-- tabs -->

```python
"""Acknowledge one PO line and set the supplier's ship date through the Transaction API."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = 1000123                           # po_hdr.po_no
LINE_NO = 2                               # po_line.line_no
ACK_DATE = "2026-11-17"                   # po_line.acknowledged_date
SHIP_DATE = "2026-12-02"                  # po_line.supplier_ship_date ("Ack Ship Date")
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client) -> str:
    """Transaction calls go to the UI server; the trailing slash avoids a 307."""
    r = client.get(f"{BASE_URL}/api/ui/router/v1/?urlType=external")
    r.raise_for_status()
    return r.json()["Url"].rstrip("/")


def element(name: str, typ: str, keys: list[str], edits: dict[str, str]) -> dict:
    return {"Name": name, "Type": typ, "Keys": keys,
            "Rows": [{"Edits": [{"Name": k, "Value": v} for k, v in edits.items()], "RelativeDateEdits": []}]}


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    ui = get_ui_server(client)
    line_url = f"{BASE_URL}/odataservice/odata/table/po_line"
    line_query = {"$select": "line_no,complete,cancel_flag,delete_flag,acknowledged,acknowledged_date,"
                             "supplier_ship_date,date_due",
                  "$filter": f"po_no eq {PO_NO} and line_no eq {LINE_NO}"}

    r = client.get(line_url, params=line_query)
    r.raise_for_status()
    before = r.json()["value"]
    if not before:
        raise SystemExit(f"PO {PO_NO} has no line {LINE_NO}")
    if "Y" in (before[0]["complete"], before[0]["cancel_flag"], before[0]["delete_flag"]):
        raise SystemExit(f"line {LINE_NO} is complete, cancelled or deleted: {before[0]}")
    print("before:", before[0])

    body = {"Name": "PurchaseOrder", "UseCodeValues": False, "Transactions": [{
        "Status": "New",
        "DataElements": [
            element("TABPAGE_1.tp_1_dw_1", "Form", ["po_no"], {"po_no": str(PO_NO)}),
            # Select the line by its line_no; every TABPAGE_18 edit then applies to it.
            element("TABPAGE_17.tp_17_dw_17", "List", ["line_no"], {"line_no": str(LINE_NO)}),
            element("TABPAGE_18.extended_info", "Form", [], {
                # The "Ack'd" box. Without it a line with no ship date refuses
                # supplier_ship_date: "Column is disabled: supplier_ship_date".
                "c_shipped_flag": "ON",
                "supplier_ship_date": SHIP_DATE,
                "acknowledged": "ON",
                "acknowledged_date": ACK_DATE,
            }),
        ],
    }]}
    r = client.post(f"{ui}/api/v2/transaction", json=body)
    r.raise_for_status()
    result = r.json()
    print("summary:", result["Summary"], result.get("Messages"))
    if result["Summary"]["Succeeded"] != 1:
        raise SystemExit("not written")

    # A Passed transaction is not proof: read the line back.
    r = client.get(line_url, params=line_query)
    r.raise_for_status()
    after = r.json()["value"][0]
    print("after: ", after)   # date_due moves with the ship date
    assert after["acknowledged"] == "Y" and after["acknowledged_date"].startswith(ACK_DATE)
    assert after["supplier_ship_date"].startswith(SHIP_DATE)
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const long PoNo = 1000123;                           // po_hdr.po_no
const int LineNo = 2;                                // po_line.line_no
const string AckDate = "2026-11-17";                 // po_line.acknowledged_date
const string ShipDate = "2026-12-02";                // po_line.supplier_ship_date ("Ack Ship Date")
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);
var ui = await GetUiServerAsync(client);
var lineUrl = $"{BaseUrl}/odataservice/odata/table/po_line" +
              "?$select=line_no,complete,cancel_flag,delete_flag,acknowledged,acknowledged_date,supplier_ship_date,date_due" +
              "&$filter=" + Uri.EscapeDataString($"po_no eq {PoNo} and line_no eq {LineNo}");

var before = await ReadLine();
if (before is null)
{
    Console.WriteLine($"PO {PoNo} has no line {LineNo}");
    return;
}
if (new[] { "complete", "cancel_flag", "delete_flag" }.Any(f => before[f]?.GetValue<string>() == "Y"))
{
    Console.WriteLine($"line {LineNo} is complete, cancelled or deleted: {before.ToJsonString()}");
    return;
}
Console.WriteLine($"before: {before.ToJsonString()}");

var body = new JsonObject
{
    ["Name"] = "PurchaseOrder",
    ["UseCodeValues"] = false,
    ["Transactions"] = new JsonArray(new JsonObject
    {
        ["Status"] = "New",
        ["DataElements"] = new JsonArray(
            Element("TABPAGE_1.tp_1_dw_1", "Form", ["po_no"], new() { ["po_no"] = PoNo.ToString() }),
            // Select the line by its line_no; every TABPAGE_18 edit then applies to it.
            Element("TABPAGE_17.tp_17_dw_17", "List", ["line_no"], new() { ["line_no"] = LineNo.ToString() }),
            Element("TABPAGE_18.extended_info", "Form", [], new()
            {
                // The "Ack'd" box. Without it a line with no ship date refuses
                // supplier_ship_date: "Column is disabled: supplier_ship_date".
                ["c_shipped_flag"] = "ON",
                ["supplier_ship_date"] = ShipDate,
                ["acknowledged"] = "ON",
                ["acknowledged_date"] = AckDate,
            })),
    }),
};
using var post = await client.PostAsync($"{ui}/api/v2/transaction",
    new StringContent(body.ToJsonString(), Encoding.UTF8, "application/json"));
post.EnsureSuccessStatusCode();
var result = JsonNode.Parse(await post.Content.ReadAsStringAsync())!;
Console.WriteLine($"summary: {result["Summary"]!.ToJsonString()} {result["Messages"]?.ToJsonString()}");
if (result["Summary"]!["Succeeded"]!.GetValue<int>() != 1)
{
    Console.WriteLine("not written");
    return;
}

// A Passed transaction is not proof: read the line back.
var after = (await ReadLine())!;
Console.WriteLine($"after:  {after.ToJsonString()}");   // date_due moves with the ship date
if (after["acknowledged"]?.GetValue<string>() != "Y" ||
    !(after["acknowledged_date"]?.GetValue<string>() ?? "").StartsWith(AckDate) ||
    !(after["supplier_ship_date"]?.GetValue<string>() ?? "").StartsWith(ShipDate))
{
    throw new InvalidOperationException("read-back does not match what was sent");
}

async Task<JsonNode?> ReadLine()
{
    using var r = await client.GetAsync(lineUrl);
    r.EnsureSuccessStatusCode();
    var rows = JsonNode.Parse(await r.Content.ReadAsStringAsync())!["value"]!.AsArray();
    return rows.Count == 0 ? null : rows[0];
}

static JsonObject Element(string name, string type, string[] keys, Dictionary<string, string> edits) => new()
{
    ["Name"] = name,
    ["Type"] = type,
    ["Keys"] = new JsonArray(keys.Select(k => (JsonNode)k).ToArray()),
    ["Rows"] = new JsonArray(new JsonObject
    {
        ["Edits"] = new JsonArray(edits.Select(e => (JsonNode)new JsonObject { ["Name"] = e.Key, ["Value"] = e.Value }).ToArray()),
        ["RelativeDateEdits"] = new JsonArray(),
    }),
};

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction calls go to the UI server; the trailing slash avoids a 307,
// across which HttpClient drops the Authorization header.
static async Task<string> GetUiServerAsync(HttpClient c)
{
    using var r = await c.GetAsync($"{BaseUrl}/api/ui/router/v1/?urlType=external");
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }
    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on the test tenant on 26.1.6004.0 against one line of an open PO: Python on the unacknowledged line (gate, ship date and acknowledgement written; `date_due` moved), then C# on the same line, and both again with later dates. The line was then put back with the clearing payload above. Payload file (validator-clean): [`po-line-acknowledge.json`](../examples/payloads/json/po-line-acknowledge.json). The same fields through the Interactive window: [04 § PurchaseOrder: acknowledging a line in the window](04-Interactive-API.md#purchaseorder-acknowledging-a-line-in-the-window).

> **Credit:** *@mrwuss* — lead from an integration that writes acknowledgements through the window, verified on a test tenant through both APIs, November 2026 ([#295](https://github.com/mrwuss/p21-api-documentation/issues/295)).

### PurchaseOrderReceipt Service — Receiving a PO

**The Transaction API can receive a PO** — verified on 26.1 (August 2026), receipt **7000100** against PO 500101, with nothing but a header:

```json
{ "Name": "TABPAGE_1.tp_1_dw_po", "Type": "Form", "Keys": [],
  "Rows": [{ "Edits": [
    {"Name": "po_no",       "Value": "500101"},
    {"Name": "receive_all", "Value": "Y"}
  ], "RelativeDateEdits": [] }] },
{ "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
  "Rows": [{ "Edits": [{"Name": "external_reference_no", "Value": "TAG-ME"}], "RelativeDateEdits": [] }] }
```

`receive_all: "Y"` sets every line to its remaining quantity. The receipt lands in `inventory_receipts_hdr` (`receipt_type 'P'`) with lines in `inventory_receipts_line` — note that table uses **`line_number`**, not `line_no`.

> **It only works when every line's item has a usable primary bin.** The receipt window's Bin tab is **contextual to the selected items-grid row**, so flat `TABPAGE_BIN.tabpage_bin` rows land on whichever line is current rather than the item named in the row — the same [context rule](#the-general-rule-repeat-the-element-pair-dont-batch-it) that governs order lines and extended info. When a line needs an explicit bin, the stateless API cannot address it and you must drive the window through the [Interactive API](04-Interactive-API.md).
>
> Two failure signatures tell you that's where you are: `The sum of bin quantity for <item> does not equal the received quantity` — often because the item's `inv_loc.primary_bin` is `'0'`, which is **put-locked** (`bin.put_locked_flag='Y'`) so nothing can be auto-assigned — and, if you try supplying bin rows anyway, the same bin-sum error simply moving to a *different* line. The grid column **`ufc_inv_loc_primary_bin`** shows which rows lack a usable bin, so you can decide per PO which path to take.
>
> **Direct-ship POs (`po_type='D'`) cannot be received here at all** — the window refuses because the linked sales-order lines are `'T'` status. That is by design; nothing is physically received on a direct ship.

*(The bin-context analysis and the Interactive fallback are [Alex Westemeier](https://github.com/AWestemeier)'s; the header-only TAPI path was an open question in his notes and is verified here.)*

### LandedCostDriver Service — Changing a Landed Cost Rate

A landed cost driver adds freight or another adder to moving average cost when a PO is received. `LandedCostDriver` maintains the driver, including its rate (`multiplier`). **P21 copies the rate onto the PO when the PO is created, and the receipt uses the PO's copy.** A new rate therefore reaches POs created after the change. It does not reach POs that are already open.

**Change the rate.** Key the record on the driver and its type, then send only `multiplier`. `Status` is `New` for updates too: [a keyed row that exists is updated](#upsert-semantics-keyed-rows-insert-when-absent).

```json
{
  "Name": "LandedCostDriver",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [{
      "Name": "FORM.form",
      "Type": "Form",
      "Keys": ["company_id", "landed_cost_driver_cd", "landed_cost_category_cd", "driver_type_code_no"],
      "Rows": [{
        "Edits": [
          {"Name": "company_id",              "Value": "ACME"},
          {"Name": "landed_cost_driver_cd",   "Value": "FREIGHT"},
          {"Name": "landed_cost_category_cd", "Value": "LANDED"},
          {"Name": "driver_type_code_no",     "Value": "Company"},
          {"Name": "multiplier",              "Value": "0.03"}
        ],
        "RelativeDateEdits": []
      }]
    }]
  }]
}
```

- `multiplier` is a fraction: `0.03` is 3%.
- In the run only `multiplier`, `date_last_modified` and `last_maintained_by` changed in `landed_cost_driver`. No row was added, and the other drivers were unchanged.
- The example is for a driver of type `Company`. The definition declares more key fields (`supplier_id`, `item_id`, `location_id` and others) for the other types. Those were not tested.
- `0` is accepted as a rate and saves.
- To read the driver first, use [`/transaction/get`](#reading-one-record-post-transactionget) with `ServiceName` `LandedCostDriver`, `DataElementName` `FORM.form` and the same four keys. Send the label `Company`: with its `driver_type_code_no` code, `710`, the read returned only the keys that were sent, with no error.

**Where the rate is stored.**

| Table | Holds |
|---|---|
| `landed_cost_driver` | The current rate (`multiplier`), used for the next PO |
| `lc_driver_x_tran`, `transaction_type_cd` `916` | The rate copied to a PO; `transaction_number` is the PO number |
| `lc_driver_x_tran`, `transaction_type_cd` `1220` | The rate used on a receipt; `transaction_number` is the receipt number |

**Test.** Four open POs, all created while the rate was 2%, were received in full with [`PurchaseOrderReceipt`](#purchaseorderreceipt-service-receiving-a-po). The rate was changed between receipts:

| Driver rate at receipt | Rate on the PO | Rate on the receipt | Added to moving average cost |
|---|---|---|---|
| 2% | 2% | 2% | 2% |
| 3% | 2% | 2% | 2% |
| 0 | 2% | 2% | 2% |
| 2% (restored) | 2% | 2% | 2% |

A production rate change shows the other half. After the rate went from 1% to 2%, every new PO carried 2%, starting with the first one, about three minutes later. The POs created before the change kept 1%, and 2,636 receipts posted over the next six weeks against those older POs used 1%.

**What is not proven:**

- **Restart.** Users created POs and posted receipts within minutes of the production change, so a restart is unlikely to be needed. Restarts were not logged, so this is evidence and not proof.
- **A rate of `0` on a new PO.** The site rules server on the test tenant was refusing new POs (below), so no PO was created at `0` or `3%`. Create one PO and read its `916` row before you rely on `0` to turn the adder off.
- **Changing the copy on an open PO.** Not attempted.

> **A new PO can fail because of the rules folder.** `PurchaseOrder` returned *"Error executing rule at .../rules/api/rules/execute ... failed with status 500"* with `DirectoryNotFoundException` and *"Could not find a part of the path"*. The version folder that P21 looks for had been renamed on the share. It failed on all six attempts, unlike the one-off rules failure under [Order Service — Reassigning the Salesrep](#order-service-reassigning-the-salesrep), which passed on retry. Receiving an existing PO still worked.

Verified on a 26.1 test tenant (December 2026) with receipts and moving average cost read back by SQL. The production figures are read-only queries. See [#354](https://github.com/mrwuss/p21-api-documentation/issues/354).

### ConvertPOToVoucher Service — Vouching a Receipt

Step three of **build → receive → vouch**, and another clean one-POST. Verified on 26.1 (August 2026) — voucher **8000100** against receipt 7000100, with the receipt line flipping to `vouch_complete='Y'`, `qty_vouched=2`.

- **Form `TABPAGE_1.tp_1_dw_1`** (keys `["voucher_no"]`, leave the value empty to create): `po_no`, `invoice_no`, `invoice_date`, `invoice_amount`, `vendor_id`.
- **List `TABPAGE_17.tp_17_dw_17`** — keyed **`["receipt_number", "line_number", "po_no"]`**, which is exactly the `KeyFields` triple this service publishes (see [What the definition already tells you](#what-the-definition-already-tells-you)). Per row: `unit_qty_invoiced`, `unit_cost_display`.
- The new `voucher_no` comes back in the response rows.

> **Send the five header fields and nothing else.** `company_id`, `branch_id`, `period` and `year_for_period` are all marked `Required: true` in the definition and are all **disabled columns** — sending `company_id` fails the transaction with `Column is disabled: company_id`, verified. They default correctly (branch from the PO). This is the sharpest example in the repo of why the [`Required` flag is not a contract](#what-required-actually-means).

- `invoice_amount` must equal the sum of the vouched lines, or P21 holds the variance — use the real invoice total.
- The voucher lands `approved='Y'`, `paid_in_full='N'`, ready for the payment run, and writes `apinv_hdr` + `apinv_line` (with `po_line_uid` links) plus the `apinv_hdr_x_inventory_receipts` cross-reference.

*(Cycle and payload shapes from [Alex Westemeier](https://github.com/AWestemeier); all three steps re-verified end-to-end here.)*

### Inventory Returns — Create, Ship, and Vouch (Partial Vouchers Key on `line_number`)

A return to a vendor is four services in a row, each one stateless POST, plus one report call. Verified on play 26.1.6004.0 (November 2026) with throwaway returns of one unit per line at a bin-tracked location, every step read back over OData.

| Step | Service / endpoint | Status after (`inventory_return_hdr.row_status_flag`) |
|---|---|---|
| 1. Create | `InventoryReturn` | `971` Unapproved |
| 2. Approve | `InventoryReturn`, `row_status_flag` = `Approved` | `972` Approved |
| 3. Print the pick ticket | `POST /api/v2/process/pdfreport`, `m_inventoryreturnpickticket` | `973` Printed |
| 4. Ship | `InventoryReturnShipping` | `974` Shipped; each line `qty_returned` set |
| 5. Vouch | `ConvertInventoryReturnToVoucher` | `975` Vouched once every line is vouched |

`976` is Canceled. The codes are the same on every tenant (`code_p21`).

**Notes close when the return ships, and this service never writes them.** Header and line notes are written through the Interactive API while the return is `971`, `972` or `973`; at `974` and `975` the `InventoryReturn` window cannot save. Through `/transaction` the note elements answer `Column is disabled: topic` at every status; under `IgnoreDisabled` an open return reports `Succeeded: 1` and writes nothing, and a shipped or vouched one fails `Save is not enabled.` A task linked to the return stays writable. See [04 § Inventory Return Notes, and the Lock After Shipping](04-Interactive-API.md#inventory-return-notes-and-the-lock-after-shipping).

**1. Create.** `FORM.form` keyed `["return_number"]` takes `location_id`, `vendor_id`, `supplier_id` and `return_date`. Send **`vendor_id` before `supplier_id`**: with `supplier_id` alone the transaction fails *"Vendor ID is required. DataElement: form, Column: supplier_id"*. Each line is a `LIST.list` row (`item_id`, `unit_quantity`; keyed `["item_id"]` in the run, although the definition declares no `KeyFields` for that element), and at a bin-tracked location it is followed by its own `TABPAGE_BIN.bin` row (`bin_cd`, `unit_quantity`): [repeat the element pair](#the-general-rule-repeat-the-element-pair-dont-batch-it) per line. The new `return_number` comes back on `FORM.form`. Payload: [`inventory-return-create.json`](../examples/payloads/json/inventory-return-create.json).

**2. Approve.** The same service, keyed on the `return_number`, with `row_status_flag` = `Approved` (the label; `UseCodeValues: false`). Its valid values are `Unapproved`, `Approved`, `Printed`, `Shipped`, `Vouched` and `Canceled`, but only the approval is a status you set: `Printed` fails *"Invalid status."* Payload: [`inventory-return-approve.json`](../examples/payloads/json/inventory-return-approve.json).

**3. Print the pick ticket.** Shipping refuses a return that has not been printed: *"This inventory return must be printed first."* (and refuses an unapproved one with *"Enter a valid ID or leave ID blank."*). Print it through the [report endpoint](#pdf-report-generation) with `m_inventoryreturnpickticket` and `CRITERIA.criteria` set to the one return (`beg_return_number` = `end_return_number`). Build the criteria from `GET /api/v2/defaults/m_inventoryreturnpickticket`, but **drop `company_name`**: the defaults include it, and sending it fails with HTTP 400 *"Column is disabled: company_name"*. The response is a JSON array whose `DocumentData` is the base64 PDF; the return moves to `973`. Payload: [`inventory-return-pick-ticket-pdf.json`](../examples/payloads/json/inventory-return-pick-ticket-pdf.json).

**4. Ship.** `InventoryReturnShipping`: `FORM.form` with the `return_number`, then one `LIST.list` row per line keyed `["item_id"]` with `c_qty_shipped`. Payload: [`inventory-return-ship.json`](../examples/payloads/json/inventory-return-ship.json).

**5. Vouch.** `ConvertInventoryReturnToVoucher` turns the vendor's credit into a voucher. `FORM.form` keyed `["voucher_no"]` takes `return_number`, `invoice_no`, `invoice_date` and `invoice_amount_display`. The voucher lands as a debit memo: `apinv_hdr.voucher_type` = `D`, with `invoice_amount` negative (a 2.28 credit is stored as `-2.28`).

- **`c_vouch_all` defaults to `Y`**, which sets every open line to its full quantity. Set it `OFF` to zero every line, then set the lines you are vouching.
- The editable quantity is **`qty_vouched_display`**. `qty_to_invoice` and `item_id` on `LIST.list` both fail with *"Column is disabled"*.
- `invoice_amount_display` must equal the sum of the vouched lines' cost, or the transaction fails *"The invoice total amount does not equal the sum of the extended cost."*
- `invoice_no` is unique per vendor: a second voucher with the same number fails *"This is a duplicate invoice number for the vendor/company ..."*.

#### A partial voucher must key `LIST.list` on `line_number`

`LIST.list` declares `KeyFields` `["return_number"]`, and `line_number` is not one of its fields in the definition. It is the key that picks the line all the same. Without it, the row edits the **last** line of the return:

| `LIST.list` `Keys` | Rows sent (3 open lines) | Result |
|---|---|---|
| `[]` | one row, `qty_vouched_display` 1, meant for line 2 | `invoice_amount_display` equal to line 2's cost and to line 1's cost both failed the total check; line **3**'s cost passed, and line 3 was vouched |
| `[]` | two rows, `qty_vouched_display` 1 each | only line **3** vouched (amount = line 3's cost) |
| `["line_number"]` | `line_number` 2 | line **2** vouched; lines 1 and 3 untouched |
| `["line_number"]` | `line_number` 1 and 3 | lines **1** and **3** vouched |

On a two-line return the unkeyed row also landed on the last line (line 2). The offline validator warns that `line_number` is not in the schema for `LIST.list`; the warning is expected here. Payload: [`convert-inventory-return-to-voucher.json`](../examples/payloads/json/convert-inventory-return-to-voucher.json).

<!-- tabs -->

```python
"""Vouch chosen lines of a shipped inventory return (ConvertInventoryReturnToVoucher), then read them back."""
import re
from datetime import date

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
RETURN_NUMBER = "12345"                   # inventory_return_hdr.return_number (Shipped)
LINES = {2: "1"}                          # line_number -> quantity to vouch
INVOICE_NO = "VENDOR-CM-001"              # vendor's credit memo number (unique per vendor)
INVOICE_AMOUNT = "2.28"                   # must equal the sum of the vouched lines
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def edit(name: str, value: str) -> dict:
    return {"Name": name, "Value": value}


def return_lines(client: httpx.Client) -> list[dict]:
    """The return's lines with their vouched quantities, over OData."""
    hdr = client.get(
        f"{BASE_URL}/odataservice/odata/table/inventory_return_hdr",
        params={"$filter": f"return_number eq {RETURN_NUMBER}",
                "$select": "inventory_return_hdr_uid,row_status_flag"},
    )
    hdr.raise_for_status()
    uid = hdr.json()["value"][0]["inventory_return_hdr_uid"]
    lines = client.get(
        f"{BASE_URL}/odataservice/odata/table/inventory_return_line",
        params={"$filter": f"inventory_return_hdr_uid eq {uid}",
                "$select": "line_number,qty_returned,qty_vouched,row_status_flag",
                "$orderby": "line_number"},
    )
    lines.raise_for_status()
    return lines.json()["value"]


payload = {
    "Name": "ConvertInventoryReturnToVoucher",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {
                "Name": "FORM.form", "Type": "Form", "Keys": ["voucher_no"],
                "Rows": [{"Edits": [
                    edit("return_number", RETURN_NUMBER),
                    edit("invoice_no", INVOICE_NO),
                    edit("invoice_date", date.today().strftime("%m/%d/%Y")),
                    edit("invoice_amount_display", INVOICE_AMOUNT),
                    # OFF zeroes every line; the rows below set the ones to vouch.
                    edit("c_vouch_all", "OFF"),
                ], "RelativeDateEdits": []}],
            },
            {
                # line_number is not in the published definition, but it is the
                # key that picks the row. Without it, every row edits the LAST line.
                "Name": "LIST.list", "Type": "List", "Keys": ["line_number"],
                "Rows": [{"Edits": [
                    edit("line_number", str(line)),
                    edit("qty_vouched_display", qty),
                ], "RelativeDateEdits": []} for line, qty in LINES.items()],
            },
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    print("before:", return_lines(client))
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Voucher failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    # HTTP 200 and Succeeded can still mean nothing landed: read the lines back.
    print("after: ", return_lines(client))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string ReturnNumber = "12345";                 // inventory_return_hdr.return_number (Shipped)
const string Lines = "2:1";                          // line_number:quantity pairs, comma-separated
const string InvoiceNo = "VENDOR-CM-001";            // vendor's credit memo number (unique per vendor)
const string InvoiceAmount = "2.28";                 // must equal the sum of the vouched lines
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

static object Edit(string name, string value) => new { Name = name, Value = value };

var rows = Lines.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
    .Select(pair => pair.Split(':', 2))
    .Select(p => new
    {
        Edits = new[] { Edit("line_number", p[0]), Edit("qty_vouched_display", p[1]) },
        RelativeDateEdits = Array.Empty<object>(),
    })
    .ToArray();

var payload = new
{
    Name = "ConvertInventoryReturnToVoucher",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                new
                {
                    Name = "FORM.form", Type = "Form", Keys = new[] { "voucher_no" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                Edit("return_number", ReturnNumber),
                                Edit("invoice_no", InvoiceNo),
                                Edit("invoice_date", DateTime.Today.ToString("MM/dd/yyyy")),
                                Edit("invoice_amount_display", InvoiceAmount),
                                // OFF zeroes every line; the rows below set the ones to vouch.
                                Edit("c_vouch_all", "OFF"),
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                    },
                },
                // line_number is not in the published definition, but it is the
                // key that picks the row. Without it, every row edits the LAST line.
                new { Name = "LIST.list", Type = "List", Keys = new[] { "line_number" }, Rows = rows },
            },
        },
    },
};

Console.WriteLine($"before: {await ReturnLinesAsync(client)}");
using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Voucher failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}
// HTTP 200 and Succeeded can still mean nothing landed: read the lines back.
Console.WriteLine($"after:  {await ReturnLinesAsync(client)}");

// The return's lines with their vouched quantities, over OData.
static async Task<string> ReturnLinesAsync(HttpClient c)
{
    using var h = await c.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/inventory_return_hdr?$select=inventory_return_hdr_uid&$filter=" +
        Uri.EscapeDataString($"return_number eq {ReturnNumber}"));
    h.EnsureSuccessStatusCode();
    using var hd = JsonDocument.Parse(await h.Content.ReadAsStringAsync());
    var uid = hd.RootElement.GetProperty("value")[0].GetProperty("inventory_return_hdr_uid");
    using var l = await c.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/inventory_return_line" +
        "?$select=line_number,qty_returned,qty_vouched,row_status_flag&$orderby=line_number&$filter=" +
        Uri.EscapeDataString($"inventory_return_hdr_uid eq {uid}"));
    l.EnsureSuccessStatusCode();
    using var ld = JsonDocument.Parse(await l.Content.ReadAsStringAsync());
    return ld.RootElement.GetProperty("value").ToString();
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against a two-line return created for the test: Python vouched line 2, then C# vouched line 1, and each read-back showed the line moving to `qty_vouched` 1 and status `975`.

> **Credit:** Spencer Smith, P21WWUG Forum104 ([Topic245569](https://forums.p21ww.org/Topic245569.aspx)) — partial vouchers need `line_number` as a key on `LIST.list`. Verified here on 26.1.6004.0, with one correction: without the key the rows landed on the **last** return line, not the first. *Verified by @mrwuss* ([#232](https://github.com/mrwuss/p21-api-documentation/issues/232)).

### Vendor Service — Creating a Vendor (and Its Supplier)

Create the **vendor** first. Saving it creates the same-ID **supplier**, its division, and the `vendor_supplier` link for you; creating the supplier first is a dead end.

> Runnable: [`vendor_create.py`](../examples/python/recipes/vendor_create.py) · [`VendorCreate.cs`](../examples/csharp/Recipes/VendorCreate.cs) (Recipes menu 21) · payload [`vendor-create.json`](../examples/payloads/json/vendor-create.json). Both read back `address`, `vendor`, `supplier` and `vendor_supplier` over OData.

```json
{
  "Name": "Vendor", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": ["company_id", "id"],
      "Rows": [{ "Edits": [
        {"Name": "company_id",           "Value": "ACME"},
        {"Name": "vendor",               "Value": "ON"},
        {"Name": "name",                 "Value": "Example Vendor"},
        {"Name": "mail_address1",        "Value": "100 Main St"},
        {"Name": "mail_city",            "Value": "Springfield"},
        {"Name": "mail_state",           "Value": "IL"},
        {"Name": "mail_postal_code",     "Value": "62701"},
        {"Name": "ap_account_no",        "Value": "2222200"},
        {"Name": "default_terms_id",     "Value": "Net 30 Days"},
        {"Name": "track_rebates",        "Value": "ON"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "REBATE_ACCOUNTS.d_vendor_rebate_accounts", "Type": "Form", "Keys": [],
      "Rows": [{ "Edits": [
        {"Name": "rebate_account_no",           "Value": "1111100"},
        {"Name": "rebate_allowance_account_no", "Value": "3333300"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

| Field | Rule |
|---|---|
| `vendor` | **Must be `ON`.** Without it: *"To add a vendor, the vendor flag must be checked."* |
| `id` | **Leave it out** and P21 numbers the vendor from the `address` sequence; the new ID comes back in the result rows (`TABPAGE_1.tp_1_dw_1` → `id`). Unlike the [`Location` service's blank-ID false success](#location-service-creating-a-warehouse), this is a real create — verified below. **A typed ID is accepted only if that ID already exists in `address`** (the keyspace that customers, suppliers, vendors and locations share); any other typed ID fails *"Enter a valid ID or leave ID blank."* (`Failed: 1`, nothing written). The same rule, with the same message, applies to the Supplier and Location windows. To give a vendor the same ID as a location, create the location first (blank ID), then create the vendor with that ID |
| `default_terms_id` | **The terms description** (`Net 30 Days`), not the terms ID — the ID fails *Invalid default_terms_id value* |
| `currency_id` | **Omit it.** The ID is rejected (*Invalid currency_id value*); the default is the company currency |
| `ap_account_no`, `name` | Required |
| `track_rebates` | `ON` for a vendor that books supplier rebates — the second half of the [rebate prerequisites](#rebate-prerequisites-other-cost-below-actual-a-rebate-tracking-vendor). The rebate receivable is re-suffixed to the sales location at posting |

- **Do not send the supplier link tab (`TABPAGE_6.tp_6_dw_6`) on the create.** If the supplier does not exist yet it fails *"A valid supplier ID must be entered"*. The vendor save creates the supplier itself.
- **Supplier-first fails.** The `Supplier` service requires *"At least one valid primary vendor"*, and that vendor in turn needs its address to exist.
- **The `Supplier` service silently substitutes the next number** when you type an ID that has no address row. Read back what was actually created.
- Read back `vendor`, `supplier`, `vendor_supplier` (`primary_vendor = 'Y'`) and `address`.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — verified on play, September 2026 (vendor plus auto-created supplier, created on an existing address ID). **Re-run here:** Python and C# examples run on play 26.1.5950.0, 2026-10-10 — blank-ID creates with `track_rebates` and both rebate accounts, each read back as an `address`, `vendor` (`track_rebates = 'Y'`, terms stored as the terms ID), `supplier` and `vendor_supplier` (`primary_vendor = 'Y'`) row with the same ID; a typed ID with no `address` row failed as described.

### RMA Service — Orders the `Order` Service Refuses

Return Merchandise Authorizations live in `oe_hdr` alongside ordinary sales orders, but the **`Order` service will not touch them**. Loading one by `order_no` fails immediately:

```text
General Exception: You cannot retrieve an RMA from the Order Entry/Front Counter window.
DataElement: order, Column: order_no
```

The **`RMA`** service is the same window for the return side. It publishes an **identical `TABPAGE_1.order` Form keyed on `order_no`**, carrying the same header fields (`taker`, `po_no`, dates, and so on), so a payload written for `Order` generally works against `RMA` unchanged — you swap the service name.

Verified on a 26.1 tenant (August 2026) against the same RMA order: `Order` refused it with the message above; `RMA` loaded the record and proceeded to ordinary validation.

**Detect before you dispatch.** There is no way to tell from the order number alone. Read `oe_hdr.rma_flag` over OData and route:

```http
GET {base}/odataservice/odata/view/p21_view_oe_hdr?$filter=rma_flag eq 'Y'&$select=order_no,rma_flag
```

This matters most for **bulk header maintenance** — reassigning `taker` when a salesperson leaves, retagging orders, any sweep over open orders. RMAs are a normal part of such a set, and the failure message doesn't obviously mean *"use a different service"*, so a batch job hits it as an unexplained per-record error.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — found while reassigning takers at scale, where the RMA rows in an open-order set failed as a group.

### Customer Service — Turning On Job/Contract Pricing

`customer.job_pricing` (`Customer` service, `TABPAGE_7.tp_7_dw_7`) is disabled while `customer.use_vendor_contracts_flag` is `Y`. The two settings exclude each other, so the Transaction and Interactive APIs both refuse the field:

```text
General Exception: Column is disabled: job_pricing
```

**Cause.** A customer created through the API takes `use_vendor_contracts_flag = Y` from the defaults template: on the test tenant, `GET /api/v2/defaults/Customer` returns `use_vendor_contracts_flag` `ON` and `job_pricing` `OFF`. A customer whose box was cleared in the client accepts the same edit, which is why it works on one customer and fails on another. A screen version and the user's role are not involved, and `IgnoreDisabled: true` does not help: it [reports success and writes nothing](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing).

**Fix.** Set `use_vendor_contracts_flag = N` first, in the same create or edit, then `job_pricing = Y`. The order of the two edits matters: with `job_pricing` first, the transaction fails with the error above.

How the tab's fields depend on each other (Interactive `Customer` window, `TABPAGE_7`):

| State | Disabled |
|---|---|
| `use_vendor_contracts_flag = Y` | `job_pricing`, `always_use_job_price`, `allow_non_job_item`, `prompt_for_non_job_item`, `allow_exceed_job_qty`, `allow_item_level_contract_flag` |
| `use_vendor_contracts_flag = N`, `job_pricing = N` | The five job settings after `job_pricing` |
| `job_pricing = Y` | `use_vendor_contracts_flag`; `prompt_for_non_job_item` stays disabled |

To switch a customer back to vendor contracts, set `job_pricing = N` first.

Create a customer with Job/Contract Pricing on:

```json
{
  "Name": "Customer",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form", "Keys": [],
        "Rows": [{ "Edits": [
          {"Name": "customer_name",    "Value": "ACME Industrial Supply"},
          {"Name": "salesrep_id",      "Value": "100"},
          {"Name": "mail_address1",    "Value": "123 Main St"},
          {"Name": "mail_city",        "Value": "Des Moines"},
          {"Name": "mail_state",       "Value": "IA"},
          {"Name": "mail_postal_code", "Value": "50309"},
          {"Name": "mail_country",     "Value": "USA"}
        ], "RelativeDateEdits": [] }] },
      { "Name": "SHIP_TO_GENERAL.ship_to_general", "Type": "Form", "Keys": [],
        "Rows": [{ "Edits": [
          {"Name": "default_branch", "Value": "10"}
        ], "RelativeDateEdits": [] }] },
      { "Name": "TABPAGE_7.tp_7_dw_7", "Type": "Form", "Keys": [],
        "Rows": [{ "Edits": [
          {"Name": "use_vendor_contracts_flag", "Value": "N"},
          {"Name": "job_pricing",               "Value": "Y"}
        ], "RelativeDateEdits": [] }] }
    ]
  }]
}
```

To change an existing customer, send `company_id` and `customer_id` on `TABPAGE_1.tp_1_dw_1` in place of the create fields, followed by the same `TABPAGE_7.tp_7_dw_7` element. In the Interactive `Customer` window, load the customer, select `TABPAGE_7`, change `use_vendor_contracts_flag` to `N`, then `job_pricing` to `Y`, and save.

Read the result back over OData:

```http
GET {base}/odataservice/odata/table/customer?$filter=customer_id eq {customer_id}&$select=customer_id,use_vendor_contracts_flag,job_pricing
```

> Verified on play 26.1.5950.0, 2026-10-17, on new test customers: the one-transaction create above, the same two edits on a customer created with the defaults, and the Interactive `Customer` window. Each saved `job_pricing = Y` and read back `use_vendor_contracts_flag = N`. The edits in the reverse order failed with `Column is disabled: job_pricing`.

### Customer Service — Removing a Salesrep Grid Row

The `Customer` service's `CUSTOMERSALESREP.customersalesrep` grid (List, key `salesrep_id`, business object `customer_salesrep`) has **no `delete_flag`**. Sending one fails the whole transaction:

```text
General Exception: Invalid column name: delete_flag
```

That reads as *"this grid has no delete"*, and the natural workaround is to leave the retiring rep in place demoted to `primary_salesrep_flag: "OFF"` / `commission_percentage: "0"`. It isn't necessary. **`row_status_flag` is the delete mechanism** — it has always been in the element, one field below the flags everyone does use:

| Field | DataType | ValidValues |
|---|---|---|
| `salesrep_id` | Char | — |
| `salesrep_name` | Char | — |
| `commission_percentage` | Decimal | — |
| `primary_salesrep_flag` | Char | `ON`, `OFF` |
| `row_status_flag` | **Long** | **`Active`, `Delete`** |
| `compute_1` | — | — (computed display column, always empty) |

**Send the label, not the code.** `row_status_flag` is typed `Long` and the column stores `code_p21` integers — `704` = `Active`, `700` = `Delete` — but under `UseCodeValues: false` the API takes only the label. Both integers are rejected, in both directions:

| `Value` sent | `UseCodeValues` | Result |
|---|---|---|
| `"Delete"` | `false` | **`Passed`** — row moves 704 → 700 |
| `"Active"` | `false` | **`Passed`** — row moves 700 → 704 |
| `"700"` | `false` | `Failed` — `Invalid row_status_flag value: 700` |
| `"704"` | `false` | `Failed` — `Invalid row_status_flag value: 704` |
| `"Inactive"` | `false` | `Failed` — `Invalid row_status_flag value: Inactive` |

`ValidValues` is authoritative about the labels too. `row_status_flag` carries a third state elsewhere in P21 — `705` = *Inactive*, see [02 § Active Record Filter](02-OData-API.md#active-record-filter) — and this grid does not take it. Two states here, and only the two the definition lists.

```json
{
  "Name": "CUSTOMERSALESREP.customersalesrep",
  "Type": "List",
  "Keys": ["salesrep_id"],
  "Rows": [{
    "Edits": [
      { "Name": "salesrep_id",     "Value": "100" },
      { "Name": "row_status_flag", "Value": "Delete" }
    ],
    "RelativeDateEdits": []
  }]
}
```

#### It is a soft delete, and both read surfaces still return the row

A deleted row is **not** removed from `customer_salesrep`; it sits at `row_status_flag = 700` indefinitely, keeping whatever `commission_percentage` it had. On one 26.1 instance the table holds 12,060 rows at 700 against 20,201 at 704 — so **an unfiltered read reports long-retired reps as if they were live**, at roughly a 3:5 ratio to the real ones. This is the same accumulation documented for `price_page` in [02 § Active Record Filter](02-OData-API.md#active-record-filter); the salesrep grid is simply another table where it bites.

Filter on both read paths:

- **OData** — `?$filter=row_status_flag eq 704`.
- **`POST /transaction/get`** — the read-back still returns the deleted row, as `{"Name": "row_status_flag", "Value": "Delete"}`. Skip those rows client-side. This one catches people out precisely *because* `/transaction/get` is the recommended [read-after-write check](#reading-one-record-post-transactionget): the verification read of a successful delete looks, at a glance, like the row never went anywhere.

#### You cannot delete the only primary, and row order decides whether the transaction passes

Deleting a customer's sole primary rep fails the transaction:

```text
General Exception: This salesrep is set up as the primary salesrep for this record.
You cannot delete it. DataElement: customersalesrep, Column: row_status_flag, Value: Delete
```

This is the same guard that blocks demoting the last primary (`Primary salesrep is required.`) — the window refuses to leave a customer with no primary rep. So a reassignment has to promote the incoming rep and delete the outgoing one **in one transaction**, and the rows are applied in payload order, so the promotion has to come **first**:

| Row order in `Rows` | Result |
|---|---|
| promote new (`primary_salesrep_flag: "ON"`), then delete old | **`Passed`** |
| delete old, then promote new | `Failed` — `You cannot delete it` |

Sending `row_status_flag: "Active"` on a row at 700 **revives it** — 700 → 704 — which is how the same payload shape reinstates a rep who comes back, and how the promote row above works when the incoming rep already has a deleted row on the customer.

#### The sibling grid on ShipTo does not work this way

`TABPAGE_SALESREP.tabpage_salesrep` on the **`ShipTo`** service holds the same concept and *does* have a `delete_flag` (`Char`, `ValidValues: ["ON", "OFF"]`, column `ship_to_salesrep.delete_flag`). Because it is a `Char` flag it is lenient about representation: `"ON"` and `"Y"` both pass and both land as `delete_flag = 'Y'`. Prefer `"ON"` to match the definition. Two grids, one concept, two different delete mechanisms — see the [reassign-salesrep recipe](recipes/reassign-salesrep.md) for both sides in one worked payload.

#### The general rule: read `ValidValues` before assuming a grid can't delete

`delete_flag` is the common pattern, not the universal one. Before concluding that a grid row can only be neutralized, pull the element out of its definition and read every field's `ValidValues` — a value pair like `Active`/`Delete` on a field you'd otherwise skim past is the delete mechanism:

```bash
python -c "import json;d=json.load(open('definitions/Customer.json'));[print(f['Name'],f['DataType'],f['ValidValues']) for e in d['TransactionDefinition']['DataElementDefinitions'] if e['Name']=='CUSTOMERSALESREP.customersalesrep' for f in e['FieldDefinitions']]"
```

The same `ValidValues` array is what tells you to send `Delete` rather than `700`, and `ON` rather than `Y`. It is the most under-read part of the definition response.

*(From [issue #140](https://github.com/mrwuss/p21-api-documentation/issues/140), independently re-verified on 26.1 — the definition, every write case in the tables above, the primary guard, row ordering, the revive path, both read surfaces and the `code_p21` mapping, 2026-08-25.)*

### ShipTo Service — Creating a Ship-To

`ShipTo` with `Status: "New"`, `Keys: []` on `TABPAGE_1.shiptomain` and no `address_id` creates a new ship-to on an existing customer; P21 assigns the `address_id` and returns it in the result rows. The fields are spread across five elements, and two fields you would look for on the main form are not there — `salesrep_id` and `ship_to_name` both fail with `Invalid column name` on `TABPAGE_1.shiptomain`:

| Element | Fields |
|---|---|
| `TABPAGE_1.shiptomain` (Form) | `company_id`, `customer_id`, `address_name`, `default_branch`, `terms_id`, `invoice_type`, `tax_group_id`, `phys_*` address |
| `TABPAGE_2.tp_2_dw_2` (Form) | `mail_*` address |
| `TABPAGE_5.tp_5_dw_5` (Form) | `central_phone_number` |
| `TABPAGE_OEOPTIONS.tabpage_oeoptions` (Form) | `preferred_location_id`, `packing_basis`, `pick_ticket_type` |
| `TABPAGE_SALESREP.tabpage_salesrep` (List, key `salesrep_id`) | `salesrep_id`, `primary_salesrep`, `commission_percentage`, `delete_flag` |

- **Use `UseCodeValues: true` and send stored codes** — under `false`, `terms_id` wants the terms description. Under `true`, flags are `Y`/`N`; `primary_salesrep: "ON"` fails with `Invalid primary_salesrep value: ON`.
- **The new ship-to inherits the customer's primary rep.** To assign a different rep, add the new rep (`primary_salesrep` `Y`, `commission_percentage` `100`) **and** retire the inherited one (`delete_flag` `Y`) in the same call, new rep first. Otherwise the save fails: *"The total commission percentage for all outside salesreps must equal 100 percent."* This is the same add-then-retire shape as [Removing a Salesrep Grid Row](#the-sibling-grid-on-shipto-does-not-work-this-way).

Full payload, Python and C#: [recipe: create-ship-to](recipes/create-ship-to.md).

> **Credit:** *@mrwuss* — verified on play 26.1, September 2026 ([#182](https://github.com/mrwuss/p21-api-documentation/issues/182)).

> **Schema change on 26.1.5950.0:** the `ShipTo` definition gained `TABPAGE_OEOPTIONS.tabpage_oeoptions.service_location_id` (and its `_desc`), absent from the definition fetched on an earlier 26.1 build. Not exercised here. *(definition refresh, 2026-10-11)*

### Salesrep Service — Editing a Rep's Name and Email

The `Salesrep` service is the write surface for a salesrep's own contact record (the `contacts` row where `salesrep = 'Y'`). Verified against P21 26.1 in production (2026-08-11): a misspelled rep name and its email corrected in one transaction, `Status: "Passed"`, confirmed by read-after-write against `contacts`.

```json
{
  "Name": "Salesrep",
  "UseCodeValues": false,
  "IgnoreDisabled": true,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      { "Name": "TABPAGE_1.tp_1_dw_1", "Type": "Form",
        "Keys": ["contact_id"],
        "Rows": [{ "Edits": [
          { "Name": "contact_id", "Value": "300", "IgnoreIfEmpty": false },
          { "Name": "first_name", "Value": "John",  "IgnoreIfEmpty": true },
          { "Name": "last_name",  "Value": "Smith", "IgnoreIfEmpty": true }
        ] }] },
      { "Name": "TABPAGE_2.tp_2_dw_2", "Type": "Form", "Keys": [],
        "Rows": [{ "Edits": [
          { "Name": "contacts_email_address", "Value": "jsmith@example.com", "IgnoreIfEmpty": true }
        ] }] }
    ]
  }]
}
```

| Data element | Keys | Notable fields |
|---|---|---|
| `TABPAGE_1.tp_1_dw_1` | `contact_id` | `salutation`, `first_name`, `mi`, `last_name`, `title`, `login_id`, `address_id`, `commission_class_id`, `sales_manager_id`, `inside_salesrep_flag`, `delete_flag` |
| `TABPAGE_2.tp_2_dw_2` | — | `contacts_email_address`, `direct_phone`, `cellular`, `direct_fax`, `central_phone_number` |

Gotchas:

- **The key is `contact_id`, not `id`** — even though the underlying column is `contacts.id`.
- **Email is `contacts_email_address` on TABPAGE_2**, not `email_address` on the name tab. (Contrast with the `Address` service, where the field *is* `email_address` — see the [update-supplier-contact recipe](recipes/update-supplier-contact.md).)
- `Status: "New"` is the usual [upsert shape](#upsert-semantics-keyed-rows-insert-when-absent) — an existing `contact_id` updates that record.
- **`login_id` is a separate TABPAGE_1 field and is NOT changed by a name/email edit.** After renaming a rep, their P21 login can still carry the old spelling; changing it is a deliberate, separate decision.
- Retiring a rep is `delete_flag` on TABPAGE_1 of this same service.
- Writes land with `last_maintained_by` = the API user and are captured in the window's audit trail (`TIMESTAMP.timestamp_dw_audittrail`).

*(From [issue #109](https://github.com/mrwuss/p21-api-documentation/issues/109), verified in production 2026-08-11.)*

### Contact Service — Linking a New Contact to an Existing Address

A `Contact` create takes an `address_id`. Set it to an existing address and the new contact belongs to it: no new `address` row. For the customer tested, whose own address is also its ship-to, P21 added the ship-to link itself. Leave it out and P21 creates a new `address` row for the contact alone.

```json
{
  "Name": "Contact",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [{
      "Name": "FORM.contact",
      "Type": "Form",
      "Keys": ["contact_id"],
      "Rows": [{"Edits": [
        {"Name": "first_name", "Value": "Jane"},
        {"Name": "last_name",  "Value": "Smith"},
        {"Name": "address_id", "Value": "100198"}
      ]}]
    }]
  }]
}
```

`contact_id` is keyed but not sent; the new ID comes back in the `FORM.contact` result row.

| Create | `contacts.address_id` | Other rows written |
|---|---|---|
| With `address_id` = a customer's address (also its ship-to) | That address | A `contacts_x_ship_to` row linking the contact to that ship-to (`row_status_flag` `704`) |
| Without `address_id` | A **new** `address` row, named after the contact | None |

*(Verified on play 26.1.5950.0, 2026-10-29, with two throwaway contacts read back over OData. Only `first_name`, `last_name` and `address_id` were sent; no address-validation popup or message came back. Community lead: Pat Merlino and Felipe Maurer, P21WWUG forum.)*

### StrategicPricingLibrary Service — Adding a Price Book at a Position

A price library's books are the `LIST_DETAIL.list_detail` grid, and `sequence_number` sets each book's place. Send the grid as a `List` keyed on `price_book_id`. The definition lists no key for this grid (`KeyFields` is empty), so the key is yours to supply. A row that adds a book carries the ID, the position and `price_book_description`:

```json
{
  "Name": "StrategicPricingLibrary",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {"Name": "FORM.form", "Type": "Form", "Keys": ["price_library_id"],
       "Rows": [{"Edits": [{"Name": "price_library_id", "Value": "ACME_OEM"}]}]},
      {"Name": "LIST_DETAIL.list_detail", "Type": "List", "Keys": ["price_book_id"],
       "Rows": [{"Edits": [
         {"Name": "price_book_id",          "Value": "BOOK-OEM"},
         {"Name": "price_book_description", "Value": "OEM book"},
         {"Name": "sequence_number",        "Value": "0"}
       ]}]}
    ]
  }]
}
```

- **`sequence_number` `0` puts the book first.** It is stored as `1`, and the books already in the library move down by one (`price_book_x_library`, read back over OData).
- A new library needs `type_cd` (a label such as `First Of`; `Column is disabled: company_id` if you send `company_id`) and `description`, and can take its first books in the same transaction.

The same keyed row moves and removes a book. Re-run on play 26.1.6004.0 (2026-11-13) on a throwaway library of three books, with `price_book_x_library` read back over OData after every POST:

| The `LIST_DETAIL.list_detail` row | Result |
|---|---|
| A book not in the library, `sequence_number` `0`, with or without `price_book_description` | `Succeeded: 1`; stored at `1`, the others move down |
| A book already in the library, `price_book_id` + `sequence_number` only | `Succeeded: 1`; the book moves (`0` to first, `2` to second, `3` of three to last) and the others renumber `1`..`n` |
| A book already in the library, with `price_book_description` | `Failed: 1`, `Column is disabled: price_book_description`; nothing written |
| `price_book_id` + `row_status_flag` `Delete` | `Succeeded: 1`; the `price_book_x_library` row is gone and the others renumber `1`..`n` |

- **`price_book_description` is build-dependent on a new row and refused on an existing one.** A row that adds a book with the description succeeds on both builds. Without it, 26.1.5950.0 answered *"This column is required."* and 26.1.6004.0 added the book. Read the library first, and send the description only for a book that is not in it yet.
- **Removing a book deletes the link row.** No soft-deleted `price_book_x_library` row remains, and adding the same book again creates a new row. The same books' links in other libraries, and the `price_book` rows themselves, were unchanged after every POST.
- `row_status_flag` `Delete` on `FORM.form` soft-deletes the library (`price_library.row_status_flag` `700`). Its book links stay, and the same keyed `Delete` rows still remove them afterwards.

*(Verified on play 26.1.5950.0, 2026-10-29, and re-run on play 26.1.6004.0, 2026-11-13, each on a throwaway library. Community lead: P21WWUG forum. Verified by @mrwuss, [#237](https://github.com/mrwuss/p21-api-documentation/issues/237).)*

### User Service — Application Security Settings

The **Application Security** tab of User Maintenance is one grid on the `User` service: `TABPAGE_APPLICATIONSECURITY.tabpage_applicationsecurity`, one row per setting, with `display_name` (the setting's label) and `code_value` (`Yes` or `No`). Send it as a `List` keyed on `display_name`, after the `TABPAGE_1.user_maint` form that names the user:

```json
{
  "Name": "User",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {"Name": "TABPAGE_1.user_maint", "Type": "Form", "Keys": ["user_id"],
       "Rows": [{"Edits": [{"Name": "user_id", "Value": "TESTUSER"}]}]},
      {"Name": "TABPAGE_APPLICATIONSECURITY.tabpage_applicationsecurity",
       "Type": "List", "Keys": ["display_name"],
       "Rows": [{"Edits": [
         {"Name": "display_name", "Value": "Enable RMB Save As"},
         {"Name": "code_value",   "Value": "Yes"}
       ]}]}
    ]
  }]
}
```

Verified on play 26.1.6004.0 (2026-11-13) on a test login. After every POST the user was read back two ways: all 63 settings with `POST /transaction/get`, and the stored rows in `users_x_application_security` over OData.

| The security element you send | Result |
|---|---|
| `Type` `List`, `Keys` `["display_name"]`, the exact label, `code_value` `Yes` | `Succeeded: 1`; that setting reads back `Yes`, the other 62 are unchanged |
| The same row with `code_value` `No` | `Succeeded: 1`; the setting reads back `No` |
| `Type` `List`, `Keys` `[]` | `Failed: 1`, `Column is disabled: display_name`; nothing written |
| `Type` `Form`, `Keys` `["display_name"]` | `Failed: 1`, `Column is disabled: display_name`; nothing written |
| `Type` `List`, `Keys` `["display_name"]`, the label in lower case | `Failed: 1`, `Column is disabled: display_name`; nothing written |

- **`Column is disabled: display_name` means the shape or the label is wrong**, not that the setting is locked. The label only selects the row. Each of the three wrong shapes above returned this error for a setting that the keyed, exact-case row then changed. The full message is `Transaction 1: TABPAGE_APPLICATIONSECURITY.tabpage_applicationsecurity: Error processing data element: tabpage_applicationsecurity : Column is disabled: display_name`.
- **Copy the label, do not type it.** `POST /transaction/get` on any user returns every label on the tab with its current value. The labels are also `application_security.display_name` over OData. The definition agrees with the working shape: `GET /api/v2/definition/User` lists this element as a `List` with `KeyFields` `["display_name"]`.
- **The first save stores a row for every setting.** Before the test the user had 16 rows in `users_x_application_security`; every other setting followed `application_security.default_code_value`. The one-setting POST left 64 rows: one for each of the 63 settings on the tab and one for a setting the tab does not list. Each new row holds that setting's default, so no effective value changed, but those settings no longer follow the default. Setting the value back does not remove the rows.
- **Read-back tables.** `users_x_application_security` holds `users_id`, `application_security_uid` and `code_value` (`1103` Yes, `1104` No). `application_security` holds one row per setting with `display_name` and `default_code_value`. The save stamped the user's `date_last_modified` and `last_maintained_by` (`p21_view_users`) with the time of the POST and the API user.
- **Not tested:** more than one row per POST, and any setting other than `Enable RMB Save As`. The grid also carries the settings that gate API access ([Application Security settings that affect API access](00-Authentication.md#application-security-settings-that-affect-api-access)); none of those was written.

Payload: [`user-application-security.json`](../examples/payloads/json/user-application-security.json).

<!-- tabs -->

```python
"""Set one Application Security setting for a P21 user (User service), then read it back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
USER_ID = "TESTUSER"                      # the P21 user to change (users.id)
SETTING = "Enable RMB Save As"            # the label, exactly as the tab shows it
VALUE = "Yes"                             # "Yes" or "No"
# ---------------------------------------------------------------------------

SECURITY = "TABPAGE_APPLICATIONSECURITY.tabpage_applicationsecurity"


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def setting(client: httpx.Client, ui_server: str) -> str | None:
    """The setting's value as the User window shows it, or None if no row has that label."""
    r = client.post(f"{ui_server}/api/v2/transaction/get", json={
        "ServiceName": "User",
        "TransactionStates": [{"DataElementName": "TABPAGE_1.user_maint",
                               "Keys": [{"Name": "user_id", "Value": USER_ID}]}],
    })
    r.raise_for_status()
    for transaction in r.json().get("Transactions") or []:
        for element in transaction["DataElements"]:
            if element["Name"] != SECURITY:
                continue
            for row in element["Rows"]:
                edits = {e["Name"]: e["Value"] for e in row["Edits"]}
                if edits.get("display_name") == SETTING:
                    return edits.get("code_value")
    return None


payload = {
    "Name": "User",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {"Name": "TABPAGE_1.user_maint", "Type": "Form", "Keys": ["user_id"],
             "Rows": [{"Edits": [{"Name": "user_id", "Value": USER_ID}],
                       "RelativeDateEdits": []}]},
            # A List keyed on display_name. The label selects the row and must
            # match exactly, case included. Any other Type or Keys, or a label
            # that matches no row, fails "Column is disabled: display_name".
            {"Name": SECURITY, "Type": "List", "Keys": ["display_name"],
             "Rows": [{"Edits": [{"Name": "display_name", "Value": SETTING},
                                 {"Name": "code_value", "Value": VALUE}],
                       "RelativeDateEdits": []}]},
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    before = setting(client, ui_server)
    if before is None:
        raise RuntimeError(f"User {USER_ID} has no setting labelled {SETTING!r}")
    print("before:", before)
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Write failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    after = setting(client, ui_server)
    print("after: ", after)
    if after != VALUE:
        raise RuntimeError(f"Read-back is {after!r}, expected {VALUE!r}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string UserId = "TESTUSER";                    // the P21 user to change (users.id)
const string Setting = "Enable RMB Save As";         // the label, exactly as the tab shows it
const string Value = "Yes";                          // "Yes" or "No"
// ---------------------------------------------------------------------------

const string Security = "TABPAGE_APPLICATIONSECURITY.tabpage_applicationsecurity";

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

var payload = new
{
    Name = "User",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                new
                {
                    Name = "TABPAGE_1.user_maint", Type = "Form", Keys = new[] { "user_id" },
                    Rows = new[] { new { Edits = new[] { new { Name = "user_id", Value = UserId } }, RelativeDateEdits = Array.Empty<object>() } },
                },
                // A List keyed on display_name. The label selects the row and must
                // match exactly, case included. Any other Type or Keys, or a label
                // that matches no row, fails "Column is disabled: display_name".
                new
                {
                    Name = Security, Type = "List", Keys = new[] { "display_name" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "display_name", Value = Setting },
                                new { Name = "code_value", Value = Value },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                    },
                },
            },
        },
    },
};

var before = await SettingAsync(client, uiServer)
    ?? throw new InvalidOperationException($"User {UserId} has no setting labelled '{Setting}'");
Console.WriteLine($"before: {before}");
using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Write failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}
var after = await SettingAsync(client, uiServer);
Console.WriteLine($"after:  {after}");
if (after != Value)
{
    throw new InvalidOperationException($"Read-back is '{after}', expected '{Value}'");
}

// The setting's value as the User window shows it, or null if no row has that label.
static async Task<string?> SettingAsync(HttpClient c, string uiServer)
{
    var body = JsonSerializer.Serialize(new
    {
        ServiceName = "User",
        TransactionStates = new[]
        {
            new
            {
                DataElementName = "TABPAGE_1.user_maint",
                Keys = new[] { new { Name = "user_id", Value = UserId } },
            },
        },
    });
    using var r = await c.PostAsync($"{uiServer}/api/v2/transaction/get",
        new StringContent(body, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    if (!d.RootElement.TryGetProperty("Transactions", out var transactions)
        || transactions.ValueKind != JsonValueKind.Array)
    {
        return null;
    }
    foreach (var transaction in transactions.EnumerateArray())
    {
        foreach (var element in transaction.GetProperty("DataElements").EnumerateArray())
        {
            if (element.GetProperty("Name").GetString() != Security)
            {
                continue;
            }
            foreach (var row in element.GetProperty("Rows").EnumerateArray())
            {
                string? label = null, value = null;
                foreach (var edit in row.GetProperty("Edits").EnumerateArray())
                {
                    var name = edit.GetProperty("Name").GetString();
                    if (name == "display_name") { label = edit.GetProperty("Value").GetString(); }
                    if (name == "code_value") { value = edit.GetProperty("Value").GetString(); }
                }
                if (label == Setting)
                {
                    return value;
                }
            }
        }
    }
    return null;
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against the test login, each setting `Enable RMB Save As` to `Yes` and back to `No` and reading it back each time.

*(Verified on play 26.1.6004.0, 2026-11-13. Community lead: P21WWUG forum, reported on 2025.1.5595. Verified by @mrwuss, [#237](https://github.com/mrwuss/p21-api-documentation/issues/237).)*

### Contact Service — Phone Numbers

A contact's phone numbers are not on the contact's main form. The `Contact` service splits them out:

| Element | Keys | Phone fields | Bound to |
|---|---|---|---|
| `FORM.contact` | `["contact_id"]` | none | `contacts` (name, `address_id`, email, `delete_flag`) |
| `PHONE.phone` | `[]` | `direct_phone`, `phone_ext`, `direct_fax`, `fax_ext`, `cellular`, `cellular_ext`, `beeper`, `direct_watts_number` | `contacts` |
| `PHONE.phone` | `[]` | `central_phone_number`, `central_fax_number`, `central_watts_number` | **`address`**, the company's row, shared by all its contacts |
| `PERSONAL_INFO.personal_info` | `[]` | `home_phone`, `home_fax` | `contacts` |

Verified on play 26.1.6004.0 (November 2026) on a contact created for the test, with `contacts` read back over OData after every POST:

| What you send | Result |
|---|---|
| `direct_phone` on **`FORM.contact`** | `Failed: 1`, `Column is disabled: direct_phone` |
| `FORM.contact` (`contact_id`) + `PHONE.phone` (`direct_phone`) | `Succeeded: 1`; `contacts.direct_phone` updated |
| `PHONE.phone` with `cellular` | `contacts.cellular` updated; `direct_phone` unchanged |
| A new contact: `FORM.contact` (`first_name`, `last_name`, `address_id`, no `contact_id`) + `PHONE.phone` in the same POST | created with the phone; the new `contact_id` comes back on `FORM.contact` |
| `FORM.contact` `delete_flag` `ON` | `contacts.delete_flag` `Y` |

- **`Column is disabled: direct_phone` means the wrong element**, not a field you cannot write. Move the field to `PHONE.phone`.
- **Leave `central_phone_number` out** unless you mean to change the company's main number: the definition binds it to `address.central_phone_number`. It was not written in this test. To change a supplier's or customer's central number on purpose, see [the update-supplier-contact recipe](recipes/update-supplier-contact.md).
- The value is stored as sent (`555-555-0101` read back as `555-555-0101`).

Payload: [`contact-phone.json`](../examples/payloads/json/contact-phone.json).

<!-- tabs -->

```python
"""Set a contact's direct phone and cell number (Contact service, PHONE.phone), then read them back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
CONTACT_ID = "300"                        # contacts.id
PHONES = {"direct_phone": "555-555-0100", "cellular": "555-555-0199"}  # contacts columns only
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def get_ui_server(client: httpx.Client, token: str) -> str:
    """Transaction and Interactive calls go to the UI server, not BASE_URL."""
    r = client.get(
        f"{BASE_URL}/api/ui/router/v1/?urlType=external",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    r.raise_for_status()
    try:
        return r.json()["Url"].rstrip("/")
    except (ValueError, KeyError):
        match = re.search(r"<Url>([^<]+)</Url>", r.text)
        if not match:
            raise ValueError(f"No Url in response: {r.text[:200]}") from None
        return match.group(1).rstrip("/")


def contact(client: httpx.Client) -> list[dict]:
    """The contact's phone columns over OData."""
    r = client.get(f"{BASE_URL}/odataservice/odata/table/contacts",
                   params={"$filter": f"id eq '{CONTACT_ID}'",
                           "$select": "id,direct_phone,phone_ext,cellular,cellular_ext"})
    r.raise_for_status()
    return r.json()["value"]


payload = {
    "Name": "Contact",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {"Name": "FORM.contact", "Type": "Form", "Keys": ["contact_id"],
             "Rows": [{"Edits": [{"Name": "contact_id", "Value": CONTACT_ID}],
                       "RelativeDateEdits": []}]},
            # Phone fields live on PHONE.phone. Sent on FORM.contact they fail
            # "Column is disabled: direct_phone". Leave central_phone_number out:
            # it is the company's address.central_phone_number, not the contact's.
            {"Name": "PHONE.phone", "Type": "Form", "Keys": [],
             "Rows": [{"Edits": [{"Name": n, "Value": v} for n, v in PHONES.items()],
                       "RelativeDateEdits": []}]},
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    print("before:", contact(client))
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Write failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    print("after: ", contact(client))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string ContactId = "300";                      // contacts.id
const string DirectPhone = "555-555-0100";           // contacts.direct_phone
const string Cellular = "555-555-0199";              // contacts.cellular
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(
    new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
var uiServer = await GetUiServerAsync(client, token);
client.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

var payload = new
{
    Name = "Contact",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new object[]
            {
                new
                {
                    Name = "FORM.contact", Type = "Form", Keys = new[] { "contact_id" },
                    Rows = new[] { new { Edits = new[] { new { Name = "contact_id", Value = ContactId } }, RelativeDateEdits = Array.Empty<object>() } },
                },
                // Phone fields live on PHONE.phone. Sent on FORM.contact they fail
                // "Column is disabled: direct_phone". Leave central_phone_number out:
                // it is the company's address.central_phone_number, not the contact's.
                new
                {
                    Name = "PHONE.phone", Type = "Form", Keys = Array.Empty<string>(),
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "direct_phone", Value = DirectPhone },
                                new { Name = "cellular", Value = Cellular },
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                    },
                },
            },
        },
    },
};

Console.WriteLine($"before: {await ContactAsync(client)}");
using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Write failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}
Console.WriteLine($"after:  {await ContactAsync(client)}");

// The contact's phone columns over OData.
static async Task<string> ContactAsync(HttpClient c)
{
    using var r = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/contacts?$select=id,direct_phone,phone_ext,cellular,cellular_ext&$filter=" +
        Uri.EscapeDataString($"id eq '{ContactId}'"));
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").ToString();
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Transaction and Interactive calls go to the UI server, not BaseUrl.
static async Task<string> GetUiServerAsync(HttpClient c, string token)
{
    using var q = new HttpRequestMessage(
        HttpMethod.Get, $"{BaseUrl}/api/ui/router/v1/?urlType=external");
    q.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
    using var r = await c.SendAsync(q);
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "Url").TrimEnd('/');
}

// Some middleware answers these two endpoints in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }

    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on play 26.1.6004.0 against the test contact, each changing `direct_phone` and `cellular` and reading them back; the contact was soft-deleted afterwards.

*Verified by @mrwuss* ([#265](https://github.com/mrwuss/p21-api-documentation/issues/265)).

### ItemDefaults Service — Per-Location Item Defaults

The `ItemDefaults` service is the **Item Defaults Maintenance** window (Inventory > Inventory Management > System), business object `inventory_defaults`, keyed on `company_id` + `location_id`. `Status: "New"` creates the per-company/location defaults record that new `inv_loc` rows inherit — GL accounts, replenishment location/method, discount groups, tax group, units, stockable/buy/make flags. Verified in Play and production (2026-08-14).

**Why you care:** a location without an `inventory_defaults` row breaks downstream flows — Inventory REST location-appends demand explicit GL (`Required value missing for Revenue Account`, see [11 § Location-Append & Update Gotchas](11-Inventory-REST-API.md#location-append-update-gotchas-verified-at-scale)), and new `inv_loc` rows land with `replenishment_location = NULL`. Creating a brand-new item at such a location fails the same way — see [11 § GL accounts when the location has no defaults](11-Inventory-REST-API.md#gl-accounts-when-the-location-has-no-defaults). Create the defaults row first and these problems disappear. The row's discount groups also matter: a location appended to an existing item takes its discount groups from these defaults, not from the item's other locations ([11 § Location-Append & Update Gotchas](11-Inventory-REST-API.md#location-append-update-gotchas-verified-at-scale), item 7).

Element map (from `GET /api/v2/definition/ItemDefaults`):

| Data element | Keys | Carries |
|---|---|---|
| `TABPAGE_1.tp_1_dw_1` (Form) | `company_id`, `location_id` | general: `tax_group_id`, `sales_discount_group_id`, `purchase_discount_group_id`, `unit_id`/`unit_size` (sales pricing unit), `default_base_unit`, `stockable`/`buy`/`make` (ON/OFF), `track_bins`… |
| `TABPAGE_2.tp_2_dw_2` (Form) | — | GL: `asset_account_no`, `revenue_account_no`, `cos_account_no` |
| `TABPAGE_3.tp_3_dw_3` (Form) | `company_id`, `location_id` | replenishment: `replenishment_location_id`, `replenishment_method` (e.g. `"Min/Max"`), `price_unit_id`/`price_unit_size` (purchase pricing unit) |

> **Gotcha — the pricing units are required.** `unit_id`/`unit_size` on TABPAGE_1 and `price_unit_id`/`price_unit_size` on TABPAGE_3 must be sent — omitting them fails the whole transaction with `'Sales Pricing Unit' is a required column`, even though the window shows them as ordinary defaults. Send e.g. `EA` / `1`.

*(From [issue #111](https://github.com/mrwuss/p21-api-documentation/issues/111), verified 2026-08-14.)*

### InventoryCostEdit Service — Changing an Item's Average Cost

The `InventoryCostEdit` service is the **Edit Inventory Cost** window. It sets `inv_loc.moving_average_cost` for one item at one location and posts the value difference to the GL. It is a clean Transaction API case: one POST per item, no popups.

> Payload shape only. Full runnable version: [recipe: inventory-cost-edit](recipes/inventory-cost-edit.md).

```json
{
  "Name": "InventoryCostEdit", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "QUERY.query", "Type": "List", "Keys": ["location_id", "item_id"],
      "Rows": [{ "Edits": [
        {"Name": "location_id", "Value": "10"},
        {"Name": "item_id",     "Value": "WIDGET-001"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "FORM.form", "Type": "Form", "Keys": ["location_id", "item_id"],
      "Rows": [{ "Edits": [
        {"Name": "location_id", "Value": "10"},
        {"Name": "item_id",     "Value": "WIDGET-001"},
        {"Name": "new_cost",    "Value": "0.02"}
      ], "RelativeDateEdits": [] }] },
    { "Name": "FORM.account", "Type": "Form", "Keys": ["account_no"],
      "Rows": [{ "Edits": [
        {"Name": "account_no",      "Value": "1111100"},
        {"Name": "year_for_period", "Value": "2026"},
        {"Name": "period",          "Value": "12"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

| Element | What it does |
|---|---|
| `QUERY.query` (List) | Selects the item/location row, keyed `location_id` + `item_id` |
| `FORM.form` (Form) | Same keys; carries **`new_cost`** |
| `FORM.account` (Form) | The offset GL account plus the posting period: **`account_no`**, **`year_for_period`**, **`period`** — all three required |

**Gotchas:**

- **`account_no` is the stored form, without the dash.** The window displays the account as `11111-00`; send `1111100`. The dashed form fails *"A valid GL account must be entered"* and nothing posts.
- **Send `year_for_period` before `period`.** The window validates the period against the year already in the form (a default year), so period-first fails *"Period 12, Year 2000 have not been setup for company …"*.
- `period` / `year_for_period` are **fiscal**, not calendar. A stray period-0 value fails *"Period has no value or is zero"*.
- Skip items already at the target cost and items with no `inv_loc` row at the location before you post.

**What it writes — and what it doesn't:**

- `inv_loc.moving_average_cost` changes (`last_maintained_by` = the API user) and one `audit_trail` row is written (`column_changed = 'moving_average_cost'`).
- A GL pair under journal **`IC`**, description `Cost Edit - <old> TO <new>`: `qty_on_hand × (new − old)` to the inventory account and the same amount with the opposite sign to the offset account you sent. Sub-cent rounding posts to a separate rounding account.
- **No `inv_tran` row and no `inv_adj` row.** The cost edit is invisible to the inventory transaction tables; `audit_trail` and the GL are its only history. The `inv_cost_edit` table stays empty.
- The GL shape is identical to the same edit made by hand in the window.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — verified on play (about a thousand items in one run, GL reconciled per item to the cent) and on production, September 2026. **Re-run here** with stock on hand on play 26.1.5950.0, 2026-10-10: a throwaway item was given 10 units at one location with an `InventoryAdjustment`, then the Python repo file moved its cost from 0.00 to 1.00 and the C# repo file from 1.00 to 0.50. Each run posted one `IC` GL pair in the period sent, described `Cost Edit - <old> TO <new>`: +10.00 to the inventory account and −10.00 to the offset account, then −5.00 and +5.00. Each wrote one `audit_trail` row with the old and new cost and no `inv_tran` row (the item's only `inv_tran` row is the adjustment's `IA`), and `inv_cost_edit` stayed empty. The amounts were whole cents, so the rounding account was not exercised. The `account_no`, period-order and period-zero failures, the rounding account and the equivalence with a hand edit in the window rest on the original report. Runnable: [recipe: inventory-cost-edit](recipes/inventory-cost-edit.md).

### Item Merge and Customer Merge (`m_itemmerge`, `m_customermerge`)

Item Merge and Customer Merge run through `POST /api/v2/transaction` as the hidden menu services **`m_itemmerge`** and **`m_customermerge`**. Neither appears in `GET /api/v2/services`, but both return a definition from `GET /api/v2/definition/{name}` and run end to end. A merge is one-way: the source record is soft-deleted and its history is moved, rewritten, or deleted as the lists below describe. Test on a non-production tenant first, and resolve both IDs yourself before every call.

> Runnable: [`item_customer_merge.py`](../examples/python/recipes/item_customer_merge.py) · [`ItemCustomerMerge.cs`](../examples/csharp/Recipes/ItemCustomerMerge.cs) (Recipes menu 25) · payloads [`item-merge.json`](../examples/payloads/json/item-merge.json), [`customer-merge.json`](../examples/payloads/json/customer-merge.json). Before posting, both resolve each ID **exactly** against a live record (`delete_flag = 'N'`) and refuse a merged-away or alternate-code ID; afterwards they decide success from the read-back — the source's `delete_flag`, `item_merge_audit` / `customer_merge_audit`, and for items the new `alternate_code` row — never from the customer merge's `Summary`.

Discovery notes:

- `window_x_menu` maps `m_inv_frame/m_system/m_itemmerge` to the window `w_item_merge_maint`. Customer merge has no menu row; `m_customermerge` answers `/definition` anyway.
- `ItemMerge`, `CustomerMerge`, `m_customeridchange`, and `CustomerIDEdit` return the unavailable-window HTTP 500.
- `ItemIDEdit` (menu alias `m_5`) is the separate **Item ID Change** window (`item_id`, `proposed_item_id`), and it is listed in `/services`.

#### Item merge payload

`FORM.form`, keyed on `source_item_id` and `target_item_id`. The source is merged **into** the target, and the target survives:

```json
{
  "Name": "m_itemmerge",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [{
      "Name": "FORM.form", "Type": "Form",
      "Keys": ["source_item_id", "target_item_id"],
      "Rows": [{ "Edits": [
        {"Name": "source_item_id",         "Value": "ITEM-002"},
        {"Name": "target_item_id",         "Value": "ITEM-001"},
        {"Name": "create_alt_code_flag",   "Value": "ON"},
        {"Name": "keep_restrictions_flag", "Value": "OFF"},
        {"Name": "schedule_merge_flag",    "Value": "OFF"}
      ] }]
    }]
  }]
}
```

`create_alt_code_flag = ON` makes the source item ID an alternate code on the target. Read [Merged item IDs resolve through alternate codes](#merged-item-ids-resolve-through-alternate-codes) before you use it.

#### Customer merge payload

`FORM.form`, keyed on `source_customer_id` and `target_customer_id`:

```json
{
  "Name": "m_customermerge",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [{
      "Name": "FORM.form", "Type": "Form",
      "Keys": ["source_customer_id", "target_customer_id"],
      "Rows": [{ "Edits": [
        {"Name": "company_id",          "Value": "ACME"},
        {"Name": "source_customer_id",  "Value": "CUST-101"},
        {"Name": "target_customer_id",  "Value": "CUST-100"},
        {"Name": "credit_limit_type",   "Value": "Use Highest Credit Limit"},
        {"Name": "keep_cust_as_shipto", "Value": "ON"}
      ] }]
    }]
  }]
}
```

`credit_limit_type` takes `Use Highest Credit Limit` or `Keep the Target Customer Credit Limit` (stored as `H` / `K` in `temp_customer_merge`). For `keep_cust_as_shipto`, see [What a customer merge does to history](#what-a-customer-merge-does-to-history).

#### Merge responses and errors

| Case | Result |
|---|---|
| Item: source does not exist | `Failed`: `Invalid item ID. DataElement: form, Column: source_item_id` |
| Item: source and target are the same | `Failed`: `Source Item ID and Target Item ID cannot be the same.` |
| Item: `target_item_id` omitted | ⚠️ **`Succeeded: 1` and nothing happens** — a silent no-op |
| Item: either item has a bill of materials | `Failed`: `Unable to merge item X into Y. Reasons: Assembly items cannot be merged.` |
| Item: the two items carry different GL accounts at a shared location | The same message, with `Asset / Revenue / COS Account is set differently for each item at location <location_id>`. Every reason is listed in one message |
| Item: `schedule_merge_flag = ON` | `Failed`: `To schedule an Item Merge, the Item Merge Schedule task must be active...` (the task was inactive on the test tenant) |
| Item: `create_alt_code_flag = "Y"` | Accepted and treated as `ON` |
| Item: success | `Succeeded: 1`, no messages; 6–22 seconds per merge |
| Customer: an ID that does not exist or was already merged | `Failed`: `Invalid customer ID.` |
| Customer: source and target are the same | `Failed`: `Target Customer and Source Customer cannot be the same.` |
| Customer: a `credit_limit_type` that is not one of the two labels | `Failed`: `Invalid credit_limit_type value: Highest` |
| Customer: `company_id` omitted | The merge runs with the default company |
| Customer: **every successful merge** | ⚠️ **`Failed: 1`** with `History is not available for w_customer_merge_maint window` — **but the merge is committed** |

> ⚠️ **A customer merge reports failure when it succeeds.** Every successful `m_customermerge` call returned `Failed: 1` with the `History is not available` message, and every one of them was committed: `customer_merge_audit` shows `Merge was Successful.` Decide success from `customer_merge_audit` and the source customer's `delete_flag`, never from `Summary`. Do not treat that message as a reason to retry: the source is already merged, so a retry fails with `Invalid customer ID.`

#### Merged item IDs resolve through alternate codes

With `create_alt_code_flag = ON`, the source item ID becomes an alternate code on the target, and **both ID fields resolve alternate codes**. A later request that names an already-merged item acts on whichever live item now holds that code, and still reports success:

| Request | What actually ran |
|---|---|
| `ITEM-003` into `ITEM-002`, where `ITEM-002` was already merged into `ITEM-001` | `ITEM-003` into `ITEM-001` |
| `ITEM-002` into `ITEM-004`, where `ITEM-002` was already merged into `ITEM-001` | **`ITEM-001` into `ITEM-004`** — a different, live item and its whole history were merged away |

`item_merge_audit` records the resolved IDs, not the ones you sent. Before every call, resolve both IDs against `inv_mast.item_id` exactly, with `delete_flag = 'N'`, and do not post when either one is not a live item ID. This matters most in a batch, where an earlier merge can turn a later row's ID into an alternate code. Customer merge does not have this problem: a merged customer ID is rejected.

#### What an item merge does to history

Measured by comparing row counts and sums before and after, across every table keyed on `inv_mast_uid` or `item_id`:

- **Source item.** Kept as a soft delete: `delete_flag = 'Y'`, `item_desc` = `Item Merged.  See Extended Description.`, `extended_desc` = `Item X was successfully merged into Item Y.`, `last_maintained_by = 'P21_INV_MAST_MERGE'`. The original descriptions survive only in `audit_trail`.
- **Re-pointed intact** (counts and sums reconcile exactly): `invoice_line`, `oe_line`, `po_line`, `apinv_line`, `vendor_invoice_line`, `inventory_receipts_line`, `inv_tran`, `inv_adj_line`, `prod_order_line_component`, production and order pick tickets, transfer lines, `average_inventory_value`, `inventory_value_items_history`, `item_lead_time`, `job_price_line`, `price_page` / `price_page_item`, `inv_sub`, `inv_xref`, `alternate_code`, `assembly_line` components, `item_id_change_history`.
- **Item ID text.** `invoice_line.item_id` and `invoice_line_taxes.item_id` are **rewritten** to the target ID. `apinv_line.item_id` and `vendor_invoice_line.item_id` keep the old text.
- **New `inv_tran` rows.** One `trans_type = 'IM'` row per location, quantity 0, with `document_no` set to the merge run.
- **`inv_loc`.** Shared locations are combined: quantity on hand is summed and moving-average cost is quantity-weighted. Source-only locations move with their product group and cost; a location with zero on hand has its moving-average cost reset to 0. The target can end up with different product groups at different locations.
- **`inv_period_usage`.** Total usage, hits, and orders are summed per location and period. **`inv_period_usage_this_location` is nulled on every source row**, and `inv_loc.average_monthly_usage` is not carried over.
- **Deleted, not moved:** source `inventory_supplier` rows for suppliers the target already has (the source's supplier part number is lost); `inv_bin` at shared locations; **`inv_tran_bin_detail` at shared locations** (part of the bin history; net quantity unchanged); `item_uom`; `item_service`; `inv_mast_trade`; `inv_mast_strategic_pricing`; `inv_period_usage_temp`.
- **Restated, not added:** `inventory_value_items_list_company_period` is restated for the combined item.
- **Customer part numbers can duplicate:** one customer can end up with two `their_item_id` values for the same item.

#### What a customer merge does to history

- **Source customer.** Soft-deleted (`delete_flag = 'Y'`, maintained by `P21_CUSTOMER_MERGE`); the name is kept. The credit-limit option is honored and `credit_limit_used` is recomputed.
- **Re-pointed intact:** `invoice_hdr` (open AR included), `ar_receipts_detail`, `oe_hdr` (orders and quotes), contacts, `oe_contacts_customer`, `customer_notepad`, `inv_xref`, `ship_to` (every ship-to other than the source's own address), `job_price_customer_shipto`, `customer_call`, `custom_column_data_customer`, `payment_account_x_contact`. `invoice_hdr.salesrep_id` is unchanged.
- **Combined per period, sums preserved:** `customer_order_history` and its daily table.
- **`customer_credit_history` (monthly) loses columns.** Only `amount_paid` and `invoiced_cost` are summed; the source's `invoiced_commission_cost`, `invoiced_other_cost`, and `avg_fast_slow_days_amount_paid` are dropped. `customer_x_shipto_credit_history_daily` is only partly re-pointed.
- **Deleted, not moved:** source `customer_salesrep` rows (a rep the target lacks is lost), `price_library_x_cust_x_cmpy` (**the source's price library is dropped**), `customer_edi_setting`, `customer_strategic_pricing`.
- **`keep_cust_as_shipto`.** With `ON`, the source's own address moves under the target as a ship-to and nothing is re-pointed. With `OFF`, the source's own ship-to is soft-deleted and **every order and invoice that shipped to it is re-pointed to the target's own address ID**: `oe_hdr.address_id`, `invoice_hdr.ship_to_id` and `corp_address_id`, `commission_run.ship_to_id`, and contract ship-to links. The `ship2_*` / `bill2_*` text on those headers is kept, and `audit_trail` logs each `oe_hdr.address_id` change.
- **Site-custom tables** keyed on `customer_id` are not touched.

#### Merge audit surfaces

Read these to confirm what a merge did: `item_merge_audit`, `temp_inv_mast_merge`, `scheduled_inv_mast_merge`, `customer_merge_audit`, `temp_customer_merge`, and `audit_trail` (`source_area_cd` 1314 and 1327 for item merges). The stored procedures behind both windows (`p21_merge_items*`, `p21_merge_inv_mast_records_mult_app`, `p21_merge_customers_app`, `p21_merge_mult_customers`) exist, but reading their source needs `VIEW DEFINITION`.

> **Credit:** *@mrwuss* — verified on play 26.1, September 2026: successful item and customer merges plus every error case above, each with before-and-after row counts and sums ([#168](https://github.com/mrwuss/p21-api-documentation/issues/168)). The alternate-code resolution was found through two merges that ran on items other than the ones named. **Examples run here:** Python and C# on play 26.1.5950.0, 2026-10-10, each merging one throwaway item into another and one throwaway customer into another, all four created for the run. Each item merge returned `Succeeded: 1` (the whole Python run took about 11 seconds) and read back as described (source `delete_flag = 'Y'` with the *Item Merged* description, an `item_merge_audit` row *Successfully merged*, and the source ID as an `alternate_code` on the target). Each customer merge returned `Failed: 1` with the `History is not available` message and read back as committed (`customer_merge_audit` *Merge was Successful.*, source `delete_flag = 'Y'`).

## PDF Report Generation

The Transaction API includes a dedicated endpoint for generating PDF documents -- purchase orders, pick tickets, and other printable reports. The endpoint returns the rendered PDF as a base64-encoded string in the response body.

**Endpoint:** `POST {ui_server}/api/v2/process/pdfreport`

> **Wrong-endpoint trap:** `POST /api/v2/transaction` *accepts* an `m_*` report payload and returns `Succeeded` — but **emits nothing**. A report is a process, not a record edit; it must go to `POST /api/v2/process/pdfreport`. (Credit: [Alex Westemeier](https://github.com/AWestemeier) — "this was the single biggest gotcha.")

### Verified Report Services

| Service Name | Report Type |
|-------------|-------------|
| `m_reprintpurchaseorders` | Purchase Order reprints |
| `m_reprintpicktickets` | Pick Ticket reprints |
| `m_picktickets` | Pick ticket generation — **creates** the pick ticket record and returns its PDF (see [worked example below](#example-generate-a-production-order-pick-ticket-m_picktickets)) |

> **Discovery:** The `m_*` report services are **hidden from `GET /api/v2/services`** — that endpoint lists only the transaction business objects (299 on a 25.2 test system), and `?type=report` returns an empty list (verified live; `?type=window` returns the same transaction list, other `?type=` values return HTTP 400 `"Service Type is invalid."`). The report services are still fully callable: `GET /api/v2/definition/{service_name}` and `GET /api/v2/defaults/{service_name}` both work for them. To discover callable report names, probe the definition endpoint directly, or pull candidate names from the `window_x_menu` table — the callable service name is the last `/`-segment of `menu_name`:
>
> ```sql
> SELECT DISTINCT RIGHT(menu_name, CHARINDEX('/', REVERSE(menu_name) + '/') - 1) AS callable_name
> FROM window_x_menu
> WHERE menu_name LIKE 'm[_]%';
> ```
>
> Probe each candidate with `GET /api/v2/definition/{name}` — the ones that return 200 are callable. On a 25.2 test system this yields ~157 callable report services, including `m_picktickets`, `m_reprintpicktickets`, `m_productionorders`, `m_orderacknowledgements`, `m_invoices`, `m_packinglists`, and `m_customerstatements`.
>
> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) identified that report services are hidden from the services list and worked out the `window_x_menu` discovery path.

> **Third discovery path — ask P21 for the window name.** If you can open the report in the desktop client, you don't need to probe for its name at all: **right-click any field in the report window and choose *SQL Help***, which names the window (the `m_*` string) along with the field you clicked. Feed that name to `definition`/`defaults` for the field list, or straight to `pdfreport`. Because report windows carry only a handful of criteria fields, reading the criteria names out of SQL Help is often faster than pulling the whole definition — unlike a transaction window such as Order, where hand-collecting field names is not practical. *(Community session, Felipe Maurer, 2026.)*

**Report windows are still windows.** The endpoint runs the same PowerBuilder report window a user runs, with the same gates:

- **The API user needs access to that report window.** No permission, no report.
- **DynaChange data-change rules apply.** Sites commonly restrict these windows — capping date ranges so nobody runs a report wide open, for instance — and a `pdfreport` call hits those same restrictions. That is usually what you want; it also means a payload that works for one user can fail for another.
- **A wide-open report can run for days.** Criteria that would be reckless in the client are equally reckless here: an unbounded inventory-valuation run has been reported executing for three days before exhausting server memory. **Cancelling the HTTP request does not stop it** — the server keeps generating until it finishes or dies. Bound your criteria before the first call, and test new report payloads against a narrow date/company range. *(Community session, Felipe Maurer, 2026.)*

### Request Structure

The payload follows the standard TransactionSet format. Report-specific criteria go in the DataElement's `Edits` array:

> Payload shape only. Full runnable version: [Example: Generate and Save a PO Reprint](#example-generate-and-save-a-po-reprint).

```json
{
    "Name": "m_reprintpurchaseorders",
    "Transactions": [{
        "DataElements": [{
            "Keys": [],
            "Name": "TABPAGE_1.poreportcriteriadw",
            "Rows": [{
                "Edits": [
                    {"Name": "company_id", "Value": "ACME"},
                    {"Name": "beg_po_no", "Value": "500100"},
                    {"Name": "end_po_no", "Value": "500100"},
                    {"Name": "reprint_flag", "Value": "<po_hdr.printed: Y or N>"}
                ]
            }],
            "Type": "Form"
        }],
        "Status": "New"
    }],
    "UseCodeValues": false
}
```

Constants that apply to every report payload: `Status` is `"New"` — the [same rule as every Transaction API payload](#status-new-is-the-only-value-the-enum-accepts) — `Type` is `"Form"`, and the DataElement carries `Keys: []`. Get the criteria field names from `GET /api/v2/definition/{service_name}` and default values from `GET /api/v2/defaults/{service_name}`.

#### The DataElement name comes from the definition, not from `TABPAGE_1`

The DataElement `Name` is the window's tab page and datawindow control joined by a dot, and report windows do not share one. The print-a-form windows use a `TABPAGE_1.*` name, but the report windows that render a Crystal report name their criteria element `CRITERIA.criteria` and add a `REPORT.report` list. A copied `TABPAGE_1.tp_1_dw_1` sent to one of those returns an **empty HTTP 500 at once**, with nothing that names the element. Read the name from `DataElementDefinitions[].Name` in `GET /api/v2/definition/{service_name}`, or copy it from the `Template` in the same response.

Element names read from `GET /api/v2/definition/{service_name}` for each service:

| Service | Criteria DataElement | Other elements in the definition |
|---|---|---|
| `m_unvoucheredpos` | `CRITERIA.criteria` | `REPORT.report` (List) |
| `m_vendorinvoicereport` | `CRITERIA.criteria` | `REPORT.report` (List) |
| `m_reprintpurchaseorders` | `TABPAGE_1.poreportcriteriadw` | `TIMESTAMP.timestamp` |
| `m_reprintpicktickets`, `m_orderacknowledgements`, `m_productionorders` | `TABPAGE_1.tp_1_dw_1` | `TIMESTAMP.timestamp` |
| `m_invoices`, `m_packinglists` | `TABPAGE_1.tp_1_dw_1` | `TABPAGE_2.*` (errors), `REPRINTINVOICESELECTIONTABPG.reprintinvoiceselection` |

On `m_unvoucheredpos` the name was matched without regard to case: `criteria.criteria` and `CRITERIA.criteria` returned the same report. Only the criteria element is needed. This payload returned an `UnvoucheredPOReport_*.pdf` for one PO:

```json
{
    "Name": "m_unvoucheredpos",
    "UseCodeValues": false,
    "Transactions": [{
        "Status": "New",
        "DataElements": [{
            "Keys": [],
            "Name": "CRITERIA.criteria",
            "Type": "Form",
            "Rows": [{
                "Edits": [
                    {"Name": "include", "Value": "All POs"},
                    {"Name": "include_unvouched_returns", "Value": "Yes"},
                    {"Name": "beg_po_no", "Value": "500100"},
                    {"Name": "end_po_no", "Value": "500100"}
                ]
            }]
        }]
    }]
}
```

`include` (*All POs*, *Inventory POs Only*, *Requisition POs Only*) and `include_unvouched_returns` (*Yes*, *No*, *Only*) are labels, so the payload keeps `UseCodeValues: false`. The window's `company_id` came from its defaults and was not sent. Bound the PO or receipt-date range, as the [wide-open report warning](#pdf-report-generation) above advises; the verification run used a single PO.

*(User feedback, sender not named; verified on play 26.1.5950.0, 2026-10-29. The report said a one-tab report window repeats its tab name. `m_unvoucheredpos` has two tabs, so the element name follows the kind of report window, not the number of tabs.)*

> **`UseCodeValues` requirements vary per report service.** `m_reprintpurchaseorders` works with `UseCodeValues: false` (as above), but a production-order `m_picktickets` run **requires `UseCodeValues: true` with code values** — e.g. `create_pick_ticket_type` must be the code `"P"`; the display label `"Production Order"` is rejected, and `UseCodeValues: false` returns HTTP 500. A sales-order run of the same service is the reverse: the label `"Sales Order"` with `UseCodeValues: false` works, and `true` with `"S"` or `"O"` returned an empty HTTP 500 (play 26.1.5950.0, 2026-10-17). When a report errors on seemingly-correct criteria, try the other setting: `UseCodeValues: true` with the code values from the service's definition (`ValidValues`), or `false` with the labels.

#### `m_invoices`: `reprint_flag`, the API print flag and the ship date range

The invoice print window runs in two modes, chosen by `reprint_flag`, and has a criteria field just for API callers, `allow_api_to_print_and_reprint_invoice` (default `N`). Verified on a test tenant, 26.1.6004.0 (November 2026), with `invoice_hdr` read back over OData after every call:

| Invoice (`invoice_hdr.printed`) | `reprint_flag` | `allow_api_to_print_and_reprint_invoice` | Result | Print status after |
|---|---|---|---|---|
| `Y` | `ON` | `Y`, `N` or omitted | PDF | Unchanged |
| `Y` | `OFF` | `Y` | HTTP 400, *No records to print for this range.* | Unchanged |
| `N` | `ON` | `Y` | PDF | Unchanged: the invoice stays unprinted |
| `N` | `ON` | `N` or omitted | HTTP 400, *No records to print for this range.* | Unchanged |
| `N` | `OFF` | `Y` or omitted | PDF | **Printed**: `printed` and `print_flag` `N` → `Y`; `printed_date` and `print_date` set to the time of the call |

- **`ON` is reprint mode and never changes the print status.** With the API flag `Y` it also renders an invoice that has not printed, which gives you a copy without marking it printed. The PDF carries no reprint marking.
- **`OFF` is a first print.** It renders only never-printed invoices and marks them printed. `date_last_modified` and `last_maintained_by` did not change.
- **The API flag matters only for `ON` on an unprinted invoice.** On 26.1.5950.0 (2026-10-29) a call without it was recorded as an empty HTTP 500; the print state of those invoices was not recorded, so whether that was the same rule is not known.
- **`dt_beg_date2` / `dt_end_date2` are the window's *Ship Date* range**, and the invoice's `ship_date` must fall inside it even when you name one invoice. A range that ended 12 days before the ship date was the same HTTP 400. Without the pair the window's default range applies: on 2026-11-18 `GET /api/v2/defaults/m_invoices` ended it at the end of that day, but on 2026-10-29 it ended six days earlier, which refused every newer invoice. Send a wide pair; ISO (`1900-01-01T00:00:00`) and `MM/DD/YYYY` were both accepted.
- **A credit memo for a rebill** (`invoice_hdr.source_type_cd` `2638`) is the same HTTP 400 unless the request sends `include_rebill_credits` `ON`, whose default is `OFF`.
- **A missing invoice is the same HTTP 400.** The refusal is `{"ErrorMessage": "Unexpected results generating document request from criteria. --> Messages returned during document request processing: <No records to print for this range. ..."}`. Read the invoice over OData first, so the refusal means only a mismatch.

The program below saves an invoice as a PDF in reprint mode and reads the print status back:

<!-- tabs -->

```python
"""Save an invoice as a PDF without changing its print status, and prove it by reading it back."""
import base64
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"
INVOICE_NO = "2001234"                    # invoice_hdr.invoice_no (text: quote it in OData)
# ---------------------------------------------------------------------------

STATUS = "invoice_no,printed,print_flag,printed_date,print_date"


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
    r = client.post(
        f"{BASE_URL}/api/security/token/v2",
        json={"username": USERNAME, "password": PASSWORD},
        headers={"Accept": "application/json"},
    )
    r.raise_for_status()
    try:
        return r.json()["AccessToken"]
    except (ValueError, KeyError):
        match = re.search(r"<AccessToken>([^<]+)</AccessToken>", r.text)
        if not match:
            raise ValueError(f"No AccessToken in response: {r.text[:200]}") from None
        return match.group(1)


def print_status(client: httpx.Client) -> dict:
    r = client.get(f"{BASE_URL}/odataservice/odata/table/invoice_hdr",
                   params={"$filter": f"invoice_no eq '{INVOICE_NO}'", "$select": STATUS})
    r.raise_for_status()
    rows = r.json()["value"]
    if not rows:
        raise SystemExit(f"invoice {INVOICE_NO} not found")
    return rows[0]


with httpx.Client(verify=VERIFY_SSL, timeout=120) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    ui = client.get(f"{BASE_URL}/api/ui/router/v1/?urlType=external").json()["Url"].rstrip("/")

    before = print_status(client)
    edits = {
        "company_id": COMPANY_ID,
        "invoice_no": INVOICE_NO,
        "invoice_no2": INVOICE_NO,
        "dt_beg_date2": "1900-01-01T00:00:00",   # the window's ship date range: cover the invoice
        "dt_end_date2": "2099-12-31T23:59:59",
        "print_qty": "1",
        "reprint_flag": "ON",                     # reprint mode: never changes the print status
        # Y also renders an invoice that has not printed yet; N refuses it with HTTP 400.
        "allow_api_to_print_and_reprint_invoice": "Y",
    }
    body = {"Name": "m_invoices", "UseCodeValues": False, "Transactions": [{
        "Status": "New",
        "DataElements": [{"Keys": [], "Type": "Form", "Name": "TABPAGE_1.tp_1_dw_1",
                          "Rows": [{"Edits": [{"Name": k, "Value": v} for k, v in edits.items()]}]}]}]}
    r = client.post(f"{ui}/api/v2/process/pdfreport", json=body)
    result = r.json() if r.content else None
    if isinstance(result, dict) and result.get("ErrorMessage"):
        raise SystemExit(f"HTTP {r.status_code}: {result['ErrorMessage']}")
    r.raise_for_status()
    doc = result[0]
    if doc["ResponseStatus"]["StatusCode"] != "Success" or not doc.get("DocumentData"):
        raise SystemExit(f"no PDF: {doc['ResponseStatus'].get('Message')}")
    path = f"invoice_{INVOICE_NO}.pdf"          # FileName holds a document counter, not the invoice number
    with open(path, "wb") as f:
        f.write(base64.b64decode(doc["DocumentData"]))

    after = print_status(client)
    print(f"saved {path}; printed was {before['printed']}, is {after['printed']}; "
          f"print status unchanged: {after == before}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

// Save an invoice as a PDF without changing its print status, and prove it by reading it back.
// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string CompanyId = "ACME";
const string InvoiceNo = "2001234";                  // invoice_hdr.invoice_no (text: quote it in OData)
// ---------------------------------------------------------------------------

var handler = new HttpClientHandler
{
    ServerCertificateCustomValidationCallback =
        HttpClientHandler.DangerousAcceptAnyServerCertificateValidator,
};
using var client = new HttpClient(handler) { Timeout = TimeSpan.FromMinutes(2) };
client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
var token = await GetTokenAsync(client);
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
// Trailing slash: without it the router 307s and HttpClient drops the Authorization header.
var router = JsonNode.Parse(await client.GetStringAsync($"{BaseUrl}/api/ui/router/v1/?urlType=external"))!;
var ui = router["Url"]!.GetValue<string>().TrimEnd('/');

var before = await PrintStatusAsync();
var edits = new (string Name, string Value)[]
{
    ("company_id", CompanyId),
    ("invoice_no", InvoiceNo),
    ("invoice_no2", InvoiceNo),
    ("dt_beg_date2", "1900-01-01T00:00:00"),   // the window's ship date range: cover the invoice
    ("dt_end_date2", "2099-12-31T23:59:59"),
    ("print_qty", "1"),
    ("reprint_flag", "ON"),                     // reprint mode: never changes the print status
    // Y also renders an invoice that has not printed yet; N refuses it with HTTP 400.
    ("allow_api_to_print_and_reprint_invoice", "Y"),
};
var body = new
{
    Name = "m_invoices",
    UseCodeValues = false,
    Transactions = new[]
    {
        new
        {
            Status = "New",
            DataElements = new[]
            {
                new
                {
                    Keys = Array.Empty<string>(),
                    Type = "Form",
                    Name = "TABPAGE_1.tp_1_dw_1",
                    Rows = new[] { new { Edits = edits.Select(e => new { e.Name, e.Value }).ToArray() } },
                },
            },
        },
    },
};
using var r = await client.PostAsync($"{ui}/api/v2/process/pdfreport",
    new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"));
var text = await r.Content.ReadAsStringAsync();
var result = text.Length > 0 ? JsonNode.Parse(text) : null;
if (result is JsonObject err && err["ErrorMessage"] is not null)
{
    Console.WriteLine($"HTTP {(int)r.StatusCode}: {err["ErrorMessage"]}");
    return;
}
r.EnsureSuccessStatusCode();
var doc = result!.AsArray()[0]!;
var data = doc["DocumentData"]?.GetValue<string>();
if (doc["ResponseStatus"]?["StatusCode"]?.GetValue<string>() != "Success" || string.IsNullOrEmpty(data))
{
    Console.WriteLine($"no PDF: {doc["ResponseStatus"]?["Message"]}");
    return;
}
var path = $"invoice_{InvoiceNo}.pdf";   // FileName holds a document counter, not the invoice number
await File.WriteAllBytesAsync(path, Convert.FromBase64String(data));

var after = await PrintStatusAsync();
Console.WriteLine($"saved {path}; printed was {before["printed"]}, is {after["printed"]}; " +
                  $"print status unchanged: {JsonNode.DeepEquals(before, after)}");

async Task<JsonNode> PrintStatusAsync()
{
    var filter = Uri.EscapeDataString($"invoice_no eq '{InvoiceNo}'");
    var json = await client.GetStringAsync(
        $"{BaseUrl}/odataservice/odata/table/invoice_hdr?$filter={filter}" +
        "&$select=invoice_no,printed,print_flag,printed_date,print_date");
    var rows = JsonNode.Parse(json)!["value"]!.AsArray();
    if (rows.Count == 0)
    {
        throw new InvalidOperationException($"invoice {InvoiceNo} not found");
    }
    return rows[0]!;
}

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
}

// Some middleware answers the token endpoint in XML even when asked for JSON.
static string ReadField(string p, string f)
{
    try
    {
        var v = JsonDocument.Parse(p).RootElement.GetProperty(f).GetString();
        if (!string.IsNullOrEmpty(v))
        {
            return v;
        }
    }
    catch (Exception ex) when (
        ex is JsonException or KeyNotFoundException)
    {
    }
    var m = System.Text.RegularExpressions.Regex.Match(
        p, $"<{f}>([^<]+)</{f}>");
    if (!m.Success)
    {
        throw new InvalidOperationException(
            $"No {f} in response: {p[..Math.Min(200, p.Length)]}");
    }
    return m.Groups[1].Value;
}
```

<!-- /tabs -->

Both programs ran on the test tenant on 26.1.6004.0 against a printed invoice and an unprinted one: each saved the PDF and reported the print status unchanged (`printed` stayed `Y` and `N`).

> **Credit:** *@mrwuss* — verified on a test tenant, November 2026 ([#310](https://github.com/mrwuss/p21-api-documentation/issues/310)). The 26.1.5950.0 observations are from a run with two invoices on 2026-10-29; the lead came from the P21WWUG forum, which reported `[]` rather than a 500 for the date case on an older build.

#### `reprint_flag` must match the PO's `po_hdr.printed`

`m_reprintpurchaseorders` is the **Print Purchase Orders** window in both of its modes. The `reprint_flag` criterion is not a "reprint please" switch. It selects which population of POs the run considers, and that population is fixed by each PO's own print history:

| `reprint_flag` | Renders POs where | A PO in the other state |
|---|---|---|
| `N` | `po_hdr.printed = 'N'` (never printed) | HTTP 400, *No records to print for this range.* |
| `Y` | `po_hdr.printed = 'Y'` (printed at least once) | HTTP 400, *No records to print for this range.* |

A mismatch fails **deterministically**. On 26.1.6004.0 it is HTTP 400 with an `ErrorMessage` containing *No records to print for this range.*, the same answer as a PO that doesn't exist. On 26.1.5950.0 and earlier it was an empty-bodied 500, which looks identical to the [transient report-engine fault](#an-empty-5xx-has-several-causes-and-is-usually-transient) below. A payload that hardcodes `reprint_flag: "Y"` therefore fails on every PO that nobody has printed yet, and retrying does not help.

To print any PO reliably:

1. Read the header over OData: `GET /odataservice/odata/table/po_hdr?$filter=po_no eq 500100&$select=po_no,printed` (`po_no` is numeric, so do not quote it).
2. Send `reprint_flag` equal to that `printed` value.
3. On a refusal, re-read `printed` before you retry. Another user or process can print the PO between your read and your call, which flips the flag you need.

A first print (`N`) on an approved PO marks it printed: `po_hdr.printed` changes to `'Y'`, so the next run for that PO needs `Y`. The report payload never requests *Transmit Document Links*, and no transmission was observed during verification.

The definition lists `ValidValues` `ON`/`OFF` for `reprint_flag`; the verified calls sent `Y`/`N` with `UseCodeValues: false`.

> **Credit:** *@mrwuss* — verified on play 26.1, September 2026, across seven POs: every never-printed PO failed with `Y` on repeated attempts and succeeded with `N` ([#162](https://github.com/mrwuss/p21-api-documentation/issues/162)). Re-run on play 26.1.5950.0, 2026-10-10, with the [examples below](#example-generate-and-save-a-po-reprint) and their repo files: each language printed a never-printed PO (`N`), the read-back showed `printed` flipped to `Y`, and a second run on the same PO (`Y`) returned the reprint. Sending `N` for a printed PO returned the empty-bodied 500 on both attempts. Re-run on a test tenant, 26.1.6004.0, November 2026 ([#310](https://github.com/mrwuss/p21-api-documentation/issues/310)): `Y` on a never-printed PO and `N` on a printed one each returned HTTP 400 *No records to print for this range.* on both attempts and changed nothing; `N` then printed the never-printed PO, after which `Y` returned its reprint.

#### An empty 5xx has several causes — and is usually transient

This endpoint runs at production volume: one integration generates PO PDFs for supplier emails all day, logging **154 successes against 3 empty 500s and 1 dropped connection in a single afternoon** — and every affected PO succeeded moments later on retry.

So an empty-bodied 5xx here is **not** a signal that your payload is wrong. It has at least four unrelated causes, and the response body cannot tell them apart:

| Cause | How to tell |
|---|---|
| **Transient report-engine fault** (most common) | The identical request succeeds seconds later. Retry before investigating anything else. |
| **Bad criteria** — e.g. a `company_id` that doesn't exist | Deterministic: every attempt fails. On 26.1.6004.0 a wrong `company_id` is HTTP 400 *The company "…" could not be retrieved.*; earlier 26.1 builds returned an empty 500. |
| **`reprint_flag` doesn't match the PO's print history** (`m_reprintpurchaseorders`) — `Y` on a PO with `po_hdr.printed = 'N'`, or `N` on one with `'Y'` | Deterministic for that PO. An empty 500 on 26.1.5950.0 and earlier; HTTP 400 *No records to print for this range.* on 26.1.6004.0. Read `po_hdr.printed` and send it as `reprint_flag`; re-read it before each retry, because it can change between attempts — see [`reprint_flag` must match the PO's `po_hdr.printed`](#reprint_flag-must-match-the-pos-po_hdrprinted). |
| **The record isn't printable**, or report generation isn't available in that environment | Deterministic. On the Play tenant at 26.1.5910.3 **every** report returned an empty 500 — `m_reprintpurchaseorders` and `m_reprintpicktickets`, criteria straight from each service's own `/defaults`, both `UseCodeValues` settings, and six `Accept` variants — while `/definition` and `/defaults` for those same services returned 200. The same payload shape works in production, and on that same Play tenant at 26.1.5950.0 `m_reprintpurchaseorders` and `m_reprintpicktickets` both print normally, so treat a blanket failure like that as an environment property, not a payload bug. |

**Retry idempotent report calls.** Generating a PDF reads data and emits a document; running it twice costs latency, not correctness. The production integration uses **3 attempts with a 0.5 s × attempt backoff**, which covers the observed fault rate without masking a real outage.

**Do the existence check yourself, first.** On 26.1.6004.0 a missing record is HTTP 400 *No records to print for this range.*, the same answer as a `reprint_flag` mismatch; on earlier builds it and a transient fault both surfaced as an unhelpful 5xx. Read the record over OData before calling the report. That turns "not found" into a clear error of your own and leaves the 5xx meaning only "the report engine faulted".

**Classify the error envelope *before* the status code.** Unlike `/transaction`, which reports failure through `Summary`/`Messages`, this endpoint returns P21's `ErrorType`/`ErrorMessage` envelope — and it can arrive on a **200 as well as a 4xx/5xx**. Parse the body and check for `ErrorMessage` first; if you branch on `response.status_code` alone you will mask the one message that explains the failure (for example `No records to print for this range.`).

### Response

The response is a **JSON array** (even for a single document). Each element contains document metadata and the base64-encoded PDF content. Decode the `DocumentData` field and write the bytes to a `.pdf` file.

**Verified success response** (generalized from live PO reprint):

```json
[
  {
    "ClientId": "66666666-7777-8888-9999-aaaaaaaaaaaa",
    "RequestId": null,
    "DocumentType": 1,
    "DocumentId": "PO500100 PURCHASE_ORDER",
    "DocumentFormat": 5,
    "DocumentName": "PO500100 PURCHASE_ORDER",
    "FileName": "PO500100 PURCHASE_ORDER.pdf",
    "DocumentContentType": "application/pdf",
    "DocumentData": "JVBERi0xLjQK... (base64-encoded PDF bytes, ~150KB for a typical PO)",
    "ResponseStatus": {
      "StatusCode": "Success",
      "Message": "Form request '' for Form ID PO500100 PURCHASE_ORDER has completed.",
      "StackTrace": null
    },
    "Batch": null,
    "DocumentAssociations": []
  }
]
```

**Key notes:**

- Response is a **JSON array**, not a single object -- even when generating one document
- `DocumentData` contains the base64-encoded PDF bytes (~150KB for a typical PO)
- `FileName` includes the `.pdf` extension (e.g., `"PO500100 PURCHASE_ORDER.pdf"`)
- **Don't parse the PO number out of `DocumentId`/`FileName`.** On play 26.1.5950.0 the number in them was a document sequence that went up by one on every call (`PO<nnnnnnn> PURCHASE_ORDER`), not the PO number, while the PDF itself was the requested PO. Name saved files from your own `po_no` when you need to find them again.
- `DocumentFormat` value `5` corresponds to PDF format
- `DocumentContentType` is `"application/pdf"`
- **Success is per document, and HTTP 200 does not imply it.** Each element carries its own `ResponseStatus.StatusCode` — a **string** (`"Success"` / `"Failure"`), not an HTTP code. Treat a document as good only when `StatusCode == "Success"` **and** `DocumentData` is non-empty; otherwise read `ResponseStatus.Message` for the reason. A 200 can carry a failed document, and a multi-document request can mix both, so check every element rather than the first.

**Error response** (e.g., PO not found):

```json
{
    "DateTimeStamp": "/Date(1776344580327)/",
    "ErrorMessage": "Unexpected results generating document request from criteria. --> Messages returned during document request processing: <No records to print for this range.",
    "ErrorType": "P21.UI.BulkEditor.BulkEditException",
    "HostName": "p21web-01",
    "InnerException": null
}
```

> **Note:** Error responses use the standard P21 error envelope (with `ErrorType` and `ErrorMessage`), not the `Summary`/`Messages` format used by the `/transaction` endpoint.

### Example: Generate and Save a PO Reprint

<!-- tabs -->
```python
"""Print (or reprint) a PO as a PDF and save it to disk."""
import base64
import os
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"
PO_NO = "500100"                          # single PO: beg_po_no == end_po_no
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


def get_printed_flag(client: httpx.Client, token: str) -> str:
    """reprint_flag must equal po_hdr.printed, or the report refuses the PO."""
    r = client.get(
        f"{BASE_URL}/odataservice/odata/table/po_hdr",
        params={"$filter": f"po_no eq {PO_NO}", "$select": "po_no,printed"},  # numeric: no quotes
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    r.raise_for_status()
    rows = r.json().get("value", [])
    if not rows:
        raise SystemExit(f"PO {PO_NO} not found -- check it before calling the report")
    return "Y" if rows[0].get("printed") == "Y" else "N"


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Read the PO's print history first; re-read it before any retry, because
    # another user can print the PO between this read and the report call.
    reprint_flag = get_printed_flag(client, token)

    # Generate the PO PDF -- reports go to /process/pdfreport, never /transaction
    payload = {
        "Name": "m_reprintpurchaseorders",
        "Transactions": [{
            "DataElements": [{
                "Keys": [],
                "Name": "TABPAGE_1.poreportcriteriadw",
                "Rows": [{
                    "Edits": [
                        {"Name": "company_id", "Value": COMPANY_ID},
                        {"Name": "beg_po_no", "Value": PO_NO},
                        {"Name": "end_po_no", "Value": PO_NO},
                        {"Name": "reprint_flag", "Value": reprint_flag},
                    ]
                }],
                "Type": "Form",
            }],
            "Status": "New",
        }],
        "UseCodeValues": False,
    }

    response = client.post(
        f"{ui_server}/api/v2/process/pdfreport", headers=headers, json=payload
    )
    response.raise_for_status()
    result = response.json()

    # Response is a JSON array -- even for a single document
    if isinstance(result, list) and len(result) > 0:
        doc = result[0]
        status = doc.get("ResponseStatus", {}).get("StatusCode")
        if status == "Success" and doc.get("DocumentData"):
            pdf_bytes = base64.b64decode(doc["DocumentData"])
            filename = doc.get("FileName", f"PO_{PO_NO}.pdf")
            with open(filename, "wb") as f:
                f.write(pdf_bytes)
            # read-back: what actually landed on disk
            print(f"Saved {filename} ({os.path.getsize(filename)} bytes)")
        else:
            msg = doc.get("ResponseStatus", {}).get("Message", "Unknown error")
            print(f"Report failed: {msg}")
    else:
        # Errors use the standard P21 envelope (ErrorType / ErrorMessage)
        print("No documents returned")
        print(f"Response: {result}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CompanyId = "ACME";
const string PoNo = "500100";                          // single PO: beg == end
// ---------------------------------------------------------------------------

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

// Read the PO's print history first; re-read it before any retry, because
// another user can print the PO between this read and the report call.
var reprintFlag = await GetPrintedFlagAsync(client);

// Generate the PO PDF -- reports go to /process/pdfreport, never /transaction
var payload = new
{
    Name = "m_reprintpurchaseorders",
    Transactions = new[]
    {
        new
        {
            DataElements = new[]
            {
                new
                {
                    Keys = Array.Empty<string>(),
                    Name = "TABPAGE_1.poreportcriteriadw",
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                new { Name = "company_id", Value = CompanyId },
                                new { Name = "beg_po_no", Value = PoNo },
                                new { Name = "end_po_no", Value = PoNo },
                                new { Name = "reprint_flag", Value = reprintFlag },
                            }
                        }
                    },
                    Type = "Form"
                }
            },
            Status = "New"
        }
    },
    UseCodeValues = false
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/process/pdfreport",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());

// Response is a JSON array -- even for a single document
if (result.RootElement.ValueKind == JsonValueKind.Array && result.RootElement.GetArrayLength() > 0)
{
    var doc = result.RootElement[0];
    var status = doc.GetProperty("ResponseStatus").GetProperty("StatusCode").GetString();
    var documentData = doc.TryGetProperty("DocumentData", out var data) ? data.GetString() : null;

    if (status == "Success" && !string.IsNullOrEmpty(documentData))
    {
        var pdfBytes = Convert.FromBase64String(documentData);
        var filename = doc.GetProperty("FileName").GetString() ?? $"PO_{PoNo}.pdf";
        await File.WriteAllBytesAsync(filename, pdfBytes);
        // read-back: what actually landed on disk
        Console.WriteLine($"Saved {filename} ({new FileInfo(filename).Length} bytes)");
    }
    else
    {
        var message = doc.GetProperty("ResponseStatus").GetProperty("Message").GetString();
        Console.WriteLine($"Report failed: {message ?? "Unknown error"}");
    }
}
else
{
    // Errors use the standard P21 envelope (ErrorType / ErrorMessage)
    Console.WriteLine("No documents returned");
    Console.WriteLine($"Response: {result.RootElement}");
}

// --- helpers ---------------------------------------------------------------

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

// reprint_flag must equal po_hdr.printed, or the report refuses the PO.
static async Task<string> GetPrintedFlagAsync(HttpClient client)
{
    var filter = Uri.EscapeDataString($"po_no eq {PoNo}");   // numeric: no quotes
    var response = await client.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/po_hdr?$filter={filter}&$select=po_no,printed");
    response.EnsureSuccessStatusCode();
    using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    var rows = body.RootElement.GetProperty("value");
    if (rows.GetArrayLength() == 0)
        throw new InvalidOperationException($"PO {PoNo} not found -- check it before calling the report");
    return rows[0].TryGetProperty("printed", out var printed) && printed.GetString() == "Y" ? "Y" : "N";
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

> **End-to-end files** (runnable from the repo with a `.env`, dry-run by default; they add the retry with a `printed` re-read before each attempt, check every document, and read `printed` back after the print): [`examples/python/recipes/reprint_purchase_order.py`](../examples/python/recipes/reprint_purchase_order.py) · [`examples/csharp/Recipes/ReprintPurchaseOrder.cs`](../examples/csharp/Recipes/ReprintPurchaseOrder.cs). Payload file: [`reprint-purchase-order-pdf.json`](../examples/payloads/json/reprint-purchase-order-pdf.json).
>
> Python and C# examples run on play 26.1.5950.0, 2026-10-10: both programs above and both repo files, each against one never-printed PO and then the same PO once printed. All eight runs saved a one-page PDF of the requested PO.

> **Credit:** Jeff Poss discovered the `/api/v2/process/pdfreport` endpoint and payload structure.

### Example: Generate a Production-Order Pick Ticket (m_picktickets)

Running `m_picktickets` **creates the pick-ticket record** at the given `location_id` **and** returns the PDF in a single call. This matters for production orders that are built at one location while their components stock at another — the `ProductionOrder` transaction print flag only emits at the *make* location (see [PDFs from the /transaction endpoint](#pdfs-from-the-transaction-endpoint-print-flags) below), but this report generates the ticket at whatever location you specify.

> Payload shape only -- note `UseCodeValues: true` and the code values. Full runnable version (swap in this payload): [Example: Generate and Save a PO Reprint](#example-generate-and-save-a-po-reprint). End-to-end walkthrough: [recipes/generate-pick-ticket-pdf.md](recipes/generate-pick-ticket-pdf.md).

```json
POST /api/v2/process/pdfreport

{
  "Name": "m_picktickets",
  "UseCodeValues": true,
  "Transactions": [
    {
      "Status": "New",
      "DataElements": [
        {
          "Keys": [],
          "Type": "Form",
          "Name": "TABPAGE_1.tp_1_dw_1",
          "Rows": [{ "Edits": [
            { "Name": "create_pick_ticket_type", "Value": "P" },
            { "Name": "beg_prod_order", "Value": "1000123" },
            { "Name": "end_prod_order", "Value": "1000123" },
            { "Name": "location_id",    "Value": "10" }
          ] }]
        }
      ]
    }
  ]
}
```

Every one of these is required to make it fire:

- Endpoint **`/api/v2/process/pdfreport`** (not `/api/v2/transaction` — see the wrong-endpoint trap above).
- `Status: "New"`, `Type: "Form"`, `Keys: []`. This example was first verified with the integers `0`/`0`, which bind to the same enum members. The strings were then run with `m_picktickets` itself: the Python and C# examples of [the recipe](recipes/generate-pick-ticket-pdf.md#verify) send `"New"`/`"Form"` and ran on play 26.1.5950.0, 2026-10-10, each creating one ticket on its own throwaway production order.
- `create_pick_ticket_type` = the **code** `"P"` (Production Order) with **`UseCodeValues: true`** — the label is rejected, and `UseCodeValues: false` returns HTTP 500.
- `location_id` = the location whose inventory the components pick from. No date range needed.
- **Prerequisite:** the production order's form must already be printed (`prod_order_hdr.printed = 'Y'`) — run a `ProductionOrder` transaction with `print_form = ON` first.

The response is the standard document array; the PDF is base64 at `[0].DocumentData` (`FileName` like `"PPT<nnn> PRODUCTION_PICK_TICKET.pdf"`, where `<nnn>` is a document counter, **not** the pick-ticket number). Side effect: the pick-ticket row now exists in P21 at that location and can be confirmed/completed like any other; find its number in `prod_pick_ticket_hdr` (filter on `prod_order_number`) — see [generate-pick-ticket-pdf § Verify](recipes/generate-pick-ticket-pdf.md#verify).

For any *other* report, swap `Name` and the criteria `Edits` (field names from `GET /api/v2/definition/{name}`); the endpoint, `Status: "New"`, `Type: "Form"`, `Keys: []`, and the `DocumentData` extraction stay the same.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — verified end-to-end (report run → pick ticket row created → PDF returned → ticket confirmed and completed).

> **Sales-order pick tickets through `m_picktickets` — two traps that return HTTP 200 and `[]`.** A sales-order run takes `create_pick_ticket_type` = `"Sales Order"` with `UseCodeValues: false`, `order_no` + `order_number` (the same order) and `location_id`. (1) **Send all three date ranges wide** — `dt_beg_date2`/`dt_end_date2` (sales order required date), `beg_order_date`/`end_order_date` and `beg_pick_date`/`end_pick_date`. An omitted range takes its value from `GET /api/v2/defaults/m_picktickets`; on play those defaults ended on a fixed past date and silently excluded current orders, and sending only the pick-date range was not enough. (2) **An order whose kit or assembly parent line cannot fully allocate is skipped entirely**; the client's *Pick Ticket* window says *"No records exist to print for this range."* for it too. Either way the response is HTTP 200 with an empty array and no ticket. Verified on play 26.1.5950.0, 2026-10-17. Payload, complete Python and C# programs and the `oe_pick_ticket` read-back: [generate-pick-ticket-pdf § Sales-order pick ticket](recipes/generate-pick-ticket-pdf.md#sales-order-pick-ticket).

### PDFs from the /transaction endpoint (print flags)

The regular `POST /api/v2/transaction` endpoint can also return generated PDFs: when a service exposes print flags (e.g. `ProductionOrder` with `print_pick_ticket = ON` and `print_form = ON` on `TABPAGE_1.tp_1_dw_1`), the successful transaction response carries the rendered documents at `Results.Transactions[].Documents[].DocumentData` (base64, one entry per document).

Caveats (verified on `ProductionOrder`):

- Documents are only returned on a **savable** transaction — a bare reprint with nothing new to save errors with *"Save is not enabled"*.
- `print_pick_ticket` emits only at the order's **make location**. If components stock elsewhere, the pick ticket comes back empty or missing — generate it with `m_picktickets` at the stock `location_id` instead (previous section).
- **Only the first print returns a PDF.** To reprint a production order form, run `m_productionorders` with `reprint = ON` at the **make** location (it returns nothing at the parts location); reprint a production pick ticket with `m_reprintpicktickets`, type "Production Order", at the parts location. See [12 § Production Order Gotchas](12-Production-Labor-API.md#production-order-gotchas-field-verified).

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier).

### Merging Several Report PDFs into One File

The Crystal-rendered PDFs these endpoints return all name their embedded font subsets with the **same** six-letter tag (for example `AAAAAB+Arial`). Concatenate several of them and viewers and print drivers can draw a page with another page's glyphs — in the reported case, a Code 39 barcode printed as plain Arial text. When you merge, rename each font subset to a tag that is unique **per document and per font**.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — observed on production print runs, September 2026; not re-run here.

---

## GL Dimensions in the API

GL dimensions (P21's dimensional-accounting tags) attach to accounting lines, **not to purchase orders**. If you need a PO pre-tagged with a dimension, the PO tables can't carry it — the tag must be applied downstream at vouchering, invoicing, or journal-entry time.

**Where dimensions live in the schema:**

| Table | Role |
|-------|------|
| `gl_dimen_type` / `gl_dimen_type_x_value` | Dimension types (`record_type_cd` 932 user / 933 system) and their valid values |
| `gl` (`gl_dimen_type_uid`, `gl_dimension_id`) | One dimension per GL distribution row |
| `apinv_line` (+ `recur_apinv_line`) | One dimension per AP voucher line — the manual-tagging-at-voucher-entry surface |
| `invoice_line` | One dimension per AR invoice line |
| `oe_hdr.gl_dimension_project_no` | Project dimension on an order header (hidden field, added via Field Chooser) |
| `trans_x_gl_dimension` / `gl_trans_x_dimension` | Multi-dimension tags at transaction / journal-entry level |
| **`po_hdr` / `po_line`** | **No dimension columns at all** — POs are outside the dimension model |

Dimensions are labels, not postings: P21 lets you edit them after posting by design, with dedicated audit-trail tables.

**Which services expose the fields:** the voucher-creation services **`ConvertPOToVoucher`** and **`VoucherByItem`** both carry the dimension fields (`gl_dimen_type_id`, `gl_dimen_type_uid`, `gl_dimension_id`, `gl_dimension_desc`, `gl_dimen_type_desc`) **plus a `TP_TRANS_X_GL_DIMENSION.tp_trans_x_gl_dimension` List** — the transaction-level multi-dimension grid. `VoucherByItem` additionally exposes the dimension fields on its line grid (`TABPAGE_17.tp_17_dw_17`). So voucher-creation automation *can* apply GL dimensions at vouchering time. Full schema: [ConvertPOToVoucher.json](../definitions/ConvertPOToVoucher.json), [VoucherByItem.json](../definitions/VoucherByItem.json).

**Gotchas:**

- **Pre-tagging a PO is not possible** through native columns — `po_hdr`/`po_line` have no dimension fields. A PO can only carry a dimension via user-defined (UD) fields; the dimension itself attaches from a voucher/invoice/JE surface.
- **`VendorInvoice` returns HTTP 500 on `/api/v2/definition`** (the [unavailable-window signal](#endpoints)) even though it appears in `/api/v2/services` — use `ConvertPOToVoucher` / `VoucherByItem` for voucher automation.
- `ConvertPOToVoucher` is a **commands-endpoint** service with field-ordering sensitivities (see [Field Order Matters](#field-order-matters) and the [25.2 breaking changes](14-Breaking-Changes.md)).

> Verified on 26.1.5894.1 (play), July 2026.

---

## Stored Procedure Executor

The `m_storedprocedureexecutor` service provides Transaction API access to P21's Stored Procedure Executor, allowing you to discover and load stored procedure definitions configured in the P21 UI.

### Discovery

```http
GET {ui_server}/api/v2/definition/m_storedprocedureexecutor
GET {ui_server}/api/v2/defaults/m_storedprocedureexecutor
```

### Loading a Stored Procedure Definition

Use `POST /api/v2/transaction/get` with the `stored_procedure_def_uid` key to retrieve a specific stored procedure definition and its parameters:

<!-- tabs -->
```python
"""Load a stored procedure definition and print its fields and parameters."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SP_UID = "12345"                          # from the P21 Stored Procedure Executor UI
# ---------------------------------------------------------------------------


def get_token(client: httpx.Client) -> str:
    """v2 token endpoint — credentials go in the body, never in headers."""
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    payload = {
        "ServiceName": "m_storedprocedureexecutor",
        "TransactionStates": [{
            "DataElementName": "DEFINITION.stored_procedure_def",
            "Keys": [{
                "Name": "stored_procedure_def_uid",
                "Value": SP_UID,
            }],
        }],
    }

    response = client.post(
        f"{ui_server}/api/v2/transaction/get", headers=headers, json=payload
    )
    response.raise_for_status()
    result = response.json()

    # The response includes the SP definition and its argument_list parameters
    for txn in result.get("Transactions", []):
        for de in txn.get("DataElements", []):
            print(f"DataElement: {de['Name']}")
            for row in de.get("Rows", []):
                for edit in row.get("Edits", []):
                    print(f"  {edit['Name']}: {edit['Value']}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string SpUid = "12345";              // from the P21 Stored Procedure Executor UI
// ---------------------------------------------------------------------------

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

var payload = new
{
    ServiceName = "m_storedprocedureexecutor",
    TransactionStates = new[]
    {
        new
        {
            DataElementName = "DEFINITION.stored_procedure_def",
            Keys = new[]
            {
                new { Name = "stored_procedure_def_uid", Value = SpUid }
            }
        }
    }
};

var response = await client.PostAsync(
    $"{uiServer}/api/v2/transaction/get",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json"));
response.EnsureSuccessStatusCode();

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());

// The response includes the SP definition and its argument_list parameters
if (result.RootElement.TryGetProperty("Transactions", out var transactions))
{
    foreach (var txn in transactions.EnumerateArray())
    {
        if (!txn.TryGetProperty("DataElements", out var dataElements)) continue;
        foreach (var de in dataElements.EnumerateArray())
        {
            Console.WriteLine($"DataElement: {de.GetProperty("Name")}");
            if (!de.TryGetProperty("Rows", out var rows)) continue;
            foreach (var row in rows.EnumerateArray())
            {
                if (!row.TryGetProperty("Edits", out var edits)) continue;
                foreach (var edit in edits.EnumerateArray())
                    Console.WriteLine($"  {edit.GetProperty("Name")}: {edit.GetProperty("Value")}");
            }
        }
    }
}

// --- helpers ---------------------------------------------------------------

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

### Verified Service Definition

The definition endpoint returns the following structure for the `DEFINITION.stored_procedure_def` DataElement:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `stored_procedure_def_uid` | Long | Key | Unique identifier for the SP definition |
| `stored_procedure_description` | Char | No | Human-readable description of the stored procedure |
| `stored_procedure_default_timeout` | Long | No | Default execution timeout (seconds) |
| `row_status_flag` | Long | No | Record status (ValidValues: `Active`, `Delete`) |
| `stored_procedure` | Char | Yes | The stored procedure name to execute |

> **Note:** The key field is `stored_procedure_def_uid`, which is a Long (not a string). The `stored_procedure` field is the only required field besides the key.

### Endpoint Status

- `GET /api/v2/definition/m_storedprocedureexecutor` -- returns HTTP 200 with DataElements list describing the service structure, including the fields above.
- `GET /api/v2/defaults/m_storedprocedureexecutor` -- returns HTTP 200 with ~30KB response containing full default field values.

> **Tip:** The defaults endpoint returns the full field structure (~30KB). Use the definition and defaults endpoints to discover available fields before constructing payloads.

### Key Notes

- **Finding the UID:** The `stored_procedure_def_uid` is found in the P21 Stored Procedure Executor UI -- double-click the Executor Definition ID field to see it. UIDs are only created after first saving an SP definition in the P21 UI, and they differ across environments (dev vs production). *(Credit: Felipe Maurer)*
- **Parameters:** The SP's configurable parameters are returned in the `argument_list` section of the response.
- **Execution:** Loading an SP definition via the Transaction API retrieves its metadata and parameters, but actually executing the stored procedure may require the Interactive API (the Execute button must be clicked in the SP Executor window). *(Credit: Kevin Landry)*
- **Database tables:** The underlying tables are `stored_procedure_def` (UIDs), `spe_parameter_info` (parameter definitions), and `spe_procedure_info` (procedure names). These can be queried via OData for bulk discovery. *(Credit: Brad Vandenbogaerde)*

---

## DynaChange and Popup Handling

The Transaction API respects and enforces **all DynaChange configurations** -- menu changes, screen changes, required user-defined fields, and on-event business rules all fire during TAPI processing, just as they would in the P21 desktop client. *(Credit: Felipe Maurer)*

> **Source**: Community-verified patterns. Tested on P21 version 25.2. Applies to all Transaction API endpoints.
> **Discovery date**: April 2026 (documented); pattern in production use by multiple organizations.

### Popup Suppression Pattern

When a TAPI workflow triggers a popup dialog (e.g., a DynaChange rule showing a confirmation), the transaction may fail or behave unexpectedly. The recommended pattern is to deploy **Popup Suppression rules** on the API user's profile to handle these dialogs without needing the Interactive API.

Key characteristics:
- Suppression rules can be **conditional** -- configure them to fire only for the TAPI user's profile, leaving desktop users unaffected
- Suppression rules are configured in P21's DynaChange module (not via the API itself)
- This approach avoids the complexity of opening an Interactive API session just to dismiss a dialog

### Limitations

| Scenario | Workaround |
|----------|-----------|
| Visual Rules with response/callback attributes | (Community-reported) These break TAPI -- cause "Column is disabled" errors. Remove or disable these rules for the API user's profile. *(Credit: Brad Vandenbogaerde)* |
| Wizard-type popups requiring user input | (Verified) Must use the Interactive API (IAPI) -- TAPI cannot provide multi-step input |
| "Column is disabled" errors | (Community-reported) Often caused by DynaChange business rules, not by the API itself. Check the user's DynaChange profile for rules that disable fields or trigger response attributes. *(Credit: Justin Cassidy)* |
| In-window **wizards** launched from another window — the PO wizard and assembly decoder from Order Entry, credit-card entry (an embedded merchant-gateway form, not a P21 window) | (Community-reported) Not drivable from TAPI. Use the Interactive API — **worked example:** [04 § Driving an In-Window Wizard](04-Interactive-API.md#driving-an-in-window-wizard-direct-ship-po-generation), which drives the PO wizard end to end (and notes that it **commits at `cb_next`**, before you finish). For credit cards, the documented TAPI path takes a **token you generated elsewhere** — the entry form itself is out of reach. *(Community session, Felipe Maurer, 2026)* |
| Drag-and-drop windows | No TAPI path. Verified on the standalone `*Notepad` services (26.1, Aug 2026): their mandatory **area selector** is a drag-and-drop control, and no payload satisfies it — omit the areas element and the save fails with `You must select at least one area where this note will display.`; send a row into the Selected Areas list (`TABPAGE_17.tp_17_dw_17`) and it fails with `Column is disabled: area`. `IgnoreDisabled: true` changes neither. **Both the [Commands endpoint](#commands-endpoint) and the Interactive API drive the same picker** — it is an ordinary row-select plus `cb_select`/`cb_selectall` tool click, which is exactly what those two surfaces can express and `/transaction` cannot. *(Community session, Felipe Maurer, 2026; verified August 2026)* |
| **Mandatory notes** blocking a save | (Community-reported) A mandatory note diverts the window to the notes tab and strands the transaction. A **user setting** on the API user's profile — the option to receive mandatory notes as prompts/alerts rather than as a hard stop (bottom-left of the login/user settings) — lets the transaction proceed. Weigh this before enabling it: mandatory notes usually exist for a reason, and this suppresses them for that user. *(Community session, Felipe Maurer, 2026)* |

> **Notes on the Order window: the elements are published, and they are all disabled.** The `Order` definition looks encouraging — it publishes **`LINE_NOTE.line_note`** and **`HDR_NOTE.hdr_note`** as ordinary `List` DataElements keyed on `note_id`, each with `note`, `topic` and `notepad_class_desc` fields, plus `TP_ITEMNOTES.tp_itemnotes` keyed on `note_uid`. None of it is writable through `/transaction`. Tested against a 26.1 tenant on a live order (August 2026), **every column of both note elements is refused**, one at a time, whichever you send: `Column is disabled: topic`, `Column is disabled: notepad_class_desc`, `Column is disabled: note`. `TP_ITEMNOTES` refuses a step earlier still, with `Tab page is disabled and cannot be selected`.
>
> **And `IgnoreDisabled: true` makes it worse, not better.** The same `LINE_NOTE` write that fails loudly without the flag returns `Succeeded: 1` with it — and the note is still empty on read-back. That is [Breaking Changes entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing) exactly: the flag swallows the refusal and reports success on a write that wrote nothing.
>
> **But "the Transaction API can't do notes" is still too broad — the answer is [`/api/v2/commands`](#commands-endpoint).** The standalone `ItemNotepad` / `CustomerNotepad` / `SupplierNotepad` / `VendorNotepad` services are on the commands-only list precisely because their windows need row selection and tool clicks that a TransactionSet cannot express — including the mandatory **drag-and-drop area selector** that defeats `/transaction`. Verified end-to-end on 26.1 (August 2026): a six-step `/commands` payload wrote an item note, satisfied the area selector with `Action 5` + `Action 9 cb_select`, returned `savesucceeded`, and the row was confirmed in the `note` table. See [Commands Endpoint § Request Shape](#request-shape).
>
> So there are **three surfaces and three different answers**, and it is worth being precise about which is which:
>
> | Path | Order header/line notes | Standalone item/customer/supplier notes |
> |---|---|---|
> | `POST /api/v2/transaction` | **No** — every column disabled | **No** — drag-and-drop area selector |
> | `POST /api/v2/commands` | n/a (`Order` is not a commands service) | **Yes** — verified |
> | Interactive API | **Yes** — [verified](04-Interactive-API.md#sales-order-notepad-writes-header-vs-line) | **Yes** — [verified](04-Interactive-API.md#standalone-notepad-windows-itemcustomersupplier) |
>
> For notes attached to an **order** (header or line), the Interactive API is the only path. For the **standalone notepads**, `/commands` is the stateless one-POST option and Interactive is the alternative. *(Community session, Felipe Maurer, 2026, for the wizard claim; all three rows verified live, August 2026.)*

### Item Issues Detected Popup Root Cause and Data Fix

*Verified on production P21, 2026-08-10.*

The `Unexpected response window: Item Issues Detected` abort that kills `Item`-service transactions (see [Item Service Gotchas](#item-service-gotchas)) is not random and not environment luck. It is a **DynaChange business rule with `apply_during_save_flag = 'Y'`**, which fires on **every save of the Item window** — including the save the Transaction API performs internally. The rule raises a `w_rule_callback_response` modal, the Transaction API has no way to answer it, and the transaction aborts with the edit discarded.

Two consequences worth stating plainly:

- It blocks **all** `Item`-service writes on an affected item, not only `product_group_id` changes.
- It is **deterministic**. Retrying the same transaction fails every time. Once the underlying data is corrected, the identical transaction succeeds with no other change.

#### Step 1 -- Identify the responsible rule

Join `business_rule` to `business_rule_data_element` for the window you are writing to. On the system under test the rule was:

| Attribute | Value on the system under test |
|-----------|-------------------------------|
| `rule_name` | `ItemDefaults` |
| `window_name` | `w_inventory_sheet` |
| `window_title` | `Item Maintenance` |
| `class_name` | `d_inventory2` |
| `apply_during_save_flag` | `Y` |

> The rule uid on that system was `25`. **That is environment-specific** — rule uids are assigned per site and are not a universal identifier. Look the rule up by `window_name` on your own system; the name, uid, and field list will all differ.

Its `business_rule_data_element` rows covered:

- `d_inventory2`: `delete_flag`, `item_desc`, `item_id`, `purchase_discount_group_id`, `sales_discount_group_id`
- `d_item_suppliers`: `cost`, `list_price`, `supplier_part_no`

#### Step 2 -- Find the rows that trip it

On that system the specific trigger was an `inventory_supplier` row with **`cost = 0` AND `list_price = 0`**. Either value being non-zero satisfies the rule (confirmed in both directions).

> **The zero/zero row is one trigger, not the only one.** On production (October 2026) the same rule fired on an Interactive `Item` save for an item with **no** zero/zero row: it had two supplier rows, one with a cost and a zero list price, the other with a zero cost and a list price. Editing the first row's cost (`TABPAGE_6.tp_6_dw_6` row selected, `TABPAGE_7.tp_7_dw_7.cost` changed) raised the popup. A per-row check that needs both values non-zero, or that compares cost with list price, would explain it — that is not confirmed. Two more things from that run:
>
> - **The rule's message is not readable through the API.** The popup's `rule_callback_fields` datawindow comes back with no fields, so you cannot read which condition fired.
> - `cb_2` cancels cleanly with no change; `cb_1` commits. The save also restamps `date_last_modified` / `last_maintained_by` on the item's *other* supplier rows, even though their values do not change.
>
> *(@mrwuss, production 26.1, October 2026 — [#171](https://github.com/mrwuss/p21-api-documentation/issues/171).)*

**It is the zero rows that matter, not the primary supplier row.** An item can have one supplier row carrying a real cost and still be blocked by a *different* supplier row on the same item with both values at zero. Find them all:

```sql
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
SET LOCK_TIMEOUT 10000;

SELECT m.item_id, s.inventory_supplier_uid, s.supplier_id, s.cost, s.list_price
FROM inventory_supplier s WITH (NOLOCK)
JOIN inv_mast m WITH (NOLOCK) ON m.inv_mast_uid = s.inv_mast_uid
WHERE s.delete_flag = 'N'
  AND ISNULL(s.cost, 0) = 0
  AND ISNULL(s.list_price, 0) = 0;
```

#### Step 3 -- Populate a cost, then re-run

Set `cost` on the offending rows **before** the API call. The most defensible source is the item's own purchase history with that supplier — the most recent non-zero PO line unit price:

```sql
SELECT TOP 1 pl.unit_price, ph.order_date, ph.po_no
FROM po_hdr ph WITH (NOLOCK)
JOIN po_line pl WITH (NOLOCK) ON pl.po_no = ph.po_no
WHERE pl.inv_mast_uid = ? AND ph.supplier_id = ? AND pl.unit_price > 0
ORDER BY ph.order_date DESC;
```

Items with **no PO history** have no value to derive and need an operator-chosen fallback — that decision belongs to whoever owns the item data, not to the integration.

With the costs populated, re-running the identical transaction succeeds. Verified on **28 of 28 items across two suppliers**, with no manual UI work. Retries *before* the data fix failed every time.

#### When you cannot fix the data

Use the Interactive API and answer the popup with `cb_1` ("Yes, Proceed Anyway") — see [Item window popups](04-Interactive-API.md#worked-example-item-issues-detected-rule-callback). Lead with the data fix: it is faster, it is bulk-safe, and it leaves the item correct for desktop users too.

#### Scoping or switching off the rule in the database does not reach a running API

Taking the rule out of the API user's path — `run_for_all_flag = 'N'` with the API user's role left out of `business_rule_x_roles`, or `row_status_flag = 705` — looks like the cleaner fix. Made directly in the database, it did not change what the API ran. On a 26.1 test tenant (December 2026), with the save rule scoped away from the API role, and then with **every** rule linked to the Item window set inactive, the callback still fired on:

| Call | Result |
|---|---|
| `POST /api/v2/transaction` | `Unexpected response window: Item Issues Detected` |
| `POST /api/v2/transaction/async` (runs in its own session) | Same |
| A new Interactive session, `PUT /v2/data` | `Status: 3`, `w_rule_callback_response` opened |

The likely cause is that the API's worker processes hold the rules they loaded earlier; that was not tested directly. Also not tested: whether a change made through the [DynaChange Organizer's `cb_apply`](04-Interactive-API.md#managing-business-rules-through-the-dynachange-organizer) reaches the running API, and whether a middleware restart does.

Until one of those is proven, answering the callback with `cb_1` is the tested way past it. `cb_1` commits a save the rule flagged, so first confirm that the item's data is what you want; when the data is wrong, fix it as in the steps above.

### Response Validation

> **Important:** The Transaction API returns **HTTP 200 even for failed transactions**. Always check the `Summary` and `Messages` sections of the response body -- never rely on the HTTP status code alone to determine success or failure. *(Credit: Neil Timmerman)*

> Fragment -- shows only the check. Full runnable version: [Create Order](#create-order).

<!-- tabs -->
```python
response = httpx.post(
    f"{ui_server_url}/api/v2/transaction",
    headers=headers,
    json=payload,
    verify=False,
)
# HTTP 200 does NOT mean the transaction succeeded
response.raise_for_status()
result = response.json()

# Always check the Summary
succeeded = result["Summary"]["Succeeded"]
failed = result["Summary"]["Failed"]

if failed > 0:
    print(f"Transaction failed ({failed} failures)")
    for msg in result.get("Messages", []):
        print(f"  Error: {msg}")
else:
    print(f"Transaction succeeded ({succeeded} records)")
```

```csharp
var response = await httpClient.PostAsync(
    $"{uiServerUrl}/api/v2/transaction", content);
// HTTP 200 does NOT mean the transaction succeeded
response.EnsureSuccessStatusCode();

using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());

// Always check the Summary
var summary = result.RootElement.GetProperty("Summary");
var succeeded = summary.GetProperty("Succeeded").GetInt32();
var failed = summary.GetProperty("Failed").GetInt32();

if (failed > 0)
{
    Console.WriteLine($"Transaction failed ({failed} failures)");
    if (result.RootElement.TryGetProperty("Messages", out var messages) &&
        messages.ValueKind == JsonValueKind.Array)
    {
        foreach (var msg in messages.EnumerateArray())
            Console.WriteLine($"  Error: {msg}");
    }
}
else
{
    Console.WriteLine($"Transaction succeeded ({succeeded} records)");
}
```
<!-- /tabs -->

---

## Code Examples

See the `examples/python/transaction/` (Python) and `examples/csharp/Transaction/` (C#) directories for working examples:

| Script | Description |
|--------|-------------|
| `01_list_services.py` | List all available services |
| `02_get_definition.py` | Get service schema/template |
| `03_create_single.py` | Create a single record |
| `04_create_bulk.py` | Create multiple records |
| `05_update_existing.py` | Update existing records |
| `06_async_operations.py` | Use async endpoints |
| `test_session_pool.py` | Session pool diagnostic |

---

## Known Issues

### Session Pool Contamination

The Transaction API uses a session pool on the server. When a transaction fails mid-process (e.g., due to validation errors), the session may be left in a "dirty" state with dialogs still open. Subsequent requests using that pooled session may fail with errors like:

- "Unexpected response window"
- "Object reference not set"
- Validation errors for fields that weren't changed

**Workarounds:**

1. **Use the async endpoint** - Creates dedicated session per request
2. **Implement retry logic** - Retry failed requests after a delay
3. **Add jitter** - Random delays between rapid requests
4. **Restart middleware** - Clears the session pool (last resort)

See [Session Pool Troubleshooting](07-Session-Pool-Troubleshooting.md) for detailed analysis.

---

## Best Practices

1. **Get definition first** - Fetch the service definition to understand required fields
2. **Use display values** - Set `UseCodeValues: false` for clarity
3. **Check Summary** - Always check `Summary.Succeeded` and `Summary.Failed`
4. **Handle failures gracefully** - Messages array contains error details
5. **Consider async for bulk** - Use async endpoint for large batches
6. **Add delays between requests** - Prevents session pool issues
7. **Validate locally first** - Check required fields before sending

---

## Common Errors

| Error | Cause | Solution |
|-------|-------|----------|
| 400 Bad Request | Malformed request | Check JSON structure |
| 401 Unauthorized | Invalid/expired token | Refresh token |
| 202 Accepted | Async request queued (not an error) | Poll with GET `/async?id=` for status |
| "Required field missing" | Missing required field | Check definition for required fields |
| "Unexpected response window" | Session pool dirty | Retry or use async endpoint |
| "Invalid value" | Wrong dropdown value | Use `UseCodeValues: false` with display values |
| Service fails on `/transaction` | Service requires commands endpoint | Use `/api/v2/commands` instead (see [Commands Endpoint](#commands-endpoint)) |

---

## Related

- [Authentication](00-Authentication.md)
- [API Selection Guide](01-API-Selection-Guide.md)
- [Production & Labor API](12-Production-Labor-API.md) - TimeEntry, ProductionOrder, and labor services
- [Session Pool Troubleshooting](07-Session-Pool-Troubleshooting.md)
- [examples/python/transaction/](https://github.com/mrwuss/p21-api-documentation/tree/master/examples/python/transaction/) - Working examples
- [examples/python/production/](https://github.com/mrwuss/p21-api-documentation/tree/master/examples/python/production/) - Production & labor examples
