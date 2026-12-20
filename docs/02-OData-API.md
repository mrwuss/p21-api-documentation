# OData API

> **Disclaimer:** This is unofficial, community-created documentation for Epicor Prophet 21 APIs. It is not affiliated with, endorsed by, or supported by Epicor Software Corporation. All product names, trademarks, and registered trademarks are property of their respective owners. Use at your own risk.

---

## Overview

The OData API provides **read-only** access to P21 data using the OData **v4** protocol. It's the fastest way to query P21 tables and views.

### Key Characteristics

- **Read-only** - Cannot create, update, or delete data
- **Standard protocol** - OData **v4** (see [Protocol version](#protocol-version) — earlier versions of this doc said v3)
- **Direct access** - Query any P21 table or view
- **Efficient** - Supports filtering, field selection (**no server-driven paging** — see [What the service supports](#what-the-service-supports))
- **No session** - Simple request/response model

> **There are two OData surfaces on a P21 server.** This document covers `/odataservice/odata/` — the current one, which reaches every exposed table and view. A second, older surface at `/data/erp/views/v1` exposes a curated set of ~118 views with single-row key addressing. See [The other OData surface](#the-other-odata-surface-dataerpviewsv1).

### Protocol version

Verified against a 26.1 tenant (August 2026) and re-verified on **26.1.5940.0** — the service answers as OData **4.0**, and it answers the same on a **production and a test tenant** (both checked, August 2026), so this is not an environment-specific setting:

```http
GET {base}/odataservice/odata/table/
    OData-Version: 4.0
    Content-Type: application/json; odata.metadata=minimal; odata.streaming=true

{"@odata.context": "{base}/odataservice/odata/table/$metadata", "value": [...]}
```

```http
GET {base}/odataservice/odata/table/$metadata
    {"$Version": "4.0", "$EntityContainer": "ns.container", ...}
```

`@odata.context` and a JSON CSDL `$metadata` are v4 constructs; v3 used `odata.metadata` at the document root and an XML metadata document. Epicor's own SDK reference guide agrees: *"The Data Services API is based on the OData v4 standard."*

This matters in practice because v4 removed `substringof` (use `contains`) and changed the metadata format — a v3 client library will not talk to this service correctly.

### What the service supports

Epicor publishes an explicit capability list for this implementation. The negatives are the useful part:

| Feature | Supported |
|---|---|
| `$filter` — `eq` `ne` `gt` `ge` `lt` `le` | Yes |
| `$filter` — `and` `or` `not` | Yes |
| `$filter` — `startswith` `endswith` `contains` | Yes |
| `$select` `$orderby` `$top` `$skip` `$count` | Yes |
| **Server-driven paging** | **No** — page yourself with `$top` + `$skip` (see [Page Size Guidance](#page-size-guidance)) |
| `substringof` | No — removed in OData 4.0; use `contains` |
| `$expand` (navigation properties) | Not exposed — there are no relationships to expand; join client-side |
| `in` operator | **Accepted and silently ignored** — returns every row; use an `or` chain (see [Logical Operators](#logical-operators)) |
| `$apply` (`aggregate`, `groupby`) | **Accepted and silently ignored** — returns plain rows; aggregate client-side |
| `POST {collection}/$query` | Yes — the query options go in a `text/plain` body (see [Long filters and `POST /$query`](#long-filters-and-post-query)) |

*(Source: Prophet 21 SDK, Data Services reference guide, served from your own middleware at `{middleware}/docs/p21sdk/index.html#/data/reference-guide`. The `in`, `$apply` and `$query` rows are from testing on play 26.1.5950.0, 2026-10-29: `$apply=aggregate($count as n)`, `$apply=groupby((company_id))` and a `groupby` with an `aggregate` each returned HTTP 200 and ordinary `oe_hdr` rows.)*

---

## Endpoints

| Endpoint | Purpose |
|----------|---------|
| `/odataservice/odata/table/{tablename}` | Query a database **base table** |
| `/odataservice/odata/view/{viewname}` | Query a database **view** |
| `/odataservice/odata/table/$metadata` | Schema document — every exposed base table and column |
| `/odataservice/odata/view/$metadata` | Schema document — every exposed view and column |

> **`table` and `view` are two separate surfaces, and an object appears on exactly one of them.** Ask for a view on the `table` path, or a base table on the `view` path, and you get an **empty-bodied 404** — the same response as a name that does not exist at all. See [The table/view split](#the-tableview-split-and-the-404-it-produces).

### Base URL Example

```http
https://play.example.com/odataservice/odata/table/supplier
```

> **Base host, not ui_server:** OData runs on the P21 **base host** — unlike the Transaction and Interactive APIs, it does **not** use the UI server URL returned by the router endpoint. Don't prefix OData paths with the ui_server.

### Discovering What's Exposed (`$metadata`)

`$metadata` hangs off the **collection path**, not the service root: `/odataservice/odata/table/$metadata` works, while `/odataservice/odata/$metadata` returns **404**. (The correct path is the one echoed in every response's `@odata.context`.)

The document is **JSON CSDL**, not the XML EDMX you may expect, and it is large — roughly 4 MB and ~3,400 tables on a stock tenant. Exposed tables are the keys of `ns.container`:

```python
"""Check what tables are exposed via OData $metadata."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    response = client.get(
        f"{BASE_URL}/odataservice/odata/table/$metadata",
        headers=headers,
        timeout=300,  # ~4 MB payload; the shared client's 120s default is tight
    )
    response.raise_for_status()
    metadata = response.json()
    tables = [name for name in metadata["ns"]["container"] if not name.startswith("$")]
    print(f"{len(tables)} tables exposed")           # e.g. 3394
    print("po_hdr exposed?", "po_hdr" in tables)
```

This is the quickest way to answer "is this table actually exposed to Data Services?" before debugging a 404 — and to find the real name of a table you're guessing at.

**The same document also answers "what are this table's real column names" — check it before guessing a `$select`, not after a 404.** Each table is a JSON CSDL `EntityType`, keyed by table name **under its DB schema** (`dbo` for base tables — not under `ns`, which only holds `ns.container`'s table *list*, no column detail). Every other key on the `EntityType` object is a column name (`$Kind`/`$Key` are the only non-column keys; a property with no `$Type` at all defaults to `Edm.String`):

```python
# Continuing from the client/metadata above; needs Accept: application/json — this endpoint
# answers in XML EDMX by default (see the token endpoint's own default-XML behavior, docs/00).
entity_type = metadata["dbo"]["address"]          # schema first, then table name
columns = [k for k in entity_type if not k.startswith("$")]
print(columns)   # e.g. ['id', 'name', 'mail_address1', 'mail_address2', 'mail_city', ...]
```

This is the address table's actual answer: the mailing columns are `mail_address1`/`mail_city`/`mail_postal_code`/`mail_country` (not `address1`/`city`), which cost a 404 to discover the hard way once — see [Common Tables](#common-tables) for the full verified list. Checking `$metadata` first avoids that round trip entirely; it is the authoritative schema, not a cache of it. Verified live against a real `dbo.address` `EntityType`, 26.1, September 2026 — including catching a first draft of this exact note that guessed the wrong key path (`ns.address` / `$Properties`) before checking the real response.

> **Newly created tables need a manual refresh.** A table added after the service started (e.g. a new UDT) is absent from `$metadata` and 404s on query until **SOA Admin → Refresh OData API service** is run. See [Schema Refresh](#odata-schema-refresh).

### The table/view split, and the 404 it produces

The two collection paths partition the database exactly, by `INFORMATION_SCHEMA.TABLES.TABLE_TYPE`. Measured on a production tenant (September 2026) and matched against the SQL catalogue on the same database:

| | `table/$metadata` | `view/$metadata` | SQL catalogue |
|---|---|---|---|
| Entity types exposed | **3,409** | **3,759** | 3,409 `BASE TABLE`, 3,759 `VIEW` |
| Objects on both surfaces | \- | \- | **0 overlap** |
| Payload size | ~4.1 MB | ~6.3 MB | — |

Every base table is on `table`, every view is on `view`, and nothing is on both. The practical consequences:

- **Asking the wrong path returns an empty-bodied 404**, identical to the response for a name that doesn't exist. `GET /odataservice/odata/table/p21_view_oe_hdr` → 404; `GET /odataservice/odata/view/p21_view_oe_hdr` → 200. `GET /odataservice/odata/view/oe_hdr` → 404; on `table` it returns 252 columns. A 404 here means *wrong surface, wrong column name, or wrong object* — it is not a permissions signal.
- **Don't infer the surface from the name.** `class_expansion_view` is a `BASE TABLE` despite the suffix, so it lives on `table` and 404s on `view`. The object's `TABLE_TYPE` decides, never its name.
- **Check the matching `$metadata` before concluding something is unexposed.** A view missing from `table/$metadata` proves nothing — all 3,759 of them are missing from it.
- **User-defined tables are fully readable**, and this is not obvious from the table list: P21's own `*_ud` tables (`oe_hdr_ud`, `oe_line_ud`, `inv_mast_ud`, `customer_ud`, `supplier_ud`, `location_ud`, `po_line_ud`) and site-custom base tables alike are ordinary base tables on the `table` surface.
- **Object names are case-insensitive.** `Custom_Alerts`, `custom_alerts` and `CUSTOM_ALERTS` all resolve.

The 25 [Enterprise/Global Search views](#enterpriseglobal-search-views-p21_view_es_) documented below are on the `view` surface, which is why they do not appear in `table/$metadata`.

### One object name is unreachable regardless of surface: `bin`

`GET /odataservice/odata/table/bin` and `GET /odataservice/odata/view/bin` **both 404** — with a raw IIS "404 - File or directory not found" HTML page, not the normal OData JSON 404 body every other missing-object case in this section produces. Verified live on 26.1.5950.0, every casing tried (`bin`, `Bin`), both surfaces, with and without a `$select`/`$filter`.

The table itself is real — `bin.$Key` appears in `table/$metadata`, and its data is reachable indirectly through `inv_loc.primary_bin` and the `bin_ud` extension table (which resolves fine; only the bare name `bin` fails). The most likely explanation is a routing collision: `bin` is also IIS's own reserved name for a website's compiled-assemblies folder, and something in the URL rewrite chain in front of the OData service appears to intercept a path segment named exactly `bin` before it reaches the OData handler — which would explain why the failure looks like a static-file 404 rather than an application-level one. Not confirmed against IIS configuration directly; recorded as an observed, reproducible symptom.

**Read `bin` data through a join instead.** `inv_loc.primary_bin` and `inv_loc.location_id` cover the common case (an item's primary bin at a location); for other bin attributes, `bin_ud` (its user-defined-field extension table) is reachable normally and may carry what you need.

### Read P21 users from `p21_view_users`, not `table/users`

Read P21 user accounts from the `p21_view_users` view on the `view` surface, and **always send `$select`**. The view carries every column of the `users` table, 158 of them, including four password columns: `password`, `order_validation_password`, `bypass_check_verify_password` and `docstar_server_password`. A read without `$select` returns all four.

```http
GET /odataservice/odata/view/p21_view_users?$select=id,name,email_address,role_uid,delete_flag&$filter=delete_flag eq 'N'&$top=500
```

What each path returns, verified on a test tenant and read-only on production, both on 26.1.6004.0 (November 2026):

| Request | Password grant | Consumer key |
|---|---|---|
| `table/users?$top=1` | **200** with `{"value":[]}` | **401** `You are not authorized to access API. Please contact administrator to get access.` |
| `table/users?$select=id&$top=1` | **404** `Could not find a property named 'id' on type '.'.` | 401 |
| `view/p21_view_users?$select=id,name&$top=2` | **200**, two rows | 401 when the key's allow-list does not name the view |
| `view/p21_view_users?$select=id&$filter=delete_flag eq 'N'&$count=true` | 200, every active user and `@odata.count` | 401, as above |

**Why `table/users` reads nothing: two tables share the name.** OData exposes the base tables of every database schema under the bare table name, with no schema prefix. On the tenants tested, `dbo` and five other schemas hold tables, and one of those schemas, added by the site, holds a second table named `users`. The service document then lists `users` twice, `$metadata` holds both types (`dbo.users`, 158 columns, and the other schema's 13-column `users`), and the container binds the `users` entity set to the other schema's type. Every `$select` and `$filter` on `users` then fails against a type named `'.'`, the other table's own columns included, and a read without `$select` returns an empty list. A table in the same schema whose name is not taken twice reads normally by its bare name. No scope or permission setting repairs a name collision.

Check the service document (`GET /odataservice/odata/table`) for a name listed twice before you trust an empty read. Any table whose name exists in two schemas breaks the same way; read it through a `dbo` view instead.

What is and is not settled:

- **Consumer keys are refused `table/users` even when the allow-list names it.** The key's decoded `aud` claim listed `users` as an exact entry, and the token was minted immediately before the call; every other table in the list returned 200 with the same token. A P21 system administrator confirmed that withholding `users` from consumer keys is intended behavior.
- **A consumer key reads a view only if its allow-list names it** ([API Scopes](00-Authentication.md#the-odata-allow-list-is-baked-into-the-token-and-these-tokens-never-expire)). The key tested did not name `p21_view_users` and got 401; a site view named in the same key's list reads with 200. Whether naming `p21_view_users` itself opens it was not tested.
- **A tenant whose database holds only `dbo.users` was not available.** The earlier reading that the empty password-grant read is a deliberate withholding was made on these same tenants, so it does not tell the two causes apart. On a tenant with a second `users` table, the collision alone explains the empty read.
- **`/$count` is not evidence either way.** `table/users/$count` answers 404 `Value cannot be null. (Parameter 'elementType')`, and so does `table/customer/$count`; see [$count](#count-get-count).

<!-- tabs -->

```python
"""List active P21 users through the p21_view_users view, naming every column (the view carries password columns)."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PAGE = 500
# ---------------------------------------------------------------------------

# Name every column you read. Without $select the view returns all 158 columns,
# password, order_validation_password, bypass_check_verify_password and
# docstar_server_password among them.
COLUMNS = "id,name,email_address,role_uid,default_location_id,delete_flag"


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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    users, skip = [], 0
    while True:
        # The view is on the view surface; table/users reads nothing useful (see above).
        r = client.get(f"{BASE_URL}/odataservice/odata/view/p21_view_users", params={
            "$select": COLUMNS,
            "$filter": "delete_flag eq 'N'",
            "$orderby": "id",
            "$top": str(PAGE), "$skip": str(skip),
        })
        r.raise_for_status()
        rows = r.json()["value"]
        users += rows
        if len(rows) < PAGE:
            break
        skip += PAGE
    print(f"{len(users)} active users")
    for u in users[:10]:
        print(f"  {u['id']:<20} {u['name'] or '':<30} role_uid={u['role_uid']}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const int Page = 500;
// ---------------------------------------------------------------------------

// Name every column you read. Without $select the view returns all 158 columns,
// password, order_validation_password, bypass_check_verify_password and
// docstar_server_password among them.
const string Columns = "id,name,email_address,role_uid,default_location_id,delete_flag";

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

var users = new List<JsonElement>();
for (var skip = 0; ; skip += Page)
{
    // The view is on the view surface; table/users reads nothing useful (see above).
    var url = $"{BaseUrl}/odataservice/odata/view/p21_view_users" +
              $"?$select={Columns}&$orderby=id&$top={Page}&$skip={skip}" +
              "&$filter=" + Uri.EscapeDataString("delete_flag eq 'N'");
    using var r = await client.GetAsync(url);
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var rows = d.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
    users.AddRange(rows);
    if (rows.Count < Page)
    {
        break;
    }
}

Console.WriteLine($"{users.Count} active users");
foreach (var u in users.Take(10))
{
    var name = u.GetProperty("name").ValueKind == JsonValueKind.Null ? "" : u.GetProperty("name").GetString();
    Console.WriteLine($"  {u.GetProperty("id").GetString(),-20} {name,-30} role_uid={u.GetProperty("role_uid")}");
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

Both programs ran on the test tenant on 26.1.6004.0 and listed the same active users, with a page of 500 and again with a page of 50 (several pages).

> **Credit:** *@mrwuss* — `users` withheld from consumer keys verified on production and a test tenant on 26.1, September 2026, with a second integrator reporting the same consumer-key 401 on another play middleware host and on live ([#164](https://github.com/mrwuss/p21-api-documentation/issues/164)). The name collision and the `p21_view_users` path verified on both tenants on 26.1.6004.0, November 2026 ([#286](https://github.com/mrwuss/p21-api-documentation/issues/286)).

---

### Read-after-write consistency

Every write recipe in this repo verifies a [Transaction API](03-Transaction-API.md) write by reading it back over OData (or `/transaction/get`) **immediately** afterward — no delay, no retry. That pattern is now a tested fact, not just an accident of every example happening to work: **125 back-to-back single-field writes (`inv_mast.item_desc` via the `Item` service), each followed instantly by an OData `table:` read-back of the same field, returned zero stale reads** — 75 sequential plus 50 more across 5 concurrently-writing items (26.1, September 2026). The OData `table:` surface reflects a Transaction API write with no observable lag, at least at this scale.

What this does **not** establish, so do not over-read it:

- **Only the `table:` surface was tested.** `inv_mast`/`Item` has no matching `view:` object to compare against (`$metadata` confirms no `item`/`inv_mast`/`v_item` view exists — [Discovering What's Exposed](#discovering-whats-exposed-metadata)); whether a `view:` object (which may be backed by its own query/cache layer) lags is unconfirmed.
- **This was light load** (5 concurrent writers, single tenant), not a stress test. Heavier concurrent write volume, a busier tenant, or a different middleware deployment could behave differently.
- **This is a snapshot of one build.** Re-verify before relying on it as a hard invariant if the tenant's P21 or middleware version changes — see the [2026.1 breaking-changes registry](14-Breaking-Changes.md) for how much this platform's behavior moves between builds.

Within those bounds: a downstream integration treating an immediate post-write OData mismatch as a hard data-integrity alarm (no retry, no grace period) is not chasing a phantom on this surface — verified `table:` reads have not lagged a `Transaction` write in any attempt made here.

---

## Authentication

Include the Bearer token in the Authorization header:

```http
GET /odataservice/odata/table/supplier HTTP/1.1
Host: play.example.com
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Accept: application/json
```

See [Authentication](00-Authentication.md) for token generation.

### Prerequisites (User Credential Auth Only)

If you authenticate with **User Credentials** (username/password), a valid token alone is **not enough**. The P21 user must also have two permissions configured in the P21 Desktop Client:

1. **User Maintenance** → Application Security → **"Allow OData API Service"** = Yes
2. **Role Maintenance** → Dataservice Permission → **Allow** the specific tables/views being queried

Without these, you'll get a `"You are not authorized to access API"` error even with a valid token.

> **Consumer Key** authentication skips these requirements - access is controlled by the key's API scope instead. See [Authentication - P21 Permissions](00-Authentication.md#p21-permissions-user-credential-auth) for full setup details and screenshots.

---

## Query Parameters

All OData query parameters are prefixed with `$`.

### $select - Choose Fields

Return only specific fields:

```http
/odata/table/supplier?$select=supplier_id,supplier_name
```

Return every field (the same columns as leaving `$select` out):

```http
/odata/table/supplier?$select=*
```

> ⚠️ **An unknown `$select` column returns 404, not 400.** Naming a column that doesn't exist fails the whole request with an empty-bodied **404** — indistinguishable at a glance from "table not exposed" or "no permission". If a table you know exists suddenly 404s, drop the `$select` and retry before chasing Data Service permissions; a misremembered column name (e.g. `line_number` on `invoice_line`, which actually has `line_no`) is the more common cause. Verified on 2026.1; the `invoice_line` example re-run on play 26.1.6004.0.

### $filter - Filter Results

Filter records based on conditions:

```http
/odata/table/supplier?$filter=supplier_id eq 10050
```

Dates are bare `yyyy-MM-dd` literals, and `now()` is not supported — see [Non-Expired Records](#non-expired-records).

To filter on a date **and time**, write an unquoted ISO 8601 literal with a `T` and a UTC offset: `2026-11-05T10:16:00Z`, `2026-11-05T10:16:00-05:00` or `2026-11-05T10:16:00.234-05:00`. `date_last_modified` is an `Edm.DateTimeOffset`, and each near miss fails the whole request with a 404:

| Literal | Result |
|---|---|
| `2026-11-05T10:16:00` (no offset) | 404 `The DateTimeOffset text '2026-11-05T10:16:00' should be in format 'yyyy-mm-ddThh:mm:ss('.'s+)?(zzzzzz)?'` |
| `2026-11-05 10:16:00Z` (a space instead of `T`) | 404 `Syntax error at position 35 in 'date_last_modified gt 2026-11-05 10:16:00Z'` |
| `'2026-11-05T10:16:00Z'` (quoted) | 404 `A binary operator with incompatible types was detected. Found operand types 'Edm.DateTimeOffset' and 'Edm.String'` |

> ⚠️ **Encode a `+` offset as `%2B`.** In a hand-built URL, `+02:00` decodes to a space, the server sees no offset, and you get the first 404 above. Passing the filter through your HTTP client's query-parameter API (`params=` in `httpx`, `Uri.EscapeDataString` in C#) encodes it for you.

*Verified on play 26.1.6004.0 against `supplier.date_last_modified`, November 2026.*

> **Credit:** [Brian Powell Jr](https://github.com/BPowell76) — reported the date-time format gap ([#256](https://github.com/mrwuss/p21-api-documentation/pull/256)).

#### Date-time offsets: what P21 returns and what a filter compares

P21 stores dates and times as the database server's local wall-clock time, with no time zone. OData adds an offset on the way out and removes one on the way in, and the two directions do not agree. Verified read-only on a test tenant and production, 26.1.6004.0, in November 2026, against `oe_hdr.date_created` (`Edm.DateTimeOffset`) on a server in US Central time, with the stored values read in SQL:

- **Every value comes back with the server's offset at the time of the request.** In November a value stored `2017-07-20 12:36:12` comes back `2017-07-20T12:36:12-06:00`, although daylight time (`-05:00`) was in force that day. A January value comes back with `-06:00`, which is right for its date.
- **A literal with an explicit offset is converted to server-local time with daylight saving applied.** So the July value, sent back exactly as it was returned, does not match its own row: `12:36:12-06:00` is 13:36 Central daylight time. `12:36:12-05:00` and `17:36:12+00:00` match it.
- **A `Z` literal is compared as wall-clock time, not as UTC.** `2017-07-20T12:36:12Z` matches the July row, and `2026-01-15T10:02:02.41Z` matches a January row stored at 10:02:02.41. A client that converts to UTC and sends `Z` misses by five or six hours. Do not build on this; send an explicit offset.

| Literal sent for the July row (stored 12:36:12) | Matches |
|---|---|
| `2017-07-20T12:36:12-06:00` (as returned) | no |
| `2017-07-20T12:36:12-05:00` | yes |
| `2017-07-20T17:36:12+00:00` | yes |
| `2017-07-20T12:36:12Z` | yes |
| `2017-07-20T12:36:12+00:00` | no |

**To filter on a value you read, drop the returned offset and attach the offset in force on that date in the server's time zone.** Treat a returned value as wall-clock time, and convert it to UTC, if you need to, with the server's time-zone rules, not with the offset in the response. Values whose date is in the same daylight-saving period as the request round-trip unchanged; the others are off by one hour. A delta sync that stores a returned stamp and filters `ge` on it is exposed when the stamp and the next run fall on opposite sides of a clock change ([below](#separator-insensitive-item-lookup-keep-folded-ids-and-sync-on-date_last_modified)).

<!-- tabs -->

```python
"""Turn a date-time OData returned into a filter literal that matches it, in summer and winter alike."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo   # Python 3.11+; on Windows also pip install tzdata

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
SERVER_TZ = ZoneInfo("America/Chicago")   # the time zone of P21's database server
DAYS = ["2025-07-15", "2026-01-15"]       # one day in daylight time, one in standard time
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


def wall_clock(value: str) -> datetime:
    """The stored local time: OData appends today's server offset, so drop it."""
    return datetime.fromisoformat(value).replace(tzinfo=None)


def literal(wall: datetime) -> str:
    """A filter literal carrying the offset in force on that date, as the filter expects."""
    return wall.replace(tzinfo=SERVER_TZ).isoformat()


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    url = f"{BASE_URL}/odataservice/odata/table/oe_hdr"

    def matches(order_no: str, lit: str) -> int:
        r = client.get(url, params={
            "$select": "order_no",
            "$filter": f"order_no eq '{order_no}' and date_created eq {lit}",
        })
        r.raise_for_status()
        return len(r.json()["value"])

    for day in DAYS:
        start = literal(datetime.fromisoformat(day))
        r = client.get(url, params={
            "$select": "order_no,date_created",
            "$filter": f"date_created ge {start}",
            "$orderby": "date_created", "$top": "1",
        })
        r.raise_for_status()
        row = r.json()["value"][0]
        returned = row["date_created"]
        fixed = literal(wall_clock(returned))
        print(f"order {row['order_no']}: returned {returned}")
        print(f"  filter on the value as returned: {matches(row['order_no'], returned)} row(s)")
        print(f"  filter on {fixed}: {matches(row['order_no'], fixed)} row(s)")
```

```csharp
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string ServerTz = "America/Chicago";           // the time zone of P21's database server
string[] days = ["2025-07-15", "2026-01-15"];        // one day in daylight time, one in standard time
// ---------------------------------------------------------------------------

var zone = TimeZoneInfo.FindSystemTimeZoneById(ServerTz);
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
var url = $"{BaseUrl}/odataservice/odata/table/oe_hdr";

foreach (var day in days)
{
    var start = Literal(DateTime.Parse(day, CultureInfo.InvariantCulture));
    var row = (await GetRows($"?$select=order_no,date_created&$orderby=date_created&$top=1&$filter=" +
                             Uri.EscapeDataString($"date_created ge {start}")))[0];
    var orderNo = row.GetProperty("order_no").GetString();
    var returned = row.GetProperty("date_created").GetString()!;
    var fixedLiteral = Literal(WallClock(returned));
    Console.WriteLine($"order {orderNo}: returned {returned}");
    Console.WriteLine($"  filter on the value as returned: {await Matches(orderNo!, returned)} row(s)");
    Console.WriteLine($"  filter on {fixedLiteral}: {await Matches(orderNo!, fixedLiteral)} row(s)");
}

async Task<int> Matches(string orderNo, string literal) =>
    (await GetRows("?$select=order_no&$filter=" +
                   Uri.EscapeDataString($"order_no eq '{orderNo}' and date_created eq {literal}"))).Count;

async Task<List<JsonElement>> GetRows(string query)
{
    using var r = await client.GetAsync(url + query);
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
}

// The stored local time: OData appends today's server offset, so drop it.
static DateTime WallClock(string value) =>
    DateTimeOffset.Parse(value, CultureInfo.InvariantCulture).DateTime;

// A filter literal carrying the offset in force on that date, as the filter expects.
string Literal(DateTime wall) =>
    new DateTimeOffset(wall, zone.GetUtcOffset(wall)).ToString("yyyy-MM-ddTHH:mm:ss.FFFFFFFzzz", CultureInfo.InvariantCulture);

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

Both programs ran on the test tenant on 26.1.6004.0 (Python with `tzdata` installed): for a July 2025 order the value as returned matched 0 rows and the corrected literal matched 1; for a January 2026 order both matched 1.

> **Credit:** *@mrwuss* — lead from an integration's clock proof, verified on a test tenant and production, November 2026 ([#291](https://github.com/mrwuss/p21-api-documentation/issues/291)).

### $orderby - Sort Results

Sort by one or more fields:

```http
/odata/table/supplier?$orderby=supplier_name asc
```

### $top - Limit Results

Return only N records:

```http
/odata/table/supplier?$top=10
```

### $skip - Pagination

Skip N records (combine with $top for paging):

```http
/odata/table/supplier?$skip=20&$top=10
```

> **No `@odata.nextLink`:** P21's OData responses do **not** include a continuation link. Paging is entirely client-driven with `$skip`/`$top` — loop until a page comes back with fewer rows than `$top` (or track `@odata.count`). See the [Pagination Helper](#pagination-helper).
>
> **The service will not save you from yourself here.** Re-confirmed on 26.1.5940.0: a `$select` with no `$top` against `p21_view_oe_hdr` returned **806,503 rows in a single response** — no truncation, no continuation link, no server-side cap. An unbounded query is not a page-one query; it is the whole table, materialized in your process. **Always send `$top`.**
>
> **A deep `$skip` page can cost more than the whole read.** On a view that computes its rows, each page re-reads every row before its offset, and past about 30 s P21 answers HTTP 404 `Execution Timeout Expired.` For a full read of a large object, page on the key instead; see [Deep pages: page on the key, not `$skip`](#deep-pages-page-on-the-key-not-skip).

### $count - Get Count

Include total count in response:

```http
/odata/table/supplier?$count=true
```

Send `$count=true` as a query option. The `/$count` path segment answers HTTP 404 `Value cannot be null. (Parameter 'elementType')` on each collection tried, on both surfaces (`table/customer/$count`, `view/p21_view_oe_hdr/$count`; test tenant, 26.1.6004.0, November 2026).

---

## Filter Expressions

### Comparison Operators

| Operator | Meaning | Example |
|----------|---------|---------|
| `eq` | Equal | `$filter=supplier_id eq 10050` |
| `ne` | Not equal | `$filter=status ne 'Inactive'` |
| `gt` | Greater than | `$filter=amount gt 100` |
| `ge` | Greater or equal | `$filter=date ge 2025-01-01` |
| `lt` | Less than | `$filter=quantity lt 50` |
| `le` | Less or equal | `$filter=price le 99.99` |

### Logical Operators

| Operator | Example |
|----------|---------|
| `and` | `$filter=supplier_id eq 10050 and row_status_flag eq 704` |
| `or` | `$filter=status eq 'A' or status eq 'B'` |
| `not` | `$filter=not endswith(name,'Inc')` |

> ⚠️ **`in` is accepted and silently ignored.** `$filter=id in (2,3,4)` returns HTTP 200 with **every row in the table** — the filter is discarded without a warning, unlike a genuine syntax error, which 404s. Match multiple values with an `or` chain instead, and keep it inside the [length limits](#long-filters-and-post-query). Verified on 26.1.5910.3 and again on 26.1.5950.0 — see [Avoiding N+1 Query Patterns](#avoiding-n1-query-patterns).

### String Functions

| Function | Example |
|----------|---------|
| `startswith` | `$filter=startswith(supplier_name,'ABC')` |
| `endswith` | `$filter=endswith(supplier_name,'Inc')` |
| `contains` | `$filter=contains(description,'filter')` |

### Null Checks

```http
$filter=expiration_date eq null
$filter=notes ne null
```

### The right-hand side is always a literal — you cannot compare two columns

Every comparison in `$filter` is *column operator literal*. Naming a second column on the right does not compare the two; the service takes the name as a literal value and tries to convert it to the left column's type. **On a typed column that fails loudly. On a string column it succeeds and quietly returns the wrong answer.**

| Filter | Result |
|---|---|
| `total_amount gt 0` | 200 — literal, works as expected |
| `total_amount gt amount_paid` | **404** `Failed to convert parameter value from a String to a Decimal.` |
| `order_date lt invoice_date` | **404** `Failed to convert parameter value from a String to a DateTime.` |
| `total_amount sub amount_paid gt 0` | **404** — same conversion error; arithmetic across two columns is not a way around it |
| `bill2_name eq ship2_name` | **200 — and zero rows** |

That last row is the hazard. The same predicate in SQL matches **739,355** rows on the tenant it was measured against; over OData it returns HTTP 200, `@odata.count: 0`, and an empty `value` array, because it was evaluated as `bill2_name eq 'ship2_name'`. Nothing in the response distinguishes "no rows match" from "your filter did not mean what you wrote" — this is the same class of silent-success trap as [`in` being accepted and ignored](#logical-operators).

**Do the comparison client-side.** Filter server-side on what the service *can* evaluate — literals, and flag columns that already encode the answer — then compare columns in your own code:

```http
# wrong: silently or loudly fails
$filter=total_amount gt amount_paid

# right: filter on the flag P21 maintains for exactly this question,
# then compute the balance yourself
$filter=paid_in_full_flag eq 'N' and invoice_type eq 'IN'
```

Where a derived comparison has to happen in the database — an aging report, a reconciliation — that is a reason to reach for SQL or a purpose-built view rather than OData.

### Long filters and `POST /$query`

A long `or` chain runs into two separate limits. Both return HTTP 404, the status this service also uses for a missing table or a bad column name, so read the body before you debug the query: the first limit answers with an IIS HTML page, the second with a one-line message.

| Limit | Value | What you get past it |
|---|---|---|
| Query string on a `GET` | **8,192 characters**, URL-encoded | HTTP **404** with an IIS HTML page, *"404 - File or directory not found."* At about 16 KB, HTTP 400 *"The size of the request headers is too long"*, then HTTP 414. |
| Terms in one flat `or` chain | **799** | HTTP **404**, `Recursion depth exceeded allowed limit.` The limit holds for `GET` and `POST` alike. |

The first limit binds first on a `GET`: 220 terms of the form `order_no eq 'NNNNNNN'` (seven-digit order numbers) fit in 8,167 characters, and 221 do not. The count depends on how long each term is, so measure the encoded query string, not the term count.

**`POST {collection}/$query` removes the query-string limit.** Send the same options you would put after the `?` as the request body, with `Content-Type: text/plain`. The body can be plain or URL-encoded. `application/json` and `application/x-www-form-urlencoded` bodies return HTTP 500.

```http
POST /odataservice/odata/table/oe_line/$query
Content-Type: text/plain
Accept: application/json

$select=order_no,line_no&$orderby=order_no,line_no&$top=10000&$skip=0&$filter=order_no eq '500100' or order_no eq '500101'
```

It works on both the `table` and `view` surfaces, and `$select`, `$orderby`, `$top`, `$skip` and `$count` behave as they do on a `GET`.

**The term limit still applies.** Keep each flat chain under 800 terms, or group the terms in parentheses: `(a or b or ... ) or (c or d or ...)` with 50 terms in each group returned HTTP 200 and 1,969 `oe_hdr` rows for 2,000 consecutive order numbers in one call.

*(Verified on play 26.1.5950.0, 2026-10-29, against `oe_hdr`, `oe_line` and `p21_view_oe_line`. Both limits are server configuration, so a different tenant can have different values.)*

For a worked example that batches order numbers through `$query`, see [Order lines carry no header status](#order-lines-carry-no-header-status-read-the-headers-first).

---

## Common Patterns

### Active Record Filter

P21 tracks record status two different ways, and **using the wrong one 404s the whole request**. Check which column the table actually has before filtering.

**Tables with `row_status_flag`** (e.g. `price_page`, `customer_salesrep`). The values are `code_p21` codes — confirmed against those tables on 26.1:

| `row_status_flag` | Meaning |
|---|---|
| `704` | Active |
| `705` | Inactive |
| `700` | Delete (soft-deleted) |

```http
$filter=row_status_flag eq 704
```

This filter matters more than it looks: soft-deleted rows are not removed, so they accumulate. On the tenants tested, **297 of 300 sampled `price_page` rows were `700` (deleted)**, and `customer_salesrep` held **12,060 rows at `700` against 20,201 at `704`** — an unfiltered query returns dead data, in the `price_page` case overwhelmingly so.

A deleted row also keeps its old values (`customer_salesrep` rows at `700` still carry their last `commission_percentage`), so an unfiltered read isn't merely noisy — it reports retired records with live-looking data. The write side of the same flag is in [03 § Removing a Salesrep Grid Row](03-Transaction-API.md#customer-service-removing-a-salesrep-grid-row): the Transaction API sets it with the **label** (`Delete`), not the code.

**Tables with `delete_flag`** — `customer`, `supplier`, `inv_mast` and many others have **no `row_status_flag` at all**. They use a `'Y'`/`'N'` char column:

```http
$filter=delete_flag eq 'N'
```

> ⚠️ **Filtering on the wrong column fails loudly — and misleadingly.** `supplier?$filter=row_status_flag eq 704` returns **404** with `Could not find a property named 'row_status_flag' on type 'dbo.supplier'`. A bare 404 from this API is easy to misread as "table not exposed" or "no permission", so check the column first: `GET /odataservice/odata/table/{name}?$top=1` and look at the keys.
>
> **Quoting a numeric key fails the same way.** `customer_salesrep?$filter=customer_id eq '100198'` also returns **404** — `A binary operator with incompatible types was detected. Found operand types 'Edm.Decimal' and 'Edm.String'`. Many `*_id` columns (`customer_salesrep.customer_id`, `ship_to_salesrep.ship_to_id`) are `Edm.Decimal` even though the value looks like an identifier string, so send it bare: `customer_id eq 100198`. The same `$top=1` probe answers this too — a quoted value in the response means a string column. Note the asymmetry with the Transaction API, where every `Value` you write is a string regardless of column type.

### Company Scoping — `company_id` vs `company_no`

The company code is the same value everywhere (`"ACME"`), but **the column that holds it has two different names**, and a third group of tables doesn't carry it at all. Verified on 26.1.5910.3:

| Column | Tables (verified) |
|---|---|
| `company_id` | `oe_hdr`, `customer`, `inv_loc`, `contacts` |
| **`company_no`** | `po_hdr`, `po_line`, `invoice_hdr` |
| *(neither)* | `supplier`, `inv_mast`, `address` — these records are not company-scoped |

Purchasing and invoicing use `company_no`; order entry, customers and inventory locations use `company_id`. There is no way to infer which from the table's subject matter, and guessing wrong produces the **404** described above rather than an empty result — `po_hdr?$select=po_no,company_id` fails outright.

> **The API's field names are not the column names.** The `m_reprintpurchaseorders` report takes its criteria field as **`company_id`**, even though the underlying `po_hdr` column is `company_no`. Window/service field names and database column names are separate namespaces throughout P21 — take criteria names from `GET /api/v2/definition/{service}` and column names from the table itself, and don't translate between them.

### Non-Expired Records

To filter out expired records, compare `expiration_date` against a date value:

```http
$filter=expiration_date ge 2025-01-01
```

**Warning:** The `now()` function is not supported in P21 OData. Using it will return a 404 error:

```http
# DOES NOT WORK - returns 404
$filter=expiration_date ge now()

# CORRECT - use explicit date
$filter=expiration_date ge 2025-12-28
```

For date-relative queries, calculate the date in your application code:

> Full runnable version: [Code Examples](#code-examples) — the same `params`/`filter` pattern shown below is used in a complete, authenticated query in the Filtered Query example.

<!-- tabs -->

**Python**

```python
from datetime import date, timedelta

tomorrow = (date.today() + timedelta(days=1)).isoformat()
filter_expr = f"expiration_date ge {tomorrow}"
```

**C#**

```csharp
var tomorrow = DateTime.Today.AddDays(1).ToString("yyyy-MM-dd");
var filterExpr = $"expiration_date ge {tomorrow}";
```

<!-- /tabs -->

### No Joins — Chain Queries by UID

P21 OData has **no joins**: each request hits a single table or view. To traverse relationships, chain queries on the `_uid` key columns — every child table carries its parent's uid. Example, walking a job contract down to its bins and item IDs:

```text
job_price_hdr    $filter=contract_no eq 'JOB-1001'          → job_price_hdr_uid
job_price_line   $filter=job_price_hdr_uid eq {uid}        → job_price_line_uid, inv_mast_uid
job_price_bin    $filter=job_price_line_uid eq {line_uid}  → min_qty / max_qty / reorder_qty ...
inv_mast         $filter=inv_mast_uid eq {im_uid}          → item_id
```

Two ways to avoid long chains:

- **Check for a pre-joined view first.** Many `p21_view_*` views already join the common paths (e.g. `p21_view_bin`) — query `/odataservice/odata/view/{viewname}` instead of chaining tables.
- **Batch the lookups** — collect the uids from one query and fetch the next level with an `or`-combined filter rather than one call per row (see [Avoiding N+1 Query Patterns](#avoiding-n1-query-patterns)).

### Order lines carry no header status: read the headers first

`completed`, `approved` and `projected_order` (the quote flag) exist only on `oe_hdr`. Neither `oe_line` nor the `p21_view_oe_line` view has them; the lines carry their own `complete`, `cancel_flag` and `delete_flag`, which describe the line, not the order. To work on the lines of open orders, filter the headers, then fetch the lines for those order numbers in batches. Filtering the lines by order-number range or by line `complete` alone pulls in lines from completed orders and quotes.

This program totals `extended_price` across the lines of open orders. It sends both queries through [`POST /$query`](#long-filters-and-post-query), so one request carries 500 order numbers, and it parses the prices as decimals (see [Decimals arrive as JSON numbers](#decimals-arrive-as-json-numbers)):

<!-- tabs -->

**Python**

```python
"""Total the open order lines: read the headers, then their lines through POST /$query."""
import json
import re
from decimal import Decimal

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
COMPANY_ID = "ACME"                       # oe_hdr.company_id to total
MAX_ORDERS = 2000                         # stop after this many open orders
BATCH = 500                               # order numbers per request; a flat or-chain fails at 800 terms
PAGE = 10000                              # rows per page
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


def query(client: httpx.Client, headers: dict, path: str, options: str) -> list:
    """POST the query options as text/plain; parse decimals as Decimal, not float."""
    r = client.post(
        f"{BASE_URL}/odataservice/odata/{path}/$query",
        content=options,
        headers={**headers, "Content-Type": "text/plain"},  # JSON or form bodies return 500
    )
    r.raise_for_status()
    return json.loads(r.text, parse_float=Decimal)["value"]


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
    }

    # 1. The status flags live on oe_hdr only; oe_line has none of them.
    header_filter = (
        f"company_id eq '{COMPANY_ID}' and completed eq 'N' and projected_order eq 'N' "
        "and cancel_flag eq 'N' and delete_flag eq 'N'"
    )
    order_nos: list[str] = []
    while len(order_nos) < MAX_ORDERS:
        page = query(client, headers, "table/oe_hdr",
                     f"$select=order_no&$orderby=order_no&$top={PAGE}"
                     f"&$skip={len(order_nos)}&$filter={header_filter}")
        order_nos += [row["order_no"] for row in page]
        if len(page) < PAGE:
            break
    order_nos = order_nos[:MAX_ORDERS]

    # 2. The lines for those orders, BATCH order numbers per request.
    total = Decimal("0")
    line_count = 0
    for i in range(0, len(order_nos), BATCH):
        chain = " or ".join(f"order_no eq '{n}'" for n in order_nos[i:i + BATCH])
        skip = 0
        while True:
            rows = query(client, headers, "table/oe_line",
                         f"$select=order_no,line_no,extended_price&$orderby=order_no,line_no"
                         f"&$top={PAGE}&$skip={skip}"
                         f"&$filter=({chain}) and cancel_flag eq 'N' and delete_flag eq 'N'")
            total += sum((row["extended_price"] for row in rows), Decimal("0"))
            line_count += len(rows)
            skip += len(rows)
            if len(rows) < PAGE:
                break

    print(f"{len(order_nos)} open orders, {line_count} lines, extended price {total}")
```

**C#**

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string CompanyId = "ACME";                      // oe_hdr.company_id to total
const int MaxOrders = 2000;                           // stop after this many open orders
const int Batch = 500;                                // order numbers per request; a flat or-chain fails at 800 terms
const int Page = 10000;                               // rows per page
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
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

// 1. The status flags live on oe_hdr only; oe_line has none of them.
var headerFilter = $"company_id eq '{CompanyId}' and completed eq 'N' and projected_order eq 'N' " +
                   "and cancel_flag eq 'N' and delete_flag eq 'N'";
var orderNos = new List<string>();
while (orderNos.Count < MaxOrders)
{
    var page = await QueryAsync(client, "table/oe_hdr",
        $"$select=order_no&$orderby=order_no&$top={Page}&$skip={orderNos.Count}&$filter={headerFilter}");
    orderNos.AddRange(page.Select(row => row.GetProperty("order_no").GetString()!));
    if (page.Count < Page) break;
}
orderNos = orderNos.Take(MaxOrders).ToList();

// 2. The lines for those orders, Batch order numbers per request.
var total = 0m;
var lineCount = 0;
for (var i = 0; i < orderNos.Count; i += Batch)
{
    var chain = string.Join(" or ", orderNos.Skip(i).Take(Batch).Select(n => $"order_no eq '{n}'"));
    var skip = 0;
    while (true)
    {
        var rows = await QueryAsync(client, "table/oe_line",
            $"$select=order_no,line_no,extended_price&$orderby=order_no,line_no&$top={Page}&$skip={skip}" +
            $"&$filter=({chain}) and cancel_flag eq 'N' and delete_flag eq 'N'");
        // GetDecimal reads the JSON number text exactly; GetDouble would round it.
        total += rows.Sum(row => row.GetProperty("extended_price").GetDecimal());
        lineCount += rows.Count;
        skip += rows.Count;
        if (rows.Count < Page) break;
    }
}

Console.WriteLine($"{orderNos.Count} open orders, {lineCount} lines, extended price {total}");

// --- helpers ---------------------------------------------------------------

// POST the query options as text/plain; JSON or form bodies return 500.
static async Task<List<JsonElement>> QueryAsync(HttpClient client, string path, string options)
{
    var response = await client.PostAsync(
        $"{BaseUrl}/odataservice/odata/{path}/$query",
        new StringContent(options, Encoding.UTF8, "text/plain"));
    response.EnsureSuccessStatusCode();
    using var doc = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    return doc.RootElement.GetProperty("value").EnumerateArray().Select(e => e.Clone()).ToList();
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

// Some middleware answers this endpoint in XML even when asked for JSON.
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

*(Verified on play 26.1.5950.0, 2026-10-29: both programs returned 1,200 open orders, 10,320 lines and the same total in three line requests. The same lines fetched with `GET` in batches of 50 order numbers took 24 requests and returned the same total.)*

---

### Read pick dates by sales order line and release

A sales order line can have a null `pick_date` while its scheduled releases each have a different pick date. Read the schedule before deciding which date to use.

Use these read-only requests with your [bearer token](00-Authentication.md). Replace the example order `1001234`, line `1` and release `2` with your own values. Quote the order number as text. Send the line and release numbers as integers.

```text
GET /odataservice/odata/view/p21_view_oe_hdr?$select=order_no,transit_days&$filter=order_no%20eq%20'1001234'

GET /odataservice/odata/view/p21_view_oe_line?$select=order_no,line_no,pick_date&$filter=order_no%20eq%20'1001234'%20and%20line_no%20eq%201

GET /odataservice/odata/view/p21_view_oe_line_schedule?$select=order_no,line_no,release_no,pick_date&$filter=order_no%20eq%20'1001234'%20and%20line_no%20eq%201%20and%20release_no%20eq%202
```

To check for a schedule, run the last request without the final `and release_no eq 2` condition.

- If the successful query returns no rows for the order and line, use the line's `pick_date`.
- If it returns releases, use the `pick_date` on the matching `release_no`. An empty result for one specific release tells you nothing about other releases. Keep a missing release or null date unknown.

A pick date describes the plan. It does not establish when someone picked the goods or when the carrier collected them. Keep the header's `transit_days` separate. Adding transit days to a planned pick date assumes the carrier collects the goods that day.

On test build `26.1.6004.0`, the header returned `transit_days` as an integer or null. Treat null as unknown. The two pick date fields returned timestamps with offsets when populated, such as `2030-03-04T00:00:00-05:00` (illustrative). One line had a null pick date and two dated releases. Filtering by release number returned only the requested row.

---

### Columns that don't mean what their name says

A column name is a claim about intent, and P21 has a few where the stored value stops matching the intent once a downstream process touches the row. These are read hazards specifically: the value is present, well-typed and plausible, so nothing in the response tells you it is no longer the thing you asked for.

#### `customer.terms_id` is the default for the *next* document, not the terms on an existing one

`customer.terms_id` is the master-file default applied when a document is created. The terms a given invoice was actually billed on live on that invoice: `invoice_hdr.terms_id`, with the resulting date in `invoice_hdr.net_due_date`. The two disagree whenever an account's terms have changed, and an account can carry several sets of terms across its open invoices at once.

This is a read hazard because the master value is the easier one to join to and looks authoritative. Age an invoice against the customer's current terms and the arithmetic silently describes a document that does not exist. A worked case from a production tenant: an account whose master record read `Net 180` had two invoices sitting 142 and 149 days past due — both billed `Net 30`, months before the terms changed. Judged against the master's 180 days they looked comfortably inside terms; judged against their own `net_due_date` they were the oldest receivables on the account.

**Age every invoice on its own `net_due_date`.** Reach for `customer.terms_id` only when you want to know what the *next* document will be billed on. The same applies to `terms_desc`, which is denormalized onto `invoice_hdr` — the invoice's copy is the historical truth, and `terms.terms_id` → `terms.net_days` resolves the master's current meaning.

#### `oe_hdr.completed` is not a boolean — `'T'` is a real third value

`Y` and `N` are what you expect. **`T` marks a document left in an in-progress editing state**, and it is rare enough to miss in a sample: company-wide on a production tenant (September 2026), `Y` 639,247 · `N` 184,408 · **`T` 308**. It matters for two reasons. A filter written as `= 'N'` and one written as `<> 'Y'` disagree on every `T` row, so the choice is never cosmetic. And a `T` row **refuses Transaction API writes** — the record-lock prompt fires and the stateless API answers it `No` — which makes `WHERE completed <> 'T'` the pre-screen for any batch write against orders. See [Order Service — Reassigning the Salesrep](03-Transaction-API.md#order-service-reassigning-the-salesrep).

Do not reach for `process_in_progress_lock` to find these: it was empty (0 rows) on the same tenant while the prompt was firing, and does not back this behaviour.

#### Quotes are `oe_hdr.projected_order = 'Y'` — `quote_type` is empty and there is no `quote_flag`

Looking for the obvious column gets you nothing: `quote_type` is **NULL on every row** in the table, and no `quote_flag` column exists. The flag that actually separates a quote from a live order is `projected_order`. Measured over three months of orders on production: `projected_order = 'Y'` → **0 of 5,469 ever invoiced (0.0%)**; `projected_order = 'N'` → 7,266 of 10,878 invoiced (66.8%, the rest still open or cancelled).

The practical consequence runs in both directions. A query for live documents that does not exclude `'Y'` silently mixes quotes into the order book — 5,469 of 16,347 documents in that window. A query for quotes that filters on `quote_type` returns nothing at all and looks like the site does not use quotes.

#### `po_line.supplier_ship_date` is last-shipment-observed on direct-ship POs, not a supplier promise

On a **direct-ship PO (`po_hdr.po_type = 'D'`)**, confirming the shipment writes the confirmation's ship date down onto `po_line.supplier_ship_date` for **every line on that confirmation** — including quantity that has not shipped. Read the column afterwards and you get the date of the last confirmation, not the date the supplier promised.

**On a partial confirmation, the promise for the open balance is destroyed.** There is nowhere in the PO line to record a reforecast for the unshipped quantity, so the original promise is simply gone:

| `po_no` | line | ordered | received | `supplier_ship_date` | `date_due` |
|---|---|---|---|---|---|
| 500105 | 1 | 200 | 147 | 2026-06-01 | 2026-07-24 |
| 500106 | 1 | 600 | 360 | 2026-05-22 | 2026-06-09 |
| 500107 | 1 | 1200 | 480 | 2026-06-02 | 2026-06-16 |

Each of these has hundreds of pieces still open against a `supplier_ship_date` in the past that describes a shipment covering a fraction of the line.

**It is confined to direct ship, and the split is total.** Verified against a 26.1 tenant (August 2026) across **687,879 receipts, all history, zero exceptions in either direction**:

| `po_hdr.po_type` | receipts | `inventory_receipts_hdr.shipment_date` populated |
|---|---:|---:|
| `D` — direct ship | 233,070 | **100%** |
| `B` / `N` / `P` / `S` / `X` | 454,809 | **0%** |

`shipment_date` is only ever set by the direct-ship confirmation, and only the direct-ship confirmation pushes it down to the line. On every other PO type, `supplier_ship_date` is untouched by receiving and remains a usable promise.

**What to use instead.** `date_due` (labeled *Expected Date*) is not written by receiving on any PO type. It is rewritten when a supplier's ship date is entered: each new `supplier_ship_date` on a line recomputes `date_due` ([03 § Acknowledging a Line](03-Transaction-API.md#purchaseorder-service-acknowledging-a-line-and-its-ship-date)), and it survives the confirmation — in every row above it still carries a later, different date. Use `date_due` for the live line-level expectation. For on-time-delivery analysis, either exclude `po_type = 'D'` lines that have a receipt against them, or capture `supplier_ship_date` into your own store *before* the first confirmation, because P21 does not keep the prior value.

```http
GET {base}/odataservice/odata/table/po_line
    ?$select=po_no,line_no,supplier_ship_date,date_due,qty_ordered,qty_received
    &$filter=qty_received gt 0 and qty_received lt qty_ordered
```

Join to `po_hdr.po_type` to tell which rows are affected — the line carries no flag of its own, which is the whole trap.

The write itself is documented on the service that performs it: [Interactive API § Direct-ship confirmation](04-Interactive-API.md#directshipconfirmation-writes-its-ship-date-down-onto-every-line).

#### `po_hdr` names two companies: `supplier_id` is ordered from, `vendor_id` is paid

A PO header carries two company IDs, and they are not two names for one thing:

| Column | Window field (`PurchaseOrder`, `TABPAGE_1.tp_1_dw_1`) | Label | What it is |
|---|---|---|---|
| `po_hdr.supplier_id` | `vendor_supplier_id` | *Supplier ID* | The company the order is placed with |
| `po_hdr.vendor_id` | `vendor_id` | *Vendor ID* | The pay-to vendor |

On most POs they hold the same ID, so code that uses one in place of the other passes a casual test. On the rest it reaches the wrong company. Measured on play 26.1.6004.0 (November 2026), reading back over OData:

- **About one active PO in six had `supplier_id` ≠ `vendor_id`.** Compare the two client-side; a `$filter` cannot compare two columns ([why](#the-right-hand-side-is-always-a-literal-you-cannot-compare-two-columns)).
- **The PO's contact belongs to the supplier.** On differing POs ordered since 2025 that carry a `contact_id`, the contact's `contacts.address_id` matched `supplier_id` on over 90% and `vendor_id` on none. Take the contact, phone or ordering address from `supplier_id`.
- **The voucher pays the vendor.** On completed differing POs, `apinv_hdr.vendor_id` matched `po_hdr.vendor_id` on every voucher but one and `supplier_id` on none. Take the pay-to company from `vendor_id`.

```http
GET {base}/odataservice/odata/table/po_hdr
    ?$select=po_no,supplier_id,vendor_id,contact_id
    &$filter=delete_flag eq 'N'
```

`po_line` carries neither column (the nearest is `pricing_book_supplier_id`), so join to `po_hdr` for either. The [window field map](16-Window-Field-Maps.md) lists `vendor_supplier_id` → `po_hdr.supplier_id`.

#### `oe_line_po`: filter `connection_type`, join on both keys, and filter `delete_flag`

`po_line` has no sales-order column. (A PO line's link to a **production order component** is a different table, `prod_ord_line_po`; see [04 § PO Line Links to Backorders](04-Interactive-API.md#po-line-links-to-backorders-production-order-components-and-sales-orders).) The link from a PO line to the sales-order line it was bought for lives in **`oe_line_po`**: `order_number`, `line_number`, `po_no`, `po_line_number`, `quantity_on_po`, `connection_type`, `delete_flag`. (On a direct-ship PO, `po_hdr.sales_order_number` also names the order.)

**`po_no` is not always a PO number.** `connection_type` says what it holds. Counted on a test tenant, 26.1.6004.0 (November 2026), joining each row to `po_hdr`, `po_line`, `transfer_hdr` and `transfer_line` in SQL:

| `connection_type` | Rows | `po_no` holds |
|---|---|---|
| `P` | 587,652 | A PO number (`po_line` matched on all but 5) |
| `Q` | 141 | A PO number whose `po_hdr.po_type` is `Q`, a quote PO (131 of the rows deleted) |
| `T` | 10,554 | A **transfer number**: every row matched a `transfer_line` |
| `X` | 500 | A **transfer number**: every row matched a `transfer_line` |

A transfer number can equal a PO number. 8,569 `T` rows and 346 `X` rows did, and in every one the PO was created after the link. Match on `po_no` alone and those years-older sales orders attach themselves to today's PO; on the test tenant, a PO created in November 2026 picked up a `T` link from December 2022 that way. To get only real links:

1. Keep **`connection_type` `P`** (and `Q` if you read quote POs).
2. Match **`(po_no, po_line_number)`** to `po_line.(po_no, line_no)`.
3. Match **`(order_number, line_number)`** to `oe_line.(order_no, line_no)`.
4. Drop rows with `delete_flag = 'Y'`. Treat a NULL `delete_flag` as not deleted.

```http
GET {base}/odataservice/odata/table/oe_line_po
    ?$select=order_number,line_number,po_no,po_line_number,quantity_on_po,delete_flag
    &$filter=po_no eq {po_no} and po_line_number eq {line_no} and connection_type eq 'P'
```

Write each literal to match the column's type in `$metadata` — a quoted numeric key 404s ([details](06-Error-Handling.md#404-incompatible-operand-types-a-quoted-numeric-key)). Then keep the rows whose `order_number` + `line_number` pair exists in `oe_line` and whose `delete_flag` is not `Y`.

**A deleted PO leaves its sales-order lines open with nothing on order.** Deleting the PO sets `delete_flag = 'Y'` on its `oe_line_po` rows, but the sales-order lines it was bought for stay open. A query that filters `delete_flag` correctly shows those lines with no PO, which is the true state: the demand is uncovered and needs a new PO. See [03 § Purchase Order Types](03-Transaction-API.md#purchase-order-types-and-the-disabled-po_hdr_po_type-column) for the flags on the deleted PO itself.

**`oe_line_po` also holds transfer links.** A sales order line sourced from another location links to its transfer with `connection_type` `T`, and `po_no` then holds the **transfer number** (`transfer_hdr.transfer_no`), not a PO. Filter on `connection_type` before you join to `po_hdr` (verified on play 26.1.6004.0, November 2026). What distinguishes `X` from `T` was not established; both name transfer lines.

`oe_line_po` also returns every historical link for a PO line, not the receipt layer that is on the shelf now. Tracing current stock to the order it was bought for needs lot or receipt matching on top of this join.

> **Credit:** *@mrwuss* — verified against production 26.1 reads, October 2026 ([#184](https://github.com/mrwuss/p21-api-documentation/issues/184)).

#### `oe_hdr.po_no` is the customer's PO number

On a sales order, `oe_hdr.po_no` is the Order window's *PO Number*: the customer's purchase order, free text (`Char`). It is not a P21 PO; the `Order` service's definition labels it *PO Number* on the header (`oe_hdr.po_no`) and labels the purchasing columns `po_line.po_no` separately. A PO bought for an order reaches the customer's PO through the order:

- A direct-ship PO names its order in `po_hdr.sales_order_number`.
- Any PO line bought for an order line links through [`oe_line_po`](#oe_line_po-filter-connection_type-join-on-both-keys-and-filter-delete_flag) (`connection_type` `P`).

`po_hdr.external_po_no` is a different field, the buyer's free text on the PO, and need not hold the customer's PO.

#### A PO has no freight amount, and `po_hdr.ack_date` is not used

- **No freight field to write.** The `PurchaseOrder` service definition has no field named or labeled freight, and `po_line` has no freight column. `po_hdr` holds only `vendor_pays_freight_flag` and `adi_supplier_freight_terms_uid`. A freight charge on a PO, where a site records one, is a PO line for a freight item.
- **Acknowledgement is per line.** `po_hdr.ack_date` exists but is not in the `PurchaseOrder` service and is NULL on every PO on the test tenant (0 of 483,634). Read `po_line.acknowledged` and `po_line.acknowledged_date` (window labels *Acknowledged* and *Acknowledged Date*) and the supplier's ship date, `po_line.supplier_ship_date` (*Ack Ship Date*). `po_line.acknowledged` can be NULL as well as `N`.

The program reads a PO's header, the sales orders it was bought for with each order's customer PO, and its lines' acknowledgement:

<!-- tabs -->

```python
"""Read the sales order a PO was bought for, the customer's PO number on it, and the PO lines' acknowledgement."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = 1000123                           # po_hdr.po_no is numeric: no quotes in a filter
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    odata = f"{BASE_URL}/odataservice/odata/table"

    def rows(table: str, **params: str) -> list[dict]:
        r = client.get(f"{odata}/{table}", params=params)
        r.raise_for_status()
        return r.json()["value"]

    hdr = rows("po_hdr", **{"$select": "po_no,po_type,sales_order_number,supplier_id,vendor_id",
                            "$filter": f"po_no eq {PO_NO}"})[0]
    print(f"PO {PO_NO}: po_type {hdr['po_type']}, supplier {hdr['supplier_id']}, vendor {hdr['vendor_id']}")

    # Order links: connection_type 'P' only. 'T' and 'X' rows hold a transfer number in po_no,
    # which can equal this PO's number; 'Q' rows belong to quote POs.
    links = rows("oe_line_po", **{
        "$select": "order_number,line_number,po_line_number,connection_type,delete_flag",
        "$filter": f"po_no eq {PO_NO} and connection_type eq 'P'"})
    orders = {x["order_number"] for x in links if x["delete_flag"] != "Y"}
    if hdr["sales_order_number"]:          # a direct-ship PO also names its order on the header
        orders.add(hdr["sales_order_number"])
    for order_no in sorted(orders):
        # oe_hdr.po_no is the Order window's "PO Number": the customer's PO, not a P21 PO.
        order = rows("oe_hdr", **{"$select": "order_no,customer_id,po_no",
                                  "$filter": f"order_no eq '{order_no}'"})
        for o in order:
            print(f"  order {o['order_no']}, customer {o['customer_id']}, customer PO {o['po_no']!r}")

    # Acknowledgement is per line; po_hdr.ack_date is not used.
    for line in rows("po_line", **{
            "$select": "line_no,acknowledged,acknowledged_date,supplier_ship_date,date_due",
            "$filter": f"po_no eq {PO_NO}", "$orderby": "line_no"}):
        print(f"  line {line['line_no']}: acknowledged {line['acknowledged']} {line['acknowledged_date']},"
              f" ship {line['supplier_ship_date']}, due {line['date_due']}")
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const long PoNo = 1000123;                           // po_hdr.po_no is numeric: no quotes in a filter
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
var odata = $"{BaseUrl}/odataservice/odata/table";

var hdr = (await Rows("po_hdr", "po_no,po_type,sales_order_number,supplier_id,vendor_id", $"po_no eq {PoNo}"))[0];
Console.WriteLine($"PO {PoNo}: po_type {Str(hdr, "po_type")}, supplier {hdr.GetProperty("supplier_id")}, vendor {hdr.GetProperty("vendor_id")}");

// Order links: connection_type 'P' only. 'T' and 'X' rows hold a transfer number in po_no,
// which can equal this PO's number; 'Q' rows belong to quote POs.
var links = await Rows("oe_line_po", "order_number,line_number,po_line_number,connection_type,delete_flag",
                       $"po_no eq {PoNo} and connection_type eq 'P'");
var orders = new SortedSet<string>(links.Where(x => Str(x, "delete_flag") != "Y").Select(x => Str(x, "order_number")));
var soNumber = Str(hdr, "sales_order_number");
if (soNumber.Length > 0)                    // a direct-ship PO also names its order on the header
{
    orders.Add(soNumber);
}
foreach (var orderNo in orders)
{
    // oe_hdr.po_no is the Order window's "PO Number": the customer's PO, not a P21 PO.
    foreach (var o in await Rows("oe_hdr", "order_no,customer_id,po_no", $"order_no eq '{orderNo}'"))
    {
        Console.WriteLine($"  order {Str(o, "order_no")}, customer {o.GetProperty("customer_id")}, customer PO '{Str(o, "po_no")}'");
    }
}

// Acknowledgement is per line; po_hdr.ack_date is not used.
foreach (var line in await Rows("po_line", "line_no,acknowledged,acknowledged_date,supplier_ship_date,date_due",
                                $"po_no eq {PoNo}", "line_no"))
{
    Console.WriteLine($"  line {line.GetProperty("line_no")}: acknowledged {Str(line, "acknowledged")} {Str(line, "acknowledged_date")}," +
                      $" ship {Str(line, "supplier_ship_date")}, due {Str(line, "date_due")}");
}

async Task<List<JsonElement>> Rows(string table, string select, string filter, string? orderBy = null)
{
    var url = $"{odata}/{table}?$select={select}&$filter={Uri.EscapeDataString(filter)}" +
              (orderBy is null ? "" : $"&$orderby={orderBy}");
    using var r = await client.GetAsync(url);
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    return d.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
}

static string Str(JsonElement e, string name) =>
    e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString()! : "";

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

Both programs ran on a test tenant on 26.1.6004.0 against two direct-ship POs. One of them shares its number with a 2022 transfer link (`connection_type` `T`) to an unrelated order; the `connection_type` filter left it out, and each program printed only the PO's own order.

> **Credit:** *@mrwuss* — leads from an integration, verified on a test tenant, November 2026 ([#292](https://github.com/mrwuss/p21-api-documentation/issues/292)).

#### Kit and assembly lines: parent cost ignores rebates, and component lines carry COGS too

Two traps make kit (assembly) margin wrong when you read `oe_line` or `invoice_line` naively.

**1. The parent's `commission_cost` is the pre-rebate rollup.** A kit parent line rolls up its components' **`sales_cost`** (the pre-rebate average) into `commission_cost`. A rebate price page that lowers a component's cost does not reach the parent's `commission_cost`, so margin computed from it shows rebated kits as losses.

| Parent `assembly` | `commission_cost` | `other_cost` / COGS |
|---|---|---|
| `B` (kit parent) | Pre-rebate rollup | Rebated rollup |
| `P` (production-order line) | Pre-rebate rollup on the invoice | Pre-rebate rollup on the invoice — the invoice posts both at the pre-rebate value |

For rebated kits, read the after-rebate cost from the parent's `other_cost` on `assembly = 'B'` lines, or from the components; do not use `commission_cost`. The contract-side fix is in [rebate-assembly-program](recipes/rebate-assembly-program.md).

**2. Summing every invoice line double-counts kit cost.** Component lines carry their own COGS on the invoice, in addition to the parent's rolled-up cost. **`invoice_line.invoice_line_uid_parent` ≠ 0 marks a component line.** Count cost from the parent lines or from the components, never both:

```http
GET {base}/odataservice/odata/table/invoice_line
    ?$select=invoice_no,line_no,invoice_line_uid_parent,commission_cost,other_cost,cogs_amount
    &$filter=invoice_no eq {invoice_no} and invoice_line_uid_parent eq 0
```

As with `oe_line_po` above, write `{invoice_no}` to match the column's type in `$metadata`.

> **Credit:** *@mrwuss* — verified against production data 26.1, June 2026, re-checked October 2026 ([#183](https://github.com/mrwuss/p21-api-documentation/issues/183)).

#### `invoice_line.invoice_line_type` and `invoice_hdr.source_type_cd`

`invoice_line.invoice_line_type` says what kind of line a row is, as a `code_p21` code. Counted on a test tenant restored from production, 26.1.6004.0 (November 2026), with each code's `code_description`:

| `invoice_line_type` | `code_p21` | Lines |
|---|---|---|
| `0` | (none) | 1,474,569 |
| `981` | Regular Component Invoice | 772,170 |
| `928` | Incoming Freight | 306,089 |
| `982` | Bypass Component Invoice | 300,712 |
| `929` | Outgoing Freight | 203,769 |
| `930` | Tax | 131,612 |
| `1136` | Tax Adjustment | 6,449 |
| `1577` | Labor | 5 |
| `1719` | Part | 2 |

A revenue or margin report that sums every line counts freight (`928`, `929`) and tax (`930`, `1136`) as sales; leave those types out. `981` and `982` are component lines of kits and assemblies, which carry cost of their own ([below](#kit-and-assembly-lines-parent-cost-ignores-rebates-and-component-lines-carry-cogs-too)). What type `0` covers was not broken down. On the header, `invoice_hdr.source_type_cd` `2871` (*Completed Production Order Adjustment*) marks the cost-only invoices P21 posts when cost reaches a production order after it was invoiced ([12 § Cost Model](12-Production-Labor-API.md#cost-model-know-this-before-trusting-cogs)).

#### `inv_adj_line.cost` is 0 on lines valued at moving average

An inventory adjustment writes `inv_adj_hdr` / `inv_adj_line` and posts `inv_tran` rows with `trans_type = 'IA'`. On lines that P21 values at moving-average cost when the adjustment posts, **`inv_adj_line.cost` stays `0`**. The cost that reached the books is **`inv_tran.unit_cost_amt`** on the `IA` row. Value adjustments from `inv_tran`, not from the adjustment lines.

Two more traps when you total adjustments:

- **Net both directions per item.** A filter on negative quantity counts one half of every lost-then-found pair and overstates loss.
- **Check the reason codes for automated transfers.** Some sites book automatic location-to-location replenishment as paired `IA` rows under an adjustment reason. Those pairs net to zero and are not losses; exclude that reason from a loss view. (Real transfers are `trans_type = 'TR'`.)

The reason text is in `reason`, joined on `reason.id = inv_adj_hdr.reason_id` **and `reason.company_no = inv_adj_hdr.company_id`** — `company_no` on `reason`, not `company_id` (see [Company Scoping](#company-scoping-company_id-vs-company_no)).

#### User-defined dropdown labels are in `extensibility_dropdown_value`, not on the row

A user-defined dropdown column (on a `*_ud` table) stores the **data value**, not the label users see. The labels live in **`extensibility_dropdown_value`**, keyed by `table_name` and `field_name`, mapping `data_value` to `display_value`:

```http
GET {base}/odataservice/odata/table/extensibility_dropdown_value
    ?$select=table_name,field_name,data_value,display_value
    &$filter=table_name eq 'oe_hdr_ud' and field_name eq '{ud_column}'
```

They are not in `code_p21`, which holds P21's own enums.

#### Column names that trip queries

The obvious guess is wrong for these, and a wrong name in `$select` or `$filter` fails with a 404 (`Could not find a property named ...`) rather than returning an empty column:

| Table | Use | Not |
|---|---|---|
| `prod_order_line_component` | `qty_used` (also `qty_needed`, `qty_requested`, `qty_allocated`) | `qty_completed`, `qty_required` |
| `prod_order_line_component` | join on `prod_order_number` | `prod_order_id` |
| `prod_order_hdr` | `source_location_id` · `complete` · `cancel` | `location_id`, `completed`, `complete_date` |
| `prod_order_line` | `completed` | — |
| `invoice_line` | `line_no` | `line_number` |
| `prod_order_line_comp_labor` | `service_technician_uid` (the worker) | `created_by` (who keyed the entry) — see [12 § Reading Labor Actuals](12-Production-Labor-API.md#reading-labor-actuals-and-production-order-columns) |

> **Credit:** *@mrwuss* — the adjustment, dropdown-label and column-name findings verified against production 26.1 reads, June to October 2026 ([#185](https://github.com/mrwuss/p21-api-documentation/issues/185)).

#### `job_price_line` audit columns are stamped by order entry (and `commission_cost_calc_value` is not audited)

When investigating who created or changed a commission cost multiplier (`commission_cost_calc_value`) on job contracts or sales price pages, four table behaviors mislead naive queries:

1. **Order entry overwrites `job_price_line` maintenance columns.** Entering a sales order line against a job contract line stamps `job_price_line.date_last_modified` (matching `oe_line.date_created` to the millisecond) and `job_price_line.last_maintained_by` (with the order taker). Those columns therefore reflect the last person who placed an order against the line, not who edited the contract line. `price_page.date_last_modified` and `price_page.last_maintained_by` are **not** stamped by order entry.
2. **`job_price_line` has no `created_by` column.** Unlike `price_page.created_by`, job contract lines do not store who added the row. To attribute new contract lines when `date_last_modified` has moved, query `audit_trail` for saves against the contract header (`key1_cd = 'job_price_hdr_uid'` and `key1_value = '<job_price_hdr_uid>'`) on the line's `date_created`.
3. **`commission_cost_calc_value` is not audited.** `audit_trail` for `job_price_line` logs `price` changes only — never `commission_cost_calc_value`. `price_page_audit_trail` defines `commission_cost_calc_value_old` / `commission_cost_calc_value_new` columns, but holds no rows unless price-page auditing is enabled.
4. **`oe_line.commission_cost / oe_line.sales_cost` is not a reliable multiplier history.** Landed-cost or freight add-ons entering moving-average cost shift `oe_line.sales_cost` between orders, so the ratio on `oe_line` can change even when `oe_line.commission_cost` and the underlying contract or page multiplier stayed unchanged.

```sql
-- Check whether a contract line's date_last_modified was stamped by order entry
SELECT COUNT(*) AS lines_checked,
       SUM(CASE WHEN EXISTS (
           SELECT 1 FROM oe_line ol
           WHERE ol.job_price_line_uid = l.job_price_line_uid
             AND ol.date_created = l.date_last_modified
       ) THEN 1 ELSE 0 END) AS stamped_by_order_entry
FROM job_price_line l
WHERE l.row_status_flag = 704;

-- Attribute contract saves on a line's creation date via audit_trail
SELECT DISTINCT key1_value AS job_price_hdr_uid, CONVERT(date, date_created) AS saved_date, created_by
FROM audit_trail
WHERE key1_cd = 'job_price_hdr_uid'
  AND key1_value = '<job_price_hdr_uid>';
```

> **Credit:** *@mrwuss* — verified via read-only 26.1 queries, December 2026 ([#329](https://github.com/mrwuss/p21-api-documentation/issues/329)).

## Data Type Formatting

| Type | Format | Example |
|------|--------|---------|
| String | Single quotes | `'Active'` |
| Number | No quotes | `10050` |
| Decimal | No quotes | `99.99` |
| Date | ISO format | `2025-01-01` |
| DateTime | ISO format | `2025-01-01T00:00:00.000Z` |
| Boolean | No quotes | `true` or `false` |
| GUID | No quotes | `5BC2E4CE-0C0A-4394-A066-29B5835424DA` |

### Decimals arrive as JSON numbers

`Edm.Decimal` columns come back as JSON numbers written at the column's full scale: `"unit_price":235.000000000`, `"extended_price":940.0000`. The wire value is exact. Precision is lost in the client, when a JSON parser turns the number into a binary float. Summing 10,320 `oe_line.extended_price` values as Python floats gave a total ending in `.020000003`; the same values parsed as decimals gave one ending in `.0200`.

Many key-looking columns are `Edm.Decimal` too, written without a fraction: `oe_hdr.customer_id` arrives as `100198`, and `oe_line.line_no` as `1`. The `*_uid` columns are `Edm.Int32`.

Parse money and quantities as decimals:

<!-- tabs -->

**Python**

```python
import json
from decimal import Decimal

rows = json.loads(response.text, parse_float=Decimal)["value"]   # not response.json()
```

**C#**

```csharp
var price = row.GetProperty("extended_price").GetDecimal();   // GetDouble() rounds
```

<!-- /tabs -->

For a client that cannot change its parser, send `Accept: application/json;IEEE754Compatible=true`. The service then writes every `Edm.Decimal` value as a JSON string (`"extended_price":"940.0000"`, `"customer_id":"100198"`, `"line_no":"1"`) and leaves `Edm.Int32` values as numbers. *(Verified on play 26.1.5950.0, 2026-10-29.)*

### String Escaping

Single quotes in values must be escaped by doubling:

```http
$filter=supplier_name eq 'O''Brien Supply'
```

### Item IDs with Special Characters

P21 item IDs commonly contain characters that need URL encoding in OData filters: `/`, `+`, `#`, `&`, and spaces. The single-quote doubling rule still applies within the OData filter expression, but these special characters also need URL encoding in the query string.

**Python pattern for safe OData filter construction:**

<!-- tabs -->

**Python**

```python
"""Build an OData filter for an item ID with special characters, then query it."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "1/2-FITTING"                   # item ID containing characters that need escaping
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


def safe_item_filter(item_id: str) -> str:
    """Build a safe OData filter for item IDs with special characters.

    Handles:
    - Single quotes (doubled within OData expression)
    - URL-unsafe characters (/, +, #, &, spaces) via percent-encoding

    Args:
        item_id: Raw item ID (e.g., "1/2-FITTING", "ITEM+SIZE#3")

    Returns:
        URL-encoded filter expression
    """
    # First, escape single quotes for OData
    escaped = item_id.replace("'", "''")

    # Build the filter expression
    filter_expr = f"item_id eq '{escaped}'"

    return filter_expr


# Examples of item IDs that need escaping:
# "1/2-FITTING"     -> item_id eq '1/2-FITTING'     (/ needs URL encoding)
# "ITEM+SIZE"       -> item_id eq 'ITEM+SIZE'       (+ needs URL encoding)
# "PART #3"         -> item_id eq 'PART #3'          (# and space need URL encoding)
# "O'RING-204"      -> item_id eq 'O''RING-204'     (quote doubled)


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # httpx encodes the filter value in the query string automatically
    params = {"$filter": safe_item_filter(ITEM_ID)}
    response = client.get(
        f"{BASE_URL}/odataservice/odata/table/inv_mast",
        params=params,
        headers=headers,
    )
    response.raise_for_status()

    data = response.json()
    print(f"{len(data['value'])} matching rows for {ITEM_ID!r}")
    for row in data["value"]:
        print(row.get("item_id"), row.get("item_desc"))
```

**C#**

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string ItemId = "1/2-FITTING";                    // item ID containing characters that need escaping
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
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

// Examples of item IDs that need escaping:
// "1/2-FITTING"     -> item_id eq '1/2-FITTING'     (/ needs URL encoding)
// "ITEM+SIZE"       -> item_id eq 'ITEM+SIZE'       (+ needs URL encoding)
// "PART #3"         -> item_id eq 'PART #3'          (# and space need URL encoding)
// "O'RING-204"      -> item_id eq 'O''RING-204'     (quote doubled)

// Using with HttpClient (URL encoding via Uri.EscapeDataString):
var filter = Uri.EscapeDataString(SafeItemFilter(ItemId));
var url = $"{BaseUrl}/odataservice/odata/table/inv_mast?$filter={filter}";
var response = await client.GetAsync(url);
response.EnsureSuccessStatusCode();
// HttpClient sends the properly encoded query string

var json = await response.Content.ReadAsStringAsync();
var data = JsonDocument.Parse(json).RootElement;
var rows = data.GetProperty("value");
Console.WriteLine($"{rows.GetArrayLength()} matching rows for '{ItemId}'");
foreach (var row in rows.EnumerateArray())
{
    var itemId = row.TryGetProperty("item_id", out var idProp) ? idProp.ToString() : "";
    var itemDesc = row.TryGetProperty("item_desc", out var descProp) ? descProp.ToString() : "";
    Console.WriteLine($"{itemId} {itemDesc}");
}

// --- helpers ---------------------------------------------------------------

/// <summary>
/// Build a safe OData filter for item IDs with special characters.
/// Doubles single quotes for OData; URL encoding is handled by HttpClient.
/// </summary>
static string SafeItemFilter(string itemId)
{
    // Escape single quotes for OData
    var escaped = itemId.Replace("'", "''");

    // Build the filter expression
    return $"item_id eq '{escaped}'";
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

// Some middleware answers this endpoint in XML even when asked for JSON.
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

> **Tip:** When using `httpx` (Python) with the `params` dict or `Uri.EscapeDataString` (C#), URL encoding is handled automatically. The main concern is correctly doubling single quotes within the OData filter expression itself.

---

## Response Format

### Success Response

```json
{
    "@odata.context": "https://play.example.com/odataservice/odata/$metadata#supplier",
    "value": [
        {
            "supplier_id": 10050,
            "supplier_name": "ACME Supply Company",
            "row_status_flag": 704,
            ...
        },
        ...
    ]
}
```

### With Count

```json
{
    "@odata.context": "...",
    "@odata.count": 1547,
    "value": [...]
}
```

### Error Response

```json
{
    "error": {
        "code": "400",
        "message": "Invalid filter expression"
    }
}
```

---

## Common Tables

| Table | Description |
|-------|-------------|
| `supplier` | Supplier master data |
| `customer` | Customer records |
| `inv_mast` | Inventory master |
| `price_page` | Price page definitions |
| `price_book` | Price book records |
| `price_library` | Price library definitions |
| `product_group` | Product groups |
| `invoice_hdr` / `invoice_line` | AR invoices and their lines. `invoice_type` `'IN'`; credit memos are ordinary rows with a negative `total_amount` |
| `ar_receipts` / `ar_receipts_detail` | Cash receipts and their per-invoice application. `ar_receipts_detail.invoice_no` joins to `invoice_hdr`; `ar_receipts.date_received` is when the money landed |
| `terms` / `customer_terms` | Terms definitions (`net_days`, `discount_days`, `discount_pct`) and per-customer assignments |
| `credit_status` | Decodes `customer.credit_status` (`GOOD`, `ACA`, `WATCH`, `TRC`, `PRC`, `COD`, `TBD`) and carries the order-entry action each one triggers |
| `address` | Mailing/physical address, one row per `id` (shared key space with `customer_id`/`supplier_id`/etc. — join on `id`) |

> **`address` columns keep their `mail_`/`phys_` prefix on OData** — `mail_address1`, `mail_address2`, `mail_city`, `mail_state`, `mail_postal_code`, `mail_country` for the mailing address; `phys_address1`, `phys_address2`, `phys_city`, `phys_state`, `phys_postal_code`, `phys_country` for the physical one. A `$select` without the prefix (`address1`, `city`, `postal_code`, …) 404s: `Could not find a property named 'address1' on type 'dbo.address'.` Verified live, 26.1 (September 2026); confirmed against `definitions/Address.json`'s `DbColumnName` mapping (`address.mail_address1`, etc.). The [Entity API's Address Fields](05-Entity-API.md#address-fields-27-fields) table documents the same columns under their PascalCase names (`MailAddress1`, `PhysAddress1`) if you're on that surface instead.

### Where notes live

P21 keeps notes in one table per kind of record, plus a shared `note` table. Row counts on a test tenant restored from production, 26.1.6004.0 (November 2026), read in SQL:

| Table | Notes on | Rows |
|---|---|---|
| `oe_hdr_notepad` / `oe_line_notepad` | Sales order header / line | 134,044 / 680,546 |
| `po_hdr_notepad` / `po_line_notepad` | PO header / line | 35,146 / 91,143 |
| `invoice_hdr_notepad` | Invoice header (`invoice_line_notepad` is empty here) | 23,265 |
| `inventory_return_hdr_notepad` / `inventory_return_line_notepad` | Inventory return header / line | 10,784 / 2,633 |
| `customer_notepad` / `supplier_notepad` / `vendor_notepad` | Customer / supplier / vendor | 2,862 / 1,001 / 161 |
| `transfer_hdr_notepad` / `transfer_line_notepad` | Transfer header / line | 1,479 / 1,321 |
| `job_price_hdr_notepad` | Job price contract | 754 |
| `cust_part_no_notepad` | Customer part number | 89 |
| `inventory_receipt_notepad` | Inventory receipt | 45 |
| `process_x_transaction_note` | Process-to-transaction notes | 26 |
| `gl_notepad`, `stage_notepad` | GL, stage | 1 each |
| `note`, `note_type_cd` `1807` *Item Note* | Item (`document_uid` = `inv_mast_uid`) | 74,977 |
| `note`, `note_type_cd` `2758` *Production Order Note* | Production order header | 19,051 |
| `note`, `note_type_cd` `2759` *Production Order Line Note* | Production order line | 127 |

The tenant has eleven more `*_notepad` tables that hold no rows: `b2b_temp_item`, `invoice_line`, `item`, `job_control_hdr`, `job_site`, `process`, `salesrep`, `service_item`, `ship_to`, `transfer_backorders`, `work_order`. **Item notes are in `note`, not in `item_notepad`**, which is empty. `note` is keyed by `note_uid`, links to its record through `document_uid`, and marks a live note with `row_status_flag` `704` (*Active*) and a deleted one with `700` (*Delete*), where the `*_notepad` tables use `delete_flag` `Y`. Writing them: PO notes in [04 § PurchaseOrder Notes](04-Interactive-API.md#purchaseorder-notes-repeat-adds-line-endings-the-grid-and-completed-pos), sales order notes in [04 § Sales Order Notepad Writes](04-Interactive-API.md#sales-order-notepad-writes-header-vs-line), item, customer and supplier notes through [03 § Commands Endpoint](03-Transaction-API.md#commands-endpoint).

---

## Enterprise/Global Search Views (`p21_view_es_*`)

> **Added August 2026** — discovered and verified live against a 26.1.5930.1 tenant.

25 views share a `p21_view_es_*` prefix and back P21's in-app global search feature (the `es` reads as "enterprise search"; not an officially documented expansion, inferred from the schema below). They are **not** part of the curated 118-view [`/data/erp/views/v1`](#the-other-odata-surface-dataerpviewsv1) surface — query them the normal way, at `/odataservice/odata/view/{viewname}`, and the same [`$top` is mandatory](#skip-pagination) guidance applies.

They split cleanly into two groups by what their columns look like.

### Search-source views (18)

Denormalized, heavily-joined views of a single business entity — one row per record, with lookups (class codes, descriptions, salesrep names, etc.) already resolved. All 18 share two trailing fields useful for incremental sync: `unique_id` (a per-view natural key, often composite — e.g. `p21_view_es_item`'s is `{item_id}--{supplier_id}`, since the view fans an item out to one row per supplier) and `max_date_last_modified` (the latest modification timestamp across every joined table, so `$filter=max_date_last_modified gt {timestamp}` catches changes anywhere in the join, not just on the primary table).

| View | Source entity | Fields |
|---|---|---|
| `p21_view_es_customer` | Customer | 58 |
| `p21_view_es_contacts` | Contact | 87 |
| `p21_view_es_vendor` | Vendor | 75 |
| `p21_view_es_item` | Item | 15 |
| `p21_view_es_item_supplier` | Item × Supplier | 57 |
| `p21_view_es_sales_order` | Sales order header | 115 |
| `p21_view_es_sales_order_line` | Sales order line | 157 |
| `p21_view_es_quote` | Quote | 89 |
| `p21_view_es_invoice_hdr` | Invoice header | 137 |
| `p21_view_es_invoice_line` | Invoice line | 139 |
| `p21_view_es_vendor_invoice` | Vendor invoice | 49 |
| `p21_view_es_ship_to` | Ship-to | 63 |
| `p21_view_es_pick_ticket_hdr` | Pick ticket header | 21 |
| `p21_view_es_pick_ticket_line` | Pick ticket line | 16 |
| `p21_view_es_production_order` | Production order | 85 |
| `p21_view_es_production_order_component` | Production order component | 61 |
| `p21_view_es_service_order` | Service order | 93 |
| `p21_view_es_work_in_process` | WIP stage | 45 |

### Index configuration views (7)

These carry no business data — they configure the search feature itself. Every one of them returned `"value": []` on the tenant this was verified against (no custom indexes had been configured), but the schema is always present and the relationships below are legible from the foreign-key-shaped column names:

| View | Purpose |
|---|---|
| `p21_view_es_index_hdr` | One row per named search index — `index_name` plus the source view it indexes (`view_name`), display panel layout (`line1_panel`…`line3_extended`), and refresh schedule (`refresh_rate_seconds`, `last_sync_date`) |
| `p21_view_es_index_field` | One row per indexed column (FK `es_index_hdr_uid`) — `searchable_flag` / `display_in_search_flag` / `filter_in_search_flag` per field, plus `data_type` |
| `p21_view_es_index_priority_hdr` | A named priority/ranking profile |
| `p21_view_es_index_priority_field` | Per-profile override of an index field's searchable/display/filter flags (FKs to both the profile and the field) |
| `p21_view_es_index_priority_ranking` | Result ordering — assigns a `rank` to an (profile, index) pair |
| `p21_view_es_index_priority_role` | Links a priority profile to a role (`role_uid`) |
| `p21_view_es_index_priority_user` | Links a priority profile to a user (`users_uid`) |

> **Inferred, not confirmed:** the hdr→field and priority-hdr→field/ranking/role/user relationships above are read off the column names and `$metadata` types (`Edm.Int32` FK-shaped columns), not off live data — every `*_priority_*` view was empty on the verification tenant, so the actual row shape and what "priority" changes about search ranking were not directly observed.

### Example: querying `p21_view_es_item`

Verified live, 26.1.5930.1:

```http
GET /odataservice/odata/view/p21_view_es_item?$top=1
Authorization: Bearer {token}
Accept: application/json
```

```json
{
  "@odata.context": "{base}/odataservice/odata/view/$metadata#p21_view_es_item",
  "value": [
    {
      "item_id": "WIDGET-001",
      "item_desc": "Standard Widget Assembly",
      "extended_desc": "Standard Widget Assembly - full description text",
      "supplier_part_no": "",
      "upc_code": null,
      "catalog_name": null,
      "contract_number": null,
      "ean_code": null,
      "purchase_discount_group": "Default",
      "discount_group_description": "Default",
      "alternate_code": null,
      "alternate_code_desc": null,
      "supplier_id": 10143,
      "unique_id": "WIDGET-001--10143",
      "max_date_last_modified": "2026-07-24T11:22:14.747-04:00"
    }
  ]
}
```

> Some rows on the verification tenant had a stray leading space on `item_id` (e.g. `" EX21-NI"`). It isn't consistent padding — row lengths on the same column varied freely (7 to 19 characters) with no fixed width, so this reads as pre-existing data-entry noise in that specific database rather than a behavior of the view or column type. Not included as a documented gotcha; if you see it on your tenant, treat it as a data-quality issue, not an API contract.

### Example: querying `p21_view_es_ship_to` — the case for these views

`p21_view_es_item` above is deliberately the simplest of the 18 (15 fields). `p21_view_es_ship_to` (63 fields) is a better demonstration of what these views are *for*: one row already joins ship-to, customer, tax group, freight/carrier, payment terms, branch, salesrep, and both customer- and ship-to-level class codes — a query that would otherwise mean separately reading `ship_to`, `customer`, `tax_group`, `freight_code`, `terms`, `company`, and the class-code tables and joining them client-side (OData has [no server-side joins](#no-joins-chain-queries-by-uid)).

Verified live, 26.1.5930.1:

```http
GET /odataservice/odata/view/p21_view_es_ship_to?$top=1
Authorization: Bearer {token}
Accept: application/json
```

```json
{
  "@odata.context": "{base}/odataservice/odata/view/$metadata#p21_view_es_ship_to",
  "value": [
    {
      "ship_to_id": 1,
      "ship_to_name": "Address 1",
      "customer_id": 100199,
      "customer_name": "ACME Plumbing Supply",
      "phys_address1": null,
      "phys_address2": null,
      "phys_city": null,
      "phys_state": null,
      "phys_postal_code": "08701",
      "company_id": "ACME",
      "company_name": "ACME Distribution Inc.",
      "default_branch": "01",
      "tax_group_id": "NJ UEZ TAX",
      "terms_id": "10",
      "default_carrier_id": null,
      "delivery_instructions": null,
      "freight_code_uid": 2,
      "tax_group_description": "NJ UEZ Sales Tax",
      "freight_cd": "IN/OUT",
      "freight_desc": "Customer Pays Incoming and Outgoing Freight",
      "branch_description": "Main Branch",
      "carrier_name": null,
      "terms_desc": "COD",
      "cust_class_1id": null,
      "cust_class_1desc": null,
      "cust_class_2id": "NOT INSU",
      "cust_class_2desc": "Not Insured",
      "ship_to_class1_id": null,
      "ship_to_class1_desc": null,
      "date_created": "2019-03-27T15:12:13.623-04:00",
      "date_last_modified": "2021-04-26T13:09:15.507-04:00",
      "created_by": "apiuser",
      "last_maintained_by": "apiuser",
      "corp_address_id": 100199,
      "corp_address_name": "ACME Plumbing Supply",
      "salesrep_id": "1002",
      "salesrep_name": "Jane Smith",
      "freight_charge_id": null,
      "unique_id": "ACME-1-1002",
      "max_date_last_modified": "2026-08-19T15:00:00-04:00"
    }
  ]
}
```

> Trimmed to the fields that make the point; the live response carries all 63 (mailing address, all five customer- and ship-to-level class code pairs, `route_description`, `shipping_route_uid`, etc.). Note `unique_id`'s shape here is `{company_id}-{ship_to_id}-{salesrep_id}` — a different composite pattern than `p21_view_es_item`'s `{item_id}--{supplier_id}` (double dash). **`unique_id` composition is per-view; don't assume one view's key shape for another.**

---

## Undeployed / Unlicensed Windows: Readable Tables, No API Surface

OData exposes the **schema**, not the deployment state. A table can be fully readable over OData while the feature that populates it is **undeployed or unlicensed** — its maintenance window is classic-desktop-only and it has no Transaction/Interactive API surface. The rows you read are then **dead storage**: nothing writes them and no business logic consults them.

The clearest verified example (26.1.5894.1, play, July 2026) is the **native zip → salesrep/territory** family. The schema is present and OData-readable, but on an install where the module is undeployed the tables are empty and inert:

| Table | Contents | OData |
|-------|----------|-------|
| `postal_code_group_hdr` | zip-group id/desc per company, `primary_salesrep_id`, `territory_uid`, `default_sales_location_id`, source-location ids | readable |
| `postal_code_group_detail` | `from_postal_code`/`to_postal_code` ranges per group | readable |
| `postal_code_group_location_priority` | ranked location list per group | readable |
| `salesrep_postalcode` | `salesrep_id` + `start_postal_code`/`end_postal_code` (simpler, likely older) | readable |
| `ideal_locations_by_zip` | location-sourcing-by-zip (paired with the "Import Ideal Locations" menu item) | readable |

**Why there's no write path:**

- **Window:** "Postal Code Group Maintenance" (`w_postal_code_group_maint`), AR › Maintenance — **classic desktop only** (`frame_menu`: `new_ui_enabled='N'`, `angular_enabled='N'`, `service_name` **NULL**). A NULL `service_name` rules out the Transaction and Interactive APIs; the `'N'` web flags rule out the [`ui/full` surface](04-Interactive-API.md#the-uifull-surface-the-web-clients-own-rest-api) as well, and that combination is what leaves the window with no API surface at all — confirmed by an `ui/full` open of `m_postalcodegroupmaintenance`, which 400s exactly like a menu name that does not exist (see [Window→Service Discovery](04-Interactive-API.md#8-window-to-service-discovery-frame_menu)).
- **Transaction API:** no service — absent from `/api/v2/services`; plausible hidden names all 500 on `/definition`.
- **Interactive API:** by-Name open returns 400 *"not available or user does not have permission"* — the [undeployed-window signal](03-Transaction-API.md#endpoints), not a grantable permission.

**Behavioral consequence — verified:** seeding matching rows in **both** `salesrep_postalcode` and `postal_code_group_hdr`+`detail` (a zip mapped to a deliberately wrong-region rep) and then creating a customer with that zip in the mailing and physical address **does not** default `salesrep_id`. The create fails *"Salesrep ID is required for a new ship to."* until the rep is supplied explicitly — [Customer create](recipes/create-customer.md) never consults these tables when the module is undeployed. So: **readable ≠ live.** Treat OData-visibility of a feature table as evidence the schema exists, not that the feature is active on your install.

---

## Examples

### Basic Query

Get all suppliers:

```http
GET /odataservice/odata/table/supplier
```

### Filtered Query

Get active price pages for a supplier:

```http
GET /odataservice/odata/table/price_page
    ?$filter=supplier_id eq 10050 and row_status_flag eq 704
    &$select=price_page_uid,description,effective_date,expiration_date
    &$orderby=description
```

### Pagination

Get page 3 (10 records per page):

```http
GET /odataservice/odata/table/supplier
    ?$skip=20
    &$top=10
    &$count=true
```

### Complex Filter

Products starting with 'FILTER' and price over $10:

```http
GET /odataservice/odata/table/inv_mast
    ?$filter=startswith(item_id,'FILTER') and list_price gt 10
    &$select=item_id,item_desc,list_price
```

---

## Code Examples

### Basic Query

<!-- tabs -->

**Python**

```python
"""Query suppliers with $top and $select."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Query suppliers
    response = client.get(
        f"{BASE_URL}/odataservice/odata/table/supplier",
        params={"$top": 10, "$select": "supplier_id,supplier_name"},
        headers=headers,
    )
    response.raise_for_status()

    data = response.json()
    for supplier in data["value"]:
        print(f"{supplier['supplier_id']}: {supplier['supplier_name']}")
```

**C#**

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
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
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

// Query suppliers
var select = Uri.EscapeDataString("supplier_id,supplier_name");
var url = $"{BaseUrl}/odataservice/odata/table/supplier?$top=10&$select={select}";
var response = await client.GetAsync(url);
response.EnsureSuccessStatusCode();

var json = await response.Content.ReadAsStringAsync();
var data = JsonDocument.Parse(json).RootElement;
foreach (var supplier in data.GetProperty("value").EnumerateArray())
{
    var supplierId = supplier.GetProperty("supplier_id");
    var supplierName = supplier.GetProperty("supplier_name");
    Console.WriteLine($"{supplierId}: {supplierName}");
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

// Some middleware answers this endpoint in XML even when asked for JSON.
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

### Filtered Query

<!-- tabs -->

**Python**

```python
"""Query active price pages for a supplier."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SUPPLIER_ID = 10050                       # supplier to look up price pages for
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    # Get price pages for supplier
    params = {
        "$filter": f"supplier_id eq {SUPPLIER_ID} and row_status_flag eq 704",
        "$select": "price_page_uid,description,calculation_value1",
        "$orderby": "description",
    }

    response = client.get(
        f"{BASE_URL}/odataservice/odata/table/price_page",
        params=params,
        headers=headers,
    )
    response.raise_for_status()

    data = response.json()
    for page in data["value"]:
        print(page["price_page_uid"], page["description"], page["calculation_value1"])
```

**C#**

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const int SupplierId = 10050;                            // supplier to look up price pages for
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
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

// Get price pages for supplier
var filter = Uri.EscapeDataString($"supplier_id eq {SupplierId} and row_status_flag eq 704");
var select = Uri.EscapeDataString("price_page_uid,description,calculation_value1");
var orderby = Uri.EscapeDataString("description");

var url = $"{BaseUrl}/odataservice/odata/table/price_page?$filter={filter}&$select={select}&$orderby={orderby}";
var response = await client.GetAsync(url);
response.EnsureSuccessStatusCode();

var json = await response.Content.ReadAsStringAsync();
var data = JsonDocument.Parse(json).RootElement;
foreach (var page in data.GetProperty("value").EnumerateArray())
{
    var uid = page.GetProperty("price_page_uid");
    var description = page.GetProperty("description");
    var calcValue = page.GetProperty("calculation_value1");
    Console.WriteLine($"{uid} {description} {calcValue}");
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

// Some middleware answers this endpoint in XML even when asked for JSON.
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

### Pagination Helper

<!-- tabs -->

**Python**

```python
"""Fetch all records from a table via $skip/$top pagination."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
TABLE = "supplier"                        # table to page through
FILTER_EXPR = "row_status_flag eq 704"    # optional; set to None for no filter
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


def get_all_records(client, headers, base_url, table, filter_expr=None, page_size=5000):
    """Fetch all records with automatic pagination.

    Args:
        client: An authenticated httpx.Client.
        headers: Request headers, including the Authorization bearer token.
        base_url: OData service base URL.
        table: Table name to query.
        filter_expr: Optional OData $filter expression.
        page_size: Records per request. Larger values mean fewer HTTP
            round-trips, which is usually the biggest performance factor.
            Use 5,000-25,000 for bulk/preload scenarios. Use 50-200
            when paginating for a UI. There is no documented server-side
            maximum -- 25,000 has been verified in production.
    """
    records = []
    skip = 0

    while True:
        params = {"$top": page_size, "$skip": skip, "$count": "true"}
        if filter_expr:
            params["$filter"] = filter_expr

        response = client.get(
            f"{base_url}/table/{table}",
            params=params,
            headers=headers,
        )
        response.raise_for_status()
        data = response.json()

        records.extend(data["value"])
        total = data.get("@odata.count", len(records))

        if len(records) >= total:
            break
        skip += page_size

    return records


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",       # without this you get XML, not JSON
        "Content-Type": "application/json",
    }

    all_records = get_all_records(
        client,
        headers,
        f"{BASE_URL}/odataservice/odata",
        TABLE,
        filter_expr=FILTER_EXPR,
        page_size=200,
    )
    print(f"{len(all_records)} records fetched from {TABLE}")
```

**C#**

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string Table = "supplier";                        // table to page through
const string FilterExpr = "row_status_flag eq 704";     // optional; pass null for no filter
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
client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);

var records = await GetAllRecordsAsync(
    client, $"{BaseUrl}/odataservice/odata", Table, FilterExpr, pageSize: 200);
Console.WriteLine($"{records.Count} records fetched from {Table}");

// --- helpers ---------------------------------------------------------------

/// <summary>
/// Fetch all records with automatic pagination.
/// </summary>
/// <param name="client">An authenticated HttpClient.</param>
/// <param name="baseUrl">OData service base URL.</param>
/// <param name="table">Table name to query.</param>
/// <param name="filterExpr">Optional OData $filter expression.</param>
/// <param name="pageSize">
/// Records per request. Larger values mean fewer HTTP round-trips,
/// which is usually the biggest performance factor.
/// Use 5,000-25,000 for bulk/preload scenarios. Use 50-200
/// when paginating for a UI. There is no documented server-side
/// maximum -- 25,000 has been verified in production.
/// </param>
static async Task<List<JsonElement>> GetAllRecordsAsync(
    HttpClient client, string baseUrl, string table,
    string? filterExpr = null, int pageSize = 5000)
{
    var records = new List<JsonElement>();
    var skip = 0;

    while (true)
    {
        var query = $"$top={pageSize}&$skip={skip}&$count=true";
        if (filterExpr != null)
            query += $"&$filter={Uri.EscapeDataString(filterExpr)}";

        var url = $"{baseUrl}/table/{table}?{query}";
        var response = await client.GetAsync(url);
        response.EnsureSuccessStatusCode();

        var json = await response.Content.ReadAsStringAsync();
        var data = JsonDocument.Parse(json).RootElement;

        foreach (var item in data.GetProperty("value").EnumerateArray())
            records.Add(item.Clone());

        var total = data.TryGetProperty("@odata.count", out var countProp)
            ? countProp.GetInt32()
            : records.Count;

        if (records.Count >= total)
            break;
        skip += pageSize;
    }

    return records;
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

// Some middleware answers this endpoint in XML even when asked for JSON.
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

## Best Practices

1. **Always use $select** - Only request fields you need
2. **Add $filter early** - Filter server-side, not client-side
3. **Use $top for previews** - Don't fetch all data unnecessarily
4. **Right-size your page size** - Use large `$top` (5,000-25,000) for bulk/preload fetches; use small `$top` (50-200) for UI pagination. Round-trip overhead dwarfs payload size — see [Page Size Guidance](#page-size-guidance)
5. **Escape strings properly** - Double single quotes in values
6. **Handle null values** - Check for null in filters and responses

---

## Common Errors

| Error | Cause | Solution |
|-------|-------|----------|
| 400 Bad Request | Invalid filter syntax | Check filter expression |
| 401 Unauthorized | Invalid/expired token | Refresh token |
| 401/403 "Not authorized" | Valid token but missing P21 permissions | Enable "Allow OData API Service" in User Maintenance and grant table access in Role Maintenance → Dataservice Permission. See [Prerequisites](#prerequisites-user-credential-auth-only) |
| 404 Not Found | Table doesn't exist, or unsupported function | Verify table name; avoid `now()` |
| 500 Server Error | Query too complex | Simplify query |

### now() Function Not Supported

The standard OData `now()` function returns 404 in P21. Use explicit date values instead:

> Full runnable version: [Code Examples](#code-examples) — the Filtered Query example is a complete, authenticated program using the same `params` pattern.

<!-- tabs -->

**Python**

```python
# Calculate date in code
from datetime import date, timedelta
tomorrow = (date.today() + timedelta(days=1)).isoformat()

# Use in filter
params = {"$filter": f"expiration_date ge {tomorrow}"}
```

**C#**

```csharp
// Calculate date in code
var tomorrow = DateTime.Today.AddDays(1).ToString("yyyy-MM-dd");

// Use in filter
var filter = Uri.EscapeDataString($"expiration_date ge {tomorrow}");
var url = $"{odataUrl}/table/price_page?$filter={filter}";
```

<!-- /tabs -->

---

## Page Size Guidance

Each HTTP request carries overhead: TCP connection, authentication, query planning, and serialization. For large result sets, **the number of round-trips is usually the biggest performance factor**, not the response payload size.

### Choosing a Page Size

| Scenario | Recommended `$top` | Why |
|----------|---------------------|-----|
| Preloading / caching / bulk export | 5,000 - 25,000 | Minimize HTTP round-trips; 1 request beats 22 |
| UI pagination (browsable tables) | 50 - 200 | Match what the user actually sees |
| Unbounded queries (unknown size) | 1,000 - 5,000 | Balance round-trips vs memory |

> **No documented server-side cap.** The P21 SDK does not specify a maximum page size. The Web.config allows up to 100 MB responses. A `$top=25000` request has been verified working in production. Test with your dataset, but don't assume 100 is the right default.

### Real-World Impact

Fetching ~2,500 records with `$select` on a few columns:

| Page Size | Requests | Wall Time |
|-----------|----------|-----------|
| 100 | 25 | ~16s |
| 5,000 | 1 | ~1.7s |

The 10x improvement comes entirely from eliminating round-trip overhead.

### Deep pages: page on the key, not `$skip`

P21 stops an OData SQL command at **30 seconds** and answers **HTTP 404**, the same status as a missing object or a wrong column name, with this body text:

```text
Execution Timeout Expired.  The timeout period elapsed prior to completion of the operation or the server is not responding.
```

Retrying repeats the same cost. A `$skip` page is where this usually starts: the server re-reads every row before the offset, so on an object whose rows are expensive to produce, each page is slower than the one before. Measured on a test tenant, 26.1.6004.0 (November 2026), 5,000-row pages with `$orderby` on the key:

| Object | Rows | `$skip=0` | Deeper pages |
|---|---|---|---|
| A site view that joins and computes per item | 335,227 | 1.9 s | `$skip=50000` 17.8 s; `$skip=100000`, `200000` and `320000` each **404 at 30.3 s** |
| `view/p21_view_po_line` | 1,071,130 | 0.4 s | `$skip=500000` 1.9 s |
| `table/oe_line` | 2,997,761 | 0.3 s | `$skip=2000000` 0.5 s |
| `view/p21_view_inv_loc` | 603,116 | 0.3 s | `$skip=200000` 0.3 s |

Base tables and simple views ordered on an indexed key stay nearly flat; a view that joins or aggregates does not. An integration reading such a view in production failed the same way about 60,000 rows in.

**Page on the key instead.** Order on a unique key, and start each page after the last key the previous page returned:

```http
GET /odataservice/odata/view/p21_view_po_line?$select=po_line_uid,po_no,line_no&$orderby=po_line_uid&$top=5000
GET /odataservice/odata/view/p21_view_po_line?$select=po_line_uid,po_no,line_no&$orderby=po_line_uid&$top=5000&$filter=po_line_uid gt 1234567
```

Every page then costs about the same. The site view above read end to end in 68 pages, the slowest 2.1 s. For a key of two columns, order on both and filter `a gt x or (a eq x and b gt y)`: `view/p21_view_inv_loc` on `inv_mast_uid,location_id` in 20,000-row pages read 603,116 rows, each exactly once, slowest page 1.1 s.

Notes:

- **The key must be unique and every page must `$orderby` it.** Without a stable order, `$skip` paging over a view can repeat or drop rows; a key filter on a column with duplicates drops the rows that share the last value.
- **A 404 is ambiguous.** Read the body before you treat a 404 as "not found": `Execution Timeout Expired` means the query ran too long, not that the object is missing.
- **A narrower `$filter` is the other fix.** Key paging removes the re-read; it does not make one expensive page cheap.

<!-- tabs -->

```python
"""Read a whole table or view a page at a time on its key, so every page costs the same however deep it is."""
import re
import time

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
COLLECTION = "view/p21_view_po_line"      # table/... or view/...
KEY = "po_line_uid"                       # a unique, numeric column
COLUMNS = "po_line_uid,po_no,line_no,item_id,qty_ordered"
PAGE = 5000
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


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    last, rows_read, pages, slowest = None, 0, 0, 0.0
    while True:
        params = {"$select": COLUMNS, "$orderby": KEY, "$top": str(PAGE)}
        if last is not None:
            # The next page starts after the last key seen: no $skip, so no re-read.
            params["$filter"] = f"{KEY} gt {last}"
        started = time.perf_counter()
        r = client.get(f"{BASE_URL}/odataservice/odata/{COLLECTION}", params=params)
        if r.status_code == 404 and "Execution Timeout Expired" in r.text:
            raise RuntimeError("P21 stopped the query at its 30 s SQL limit; narrow $filter or shrink PAGE")
        r.raise_for_status()
        slowest = max(slowest, time.perf_counter() - started)
        rows = r.json()["value"]
        pages += 1
        rows_read += len(rows)
        # ... process rows here ...
        if len(rows) < PAGE:
            break
        last = rows[-1][KEY]
    print(f"{rows_read} rows in {pages} pages; slowest page {slowest:.1f} s")
```

```csharp
using System.Diagnostics;
using System.Globalization;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string Collection = "view/p21_view_po_line";   // table/... or view/...
const string Key = "po_line_uid";                    // a unique, numeric column
const string Columns = "po_line_uid,po_no,line_no,item_id,qty_ordered";
const int Page = 5000;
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

decimal? last = null;
long rowsRead = 0;
var pages = 0;
var slowest = TimeSpan.Zero;
while (true)
{
    var url = $"{BaseUrl}/odataservice/odata/{Collection}?$select={Columns}&$orderby={Key}&$top={Page}";
    if (last is not null)
    {
        // The next page starts after the last key seen: no $skip, so no re-read.
        url += "&$filter=" + Uri.EscapeDataString($"{Key} gt {last.Value.ToString(CultureInfo.InvariantCulture)}");
    }
    var watch = Stopwatch.StartNew();
    using var r = await client.GetAsync(url);
    var body = await r.Content.ReadAsStringAsync();
    if ((int)r.StatusCode == 404 && body.Contains("Execution Timeout Expired"))
    {
        throw new InvalidOperationException(
            "P21 stopped the query at its 30 s SQL limit; narrow $filter or shrink Page");
    }
    r.EnsureSuccessStatusCode();
    slowest = watch.Elapsed > slowest ? watch.Elapsed : slowest;
    using var d = JsonDocument.Parse(body);
    var rows = d.RootElement.GetProperty("value").EnumerateArray().ToList();
    pages++;
    rowsRead += rows.Count;
    // ... process rows here ...
    if (rows.Count < Page)
    {
        break;
    }
    last = rows[^1].GetProperty(Key).GetDecimal();
}
Console.WriteLine($"{rowsRead} rows in {pages} pages; slowest page {slowest.TotalSeconds:F1} s");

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

Both programs ran on the test tenant on 26.1.6004.0: each read `p21_view_po_line` in 215 pages (1,071,130 rows, slowest page 1.3 s), and, with the collection and key changed, the 335,227-row site view in 68 pages (slowest 2.5 s in Python, 4.7 s in C#).

> **Credit:** *@mrwuss* — from an integration's production load failures, reproduced and measured on a test tenant, November 2026 ([#290](https://github.com/mrwuss/p21-api-documentation/issues/290)).

---

## Performance Tips

- **Minimize HTTP round-trips** - This is the #1 factor. Use a large `$top` when you need all the data instead of looping with small pages
- **Always use $select** - Only request fields you need; smaller payloads transfer faster
- **Filter server-side** - Use `$filter` instead of fetching everything and filtering in code
- Use views for pre-joined data when available
- For UI-driven pagination, match page size to display needs (50-200 rows)

### Measured Performance

| Query Type | Records | Time |
|------------|---------|------|
| Simple table | 10 | ~100ms |
| Filtered query | 160 | ~115ms |
| Full table scan | 1000+ | ~500ms |
| Bulk fetch ($top=5000) | 2,500 | ~1.7s |

### Item ID and supplier part number lookups: bind `varchar`, not `nvarchar`

`inv_mast.item_id` and `inventory_supplier.supplier_part_no` are **`varchar(40)`**, collation `SQL_Latin1_General_CP1_CI_AS`, each with an index that leads on the column. A **direct SQL** read that compares either column to an `nvarchar` parameter makes SQL Server convert the column on every row, so it scans instead of seeking. Many drivers send a text parameter as `nvarchar` unless told otherwise; Python's `pyodbc` does.

Measured on play 26.1.6004.0 (November 2026), read-only, about 330,000 items and 375,000 item-supplier rows, a fresh random set of values for each run, three rounds in rotating order:

| Lookup, one query per value | `nvarchar` parameter (driver default) | `CAST(? AS varchar(40))` | Control: `CONVERT(nvarchar(40), column) = ?` |
|---|---|---|---|
| `inv_mast.item_id`, 200 values | 6.5–6.6 s (about 33 ms each) | 0.13–0.16 s (under 1 ms each) | about 33 ms each, the same as the default |
| `inventory_supplier.supplier_part_no`, 200 values | 22–23 s (about 110 ms each) | 1.0–1.5 s | about 105 ms each |

The default costs the same as a lookup that deliberately converts the column, which is a scan. Fix it in the SQL text, which works with any driver:

```sql
SELECT inv_mast_uid FROM inv_mast WHERE item_id = CAST(? AS varchar(40));
SELECT inventory_supplier_uid FROM inventory_supplier WHERE supplier_part_no = CAST(? AS varchar(40));
```

Or bind the parameter's type. In `pyodbc`, before each `execute`: `cursor.setinputsizes([(pyodbc.SQL_VARCHAR, 40, 0)])` (in a separate run, 0.14 s for 200 item IDs against 0.17 s with the `CAST`, and 0.32 s against 0.34 s for 200 part numbers). In other drivers, declare the parameter as `varchar(40)` rather than relying on the default.

**OData `eq` filters do not show this cost.** Measured the same way over OData (40 lookups per form, median of each, two rounds): `item_id eq '...'` took 285–299 ms and `supplier_part_no eq '...'` 271–282 ms, the same as an integer-key lookup on the same table (283–296 ms and 280–284 ms). A non-sargable `endswith(item_id, '...')` took 348–367 ms. `toupper(...)` in a filter returns 404, so it is not a way to fold case over OData either.

### Separator-insensitive item lookup: keep folded IDs and sync on `date_last_modified`

A lookup that ignores case and separators (`ab-12 x` finding `AB12X`) has no index to use: `inv_mast` has no computed column, and no index covers a folded form of `item_id`, so every such query scans the item table. Measured read-only on play 26.1.6004.0 (November 2026), about 330,000 items, folding with `REPLACE(REPLACE(REPLACE(UPPER(item_id), '-', ''), ' ', ''), '.', '')`:

| Query | Time |
|---|---|
| Folded `item_id` `IN (...)`, 1 value | 0.21 s |
| Folded `item_id` `IN (...)`, 20 values | 3.6 s |
| Folded `item_id` `=`, 20 separate queries | 4.4 s |
| `date_last_modified >= <one day ago>` (indexed), 16 rows | 0.002 s |

OData offers no way round it: `toupper(...)` in a `$filter` returns 404, and string functions such as `endswith` scan too ([above](#item-id-and-supplier-part-number-lookups-bind-varchar-not-nvarchar)).

**Hold the folded IDs yourself and keep them current from `inv_mast.date_last_modified`.** The column has its own index (`idx_inv_mast_date_last_modified` on the test tenant), and every `Item` save stamps it. Verified on throwaway items through the `Item` service, `date_last_modified` read back over OData after each POST, two seconds apart:

| `Item` save | `date_last_modified` |
|---|---|
| Create | equals `date_created` |
| Header edit (`item_desc`) | moved |
| Alternate code added, then soft-deleted (`TABPAGE_3`) | moved, both times |
| Location edit (`TABPAGE_17.invloclist`) | moved |
| Soft delete (`delete_flag` `ON`) | moved; `delete_flag` `Y` |
| A save with no change (the key alone, or the same `item_desc`) | moved |

So a sync reads every item stamped since its last run, folds each ID and applies it: an active item adds or keeps its folded key, a soft-deleted one comes out. Notes:

- **Filter `ge` the stored stamp, not `gt`, and dedupe on `inv_mast_uid`.** Several rows can carry the same stamp, and a `gt` from the last row seen can skip a row saved in the same instant. The date-time literal needs a `T` and a UTC offset, unquoted ([details](#filter-filter-results)).
- **Rebuild the stored stamp's offset before you filter on it.** OData returns every value with the offset of the moment you read it, and converts a filter literal with the offset in force on the literal's own date. A stamp read on one side of a clock change and filtered on the other is off by an hour, and a `ge` filter then skips that hour. Store the stamp as wall-clock time and attach the offset for its date, or step back an hour and let the dedupe absorb the overlap ([details](#date-time-offsets-what-p21-returns-and-what-a-filter-compares)).
- **Several item IDs can fold to one key.** Keep a list per key, and remove only the item that was deleted.
- **A save that changes nothing still moves the stamp**, so expect some rows with nothing new.
- Writes through other routes (the Inventory REST API, item merges, pricing and costing windows) were not tested; check the stamp moves for any route your integration depends on.

<!-- tabs -->

```python
"""Read the items changed since a stamp over OData and fold their IDs for a separator-insensitive lookup."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
SINCE = "2026-11-11T00:00:00-06:00"       # last stamp you stored; T and a UTC offset, unquoted
PAGE = 5000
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


def fold(item_id: str) -> str:
    """Upper-case and drop everything but letters and digits: 'ab-12 x' -> 'AB12X'."""
    return re.sub(r"[^A-Z0-9]", "", item_id.upper())


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    changed, skip = [], 0
    while True:
        # date_last_modified is indexed, and every Item save stamps it (create, edit,
        # soft delete). Order on it plus the key so paging is stable.
        r = client.get(f"{BASE_URL}/odataservice/odata/table/inv_mast", params={
            # ge, not gt: rows can share a stamp, so re-read the last one and dedupe.
            "$filter": f"date_last_modified ge {SINCE}",
            "$select": "inv_mast_uid,item_id,delete_flag,date_last_modified",
            "$orderby": "date_last_modified,inv_mast_uid",
            "$top": str(PAGE), "$skip": str(skip),
        })
        r.raise_for_status()
        rows = r.json()["value"]
        changed += rows
        if len(rows) < PAGE:
            break
        skip += PAGE
    latest = {row["inv_mast_uid"]: row for row in changed}   # dedupe on the key
    # Apply these to the folded map you keep: several item IDs can fold to one key.
    upserts = [(fold(r["item_id"]), r["item_id"]) for r in latest.values() if r["delete_flag"] != "Y"]
    removals = [(fold(r["item_id"]), r["item_id"]) for r in latest.values() if r["delete_flag"] == "Y"]
    print(f"{len(latest)} items changed since {SINCE}: {len(upserts)} to add or keep, {len(removals)} to remove")
    for key, item_id in sorted(upserts)[:20]:
        print(f"  {key} -> {item_id}")
    if changed:
        print("store this as the next SINCE:", changed[-1]["date_last_modified"])
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string Since = "2026-11-11T00:00:00-06:00";    // last stamp you stored; T and a UTC offset, unquoted
const int Page = 5000;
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

var latest = new Dictionary<long, JsonElement>();   // dedupe on the key
var lastStamp = "";
for (var skip = 0; ; skip += Page)
{
    // date_last_modified is indexed, and every Item save stamps it (create, edit,
    // soft delete). ge, not gt: rows can share a stamp, so re-read the last one.
    var url = $"{BaseUrl}/odataservice/odata/table/inv_mast" +
              "?$select=inv_mast_uid,item_id,delete_flag,date_last_modified" +
              "&$orderby=date_last_modified,inv_mast_uid" +
              $"&$top={Page}&$skip={skip}&$filter=" + Uri.EscapeDataString($"date_last_modified ge {Since}");
    using var r = await client.GetAsync(url);
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var rows = d.RootElement.GetProperty("value").EnumerateArray().Select(x => x.Clone()).ToList();
    foreach (var row in rows)
    {
        latest[row.GetProperty("inv_mast_uid").GetInt64()] = row;
        lastStamp = row.GetProperty("date_last_modified").GetString() ?? lastStamp;
    }
    if (rows.Count < Page)
    {
        break;
    }
}

// Apply these to the folded map you keep: several item IDs can fold to one key.
var upserts = latest.Values.Where(r => r.GetProperty("delete_flag").GetString() != "Y")
    .Select(r => (Key: Fold(r.GetProperty("item_id").GetString() ?? ""), Id: r.GetProperty("item_id").GetString())).OrderBy(x => x.Key).ToList();
var removals = latest.Values.Count(r => r.GetProperty("delete_flag").GetString() == "Y");
Console.WriteLine($"{latest.Count} items changed since {Since}: {upserts.Count} to add or keep, {removals} to remove");
foreach (var (key, id) in upserts.Take(20))
{
    Console.WriteLine($"  {key} -> {id}");
}
if (lastStamp.Length > 0)
{
    Console.WriteLine($"store this as the next Since: {lastStamp}");
}

// Upper-case and drop everything but letters and digits: "ab-12 x" -> "AB12X".
static string Fold(string itemId) => Regex.Replace(itemId.ToUpperInvariant(), "[^A-Z0-9]", "");

static async Task<string> GetTokenAsync(HttpClient c)
{
    var p = JsonSerializer.Serialize(new { username = Username, password = Password });
    using var r = await c.PostAsync(
        $"{BaseUrl}/api/security/token/v2",
        new StringContent(p, Encoding.UTF8, "application/json"));
    r.EnsureSuccessStatusCode();
    return ReadField(await r.Content.ReadAsStringAsync(), "AccessToken");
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

Both programs ran on play 26.1.6004.0: from a one-day stamp they each read 26 changed items (15 to add or keep, 11 to remove), and from a stamp a few minutes before the test they each read exactly the two throwaway items, both as removals after their soft delete.

*Verified by @mrwuss* ([#278](https://github.com/mrwuss/p21-api-documentation/issues/278)).

### Avoiding N+1 Query Patterns

When working with related entities (e.g., pages → books → libraries), avoid fetching related data in a loop:

> Full runnable version: [Pagination Helper](#pagination-helper) — fetch each related set with a single paged query instead of one call per row.

<!-- tabs -->

**Python**

```python
# BAD: N+1 queries - one query per page
for page in pages:
    book = await odata.get_book_for_page(page['uid'])  # N queries!
    library = await odata.get_library_for_book(book['uid'])  # N more!
```

**C#**

```csharp
// BAD: N+1 queries - one query per page
foreach (var page in pages)
{
    var book = await odata.GetBookForPageAsync(page["uid"]!.ToString());    // N queries!
    var library = await odata.GetLibraryForBookAsync(book["uid"]!.ToString()); // N more!
}
```

<!-- /tabs -->

**Solution 1: Batch queries**

Collapse the N follow-up queries into one by joining the ids with `or`. This is the real fix for the N+1 above — the loop below is what it replaces.

> ### The `in` operator is silently ignored — do not use it
>
> The obvious way to batch is `$filter=price_page_uid in (2,3,4)`. **It returns HTTP 200 and the entire table.** Verified on 26.1.5910.3 (2026-08-11) against a view holding 50,077 rows:
>
> | Filter | Result |
> |---|---|
> | *(none)* | 200 — **50,077 rows** |
> | `price_page_uid in (2,3,4)` | 200 — **50,077 rows** (filter dropped) |
> | `price_page_uid eq 2 or price_page_uid eq 3` | 200 — **2 rows** (correct) |
> | `price_page_uid zz 2` (deliberate garbage) | 404 — `Syntax error at position 17` |
>
> The service *does* validate filter syntax — garbage is rejected loudly. `in` parses and is then discarded, so you get a successful-looking response, no warning, and every row in the table. On a large view that is a silent full-table scan feeding whatever you do next. **Use an `or` chain.**
>
> Keep the chain inside the [length limits](#long-filters-and-post-query): a `GET` query string stops at 8,192 characters, and a flat chain stops at 799 terms. Batches of about 50 ids per `GET` stay well inside both; `POST /$query` takes several hundred per call.

<!-- tabs -->

**Python**

```python
# Get all pages first -- one query
pages = await odata.query("price_page", filter_expr="supplier_id eq 10050")
page_uids = [p["price_page_uid"] for p in pages]

# Then ONE query per batch of ids instead of one per id.
# `in` is silently ignored on this service -- join with `or`.
BATCH = 50
links = []
for i in range(0, len(page_uids), BATCH):
    chunk = page_uids[i:i + BATCH]
    or_chain = " or ".join(f"price_page_uid eq {uid}" for uid in chunk)
    links += await odata.query("price_page_x_book", filter_expr=or_chain)
```

**C#**

```csharp
// Get all pages first -- one query
var pages = await odata.QueryAsync("price_page", filterExpr: "supplier_id eq 10050");
var pageUids = pages.Select(p => p["price_page_uid"]!.ToString()).ToList();

// Then ONE query per batch of ids instead of one per id.
// `in` is silently ignored on this service -- join with `or`.
const int Batch = 50;
var links = new List<JsonElement>();
for (var i = 0; i < pageUids.Count; i += Batch)
{
    var chunk = pageUids.Skip(i).Take(Batch);
    var orChain = string.Join(" or ", chunk.Select(uid => $"price_page_uid eq {uid}"));
    links.AddRange(await odata.QueryAsync("price_page_x_book", filterExpr: orChain));
}
```

<!-- /tabs -->

**Solution 2: Cache lookups**

For repeated lookups (like library-to-book mapping), cache results:

> Full runnable version: [Code Examples](#code-examples) — no full program in this doc wraps caching directly; combine the cache pattern below with the authenticated request/response handling shown in Basic Query.

<!-- tabs -->

**Python**

```python
class P21OData:
    def __init__(self):
        self._library_book_cache: dict[str, dict | None] = {}

    async def get_book_for_library(self, library_id: str) -> dict | None:
        # Return cached result if available
        if library_id in self._library_book_cache:
            return self._library_book_cache[library_id]

        # Fetch and cache
        result = await self._fetch_book_for_library(library_id)
        self._library_book_cache[library_id] = result
        return result
```

**C#**

```csharp
public class P21OData
{
    private readonly Dictionary<string, JsonElement?> _libraryBookCache = new();

    public async Task<JsonElement?> GetBookForLibraryAsync(string libraryId)
    {
        // Return cached result if available
        if (_libraryBookCache.TryGetValue(libraryId, out var cached))
            return cached;

        // Fetch and cache
        var result = await FetchBookForLibraryAsync(libraryId);
        _libraryBookCache[libraryId] = result;
        return result;
    }
}
```

<!-- /tabs -->

---

## The other OData surface: `/data/erp/views/v1`

A P21 server exposes **two** OData endpoints. Everything above describes `/odataservice/odata/`. The middleware's API Reference page also lists a **Data Services** family at `/data/erp/views/v1` — an older, narrower surface that is genuinely useful for one thing the current one does awkwardly: **fetching a single record by key**.

Verified on a 26.1 tenant, August 2026.

### Which one you want

| | `/odataservice/odata/{table,view}` | `/data/erp/views/v1` |
|---|---|---|
| **Protocol** | OData **v4** (`@odata.context`) | OData **v3** (`odata.metadata`) |
| **Coverage** | Every exposed table and view (thousands) | **118 curated views**, all `p21_view_*` |
| **Single row by key** | Filter and take the first result | **Native** — `view('key')` |
| **User Defined Fields** | Queryable | **Not queryable** (documented limitation) |
| **Writes / joins** | Neither | Neither |

Both are read-only, both need the same token, and neither can join — you assemble related data client-side. A third Data Services root, [`/data/manifest/v1`](#a-data-services-root-that-writes-datamanifestv1), does accept writes.

> The SDK page for this endpoint claims v4, which appears to be copied from its sibling page. The wire format says v3 (`odata.metadata` at the document root, `#p21_view_oe_hdr/@Element` for a single entity). Trust the wire.

### Listing what's exposed

```http
GET {base}/data/erp/views/v1
```

Returns the 118 available views. The set is inventory- and order-centric — `p21_view_oe_hdr`, `p21_view_oe_line`, `p21_view_invoice_hdr`, `p21_view_po_hdr`, `p21_view_inv_mast`, `p21_view_inv_loc`, `p21_view_lot`, `p21_view_prod_order_hdr`, `p21_view_job_price_hdr`, the allocation-finder views, and so on. If your view is on the list, this endpoint is often the shorter path; if not, use `/odataservice/`.

### Fetching one record by key

This is the reason to know the endpoint exists:

```http
GET {base}/data/erp/views/v1/p21_view_oe_hdr('1001234')
```

```json
{"odata.metadata": "{base}/data/erp/views/v1/$metadata#p21_view_oe_hdr/@Element",
 "order_no": "1001234", "customer_id": "100200", "order_date": "..."}
```

For a view with a **compound key**, name each part — and mind the OData type suffixes, which is where this bites:

```http
GET {base}/data/erp/views/v1/p21_view_customer(company_id = '1', customer_id = 100915M)
```

The trailing **`M` marks an `Edm.Decimal`**. Omitting it, or quoting a numeric key, produces the same `incompatible types` family of errors documented under [Data Type Formatting](#data-type-formatting) — the rules there apply to both surfaces.

### Documented limitations

- **Read-only** — no create, update or delete.
- **No joins** — retrieve each set and join locally.
- **Curated views only** — the list above is all of it.
- **User Defined Fields cannot be queried.** *(Stated by Epicor for this surface. Not re-tested against `/odataservice/`, which does expose UDF columns on the tables that carry them.)*
- **`$count` is rejected.** `?$count=true` is HTTP 400, *"The query parameter '$count' begins with a system-reserved '$' character but is not recognized"*, and `/$count` is HTTP 415. This is OData v3: send `$inlinecount=allpages` and read `odata.count` (a string) from the response. *(play 26.1.5950.0, 2026-10-29.)*

*(Source: middleware API Reference (`{middleware}/docs/apiref.aspx`) and the SDK Data Services v1 reference guide; view count and key addressing verified live.)*

### A Data Services root that writes: `/data/manifest/v1`

`/data/manifest/v1/` (trailing slash; the bare path 307s) is a separate Data Services root for shipping-manifest data, the one Clippership uses. Its service document lists `clippership_return_10004`, `transfer_tracking`, `transport_shipping_info` and `p21_view_*` views over them. It speaks the same OData v3 as `/data/erp/views/v1`, but it is **not** read-only:

| Call | Result |
|---|---|
| `GET /data/manifest/v1/clippership_return_10004?$top=2` | 200, rows |
| `POST /data/manifest/v1/clippership_return_10004` with a JSON row | **201**; the row reads back over `/odataservice` with `last_maintained_by` set to the token's user |
| `DELETE /data/manifest/v1/clippership_return_10004({clippership_return_uid})` | **204**; the row is gone (a hard delete) |

A POST must carry every NOT NULL column, or it fails with HTTP 500 and the SQL message in `innererror.internalexception` (*"Cannot insert the value NULL into column 'handling_charge_flag'"*). The test row sent `pick_ticket_no`, `tracking_no`, `package_weight`, `shipped_date`, `carrier_name`, `total_charge`, `processed_flag`, `delete_flag` and `handling_charge_flag`.

This is a way to add more tracking numbers to a shipment than the Transaction API's shipping columns allow. It writes the table directly, with none of the window's validation, and the Clippership import decides what happens to a row. Test it on a test tenant first. *(Verified on play 26.1.5950.0, 2026-10-29, with one row marked `processed_flag` `Y` and `delete_flag` `Y`, then deleted. Community lead: Eric Davis, [P21WWUG topic](https://forums.p21ww.org/Topic234562.aspx).)*

---

## OData Schema Refresh

When **new tables or views** are added to the database, or **a column is added to an existing view**, the OData service must be refreshed by hand before it serves them. Until then, a `$select` of the new column answers HTTP 404 `Could not find a property named '<column>' ...`, so a release that reads the column before the refresh fails every read of that view. This was observed on a test tenant on 26.1.6004.0 (November 2026) by an integration that added a column to its own view; reproducing it needs rights to change a view, which the read-only checks here did not have. After their refresh, a full comparison of a test and a production tenant against SQL found every table, view and column served, except the only three `timestamp` (rowversion) columns in the database (`fulltext_timestamp` on `inv_mast` and two views of it), which OData does not expose.

A new view is reached by a **consumer key** only when the key's [OData allow-list](00-Authentication.md#the-odata-allow-list-is-baked-into-the-token-and-these-tokens-never-expire) names it, so add it to the key's scope as well, on each tenant. A site view named in a key's list reads with 200 through that key (test tenant and production, 26.1.6004.0).

To refresh:

1. Log in to the **SOA Middleware** home page (`https://{hostname}/api/admin`) — this requires the P21 user's **Access to SOA Admin Page** application-security setting to be **Yes**; see [Authentication § Application Security settings that affect API access](00-Authentication.md#application-security-settings-that-affect-api-access)
2. Go to **Administration** from the menu
3. Find the **"Refresh OData API service"** section
4. Click **"Refresh OData API service"**

![SOA Admin - Refresh OData API service](img/administration.jpg)

> **Note:** Schema changes from P21 application upgrades are handled automatically. Manual refresh is only needed for ad-hoc database changes between upgrades.

---

## Related

- [Authentication](00-Authentication.md)
- [API Selection Guide](01-API-Selection-Guide.md)
- [Error Handling](06-Error-Handling.md)
- [Batch Processing Patterns](09-Batch-Processing-Patterns.md) - Caching and N+1 query patterns
- [examples/python/odata/](https://github.com/mrwuss/p21-api-documentation/tree/master/examples/python/odata/) - Working examples
