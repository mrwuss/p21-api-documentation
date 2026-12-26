# Interactive API

> **Disclaimer:** This is unofficial, community-created documentation for Epicor Prophet 21 APIs. It is not affiliated with, endorsed by, or supported by Epicor Software Corporation. All product names, trademarks, and registered trademarks are property of their respective owners. Use at your own risk.

> **Original source:** much of this document's verified material — the response-window and popup mechanics, the in-window wizard, the `ui/full` surface — originates in [Alex Westemeier](https://github.com/AWestemeier)'s process work, re-verified here before publication. Section-level credits appear throughout.

---

## Overview

The Interactive API (IAPI) is a **stateful** RESTful API that simulates user interaction with P21 windows. It maintains session state, allowing you to perform complex multi-step operations with full business logic validation.

### Key Characteristics

- **Stateful** - Maintains session like a real user
- **Full business logic** - All validations applied
- **Window-based** - Works with P21 windows and fields
- **Response window handling** - Can handle dialogs
- **Complex workflows** - Multi-step operations supported

### When to Use

- Complex data entry requiring business logic
- Multi-step workflows with dependencies
- Operations that trigger response windows
- When you need to interact like a real user

---

## Endpoints

All Interactive API endpoints use the UI Server URL. First, obtain it:

```http
GET https://{hostname}/api/ui/router/v1/?urlType=external
```

Then use the returned URL as base:

### Session Management

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/ui/interactive/sessions` | POST | Create new session |
| `/api/ui/interactive/sessions` | GET | List open sessions |
| `/api/ui/interactive/sessions` | DELETE | End session |
| `/ui/common/v1/sessions/state?level=0` | GET | The session ID, user, start time and every open window (`Windows[]`: `ID`, `Class`, `MenuID`) |
| `/ui/common/v1/sessions/favorites` | GET | The user's favorite windows: menu name (`m_*`), `MenuId` and menu text |
| `/ui/common/v1/sessions/ping` | POST | Keep-alive; empty body, HTTP 200 |
| `/api/ui/admin/session/{sessionId}` | DELETE | End a session by ID |

> **The `/ui/common/v1/sessions/*` routes need an open Interactive session.** With only a bearer token they return HTTP 400 `{"ErrorMessage":"Invalid session"}`; after `POST /api/ui/interactive/sessions` they answer. `sessions/state` is the quickest way to see which windows a session still holds while debugging. `DELETE /api/ui/admin/session/{id}` returned HTTP 200, after which `GET /api/ui/interactive/sessions` was empty and `sessions/state` was back to *"Invalid session"*. All paths in this table are relative to the UI server (`{ui}`, from the router). *(Verified on play 26.1.5950.0, 2026-10-29, on the caller's own session only. Community lead: Felipe Maurer, P21WWUG forum.)*

### Window Operations (v2)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/ui/interactive/v2/window` | POST | Open a window |
| `/api/ui/interactive/v2/window?id={windowId}` | GET | Get window state |
| `/api/ui/interactive/v2/window?id={windowId}` | DELETE | Close window |

### Data Operations (v2, Recommended)

> **Important:** Some P21 servers only support v2 endpoints. If you receive 404 errors on v1 endpoints, use v2 instead.

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/ui/interactive/v2/data` | PUT | Save data |
| `/api/ui/interactive/v2/data?id={windowId}` | GET | Get active data |
| `/api/ui/interactive/v2/data?id={windowId}` | DELETE | Clear data |
| `/api/ui/interactive/v2/change` | PUT | Change field values |
| `/api/ui/interactive/v2/tab` | PUT | Change active tab |
| `/api/ui/interactive/v2/row` | POST | Add a row |
| `/api/ui/interactive/v2/row` | PUT | Change current row |
| `/api/ui/interactive/v2/rows/limits` | PUT | Set active row limits |
| `/api/ui/interactive/v2/rows/selected` | POST | Select multiple rows |
| `/api/ui/interactive/v2/tools?windowId={windowId}` | GET | Get available tools |
| `/api/ui/interactive/v2/tools` | POST | Run a tool |

> **Query Parameter Inconsistency:** Most v2 endpoints use `?id=` for the window identifier, but the **tools endpoint uses `?windowId=`**. Verified by live testing:
>
> | Endpoint | Accepts `?id=` | Accepts `?windowId=` |
> |----------|:-:|:-:|
> | GET/DELETE `/v2/window` | **Yes** | No (422) |
> | GET/DELETE `/v2/data` | **Yes** | No (400/422) |
> | GET `/v2/tools` | No (400) | **Yes** |
>
> Using the wrong parameter returns an error — there is no fallback. `GET /v2/tools?id=` fails with HTTP 400 and a validation body (`"The windowId field is required."`).

### Data Operations (v1 - Legacy)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/ui/interactive/v1/data` | PUT | Save data |
| `/api/ui/interactive/v1/data` | GET | Get active data |
| `/api/ui/interactive/v1/data` | DELETE | Clear data |
| `/api/ui/interactive/v1/change` | PUT | Change field values |
| `/api/ui/interactive/v1/tab` | PUT | Change active tab |
| `/api/ui/interactive/v1/row` | POST | Add a row |
| `/api/ui/interactive/v1/row` | PUT | Change current row |
| `/api/ui/interactive/v1/tools` | GET | Get available tools |
| `/api/ui/interactive/v1/tools` | POST | Run a tool |

> ⚠️ **On 26.1.5950.0 the v1 change route did not work as documented.** `PUT /api/ui/interactive/v1/change` returned **404** with either body. The other v1 rows were not re-tested. Without the `/api` prefix, `PUT {ui}/ui/interactive/v1/change` answered, but only to the **v2 body**: a `List` of `TabName` + `DatawindowName` + `FieldName` + `Value` loaded an order (`Status: 1`, `order_no` read back in the window), while the documented `ChangeRequests` + `DataWindowName` body returned HTTP 200, `Status: 0`, and changed nothing. `POST` to the same path is 405. Use the v2 endpoints; if you maintain v1 code, send it the v2 body and check `Status`. *(Verified on play 26.1.5950.0, 2026-10-29. Community lead: Felipe Maurer, P21WWUG forum.)*

---

## Authentication

Include the Bearer token in the Authorization header:

```http
POST /api/ui/interactive/sessions HTTP/1.1
Host: {ui-server-host}
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Content-Type: application/json
Accept: application/json
```

See [Authentication](00-Authentication.md) for token generation.

---

## Session Lifecycle

### 1. Start Session

```json
POST /api/ui/interactive/sessions
{
    "ResponseWindowHandlingEnabled": false
}
```

Response (**25.2**):
```json
{
    "SessionId": "abc123...",
    "Status": "Active"
}
```

Response (**2026.1** — the identifier is renamed `SessionId` → `Id`):
```json
{
    "Id": "3f2b8c9e-1234-4a5b-9c0d-7e8f9a0b1c2d",
    "Properties": [
        {
            "Name": "Telemetry",
            "Properties": {
                "fullversion": "26.1.5894.1",
                "shortversion": "26.1",
                "configurationid": "1234"
            }
        }
    ]
}
```

> **Read both keys** — `data.get("Id") or data.get("SessionId")` — so one client works across versions. See [Breaking Changes § 2026.1](14-Breaking-Changes.md#p21-20261).

> **This is also how you find your middleware build.** P21 exposes no version endpoint (`/api/version`, `/api/v2/version` and similar all return 404). On 2026.1 the session-create response carries it under `Properties[0].Properties.fullversion` — the most reliable way to confirm which build you're talking to before relying on any version-specific behavior.

#### Session Parameters (UserParameters)

The session creation body accepts these optional parameters:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `SessionType` | string | `"User"` | `User` (real user login), `Auto` (automated process), or `AutoInteractive` (automated without noninteractive API profile). Affects license consumption and behavior. **An `Auto` session answers some prompts with their default even when `ResponseWindowHandlingEnabled` is `true`** — see [below](#sessiontype-auto-answers-some-prompts-itself) |
| `SessionTimeout` | int | Server default (60s) | Inactivity timeout in seconds before the session is cleaned up |
| `ResponseWindowHandlingEnabled` | bool | `true` | When `false`, response windows (dialogs) are auto-answered with the default response (usually "Yes"). Set to `true` if you need to inspect and handle dialogs yourself, and leave `SessionType` out or set it to `User` ([why](#sessiontype-auto-answers-some-prompts-itself)) |
| `ClientPlatformApp` | string | null | Identifier for your application (useful for server-side logging) |
| `WorkstationID` | string | null | User-defined value to identify the PC or device initiating the session |

**Example with multiple parameters:**

```json
POST /api/ui/interactive/sessions
{
    "SessionType": "Auto",
    "SessionTimeout": 120,
    "ResponseWindowHandlingEnabled": false,
    "ClientPlatformApp": "PricePageSync",
    "WorkstationID": "INTEGRATION-01"
}
```

> **Session pool limits:** The server has a finite pool of API instances (default: 5). If all instances are busy, new session requests will wait up to 60 seconds before timing out. See [Session Pool Troubleshooting](07-Session-Pool-Troubleshooting.md) for configuration details and common issues.

### 2. Open Window

There are four ways to identify which window to open:

| Method | Field | Example | When to Use |
|--------|-------|---------|-------------|
| Service name | `ServiceName` | `"SalesPricePage"` | **Recommended — the only reliable identifier.** Works for every openable window |
| Menu title | `Title` | `"Sales Price Page Entry"` | Matches the menu label text — but can 400 where `ServiceName` succeeds (see caveat below) |
| Window name | `Name` | `"w_sales_price_page"` | Internal window name — same unreliability as `Title` |
| Menu ID | `MenuId` | `12345` | Numeric menu ID from P21 |

```json
POST /api/ui/interactive/v2/window
{
    "ServiceName": "SalesPricePage"
}
```

Or by menu title:
```json
{
    "Title": "Sales Price Page Entry"
}
```

Response:
```json
{
    "WindowId": "3f2b8c9e-1234-4a5b-9c0d-7e8f9a0b1c2d",
    "Title": "Sales Price Page Entry",
    "DataElements": [...]
}
```

> **Use `ServiceName` — the by-Name and by-Title paths are unreliable.** On 26.1 (verified 26.1.5894.1, July 2026), opening by `Name` or `Title` can be **rejected with HTTP 400 even for a window whose `ServiceName` opens fine**:
>
> ```text
> {"ServiceName": "Territory"}                 -> 200, window opens
> {"Name": "w_territory_maint"}                -> 400 "Cannot open window w_territory_maint because is not available or user <API_USER> does not have permission."
> {"Title": "Postal Code Group Maintenance"}   -> 400 (the window name resolves to empty in the error text)
> ```
>
> Despite the "not available or user does not have permission" wording, this is the same [undeployed/unavailable-window signal](03-Transaction-API.md#endpoints) seen on the Transaction API — a window is only reliably API-openable through a **registered service name**. Discover the service name for a window via `frame_menu.service_name` (see [Window→Service Discovery](#8-window-to-service-discovery-frame_menu)). Prefer `ServiceName` for every open.
>
> **Read the window name in the error — the blank is the diagnostic.** The message interpolates whatever name the middleware resolved, so an **empty** name means the identifier you sent resolved to nothing in the service registry, while an echoed name means it resolved and the window was refused. `{"ServiceName": "SupplierGroup"}` on a service that does not exist returns `Cannot open window  because is not available...` with two spaces where the name belongs; `{"Name": "w_supplier_group_maint"}` on the same window echoes the name back. A blank is your cue to check `frame_menu` for a NULL `service_name` and, if the window is web-enabled, to reach for [the `ui/full` surface](#the-uifull-surface-the-web-clients-own-rest-api) instead (verified 26.1.5940.0, August 2026).

### 3. Change Data

**v2 Format (Recommended):**

```json
PUT /api/ui/interactive/v2/change
{
    "WindowId": "3f2b8c9e-1234-4a5b-9c0d-7e8f9a0b1c2d",
    "List": [
        {
            "TabName": "FORM",
            "FieldName": "description",
            "Value": "New Description",
            "DatawindowName": "form"
        }
    ]
}
```

> **Note:** v2 uses `List` with `TabName`, while v1 uses `ChangeRequests` with `DataWindowName`. The `DatawindowName` field in v2 uses lowercase 'w'.

> **P21 25.2+ Breaking Change:** `DatawindowName` is now effectively **required** for v2 change requests. The 3-parameter form (TabName + FieldName + Value) stopped working after the 25.2 upgrade — you must include `DatawindowName` as the 4th field. Window data structures changed in 25.2 so the server can no longer auto-resolve the target datawindow from TabName alone. **Always include `DatawindowName` in change requests.**
>
> **Affected windows (confirmed):**
>
> | Window | Affected Field | Reporter |
> |--------|---------------|----------|
> | Item | Various | Community reports |
> | PO Receiving Group | `po_criteria_id` on `Criteria` tab | Jeff Patterson, Josiah Shollenberger |
> | Delivery List | Various | Community reports |
> | Group Pick Ticket | Various | Community reports |
> | ConvertPOToVoucher | `po_no` on `Voucher Information` tab | Jeff Patterson, Josiah Shollenberger |
> | Order Entry | `order_no` on `Order` tab | Neil Timmerman |
> | Clippership Auto Shipping | `pick_ticket_no` | Josh Owen |
> | Doc Links | Various | Jaime Nelson |
>
> The bug persists through at least version **25.2.5776.1**. Epicor has acknowledged this as a development bug.

**Fix example (C# SDK)** — the P21 C# SDK's `ChangeData`, not the REST call. For the REST equivalent see the change payloads in [Linking Price Page to Price Book](#example-linking-price-page-to-price-book).

```csharp
// Broken in 25.2+:
porgwindow.ChangeData("Criteria", "po_criteria_id", "20");

// Fixed — include DatawindowName:
porgwindow.ChangeData("Criteria", "tp_1_dw_1", "po_criteria_id", "20");
```

> *Credit: David Sokoloski (first discovered 4-param workaround), Jeff Patterson (confirmed fix)*

#### ValueType

Each change request supports an optional `ValueType` field:

| ValueType | Description |
|-----------|-------------|
| `"Display"` | The value as it appears on screen (default if omitted) |
| `"Data"` | The raw data value (e.g., internal key instead of display text) |

```json
{
    "TabName": "FORM",
    "DatawindowName": "form",
    "FieldName": "supplier_id",
    "Value": "10050",
    "ValueType": "Data"
}
```

Most of the time you can omit `ValueType` — the default `Display` works for typical field changes. Use `Data` when you need to set a field by its internal key value rather than its display text.

**v1 Format (Legacy):**

```json
PUT /api/ui/interactive/v1/change
{
    "WindowId": "w_sales_price_page",
    "ChangeRequests": [
        {
            "DataWindowName": "d_form",
            "FieldName": "description",
            "Value": "New Description"
        }
    ]
}
```

### 4. Save Data

**v2 Format (Recommended):**

```json
PUT /api/ui/interactive/v2/data
"3f2b8c9e-1234-4a5b-9c0d-7e8f9a0b1c2d"
```

> **Critical:** In v2, send just the WindowId GUID string as the JSON body - NOT wrapped in an object. This is a common source of 422 errors.

**v1 Format (Legacy):**

```json
PUT /api/ui/interactive/v1/data
{
    "WindowId": "w_sales_price_page"
}
```

### 5. Close Window

```json
DELETE /api/ui/interactive/v2/window?id=w_sales_price_page
```

### 6. End Session

```json
DELETE /api/ui/interactive/sessions
```

No body, no query parameter. The endpoint deletes **the session belonging to the bearer token you send** — which is why it needs neither.

> **A session can only be deleted by the token that created it.** Verified on 26.1.5910.3 (2026-08-11) and re-verified on 26.1.5950.0 (2026-09-11): create a session and `DELETE` it on the same token and you get `200` and the session is gone. Present a **different** token — a fresh login after your process restarted, another worker, a retry that re-authenticated — and *every* form is refused with `400 {"ErrorMessage":"Invalid session"}`:
>
> | Attempt (different token) | Result |
> |---|---|
> | `DELETE /sessions` (no body, as documented) | `400 Invalid session` |
> | `DELETE /sessions?id={sessionId}` | `400 Invalid session` |
> | `DELETE /sessions?sessionId={sessionId}` | `400 Invalid session` |
> | `DELETE /sessions` body `{"Id": "..."}` | `400 Invalid session` |
> | `DELETE /sessions` body `{"SessionId": "..."}` | `400 Invalid session` |
> | `DELETE /v2/sessions?id={sessionId}` | `404` (no such endpoint) |
>
> The orphan stays visible in `GET /api/ui/interactive/sessions` — the listing is scoped to the **user**, not the token, so a second token for the same login sees the session it cannot delete — and there is no documented way to reap it early: you wait out `SessionCleanupExpiration`. The practical rule: **delete the session on the token that opened it, in a `finally`, before that token goes out of scope.** Once the token is gone, so is your ability to clean up.

---

## Finding Field Names

To find the correct field and datawindow names:

1. Open P21 in the web client
2. Navigate to the window
3. Right-click on the field
4. Select **Help > SQL Information**
5. Note the datawindow name and column name

The API can run the same dialog without the client, and returns the datawindow's full `SELECT` as well — see [P21 SQL Information](#5-p21-sql-information).

---

## Window Discovery Techniques

> **Source**: Community working code + actual API testing (April 2026). Credit: Jon Christie.

Understanding a window's structure is essential before automating it. These techniques help you discover datawindow names, field names, available tools, and current data.

### 1. Get Window State

After opening a window, call `GetState()` (SDK) or `GET /api/ui/interactive/v2/window?id={windowId}` (REST) to retrieve the window definition — datawindows, fields, tabs, enabled states, and current data.

**The response shape**, verified live on 26.1.5910.3 (2026-08-11):

```jsonc
{
  "Data": { /* current values */ },
  "Definition": {
    "Id": "...", "Name": "...", "Title": "...",
    "TabPageList": [ /* array */ ],
    "Datawindows": {                 // a MAP keyed by datawindow name -- not an array
      "tp_1_dw_1": {
        "Name": "...", "ParentPage": "...", "Style": "...",
        "Fields": { /* also a MAP, keyed by field name */ }
      },
      "tp_17_dw_17": { }
    }
  }
}
```

Three things that catch people out:

- **Everything is under `Definition`.** The datawindows are not at the top level; `Data` is a sibling, not a parent.
- **`Datawindows` and `Fields` are maps, not arrays.** Iterating them positionally yields keys (strings), not objects. `TabPageList` *is* an array — the two shapes sit side by side.
- **You get the ACTIVE tab page's datawindows, not the whole window.** This is the part that misleads people into thinking a field doesn't exist. Verified on `SalesPricePage` (26.1.5910.3) by selecting each tab and re-reading:

  | After selecting tab | `Datawindows` contains |
  |---|---|
  | *(on open)* | `form` |
  | `VALUES` | `values` |
  | `COSTS` | `costs` |
  | `PO COST MULTIPLIERS` | `price_page_po_cost_calc` |

  Each selection **replaces** the previous one. So a datawindow's absence proves only that its tab isn't active — switch tabs with `PUT /v2/tab` (`PageName`) and read again, or use `definitions/{Service}.json` for the whole picture at once. The same caveat applies to `GET /v2/data`.

- **Interactive datawindow names are not the Transaction API's names.** The same tab is `form` here and `d_dw_price_page_main` in `definitions/SalesPricePage.json`; `values` vs `d_dw_price_page_values`; `costs` vs `d_dw_price_page_cost`. Both are correct — for their own API. Sending a `d_dw_*` name in an Interactive `DatawindowName`, or a short name in a Transaction `DataElement`, will not find the datawindow. The tab page names (`FORM`, `VALUES`, `COSTS`, `PO COST MULTIPLIERS`, `USED BY`, `TP_PRICE_PAGE_X_LOCATION`, `TIMESTAMPPRICE_PAGE`) are shared, and come back in `Definition.TabPageList` with their display text and `Enabled` state.

- **Field metadata here carries no dropdown values.** Each field exposes only `Name`, `Label`, `DataType` and `Enabled` — there is no `ValidValues`. To learn what a code field accepts, read the **Transaction** definition (`GET /api/v2/definition/{Service}`) even when you intend to drive the window interactively; it lists the display labels you send under `UseCodeValues: false`. See [SalesPricePage Codes](08-SalesPricePage-Codes.md).

Complete program — authenticates, opens a window by `ServiceName`, prints every tab and datawindow it exposes, then closes the window and the session. Run it against any window whose structure you need before automating it.

<!-- tabs -->

#### Python

```python
"""Open a P21 window and print the tabs, datawindows and fields it exposes."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SERVICE_NAME = "SalesPricePage"           # window to inspect — always open by ServiceName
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

    r = client.post(
        f"{ui_server}/api/ui/interactive/sessions",
        headers=headers,
        json={"ResponseWindowHandlingEnabled": False},
    )
    r.raise_for_status()
    session = r.json()
    # 25.2 returns SessionId; 2026.1 renamed it Id — read either.
    print("session:", session.get("Id") or session.get("SessionId"))

    window_id = None
    try:
        r = client.post(
            f"{ui_server}/api/ui/interactive/v2/window",
            headers=headers,
            json={"ServiceName": SERVICE_NAME},
        )
        r.raise_for_status()
        opened = r.json()
        window_id = opened.get("WindowId") or opened.get("Id")
        print("window:", window_id)

        r = client.get(
            f"{ui_server}/api/ui/interactive/v2/window",   # note: ?id=, not ?windowId=
            headers=headers,
            params={"id": window_id},
        )
        r.raise_for_status()
        state = r.json()
        definition = state.get("Definition", state)

        for tab in definition.get("TabPageList", []):
            print(f"tab {tab.get('Name')!r:32} enabled={tab.get('Enabled')}")

        # Datawindows arrive as a map keyed by name; normalise to a list either way.
        datawindows = definition.get("Datawindows", {})
        if isinstance(datawindows, dict):
            datawindows = [{"Name": k, **v} for k, v in datawindows.items()]
        for dw in datawindows:
            fields = dw.get("Fields", {})
            names = sorted(fields) if isinstance(fields, dict) else [
                f.get("Name") for f in fields
            ]
            print(f"datawindow {dw.get('Name')} (tab: {dw.get('ParentPage')})")
            print(f"    fields: {names}")
    finally:
        if window_id:
            client.delete(
                f"{ui_server}/api/ui/interactive/v2/window",
                headers=headers,
                params={"id": window_id},
            )
        # Always delete the session: a leaked one 409s ("Session already exists")
        # on your next create until it is cleaned up.
        client.delete(f"{ui_server}/api/ui/interactive/sessions", headers=headers)
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string ServiceName = "SalesPricePage";           // window to inspect — open by ServiceName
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

var sessionResponse = await client.PostAsync(
    $"{uiServer}/api/ui/interactive/sessions",
    Json(new { ResponseWindowHandlingEnabled = false }));
sessionResponse.EnsureSuccessStatusCode();
using (var session = JsonDocument.Parse(await sessionResponse.Content.ReadAsStringAsync()))
{
    // 25.2 returns SessionId; 2026.1 renamed it Id — read either.
    Console.WriteLine($"session: {Field(session.RootElement, "Id") ?? Field(session.RootElement, "SessionId")}");
}

string? windowId = null;
try
{
    var openResponse = await client.PostAsync(
        $"{uiServer}/api/ui/interactive/v2/window",
        Json(new { ServiceName }));
    openResponse.EnsureSuccessStatusCode();
    using (var opened = JsonDocument.Parse(await openResponse.Content.ReadAsStringAsync()))
        windowId = Field(opened.RootElement, "WindowId") ?? Field(opened.RootElement, "Id");
    Console.WriteLine($"window: {windowId}");

    // note: ?id=, not ?windowId=
    var stateResponse = await client.GetAsync(
        $"{uiServer}/api/ui/interactive/v2/window?id={windowId}");
    stateResponse.EnsureSuccessStatusCode();

    using var state = JsonDocument.Parse(await stateResponse.Content.ReadAsStringAsync());
    var definition = state.RootElement.TryGetProperty("Definition", out var d)
        ? d
        : state.RootElement;

    if (definition.TryGetProperty("TabPageList", out var tabs))
        foreach (var tab in tabs.EnumerateArray())
            Console.WriteLine($"tab {Field(tab, "Name")} enabled={Field(tab, "Enabled")}");

    if (definition.TryGetProperty("Datawindows", out var datawindows))
    {
        // Datawindows arrive as a map keyed by name; tolerate an array too.
        var entries = datawindows.ValueKind == JsonValueKind.Object
            ? datawindows.EnumerateObject().Select(p => (Name: p.Name, Value: p.Value))
            : datawindows.EnumerateArray().Select(e => (Name: Field(e, "Name") ?? "", Value: e));

        foreach (var (name, dw) in entries)
        {
            var fields = new List<string>();
            if (dw.TryGetProperty("Fields", out var f))
                fields = f.ValueKind == JsonValueKind.Object
                    ? f.EnumerateObject().Select(p => p.Name).ToList()
                    : f.EnumerateArray().Select(e => Field(e, "Name") ?? "").ToList();

            Console.WriteLine($"datawindow {name} (tab: {Field(dw, "ParentPage")})");
            Console.WriteLine($"    fields: {string.Join(", ", fields)}");
        }
    }
}
finally
{
    if (windowId is not null)
        await client.DeleteAsync($"{uiServer}/api/ui/interactive/v2/window?id={windowId}");

    // Always delete the session: a leaked one 409s ("Session already exists")
    // on your next create until it is cleaned up.
    await client.DeleteAsync($"{uiServer}/api/ui/interactive/sessions");
}

// --- helpers ---------------------------------------------------------------

static StringContent Json(object body) =>
    new(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");

static string? Field(JsonElement element, string name) =>
    element.TryGetProperty(name, out var value) ? value.ToString() : null;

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

**Example response** (sanitized, structure varies by window):

```json
{
  "Definition": {
    "Title": "Order Entry",
    "Datawindows": {
      "form": {
        "Fields": {
          "order_no": {"Label": "Order No", "Enabled": true, "DataType": 1},
          "customer_id": {"Label": "Customer ID", "Enabled": true, "DataType": 1}
        }
      }
    },
    "TabPageList": [
      {"Name": "Order", "DisplayText": "Order"},
      {"Name": "Line_Items", "DisplayText": "Line Items"}
    ]
  }
}
```

> **Tip:** Response windows return an empty `TabPageList` — that is how you can distinguish them from normal windows programmatically.

### 2. Get Available Tools

Call `GetTools()` (SDK) or `GET /api/ui/interactive/v2/tools?windowId={windowId}` (REST) to see available buttons. Tools can be queried at window, datawindow, and field levels by adding `dwName`, `fieldName`, and `row` parameters.

**Example response:**

```json
[
  {"ToolName": "cb_ok", "DatawindowName": null, "FieldName": null},
  {"ToolName": "cb_cancel", "DatawindowName": null, "FieldName": null},
  {"ToolName": "m_addlink", "DatawindowName": "Document_Link", "FieldName": null}
]
```

### 3. Get Current Data

Call `GetData()` (SDK) or `GET /api/ui/interactive/v2/data?id={windowId}` (REST) to retrieve the current data in each datawindow on the active tab. Returns column names, row data, active row index, and total row count.

### 4. Check Result Events

Every API response includes an `Events` collection. When a response window opens, look for `Name: "windowopened"` events. When tabs become enabled, look for `Name: "tabpageenabled"` events. When a new record is saved, look for `Name: "keygenerated"` events.

### 5. P21 SQL Information

In the P21 desktop or web client, right-click any field and select **Help > SQL Information**. This dialog shows:
- **Datawindow name** — the name to use in `DatawindowName` for change requests
- **Column name** — the field name to use in `FieldName`
- **Table name** — the underlying database table
- **The datawindow's full `SELECT`** — joins, computed columns, and the `/*MAIN WHERE CLAUSE*/` markers P21 fills at run time

This is the most reliable way to determine the exact names the API expects. You do not need the client for it: the dialog is a tool, `m_sqlinformation`, and the API runs it the same way the right-click does.

Full runnable version: [Read a window's SQL (SQL Information)](recipes/window-sql-information.md) — Python and C#.

#### Run SQL Information through the API

1. Open the window and select the tab that holds the datawindow (`PUT /v2/tab`). Some windows refuse the tool until a record is loaded — Order Entry answers `A valid customer ID must first be entered.` on the Items tab — so retrieve an existing record first. Do not save.
2. Run the tool with `POST {ui_server}/api/ui/interactive/v2/tools` (request below). `FieldName` is optional; `Row` is 1-based, and `0` works for a form. The result is `Status` 3 with a `windowopened` event. Its `windowid` is the dialog (`w_sql_info_expanded_response`), titled `SQL Information for {Tab} Tab on {Window}`, with tab pages `SQL INFO`, `LIST`, `SQL INFORMATION REPORT`, `SQL`, and `COMBINED REPORT`.
3. Read the `SQL INFO` text: `GET {ui_server}/ui/full/v1/grid/{popupId}/elements/state?dwName=sqlinfo&activeRows=*` (or the Interactive `GET /v2/data?id={popupId}`, since `SQL INFO` is the active tab on open). `Data["SQL INFO.sqlinfo"][0].text` holds the datawindow name, the window class (`Window Name:`), and the URL handler menu class.
4. Read the column map: select the page with `POST {ui_server}/ui/full/v2/window/page` `{"WindowId": "{popupId}", "PageName": "SQL INFORMATION REPORT"}`, then the same `elements/state` call with `dwName=showreport`. Each `info` row reads `Column N: {Label} = {table}.{column}`; computed columns come back as `{Label} = {expression}`.
5. Read the `SELECT`: select the `SQL` page on the web client's surface (request and answer below). The SQL is in the answer — there is no follow-up read.
6. Close the dialog (`DELETE /v2/window?id={popupId}`), then the window.

The tool request (step 2):

```http
POST {ui_server}/api/ui/interactive/v2/tools
{"WindowId": "{windowId}", "ToolName": "m_sqlinformation",
 "DatawindowName": "document_link", "FieldName": null, "Row": 0, "Text": null}
```

The `SQL` page request and its answer (step 5):

```http
POST {ui_server}/ui/full/v2/window/page
{"WindowId": "{popupId}", "PageName": "SQL"}
```

```jsonc
{
  "Result": {"TabDefinition": {
    "Name": "SQL",
    "Sections": [],
    "TextBoxes": [{"Name": "mle_text", "Type": "TextBox",
                   "Text": "--Document Links Tab on Item Maintenance\r\nSELECT document_link.document_link_uid ..."}]
  }},
  "Success": true, "State": "Normal"
}
```

> **The `SELECT` is not a datawindow, so the Interactive API never returns it.** The `SQL` tab holds a text box (`mle_text`), and the Interactive window definition lists datawindows only. `PUT /v2/tab` to `SQL` succeeds, and `GET /v2/data` then returns the `showreport` rows from the previous tab. The web client's `POST /ui/full/v2/window/page` returns the tab's controls — text box included — and accepts the popup the Interactive API opened, with the same API token.
>
> **Grid rows come back empty on `ui/full` until you ask for them.** `GET /ui/full/v2/data/data?id={popupId}&dw=showreport` returns `[]` with `TotalRows: 8` in `DataInformation`. `GET /ui/full/v1/grid/{popupId}/elements/state?dwName=showreport&activeRows=*` returns the rows, and `data/data` returns them too from then on.

**Example output** (Item window, Document Links tab, trimmed). The `SELECT` text keeps only a few line breaks (`\r\n` after the comment line and around some clauses); the columns are separated by runs of spaces. The line breaks and indentation here are added for reading:

```text
SQL INFO:
  No column was selected
  DataWindow Name: document_link
  Window Name: w_inventory_sheet
  URL Handler Menu Name: m_inventorymastermaintenance

SQL INFORMATION REPORT:
  Column 1: Document Link Uid = document_link.document_link_uid
  Column 2: Source Area = document_link.source_area_cd
  Column 9: Link Name = document_link.link_name
  Column 10: Link Path = document_link.link_path

SQL:
  --Document Links Tab on Item Maintenance
  SELECT document_link.document_link_uid
        ,document_link.source_area_cd
        ,document_link.key1_cd
        ,document_link.key1_value
        ...
        ,inv_mast.item_id
        ,document_link_area.display_area_cd
        ,COALESCE (document_link_entity_req.send_outside_use_docs_flag, 'N') send_outside_use_docs_flag
        ...
  /*MAIN FROM CLAUSE*/
  FROM   document_link
         INNER JOIN document_link_area ON (document_link_area.document_link_uid = document_link.document_link_uid)
         LEFT JOIN inv_mast ON (Cast(inv_mast.inv_mast_uid AS VARCHAR(50)) = document_link.key1_value)
                           AND (document_link.key1_cd = 'inv_mast_uid')
         LEFT OUTER JOIN document_link_entity_req ON ...
  /*MAIN WHERE CLAUSE*/
  /*MAIN GROUP BY CLAUSE*/
  GROUP BY document_link.document_link_uid, ...
```

**Passing `FieldName`** turns the `SQL INFO` text into a column report. Item window, `tp_1_dw_1`, `FieldName` `item_id`:

```text
Database name for 'Item ID' is inv_mast.item_id.
Column datatype is char(40).
The table to be updated is inv_mast.
The field name is item_id
The column usage is: The id used to refer to the item in the application..
DataWindow Name: tp_1_dw_1
Window Name: w_inventory_sheet
```

On a grid, pass `Row` too (Order Entry `items`, `FieldName` `unit_price`, `Row` `1` → `oe_line.unit_price`, `decimal(9)`, updates `oe_line`). A name that is not a column of the datawindow is ignored without an error, and the text reads `No column was selected`. The `SELECT` and the column map do not change with `FieldName`.

**What the `SELECT` is, and is not.** It is the datawindow's design-time SQL, including its retrieval arguments (`WHERE inv_mast.item_id = :item_id` on the Item header). The filter P21 adds at run time goes in at the `/*MAIN WHERE CLAUSE*/` marker and is not shown — the Order Entry `items` SQL ends in `WHERE oe_line.delete_flag = 'N'` with no order number. Site customizations are included: user-defined (`*_ud`) joins and columns appear in the `SELECT`, so treat the output as tenant-specific before you copy it anywhere public. The dialog title carries the record caption (for example `Order Entry: 1001234 (ACME Supply Company)`).

**Report windows.** The Interactive API refuses report windows by service name (`Cannot open window  because is not available or user … does not have permission.`). Open them on [the `ui/full` surface](#the-uifull-surface-the-web-clients-own-rest-api) by menu class instead, and run the same tool through `POST {ui_server}/ui/full/v2/window/tools` with the same body. On `ui/full` that call returns `Success: false` and `State: "Blocked"` — the dialog is a response window — and the dialog's id is in the `windowopened` event's `EventData.windowid`. A report's criteria datawindow has no `SELECT`: Purchase Order Report (`m_reprintpurchaseorders`, `poreportcriteriadw`) returns `External source data; no SQL select associated with displayed data`, and its column map lists the bare criteria names (`beg_po_no`, `end_po_no`, `print_qty`).

Verified on play 26.1.5950.0, October 2026: Item (`document_link`, `tp_1_dw_1`), Shipping (`document_link`), Order Entry (`order`, `items`), and Purchase Order Report (`poreportcriteriadw`). The tool reads only; nothing was saved.

### 6. Browser DevTools

When the P21 web client can do something the API docs don't show how to do, capture the request the web client sends and replay it. This is the prudent way to find an undocumented call:

1. Open the window in the P21 web client (`{base}/Prophet21/`) on a test tenant, and open the browser's Developer Tools (F12) on the **Network** tab.
2. Perform the one UI action you can't reproduce, and read the request it sends — URL and request payload. The web client talks to its own surface, `{ui_server}/ui/full/v2/...`, not to `/api/ui/interactive/`, so the call you need may exist only there.
3. Replay that exact request with the API bearer token, against the window your Interactive session opened. Confirm the effect — a button enabled, a row moved — before you rely on it.
4. Record what you tried that failed, too.

Guessing is the slow route: the server ignores body fields it does not know, so a wrong guess looks like a right one until it fails, often as an empty HTTP 500. **Worked example:** selecting one display area in the Item window's Add Link dialog. Every body guessed for `PUT /api/ui/interactive/v2/rows/selected` returned an empty 500; one captured click on an Available Area row gave the exact call, `POST {ui_server}/ui/full/v2/data/select` — see [Adding a Document Link in the Item Window](#adding-a-document-link-in-the-item-window). Some windows are not enabled in the web client, and then there is nothing to capture — see [The ui/full Surface](#the-uifull-surface-the-web-clients-own-rest-api).

### 7. Transaction API Service Definition

For windows that also exist as Transaction API services (Order, PurchaseOrder, Item, etc.), `GET /api/v2/definition/{ServiceName}` returns the full schema: every DataElement with its `DatawindowName`, `Type` (`Form`/`List`), `KeyFields`, and `FieldDefinitions[]` (field `Name`, `DbColumnName`, `DataType`, `Required`). This is the fastest way to enumerate which datawindows exist and which column names a write needs. See [Get Service Definition](03-Transaction-API.md#get-service-definition) in the Transaction API guide.

> **Warning — don't derive `TABPAGE_N` from the visible tab order:** The `TABPAGE_N` names are **not** sequential with the tabs you see in the UI. The PurchaseOrder window, for example, has 37 tab pages — many disabled or hidden, split across the header and detail bands — so the Items grid that *looks* like the second tab is actually `TABPAGE_17` (`tp_17_dw_17`). Counting visible tabs gives you the wrong name. Read the `TabPageList` from the window state (`GET /api/ui/interactive/v2/window?id={windowId}`) or cross-reference on the **datawindow name** (`tp_N_dw_N` / `d_...`). On the servers tested (25.2/26.x), the Interactive window's `TABPAGE_N` names matched the Transaction API definition's 1:1 — the datawindow name remains the safest identifier either way.

### 8. Window-to-Service Discovery (`frame_menu`)

Because [opening by `Name`/`Title` is unreliable](#2-open-window) and only a registered **service name** reliably opens a window, you need a way to map a menu item / `w_*` window to its service name. The `Prophet21.dbo.frame_menu` table is that map:

```sql
SELECT menu_item_name,      -- the menu label ("Territory Maintenance")
       stringparm,          -- the w_* window name ("w_territory_maint")
       class_name,          -- the m_* menu class ("m_territorymaintenance") — the ui/full route
       service_name,        -- the ServiceName ("Territory") — NULL = no Transaction/Interactive surface
       enabled,             -- menu item enabled
       new_ui_enabled,      -- available in the new (web) UI
       angular_enabled      -- available in the Angular client
FROM   frame_menu
WHERE  stringparm LIKE 'w[_]%';
```

- **`service_name`** is the identifier to pass as `ServiceName` — e.g. Territory Maintenance → `Territory`, Territory Group Maintenance → `TerritoryGroup`.
- **`service_name IS NULL`** marks a window with **no Transaction or Interactive surface** — it 500s on `GET /api/v2/definition/{guess}` and 400s on an Interactive by-Name open. It does *not* mean the window is unreachable: a NULL-service window that the web client can open is still drivable through [the `ui/full` surface](#the-uifull-surface-the-web-clients-own-rest-api) by its menu class name. Read the two columns together — **`service_name` NULL *and* `new_ui_enabled`/`angular_enabled` `'N'`** is the combination that means no API can reach it. On the tested 26.1 system, Zip Code Maintenance (`w_zip_code_maint`) and Postal Code Group Maintenance (`w_postal_code_group_maint`) are both NULL *and* web-disabled — classic-desktop-only, undeployed windows, refused on `ui/full` as well (see [Undeployed/unavailable windows](02-OData-API.md#undeployed-unlicensed-windows-readable-tables-no-api-surface)). Supplier Group Maintenance (`w_supplier_group_maint`) is the other case: NULL service name, web-enabled, and it opens on `ui/full`.
- **`class_name`** is the column you need for that fallback — the `m_*` menu class the `ui/full` surface opens windows by. Select it alongside `service_name` and you get both routes out of one query.
- This complements the [`window_x_menu` discovery path](03-Transaction-API.md#pdf-report-generation) documented for report (`m_*`) services: `window_x_menu` finds callable report names; `frame_menu.service_name` finds the interactive/transaction service name behind a maintenance window.

> Environment: verified on 26.1.5894.1 (play), July 2026. (The "does not have permission" wording names whichever user is calling — it's an availability signal, not a grantable permission.)

---

## Response Windows

Response windows (dialogs) can pop up during operations. When this happens:

1. The result will have `Status: 3` (Blocked)
2. Check the `Events` array for `windowopened`
3. Get the new window ID from the event data
4. Handle the response window (interact with it like any other window)
5. Close/dismiss it to resume the original operation

> **The popup's id lives in `Events` — not in the top-level `ResponseWindowId`.** That field exists in the response and is **empty on real 26.1 responses**, so a client that reads it gets `""` and concludes there is no popup to answer. A production integration had *every* blocked save fail this way before switching to the event. Read `Events[] → windowopened → Data[] → windowid`; check the top-level field first only as forward-compatibility, never as the primary source.

> **There is no *dedicated* "answer this dialog" endpoint.** Probed and dead (January 2026): `PUT /api/ui/interactive/v2/responsewindow` → 404, `PUT /api/ui/interactive/v2/responsewindows` → 404, `POST /api/ui/interactive/v2/button` → 404, `DELETE /api/ui/interactive/v2/window?button=No` → 400. Answer any response window, `w_message` included, through the general mechanism instead: discover buttons via `GET /tools?windowId={id}`, click one via `POST /tools` (see [Response Window Types](#response-window-types), [worked example](#worked-example-w_message-save-changes-before-closing)). This requires `ResponseWindowHandlingEnabled: true`. With `false`, a `w_message` is auto-answered with its default (usually "Yes") before it becomes a window you can query at all — e.g. changing `product_group_id` on `inv_loc` triggers a "update GL accounts?" dialog whose default **overwrites the location's GL, revenue, and COS accounts**. The Transaction API always takes that default and cannot answer No — see [03 § Changing a Location's Product Group Re-Syncs Its GL Accounts](03-Transaction-API.md#changing-a-locations-product-group-re-syncs-its-gl-accounts). The answer given is echoed in the response's `Messages` array as `"<question text> [Response: Yes]"`.

> **Status codes** match the `ResultStatus` enum in `P21.UI.Service.Model.Interactive.V2.ResultWrapper`:
> `None=0, Success=1, Failure=2, Blocked=3`.
> The API returns Status as an integer. String values (`"Success"`, `"Failure"`, `"Blocked"`) may appear in some contexts — handle both.

Example response with blocked status:
```json
{
    "Status": 3,
    "Events": [
        {
            "Name": "windowopened",
            "Data": [
                { "Key": "windowid", "Value": "w_response_123" }
            ]
        }
    ]
}
```

> **Note:** The `Events[].Data` field uses a key-value list format:
> `[{"Key": "windowid", "Value": "..."}]`

### Response Window Handling (Tabless Windows)

Response windows (popup dialogs) have **no tabs**. When you receive `Status: 3` (Blocked), a response window has appeared and you must interact with it before continuing. The critical difference from normal windows is that change requests on response windows require `TabName = null` because there are no tabs to reference.

**REST API pattern:**

Include `"TabName": null` in the change request payload:

```json
PUT /api/ui/interactive/v2/change
{
    "WindowId": "w_response_123",
    "List": [
        {
            "TabName": null,
            "DatawindowName": "datawindow_name",
            "FieldName": "field_name",
            "Value": "value"
        }
    ]
}
```

**REST examples (Python / C#)** — one step of a longer sequence: the response window must already have been opened by something (a tool, a save), and its ID comes from that call's `windowopened` event.

> Full runnable version: [Recipe: Add a Header Note](#recipe-add-a-header-note)

<!-- tabs -->

#### Python

```python
async def change_response_window_field(
    client: httpx.AsyncClient,
    ui_url: str,
    headers: dict[str, str],
    response_window_id: str,
    datawindow_name: str,
    field_name: str,
    value: str,
) -> dict:
    """Change a field on a tabless response window.

    Args:
        client: httpx async client.
        ui_url: UI server base URL.
        headers: Request headers with auth token.
        response_window_id: The response window ID from the windowopened event.
        datawindow_name: Datawindow name within the response window.
        field_name: Field to change.
        value: New value.

    Returns:
        Parsed response dict.
    """
    response = await client.put(
        f"{ui_url}/api/ui/interactive/v2/change",
        headers=headers,
        json={
            "WindowId": response_window_id,
            "List": [
                {
                    "TabName": None,
                    "DatawindowName": datawindow_name,
                    "FieldName": field_name,
                    "Value": value,
                }
            ],
        },
    )
    response.raise_for_status()
    return response.json()
```

#### C\#

```csharp
public async Task<JsonElement> ChangeResponseWindowFieldAsync(
    HttpClient http,
    string uiUrl,
    string responseWindowId,
    string datawindowName,
    string fieldName,
    string value)
{
    // Response windows have no tabs — set TabName to null
    var payload = new JsonElement
    {
        ["WindowId"] = responseWindowId,
        ["List"] = new JsonElement
        {
            new JsonElement
            {
                ["TabName"] = null,
                ["DatawindowName"] = datawindowName,
                ["FieldName"] = fieldName,
                ["Value"] = value
            }
        }
    };
    var content = new StringContent(payload.ToString(), Encoding.UTF8, "application/json");
    var response = await http.PutAsync($"{uiUrl}/api/ui/interactive/v2/change", content);
    response.EnsureSuccessStatusCode();

    return JsonElement.Parse(await response.Content.ReadAsStringAsync());
}
```

<!-- /tabs -->

> **Note:** The `TabName: null` pattern applies to response windows that accept change requests (editable dialogs with Status: 3/Blocked). `w_message` dialogs have no fields — `GET /window?id={popupId}` returns an empty `Datawindows`/`TabPageList`, only a `Title` — so dismiss them with `POST /tools` instead (see the [worked example](#worked-example-w_message-save-changes-before-closing) below). Use `ResponseWindowHandlingEnabled: false` only when the default answer is acceptable unconfirmed — the GL-account prompt's default overwrites GL/revenue/COS accounts.

**Common response window buttons:** `cb_ok`, `cb_cancel`, `cb_finish`, `cb_yes`, `cb_no`

Use `GET /api/ui/interactive/v2/tools?windowId={responseWindowId}` to discover which buttons are available, then `POST /api/ui/interactive/v2/tools` to click them. See the [Response Window Types](#response-window-types) section below for dismissal patterns.

*Credit: Jon Christie*

### Worked Example: "Item Issues Detected" (rule callback)

A concrete `w_rule_callback_response` case from the Item window. Items with data problems pop an **"Item Issues Detected"** dialog; the Transaction API cannot get past it (the change is discarded — see [Item Service gotchas](03-Transaction-API.md#item-service-gotchas)). Interactively, it's answerable:

1. Start the session with `ResponseWindowHandlingEnabled: true`.
2. Open the `Item` window and set `item_id` on `TABPAGE_1.tp_1_dw_1`. **Some items pop the dialog at retrieve time** — the moment `item_id` is set — which blocks the location list from loading. Check the result for a `windowopened` event and answer the popup immediately, not just at save.
3. Navigate and make your edits (e.g. select the location row on `TABPAGE_17.invloclist`, edit `TABPAGE_18.inv_loc_detail`).
4. `save()` — if the dialog opens, the result is Status 3 (Blocked) with a `windowopened` event carrying the popup's window ID.
5. Discover the buttons with `GET /v2/tools?windowId={popupId}`: `cb_1` = **"Yes, Proceed Anyway"**, `cb_2` = "No, Cancel". Run `cb_1` via `POST /v2/tools` with the popup's window ID; the save then commits.

Which items trip the rule is **deterministic**, not environmental luck: a site-configured DynaChange rule fires on every save of the Item window, and you can identify it — and usually fix the data instead — before writing any code. See [Item Issues Detected — Root Cause and Data Fix](03-Transaction-API.md#item-issues-detected-popup-root-cause-and-data-fix). Use this interactive path for the cases you cannot data-fix; don't hard-code a fallback list of items.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier).

**Verified: an HTS code the Transaction API could not write.** On items whose `Item` transaction for `hts_classification` failed with `Unexpected response window: Item Issues Detected`:

1. Start the session with `ResponseWindowHandlingEnabled: true`.
2. Open the `Item` window.
3. Set `item_id` on `TABPAGE_1.tp_1_dw_1`.
4. Select the `TP_ITEM_INTERNATIONAL` tab with `PUT /v2/tab`.
5. Change `hts_classification` on `tp_item_international`.
6. Save with `PUT /v2/data`.
7. Run `cb_1` on the popup the save opens.

Steps 3 to 5 did not raise the callback. The save returned `Status: 3` with a `windowopened` event, and `GET /v2/window` on that id named `w_rule_callback_response`. `cb_1` returned `Status: 1`, and the save committed.

The read-back showed the code in `inv_mast_trade`: in a new row when the item had none, or in the existing row's blank `hts_classification`. On `inv_mast`, `date_last_modified` and `last_maintained_by` were restamped with the session's user, and the row version (`fulltext_timestamp`) moved. No other columns changed in `inv_mast`, `inv_mast_trade`, `inventory_supplier` or `inventory_supplier_trade`. Run on a 26.1 test tenant (1 item) and on a production system (12 items), December 2026. Running `cb_2` instead raises *"DynaChange Rules Notification: Item confirmation cancelled. Clearing screen."* as a tool error, and nothing is written.

`cb_1` commits a save the rule flagged, so confirm the item's data first. Check the popup's class name before you answer it: run `cb_1` only on `w_rule_callback_response`. On any other popup, run `cb_2` and record the class name; expect the tool error above, with nothing written.

### Worked Example: `w_message` ("Save changes before closing?")

Every window can pop a `w_message` the same way: close it with an unsaved change pending. Built on the [PurchaseOrder Notepad Writes](#recipe-add-a-header-note) recipe — same window, same `cb_add` popup — extended by one step. Verified end-to-end on 26.1.5930.1 and re-run in full on 26.1.5950.0 (September 2026):

1. Run steps 1–5 of [Recipe: Add a Header Note](#recipe-add-a-header-note): open `PurchaseOrder` (session with `ResponseWindowHandlingEnabled: true`), load a PO, add a header note through the `w_notepad_response_lite` popup (`cb_add` → fill `topic`/`note` → `cb_select_all` → `cb_ok`) — but stop before step 6's save. The note is staged in the window, not in the database yet.
2. Close the window instead of saving it: `DELETE /v2/window?id={windowId}`. Result: `Status: 3` (Blocked) with a `windowopened` event.
3. `GET /v2/window?id={popupId}` → `Definition.Name: "w_message"`, `Definition.Title: "Epicor Prophet 21 - Startup"`, and `Definition.Datawindows` / `Definition.TabPageList` both empty.
4. `GET /v2/tools?windowId={popupId}` → button set: `cb_1` (&Yes), `cb_2` (&No), `cb_3` (Cancel), plus the standard `cb_print`/`cb_userinput`/`cb_copy` chrome.
5. `POST /v2/tools` with `ToolName: "cb_1"` saves the note, then closes — a fresh window load shows it on file. `ToolName: "cb_2"` closes without saving — the fresh reload shows no such note.

> **Both of these responses nest the fields you want one level down, and neither key is named what you would guess.** The `GET /window` payload is `{"Definition": {…}, "Data": []}` — `Name`, `Title`, `Datawindows` and `TabPageList` are all inside `Definition`, so a client reading top-level `Title` gets `null` and concludes the popup is anonymous. The `GET /tools` array identifies each button as **`ToolName`**, not `Name` — read `Name` and every button comes back `null`, which looks exactly like "this window exposes no usable tools" and is the likeliest way to re-derive the old, wrong conclusion below.

With `ResponseWindowHandlingEnabled: false` this sequence never reaches the `w_message` at all: step 1's `cb_add` fails first, with **HTTP 400** naming the window it refused to open —

```json
{"ErrorMessage": "Unexpected response window: Notepad Entry Window. Window class: w_notepad_response_lite"}
```

Under `false`, a response window that is *not* a plain message box is a hard error carrying its class name rather than a silent auto-answer — noisy, but far easier to diagnose than the message-box case. A `w_message` reached by some other route is auto-answered with its default, and the answer P21 gave itself is echoed in `Messages` as `"<question text> [Response: Yes]"` — observed on the Item window's GL-account sync prompt, fired by changing a location's `product_group_id`.

> **Credit:** [@yeshayak](https://github.com/yeshayak) found that `w_message` is drivable and wrote this example; re-verified here on 26.1.5950.0, which is where the `false`-mode behaviour above and the two nesting traps were added.

### `SessionType: Auto` answers some prompts itself

`ResponseWindowHandlingEnabled: true` is not enough on its own to see every dialog. In a session created with **`SessionType: Auto`**, P21 answers the Item window's GL-account prompt with its default (Yes) and the change returns `Status: 1`, with no message saying a question was asked. Verified on a test tenant, 26.1.6004.0 (November 2026), by changing a location's `product_group_id` (`TABPAGE_18.inv_loc_detail`) to a group whose accounts differ, and reading the location's accounts in the window (`TABPAGE_24.inv_loc_accounts`). Nothing was saved:

| Session body | The change returns | The location's accounts |
|---|---|---|
| `ResponseWindowHandlingEnabled: true`, no `SessionType` | `Status: 3`, `w_message` | Kept after `cb_2` (No); rewritten after `cb_1` (Yes) |
| `true`, `SessionType: User` | `Status: 3`, `w_message` | Kept after No |
| `true`, `SessionType: AutoInteractive` | `Status: 3`, `w_message` | Kept after No |
| **`true`, `SessionType: Auto`** | **`Status: 1`**, no message | **Rewritten to the new group's accounts** |
| `false`, `SessionType: Auto` | `Status: 1`, no message | Rewritten |

Saved, that answer overwrites the location's GL accounts: an integration found it that way, when an `Auto` session's product-group change replaced two locations' accounts on a test tenant.

It is not every dialog. Closing a window with an unsaved change still raised the *save changes?* `w_message` (`Status: 3`) in an `Auto` session, as it does in the others. Which other prompts an `Auto` session answers for you is not known, so:

- **Leave `SessionType` out, or send `User`, in any session that must see its dialogs.** Keep `Auto` for sessions that never meet a prompt whose default you would not accept.
- **Read back the records a change can touch**, as for any [write](#verifying-writes-dont-trust-save-status-alone): a `Status: 1` from an `Auto` session does not mean no question was asked.

The program changes the product group in each kind of session, answers No wherever the prompt reaches it, and closes without saving:

<!-- tabs -->

```python
"""Show which session types stop on the Item window's GL-account prompt. Saves nothing."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server: use a test tenant
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
ITEM_ID = "WIDGET-001"                    # an item stocked at exactly one location
NEW_PRODUCT_GROUP = "PG02"                # a group whose GL accounts differ from the item's
# ---------------------------------------------------------------------------

SESSIONS = {
    "no SessionType": {"ResponseWindowHandlingEnabled": True},
    "SessionType User": {"ResponseWindowHandlingEnabled": True, "SessionType": "User"},
    "SessionType Auto": {"ResponseWindowHandlingEnabled": True, "SessionType": "Auto"},
}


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


def popup_id(result: dict) -> str | None:
    """The windowopened event of a Status 3 (Blocked) answer carries the dialog's ID."""
    for event in result.get("Events") or []:
        if event.get("Name") == "windowopened":
            for kv in event.get("Data") or []:
                if str(kv.get("Key", "")).lower() == "windowid":
                    return kv.get("Value")
    return None


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    ui = client.get(f"{BASE_URL}/api/ui/router/v1/?urlType=external").json()["Url"].rstrip("/")
    api = f"{ui}/api/ui/interactive"

    def call(method: str, path: str, body: object = None) -> dict:
        r = client.request(method, f"{api}{path}", json=body)
        r.raise_for_status()
        return r.json()

    def accounts(wid: str) -> list[str]:
        """The location's GL accounts as the window holds them (not the database)."""
        call("PUT", "/v2/tab", {"WindowId": wid, "PageName": "TABPAGE_24"})
        for dw in call("GET", f"/v2/data?id={wid}"):
            if dw["Name"] == "inv_loc_accounts":
                row, cols = dw["Data"][0], dw["Columns"]
                return [row[cols.index(c)] for c in ("gl_account_no", "revenue_account_no", "cos_account_no")]
        raise RuntimeError("inv_loc_accounts not found")

    for label, session_body in SESSIONS.items():
        call("POST", "/sessions", session_body)
        wid = None
        try:
            opened = call("POST", "/v2/window", {"ServiceName": "Item"})
            wid = opened.get("WindowId") or opened.get("Id")
            call("PUT", "/v2/change", {"WindowId": wid, "List": [
                {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "item_id", "Value": ITEM_ID}]})
            call("PUT", "/v2/tab", {"WindowId": wid, "PageName": "TABPAGE_17"})
            call("PUT", "/v2/row", {"WindowId": wid, "DatawindowName": "invloclist", "Row": 1})
            before = accounts(wid)
            call("PUT", "/v2/tab", {"WindowId": wid, "PageName": "TABPAGE_18"})
            result = call("PUT", "/v2/change", {"WindowId": wid, "List": [
                {"TabName": "TABPAGE_18", "DatawindowName": "inv_loc_detail",
                 "FieldName": "product_group_id", "Value": NEW_PRODUCT_GROUP}]})
            dialog = popup_id(result) if result.get("Status") == 3 else None
            if dialog:
                # The prompt is waiting: this program answers No (cb_2) to keep the accounts.
                call("POST", "/v2/tools", {"WindowId": dialog, "ToolName": "cb_2", "ToolText": "&No"})
            after = accounts(wid)
            outcome = "stopped on the prompt; answered No" if dialog else "no prompt reached the caller"
            changed = "accounts REWRITTEN" if after != before else "accounts kept"
            print(f"{label:17} Status {result.get('Status')}: {outcome}; {changed} {before} -> {after}")
        finally:
            if wid:
                closed = call("DELETE", f"/v2/window?id={wid}")
                close_dialog = popup_id(closed) if closed.get("Status") == 3 else None
                if close_dialog:   # "Save changes?" — No discards everything
                    call("POST", "/v2/tools", {"WindowId": close_dialog, "ToolName": "cb_2", "ToolText": "&No"})
            client.delete(f"{api}/sessions")
```

```csharp
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

// Show which session types stop on the Item window's GL-account prompt. Saves nothing.
// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server: use a test tenant
const string Username = "api_user";
const string Password = "api_pass";
const string ItemId = "WIDGET-001";                  // an item stocked at exactly one location
const string NewProductGroup = "PG02";               // a group whose GL accounts differ from the item's
// ---------------------------------------------------------------------------

var sessions = new Dictionary<string, object>
{
    ["no SessionType"] = new { ResponseWindowHandlingEnabled = true },
    ["SessionType User"] = new { ResponseWindowHandlingEnabled = true, SessionType = "User" },
    ["SessionType Auto"] = new { ResponseWindowHandlingEnabled = true, SessionType = "Auto" },
};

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
var router = JsonNode.Parse(await client.GetStringAsync($"{BaseUrl}/api/ui/router/v1/?urlType=external"))!;
var api = $"{router["Url"]!.GetValue<string>().TrimEnd('/')}/api/ui/interactive";

foreach (var (label, sessionBody) in sessions)
{
    await Call(HttpMethod.Post, "/sessions", sessionBody);
    string? wid = null;
    try
    {
        var opened = await Call(HttpMethod.Post, "/v2/window", new { ServiceName = "Item" });
        wid = (opened["WindowId"] ?? opened["Id"])!.GetValue<string>();
        await Call(HttpMethod.Put, "/v2/change", new { WindowId = wid, List = new[] {
            new { TabName = "TABPAGE_1", DatawindowName = "tp_1_dw_1", FieldName = "item_id", Value = ItemId } } });
        await Call(HttpMethod.Put, "/v2/tab", new { WindowId = wid, PageName = "TABPAGE_17" });
        await Call(HttpMethod.Put, "/v2/row", new { WindowId = wid, DatawindowName = "invloclist", Row = 1 });
        var before = await Accounts(wid);
        await Call(HttpMethod.Put, "/v2/tab", new { WindowId = wid, PageName = "TABPAGE_18" });
        var result = await Call(HttpMethod.Put, "/v2/change", new { WindowId = wid, List = new[] {
            new { TabName = "TABPAGE_18", DatawindowName = "inv_loc_detail", FieldName = "product_group_id", Value = NewProductGroup } } });
        var status = result["Status"]?.GetValue<int>();
        var dialog = status == 3 ? PopupId(result) : null;
        if (dialog is not null)
        {
            // The prompt is waiting: this program answers No (cb_2) to keep the accounts.
            await Call(HttpMethod.Post, "/v2/tools", new { WindowId = dialog, ToolName = "cb_2", ToolText = "&No" });
        }
        var after = await Accounts(wid);
        var outcome = dialog is not null ? "stopped on the prompt; answered No" : "no prompt reached the caller";
        var changed = after != before ? "accounts REWRITTEN" : "accounts kept";
        Console.WriteLine($"{label,-17} Status {status}: {outcome}; {changed} {before} -> {after}");
    }
    finally
    {
        if (wid is not null)
        {
            var closed = await Call(HttpMethod.Delete, $"/v2/window?id={wid}");
            var closeDialog = closed["Status"]?.GetValue<int>() == 3 ? PopupId(closed) : null;
            if (closeDialog is not null)   // "Save changes?" — No discards everything
            {
                await Call(HttpMethod.Post, "/v2/tools", new { WindowId = closeDialog, ToolName = "cb_2", ToolText = "&No" });
            }
        }
        await client.DeleteAsync($"{api}/sessions");
    }
}

async Task<JsonNode> Call(HttpMethod method, string path, object? body = null)
{
    using var request = new HttpRequestMessage(method, $"{api}{path}");
    if (body is not null)
    {
        request.Content = JsonContent.Create(body, body.GetType());
    }
    using var r = await client.SendAsync(request);
    r.EnsureSuccessStatusCode();
    return JsonNode.Parse(await r.Content.ReadAsStringAsync())!;
}

// The location's GL accounts as the window holds them (not the database).
async Task<string> Accounts(string wid)
{
    await Call(HttpMethod.Put, "/v2/tab", new { WindowId = wid, PageName = "TABPAGE_24" });
    foreach (var dw in (await Call(HttpMethod.Get, $"/v2/data?id={wid}")).AsArray())
    {
        if (dw!["Name"]!.GetValue<string>() == "inv_loc_accounts")
        {
            var cols = dw["Columns"]!.AsArray().Select(c => c!.GetValue<string>()).ToList();
            var row = dw["Data"]![0]!.AsArray();
            return string.Join("/", new[] { "gl_account_no", "revenue_account_no", "cos_account_no" }
                .Select(c => row[cols.IndexOf(c)]!.GetValue<string>()));
        }
    }
    throw new InvalidOperationException("inv_loc_accounts not found");
}

// The windowopened event of a Status 3 (Blocked) answer carries the dialog's ID.
static string? PopupId(JsonNode result) =>
    result["Events"]?.AsArray()
        .Where(e => e?["Name"]?.GetValue<string>() == "windowopened")
        .SelectMany(e => e!["Data"]!.AsArray())
        .FirstOrDefault(kv => kv?["Key"]?.GetValue<string>().Equals("windowid", StringComparison.OrdinalIgnoreCase) == true)?["Value"]?.GetValue<string>();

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

Both programs ran on a test tenant on 26.1.6004.0 against an item stocked at one location: the sessions without `SessionType` and with `User` stopped on the prompt and kept the accounts; the `Auto` session reported `Status: 1` with the accounts already rewritten. The location's row in the database was unchanged afterwards.

> **Credit:** *@mrwuss* — lead from an integration that lost two locations' accounts this way, re-verified on a test tenant, November 2026 ([#297](https://github.com/mrwuss/p21-api-documentation/issues/297)).

---

## Changing Tabs

Before changing fields on a different tab, select the tab first:

**v2 Format (Recommended):**

```json
PUT /api/ui/interactive/v2/tab
{
    "WindowId": "w_sales_price_page",
    "PageName": "VALUES"
}
```

> **Note:** In v2, use `PageName` directly. In v1, use `PagePath: { PageName: "..." }`.

**v1 Format (Legacy):**

```json
PUT /api/ui/interactive/v1/tab
{
    "WindowId": "w_sales_price_page",
    "PagePath": {
        "PageName": "VALUES"
    }
}
```

---

## Running Tools (Buttons)

Tools include all buttons and right-click (RMB) options available at any point in a session. They exist at three levels:

1. **Window level** — Ribbon buttons, window-level buttons
2. **Datawindow level** — Grid/form buttons, RMB options on a datawindow
3. **Field level** — Field-specific RMB options

### Get Available Tools

Query tools at different levels by specifying optional parameters:

```http
GET /api/ui/interactive/v2/tools?windowId=w_sales_price_page
GET /api/ui/interactive/v2/tools?windowId=w_sales_price_page&dwName=form
GET /api/ui/interactive/v2/tools?windowId=w_sales_price_page&dwName=form&fieldName=description&row=0
```

| Parameter | Required | Description |
|-----------|----------|-------------|
| `windowId` | Yes | Window ID |
| `dwName` | No | Datawindow name — returns datawindow-level tools |
| `fieldName` | No | Field name — returns field-level tools |
| `row` | No | Row number — for grid-specific tools |

### Run a Tool

```json
POST /api/ui/interactive/v2/tools
{
    "WindowId": "w_sales_price_page",
    "ToolName": "cb_save",
    "ToolText": "Save"
}
```

> **The key must be `ToolName`.** Posting the button under `Name` — the spelling most other P21 payloads use — is accepted and does **nothing**: P21 returns `Status: 2` (Failure) with no message, so the tool never runs and a popup you were trying to dismiss stays open. Verified live on 26.1. `GET /v2/tools` returns the buttons under `ToolName` too; carry that key straight through to the POST rather than re-mapping it.

For datawindow or field-level tools, include the optional fields:

```json
{
    "WindowId": "w_sales_price_page",
    "ToolName": "tool_name",
    "ToolText": "Tool Label",
    "DatawindowName": "form",
    "FieldName": "description",
    "Row": 0
}
```

---

## Python and C# Examples

### Basic Client Class

The minimum viable Interactive client: authenticate, resolve the UI server, open a session with the [session parameters](#session-parameters-userparameters), read it back from `GET /sessions`, and always delete it. Complete program — it is also the quickest way to print your middleware build, since P21 exposes no version endpoint.

<!-- tabs -->

#### Python

```python
"""Open an Interactive session, print the middleware build, and clean it up."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SESSION_TYPE = "Auto"                     # User | Auto | AutoInteractive
SESSION_TIMEOUT = 120                     # inactivity seconds before cleanup
CLIENT_APP = "PricePageSync"              # shows up in server-side logging
WORKSTATION_ID = "INTEGRATION-01"         # your identifier for this machine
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

    try:
        r = client.post(
            f"{ui_server}/api/ui/interactive/sessions",
            headers=headers,
            json={
                "SessionType": SESSION_TYPE,
                "SessionTimeout": SESSION_TIMEOUT,
                "ResponseWindowHandlingEnabled": False,
                "ClientPlatformApp": CLIENT_APP,
                "WorkstationID": WORKSTATION_ID,
            },
        )
        r.raise_for_status()
        session = r.json()

        # 25.2 returns SessionId; 2026.1 renamed it Id — read either.
        print("session:", session.get("Id") or session.get("SessionId"))

        # There is no version endpoint: the build rides the create response.
        for prop in session.get("Properties", []):
            build = (prop.get("Properties") or {}).get("fullversion")
            if build:
                print("middleware build:", build)

        # Read-back: list the sessions the server thinks are open.
        r = client.get(f"{ui_server}/api/ui/interactive/sessions", headers=headers)
        r.raise_for_status()
        print("open sessions:", r.text[:400])
    finally:
        # A session left behind 409s ("Session already exists") on the next
        # create — including the ghost left by a failed create. DELETE clears
        # it instantly; don't wait out SessionCleanupExpiration.
        client.delete(f"{ui_server}/api/ui/interactive/sessions", headers=headers)
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string SessionType = "Auto";                     // User | Auto | AutoInteractive
const int SessionTimeout = 120;                        // inactivity seconds before cleanup
const string ClientApp = "PricePageSync";              // shows up in server-side logging
const string WorkstationId = "INTEGRATION-01";         // your identifier for this machine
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

try
{
    var createResponse = await client.PostAsync(
        $"{uiServer}/api/ui/interactive/sessions",
        Json(new
        {
            SessionType,
            SessionTimeout,
            ResponseWindowHandlingEnabled = false,
            ClientPlatformApp = ClientApp,
            WorkstationID = WorkstationId,
        }));
    createResponse.EnsureSuccessStatusCode();

    using (var session = JsonDocument.Parse(await createResponse.Content.ReadAsStringAsync()))
    {
        // 25.2 returns SessionId; 2026.1 renamed it Id — read either.
        var root = session.RootElement;
        Console.WriteLine($"session: {Field(root, "Id") ?? Field(root, "SessionId")}");

        // There is no version endpoint: the build rides the create response.
        if (root.TryGetProperty("Properties", out var properties))
            foreach (var property in properties.EnumerateArray())
                if (property.TryGetProperty("Properties", out var inner) &&
                    inner.TryGetProperty("fullversion", out var build))
                    Console.WriteLine($"middleware build: {build}");
    }

    // Read-back: list the sessions the server thinks are open.
    var listResponse = await client.GetAsync($"{uiServer}/api/ui/interactive/sessions");
    listResponse.EnsureSuccessStatusCode();
    var body = await listResponse.Content.ReadAsStringAsync();
    Console.WriteLine($"open sessions: {body[..Math.Min(400, body.Length)]}");
}
finally
{
    // A session left behind 409s ("Session already exists") on the next create —
    // including the ghost left by a failed create. DELETE clears it instantly;
    // don't wait out SessionCleanupExpiration.
    await client.DeleteAsync($"{uiServer}/api/ui/interactive/sessions");
}

// --- helpers ---------------------------------------------------------------

static StringContent Json(object body) =>
    new(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");

static string? Field(JsonElement element, string name) =>
    element.TryGetProperty(name, out var value) ? value.ToString() : null;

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

### Context Manager / Disposable Usage (Sync)

Structural sketch, not a runnable program — it shows only the lifecycle hooks wrapped around the methods above, and `open_window` / `change_data` / `save` are your own thin wrappers over the REST calls.

> Full runnable version: [Basic Client Class](#basic-client-class)

<!-- tabs -->

#### Python

```python
class InteractiveClient:
    # ... methods above ...

    def __enter__(self):
        self.authenticate()
        self.get_ui_server()
        self.start_session()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self.end_session()
        except Exception:
            pass
        return False

# Usage
with InteractiveClient(base_url, username, password) as client:
    window = client.open_window("SalesPricePage")
    window.change_data("description", "New Value")
    window.save()
    window.close()
```

#### C#

```csharp
public class InteractiveClient : IDisposable
{
    // ... fields and methods above ...

    public InteractiveClient Connect()
    {
        AuthenticateAsync().GetAwaiter().GetResult();
        GetUiServerAsync().GetAwaiter().GetResult();
        StartSessionAsync().GetAwaiter().GetResult();
        return this;
    }

    public void Dispose()
    {
        try { EndSessionAsync().GetAwaiter().GetResult(); }
        catch (Exception) { /* ignored */ }
        _http.Dispose();
    }
}

// Usage
using var client = new InteractiveClient(baseUrl, username, password).Connect();
var window = client.OpenWindow("SalesPricePage");
window.ChangeData("description", "New Value");
window.Save();
window.Close();
```

<!-- /tabs -->

### Async Context Manager / IAsyncDisposable (Recommended)

For production code, use async patterns with proper cleanup. Structural sketch — the elided bodies (`# ... get ui_server_url and start session ...`) are the calls shown in full below.

> Full runnable version: [Basic Client Class](#basic-client-class)

<!-- tabs -->

#### Python

```python
import httpx
import logging

logger = logging.getLogger(__name__)

class P21Client:
    def __init__(
        self, base_url: str, username: str,
        password: str, verify_ssl: bool = True,
    ):
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.token: dict | None = None
        self.ui_server_url: str | None = None
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                verify=self.verify_ssl,
                timeout=60.0,
                follow_redirects=True
            )
        return self._client

    async def authenticate(self) -> dict:
        url = f"{self.base_url}/api/security/token/v2"
        client = self._get_client()
        response = await client.post(
            url, json={"username": self.username, "password": self.password}
        )
        response.raise_for_status()
        self.token = response.json()
        return self.token

    async def start_session(self) -> None:
        if not self.token:
            await self.authenticate()
        # ... get ui_server_url and start session ...

    async def end_session(self) -> None:
        # ... end session ...
        pass

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self):
        """Async context manager entry - authenticate and start session."""
        await self.authenticate()
        await self.start_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit - end session and close client."""
        try:
            await self.end_session()
        except Exception as e:
            logger.debug(f"Session cleanup error (ignored): {e}")
        await self.close()
        return False

# Usage
async with P21Client(base_url, username, password) as client:
    window = await client.open_window(service_name="SalesPricePage")
    await window.change_data("FORM", "description", "New Value", datawindow_name="form")
    await window.save_data()
    await window.close()
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

public class P21Client : IAsyncDisposable
{
    private readonly string _baseUrl;
    private readonly string _username;
    private readonly string _password;
    private HttpClient? _http;
    private string? _token;
    private string? _uiServerUrl;

    public P21Client(string baseUrl, string username, string password,
                     bool verifySsl = true)
    {
        _baseUrl = baseUrl.TrimEnd('/');
        _username = username;
        _password = password;
        var handler = new HttpClientHandler();
        if (!verifySsl)
            handler.ServerCertificateCustomValidationCallback = (_, _, _, _) => true;

        _http = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(60) };
    }

    public async Task<JsonElement> AuthenticateAsync()
    {
        var body = JsonSerializer.Serialize(new { username = _username, password = _password });
        var content = new StringContent(body.ToString(), System.Text.Encoding.UTF8, "application/json");
        var response = await _http!.PostAsync($"{_baseUrl}/api/security/token/v2", content);
        response.EnsureSuccessStatusCode();

        using var parsed = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        _token = parsed["AccessToken"]!.ToString();
        _http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", _token);
        return parsed;
    }

    public async Task StartSessionAsync()
    {
        if (_token == null)
            await AuthenticateAsync();
        // ... get uiServerUrl and start session ...
    }

    public async Task EndSessionAsync()
    {
        // ... end session ...
    }

    public async ValueTask DisposeAsync()
    {
        try
        {
            await EndSessionAsync();
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Session cleanup error (ignored): {ex.Message}");
        }

        _http?.Dispose();
        _http = null;
    }
}

// Usage
await using var client = new P21Client(baseUrl, username, password);
await client.AuthenticateAsync();
await client.StartSessionAsync();
var window = await client.OpenWindowAsync(serviceName: "SalesPricePage");
await window.ChangeDataAsync("FORM", "description", "New Value", datawindowName: "form");
await window.SaveDataAsync();
await window.CloseAsync();
```

<!-- /tabs -->

**Key points for async usage:**

1. Use `httpx.AsyncClient` (Python) or `HttpClient` with `async`/`await` (C#)
2. Implement `__aenter__`/`__aexit__` (Python) or `IAsyncDisposable` (C#)
3. Always close the HTTP client on disposal
4. Ignore cleanup errors - session may have timed out
5. Use `async with` (Python) or `await using` (C#) for guaranteed cleanup

---

## Working Example Scripts

See the `examples/python/interactive/` directory:

| Script | Description |
|--------|-------------|
| `01_open_session.py` | Session lifecycle |
| `02_open_window.py` | Open and close windows |
| `03_change_data.py` | Change field values |
| `04_save_and_close.py` | Complete save workflow |
| `05_response_windows.py` | Handle response dialogs |
| `06_complex_workflow.py` | Multi-step example |
| `07_po_link_partial_move.py` | Move part of a PO link off a production order component across two windows ([section](#moving-part-of-a-link-off-a-component)) |

---

## Common Windows

| Window Title | Service Name | Purpose |
|--------------|--------------|---------|
| Customer Maintenance | Customer | Customer records |
| Order Entry | Order | Sales orders |
| Invoice Entry | Invoice | Invoices |
| Supplier Maintenance | Supplier | Supplier records |
| Sales Price Page Entry | SalesPricePage | Price pages ([dropdown codes](08-SalesPricePage-Codes.md)) |
| Sales Price Book Entry | SalesPriceBook | Price book maintenance |
| Purchase Order Entry | PurchaseOrder | Purchase orders |
| Inventory Maintenance | InventoryMaster | Inventory items |

### Production & Labor Windows

| Window Title | Service Name | Purpose |
|--------------|--------------|---------|
| Production Order Entry | ProductionOrder | Full production order management |
| Time Entry | TimeEntry | Record labor hours against production orders |
| Time Entry (Service Order) | TimeEntrySO | Record labor hours against service orders |
| Labor Maintenance | Labor | Labor code definitions and rates |
| Labor Process Maintenance | LaborProcess | Labor process templates |
| Job Maintenance | Job | Job CRUD |
| Job Control Maintenance | JobControl | Job sites and contacts |
| Operation Maintenance | Operation | Operation definitions |
| Predefined Routing | PredefinedRouting | Routing templates |
| Assembly Maintenance | Assembly | Assembly definitions |
| Manufacturing Class | ManufacturingClass | Manufacturing classification |
| Shift Maintenance | Shift | Shift definitions |
| Production Order Processing | ProductionOrderProcessing | Process/complete production orders |

> **Pick confirmation MUST be windowed.** A Transaction-API-only confirm produces a shell — the status flips and `qty_confirmed` is set, but `qty_applied` stays 0 and no stock moves. See [Confirming the Pick](12-Production-Labor-API.md#confirming-the-pick-use-the-interactive-api).

See [Production & Labor API](12-Production-Labor-API.md) for detailed field definitions.

---

## Example: Linking Price Page to Price Book

This example shows how to use the SalesPriceBook window to link a price page to a price book. This is a common operation after creating a new price page.

Complete program — session, window, retrieve, tab switch, add row, change, save, read-back, cleanup. It is the reference for every "change a field / add a grid row / save" sequence in this guide.

<!-- tabs -->

#### Python

```python
"""Link a price page to a price book through the SalesPriceBook window."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
PRICE_BOOK_ID = "ACME_BOOK_A"             # the book to load on the FORM tab
PRICE_PAGE_UID = "100198"                 # the page to link — sent as a string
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

    def check(response: httpx.Response, step: str) -> dict:
        """Raise unless the call returned Status 1 (Success)."""
        response.raise_for_status()
        result = response.json()
        status = result.get("Status")
        messages = [m.get("Text") for m in result.get("Messages", [])]
        if status not in (1, "Success"):
            raise RuntimeError(f"{step}: Status={status} {messages}")
        if messages:
            print(f"{step}: {messages}")
        return result

    r = client.post(
        f"{ui_server}/api/ui/interactive/sessions",
        headers=headers,
        json={"ResponseWindowHandlingEnabled": False},
    )
    r.raise_for_status()
    session = r.json()
    print("session:", session.get("Id") or session.get("SessionId"))

    window_id = None
    try:
        # Open by ServiceName — the by-Name and by-Title paths are unreliable.
        r = client.post(
            f"{ui_server}/api/ui/interactive/v2/window",
            headers=headers,
            json={"ServiceName": "SalesPriceBook"},
        )
        r.raise_for_status()
        opened = r.json()
        window_id = opened.get("WindowId") or opened.get("Id")

        # Step 1: retrieve the book by ID on the FORM tab. DatawindowName is
        # required from 25.2 on — the 3-parameter form stopped working.
        check(
            client.put(
                f"{ui_server}/api/ui/interactive/v2/change",
                headers=headers,
                json={
                    "WindowId": window_id,
                    "List": [
                        {
                            "TabName": "FORM",
                            "DatawindowName": "form",
                            "FieldName": "price_book_id",
                            "Value": PRICE_BOOK_ID,
                        }
                    ],
                },
            ),
            "retrieve book",
        )

        # Step 2: switch to the LIST tab (v2 binds PageName, not TabName)
        check(
            client.put(
                f"{ui_server}/api/ui/interactive/v2/tab",
                headers=headers,
                json={"WindowId": window_id, "PageName": "LIST"},
            ),
            "select LIST tab",
        )

        # Step 3: add a new row to the list_detail datawindow
        check(
            client.post(
                f"{ui_server}/api/ui/interactive/v2/row",
                headers=headers,
                json={"WindowId": window_id, "DatawindowName": "list_detail"},
            ),
            "add row",
        )

        # Step 4: set price_page_uid on the new row
        check(
            client.put(
                f"{ui_server}/api/ui/interactive/v2/change",
                headers=headers,
                json={
                    "WindowId": window_id,
                    "List": [
                        {
                            "TabName": "LIST",
                            "DatawindowName": "list_detail",
                            "FieldName": "price_page_uid",
                            "Value": PRICE_PAGE_UID,
                        }
                    ],
                },
            ),
            "set price_page_uid",
        )

        # Step 5: save — the v2 body is the bare window-id GUID as a JSON
        # string, NOT wrapped in an object (a wrapped body 422s).
        check(
            client.put(
                f"{ui_server}/api/ui/interactive/v2/data",
                headers=headers,
                json=window_id,
            ),
            "save",
        )

        # Step 6: read back. /v2/data returns only a varying subset of the
        # window's datawindows, so the LIST tab must be active — and absence
        # still proves nothing. For records that matter, verify out of band
        # too (see "Verifying Writes").
        r = client.get(
            f"{ui_server}/api/ui/interactive/v2/data",
            headers=headers,
            params={"id": window_id},
        )
        r.raise_for_status()
        for dw in r.json():
            if dw.get("Name") == "list_detail":
                print("columns:", dw.get("Columns"))
                for row in dw.get("Data", []):
                    print("row:", row)
    finally:
        if window_id:
            client.delete(
                f"{ui_server}/api/ui/interactive/v2/window",
                headers=headers,
                params={"id": window_id},
            )
        client.delete(f"{ui_server}/api/ui/interactive/sessions", headers=headers)
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string PriceBookId = "ACME_BOOK_A";              // the book to load on the FORM tab
const string PricePageUid = "100198";                  // the page to link — sent as a string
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

var sessionResponse = await client.PostAsync(
    $"{uiServer}/api/ui/interactive/sessions",
    Json(new { ResponseWindowHandlingEnabled = false }));
sessionResponse.EnsureSuccessStatusCode();
using (var session = JsonDocument.Parse(await sessionResponse.Content.ReadAsStringAsync()))
    Console.WriteLine($"session: {Field(session.RootElement, "Id") ?? Field(session.RootElement, "SessionId")}");

string? windowId = null;
try
{
    // Open by ServiceName — the by-Name and by-Title paths are unreliable.
    var openResponse = await client.PostAsync(
        $"{uiServer}/api/ui/interactive/v2/window",
        Json(new { ServiceName = "SalesPriceBook" }));
    openResponse.EnsureSuccessStatusCode();
    using (var opened = JsonDocument.Parse(await openResponse.Content.ReadAsStringAsync()))
        windowId = Field(opened.RootElement, "WindowId") ?? Field(opened.RootElement, "Id");

    // Step 1: retrieve the book by ID on the FORM tab. DatawindowName is
    // required from 25.2 on — the 3-parameter form stopped working.
    await Check(await client.PutAsync(
        $"{uiServer}/api/ui/interactive/v2/change",
        Json(new
        {
            WindowId = windowId,
            List = new[]
            {
                new
                {
                    TabName = "FORM",
                    DatawindowName = "form",
                    FieldName = "price_book_id",
                    Value = PriceBookId,
                },
            },
        })), "retrieve book");

    // Step 2: switch to the LIST tab (v2 binds PageName, not TabName)
    await Check(await client.PutAsync(
        $"{uiServer}/api/ui/interactive/v2/tab",
        Json(new { WindowId = windowId, PageName = "LIST" })), "select LIST tab");

    // Step 3: add a new row to the list_detail datawindow
    await Check(await client.PostAsync(
        $"{uiServer}/api/ui/interactive/v2/row",
        Json(new { WindowId = windowId, DatawindowName = "list_detail" })), "add row");

    // Step 4: set price_page_uid on the new row
    await Check(await client.PutAsync(
        $"{uiServer}/api/ui/interactive/v2/change",
        Json(new
        {
            WindowId = windowId,
            List = new[]
            {
                new
                {
                    TabName = "LIST",
                    DatawindowName = "list_detail",
                    FieldName = "price_page_uid",
                    Value = PricePageUid,
                },
            },
        })), "set price_page_uid");

    // Step 5: save — the v2 body is the bare window-id GUID as a JSON string,
    // NOT wrapped in an object (a wrapped body 422s).
    await Check(await client.PutAsync(
        $"{uiServer}/api/ui/interactive/v2/data",
        new StringContent(JsonSerializer.Serialize(windowId), Encoding.UTF8, "application/json")),
        "save");

    // Step 6: read back. /v2/data returns only a varying subset of the window's
    // datawindows, so the LIST tab must be active — and absence still proves
    // nothing. For records that matter, verify out of band too.
    var dataResponse = await client.GetAsync(
        $"{uiServer}/api/ui/interactive/v2/data?id={windowId}");
    dataResponse.EnsureSuccessStatusCode();

    using var data = JsonDocument.Parse(await dataResponse.Content.ReadAsStringAsync());
    foreach (var dw in data.RootElement.EnumerateArray())
    {
        if (Field(dw, "Name") != "list_detail") continue;
        Console.WriteLine($"columns: {Field(dw, "Columns")}");
        if (dw.TryGetProperty("Data", out var rows))
            foreach (var row in rows.EnumerateArray())
                Console.WriteLine($"row: {row}");
    }
}
finally
{
    if (windowId is not null)
        await client.DeleteAsync($"{uiServer}/api/ui/interactive/v2/window?id={windowId}");

    await client.DeleteAsync($"{uiServer}/api/ui/interactive/sessions");
}

// --- helpers ---------------------------------------------------------------

// Raise unless the call returned Status 1 (Success).
static async Task<JsonDocument> Check(HttpResponseMessage response, string step)
{
    response.EnsureSuccessStatusCode();
    var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());

    var status = Field(result.RootElement, "Status");
    var messages = new List<string>();
    if (result.RootElement.TryGetProperty("Messages", out var items))
        messages = items.EnumerateArray().Select(m => Field(m, "Text") ?? "").ToList();

    if (status != "1" && status != "Success")
        throw new InvalidOperationException(
            $"{step}: Status={status} {string.Join("; ", messages)}");
    if (messages.Count > 0)
        Console.WriteLine($"{step}: {string.Join("; ", messages)}");

    return result;
}

static StringContent Json(object body) =>
    new(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");

static string? Field(JsonElement element, string name) =>
    element.TryGetProperty(name, out var value) ? value.ToString() : null;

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

**Key points:**

1. Open window by `ServiceName`, not title
2. Retrieve the book first - this loads it into the window
3. Switch to LIST tab before adding/modifying rows
4. Use `add_row('list_detail')` to add a new link row
5. Set `price_page_uid` as a string value
6. Always close the window in a `finally` block

### Price Book Naming and Lookup Strategies

In production P21 environments, price book names are often inconsistent. For example, the same conceptual book might be named differently across environments or suppliers:

- `ACME_BOOK_B`
- `ACME_BOOK_C`
- `ACME_BOOK_D`

**Strategy: Case-Insensitive OData Lookup**

Use `contains()` with case-insensitive matching to find books by partial name. Complete program — OData reads go straight to `BASE_URL`, so no UI-server lookup and no session:

<!-- tabs -->

#### Python

```python
"""Find a price book by trying several partial-name patterns over OData."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
SEARCH_TERMS = ["BOOK_B", "BOOK_C", "BOOK_D"]   # tried in order, first hit wins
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
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    book = None
    for term in SEARCH_TERMS:
        filter_expr = (
            f"contains(price_book_id,'{term}') "
            f"and row_status_flag eq 704"
        )
        r = client.get(
            f"{BASE_URL}/odataservice/odata/table/price_book",
            headers=headers,
            params={"$filter": filter_expr, "$select": "price_book_id,description"},
        )
        r.raise_for_status()
        results = r.json().get("value", [])
        print(f"{term}: {len(results)} match(es)")
        if results:
            book = results[0]
            break

    print("resolved book:", book)
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
// tried in order, first hit wins
string[] searchTerms = ["BOOK_B", "BOOK_C", "BOOK_D"];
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

JsonElement? book = null;
foreach (var term in searchTerms)
{
    var filterExpr = $"contains(price_book_id,'{term}') and row_status_flag eq 704";
    var url = $"{BaseUrl}/odataservice/odata/table/price_book"
            + $"?$filter={Uri.EscapeDataString(filterExpr)}"
            + $"&$select={Uri.EscapeDataString("price_book_id,description")}";

    var response = await client.GetAsync(url);
    response.EnsureSuccessStatusCode();

    using var payload = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    var results = payload.RootElement.GetProperty("value");
    Console.WriteLine($"{term}: {results.GetArrayLength()} match(es)");

    if (results.GetArrayLength() > 0)
    {
        book = results[0].Clone();   // Clone: the JsonDocument is disposed below
        break;
    }
}

Console.WriteLine($"resolved book: {book?.ToString() ?? "none"}");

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

// Some middleware answers the token endpoint in XML even when asked for JSON.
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

**Strategy: Library-to-Book Resolution**

Price books are organized into libraries. Use the `price_book_x_library` junction table to resolve which books belong to a library. Query shape only — `odata_client.query()` stands in for the OData GET shown in full above:

> Full runnable version: [Price Book Naming and Lookup Strategies](#price-book-naming-and-lookup-strategies)

<!-- tabs -->

#### Python

```python
async def get_books_for_library(
    odata_client: ODataClient,
    library_id: str,
) -> list[dict]:
    """Get all price books linked to a library."""
    links = await odata_client.query(
        "price_book_x_library",
        filter_expr=f"price_library_uid eq {library_id}",
        select="price_book_uid",
    )
    book_uids = [link["price_book_uid"] for link in links]

    books = []
    for uid in book_uids:
        result = await odata_client.query(
            "price_book",
            filter_expr=f"price_book_uid eq {uid} and row_status_flag eq 704",
            select="price_book_id,price_book_uid,description",
        )
        if result:
            books.append(result[0])
    return books
```

#### C#

```csharp
public async Task<List<JsonElement>> GetBooksForLibraryAsync(
    ODataClient odataClient,
    string libraryId)
{
    var links = await odataClient.QueryAsync(
        "price_book_x_library",
        filterExpr: $"price_library_uid eq {libraryId}",
        select: "price_book_uid");

    var bookUids = links.Select(l => l["price_book_uid"]!.ToString()).ToList();
    var books = new List<JsonElement>();

    foreach (var uid in bookUids)
    {
        var result = await odataClient.QueryAsync(
            "price_book",
            filterExpr: $"price_book_uid eq {uid} and row_status_flag eq 704",
            select: "price_book_id,price_book_uid,description");

        if (result.Count > 0)
            books.Add(result[0]);
    }
    return books;
}
```

<!-- /tabs -->

**Strategy: Cache Library-to-Book Mapping**

For bulk operations that link many pages to books, cache the library-to-book mapping to avoid N+1 queries. Caching wrapper only — it makes no calls of its own:

> Full runnable version: [Price Book Naming and Lookup Strategies](#price-book-naming-and-lookup-strategies)

<!-- tabs -->

#### Python

```python
class BookLookupCache:
    """Cache library-to-book mappings for bulk operations."""

    def __init__(self, odata_client: ODataClient):
        self.odata = odata_client
        self._cache: dict[str, list[dict]] = {}

    async def get_books(self, library_id: str) -> list[dict]:
        if library_id not in self._cache:
            self._cache[library_id] = await get_books_for_library(
                self.odata, library_id
            )
        return self._cache[library_id]
```

#### C#

```csharp
public class BookLookupCache
{
    /// <summary>Cache library-to-book mappings for bulk operations.</summary>
    private readonly ODataClient _odata;
    private readonly Dictionary<string, List<JsonElement>> _cache = new();

    public BookLookupCache(ODataClient odataClient)
    {
        _odata = odataClient;
    }

    public async Task<List<JsonElement>> GetBooksAsync(string libraryId)
    {
        if (!_cache.TryGetValue(libraryId, out var books))
        {
            books = await GetBooksForLibraryAsync(_odata, libraryId);
            _cache[libraryId] = books;
        }
        return books;
    }
}
```

<!-- /tabs -->

---

## PurchaseOrder: Acknowledging a Line in the Window

The same writes as the [Transaction API recipe](03-Transaction-API.md#purchaseorder-service-acknowledging-a-line-and-its-ship-date) work through the Interactive `PurchaseOrder` window, one field per `v2/change`. Verified on a test tenant, 26.1.6004.0 (November 2026), on an open PO whose first line was cancelled and deleted:

1. Load the PO: `PUT v2/change` with `po_no` on `TABPAGE_1` (`tp_1_dw_1`).
2. `PUT v2/tab` to `TABPAGE_17`, then `PUT v2/row` with `DatawindowName` `tp_17_dw_17` and the line's **row number**.
3. `PUT v2/tab` to `TABPAGE_18`, then one `PUT v2/change` each, with `TabName` `TABPAGE_18` and **no `DatawindowName`**: `c_shipped_flag` `Y`, `supplier_ship_date`, `acknowledged` `Y`, `acknowledged_date`.
4. `PUT v2/data` to save, and read the line back over OData.

What the window adds to the Transaction API picture:

- **The row number counts every line on the PO, cancelled and deleted ones included.** The grid held all three lines, so line 2 was row 2. The grid orders on `COALESCE(parent_po_line_no, line_no), line_no`, so quantity-break lines sit under their parent line: count rows in that order, or read `line_no` from the grid before selecting a row.
- **`supplier_ship_date` before the gate** answers HTTP 400 `{"ErrorMessage": "Column is disabled: supplier_ship_date"}`. After `c_shipped_flag` `Y`, the window showed today's date in the ship date and a new `date_due` before any save.
- **`DatawindowName` was not needed** for these `TABPAGE_18` changes. The [25.2 requirement](14-Breaking-Changes.md#p21-252) did not apply to them on this build; send it anyway if you support older builds.
- **Clearing the gate** (`c_shipped_flag` `N`) cleared the ship date and recomputed `date_due`; `acknowledged` `N` and an empty `acknowledged_date` cleared the acknowledgement; `date_due` accepts a direct change. Saved and read back.
- **A fully received line** answered `Column is disabled` for `acknowledged`, `acknowledged_date` and `date_due`; `c_shipped_flag` and `supplier_ship_date` were still accepted. Not saved.

The `acknowledged` and `c_shipped_flag` changes can also fire site rules and notifications ([07 § the email dialog](07-Session-Pool-Troubleshooting.md)); read the save's `Messages`.

## PurchaseOrder Notepad Writes (Header vs Line)

The PurchaseOrder window exposes **two separate notepad surfaces**, and they use **different tabs and different tools**. Conflating them silently writes to the wrong place with no error.

| | Header notes | Line notes |
|---|---|---|
| **Table** | `po_hdr_notepad` | `po_line_notepad` |
| **Keyed by** | `po_no` only | `po_no` + line |
| **Tab** | "PO Note" tab | Line-notes tab (select a line first) |
| **Datawindow** | `tp_7_dw_7` (`d_update_po_hdr_notes_po_entry`) | `tp_21_dw_21` (`d_update_po_line_notes_po_entry`) |
| **Add / Edit tools** | `cb_add` / `cb_edit` | `cb_add_line` / `cb_edit_line` |

> **Warning — silent misfile:** Both tools are labelled **"Add Note"**, but they are distinct. Using `cb_add_line` (the line tool) when you intend a header note **files the note against the currently-selected line** (line 1 after a fresh load) — a perfectly valid *line* note. Every call returns HTTP 200 / `Status: 1` including the save (`savesucceeded`), and the row simply never appears in `po_hdr_notepad`. Symptom: "header note write succeeds but the note is never there." Verified against P21 25.2; reproduced end-to-end July 2026 (misfiled note landed in `tp_21_dw_21` / `po_line_notepad` bound to line 1).

> **Requirement — `ResponseWindowHandlingEnabled: true`:** Both add tools open the **Notepad Entry** popup (`w_notepad_response_lite`), which is a response window. The session must be created with `"ResponseWindowHandlingEnabled": true`. With `false`, the tool call fails with HTTP 400: `"Unexpected response window: Notepad Entry Window. Window class: w_notepad_response_lite"`.

> **Tip:** Identify the target tab by its **datawindow name** in the window state (`GET /api/ui/interactive/v2/window?id={windowId}`), not by counting tabs in the UI — the window has 37 tab pages, many disabled or hidden (see [tab identification](#7-transaction-api-service-definition)). On the servers tested, the PO Notes tab is `TABPAGE_7` and the PO Line Notes tab is `TABPAGE_21`, matching the Transaction API definition.

### The Notepad Entry Popup

Both recipes go through the same popup. Running the add tool returns `Status: 3` (Blocked) with a `windowopened` event carrying the popup's window ID:

```json
{
    "Status": 3,
    "Events": [
        {"Name": "windowopened", "Data": [{"Key": "windowid", "Value": "{popupWindowId}"}]}
    ]
}
```

The popup (`w_notepad_response_lite`, title "Notepad Entry Window") is tabless and has three datawindows:

| Datawindow | Purpose |
|------------|---------|
| `_dw_hdr` | The note itself — `topic`, `note`, plus prefilled `po_no`, dates, `mandatory`, `delete_flag`. **The line-note variant additionally carries `line_no` and `item_id`** — check for these columns to confirm which surface you opened |
| `_dw_areas` | Available P21 areas the note can appear in (e.g., "Purchase Order Entry", "Purchase Order Receipts") |
| `_dw_select` | Areas currently selected |

Popup tools: `cb_select`, `cb_select_all`, `cb_deselect`, `cb_deselect_all`, `cb_ok`, `cb_cancel`.

Changes to the popup use the **popup's** window ID with `TabName: null` (it is tabless). `cb_ok` closes the popup (a `close` event with `is_response: true`) and stages the new row into the parent grid — the new `note_id` is already assigned and visible in the parent window's data at this point, **before** saving.

### Recipe: Add a Header Note

1. Start the session with `"ResponseWindowHandlingEnabled": true`, open the `PurchaseOrder` window, and load the PO (change `po_no` on `TABPAGE_1`/`tp_1_dw_1`).
2. Switch to the **PO Notes** tab (`tp_7_dw_7`):

   ```json
   PUT /api/ui/interactive/v2/tab
   {"WindowId": "{windowId}", "PageName": "TABPAGE_7"}
   ```

3. Run the **header** add tool — returns `Status: 3` with the popup's window ID in the `windowopened` event:

   ```json
   POST /api/ui/interactive/v2/tools
   {"WindowId": "{windowId}", "ToolName": "cb_add", "ToolText": "Add Note"}
   ```

4. In the popup, set `topic` and `note` on `_dw_hdr` (note `TabName: null` and the **popup's** window ID):

   ```json
   PUT /api/ui/interactive/v2/change
   {
       "WindowId": "{popupWindowId}",
       "List": [
           {"TabName": null, "DatawindowName": "_dw_hdr", "FieldName": "topic", "Value": "MY TOPIC"},
           {"TabName": null, "DatawindowName": "_dw_hdr", "FieldName": "note", "Value": "Note text"}
       ]
   }
   ```

5. Run `cb_select_all` then `cb_ok` on the popup window ID (`POST /api/ui/interactive/v2/tools`). The popup closes and the staged row (with its new `note_id`) appears in `tp_7_dw_7`.
6. Save the window (`PUT /api/ui/interactive/v2/data`) and [verify the write](#verifying-writes-dont-trust-save-status-alone).

Complete program — the whole sequence above, including the response-window handshake and a read-back through a **fresh window load** (a reload proves the row came from the database; the staged row in the window you just saved does not):

<!-- tabs -->

#### Python

```python
"""Add a header note to a purchase order through the Notepad Entry popup."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "apiuser"
PASSWORD = "your-password"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = "123456"                          # existing purchase order to annotate
TOPIC = "API NOTE"                        # po_hdr_notepad.topic (required)
NOTE_TEXT = "Written through the Interactive API."   # po_hdr_notepad.note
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

    def post(path: str, body: object) -> dict:
        r = client.post(f"{ui_server}{path}", headers=headers, json=body)
        r.raise_for_status()
        return r.json()

    def put(path: str, body: object) -> dict:
        r = client.put(f"{ui_server}{path}", headers=headers, json=body)
        r.raise_for_status()
        return r.json()

    def popup_window_id(result: dict) -> str | None:
        """Pull the popup's ID out of the windowopened event."""
        for event in result.get("Events", []):
            if event.get("Name") == "windowopened":
                for kv in event.get("Data", []):
                    if str(kv.get("Key", "")).lower() == "windowid":
                        return kv.get("Value")
        return None

    def open_po() -> str:
        """Open PurchaseOrder and load PO_NO on the header tab."""
        opened = post("/api/ui/interactive/v2/window", {"ServiceName": "PurchaseOrder"})
        wid = opened.get("WindowId") or opened.get("Id")
        loaded = put(
            "/api/ui/interactive/v2/change",
            {
                "WindowId": wid,
                "List": [
                    {
                        "TabName": "TABPAGE_1",
                        "DatawindowName": "tp_1_dw_1",
                        "FieldName": "po_no",
                        "Value": PO_NO,
                    }
                ],
            },
        )
        # A PO that doesn't exist loads as Status 2 with an empty window on
        # 26.1 ("Enter a valid ID or leave ID blank.") — stop here, not later.
        if loaded.get("Status") not in (1, "Success"):
            raise RuntimeError(f"load {PO_NO}: {loaded}")
        return wid

    # The Notepad Entry popup is a response window: with
    # ResponseWindowHandlingEnabled false, cb_add fails with HTTP 400
    # "Unexpected response window ... w_notepad_response_lite".
    r = client.post(
        f"{ui_server}/api/ui/interactive/sessions",
        headers=headers,
        json={"ResponseWindowHandlingEnabled": True},
    )
    r.raise_for_status()
    session = r.json()
    print("session:", session.get("Id") or session.get("SessionId"))

    window_id = None
    verify_id = None
    try:
        window_id = open_po()

        # PO Notes tab — identified by its datawindow (tp_7_dw_7), not by
        # counting tabs in the UI.
        put(
            "/api/ui/interactive/v2/tab",
            {"WindowId": window_id, "PageName": "TABPAGE_7"},
        )

        # The HEADER add tool. cb_add_line is the line-note tool and would
        # file the note against the selected line instead — silently, with
        # every call still returning Status 1.
        result = post(
            "/api/ui/interactive/v2/tools",
            {"WindowId": window_id, "ToolName": "cb_add", "ToolText": "Add Note"},
        )
        popup_id = popup_window_id(result)   # Status 3 (Blocked) + windowopened
        if not popup_id:
            raise RuntimeError(f"no Notepad Entry popup opened: {result}")
        print("popup:", popup_id)

        # The popup is tabless — TabName must be null, and the window ID is
        # the POPUP's, not the parent's.
        put(
            "/api/ui/interactive/v2/change",
            {
                "WindowId": popup_id,
                "List": [
                    {
                        "TabName": None,
                        "DatawindowName": "_dw_hdr",
                        "FieldName": "topic",
                        "Value": TOPIC,
                    },
                    {
                        "TabName": None,
                        "DatawindowName": "_dw_hdr",
                        "FieldName": "note",
                        "Value": NOTE_TEXT,
                    },
                ],
            },
        )

        post("/api/ui/interactive/v2/tools",
             {"WindowId": popup_id, "ToolName": "cb_select_all"})
        post("/api/ui/interactive/v2/tools",
             {"WindowId": popup_id, "ToolName": "cb_ok"})

        # Save — the v2 body is the bare window-id GUID as a JSON string.
        saved = put("/api/ui/interactive/v2/data", window_id)
        print("save status:", saved.get("Status"))

        # Read-back through a fresh load. A save reports savesucceeded for
        # tp_1_dw_1 whether or not the child row persisted, so reopen the PO.
        client.delete(
            f"{ui_server}/api/ui/interactive/v2/window",
            headers=headers,
            params={"id": window_id},
        )
        window_id = None

        verify_id = open_po()
        put("/api/ui/interactive/v2/tab",
            {"WindowId": verify_id, "PageName": "TABPAGE_7"})
        r = client.get(
            f"{ui_server}/api/ui/interactive/v2/data",
            headers=headers,
            params={"id": verify_id},
        )
        r.raise_for_status()
        for dw in r.json():
            if dw.get("Name") == "tp_7_dw_7":
                print("columns:", dw.get("Columns"))
                for row in dw.get("Data", []):
                    print("note row:", row)
    finally:
        for wid in (window_id, verify_id):
            if wid:
                client.delete(
                    f"{ui_server}/api/ui/interactive/v2/window",
                    headers=headers,
                    params={"id": wid},
                )
        client.delete(f"{ui_server}/api/ui/interactive/sessions", headers=headers)
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "apiuser";
const string Password = "your-password";
const string PoNo = "123456";                          // existing purchase order to annotate
const string Topic = "API NOTE";                       // po_hdr_notepad.topic (required)
const string NoteText = "Written through the Interactive API.";   // po_hdr_notepad.note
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

// The Notepad Entry popup is a response window: with
// ResponseWindowHandlingEnabled false, cb_add fails with HTTP 400
// "Unexpected response window ... w_notepad_response_lite".
var createResponse = await client.PostAsync(
    $"{uiServer}/api/ui/interactive/sessions",
    Json(new { ResponseWindowHandlingEnabled = true }));
createResponse.EnsureSuccessStatusCode();
using (var session = JsonDocument.Parse(await createResponse.Content.ReadAsStringAsync()))
    Console.WriteLine($"session: {Field(session.RootElement, "Id") ?? Field(session.RootElement, "SessionId")}");

string? windowId = null;
string? verifyId = null;
try
{
    windowId = await OpenPoAsync();

    // PO Notes tab — identified by its datawindow (tp_7_dw_7), not by counting
    // tabs in the UI.
    await Put("/api/ui/interactive/v2/tab",
        new { WindowId = windowId, PageName = "TABPAGE_7" });

    // The HEADER add tool. cb_add_line is the line-note tool and would file the
    // note against the selected line instead — silently, with every call still
    // returning Status 1.
    var result = await Post("/api/ui/interactive/v2/tools",
        new { WindowId = windowId, ToolName = "cb_add", ToolText = "Add Note" });

    var popupId = PopupWindowId(result);   // Status 3 (Blocked) + windowopened
    if (popupId is null)
        throw new InvalidOperationException($"no Notepad Entry popup opened: {result}");
    Console.WriteLine($"popup: {popupId}");

    // The popup is tabless — TabName must be null, and the window ID is the
    // POPUP's, not the parent's.
    await Put("/api/ui/interactive/v2/change", new
    {
        WindowId = popupId,
        List = new[]
        {
            new
            {
                TabName = (string?)null,
                DatawindowName = "_dw_hdr",
                FieldName = "topic",
                Value = Topic,
            },
            new
            {
                TabName = (string?)null,
                DatawindowName = "_dw_hdr",
                FieldName = "note",
                Value = NoteText,
            },
        },
    });

    await Post("/api/ui/interactive/v2/tools",
        new { WindowId = popupId, ToolName = "cb_select_all" });
    await Post("/api/ui/interactive/v2/tools",
        new { WindowId = popupId, ToolName = "cb_ok" });

    // Save — the v2 body is the bare window-id GUID as a JSON string.
    var saved = await Put("/api/ui/interactive/v2/data", windowId);
    Console.WriteLine($"save status: {Field(saved, "Status")}");

    // Read-back through a fresh load. A save reports savesucceeded for
    // tp_1_dw_1 whether or not the child row persisted, so reopen the PO.
    await client.DeleteAsync($"{uiServer}/api/ui/interactive/v2/window?id={windowId}");
    windowId = null;

    verifyId = await OpenPoAsync();
    await Put("/api/ui/interactive/v2/tab",
        new { WindowId = verifyId, PageName = "TABPAGE_7" });

    var dataResponse = await client.GetAsync(
        $"{uiServer}/api/ui/interactive/v2/data?id={verifyId}");
    dataResponse.EnsureSuccessStatusCode();

    using var data = JsonDocument.Parse(await dataResponse.Content.ReadAsStringAsync());
    foreach (var dw in data.RootElement.EnumerateArray())
    {
        if (Field(dw, "Name") != "tp_7_dw_7") continue;
        Console.WriteLine($"columns: {Field(dw, "Columns")}");
        if (dw.TryGetProperty("Data", out var rows))
            foreach (var row in rows.EnumerateArray())
                Console.WriteLine($"note row: {row}");
    }
}
finally
{
    foreach (var id in new[] { windowId, verifyId })
        if (id is not null)
            await client.DeleteAsync($"{uiServer}/api/ui/interactive/v2/window?id={id}");

    await client.DeleteAsync($"{uiServer}/api/ui/interactive/sessions");
}

// --- helpers ---------------------------------------------------------------

async Task<JsonElement> Post(string path, object body)
{
    var response = await client.PostAsync($"{uiServer}{path}", Json(body));
    response.EnsureSuccessStatusCode();
    using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    return document.RootElement.Clone();
}

async Task<JsonElement> Put(string path, object body)
{
    var response = await client.PutAsync($"{uiServer}{path}", Json(body));
    response.EnsureSuccessStatusCode();
    using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    return document.RootElement.Clone();
}

// Open PurchaseOrder and load PoNo on the header tab.
async Task<string> OpenPoAsync()
{
    var opened = await Post("/api/ui/interactive/v2/window", new { ServiceName = "PurchaseOrder" });
    var id = Field(opened, "WindowId") ?? Field(opened, "Id")
             ?? throw new InvalidOperationException($"no window id in open response: {opened}");

    var loaded = await Put("/api/ui/interactive/v2/change", new
    {
        WindowId = id,
        List = new[]
        {
            new
            {
                TabName = "TABPAGE_1",
                DatawindowName = "tp_1_dw_1",
                FieldName = "po_no",
                Value = PoNo,
            },
        },
    });

    // A PO that doesn't exist loads as Status 2 with an empty window on 26.1
    // ("Enter a valid ID or leave ID blank.") — stop here, not later.
    var status = Field(loaded, "Status");
    if (status != "1" && status != "Success")
        throw new InvalidOperationException($"load {PoNo}: Status={status}");
    return id;
}

// Pull the popup's ID out of the windowopened event.
static string? PopupWindowId(JsonElement result)
{
    if (!result.TryGetProperty("Events", out var events)) return null;

    foreach (var evt in events.EnumerateArray())
    {
        if (Field(evt, "Name") != "windowopened") continue;
        if (!evt.TryGetProperty("Data", out var data)) continue;

        foreach (var kv in data.EnumerateArray())
            if (string.Equals(Field(kv, "Key"), "windowid", StringComparison.OrdinalIgnoreCase))
                return Field(kv, "Value");
    }
    return null;
}

static StringContent Json(object body) =>
    new(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");

static string? Field(JsonElement element, string name) =>
    element.TryGetProperty(name, out var value) ? value.ToString() : null;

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

### Recipe: Add a Line Note

1. Start the session with `"ResponseWindowHandlingEnabled": true`, open the `PurchaseOrder` window, and load the PO.
2. **Select the target line row** in the line grid (`tp_17_dw_17`). Rows are 1-based and count every line on the PO, cancelled and deleted ones included ([details](#purchaseorder-acknowledging-a-line-in-the-window)); the first line is row 1:

   ```json
   PUT /api/ui/interactive/v2/row
   {"WindowId": "{windowId}", "DatawindowName": "tp_17_dw_17", "Row": 1}
   ```

3. Switch to the **PO Line Notes** tab (`tp_21_dw_21`, `PageName: "TABPAGE_21"`).
4. Run the **line** add tool:

   ```json
   POST /api/ui/interactive/v2/tools
   {"WindowId": "{windowId}", "ToolName": "cb_add_line", "ToolText": "Add Note"}
   ```

5. Complete the Notepad Entry popup exactly as in the header recipe (`topic`/`note` on `_dw_hdr` with `TabName: null`, then `cb_select_all`, `cb_ok`) — the popup's `_dw_hdr` shows which `line_no`/`item_id` the note will attach to. Save and verify.

---

## Driving an In-Window Wizard (Direct-Ship PO Generation)

The Transaction API [cannot drive wizards](03-Transaction-API.md#limitations) — that limitation is real, and this is the worked example of the escape hatch. The Order window's **PO/RFQ generation wizard** creates a purchase order linked to a sales order (a *direct ship*), and it is reachable through the Interactive API.

> **Prerequisite: the API user needs a Buyer ID.** Without one, setting the trigger returns `Status: 2` with `To create a PO, you must have a valid Buyer ID.`; with one it returns `Status: 1`. Both verified on 26.1 (August 2026). The Buyer ID is set per user in **User Maintenance** — a P21 configuration change, not something the API can do for you. Check it before writing any of the rest, because every other step works right up until the save.

### Set `quote` to `OFF` first: the window can open in quote mode

On a 26.1 play tenant the `Order` window opened through the Interactive API defaulted to **`quote = ON`**, and every order saved that way was a quote (`oe_hdr.projected_order = 'Y'`). Quote mode quietly changes what the rest of this section observes:

- **A quote never allocates**, so allocation fields look disabled.
- **`disposition` looks disabled at line entry.**
- **The wizard comes up as an RFQ.** On a quote, the save opens the "Create RFQ/Purchase Orders" wizard (`w_create_po_from_oe_wzd`) with `quote_item = Y`; finishing it creates an **RFQ** (`po_type = 'Q'`, `oe_line_po.connection_type = 'Q'`). On a real order the same wizard defaults `quote_item = N`, and `cb_next` then `cb_finish` creates a `po_type = 'D'` PO linked with `connection_type = 'P'`.

**Set `TABPAGE_1.order.quote = OFF` as the first header edit** and read `projected_order` back after the save.

> **Credit:** *@mrwuss* — verified on play 26.1, October 2026, including the correction of an earlier round that ran in quote mode by accident ([#169](https://github.com/mrwuss/p21-api-documentation/issues/169)).

**Runnable example:** [`order_entry_quote_off.py`](../examples/python/recipes/order_entry_quote_off.py) and `examples/csharp/Recipes/OrderEntryQuoteOff.cs` (Recipes menu 29). Both read `quote` from `GET /v2/data` on open, set it `OFF`, enter one line, save, and read `oe_hdr.projected_order` back through the new `oe_line_uid` (it arrives on the item change's `keygenerated` event). With the direct-ship option they also enter the line as `disposition = D` with a `po_cost`, set `c_create_po = ON`, drive the wizard (`cb_next`, then `cb_finish`) and read back the `oe_line_po` link and `po_hdr.po_type`. Python and C# examples run on play 26.1.5950.0, 2026-10-10, both modes:

- `quote` was `Y` on every open, for both the password user and a consumer-key user, and `N` after the change; every order saved as `projected_order = 'N'`.
- The save raised `w_message` prompts that the examples answer **Yes** (`cb_1`): *"The order line does not have a PO Cost specified. Proceed?"* on a line with no cost, and *"profit percentage … is greater than the acceptable limit"* on a line whose `po_cost` left a high margin. The prompt text is not in `GET /v2/data` for a `w_message`; it appears in the 400 error of any call the open prompt blocks.
- **Direct ship in one save.** With `quote = OFF`, `disposition = D` and `po_cost` set at line entry and `c_create_po = ON` on the header of the **new** order, the first save opened the wizard directly (`quote_item = N`), and `cb_next` / `cb_finish` built a `po_type = 'D'` PO linked with `connection_type = 'P'`. That contradicts step 1 of [The flow](#the-flow) below for this build. The two-phase sequence works too: the Python and C# [purchase-receive-vouch](recipes/purchase-receive-vouch.md) runbooks save the order first, re-open it, set `c_create_po` and drive the wizard (B2), and built `po_type = 'D'` POs for an outside supplier on play 26.1.5950.0, 2026-10-10.
- **The wizard did not open for an internal supplier.** When the item's primary supplier at the location was the company's own intercompany supplier, the save succeeded with **no** wizard and **no** PO, whether `c_create_po` was set on the new order or on the re-opened one. Changing the primary supplier to an outside supplier, with everything else the same, made the wizard open.
- `c_create_po` needs a user with a Buyer ID. The password user without one got `Status: 2`, *"To create a PO, you must have a valid Buyer ID."*; the examples take a consumer-key option (`P21_CONSUMER_KEY` + `P21_CONSUMER_USERNAME`) to run as a user who has one.

### Where a direct-ship line can start

The line's `disposition` field is the trigger for a direct-ship line. Its valid values are `B`, `C`, `D`, `H`, `M`, `P`, `S`; `D` is direct ship. You can set it at line entry or on a saved line, through the Interactive window or `/transaction`. The column is disabled only while the line holds allocated stock; see [Changing a saved line to direct ship](#changing-a-saved-line-to-direct-ship). Creating the PO is the step that needs the Interactive API, because it runs through the wizard.

### The flow

1. Create and save the sales order with its `D` line **first**. Requesting the PO in the same save does not work — a new order's save stacks other prompts ahead of the wizard and the sequence derails.
2. Re-open the saved order and set the header checkbox **`c_create_po = 'ON'`** (`TABPAGE_1.order`, valid values `ON`/`OFF`).
3. `save()` → **`Status: 3`** with a `windowopened` event carrying the wizard's window id. Buttons: `cb_back`, `cb_next`, `cb_finish`, `cb_cancel`.
   - **Identify the wizard by its buttons before pressing anything** (`GET /v2/tools?windowId={popupId}`; `cb_finish` present). Never blind-answer a response window here — the first one may not be the wizard. Saving a *new* order first raises a different `cb_1`/`cb_2`/`cb_3` rule dialog, which is exactly why the two-phase order matters.
   - ⚠️ **The tool list for a popup also contains the parent window's ribbon** (`Quick.Save`, `inquiry.*`, `help.*`, and any tab-scoped tools). Search it for the specific button names — don't read the first few entries and conclude you have the wrong window.
   - Page 1 is an `items` grid, one row per `D` line: `purchase_item='Y'`, `qty_to_purchase`, `supplier_id`/`supplier_name`.
   - `cb_next` → page 2 shows the assigned `po_no`.
   - `cb_finish` to close cleanly.
4. Result: a `po_hdr` row with `po_type='D'`, `approved='Y'`, plus an `oe_line_po` row (connection type `'P'`) linking the sales-order line to the PO line.

> **⚠️ The PO is committed at `cb_next`, before you finish.** A session that dies mid-wizard still leaves a real, linked purchase order behind. **An abandoned wizard is not a no-op** — if you bail out, go and look for the PO. This is the same class of hazard as [a service committing downstream work despite a `Failed` summary](03-Transaction-API.md#what-failed-actually-guarantees).

> **`supplier_id` on the wizard page is disabled through the API.** It defaults to the item's primary supplier and could not be overridden (direct change and row-select both refused). In the UI this is where a CSR picks the vendor — so **if supplier choice matters, this flow cannot make it**; accept the default or have a person create the PO.

### Related dead ends

- **There is no PO-generation service.** Not among the 299 transaction services, and window-name guesses (`POGen`, `PurchaseOrderGeneration`, …) all 400. The wizard is the path.
- **`PurchaseOrder` TAPI cannot build a `D`-type PO** — `po_hdr_po_type` is system-disabled. (The Backorders tab itself is reachable on 26.1.6004.0: a `/transaction` POST sets `linked_qty` on an existing PO line; see [the same link through the Transaction API](#the-same-link-through-the-transaction-api).)
- **Direct-ship POs are not received** via [PurchaseOrderReceipt](03-Transaction-API.md#purchaseorderreceipt-service-receiving-a-po) — the window refuses because the linked sales-order lines are `'T'` status. Their receipt is created by the sales-side confirmation instead (`DirectShipConfirmation`, keyed on `po_no`), which in one save writes the receipt, completes the PO line, invoices the sales-order line and creates the customer AR invoice — **and overwrites `po_line.supplier_ship_date` on every line it touches** ([below](#directshipconfirmation-writes-its-ship-date-down-onto-every-line)).

#### `DirectShipConfirmation` writes its ship date down onto every line

**Confirming a direct ship mutates a date field on the PO line, and on a partial confirmation that destroys information.** Anything you build on `DirectShipConfirmation` should know this before it runs at volume.

The window carries a single **Supplier Ship Date** for the whole confirmation, bound to `inventory_receipts_hdr.shipment_date`:

```text
TABPAGE_1.tp_1_dw_1   keys ['receipt_number']
  shipment_date   inventory_receipts_hdr.shipment_date   Required=true
                  Label="Supplier Ship Date"   DataType=Datetime
```

It is `Required: true` and **`GET /api/v2/defaults/DirectShipConfirmation` pre-fills it with today's date**, so a confirmation submitted without touching it stamps today. That value is then written into **`po_line.supplier_ship_date` for every line on the confirmation** — including quantity that has not shipped.

For a full confirmation this is reasonable: the supplier really did ship on that date. For a **partial** one it is destructive. The open balance keeps a `supplier_ship_date` describing a shipment that covered only part of the line, and the original promise is not preserved anywhere — P21 has nowhere to record a reforecast for the unshipped quantity. `date_due` is untouched and remains the usable line-level expectation.

**The behavior is confined to direct ship.** Verified against a 26.1 tenant (August 2026), all history: `inventory_receipts_hdr.shipment_date` is populated on **100% of `po_type = 'D'` receipts (233,070) and 0% of every other type (454,809)** — 687,879 receipts, zero exceptions either way. Read-side detail, sample rows and the query to find affected lines: [OData § `po_line.supplier_ship_date`](02-OData-API.md#po_linesupplier_ship_date-is-last-shipment-observed-on-direct-ship-pos-not-a-supplier-promise).

**If you are confirming partials through the API, capture `supplier_ship_date` before the first confirmation** and keep it in your own store. There is no P21-side way to recover it afterwards.

##### The Transaction API path works on 26.1.5950.0

The confirmation is documented elsewhere as *"one TAPI POST keyed by `po_no`"*. On play **26.1.5950.0** (2026-10-10) that worked: one POST confirmed a direct ship in full.

```json
{ "Name": "DirectShipConfirmation", "UseCodeValues": false,
  "Transactions": [{ "Status": "New", "DataElements": [
    { "Name": "TABPAGE_1.tp_1_dw_po", "Type": "Form", "Keys": ["po_no"],
      "Rows": [{ "Edits": [
        {"Name": "po_no",         "Value": "500100"},
        {"Name": "receive_all",   "Value": "ON"},
        {"Name": "print_invoice", "Value": "OFF"},
        {"Name": "fax_invoice",   "Value": "OFF"}
      ], "RelativeDateEdits": [] }] }
  ]}]
}
```

Payload file (validator-clean): [`direct-ship-confirmation.json`](../examples/payloads/json/direct-ship-confirmation.json). This was a scratch test; there is no Python or C# example for this path. The response was `Summary` `Succeeded: 1`, with the new receipt number echoed as `receipt_number` on `TABPAGE_1.tp_1_dw_po`. `shipment_date`, `period` and `year_for_period` were not sent; they defaulted to today and the current fiscal period. Each run was against a fresh `po_type = 'D'` PO, built with [`order_entry_quote_off.py`](#set-quote-to-off-first-the-window-can-open-in-quote-mode) in direct-ship mode and linked through `oe_line_po`. The read-back matched the [Interactive path](#the-interactive-path-works): `po_line.complete` `Y` with `qty_received` = `qty_ordered`, `po_line.supplier_ship_date` set to the confirmation date, `oe_line.qty_invoiced` = `qty_ordered` with `complete` `Y`, and one new `invoice_hdr` row for the order. The two runs sent the checkboxes as `Y`/`N` and as `ON`/`OFF`; both were accepted with identical results. The definition publishes `ValidValues: ["ON", "OFF"]` for `receive_all`, `complete`, `print_invoice` and `fax_invoice`, so send `ON`/`OFF`. The token was a password user **without** a Buyer ID.

On an earlier build, 26.1.5940.0, every `POST /api/v2/transaction` against `DirectShipConfirmation` returned a clean but empty result — no rejection, no message, nothing done:

```jsonc
HTTP 200
{"Results": {"Transactions": []}, "Messages": [],
 "Summary": {"Failed": 0, "Succeeded": 0, "Other": 0}}
```

That run tried `Status` variants, `receive_all` as both `Y`/`N` and `ON`/`OFF`, with and without `period` / `year_for_period`, and a payload built from the tenant's own `/defaults` output, against an approved `po_type='D'` PO with one open line. Whether the 5950.0 result reflects the build or a difference in that payload is not established. If you get the empty result, check `Summary.Succeeded` and read the PO back; do not assume a confirmation happened.

- **Never send `c_email_invoice`.** It is disabled, and a transaction that tripped on it reported `Failed` **after** writing the receipt, the PO completion and the customer invoice (reported by Alex Westemeier; not re-run here, because the failure leaves those documents behind).
- **A partial confirmation works too, keyed on `item_id`.** See [A partial confirmation through the Transaction API](#a-partial-confirmation-through-the-transaction-api) below.

The date-overwrite behavior above rests on the field binding and on the receipt data. A live **full** confirmation, through the Interactive window below and through the Transaction API above, then wrote the `shipment_date` into `po_line.supplier_ship_date`, as predicted. A **partial** confirmation, below, wrote it onto the lines it confirmed and left the other lines alone.

##### A partial confirmation through the Transaction API

Verified on play 26.1.6004.0 (November 2026) on two-line `po_type = 'D'` POs built for the test (three units per line), with `po_line` read back after every POST. The header is the full-confirmation header with `receive_all` = `OFF`; with it off, every line's `unit_quantity` on `TABPAGE_17.tp_17_dw_17` starts at `0`. Each row on `TABPAGE_17.tp_17_dw_17` then sets the quantity shipped for one line:

| `TABPAGE_17.tp_17_dw_17` `Keys` | Rows | Result |
|---|---|---|
| `[]` | one row, `unit_quantity` 1, meant for line 2 | line **2** (the last line) received 1 |
| `["item_id"]` | line 1's `item_id`, `unit_quantity` 1 | line **1** received 1; line 2 unchanged |
| `["item_id"]` | both items, `unit_quantity` 1 each | each line received 1 |
| *(header only)* | `receive_all` = `ON` on the partly received PO | the remainder of both lines; PO and order complete |

- **Key the rows on `item_id`, and put `item_id` in the row's edits.** Without a key, the row edits the **last** line of the PO, whichever line you meant. `item_id` is disabled as a field but accepted as the key on this build. A forum report of *"Column is disabled: item_id"* with this key on 25.2.5844.160 was not reproduced here (no 25.2 tenant).
- **Each confirmation writes its own receipt and its own invoice.** Three partial POSTs on one PO left three `inventory_receipts_hdr` rows (`po_number` = the PO) and three `invoice_hdr` rows on the sales order, and each one invoiced only the quantity it confirmed (`oe_line.qty_invoiced` went 1, then 2).
- **`supplier_ship_date` is written only on the lines the POST confirmed.** On the first partial, line 2 got the confirmation's date and line 1, sent with no row, stayed NULL. A line confirmed in part gets the date for its whole open balance, as described above. The test POs' lines carried no `supplier_ship_date` before the first confirmation, so these runs show the write, not the loss of an earlier promise.
- Serial numbers (`TABPAGE_SERIAL.serial`) were not tested: the items were not serialized.

Payload: [`direct-ship-confirmation-partial.json`](../examples/payloads/json/direct-ship-confirmation-partial.json).

<!-- tabs -->

```python
"""Confirm part of a direct-ship PO (DirectShipConfirmation, /transaction), then read the lines back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = "500100"                          # an approved po_type 'D' PO
SHIPPED = {"WIDGET-001": "1"}             # item_id -> quantity the supplier shipped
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


def po_lines(client: httpx.Client) -> list[dict]:
    """The PO's lines over OData; supplier_ship_date is overwritten on confirmed lines."""
    r = client.get(
        f"{BASE_URL}/odataservice/odata/table/po_line",
        params={"$filter": f"po_no eq {PO_NO}",
                "$select": "line_no,qty_ordered,qty_received,complete,supplier_ship_date",
                "$orderby": "line_no"},
    )
    r.raise_for_status()
    return r.json()["value"]


payload = {
    "Name": "DirectShipConfirmation",
    "UseCodeValues": False,
    "Transactions": [{
        "Status": "New",
        "DataElements": [
            {
                "Name": "TABPAGE_1.tp_1_dw_po", "Type": "Form", "Keys": ["po_no"],
                "Rows": [{"Edits": [
                    edit("po_no", PO_NO),
                    edit("receive_all", "OFF"),   # every line starts at 0
                    edit("print_invoice", "OFF"),
                    edit("fax_invoice", "OFF"),
                ], "RelativeDateEdits": []}],
            },
            {
                # Keys ["item_id"] picks the line. Without it, every row edits
                # the LAST line of the PO.
                "Name": "TABPAGE_17.tp_17_dw_17", "Type": "List", "Keys": ["item_id"],
                "Rows": [{"Edits": [
                    edit("item_id", item),
                    edit("unit_quantity", qty),
                ], "RelativeDateEdits": []} for item, qty in SHIPPED.items()],
            },
        ],
    }],
}

with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    before = po_lines(client)
    print("before:", before)
    r = client.post(f"{ui_server}/api/v2/transaction", json=payload)
    r.raise_for_status()
    result = r.json()
    summary = result["Summary"]
    if summary["Failed"] or not summary["Succeeded"]:
        raise RuntimeError(f"Confirmation failed: {summary} {result.get('Messages')}")
    print("summary:", summary)
    # Each confirmation writes its own receipt and invoice; read the lines back.
    print("after: ", po_lines(client))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string PoNo = "500100";                        // an approved po_type 'D' PO
const string Shipped = "WIDGET-001:1";               // item_id:quantity pairs the supplier shipped, comma-separated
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

var rows = Shipped.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
    .Select(pair => pair.Split(':', 2))
    .Select(p => new
    {
        Edits = new[] { Edit("item_id", p[0]), Edit("unit_quantity", p[1]) },
        RelativeDateEdits = Array.Empty<object>(),
    })
    .ToArray();

var payload = new
{
    Name = "DirectShipConfirmation",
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
                    Name = "TABPAGE_1.tp_1_dw_po", Type = "Form", Keys = new[] { "po_no" },
                    Rows = new[]
                    {
                        new
                        {
                            Edits = new[]
                            {
                                Edit("po_no", PoNo),
                                Edit("receive_all", "OFF"),   // every line starts at 0
                                Edit("print_invoice", "OFF"),
                                Edit("fax_invoice", "OFF"),
                            },
                            RelativeDateEdits = Array.Empty<object>(),
                        },
                    },
                },
                // Keys ["item_id"] picks the line. Without it, every row edits
                // the LAST line of the PO.
                new { Name = "TABPAGE_17.tp_17_dw_17", Type = "List", Keys = new[] { "item_id" }, Rows = rows },
            },
        },
    },
};

Console.WriteLine($"before: {await PoLinesAsync(client)}");
using (var r = await client.PostAsync($"{uiServer}/api/v2/transaction",
    new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var s = d.RootElement.GetProperty("Summary");
    if (s.GetProperty("Failed").GetInt32() > 0 || s.GetProperty("Succeeded").GetInt32() == 0)
    {
        throw new InvalidOperationException($"Confirmation failed: {s} {d.RootElement.GetProperty("Messages")}");
    }
    Console.WriteLine($"summary: {s}");
}
// Each confirmation writes its own receipt and invoice; read the lines back.
Console.WriteLine($"after:  {await PoLinesAsync(client)}");

// The PO's lines over OData; supplier_ship_date is overwritten on confirmed lines.
static async Task<string> PoLinesAsync(HttpClient c)
{
    using var r = await c.GetAsync(
        $"{BaseUrl}/odataservice/odata/table/po_line" +
        "?$select=line_no,qty_ordered,qty_received,complete,supplier_ship_date&$orderby=line_no&$filter=" +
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

Both programs ran on play 26.1.6004.0 against one two-line direct-ship PO built for the test: Python confirmed one unit of line 1, then C# confirmed one unit of line 2 and then the rest of both lines in one POST. The read-backs above are from those runs.

> **Credit:** John Kennedy, Kevin St Laurent and Juan Rabellino, P21WWUG Forum104 ([Topic237864](https://forums.p21ww.org/Topic237864.aspx)): unkeyed rows fill the last PO line, and `Keys: ["item_id"]` targets the right one. The 25.2 `item_id` report: Juan Rabellino and Felipe Maurer ([Topic247758](https://forums.p21ww.org/Topic247758.aspx)). Verified here on 26.1.6004.0 by @mrwuss ([#232](https://github.com/mrwuss/p21-api-documentation/issues/232)).

##### The Interactive path works

Driving the window instead of posting a transaction confirmed a direct ship on play 26.1 (October 2026):

1. Open `{"ServiceName": "DirectShipConfirmation"}`.
2. Set `TABPAGE_1.tp_1_dw_po.po_no`.
3. Set `TABPAGE_1.tp_1_dw_po.receive_all` = `ON`.
4. Save.

`shipment_date`, `period` and `year_for_period` came pre-filled. One save completed the PO, created a pick ticket and invoiced the sales-order line, with no popups. Read back `po_line.complete`, `oe_line.qty_invoiced` and the new `invoice_hdr` row.

**Runnable example:** [`direct_ship_confirmation.py`](../examples/python/recipes/direct_ship_confirmation.py) and `examples/csharp/Recipes/DirectShipConfirmation.cs` (Recipes menu 30) take a PO number, check it is `po_type = 'D'` with an `oe_line_po` link, confirm it as above, and print the PO line, sales-order line and invoice before and after. Python and C# examples run on play 26.1.5950.0, 2026-10-10, each against its own `D` PO built with [`order_entry_quote_off.py`](#set-quote-to-off-first-the-window-can-open-in-quote-mode) in direct-ship mode:

- `po_line.complete` `N` → `Y`, `qty_received` 0 → 1 of 1; `oe_line.qty_invoiced` 0 → 1 and `complete` `Y`; one new `invoice_hdr` row for the order.
- **`po_line.supplier_ship_date` went from NULL to the confirmation's `shipment_date`** (today's date, pre-filled) — the live write behind [the ship-date overwrite above](#directshipconfirmation-writes-its-ship-date-down-onto-every-line), observed on a full confirmation.
- The confirmation ran as a user **without** a Buyer ID; only the PO creation needed one.

> **Credit:** *@mrwuss* — verified on play 26.1, October 2026 ([#169](https://github.com/mrwuss/p21-api-documentation/issues/169)). The Transaction API path [above](#the-transaction-api-path-works-on-26159500) is the one [Alex Westemeier](https://github.com/AWestemeier) reported working on his play tenant in August 2026 (`receive_all = 'Y'`, `print_invoice = 'N'`, `fax_invoice = 'N'`, and **never** `c_email_invoice`). It returned an empty result on 26.1.5940.0 and confirmed in full on 26.1.5950.0, 2026-10-10 (scratch test, read back as above).

### Changing a saved line to direct ship

`disposition` on a **saved** order line is editable through both APIs. What disables it is **allocated stock on the line**, not the line being saved: a line that holds an allocation returns `Column is disabled: disposition` from every surface, and a line with no allocation accepts `D`. Release the allocation first and the column opens. Verified on play 26.1.5950.0, 2026-10-17, on fresh orders, for both a password login and a consumer-key service account:

| Line state | Surface | Result |
|---|---|---|
| Saved, nothing allocated (`disposition = 'B'`) | Interactive change | **`Status: 1`**, saved as `D` |
| Saved, nothing allocated | `POST /transaction` | **`Succeeded: 1`** once `po_cost` is in the row (see below) |
| Saved, allocated (`qty_allocated > 0`, `disposition` blank) | Interactive change or `/transaction` | `Column is disabled: disposition` |
| Saved, allocated, `TP_EXTDINFO.extd_info.allocated_qty = 0` first | Interactive change or `/transaction` | **accepted**, saved as `D` with `qty_allocated = 0` |
| Line already on a pick ticket | — | not tested; reverse the pick ticket first |

Two rules hold on every surface:

- **Send the code value `D`.** The display text `Direct Ship` is refused with `Invalid disposition value: Direct Ship`.
- **Releasing the allocation resets `disposition` to `B`** and enables the column in the same response. Order the edits allocation first, then `disposition`, then `po_cost`.

Complete Python and C# programs for the Interactive path: [order-line-to-direct-ship](recipes/order-line-to-direct-ship.md).

#### Interactive API

| Step | Call | Body |
|---|---|---|
| 1 | `POST {ui}/api/ui/interactive/sessions` | `{"ResponseWindowHandlingEnabled": true}` |
| 2 | `POST {ui}/api/ui/interactive/v2/window` | `{"ServiceName": "Order"}` |
| 3 | `PUT {ui}/api/ui/interactive/v2/change` | `quote` = `OFF`, then `order_no` = `1001234` on `TABPAGE_1` / `order` |
| 4 | `PUT {ui}/api/ui/interactive/v2/tab` | `{"WindowId": "{windowId}", "PageName": "TP_ITEMS"}` |
| 5 | `GET {ui}/api/ui/interactive/v2/data?id={windowId}` | find the row in `items` by `user_line_no` (`"001"`); the grid has no `line_no` column |
| 6 | `PUT {ui}/api/ui/interactive/v2/row` | `{"WindowId": "{windowId}", "DatawindowName": "items", "Row": n}` (1-based) |
| 7 | *only if allocated:* `PUT .../v2/tab` `TP_EXTDINFO`, then `PUT .../v2/change` | `allocated_qty` = `0` on `TP_EXTDINFO` / `extd_info`; then back to `TP_ITEMS` |
| 8 | `PUT {ui}/api/ui/interactive/v2/change` | `disposition` = `D` on `TP_ITEMS` / `items` |
| 9 | `PUT {ui}/api/ui/interactive/v2/change` | `po_cost` = `8` on `TP_ITEMS` / `items` (optional; flows to the PO line price) |
| 10 | *to create the PO in the same save:* `PUT .../v2/tab` `TABPAGE_1`, `PUT .../v2/change` | `c_create_po` = `ON` on `TABPAGE_1` / `order` (needs a Buyer ID) |
| 11 | `PUT {ui}/api/ui/interactive/v2/data` | `"{windowId}"` (save) |
| 12 | `DELETE` the window and the session | — |

With `c_create_po = ON`, the save in step 11 returns `Status: 3` and opens the "Create RFQ/Purchase Orders" wizard (`w_create_po_from_oe_wzd`) on the re-opened order, with `quote_item = N`. Drive it as in [The flow](#the-flow): identify it by `cb_finish`, press `cb_next` (**the PO is committed here**), read `po_no` from `po_print`, then press `cb_finish`. Answer `w_message` prompts such as *"The order line does not have a PO Cost specified. Proceed?"* with `cb_1`. One save is enough: the advice in [The flow](#the-flow) to save the `D` line and re-open before setting `c_create_po` is not needed on 26.1.5950.0. Two saves also work.

Result, read back from the tables:

- `oe_line.disposition = 'D'`, `qty_allocated = 0`, `po_cost = 8`.
- `oe_line_po`: `po_no = 500100`, `po_line_number = 1`, `connection_type = 'P'`, `quantity_on_po = 1`.
- `po_hdr`: `po_type = 'D'`, `approved = 'Y'`, the item's primary supplier at the location.
- `po_line.unit_price = 8` (from `po_cost`).
- `inv_loc.qty_allocated` for the item no longer counts the line.

#### Transaction API

The Transaction API changes the disposition but **cannot create the PO**: `c_create_po` opens a wizard, which the Transaction API [cannot drive](03-Transaction-API.md#limitations). Use it to convert lines in bulk, then run the PO wizard in the Interactive API, or let a buyer generate the POs.

```http
POST {ui}/api/v2/transaction
{
  "Name": "Order",
  "UseCodeValues": false,
  "Transactions": [{
    "Status": "New",
    "DataElements": [
      {"Name": "TABPAGE_1.order", "Type": "Form", "Keys": ["order_no"],
       "Rows": [{"Edits": [{"Name": "order_no", "Value": "1001234"}], "RelativeDateEdits": []}]},
      {"Name": "TP_ITEMS.items", "Type": "List", "Keys": ["user_line_no"],
       "Rows": [{"Edits": [{"Name": "user_line_no", "Value": "001"}], "RelativeDateEdits": []}]},
      {"Name": "TP_EXTDINFO.extd_info", "Type": "Form", "Keys": [],
       "Rows": [{"Edits": [{"Name": "allocated_qty", "Value": "0"}], "RelativeDateEdits": []}]},
      {"Name": "TP_ITEMS.items", "Type": "List", "Keys": ["user_line_no"],
       "Rows": [{"Edits": [{"Name": "user_line_no", "Value": "001"},
                           {"Name": "disposition", "Value": "D"},
                           {"Name": "po_cost", "Value": "8"}], "RelativeDateEdits": []}]}
    ]
  }]
}
```

- The first `TP_ITEMS.items` element makes the line the active row, so the `TP_EXTDINFO.extd_info` form edits that line. Leave out both of these elements when the line holds no allocation.
- **Include `po_cost`.** Without it the save raises *"The order line does not have a PO Cost specified. Proceed with accepting the order line item?"*, the Transaction API answers it `No`, and the result is `Failed: 1` with nothing written.
- Without the allocation release, an allocated line fails with `General Exception: Column is disabled: disposition`.

> **Credit:** *@mrwuss* — verified on play 26.1.5950.0, 2026-10-17.

> **The service-account A/B, re-read.** An earlier A/B found a CSR login could set `disposition` and a service account could not. On 2026-10-17 the same kind of consumer-key service account set `D` on saved, unallocated lines through both surfaces, and on an allocated line once the allocation was released; the password login was refused on an allocated line until it released the allocation. On this tenant, allocation was the gate in every run, not the user. If you see `Column is disabled: disposition`, read `oe_line.qty_allocated` before you suspect roles.

### Order line supplier and cancelling a line

The supplier of a sales order line is `supplier_id_by_item` on the Extended Info form (`TP_EXTDINFO` / `extd_info`), stored as `oe_line.supplier_id`. The `TP_ITEMS` / `items` grid has no supplier column; the form shows the grid's active row. Whether the field can be changed depends on the line's `disposition`. Verified on a test tenant, 26.1.6004.0 (December 2026), with a password login, on one unapproved order and lines that held no allocation; every save was read back from `oe_line`:

| Line state | Change | Result |
|---|---|---|
| New line, not yet saved, `disposition` `B` | `supplier_id_by_item` | HTTP 400 `Column is disabled: supplier_id_by_item` |
| Saved, `disposition` `B` | `supplier_id_by_item` | HTTP 400 `Column is disabled: supplier_id_by_item` |
| Saved `B` line, after `disposition` = `S` on the grid | `supplier_id_by_item` | **`Status: 1`**; saved with `disposition` `S` and the new `supplier_id` |
| Saved `S` line, after `disposition` = `D` on the grid | `supplier_id_by_item` | **`Status: 1`**; saved with `disposition` `D` and the new `supplier_id` |
| New line, after `disposition` = `S` or `D` on the grid | `supplier_id_by_item` | **`Status: 1`**; saved with that `disposition` and `supplier_id` |
| Open line (`B` or `S`) | `canceled_qty` on `extd_info` | HTTP 400 `Column is disabled: canceled_qty` |
| Open line (`B`, `S` or `D`) | `disposition` = `C` on the grid | **`Status: 1`**; saved with `disposition` `C`, `qty_canceled` = `qty_ordered`, `complete` `Y` |

- **Set the disposition first.** A backorder (`B`) line keeps the supplier P21 gave it. `S` (special order) and `D` (direct ship) lines accept another one. The runs sent the code values `S`, `D` and `C`.
- **A new line starts with the item's primary supplier at its source location** (the `inventory_supplier_x_loc` row with `primary_supplier` `Y`). In the runs the source location was also the order's sales location, the line had no stock to allocate, and it started as `B`.
- **`disposition` `C` cancels the line; `canceled_qty` cannot.** In the window the change to `C` fills `extd_info.canceled_qty` with the line quantity and puts `supplier_id_by_item` back to the primary supplier, so a line saved as `S` or `D` with another supplier shows the primary supplier in `oe_line.supplier_id` once it is cancelled. `oe_line.cancel_flag` and `delete_flag` stay `N`. The cancelled line keeps its row in the `items` grid, with `disposition` `C`.
- **One save can cancel a line and add its replacement.** This is the way to re-source a line and keep the old one on the order as cancelled. The steps are below.
- **A new grid row is not in `GET /v2/data` before the save.** After `POST /v2/row` the `items` datawindow returned only the saved rows, with `ActiveRow` one past the last of them. Read the new line from `extd_info`, which carries `oe_order_item_id`, `disposition`, `unit_quantity` and the supplier.
- **The PO cost prompt.** Each save that added a line (`B`, `S` or `D`) or changed a saved line to `S` or `D`, with no `po_cost` on that line, returned `Status: 3` with a `w_message`: *"The order line does not have a PO Cost specified. Proceed with accepting the order line item?"* `cb_1` (Yes) saved it. With `po_cost` set on the new line the save returned `Status: 1`, and so did a save that only cancelled a line. Every line in the runs had a unit price of 0.

Cancel a line and add its replacement in one save:

| Step | Call | Body |
|---|---|---|
| 1 | `POST {ui}/api/ui/interactive/sessions` | `{"ResponseWindowHandlingEnabled": true}` |
| 2 | `POST {ui}/api/ui/interactive/v2/window` | `{"ServiceName": "Order"}` |
| 3 | `PUT {ui}/api/ui/interactive/v2/change` | `quote` = `OFF`, then `order_no` = `1001234` on `TABPAGE_1` / `order` |
| 4 | `PUT {ui}/api/ui/interactive/v2/tab` | `{"WindowId": "{windowId}", "PageName": "TP_ITEMS"}` |
| 5 | `GET {ui}/api/ui/interactive/v2/data?id={windowId}` | find the row in `items` by `user_line_no` (`"001"`); cancelled lines are still rows |
| 6 | `PUT {ui}/api/ui/interactive/v2/row` | `{"WindowId": "{windowId}", "DatawindowName": "items", "Row": n}` (1-based) |
| 7 | `PUT {ui}/api/ui/interactive/v2/change` | `disposition` = `C` on `TP_ITEMS` / `items` |
| 8 | `POST {ui}/api/ui/interactive/v2/row` | `{"WindowId": "{windowId}", "DatawindowName": "items"}` (the new line) |
| 9 | `PUT {ui}/api/ui/interactive/v2/change` | `oe_order_item_id`, `unit_quantity`, `unit_price`, then `disposition` = `S` (or `D`), and optionally `po_cost`, on `TP_ITEMS` / `items` |
| 10 | `PUT {ui}/api/ui/interactive/v2/tab` | `{"WindowId": "{windowId}", "PageName": "TP_EXTDINFO"}` |
| 11 | `PUT {ui}/api/ui/interactive/v2/change` | `supplier_id_by_item` = `10051` on `TP_EXTDINFO` / `extd_info` |
| 12 | `PUT .../v2/tab` `TP_ITEMS`, then `PUT {ui}/api/ui/interactive/v2/data` | `"{windowId}"` (save) |
| 13 | `DELETE` the window and the session | — |

Result, read back from the tables after a run that cancelled line 1 and added line 2 as a special order with `po_cost` `8`:

- `oe_line` line 1: `disposition = 'C'`, `qty_canceled = 1` of `qty_ordered = 1`, `complete = 'Y'`, `cancel_flag = 'N'`, `supplier_id = 10050` (the primary supplier).
- `oe_line` line 2: `disposition = 'S'`, `supplier_id = 10051`, `po_cost = 8`, `complete = 'N'`.
- `oe_line_po`: no row for the order. The save creates no PO.

Not tested: a line that holds allocated stock (which [disables `disposition`](#changing-a-saved-line-to-direct-ship)), a line on a pick ticket or an invoice, a line linked to a PO or a transfer, an approved order, a supplier that is not one of the item's suppliers, and the Transaction API.

Complete Python and C# programs: [order-line-change-supplier](recipes/order-line-change-supplier.md). Repo script, dry run by default: [`order_line_change_supplier.py`](../examples/python/recipes/order_line_change_supplier.py).

> **Credit:** *@mrwuss* — found and verified on a test tenant, 26.1.6004.0, December 2026 ([#323](https://github.com/mrwuss/p21-api-documentation/issues/323)).

### Allocating, re-sourcing and deleting a saved line

Three more edits to a saved order line, made in the `Order` window after the order is loaded and the line is the active row of the `TP_ITEMS` / `items` grid. Verified on a test tenant, 26.1.6004.0 (December 2026), on an approved order with stock at the sales location; every save was read back from `oe_line` and `inv_loc`:

| Change | How | Result |
|---|---|---|
| Change the allocation | `allocated_qty` on `TP_EXTDINFO` / `extd_info` | Saved to `oe_line.qty_allocated`. A line left partly allocated saved `disposition` `B` |
| Source the line from another location while it holds stock | `source_loc_id` or `ship_loc_id` on `items` | HTTP 400 `Column is disabled: source_loc_id` (or `ship_loc_id`) |
| Source it from another location, after `allocated_qty` = `0` | `source_loc_id` on `items` | **`Status: 1`**; `disposition` turns `T` and `ship_loc_id` becomes disabled. Saved: new `source_loc_id`, `qty_allocated` 0, `disposition` `T`. No transfer and no `oe_line_po` row |
| Ship it from another location, after `allocated_qty` = `0` | `ship_loc_id` on `items` | A `w_message`: *"Update sales tax jurisdictions based on new ship location?"*. After Yes (`cb_1`), `disposition` is `T` and `source_loc_id` is disabled |
| Allocate a `T` line | `allocated_qty` on `extd_info` | `Status: 2`, *"The quantity allocated cannot be incremented manually for order based transfers."* |
| Cancel a `T` line | `disposition` = `C` on `items` | Saved `C` with `qty_canceled` = `qty_ordered`; `source_loc_id` went back to the order's source location; `cancel_flag` stayed `N` (as [above](#order-line-supplier-and-cancelling-a-line)) |
| Delete the line | `POST /v2/tools` with `ToolName` `m_deletelline` and `DatawindowName` `items` | A `w_message`: *"Do you want to delete the item from the order permanently?"*. After Yes (`cb_1`), the grid still lists the line until the save. Saved: `delete_flag` `Y`, `complete` `Y`, `qty_ordered` 0, `qty_allocated` 0, and `inv_loc.qty_allocated` released |

- **The first location change locks the other one.** Whichever of `source_loc_id` and `ship_loc_id` you change first, the line becomes a transfer line (`T`) and the other column turns disabled.
- **Re-sourcing creates no transfer.** The saved line waits for one. To create it from the order, see [Creating a Transfer from a Sales Order](#creating-a-transfer-from-a-sales-order).
- **`m_deletelline` needs the grid name.** It is one of the `items` grid's tools (`GET /v2/tools` with `dwName=items`), and it acts on the active row. The delete is a soft delete: the `oe_line` row stays, and OData returns it unless you filter on `delete_flag eq 'N'`.
- **The `items` grid's columns depend on the login.** A password login got 55 columns, `user_line_no` among them. A consumer-key token with a username (a different P21 user) got 38 columns and no `user_line_no`. Without it, a line is found by its position among the undeleted lines.

The allocation, re-source and delete rows ran with a password login and with a consumer-key token with a username. The ship-location and cancel rows ran with the consumer-key token.

Complete Python and C# programs: [order-line-allocate-source-delete](recipes/order-line-allocate-source-delete.md).

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — `m_deletelline` and its prompt, the allocation field, and the disabled location columns on an allocated line, from production work (November–December 2026). Re-verified here on 26.1.6004.0, where `ship_loc_id` on a saved, unallocated line was **accepted** (Alex saw it disabled on every saved line), and where the first location change disabling the other was found.

### Verified run

Driven end-to-end on a 26.1 play tenant (August 2026):

1. Order **1001236** created interactively — one line, `disposition = 'D'`, saved.
   - Setting `requested_date` fired the **date-cascade popup** (`Status: 3`) even on a brand-new order, exactly as documented below; the sequence stalls with `400`s on every later call until it is answered.
2. Re-opened, `c_create_po = 'ON'` → `Status: 1`, then `save()` → `Status: 3` with the wizard (`cb_finish` present in its tool list).
3. `cb_next` → page 2 carried PO **500102**.
4. `cb_finish` → closed.

Confirmed in the database: `po_hdr` 500102 with **`po_type = 'D'`, `approved = 'Y'`**, and an `oe_line_po` row linking order 1001236 line 1 ↔ PO 500102 line 1 with **`connection_type = 'P'`** — matching the reported shape field for field.

*(Flow and dead ends originally verified by [Alex Westemeier](https://github.com/AWestemeier) across two cycles; re-driven and confirmed independently here.)*

## Creating a Transfer from a Sales Order

A sales order line sourced from another location is filled by a transfer, and the Order window creates that transfer through a wizard, the way it creates a [direct-ship PO](#driving-an-in-window-wizard-direct-ship-po-generation). Verified on play 26.1.6004.0 (November 2026) on throwaway orders, each step read back over OData.

**1. Source the line from the other location at entry.** On `TP_ITEMS.items` set `source_loc_id` to the stocking location after `oe_order_item_id` and `unit_quantity`. The saved line gets `disposition` `T` and stays unallocated. A line sourced from the sales location (`disposition` `B`, backordered) opens no wizard and creates no transfer, even with the option below set.

**2. Approve the order.** The header option `TABPAGE_1.order.c_create_transfer` (*Create Transfer*, `ON`/`OFF`) is disabled while the order is unapproved: `GET /v2/window` reports `Enabled: false`, and setting it returns HTTP 400 *"Column is disabled: c_create_transfer"*. After `approved` = `ON` on the same window it is enabled.

**3. Set `c_create_transfer` = `ON` and save.** The save returns `Status: 3` and opens the wizard:

| Item | Value |
|---|---|
| Window | `w_auto_gen_xfers_in_oe_wzd` |
| Buttons | `cb_back`, `cb_next`, `cb_finish`, `cb_cancel`, `cb_help` |
| Page 1 | `create_xfer_from_oe_lines_detail`: one row per transfer line (`item_id`, `create_transfer` `Y`, `qty_requested`, `qty_to_allocate`, `qty_available`, `carrier_id`) |
| Page 2 (after `cb_next`) | `create_xfer_from_oe_result_listing_detail`: `source_loc_id` and the new `transfer_no` |

- **The transfer is created at `cb_next`**, approved, before you finish. `cb_cancel` is then refused (*"Button cb_cancel is not enabled"*), and a session that ends there still leaves the transfer behind. The same hazard as the [direct-ship wizard](#driving-an-in-window-wizard-direct-ship-po-generation).
- **`cb_finish` returned `Status: 1`** and closed the wizard with `savesucceeded`. A report of HTTP 400 at Finish through the API was not reproduced on this build.
- **A second order on the same route joined the same transfer.** With an open, unshipped transfer from the same source to the same destination already in place, the next wizard added its line to that transfer instead of creating a new one.

**4. Read the link.** The order line links to the transfer in [`oe_line_po`](02-OData-API.md#oe_line_po-filter-connection_type-join-on-both-keys-and-filter-delete_flag) with `connection_type` `T`, and `po_no` holds the **transfer number**. `transfer_hdr` shows `from_location_id` (the source), `to_location_id` (the sales location) and `approved` `Y`.

**The link blocks a cancel.** `cancel_flag` `ON` on the order returns *"A PO or transfer exists for item ITEM-ID. You cannot change the Cancel Flag."* (the same refusal as a [PO link](#po-line-links-to-backorders-production-order-components-and-sales-orders)). Deleting the transfer (`Transfer` service, `TABPAGE_1.tp_1_dw_1` keyed `transfer_no`, `delete_flag` `ON`) set the transfer's `delete_flag` to `Y` and every `oe_line_po` row on it to `Y`, and the cancel then passed.

> **A consumer-key token may not read `transfer_hdr`.** The programs below read it back with the token they wrote with; a consumer-key token whose OData allow-list leaves the table out gets HTTP 401 there ([why](00-Authentication.md#the-odata-allow-list-is-baked-into-the-token-and-these-tokens-never-expire)).

<!-- tabs -->

```python
"""Approve a sales order and create its transfer through the Order window's transfer wizard, then read the link back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
ORDER_NO = "1001234"                      # a saved order with a line sourced from another location
# ---------------------------------------------------------------------------

TAB, DW = "TABPAGE_1", "order"
WIZARD = "w_auto_gen_xfers_in_oe_wzd"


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


def checked(r: httpx.Response, what: str, allow: tuple = (None, 1)) -> dict:
    """Raise on an HTTP error or an unexpected Status; return the result."""
    if r.status_code >= 400:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
    result = r.json() if r.text else {}
    if result.get("Status") not in allow:
        raise RuntimeError(f"{what}: Status {result.get('Status')} {result.get('Messages')}")
    return result


def popup_id(result: dict) -> str | None:
    """The response window a call opened (Status 3, windowopened event)."""
    for event in result.get("Events") or []:
        if event.get("Name") == "windowopened":
            for item in event.get("Data") or []:
                if item.get("Key") == "windowid":
                    return item.get("Value")
    return None


def odata(client: httpx.Client, table: str, flt: str, select: str) -> list[dict]:
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}", params={"$filter": flt, "$select": select})
    r.raise_for_status()
    return r.json()["value"]


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    base = f"{ui_server}/api/ui/interactive"
    checked(client.post(f"{base}/sessions/", json={"ResponseWindowHandlingEnabled": True}), "start session")
    try:
        window = checked(client.post(f"{base}/v2/window", json={"ServiceName": "Order"}), "open")["WindowId"]
        try:
            def change(field: str, value: str) -> dict:
                return checked(client.put(f"{base}/v2/change", json={"WindowId": window, "List": [
                    {"TabName": TAB, "DatawindowName": DW, "FieldName": field, "Value": value}]}), f"set {field}")
            change("order_no", ORDER_NO)
            change("approved", "ON")             # c_create_transfer is disabled until the order is approved
            change("c_create_transfer", "ON")
            result = checked(client.put(f"{base}/v2/data", json=window), "save", allow=(1, 3))
            wizard = popup_id(result) if result.get("Status") == 3 else None
            if not wizard:
                raise RuntimeError("The save opened no wizard: no line is sourced from another location")
            name = client.get(f"{base}/v2/window", params={"id": wizard}).json()["Definition"]["Name"]
            if name != WIZARD:
                raise RuntimeError(f"Unexpected window {name}, not answered")
            # The transfer is created at cb_next; cb_cancel is disabled after it.
            checked(client.post(f"{base}/v2/tools", json={"WindowId": wizard, "ToolName": "cb_next"}), "cb_next")
            page2 = next(d for d in client.get(f"{base}/v2/data", params={"id": wizard}).json()
                         if d["Name"] == "create_xfer_from_oe_result_listing_detail")
            print("wizard page 2:", dict(zip(page2["Columns"], page2["Data"][0])))
            checked(client.post(f"{base}/v2/tools", json={"WindowId": wizard, "ToolName": "cb_finish"}), "cb_finish")
        finally:
            client.delete(f"{base}/v2/window", params={"id": window})
    finally:
        client.delete(f"{base}/sessions/")
    # The order line links to the transfer in oe_line_po, connection_type 'T'.
    for link in odata(client, "oe_line_po", f"order_number eq '{ORDER_NO}'",
                      "line_number,po_no,connection_type,quantity_on_po,delete_flag"):
        if link["connection_type"] != "T" or link["delete_flag"] == "Y":
            continue  # a PO link, or a link removed earlier
        print("oe_line_po:", link)
        print("transfer_hdr:", odata(client, "transfer_hdr", f"transfer_no eq {link['po_no']}",
                                     "transfer_no,from_location_id,to_location_id,approved,delete_flag"))
```

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string OrderNo = "1001234";                    // a saved order with a line sourced from another location
// ---------------------------------------------------------------------------

const string Wizard = "w_auto_gen_xfers_in_oe_wzd";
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

(await SendAsync(HttpMethod.Post, $"{api}/sessions/", new { ResponseWindowHandlingEnabled = true }, "start session")).Dispose();
try
{
    string window;
    using (var opened = await SendAsync(HttpMethod.Post, $"{api}/v2/window", new { ServiceName = "Order" }, "open"))
    {
        window = opened.RootElement.GetProperty("WindowId").GetString()!;
    }
    try
    {
        (await ChangeAsync(window, "order_no", OrderNo)).Dispose();
        (await ChangeAsync(window, "approved", "ON")).Dispose();          // c_create_transfer is disabled until approved
        (await ChangeAsync(window, "c_create_transfer", "ON")).Dispose();
        using var saved = await SendAsync(HttpMethod.Put, $"{api}/v2/data", window, "save", 1, 3);
        var wizard = saved.RootElement.GetProperty("Status").GetInt32() == 3 ? PopupId(saved.RootElement) : null;
        if (wizard is null)
        {
            throw new InvalidOperationException("The save opened no wizard: no line is sourced from another location");
        }
        using (var def = await SendAsync(HttpMethod.Get, $"{api}/v2/window?id={wizard}", null, "wizard"))
        {
            var name = def.RootElement.GetProperty("Definition").GetProperty("Name").GetString();
            if (name != Wizard)
            {
                throw new InvalidOperationException($"Unexpected window {name}, not answered");
            }
        }
        // The transfer is created at cb_next; cb_cancel is disabled after it.
        (await SendAsync(HttpMethod.Post, $"{api}/v2/tools", new { WindowId = wizard, ToolName = "cb_next" }, "cb_next")).Dispose();
        using (var page2 = await SendAsync(HttpMethod.Get, $"{api}/v2/data?id={wizard}", null, "page 2"))
        {
            var detail = page2.RootElement.EnumerateArray().First(d => d.GetProperty("Name").GetString() == "create_xfer_from_oe_result_listing_detail");
            Console.WriteLine($"wizard page 2: {detail.GetProperty("Columns")} {detail.GetProperty("Data")[0]}");
        }
        (await SendAsync(HttpMethod.Post, $"{api}/v2/tools", new { WindowId = wizard, ToolName = "cb_finish" }, "cb_finish")).Dispose();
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

// The order line links to the transfer in oe_line_po, connection_type 'T'.
foreach (var link in await ODataAsync(client, "oe_line_po", $"order_number eq '{OrderNo}'", "line_number,po_no,connection_type,quantity_on_po,delete_flag"))
{
    if (link.GetProperty("connection_type").GetString() != "T" || link.GetProperty("delete_flag").GetString() == "Y")
    {
        continue;  // a PO link, or a link removed earlier
    }
    Console.WriteLine($"oe_line_po: {link}");
    var transferNo = link.GetProperty("po_no").GetRawText();
    Console.WriteLine($"transfer_hdr: {string.Join(", ", await ODataAsync(client, "transfer_hdr", $"transfer_no eq {transferNo}", "transfer_no,from_location_id,to_location_id,approved,delete_flag"))}");
}

Task<JsonDocument> ChangeAsync(string windowId, string field, string value) =>
    SendAsync(HttpMethod.Put, $"{api}/v2/change", new
    {
        WindowId = windowId,
        List = new[] { new { TabName = "TABPAGE_1", DatawindowName = "order", FieldName = field, Value = value } },
    }, $"set {field}");

// Raise on an HTTP error or an unexpected Status; return the result.
async Task<JsonDocument> SendAsync(HttpMethod method, string url, object? body, string what, params int[] allowed)
{
    var ok = allowed.Length == 0 ? new[] { 1 } : allowed;
    using var q = new HttpRequestMessage(method, url);
    if (body is not null)
    {
        q.Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
    }
    using var r = await client.SendAsync(q);
    var text = await r.Content.ReadAsStringAsync();
    if (!r.IsSuccessStatusCode)
    {
        throw new InvalidOperationException($"{what}: HTTP {(int)r.StatusCode} {text[..Math.Min(300, text.Length)]}");
    }
    var doc = JsonDocument.Parse(string.IsNullOrEmpty(text) ? "{}" : text);
    if (doc.RootElement.ValueKind == JsonValueKind.Object && doc.RootElement.TryGetProperty("Status", out var s) &&
        s.ValueKind == JsonValueKind.Number && !ok.Contains(s.GetInt32()))
    {
        throw new InvalidOperationException($"{what}: Status {s} {doc.RootElement.GetProperty("Messages")}");
    }
    return doc;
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

static async Task<List<JsonElement>> ODataAsync(HttpClient c, string table, string filter, string select)
{
    using var r = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/{table}?$select={select}&$filter=" + Uri.EscapeDataString(filter));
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

Both programs ran on play 26.1.6004.0 as the password user, each against its own unapproved order with a `T` line: each approved the order, drove the wizard through `cb_finish` and read back the `T` link and the approved transfer. The transfer and the orders were deleted and cancelled afterwards.

*Verified by @mrwuss* ([#270](https://github.com/mrwuss/p21-api-documentation/issues/270)).

## PO Line Links to Backorders (Production Order Components and Sales Orders)

A PO line can be linked to the backorders it was bought for: production order components and sales order lines. The links are set in the PurchaseOrder window, on the PO line's **Backorders** tab:

| Item | Value |
|---|---|
| Window | `{"ServiceName": "PurchaseOrder"}`; load `TABPAGE_1.tp_1_dw_1.po_no` |
| PO line | `PUT /v2/tab` `TABPAGE_17`, then `PUT /v2/row` on `tp_17_dw_17` |
| Tab | `BACKORDERS`, datawindow `links_for_po` (one row per open backorder of the item at the location) |
| Columns | `c_ordertype` (`PR ORD` for a production order component, `REG` for a sales order line), `order_no`, `line_no`, `component_number`, `linked_qty`, `c_backordered_quantity`, `sum_linked_qty` |
| Editable | `linked_qty` only; select the row with `PUT /v2/row` first |
| Matching a row | `GET /v2/data` returns every value as text, and numbers can carry a decimal part; the programs below compare the part of `order_no` before any `.` |

Where the links are stored:

| Linked to | Table | Live row | Unlinked row |
|---|---|---|---|
| Production order component | `prod_ord_line_po` (`prod_order_number`, `line_number`, `component_number`, `po_number`, `po_line_number`, `quantity`, `connection_type` `P`) | `row_status_flag` `702` | the same row at `700` (back to `702` when you link again) |
| Sales order line | [`oe_line_po`](02-OData-API.md#oe_line_po-filter-connection_type-join-on-both-keys-and-filter-delete_flag) (`connection_type` `P`) | `delete_flag` `N` | `delete_flag` `Y`, `quantity_on_po` `0` |

Verified on play 26.1.6004.0 (November 2026) on throwaway records (a build-to-stock production order whose one component had no stock, a one-line PO for that component, and a sales order line for it), each step read back over OData:

| Step | Result |
|---|---|
| `linked_qty` 1 on the `PR ORD` row, save | `prod_ord_line_po` row, `quantity` 1, `702` |
| Production Order window, `TABPAGE_18.components`, `qty_per_assembly` lowered **or raised** | `Status: 2`, *"This component has linked PO or Transfer lines.  You can not edit this information."*; nothing changed |
| Sales order entered **unapproved** | not listed on the Backorders tab at all |
| The same order **approved** | listed as a `REG` row |
| `PR ORD` row to 0, then `REG` row to 1, save | component link at `700`, a new `oe_line_po` row; the component edit is then accepted |
| `cancel_flag` `ON` on that sales order | `Status: 2`, *"A PO or transfer exists for item ITEM-ID. You cannot change the Cancel Flag."* |
| Link moved back (`REG` 0, `PR ORD` 1), then the cancel | `oe_line_po` row `delete_flag` `Y`; the cancel passes |
| `cancel_flag` `ON` on an approved order whose line is linked to a **transfer** (`connection_type` `T`) | the same *"A PO or transfer exists..."* refusal; the cancel passed once the transfer was deleted |

What a reader trips on:

- **A linked component cannot be edited at all**, in either direction, while any part of a PO link is on it. Move the whole link off first, even when only part of it should move ([Moving part of a link off a component](#moving-part-of-a-link-off-a-component)).
- **To move a PO from a component to a sales order line, approve the order first.** An unapproved order is not on the Backorders tab, so there is no row to link to. An approved order on **credit hold** (`oe_hdr.validation_status` `Hold`) is not listed either.
- **An order holding a PO or transfer link cannot be cancelled.** Move the link back to where it came from, or unlink it, then cancel. A [transfer link](#creating-a-transfer-from-a-sales-order) gives the same message.
- **In one save, set the decrease before the increase.** A save whose rows add up to more than the PO line's quantity fails with *"The sum of the linked backorders is greater than the purchase quantity."* and *"Update was not successful."*, and writes nothing. The check is on the save: the over-quantity `linked_qty` change itself returns `Status: 1`.

### Moving part of a link off a component

A PO line of 4 is linked to a component; 1 should go to a sales order line, and the component should drop by 1. The component refuses the edit while **any** link is live on it, even with 3 of the 4 still linked and the new quantity covering allocated plus linked. Three saves do it:

1. PurchaseOrder window, Backorders tab, one save: the `PR ORD` row's `linked_qty` from 4 to 0, then the `REG` row's from 0 to 1.
2. Production Order window, `TABPAGE_18.components`: `qty_per_assembly` lowered, then save.
3. PurchaseOrder window again: the `PR ORD` row from 0 to 3.

Verified on play 26.1.6004.0 (November 2026) on throwaway records: a build-to-stock production order whose component (`qty_per_assembly` 5, no stock, so 0 allocated) was the item of a one-line PO of 4, and an approved sales order line of 1 for the same item. Each step read back over OData:

| Step | Result |
|---|---|
| `PR ORD` row 0 to 4, save | `prod_ord_line_po` row, `quantity` 4, `702` |
| Component `qty_per_assembly` 5 to 4 (still covers the 4 linked) | `Status: 2`, *"This component has linked PO or Transfer lines.  You can not edit this information."* |
| `REG` row 0 to 1 with `PR ORD` still at 4, save | the save fails, *"The sum of the linked backorders is greater than the purchase quantity."*; nothing written |
| `PR ORD` 4 to 3, then `REG` 0 to 1, save | `prod_ord_line_po` `quantity` 3, `702`; `oe_line_po` `quantity_on_po` 1 |
| Component 5 to 4 (3 linked) | the same refusal |
| Links back to 4 and 0, then step 1: `PR ORD` 4 to 0, `REG` 0 to 1, save | `prod_ord_line_po` row at `700`, its `quantity` still 4; `oe_line_po` `quantity_on_po` 1 |
| Step 2: component 5 to 4, save | `qty_per_assembly` and `qty_requested` 4 |
| Step 3: `PR ORD` 0 to 3, save | the same `prod_ord_line_po` row back at `702`, `quantity` 3; `oe_line_po` unchanged at 1 |

The step 2 save raised one `w_message`, *"Production Order N has the following uncosted components: ... Do you wish to continue?"* (the test component had no cost), answered Yes (`cb_1`). A second approved order whose customer was over its credit limit saved with `validation_status` `Hold` and was not listed on the Backorders tab at all; the step rows use an order that is not on hold.

The Python and C# programs at the end of this section make one PO save each, so steps 1 and 3 are two runs of them (`LINKS` set to the decrease, then the increase). [`07_po_link_partial_move.py`](../examples/python/interactive/07_po_link_partial_move.py) runs all three steps with the guards (the rest must fit the lowered component's quantity less what is allocated) and reads every step back; it ran on play 26.1.6004.0 against the records above, restored to 5 and 4 linked, and moved 1 to the order line.

### The same link through the Transaction API

On 26.1.6004.0 one `PurchaseOrder` POST sets `linked_qty` too, without a session. `Status: "New"` with an existing `po_no` selects that PO ([upsert semantics](03-Transaction-API.md#upsert-semantics-keyed-rows-insert-when-absent)); replace the payload's placeholders with your own PO, line and order. Verified on play (November 2026) on a throwaway PO line and an approved sales order line for the same item, `oe_line_po` read back after each POST:

| Element | Keys | Edits |
|---|---|---|
| `TABPAGE_1.tp_1_dw_1` | `["po_no"]` | `po_no` |
| `TABPAGE_17.tp_17_dw_17` | `["line_no"]` | `line_no` only |
| `BACKORDERS.links_for_po` | `["location_id", "order_no"]` (its `KeyFields`) | `location_id`, `order_no`, `linked_qty` |

| Sent | Result |
|---|---|
| `linked_qty` `1` | `Succeeded: 1`; an `oe_line_po` row, `quantity_on_po` 1, `connection_type` `P` |
| `linked_qty` `0` | `Succeeded: 1`; the row goes to `delete_flag` `Y`, `quantity_on_po` 0 |
| `item_id` on the `TABPAGE_17` row as well | `Failed: 1`, `Column is disabled: item_id`: select the PO line by `line_no` alone |
| An `order_no` that is not a backorder on that line | `Failed: 1`, `Column is disabled: location_id`; the message names a key column, not the missing backorder |

Only a sales-order link was run this way; the production-order component row (`PR ORD`) and moving a link between two rows in one POST were exercised through the window only. The rules in the table above (approve first, a linked order cannot be cancelled) come from the same records. Payload: [`po-backorder-link.json`](../examples/payloads/json/po-backorder-link.json).

<!-- tabs -->

```python
"""Set how much of a PO line is linked to each backorder (PurchaseOrder window, Backorders tab), then read the links back."""
import re

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = "500100"
PO_LINE = 1                               # row on the Items tab
# (order type shown on the tab, order number, linked quantity). "PR ORD" is a
# production order component, "REG" a sales order line. Set the decrease
# before the increase: a save that links more than the PO line's quantity fails.
LINKS = [("PR ORD", "1000123", "0"), ("REG", "1001234", "1")]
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


def checked(r: httpx.Response, what: str) -> dict:
    """Raise on an HTTP error or a Status other than 1; return the result."""
    if r.status_code >= 400:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
    result = r.json() if r.text else {}
    if result.get("Status") not in (None, 1):
        raise RuntimeError(f"{what}: Status {result.get('Status')} {result.get('Messages')}")
    return result


def links(client: httpx.Client) -> dict:
    """The PO line's links in both link tables, over OData."""
    out = {}
    for table, cols in (("prod_ord_line_po", "prod_order_number,component_number,quantity,row_status_flag"),
                        ("oe_line_po", "order_number,line_number,quantity_on_po,delete_flag")):
        po_col = "po_number" if table == "prod_ord_line_po" else "po_no"
        line_col = "po_line_number"
        r = client.get(f"{BASE_URL}/odataservice/odata/table/{table}",
                       params={"$filter": f"{po_col} eq {PO_NO} and {line_col} eq {PO_LINE}", "$select": cols})
        r.raise_for_status()
        out[table] = r.json()["value"]
    return out


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    base = f"{ui_server}/api/ui/interactive"
    print("before:", links(client))
    checked(client.post(f"{base}/sessions/", json={"ResponseWindowHandlingEnabled": True}), "start session")
    try:
        window = checked(client.post(f"{base}/v2/window", json={"ServiceName": "PurchaseOrder"}), "open")["WindowId"]
        try:
            def change(tab: str, dw: str, field: str, value: str) -> dict:
                return checked(client.put(f"{base}/v2/change", json={"WindowId": window, "List": [
                    {"TabName": tab, "DatawindowName": dw, "FieldName": field, "Value": value}]}),
                    f"set {field}")
            change("TABPAGE_1", "tp_1_dw_1", "po_no", PO_NO)
            checked(client.put(f"{base}/v2/tab", json={"WindowId": window, "PageName": "TABPAGE_17"}), "Items tab")
            checked(client.put(f"{base}/v2/row", json={"WindowId": window, "DatawindowName": "tp_17_dw_17",
                                                       "Row": PO_LINE}), "select PO line")
            checked(client.put(f"{base}/v2/tab", json={"WindowId": window, "PageName": "BACKORDERS"}), "Backorders tab")
            for order_type, order_no, qty in LINKS:
                r = client.get(f"{base}/v2/data", params={"id": window})
                r.raise_for_status()
                grid = next((d for d in r.json() if d["Name"] == "links_for_po"), None)
                if grid is None:
                    raise RuntimeError("The Backorders grid is not on the page")
                cols = grid["Columns"]
                # An unapproved sales order is not listed here at all.
                row = next((i for i, r in enumerate(grid["Data"], 1)
                            if r[cols.index("c_ordertype")] == order_type and r[cols.index("order_no")].split(".")[0] == order_no),
                           None)
                if row is None:
                    raise RuntimeError(f"{order_type} {order_no} is not a backorder on this PO line")
                checked(client.put(f"{base}/v2/row", json={"WindowId": window, "DatawindowName": "links_for_po",
                                                           "Row": row}), "select backorder")
                change("BACKORDERS", "links_for_po", "linked_qty", qty)
            checked(client.put(f"{base}/v2/data", json=window), "save")
        finally:
            client.delete(f"{base}/v2/window", params={"id": window})
    finally:
        client.delete(f"{base}/sessions/")
    print("after: ", links(client))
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
const int PoLine = 1;                                // row on the Items tab
// order type shown on the tab : order number : linked quantity, comma-separated.
// "PR ORD" is a production order component, "REG" a sales order line.
// Set the decrease before the increase: a save that links more than the PO
// line's quantity fails.
const string Links = "PR ORD:1000123:0,REG:1001234:1";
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
var api = $"{uiServer}/api/ui/interactive";

Console.WriteLine($"before: {await LinksAsync(client)}");
(await SendAsync(HttpMethod.Post, $"{api}/sessions/", new { ResponseWindowHandlingEnabled = true }, "start session")).Dispose();
try
{
    string window;
    using (var opened = await SendAsync(HttpMethod.Post, $"{api}/v2/window", new { ServiceName = "PurchaseOrder" }, "open"))
    {
        window = opened.RootElement.GetProperty("WindowId").GetString()!;
    }
    try
    {
        (await ChangeAsync(window, "TABPAGE_1", "tp_1_dw_1", "po_no", PoNo)).Dispose();
        (await SendAsync(HttpMethod.Put, $"{api}/v2/tab", new { WindowId = window, PageName = "TABPAGE_17" }, "Items tab")).Dispose();
        (await SendAsync(HttpMethod.Put, $"{api}/v2/row", new { WindowId = window, DatawindowName = "tp_17_dw_17", Row = PoLine }, "select PO line")).Dispose();
        (await SendAsync(HttpMethod.Put, $"{api}/v2/tab", new { WindowId = window, PageName = "BACKORDERS" }, "Backorders tab")).Dispose();
        foreach (var spec in Links.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            var p = spec.Split(':');
            var (orderType, orderNo, qty) = (p[0], p[1], p[2]);
            using var data = await SendAsync(HttpMethod.Get, $"{api}/v2/data?id={window}", null, "read grid");
            var grid = data.RootElement.EnumerateArray().First(d => d.GetProperty("Name").GetString() == "links_for_po");
            var cols = grid.GetProperty("Columns").EnumerateArray().Select(c => c.GetString()).ToList();
            int typeCol = cols.IndexOf("c_ordertype"), orderCol = cols.IndexOf("order_no");
            // An unapproved sales order is not listed here at all.
            var row = grid.GetProperty("Data").EnumerateArray()
                .Select((r, i) => (r, i: i + 1))
                .FirstOrDefault(x => x.r[typeCol].GetString() == orderType && x.r[orderCol].GetString()!.Split('.')[0] == orderNo).i;
            if (row == 0)
            {
                throw new InvalidOperationException($"{orderType} {orderNo} is not a backorder on this PO line");
            }
            (await SendAsync(HttpMethod.Put, $"{api}/v2/row", new { WindowId = window, DatawindowName = "links_for_po", Row = row }, "select backorder")).Dispose();
            (await ChangeAsync(window, "BACKORDERS", "links_for_po", "linked_qty", qty)).Dispose();
        }
        (await SendAsync(HttpMethod.Put, $"{api}/v2/data", window, "save")).Dispose();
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
Console.WriteLine($"after:  {await LinksAsync(client)}");

Task<JsonDocument> ChangeAsync(string windowId, string tab, string dw, string field, string value) =>
    SendAsync(HttpMethod.Put, $"{api}/v2/change", new
    {
        WindowId = windowId,
        List = new[] { new { TabName = tab, DatawindowName = dw, FieldName = field, Value = value } },
    }, $"set {field}");

// Raise on an HTTP error or a Status other than 1; return the result.
async Task<JsonDocument> SendAsync(HttpMethod method, string url, object? body, string what)
{
    using var q = new HttpRequestMessage(method, url);
    if (body is not null)
    {
        q.Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
    }
    using var r = await client.SendAsync(q);
    var text = await r.Content.ReadAsStringAsync();
    if (!r.IsSuccessStatusCode)
    {
        throw new InvalidOperationException($"{what}: HTTP {(int)r.StatusCode} {text[..Math.Min(300, text.Length)]}");
    }
    var doc = JsonDocument.Parse(string.IsNullOrEmpty(text) ? "{}" : text);
    if (doc.RootElement.ValueKind == JsonValueKind.Object && doc.RootElement.TryGetProperty("Status", out var s) &&
        s.ValueKind == JsonValueKind.Number && s.GetInt32() != 1)
    {
        throw new InvalidOperationException($"{what}: Status {s} {doc.RootElement.GetProperty("Messages")}");
    }
    return doc;
}

// The PO line's links in both link tables, over OData.
static async Task<string> LinksAsync(HttpClient c)
{
    var parts = new List<string>();
    foreach (var (table, poCol, cols) in new[]
    {
        ("prod_ord_line_po", "po_number", "prod_order_number,component_number,quantity,row_status_flag"),
        ("oe_line_po", "po_no", "order_number,line_number,quantity_on_po,delete_flag"),
    })
    {
        using var r = await c.GetAsync($"{BaseUrl}/odataservice/odata/table/{table}?$select={cols}&$filter=" +
            Uri.EscapeDataString($"{poCol} eq {PoNo} and po_line_number eq {PoLine}"));
        r.EnsureSuccessStatusCode();
        using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
        parts.Add($"{table}={d.RootElement.GetProperty("value")}");
    }
    return string.Join(" ", parts);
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

Both programs ran on play 26.1.6004.0 against a second set of throwaway records: Python linked the PO line to the component, then moved it to the approved sales order line; C#, with `Links` set to the reverse (`REG` to 0, `PR ORD` to 1), moved it back. Afterwards the order was cancelled, the PO line unlinked, the PO deleted and the production order cancelled.

*Verified by @mrwuss* ([#269](https://github.com/mrwuss/p21-api-documentation/issues/269), partial move [#317](https://github.com/mrwuss/p21-api-documentation/issues/317)).

## PurchaseOrder Notes: Repeat Adds, Line Endings, the Grid and Completed POs

Five behaviors of the [PurchaseOrder notepad](#purchaseorder-notepad-writes-header-vs-line) that a caller has to handle. Verified on a test tenant, 26.1.6004.0 (November 2026), on header notes (`po_hdr_notepad`, PO Notes tab `TABPAGE_7`, grid `tp_7_dw_7`), every result read back over OData:

- **Adding a note is not idempotent.** Two adds with a byte-identical `topic` and `note` made two notes, each with its own `note_id`. P21 checks neither field for duplicates, so a retry after a timeout or an unclear answer adds the note again. Read the record's live notes first and add only when the same topic and text are not there, as the program below does.
- **Line breaks are stored as CRLF.** A `note` sent with `\n` came back from OData with `\r\n`. Normalize line endings before you compare a stored note with the text you sent.
- **The grid lists the newest note first and leaves deleted notes out.** With two notes on the PO, row 1 was the newer `note_id`. After that note was deleted, the grid held one row, and `PUT /v2/row` with `Row` `2` answered HTTP 400 `{"ErrorMessage": "Invalid row"}`. Find the row by reading the grid's own `note_id` column, never by counting the notes OData returns.
- **Deleting is a soft delete.** Select the row, run `cb_edit` (`Status: 3`, the Notepad Entry popup opens on that note), set `delete_flag` `Y` on the popup's `_dw_hdr`, run `cb_ok`, and save. The row stays in `po_hdr_notepad` with `delete_flag` `Y`.
- **A completed PO refuses notes.** On a PO with `po_hdr.complete` `Y`, the add tool, the popup and `cb_ok` all worked, and the save answered `{"Status": 2, "Messages": []}`, with no message and no note written. The Transaction API's message for the same refusal on a header edit is *"Save is not enabled."* ([03 § Editing a Completed PO](03-Transaction-API.md#purchaseorder-service-editing-a-completed-po)).

A note read immediately after the save, about 0.3 s later, was already on OData in both attempts. An integration has seen a new note missing for about a third of a second, so a read-back that retries once or twice costs little. Which table each kind of note lives in: [02 § Where notes live](02-OData-API.md#where-notes-live).

<!-- tabs -->

```python
"""Add a PO header note only if the same live note is not already there: P21 accepts duplicates."""
import re
import time

import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
PO_NO = "1000123"                         # an open PO (a completed PO refuses notes)
TOPIC = "SUPPLIER CONFIRMED"              # po_hdr_notepad.topic, 30 characters at most
NOTE_TEXT = "Ship date confirmed by phone.\nTracking to follow."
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


def same_text(a: str, b: str) -> bool:
    """P21 stores line breaks as CRLF, so compare with line endings normalized."""
    return a.replace("\r\n", "\n").strip() == b.replace("\r\n", "\n").strip()


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    client.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
    ui = client.get(f"{BASE_URL}/api/ui/router/v1/?urlType=external").json()["Url"].rstrip("/")
    api = f"{ui}/api/ui/interactive"

    def live_notes() -> list[dict]:
        r = client.get(f"{BASE_URL}/odataservice/odata/table/po_hdr_notepad", params={
            "$select": "note_id,topic,note",
            "$filter": f"po_no eq {PO_NO} and delete_flag eq 'N'"})
        r.raise_for_status()
        return r.json()["value"]

    # 1. A second identical add makes a second note, so look first.
    existing = [n for n in live_notes() if n["topic"] == TOPIC and same_text(n["note"] or "", NOTE_TEXT)]
    if existing:
        print(f"already there: note {existing[0]['note_id']}; nothing added")
        raise SystemExit(0)

    def call(method: str, path: str, body: object = None) -> dict:
        r = client.request(method, f"{api}{path}", json=body)
        r.raise_for_status()
        return r.json()

    def popup_id(result: dict) -> str:
        for event in result.get("Events") or []:
            if event.get("Name") == "windowopened":
                for kv in event.get("Data") or []:
                    if str(kv.get("Key", "")).lower() == "windowid":
                        return kv["Value"]
        raise RuntimeError(f"no popup opened: {result}")

    # 2. Add it through the PurchaseOrder window's Notepad Entry popup.
    call("POST", "/sessions", {"ResponseWindowHandlingEnabled": True})
    wid = None
    try:
        opened = call("POST", "/v2/window", {"ServiceName": "PurchaseOrder"})
        wid = opened.get("WindowId") or opened.get("Id")
        loaded = call("PUT", "/v2/change", {"WindowId": wid, "List": [
            {"TabName": "TABPAGE_1", "DatawindowName": "tp_1_dw_1", "FieldName": "po_no", "Value": PO_NO}]})
        if loaded.get("Status") != 1:
            raise RuntimeError(f"load {PO_NO}: {loaded}")
        call("PUT", "/v2/tab", {"WindowId": wid, "PageName": "TABPAGE_7"})
        popup = popup_id(call("POST", "/v2/tools", {"WindowId": wid, "ToolName": "cb_add", "ToolText": "Add Note"}))
        call("PUT", "/v2/change", {"WindowId": popup, "List": [
            {"TabName": None, "DatawindowName": "_dw_hdr", "FieldName": "topic", "Value": TOPIC},
            {"TabName": None, "DatawindowName": "_dw_hdr", "FieldName": "note", "Value": NOTE_TEXT}]})
        call("POST", "/v2/tools", {"WindowId": popup, "ToolName": "cb_select_all", "ToolText": "Select All"})
        call("POST", "/v2/tools", {"WindowId": popup, "ToolName": "cb_ok", "ToolText": "OK"})
        saved = call("PUT", "/v2/data", wid)
        # A completed PO answers Status 2 with no message and writes nothing.
        if saved.get("Status") != 1:
            raise RuntimeError(f"save refused: {saved}")
    finally:
        if wid:
            call("DELETE", f"/v2/window?id={wid}")
        client.delete(f"{api}/sessions")

    # 3. Read it back; a new note can take a moment to appear on OData.
    for _ in range(3):
        added = [n for n in live_notes() if n["topic"] == TOPIC and same_text(n["note"] or "", NOTE_TEXT)]
        if added:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("saved, but the note is not on OData")
    print(f"added note {added[0]['note_id']}; stored text {added[0]['note']!r}")
```

```csharp
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

// Add a PO header note only if the same live note is not already there: P21 accepts duplicates.
// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string PoNo = "1000123";                       // an open PO (a completed PO refuses notes)
const string Topic = "SUPPLIER CONFIRMED";           // po_hdr_notepad.topic, 30 characters at most
const string NoteText = "Ship date confirmed by phone.\nTracking to follow.";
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
var router = JsonNode.Parse(await client.GetStringAsync($"{BaseUrl}/api/ui/router/v1/?urlType=external"))!;
var api = $"{router["Url"]!.GetValue<string>().TrimEnd('/')}/api/ui/interactive";

// 1. A second identical add makes a second note, so look first.
var existing = (await LiveNotes()).FirstOrDefault(Matches);
if (existing is not null)
{
    Console.WriteLine($"already there: note {existing["note_id"]}; nothing added");
    return;
}

// 2. Add it through the PurchaseOrder window's Notepad Entry popup.
await Call(HttpMethod.Post, "/sessions", new { ResponseWindowHandlingEnabled = true });
string? wid = null;
try
{
    var opened = await Call(HttpMethod.Post, "/v2/window", new { ServiceName = "PurchaseOrder" });
    wid = (opened["WindowId"] ?? opened["Id"])!.GetValue<string>();
    var loaded = await Call(HttpMethod.Put, "/v2/change", new { WindowId = wid, List = new[] {
        new { TabName = "TABPAGE_1", DatawindowName = "tp_1_dw_1", FieldName = "po_no", Value = PoNo } } });
    if (loaded["Status"]?.GetValue<int>() != 1)
    {
        throw new InvalidOperationException($"load {PoNo}: {loaded.ToJsonString()}");
    }
    await Call(HttpMethod.Put, "/v2/tab", new { WindowId = wid, PageName = "TABPAGE_7" });
    var popup = PopupId(await Call(HttpMethod.Post, "/v2/tools", new { WindowId = wid, ToolName = "cb_add", ToolText = "Add Note" }));
    await Call(HttpMethod.Put, "/v2/change", new { WindowId = popup, List = new[] {
        new { TabName = (string?)null, DatawindowName = "_dw_hdr", FieldName = "topic", Value = Topic },
        new { TabName = (string?)null, DatawindowName = "_dw_hdr", FieldName = "note", Value = NoteText } } });
    await Call(HttpMethod.Post, "/v2/tools", new { WindowId = popup, ToolName = "cb_select_all", ToolText = "Select All" });
    await Call(HttpMethod.Post, "/v2/tools", new { WindowId = popup, ToolName = "cb_ok", ToolText = "OK" });
    var saved = await Call(HttpMethod.Put, "/v2/data", wid);
    // A completed PO answers Status 2 with no message and writes nothing.
    if (saved["Status"]?.GetValue<int>() != 1)
    {
        throw new InvalidOperationException($"save refused: {saved.ToJsonString()}");
    }
}
finally
{
    if (wid is not null)
    {
        await Call(HttpMethod.Delete, $"/v2/window?id={wid}");
    }
    await client.DeleteAsync($"{api}/sessions");
}

// 3. Read it back; a new note can take a moment to appear on OData.
JsonNode? added = null;
for (var attempt = 0; attempt < 3 && added is null; attempt++)
{
    added = (await LiveNotes()).FirstOrDefault(Matches);
    if (added is null)
    {
        await Task.Delay(500);
    }
}
if (added is null)
{
    throw new InvalidOperationException("saved, but the note is not on OData");
}
Console.WriteLine($"added note {added["note_id"]}; stored text {JsonSerializer.Serialize(added["note"]!.GetValue<string>())}");

bool Matches(JsonNode? n) =>
    n is not null && n["topic"]?.GetValue<string>() == Topic && SameText(n["note"]?.GetValue<string>() ?? "", NoteText);

// P21 stores line breaks as CRLF, so compare with line endings normalized.
static bool SameText(string a, string b) =>
    a.Replace("\r\n", "\n").Trim() == b.Replace("\r\n", "\n").Trim();

async Task<JsonArray> LiveNotes()
{
    var url = $"{BaseUrl}/odataservice/odata/table/po_hdr_notepad?$select=note_id,topic,note&$filter=" +
              Uri.EscapeDataString($"po_no eq {PoNo} and delete_flag eq 'N'");
    return JsonNode.Parse(await client.GetStringAsync(url))!["value"]!.AsArray();
}

async Task<JsonNode> Call(HttpMethod method, string path, object? body = null)
{
    using var request = new HttpRequestMessage(method, $"{api}{path}");
    if (body is not null)
    {
        request.Content = JsonContent.Create(body, body.GetType());
    }
    using var r = await client.SendAsync(request);
    r.EnsureSuccessStatusCode();
    return JsonNode.Parse(await r.Content.ReadAsStringAsync())!;
}

static string PopupId(JsonNode result) =>
    result["Events"]?.AsArray()
        .Where(e => e?["Name"]?.GetValue<string>() == "windowopened")
        .SelectMany(e => e!["Data"]!.AsArray())
        .FirstOrDefault(kv => kv?["Key"]?.GetValue<string>().Equals("windowid", StringComparison.OrdinalIgnoreCase) == true)?["Value"]?.GetValue<string>()
    ?? throw new InvalidOperationException($"no popup opened: {result.ToJsonString()}");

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

Both programs ran on a test tenant on 26.1.6004.0 against an open PO: each added its note when it was absent, and each reported *already there* for a note the other had added. The test notes were then soft-deleted through `cb_edit`.

> **Credit:** *@mrwuss* — leads from an integration, verified on a test tenant, November 2026 ([#299](https://github.com/mrwuss/p21-api-documentation/issues/299)).

## Sales Order Notepad Writes (Header vs Line)

The **Order window has the same two notepad surfaces** as PurchaseOrder, drivable with the same Notepad Entry popup mechanics ([above](#the-notepad-entry-popup)) — verified end-to-end on 26.1 (August 2026), both notes confirmed in the database. This matters doubly because the Transaction API's note surface on `Order` is **entirely closed** ([03 § Limitations](03-Transaction-API.md#limitations)): this is the working path.

| | Header note | Line note |
|---|---|---|
| **Table** | `oe_hdr_notepad` | `oe_line_notepad` |
| **Tab (`PageName`)** | `HDR_NOTE` | `LINE_NOTE` |
| **Add tool** | `hdr_note&&cb_addnote` | `line_note&&cb_addnote` |
| **Before the tool** | nothing extra | select the target line row first |

Two Order-window differences from the PurchaseOrder recipe:

- **Tool names are namespaced** — `{datawindow}&&{button}` (`hdr_note&&cb_addnote`), not the bare `cb_add`/`cb_add_line` of the PO window. Same silent-misfile warning applies: both tools are labelled "Add Note".
- **The tool list is tab-scoped and accumulates.** `GET /v2/tools` right after loading the order does **not** list the note tools — they appear only once their tab has been selected (the list grows as tabs are visited). Select the tab first, then look for the tool; a missing tool usually means a missing tab-select, not a missing feature.

Verified sequence (session created with `"ResponseWindowHandlingEnabled": true`):

1. Open `{"ServiceName": "Order"}`, load the order (`TabName: "TABPAGE_1"`, `DatawindowName: "order"`, `order_no`). Mandatory customer notes surface as `Messages` text on this load — they do not block it.
2. **Header note:** select the tab — `PUT /v2/tab` `{"PageName": "HDR_NOTE"}` — then run `hdr_note&&cb_addnote`. Returns `Status: 3` with the Notepad Entry popup's window ID in the `windowopened` event.
3. **Line note instead:** select the items tab (`PageName: "TP_ITEMS"`), pick the row — `PUT /v2/row` `{"DatawindowName": "items", "Row": 2}` — then select `LINE_NOTE` and run `line_note&&cb_addnote`. The note attaches to the selected row's line (confirmed: `oe_line_notepad.line_no = 2`).
4. Complete the popup exactly as in the [PO recipe](#the-notepad-entry-popup): `topic`/`note` on `_dw_hdr` with `TabName: null` and the **popup's** window ID, then `cb_select_all`, `cb_ok`.
5. Save (`PUT /v2/data`, bare window-GUID body) — `savesucceeded` — and read back.

> **Read notes back through OData, not `/transaction/get`.** The Transaction API read of the same order returns the header note in `HDR_NOTE.hdr_note`, but the **line note never appears** in `LINE_NOTE.line_note` (the element comes back empty). Query the tables directly:
>
> ```http
> GET /odataservice/odata/table/oe_hdr_notepad?$filter=order_no eq '1001237'
> GET /odataservice/odata/table/oe_line_notepad?$filter=order_no eq '1001237'
> ```

## Production Order Notes (Header)

The **ProductionOrder window uses the same Notepad Entry popup** as the Order and PurchaseOrder windows, and for the same reason: its note grid is display-only, so the popup is the editor. Verified end-to-end on 26.1.5940.0 (August 2026) — note written, read back from `Prophet21.dbo.note`.

Production-order notes land in the generic `note` table rather than a `*_notepad` table of their own:

| | Value |
|---|---|
| **Table** | `note` |
| **`note_type_cd`** | `2758` (production order header) |
| **`document_uid`** | the `prod_order_number` |
| **Tab (`PageName`)** | `PROD_ORDER_HDR_NOTE_TAB` |
| **Add / edit tools** | `prod_order_hdr_note_tab&&cb_addnote` / `...&&cb_editnote` |
| **Popup datawindow** | `_dw_hdr` — `topic`, `note`, `notepad_class_id`, `mandatory`, activation/expiration dates |

Verified sequence (session created with `"ResponseWindowHandlingEnabled": true`):

1. Open `{"ServiceName": "ProductionOrder"}` and load the order — `TabName: "TABPAGE_1"`, `DatawindowName: "tp_1_dw_1"`, `prod_order_number`.
2. `PUT /v2/tab` `{"PageName": "PROD_ORDER_HDR_NOTE_TAB"}`.
3. `POST /v2/tools` `{"ToolName": "prod_order_hdr_note_tab&&cb_addnote"}` — returns `Status: 3` with the popup's window ID in the `windowopened` event.
4. `PUT /v2/change` against the **popup's** window ID: `DatawindowName: "_dw_hdr"`, `TabName: null`, fields `topic` and `note`.
5. `POST /v2/tools` `{"ToolName": "cb_ok"}` on the popup, then save the main window (`PUT /v2/data`, bare window-GUID body).
6. Read back over OData: `note?$filter=document_uid eq {prod_order_number} and note_type_cd eq 2758`.

To **edit** an existing note, select its row in the grid first (`PUT /v2/row` on `prod_order_hdr_note_tab`) and run `...&&cb_editnote` instead; the popup opens on that note.

Three things worth knowing before you drive it:

- **Omit `ResponseWindowHandlingEnabled` and the tool call fails outright** with HTTP 400 `Unexpected response window: Notepad Entry Window. Window class: w_notepad_response_lite` — the popup is not handed back, so there is nothing to fill.
- **The display area is pre-selected.** Unlike the [standalone notepad windows](#standalone-notepad-windows-itemcustomersupplier), which force an area choice, the production-order popup opens with its area already picked and `notepad_class_id` left NULL — the note saves without touching either.
- **Attribution is the calling user.** `note.created_by` is whichever account holds the token, so a service account writes every note under its own name. Put the real user in the `topic` if you need it recorded.

**The window carries four note grids, not one.** `GET /v2/tools?windowId=` (a bare JSON array on this build) lists an add/edit pair for each:

| Datawindow prefix | Notes it edits |
|---|---|
| `prod_order_hdr_note_tab` | production order header |
| `processnotestabpage` | process |
| `processpolinenote_tabpage` | process PO line |
| `routenotestabpage` | route |

Only the header pair is verified here; the other three follow the same `{datawindow}&&cb_addnote` shape.

> **Transaction API cannot substitute.** The same grid is closed to `/transaction`: without `IgnoreDisabled` it refuses with `Column is disabled: note` (or `topic`), and **with** the flag it returns `Succeeded: 1` while writing nothing — see [Breaking Changes entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing).

## Inventory Return Notes, and the Lock After Shipping

An inventory return (a return to a supplier) carries header notes and line notes, entered through the same [Notepad Entry popup](#the-notepad-entry-popup) as the Order and PurchaseOrder windows. The Interactive API writes them while the return is open. **Once the return ships, the `InventoryReturn` window can no longer save, and one of its save paths reports success while writing nothing.** Verified on play 26.1.6004.0 (November 2026), every result read back from the database.

| | Header note | Line note |
|---|---|---|
| **Table** | `inventory_return_hdr_notepad` | `inventory_return_line_notepad` |
| **Keyed by** | `inventory_return_hdr_uid` | `inventory_return_line_uid` |
| **Tab (`PageName`)** | `HDR_NOTE` | `LINE_NOTE` |
| **Add / edit tools** | `hdr_note&&cb_addnote` / `hdr_note&&cb_editnote` | `line_note&&cb_addnote` / `line_note&&cb_editnote` |
| **Before the tool** | nothing extra | select the line's row on `LIST` / `list` |

The display areas of each note are rows in `note_area`, as for the other notepads. The three windows of the [return cycle](03-Transaction-API.md#inventory-returns-create-ship-and-vouch-partial-vouchers-key-on-line_number) (`InventoryReturn`, `InventoryReturnShipping`, `ConvertInventoryReturnToVoucher`) all carry the same two note tabs.

Verified sequence on `InventoryReturn` (session created with `"ResponseWindowHandlingEnabled": true`):

1. Open `{"ServiceName": "InventoryReturn"}` and load the return: `TabName: "FORM"`, `DatawindowName: "form"`, `return_number`.
2. **Header note:** `PUT /v2/tab` `{"PageName": "HDR_NOTE"}`, then `POST /v2/tools` `{"ToolName": "hdr_note&&cb_addnote"}`. It returns `Status: 3` with the popup's window ID in the `windowopened` event.
3. **Line note instead:** select `LIST`, pick the row with `PUT /v2/row` `{"DatawindowName": "list", "Row": 2}`, then select `LINE_NOTE` and run `line_note&&cb_addnote`. The `list` grid has no line number column; row N is the Nth line.
4. In the popup (`w_notepad_response_lite`), set `topic` (30 characters) and `note` on `_dw_hdr` with `TabName: null` and the **popup's** window ID. The area for the window you are in is already selected (`Inventory Return Entry`); `cb_select_all` adds the other three (`Inventory Return Shipping`, `Convert Return to Credit Voucher`, `Print Returns and Packing Lists`). Run `cb_ok`.
5. Save with `PUT /v2/data` (bare window-GUID body). The response carries `keygenerated` for the notepad row and `savesucceeded` with `__return_number`.
6. Read back over OData: the header for its `inventory_return_hdr_uid`, then the notepad table.

```http
GET /odataservice/odata/table/inventory_return_hdr?$filter=return_number eq 7000200
GET /odataservice/odata/table/inventory_return_hdr_notepad?$filter=inventory_return_hdr_uid eq {uid}
```

Runnable: [`inventory_return_note.py note`](../examples/python/recipes/inventory_return_note.py). It reads the status first and refuses a shipped return.

### What each status allows

`inventory_return_hdr.row_status_flag` decides everything. One return was created for the test and walked through the cycle, with a header and a line note attempted at each step; `973` and `975` were run on other returns.

| Status | `InventoryReturn` window, `PUT /v2/data` | Result in the database |
|---|---|---|
| `971` Unapproved | `Status: 1`, `savesucceeded` | header and line note saved |
| `972` Approved | `Status: 1`, `savesucceeded` | header and line note saved |
| `973` Printed | `Status: 1`, `savesucceeded` | header and line note saved |
| `974` Shipped | `{"Status": 2, "Events": [], "Messages": []}` | nothing written |
| `975` Vouched | `{"Status": 2, "Events": [], "Messages": []}` | nothing written |

On a shipped or vouched return everything up to the save still works: the tab selects, the add tool opens the popup, `cb_ok` stages the row in the grid with a new `note_id`. Editing an existing note (`hdr_note&&cb_editnote`) on a shipped return behaves the same way. Only the save fails, and it gives no reason.

> **Do not save a shipped or vouched return with the `Quick.Save` tool.** `POST /v2/tools` `{"ToolName": "Quick.Save"}` on the same window, with the note staged, returns `Status: 1` and a `savesucceeded` event carrying the return number, and **writes nothing**. The web client's own call, `POST {ui}/ui/full/v2/window/tools` with `Quick.Save`, returns `Success: true`, `State: "Normal"` and `savesucceeded`, and also writes nothing. On an open return the same tool does save. `PUT /v2/data` is the call that tells the truth here. (Both calls run on a shipped and on a vouched return.)

Nothing in the Interactive API marks the locked state before the save: `GET /v2/tools` lists the same tools, `Quick.Save` and the four note tools included, for an open, a shipped and a vouched return. The signal exists only on the [`ui/full` surface](#the-uifull-surface-the-web-clients-own-rest-api), where loading a shipped or vouched return emits a `toolenabled` event with `tool_id` `Quick.Save` and `tool_enabled` `false`; its Add Note and Edit Note buttons stay `Enabled: true`. **Read `row_status_flag` over OData before you start**, and treat `974` and `975` as closed to this window.

The other routes, same tenant, same day:

| Route | Open return (`973`) | Shipped (`974`) or vouched (`975`) |
|---|---|---|
| `/transaction`, `InventoryReturn`, `HDR_NOTE.hdr_note` or `LINE_NOTE.line_note` | `Column is disabled: topic` | `Column is disabled: topic` |
| The same with `IgnoreDisabled: true` | `Succeeded: 1`, **nothing written** ([entry 8](14-Breaking-Changes.md#8-ignoredisabled-true-reports-success-on-writes-that-write-nothing)) | `Save is not enabled.` |
| `/transaction` edit of an existing note keyed `note_id`, `IgnoreDisabled: true` | not run | `Save is not enabled.` (shipped) |
| `POST /api/v2/commands` (open, load, `hdr_note&&cb_addnote`, popup fields, `cb_ok`, save) | HTTP 204, empty body, nothing written | HTTP 204, empty body, nothing written |
| `InventoryReturnShipping` window | return loads | `Enter a valid ID or leave ID blank.` |

`Save is not enabled.` is the only response that names the cause.

### The one write after shipping: a note saved with the voucher

`ConvertInventoryReturnToVoucher` turns its `HDR_NOTE` and `LINE_NOTE` tabs on when a **shipped** return is loaded (`tabpageenabled` events on the load), with the same four tools. A note added there is saved by the save that creates the voucher, and only by that save:

- With `invoice_no`, `invoice_date` and `invoice_amount_display` set and the line vouched, a header note and a line note added through the popup were both written (`savesucceeded`), and the return moved to `975`. The popup opens with `Convert Return to Credit Voucher` selected.
- With `c_vouch_all` set `OFF` and no line vouched, the save fails `There are no line items to post.` and the staged note is not written.
- A vouched return does not load: `Enter a valid ID or leave ID blank.`, and the note tabs stay disabled.

So a note can ride along when the credit is vouched. Between shipping and the voucher there is no note write.

### A task linked to the return stays writable

For a running record on a return that has shipped (what the supplier found, when a repaired part is due back), write a **task linked to the transaction**. The `Task` service (Task Maintenance, table `activity_trans`) takes a transaction type and number, and it does not open the return, so the return's status does not matter. Created against a shipped and against a vouched return, then updated:

```json
POST /api/v2/transaction
{
  "Name": "Task",
  "UseCodeValues": false,
  "Transactions": [{"Status": "New", "DataElements": [{
    "Name": "FORM.form", "Type": "Form", "Keys": [],
    "Rows": [{"Edits": [
      {"Name": "subject",             "Value": "Return 7000200 status"},
      {"Name": "activity_id",         "Value": "FOLLOW UP"},
      {"Name": "link_type_cd",        "Value": "Supplier"},
      {"Name": "link_id",             "Value": "99001"},
      {"Name": "transaction_type_cd", "Value": "Inventory Return"},
      {"Name": "transaction_no",      "Value": "7000200"},
      {"Name": "comments",            "Value": "Supplier is evaluating the part."}
    ], "RelativeDateEdits": []}]
  }]}]
}
```

- The new `activity_trans_no` comes back on `FORM.form`. The row stores `transaction_type_cd` `987` (Inventory Return), `transaction_no` as the return number, `link_type_cd` `216` (Supplier).
- **Do not send `company_id`.** It fails `Column is disabled: company_id`; the row saves with it NULL.
- `activity_id` must be an activity that exists on your tenant.
- `transaction_type_cd` accepts `Inventory Return`, `Manufacturer Rep Order`, `None`, `Opportunity`, `Order`, `Purchase Order`, `Quote`, `Requisition PO`, `RMA`, `Service Order`, `Service Quote`, `Task` and `Vendor RFQ` (labels, `UseCodeValues: false`). Only `Inventory Return` was run here.
- **Update** with `Keys: ["activity_trans_no"]` and the number in `Edits`: `comments` replaces the text, `completed_flag` `ON` completes the task. `assigned_to_id` defaults to the calling user.
- **More people:** add rows to `TABPAGE_TASKAUXILIARYASSIGNEE.tabpage_taskauxiliaryassignee` (keyed `assigned_to_id`). Making an auxiliary assignee the main assignee fails *"This user is already listed in the auxiliary assignees for the Task."*
- **Over OData `activity_trans_no` is a string.** `$filter=activity_trans_no eq 5001` is a 404; quote it: `activity_trans_no eq '5001'`.

Payload: [`task-linked-to-inventory-return.json`](../examples/payloads/json/task-linked-to-inventory-return.json). Runnable: [`inventory_return_note.py task`](../examples/python/recipes/inventory_return_note.py).

### An open task prompts on load, and blocks an API load

P21 shows the link to people. When a user who is the task's assignee or an auxiliary assignee loads the return, and the task is not completed, the window opens a `w_message` (caption `Epicor Prophet 21 - Startup`): *"You have tasks associated with this transaction. Would you like to view them?"* Yes (`cb_1`) opens the task (`w_contact_edit_to_do_uiserver_response`, titled `Edit Task: {number}`) with its comments; No is `cb_2`.

The same prompt reaches the API:

- An Interactive load of that return (`PUT /v2/change` on `return_number`) returns **`Status: 3`** with the `w_message` in a `windowopened` event. [Answer it](#worked-example-w_message-save-changes-before-closing) with `cb_2` before you go on.
- On `ui/full` the load returns `Success: false`, `State: "Blocked"` with the same event.
- A user who is not an assignee gets no prompt, and nobody gets one once the task is completed. Assigning the task to another user removed the prompt for the caller; adding the caller as an auxiliary assignee brought it back; completing the task removed it.

An integration that loads returns under the same account that owns open tasks on them must expect `Status: 3` on the load. The prompt was observed through the Interactive API and the web client's `ui/full` calls; the other transaction types were not tested for it.

## Standalone Notepad Windows (Item/Customer/Supplier)

The standalone notepad services (`ItemNotepad`, `CustomerNotepad`, `SupplierNotepad`, `VendorNotepad`) are **closed to the Transaction API** — their mandatory "where does this note display" area selector is a drag-and-drop control ([03 § Limitations](03-Transaction-API.md#limitations)). The Interactive API opens them: **the same picker is exposed as ordinary button tools** — `cb_select`, `cb_selectall`, `cb_deselect`, `cb_deselectall`, present in the tool list from the moment the window opens.

Verified end-to-end on `ItemNotepad` (26.1, August 2026; note confirmed in the `note` table):

1. Open `{"ServiceName": "ItemNotepad"}` (session with `ResponseWindowHandlingEnabled: true`).
2. Fill the header on `TabName: "TABPAGE_1"`, `DatawindowName: "tp_1_dw_1"` — `inv_mast_item_id`, `topic`, `note` (plus `mandatory`, activation/expiration dates as needed).
3. Select the areas tab (`PageName: "TABPAGE_17"`) and run **`cb_selectall`** (`POST /v2/tools`) — this selects **every** area the note can display in. To pick a single area, select its row in the Available Areas grid (`tp_17_dw_dragdrop`) first and run `cb_select` (not separately verified).
4. Save (`PUT /v2/data`, bare window-GUID body) — `savesucceeded`.

`CustomerNotepad` / `SupplierNotepad` / `VendorNotepad` publish the identical element shape (header form + `TABPAGE_17` area pair) and the same tools; only the header key field differs (`customer_id` / `supplier_id` / `vendor_id`; `CustomerNotepad` also takes `company_id`). The save's `savesucceeded` event carries the new note's ID as `__note_id`.

Where the note lands, read back on play 26.1.5950.0:

| Service | Table | Key back to the record |
|---|---|---|
| `ItemNotepad` | `note` (`note_uid` = the note ID, `note_type_cd` = `1807`) | `document_uid` = `inv_mast_uid` |
| `CustomerNotepad` | `customer_notepad` | `company_id`, `customer_id` |
| `SupplierNotepad` | `supplier_notepad` | `supplier_id` |

The selected areas are rows in `note_area` (`note_id`, `area`, `delete_flag`) for all three.

Field-level notes from the item, supplier and customer notepads:

- **`mandatory` takes `Y`/`N` interactively** but `ON`/`OFF` through the Transaction API.
- **`notepad_class` takes the class description**, not its code (the code fails *Invalid notepad_class value*).
- **The `TIMESTAMP` tabs cannot be selected by name.** Two tabs share the name, and selecting it fails *"Multiple tabs have a name..."*. They hold audit columns only; skip them.
- Header fields of an existing note (`topic`, `note`, `mandatory`, dates) are editable through the Transaction API keyed on `note_id`; the areas are not.
- **A note displays only while `row_status_flag` is Active and `expiration_date` is today or later.** Match both when you look for "the note P21 shows" — superseded notes are often end-dated rather than deleted.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — add-with-areas plus a Transaction API edit verified on play for all three notepads, September 2026. **Re-run here** on play 26.1.5950.0, 2026-10-10 (scratch test, throwaway item, customer and supplier): for each of `ItemNotepad`, `CustomerNotepad` and `SupplierNotepad`, an Interactive add with `cb_selectall` saved, and a Transaction API edit keyed on `note_id` (`topic`, `note`, `mandatory` = `ON`) returned `Succeeded: 1` and read back changed (`mandatory` stored `Y`), with the `note_area` rows unchanged. Not re-run: single-area `cb_select`, `notepad_class`, the `TIMESTAMP` tab refusal, and `VendorNotepad`.

## Creating an Item in the Item Window

On 26.1.6004.0 the Transaction API [creates an item in one `Item` POST](03-Transaction-API.md#creating-a-new-item-in-one-item-post); on 26.1.5950.0 the forum payload it is built from failed on the Units of Measure tab. The Interactive `Item` window can create one too, because it sequences the tabs the way the UI does. The usual route is still the [Inventory REST create](11-Inventory-REST-API.md#minimum-create-payload); use this one when you need the window's own defaults and prompts.

1. Typing a new `item_id` on `TABPAGE_1.tp_1_dw_1` returns **`Status: 2` with `tabpageenabled` events** — that is "new item" mode, not an error. Set `item_desc` and the discount groups.
2. `TABPAGE_2.tp_2_dw_2`, row 1 (it already exists; `add_row` is refused): `unit_id`, then **all four** of `default_sales_unit`, `sales_pricing_unit`, `default_purchasing_unit`, `purchase_pricing_unit` = `ON`. Leave one out and the save is refused.
3. `TABPAGE_17.invloclist`, row 1: `location_id`, `stockable`.
4. `TABPAGE_18.inv_loc_detail`: `product_group_id` — answer **Yes** (`cb_1`) to the *"set the GL accounts for product group?"* prompt — then the discount groups, tax group and `track_bins`.
5. `TABPAGE_6.tp_6_dw_6`, row 1: `supplier_id`, `division_id`.
6. `SUPPLIER_X_LOCATION.supplier_x_location`, row 1: fill `location_id` (and supplier). Visiting the tab creates a blank row that the save otherwise rejects.
7. Save.

- **One location per session.** Add the remaining locations afterwards through the Transaction `Item` service — one POST per location, `IgnoreDisabled: true`, with `TABPAGE_17.invloclist`, `TABPAGE_18.inv_loc_detail` and a keyed [location supplier row](03-Transaction-API.md#adding-a-location-supplier-row-the-prerequisite-insert).
- **The Units of Measure grid can be locked for your role by a web-client screen version.** A DynaChange screen version built in the web client's Version Manager can disable every field of `TABPAGE_2.tp_2_dw_2`, and it applies to the API session too. Before you start, run [the check query](#check-for-a-web-screen-version-on-the-grid) and compare its roles with the API user's role; step 2 cannot work if a locking version is assigned to it.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — verified on production, September 2026 (two items created end to end).

**Not reproduced on play 26.1.5950.0 (October 2026), so there is no runnable example.** Step 1 behaved as described (`Status: 2` with `tabpageenabled` events, then `item_desc` and both discount groups, `sales_discount_group_id` / `purchase_discount_group_id`, accepted). Step 2 failed: every change on `TABPAGE_2.tp_2_dw_2` (`unit_id`, `unit_size`, the four unit flags) returned **HTTP 400 `Column is disabled: unit_id`**, for a password user and for a consumer-key user alike, and the save then failed *"A Default Sales Unit, Sales Pricing Unit, Default Purchasing Unit And Purchase Pricing Unit Must Each Be Specified."* Both users run in a role that is assigned a locking web screen version (see [below](#the-locked-units-of-measure-grid-a-web-screen-version)). Locations, product group (with the GL prompt answered Yes), supplier and location-supplier steps were accepted, so steps 3–6 are unverified only because the save never got past step 2. No item was created.

### The locked Units of Measure grid: a web screen version

On the test tenant the Interactive `Item` window's Units of Measure grid is read-only because of a **web-client DynaChange screen version** on the grid's datawindow, `w_inventory_sheet.tab_1.TABPAGE_2.tp_2_dw_2.d_inventory_item_unit`. The version sets `IsDisabled` on the grid's fields and is assigned to several roles, including `ALL`. `ALL` is an ordinary role that a user holds through `users.role_uid`, like any other, not a wildcard for every user. The Interactive API applies it to the session exactly as the web client does.

**This is not a classic screen version.** Web-client screen versions are built in the web client's **Version Manager** (**Application > DynaChange Organizer > Version Manager**) and stored in three tables that the classic versions don't use:

| Table | What it holds |
|---|---|
| `design` | One row per version: `design_uid`, `name`, `description`, `location` (the full datawindow path), `design_type` `S` |
| `modification` | The version's property changes, one row per `object_name` (column) and `property_name`, for example `IsDisabled` = `true` |
| `assignment` | Who gets the version: one row per role (`assignment_type` `1`, `role_uid`) or user (`assignee`) |

Each web version also has a `custom_objects` row of type `W` that points at its `design_uid`. The classic screen versions (`custom_objects` type `R`) and the DynaChange field-security tables `dc_security` / `dc_security_detail` never show it, so a check of those tables finds nothing.

What the window reports:

- **All 11 fields** of `TABPAGE_2.tp_2_dw_2` come back `Enabled: false` in `GET /v2/window`: `unit_id`, `unit_description`, `unit_size`, the four unit flags, `base_unit_flag`, `base_unit_is_item_uom`, `delete_flag` and `unit_of_measure`. `PUT /v2/change` on `unit_id` or `unit_size` returns HTTP 400 `Column is disabled`. The locking version carries `IsDisabled` for nine of them, every field except `unit_description` and `unit_of_measure`; why those two are disabled is not established.
- **The lock is the same for a new item and an existing one**, because the version applies to the datawindow, not to the record.
- **There is no tool to add a unit.** `GET /v2/tools` with `dwName=tp_2_dw_2` lists only the standard menu. In the web client the same grid shows no add-row button: the window design it loads (`POST {ui}/ui/full/v2/window/page/design`) has `"AddRow": false` on `tp_2_dw_2` and `IsDisabled: true` on the unit fields.
- [SQL Information](recipes/window-sql-information.md) on `unit_id` reports an ordinary editable column (`char(8)`, update table `item_uom`, window `w_inventory_sheet`), because the base datawindow is not what disables it.

#### Fix

Use either route:

1. **Create the item as a user whose role is not assigned a locking version.** On the test tenant a second version on the same datawindow changes only tab order and leaves the grid editable; a user in one of its roles, or in a role with no version on the grid, can enter units. Note that a version can also be assigned to a user directly, so check both the user's role and the user ID. This route follows from the version assignments and was not run through the API on the test tenant.
2. **Use the [Inventory REST create](11-Inventory-REST-API.md#minimum-create-payload).** It doesn't open the `Item` window, so no screen version applies.

Don't remove or reassign a version that other users depend on to make an API call work; the version is a deliberate restriction for those roles.

#### Check for a web screen version on the grid

Run this read-only query against the P21 database. It lists every web screen version on the datawindow, each property it changes and each role or user it is assigned to. Change the `LIKE` pattern to check another window's datawindow.

```sql
SELECT d.design_uid, d.name, d.description,
       m.object_name, m.property_name, m.property_value,
       a.assignment_type, a.assignee, r.role
FROM design d WITH (NOLOCK)
JOIN modification m WITH (NOLOCK) ON m.design_uid = d.design_uid
LEFT JOIN assignment a WITH (NOLOCK) ON a.design_uid = d.design_uid
LEFT JOIN roles r WITH (NOLOCK) ON r.role_uid = a.role_uid
WHERE d.location LIKE '%tp_2_dw_2.d_inventory_item_unit'
  AND m.property_name = 'IsDisabled'
ORDER BY d.design_uid, a.assignee, m.object_name;
```

A version that returns `IsDisabled` = `true` rows and is assigned to the API user's role is the lock. To find that role, read `users.role_uid` for the API user and join it to `roles`. To see every property a version changes, drop the `property_name` filter. To check one column across all windows, filter on `m.object_name` instead of `d.location`.

> **Verified** on play 26.1.5950.0, 2026-10-17 ([#216](https://github.com/mrwuss/p21-api-documentation/issues/216), [#218](https://github.com/mrwuss/p21-api-documentation/issues/218)): the grid's `Enabled` flags, the `Column is disabled` responses and the tools listing for an unsaved new item and for an existing item (never saved); a read-only capture of the web client opening the same item, which shows the same lock; and the `design`, `modification` and `assignment` rows above, read with the check query. Production has the same version with the same assignments (read-only read, same day), which suggests the September 2026 production run in the credit above used a user whose role is not assigned the locking version; that run's user role was not recorded, so this is not confirmed. — *@mrwuss*

## Adding a Document Link in the Item Window

Item links — the **Document Links** tab — cannot be added through the Transaction API: the `Item` and `Assembly` services both expose `DOCUMENT_LINK.document_link`, and both refuse `link_name` with `Column is disabled`. The Interactive `Item` window adds them the way the client does:

1. Change `item_id` on `TABPAGE_1`, select the `DOCUMENT_LINK` tab.
2. Run `m_addlink` **with `DatawindowName: "document_link"`** — it is a datawindow-level tool, listed only by `GET /v2/tools?windowId=…&dwName=document_link`. It opens the tabless *Document Link* dialog (`w_inventory_sheet`, datawindow `_dw_link`, area lists `source` and `target`).
3. Set `link_path`, `link_name`, `outside_use_flag`, `mandatory_flag` on `_dw_link`. Add display areas: `cb_selectall` for every area, or, per area, select its row in `source` with `POST {ui_server}/ui/full/v2/data/select` and run `cb_select`. `cb_ok` closes the dialog.
4. Save the `Item` window. Only the save writes `document_link` and its `document_link_area` rows.

Assemblies and kits use the same item link: the Assembly window's Document Links tab only views links (`m_viewlink`) and shows the ones whose display areas include Assembly Maintenance (`1302`). A single display area needs a *selected* `source` row before `cb_select` is enabled. The Interactive API cannot select one — `PUT /v2/row` only moves the current row, and `PUT /v2/rows/selected` returns an empty HTTP 500 — but the web client's `POST {ui_server}/ui/full/v2/data/select` (`{"WindowId": dialog, "DatawindowName": "source", "TabPageName": null, "RowsToSelect": [n], "ActiveRowSpecification": "*"}`, `n` 1-based) does, on the Interactive-opened dialog, with the API token. Full recipe, both languages, with the file upload and the pick-ticket area: [recipes/item-document-links](recipes/item-document-links.md). *(play 26.1.5950.0, 2026-10-17 — [#200](https://github.com/mrwuss/p21-api-documentation/issues/200))*

## Customer Window: Adding a Price Library

A customer's price libraries are a grid on the Customer window's Sales Pricing tab. The window's service name is **`Customer`** (not `CustomerMaintenance`); its tabs are named `TABPAGE_1`, `TABPAGE_2`, and so on, and the price-library grid is **`TABPAGE_7.tp_7_dw_price_library`**.

| Column | Notes |
|---|---|
| `price_library_id` | The library's **ID string** as users see it, not the integer `price_library_uid` |
| `description` | Filled in by P21 when you set `price_library_id` |
| `row_status_flag` | Active (`704`) for a live row |
| `sequence_number` | Precedence — `1` is checked first. **Not kept as sent** (see below) |

To add a library:

1. Open `{"ServiceName": "Customer"}`.
2. Load the customer: `TabName: "TABPAGE_1"`, `DatawindowName: "tp_1_dw_1"`, `FieldName: "customer_id"`, `Value: "CUST-100"` — sent as a string; use your customer's ID.
3. Change to `TABPAGE_7` and `add_row` on `tp_7_dw_price_library`.
4. Set `price_library_id` on the new row (`TabName: "TABPAGE_7"`, `DatawindowName: "tp_7_dw_price_library"`).
5. Save, then read the rows back — see [Verifying Writes](#verifying-writes-dont-trust-save-status-alone).

### P21 renumbers `sequence_number` on save

Whatever `sequence_number` you set is discarded. On save, P21 renumbers the grid by insertion order, so a new row always lands last (`N+1`). Selecting an existing row and changing its sequence is overridden the same way. If the new library must be checked before the existing ones, add it through the window first — the window writes the row's audit and default columns — and then set the order **after** the save.

The grid's backing table is `price_library_x_cust_x_cmpy` (`price_lib_x_cust_x_cmpy_uid`, `company_id`, `customer_id`, `price_library_uid`, `sequence_number`, `row_status_flag`, audit columns). No API path that was tried keeps the order, so the post-save fix is SQL. A unique constraint on `customer_id` + `sequence_number` means you swap in three steps:

```sql
-- Move the new row to sequence 1 and the old first row to 2.
UPDATE price_library_x_cust_x_cmpy SET sequence_number = -1 WHERE price_lib_x_cust_x_cmpy_uid = ?;  -- old first row
UPDATE price_library_x_cust_x_cmpy SET sequence_number =  1 WHERE price_lib_x_cust_x_cmpy_uid = ?;  -- new row
UPDATE price_library_x_cust_x_cmpy SET sequence_number =  2 WHERE price_lib_x_cust_x_cmpy_uid = ?;  -- old first row
```

Set `date_last_modified` and `last_maintained_by` in the same statements if you track them. A direct SQL write is unsupported by Epicor and leaves no application-level audit record: test it on a non-production tenant first, log the before-image yourself, and read the sequence back afterwards.

> **Credit:** *@mrwuss* — verified on production 26.1, May 2026 ([#181](https://github.com/mrwuss/p21-api-documentation/issues/181)).

#### Re-tested on play 26.1.5950.0: the order of the two edits decides the sequence

A re-run on play (October 2026, a throwaway customer, the steps above) did **not** reproduce "whatever you set is discarded" for a **new** row. What landed depended on the order of the edits on the new row:

| Edits on the new row, in order | Saved `sequence_number` |
|---|---|
| `price_library_id` only | Last (`N+1`) |
| `price_library_id`, then `sequence_number = 1` | **1** — every existing row moved down one |
| `price_library_id`, then `sequence_number = 2` (of 3) | **2** — the rows from 2 on moved down one |
| `sequence_number = 1`, then `price_library_id` | 2, not 1 |
| **Existing** row selected with `PUT /v2/row`, `sequence_number` changed from 3 to 1 | **1** — the rows above it moved down one |
| **Existing** row selected with `PUT /v2/row`, `sequence_number` changed from 1 to 3 | **3** — the rows below it moved up one |

Removing a row (select it with `PUT /v2/row`, then `row_status_flag` = `Delete`, save) **physically deleted** the `price_library_x_cust_x_cmpy` row and renumbered the remaining rows from 1. The two existing-row rows of the table are a scratch test on play 26.1.5950.0, 2026-10-10, on a throwaway customer with three libraries: the window renumbered the grid as soon as the change landed, and the save kept that order. Both contradict *"Selecting an existing row and changing its sequence is overridden the same way"* above for this build. The production result above may differ by build or by edit order; if your run gives the order you need, the SQL fix is unnecessary. Read the sequence back either way.

A new customer created through the Transaction `Customer` service came with one library row already on it (a tenant default), so check the grid before you add.

**Runnable example:** [`customer_price_library.py`](../examples/python/recipes/customer_price_library.py) and `examples/csharp/Recipes/CustomerPriceLibrary.cs` (Recipes menu 31) add a library (`price_library_id`, then an optional `sequence_number`) or remove one, then read every row's sequence back over OData. Python and C# examples run on play 26.1.5950.0, 2026-10-10, add and remove, with the read-back results in the table above.

## UDT Maintenance Windows (Edit a UDT Row Through Its Window)

A user-defined table can have a **generated maintenance window**, and the Interactive API drives it like any other window. It is a second write path beside the [UDT Service](13-UDT-Service-API.md): insert, update by Row ID, and delete, with the window's own checks and audit columns. For a plain update or delete, the UDT Service's [`{"rowuid": N}` condition](13-UDT-Service-API.md#update) is one stateless call and is the simpler choice; the window is the route when you want the same behaviour as a user editing the row.

### The window exists only after you create it

User Defined Table Maintenance (`{"Title": "User Defined Table Maintenance"}`, tab `TP_TABLEDETAILS`, datawindow `tp_tabledetails`) creates it. Load the table by `table_name`, set `create_maintenance_window` to `Y` (this enables the next two fields), set `module` to a module label such as `System Administration`, set `window_name`, and save. The save returns `Status: 1` with *"The maintenance window has been successfully created. To see the maintenance window, users currently logged in should quit the application and log in again."* A new Interactive session opened the window straight away.

The save adds a `frame_menu` row: `class_name` `m_udt_{name}`, `stringparm` `w_udt_data_maint`, `stringparm_addtl` the table (`udt_{name}`), `text_label` the window name, `frame_name` the module's frame (`m_sysadmin_frame`), `service_name` NULL. Without that row the table has no window to open.

### Open it by `Title`

The window has no service name, so it opens by its menu label, the `window_name` you gave it:

```http
POST /api/ui/interactive/v2/window
{"Title": "Example Table Maintenance"}
```

| Body | Result |
|---|---|
| `{"Title": "<window name>"}` | 200, window `w_udt_data_maint` |
| `{"Name": "w_udt_data_maint"}` | 400 `Cannot open window w_udt_data_maint because is not available or user <API_USER> does not have permission.` |
| `{"Title": ...}` for a table with no maintenance window | 400, the same message with a blank window name |

The [Open Window caveat](#2-open-window) says to prefer `ServiceName`. This window has none, so `Title` is the only route.

### Window structure

| Item | Value |
|---|---|
| Window | `w_udt_data_maint` |
| Tab | `TP_USERDEFINEDTABLE` |
| Datawindow | `tp_userdefinedtable` (one form) |
| Row key | `udt_{name}_uid`, labelled **Row ID** |
| Columns | every UDT column, plus `delete_row` (`Y`/`N`) and the audit columns `date_created`, `created_by`, `date_last_modified`, `last_maintained_by` |

### What each operation does

Every call is a `PUT /v2/change` on `TP_USERDEFINEDTABLE` / `tp_userdefinedtable`, then `PUT /v2/data` (the bare window-ID string) to save:

| Operation | Calls | Result |
|---|---|---|
| Insert | fresh window, set the columns, no Row ID, save | `Status: 1`, events `savesucceeded`, `dwcontentchanged`; the row gets the next `udt_{name}_uid` |
| Update | set `udt_{name}_uid`, set the column, save | the Row ID load is `Status: 1` and fills the form; the save is `Status: 1`, `savesucceeded`; `last_maintained_by` is the API user |
| Unknown Row ID | set `udt_{name}_uid` to a missing value | `Status: 2`, *"Enter a valid ID or leave ID blank."*, and a blank form |
| Delete | load the Row ID, set `delete_row` to `Y`, save | `Status: 1` with *"Update was successful."*; no confirmation dialog; the row is gone on read-back |

Each save took tens of milliseconds once the window was open. The contributor also reports that an insert enforces non-nullable columns (*"Required value missing for ..."*); the test table here had no non-nullable column, so that was not re-tested.

<!-- tabs -->

#### Python

```python
"""Update or delete one UDT row through its maintenance window (Interactive API), then read it back."""
import re
import httpx

# ---- EDIT THESE -----------------------------------------------------------
BASE_URL = "https://play.example.com"   # your P21 server
USERNAME = "api_user"
PASSWORD = "api_pass"
VERIFY_SSL = False                        # True once you trust the cert chain
WINDOW_TITLE = "Example Table Maintenance"  # the UDT window's menu label
TABLE = "udt_example"                     # the UDT, for the OData read-back
ROW_ID = "5"                              # the row's udt_{name}_uid ("Row ID")
COLUMN = "status"                         # column to change
VALUE = "done"                            # new value
DELETE_ROW = False                        # True deletes the row instead
# ---------------------------------------------------------------------------

TAB, DW = "TP_USERDEFINEDTABLE", "tp_userdefinedtable"
PK = f"{TABLE}_uid"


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


def checked(r: httpx.Response, what: str) -> dict:
    """Raise on an HTTP error or on Status 2 (Failure); return the result."""
    if r.status_code >= 400:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
    result = r.json() if r.text else {}
    if result.get("Status") == 2:
        raise RuntimeError(f"{what}: {result.get('Messages')}")
    return result


def change(client, base, window_id, field, value) -> dict:
    return checked(client.put(f"{base}/v2/change", json={
        "WindowId": window_id,
        "List": [{"TabName": TAB, "DatawindowName": DW,
                  "FieldName": field, "Value": value}],
    }), f"set {field}")


with httpx.Client(verify=VERIFY_SSL, timeout=120, follow_redirects=True) as client:
    token = get_token(client)
    ui_server = get_ui_server(client, token)
    client.headers.update({"Authorization": f"Bearer {token}",
                           "Accept": "application/json"})
    base = f"{ui_server}/api/ui/interactive"
    checked(client.post(f"{base}/sessions/",
                        json={"ResponseWindowHandlingEnabled": True}), "start session")
    try:
        # The window has no service name: open it by its menu label.
        window_id = checked(client.post(f"{base}/v2/window",
                                        json={"Title": WINDOW_TITLE}),
                            "open window")["WindowId"]
        try:
            # Loading the Row ID fills the form; an unknown ID is Status 2,
            # "Enter a valid ID or leave ID blank."
            change(client, base, window_id, PK, ROW_ID)
            if DELETE_ROW:
                change(client, base, window_id, "delete_row", "Y")
            else:
                change(client, base, window_id, COLUMN, VALUE)
            saved = checked(client.put(f"{base}/v2/data", json=window_id), "save")
            print("save:", saved.get("Status"), saved.get("Messages"))
        finally:
            client.delete(f"{base}/v2/window", params={"id": window_id})
    finally:
        client.delete(f"{base}/sessions/")

    # A save that reports Status 1 can still write nothing: read the row back.
    r = client.get(f"{BASE_URL}/odataservice/odata/table/{TABLE}",
                   params={"$filter": f"{PK} eq {ROW_ID}"})
    r.raise_for_status()
    rows = r.json()["value"]
    if DELETE_ROW:
        print("deleted" if not rows else f"still there: {rows[0]}")
    else:
        print({k: (v.strip() if isinstance(v, str) else v) for k, v in rows[0].items()} if rows else "row not found")
```

#### C#

```csharp
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

// ---- EDIT THESE -----------------------------------------------------------
const string BaseUrl = "https://play.example.com";   // your P21 server
const string Username = "api_user";
const string Password = "api_pass";
const string WindowTitle = "Example Table Maintenance"; // the UDT window's menu label
const string Table = "udt_example";                  // the UDT, for the OData read-back
const string RowId = "5";                            // the row's udt_{name}_uid ("Row ID")
const string Column = "status";                      // column to change
const string NewValue = "done";                      // new value
const bool DeleteRow = false;                        // true deletes the row instead
// ---------------------------------------------------------------------------

const string Tab = "TP_USERDEFINEDTABLE";
const string Dw = "tp_userdefinedtable";
var pk = $"{Table}_uid";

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

(await SendAsync(HttpMethod.Post, $"{api}/sessions/",
    new { ResponseWindowHandlingEnabled = true }, "start session")).Dispose();
try
{
    // The window has no service name: open it by its menu label.
    string windowId;
    using (var opened = await SendAsync(HttpMethod.Post, $"{api}/v2/window",
        new { Title = WindowTitle }, "open window"))
    {
        windowId = opened.RootElement.GetProperty("WindowId").GetString()!;
    }
    try
    {
        // Loading the Row ID fills the form; an unknown ID is Status 2,
        // "Enter a valid ID or leave ID blank."
        (await ChangeAsync(windowId, pk, RowId)).Dispose();
        if (DeleteRow)
        {
            (await ChangeAsync(windowId, "delete_row", "Y")).Dispose();
        }
        else
        {
            (await ChangeAsync(windowId, Column, NewValue)).Dispose();
        }
        using var saved = await SendAsync(HttpMethod.Put, $"{api}/v2/data", windowId, "save");
        Console.WriteLine($"save: {saved.RootElement.GetProperty("Status")} " +
                          $"{saved.RootElement.GetProperty("Messages")}");
    }
    finally
    {
        await client.DeleteAsync($"{api}/v2/window?id={windowId}");
    }
}
finally
{
    await client.DeleteAsync($"{api}/sessions/");
}

// A save that reports Status 1 can still write nothing: read the row back.
using (var r = await client.GetAsync(
    $"{BaseUrl}/odataservice/odata/table/{Table}?$filter=" +
    Uri.EscapeDataString($"{pk} eq {RowId}")))
{
    r.EnsureSuccessStatusCode();
    using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
    var rows = d.RootElement.GetProperty("value");
    if (DeleteRow)
    {
        Console.WriteLine(rows.GetArrayLength() == 0 ? "deleted" : $"still there: {rows[0]}");
    }
    else
    {
        Console.WriteLine(rows.GetArrayLength() == 0 ? "row not found" : rows[0].ToString());
    }
}

Task<JsonDocument> ChangeAsync(string windowId, string field, string value) =>
    SendAsync(HttpMethod.Put, $"{api}/v2/change", new
    {
        WindowId = windowId,
        List = new[] { new { TabName = Tab, DatawindowName = Dw, FieldName = field, Value = value } },
    }, $"set {field}");

// Raise on an HTTP error or on Status 2 (Failure); return the result.
async Task<JsonDocument> SendAsync(HttpMethod method, string url, object body, string what)
{
    using var q = new HttpRequestMessage(method, url)
    {
        Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json"),
    };
    using var r = await client.SendAsync(q);
    var text = await r.Content.ReadAsStringAsync();
    if (!r.IsSuccessStatusCode)
    {
        throw new InvalidOperationException(
            $"{what}: HTTP {(int)r.StatusCode} {text[..Math.Min(300, text.Length)]}");
    }
    var doc = JsonDocument.Parse(string.IsNullOrEmpty(text) ? "{}" : text);
    if (doc.RootElement.ValueKind == JsonValueKind.Object &&
        doc.RootElement.TryGetProperty("Status", out var s) &&
        s.ValueKind == JsonValueKind.Number && s.GetInt32() == 2)
    {
        throw new InvalidOperationException($"{what}: {doc.RootElement.GetProperty("Messages")}");
    }
    return doc;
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

*Verified on play 26.1.6004.0, November 2026, on a UDT created there: insert, update, unknown Row ID and delete through the window, each read back over OData; both programs above run against it. Only rows added for the test were changed, and they were deleted afterwards.*

**Runnable example:** [`udt_window_edit.py`](../examples/python/recipes/udt_window_edit.py) and `examples/csharp/Recipes/UdtWindowEdit.cs` (Recipes menu 38), modes `insert`, `update` and `delete`, each reading the table back over OData. Both run on play 26.1.6004.0, November 2026: insert, update, an unknown Row ID (stops with *"Enter a valid ID or leave ID blank."*) and delete.

> **Credit:** [Yeshaya Kohn](https://github.com/yeshayak): the maintenance-window route, its tab and datawindow names, the Row ID load and `delete_row` ([#225](https://github.com/mrwuss/p21-api-documentation/issues/225), verified on a 26.1.5973 tenant). Re-verified here by @mrwuss.

## Sales Order Entry with Assembly Lines

Use the Interactive API to create a sales order when a line is an **assembly** that should explode into components and/or spawn a **production order**. On 26.1.5950.0 the Transaction API also explodes an assembly line, but it gives you no choice: it always saves the assembly the way *Yes* does (see [Order Service Gotchas](03-Transaction-API.md#order-service-gotchas)). The Interactive API is the path when you need to see the *"add as assembly?"* prompt and pick the answer — including *No*, a plain stock line. Verified end-to-end: interactive order entry created a sales order whose assembly line (`oe_line.assembly = 'P'`) auto-linked to a new production order.

The flow (session started with `ResponseWindowHandlingEnabled: true`):

1. **Header** on `TabName: "TABPAGE_1"`, `DatawindowName: "order"` — set `quote` (`OFF` = real order, `ON` = quote), `sales_loc_id`, `source_loc_id`, `customer_id`, `ship_to_id`, `contact_id`, `order_date`, `requested_date`, `po_no`, `taker`.
   - **`taker` defaults to the API user** — override it with the real salesperson or the order is attributed to the service account.
   - **Setting the dates fires a date-cascade prompt** (`w_response_common`, buttons `cb_ok`/`cb_cancel`) *even on a brand-new order*. Answer **`cb_ok`** via the popup's window ID (see [Response Windows](#response-windows)).
2. **Lines**: `change_tab` to `TP_ITEMS`, then set fields on the **existing** `items` row (`DatawindowName: "items"` — do **not** add a row for the first line):
   - Setting `oe_order_item_id` on an assembly item fires the **assembly prompt** (buttons `cb_1` = Yes / `cb_2` = No / `cb_3` = Cancel). Answer **`cb_1`** to explode the assembly / link a production order.
   - Then set `unit_quantity`.
   - **Do NOT use the quickmode datawindow** (`d_dw_quickmode_*`) to enter lines — it **bypasses the assembly prompt entirely**, and the line lands without the explode.
3. **Save**, answering any follow-on prompts with their proceed button. Read the generated `order_no` from the save's events: the `savesucceeded` event carries it as `__order_no`. The Order window clears after a successful save, so `GET /v2/data` afterward returns a blank `order` row. *(Python and C# examples run on play 26.1.5950.0, 2026-10-10.)*

Assembly behavior is item-level (`assembly_hdr`): `production_order_processing` `Y` = production-order assembly / `N` = kit; `auto_create_prod_order` `Y` = auto-create and link the production order at save. On the saved order, `oe_line.assembly` codes: `B` = kit parent, `N` = component, `P` = production-order line, `S` = build-to-stock allocation. The production-order link is `prod_order_line_link` (`transaction_uid = oe_line.oe_line_uid`, `trans_type = 'O'`). See the [Production & Labor API guide](12-Production-Labor-API.md) for the full production lifecycle.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — flow and gotchas verified end-to-end on a play environment (June 2026).

More from order entry in the window:

- **Answer *"add as assembly?"* with No (`cb_2`) for a plain stock line.** The line is then `assembly = 'N'`, backordered when there is no stock, and it **cannot** become a production-order line later (*"Disposition 'P' is valid only for assembly items that need processing"*). The order window's production-order tab is display-only. *(Alex Westemeier, play, September 2026; not re-run here.)*
- **Lines after the first need `add_row("items")`** — the grid has no blank trailing row. `GET /v2/data` returns only the current `items` row, so verify all lines in the database after the save. *(Alex Westemeier, play, September 2026; not re-run here.)*
- **The window can open in quote mode** — set `quote = OFF` first. See [Set `quote` to `OFF` first](#set-quote-to-off-first-the-window-can-open-in-quote-mode).
- **Front-counter invoice in the same save.** `TABPAGE_1.order.fc_create_invoice = ON`, with `quote = OFF` on a stocked line, creates the pick ticket and the invoice in the order's own save. *(@mrwuss, play 26.1, October 2026, [#169](https://github.com/mrwuss/p21-api-documentation/issues/169).)*

### Prompts that order entry raises

Entering an order in the `Order` window can raise these prompts. Each one blocks the window: the call that raised it returns `Status: 3` with a `windowopened` event.

| Raised by | Window class and title | It asks | Buttons |
|---|---|---|---|
| `requested_date` on `TABPAGE_1.order` | `w_response_common`, "Order Processing" | Which of the order's other dates to change. A form with five flags in `_dw_common`; on a new order `update_line_required` was `Y` and `update_hdr_expedite` was `N` | `cb_ok`, `cb_cancel` |
| `oe_order_item_id` on `TP_ITEMS.items`, for an assembly | `w_message`, "Epicor Prophet 21 - Startup" | *"Item … is defined as an assembly.  Proceed with processing as an assembly?"* | `cb_1` Yes, `cb_2` No, `cb_3` Cancel |
| The save (`PUT /v2/data`), for a customer over the credit limit | `w_message`, "Epicor Prophet 21 - Startup" | *"The customer has exceeded their credit limit.  Do you want to continue?"* | `cb_1` Yes, `cb_2` No, `cb_3` (labelled "3") |

After `cb_1` on the credit limit prompt the save went through: the answer returned `Status: 1` with a `keygenerated` event that holds the new `order_no`. Send no second save.

**The two `w_message` prompts have the same class, title and `cb_1`, so tell them apart by their text.** `GET /v2/window` and `GET /v2/tools` do not return the text. It is in the HTTP 400 of any call that the open message blocks. Selecting the tab that is already open is a call that changes nothing:

```json
{"ErrorMessage": "Unable to process request on window {order window} since response window {popup} blocks it: w_message (Epicor Prophet 21 - Startup) - The customer has exceeded their credit limit.  Do you want to continue?."}
```

Answer only the prompts you expect, and stop at any other. `cb_1` on an unknown message can accept something you did not intend. This fragment uses the repository's [`InteractiveSession`](../examples/python/common/interactive_session.py) helper:

```python
ANSWERS = [  # window class, text it must contain, button
    ("w_response_common", "", "cb_ok"),
    ("w_message", "defined as an assembly", "cb_1"),
    ("w_message", "exceeded their credit limit", "cb_1"),
]


def prompt_text(session, order_window, tab):
    """The text of an open w_message: the HTTP 400 of a call that the message blocks."""
    r = session.http.put(f"{session.base}/v2/tab", json={"WindowId": order_window, "PageName": tab})
    return r.json().get("ErrorMessage", "") if r.status_code == 400 else ""


def settle(session, result, order_window, tab):
    """Answer the expected prompts in turn. Raise on any other, without an answer."""
    while status_code(result) == BLOCKED:
        popup = popup_ids(result)[0]
        name = session.window_name(popup)
        text = prompt_text(session, order_window, tab) if name == "w_message" else ""
        button = next((b for w, t, b in ANSWERS if w == name and t in text), None)
        if button is None:
            raise RuntimeError(f"Unexpected prompt, not answered: {name} {text[:300]}")
        result = session.run_tool(popup, button)
    return result
```

Pass every result through it, with the tab that is open at that moment: `settle(session, session.save(window), window, "TP_ITEMS")`.

> Full runnable version of the order flow, in Python and C#: [order-with-assembly](recipes/order-with-assembly.md)

Two refusals from the same tests, both without a prompt:

- The item is refused until the header is complete: *"Contact Id is required."*, *"Po No is required."*
- `po_cost` on the line was disabled for one of the items. The change returned HTTP 400 with *"Column is disabled: po_cost"*, and the order saved without it.

*Verified on a 26.1 test tenant, December 2026. Eight orders were entered, read back and cancelled; three of them met the credit limit prompt. The fragment above ran for the date and assembly prompts in a session that ended without a save.*

---

## Data Structures Reference

### Result Object

Every action returns a `Result` with these properties:

| Property | Type | Description |
|----------|------|-------------|
| `Status` | int | `0` (None), `1` (Success), `2` (Failure), `3` (Blocked) |
| `Messages` | array | List of messages triggered by the action |
| `Events` | array | List of events that occurred (fields enabled/disabled, windows opened, keys generated, etc.) |

**Status values** (from `ResultStatus` enum):

| Status | Value | Meaning | Action |
|--------|-------|---------|--------|
| `None` | `0` | No action needed | Status couldn't be determined |
| `Success` | `1` | Action completed | Continue to next step |
| `Failure` | `2` | Action failed | Check `Messages` for details |
| `Blocked` | `3` | Session blocked by dialog | Check `Events` for `windowopened`, handle the response window |

### Messages

Each message has a `Text` and a `Type`:

| MessageType | Description |
|-------------|-------------|
| `Information` | Informational (no action needed) |
| `Warning` | Warning (may need attention) |
| `Error` | Error (action failed) |

### Events

Events describe every discrete action the application took. Key event names:

| Event Name | Description |
|------------|-------------|
| `windowopened` | A response window was opened — `Data` contains the window ID |
| `keygenerated` | A new key was generated (e.g., new record ID on save) |

> **Tip:** For less granular information, query the full window state with `GET /api/ui/interactive/v2/window?id={windowId}` after an action instead of parsing individual events.

### Window Definition

When you open or GET a window, the response includes structural information:

| Property | Description |
|----------|-------------|
| `Id` | Window GUID |
| `Title` | Window title |
| `TabPageList` | Array of tabs — each with `Name`, `Text`, and `Enabled` |
| `Datawindows` | Map of datawindow definitions |

Each **datawindow definition** contains:

| Property | Description |
|----------|-------------|
| `Name` | Datawindow name (used in change/row requests) |
| `ParentPage` | Tab this datawindow belongs to |
| `Style` | `List` (grid) or `Form` |
| `Fields` | Map of field definitions |

Each **field definition** contains:

| Property | Description |
|----------|-------------|
| `Name` | Field name (used in change requests) |
| `Label` | Display label |
| `Enabled` | Whether the field is editable |
| `DataType` | `Char`, `Long`, `Datetime`, `Decimal`, `Number`, or `Time` |

### Window Data

`GET /api/ui/interactive/v2/data?id={windowId}` returns data for each datawindow on the active surface:

| Property | Description |
|----------|-------------|
| `Name` | Datawindow name |
| `FullName` | Fully qualified name |
| `ActiveRow` | Currently selected row, **1-based** — a one-row datawindow reports `1`, so the row is `Data[ActiveRow - 1]` |
| `TotalRows` | Number of rows |
| `Columns` | Array of column names |
| `Data` | Array of arrays — each inner array is a row of values |

---

## Self-Documenting Help Endpoints

The API server exposes built-in help pages that list all available endpoints and their parameters:

```http
https://{ui-server-host}/api/ui/interactive/sessions/help
https://{ui-server-host}/ui/interactive/v1/help
```

> **Tip:** These are useful for discovering endpoints and verifying parameter names on your specific P21 version.

---

## V1 REST Endpoint Reference (SDK Internal)

The C# SDK (`P21.UI.Service.Client`) calls these V1 REST endpoints internally. They are listed here for reference — the V2 endpoints documented [above](#window-operations-v2) are recommended for direct REST access. Understanding the V1 paths is useful when debugging SDK behavior or reading network traces.

| Method | V1 Endpoint | Purpose |
|--------|-------------|---------|
| POST | `/uiserver0/ui/common/v1/sessions` | Create session |
| DELETE | `/uiserver0/ui/common/v1/sessions` | End session |
| POST | `/uiserver0/ui/interactive/v1/window` | Open window |
| GET | `/uiserver0/ui/interactive/v1/window` | Get state |
| DELETE | `/uiserver0/ui/interactive/v1/window` | Close window |
| PUT | `/uiserver0/ui/interactive/v1/change` | Change data |
| PUT | `/uiserver0/ui/interactive/v1/data` | Save data |
| GET | `/uiserver0/ui/interactive/v1/data` | Get data |
| DELETE | `/uiserver0/ui/interactive/v1/data` | Clear data |
| PUT | `/uiserver0/ui/interactive/v1/tab` | Change tab |
| GET | `/uiserver0/ui/interactive/v1/tools` | Get tools |
| POST | `/uiserver0/ui/interactive/v1/tools` | Run tool |
| POST | `/uiserver0/ui/interactive/v1/row` | Add row |
| PUT | `/uiserver0/ui/interactive/v1/row` | Change row |

> **Note:** The `uiserver0` prefix is the UI server instance name assigned during routing. Your environment may use a different instance name — check `GET /api/ui/router/v1/?urlType=external` to obtain the correct base URL.

---

## The ui/full Surface (the Web Client's Own REST API)

The Angular web client at `/prophet21/` does not resolve windows through the service registry the way the Transaction and Interactive APIs do. It opens them by **menu class name** (`frame_menu.class_name`, the `m_*` values) over its own REST surface on the same UI server, with the same bearer token. That makes it the way in to windows the registry does not expose — the ones whose `frame_menu.service_name` is NULL, which [neither TAPI nor the Interactive API can open under any name](#8-window-to-service-discovery-frame_menu).

Verified end-to-end on 26.1.5940.0 (August 2026): created a supplier group (`supplier_group_hdr` + `supplier_group_line`) through Supplier Group Maintenance, a window with **no service name at all**, and confirmed both rows over OData.

> **When to reach for it.** Prefer a registered service and the Interactive API whenever one exists — this surface is less documented and its failure reporting is thinner (see the gotchas below). Reach for `ui/full` when `frame_menu.service_name` is NULL and the window is web-client enabled.

Single `ui/full` calls also work on a window the Interactive API opened, with the same API token: `POST {ui-server}/ui/full/v2/data/select` selects datawindow rows by window id, which the Interactive API cannot do — see [Adding a Document Link in the Item Window](#adding-a-document-link-in-the-item-window) (play 26.1.5950.0).

### Base URL and route shape

The base is the **UI server** from the [router handshake](00-Authentication.md#ui-server-url) — the same host the Interactive API uses. The routes, however, carry **no `/api/` prefix**:

```http
POST {ui-server}/ui/full/v1/window/          ← correct
POST {ui-server}/api/ui/full/v1/window/      ← 404
```

That 404 is the easiest way to conclude the surface does not exist. It does; the prefix does not belong.

| Step | Call | Body |
|---|---|---|
| Create session | `POST {ui}/ui/common/v1/sessions/` | `{"ClientPlatformApp": "Web", "SessionType": "User"}` |
| Open window | `POST {ui}/ui/full/v1/window/` | **a raw JSON string** — `"m_suppliergroupmaintenance"` |
| Read a datawindow | `GET {ui}/ui/full/v2/data/data?id={windowId}&dw={datawindow}` | — |
| Get window state | `GET {ui}/ui/full/v2/window?id={windowId}` | — |
| Set a field | `PUT {ui}/ui/full/v2/data/data` | `{WindowId, DatawindowName, FieldName, Value[, Row]}` |
| Add a grid row | `POST {ui}/ui/full/v2/data/row` | `{WindowId, DatawindowName, PageName}` |
| Select a row | `PUT {ui}/ui/full/v2/data/row` | `{WindowId, DatawindowName, PageName, Row}` |
| Change tab | `POST {ui}/ui/full/v2/window/page` | `{WindowId, PageName}` |
| Run a tool / save | `POST {ui}/ui/full/v2/window/tools` | `{WindowId, ToolName, DatawindowName, FieldName, Row, Text}` |
| Close window | `DELETE {ui}/ui/common/v1/sessions/windowmenu?menuId={m_class}` | — |
| End session | `DELETE {ui}/ui/common/v1/sessions/` | — |

Setting a field takes **no `TabName`** — unlike [`/v2/change`](#3-change-data) on the Interactive API, the datawindow name alone identifies the target.

### Reading the response

The envelope is not the Interactive API's. There is no `Status` 1/2/3 here:

```jsonc
{
  "Result": "81bbf4ea-d84e-4c03-a16e-df6d4fe93f52",   // the WindowId, on open
  "Events": [ /* preopen, windowopened, dwcontentchanged, ... */ ],
  "Messages": [],
  "Data": {},
  "DataInformation": {},
  "Success": true,
  "State": "Normal"
}
```

**Check `Success == true` and `State == "Normal"`.** Be strict about it, because:

> **A failure here is silent.** A refused call returns HTTP **200** with `Success: false` and an **empty `Messages` array** — no error text at all. Adding a grid row before the header fields are populated does exactly this. If you only check the HTTP status, or only look for messages, you will read a failure as a success.

Events also arrive in a different shape from the Interactive API's, which matters if you share parsing code between the two:

| Surface | Event payload |
|---|---|
| `ui/full` | `Events[].EventData` — a plain object (`{"windowid": "...", "window_classname": "w_supplier_group_maint"}`) |
| `api/ui/interactive/v2` | `Events[].Data` — a list of `{"Key": ..., "Value": ...}` pairs |

### Worked example: create a supplier group

The window (`w_supplier_group_maint`, menu class `m_suppliergroupmaintenance`) is a header plus a supplier grid:

| Part | Tab page | Datawindow | Fields |
|---|---|---|---|
| Header | `TP_SUPPLIERGRPHDR` | `suppliergrphdr` | `supplier_group_id` (the key), `supplier_group_desc` |
| Lines | `TP_SUPPLIERGRPLINE` | `suppliergrpline` | `supplier_id`, `supplier_name` (display autofill), `delete_flag` |

It opens with one empty line row already present, so the first supplier goes onto row 1 and only the second and later ones need `POST /v2/data/row`. `Quick.Save` commits, and the window clears back to `(New)` — visible in the `Caption` from `GET /v2/window`, which is the cheapest confirmation that the save happened.

<!-- tabs -->

#### Python

```python
"""Create a P21 supplier group through the web client's ui/full surface.

Assumes `token` and `ui_server` from the standard handshake - see
docs/00-Authentication.md. Nothing here needs a browser session.
"""
import json

import httpx

MENU = "m_suppliergroupmaintenance"
HDR, LINE, LINE_TAB = "suppliergrphdr", "suppliergrpline", "TP_SUPPLIERGRPLINE"


def check(response: httpx.Response, step: str) -> dict:
    """Success on this surface is Success + State, not the HTTP status."""
    body = response.json() if response.text else {}
    if not (body.get("Success") and body.get("State") == "Normal"):
        raise RuntimeError(
            f"{step} failed: Success={body.get('Success')} "
            f"State={body.get('State')} Messages={body.get('Messages')}"
        )
    return body


def create_supplier_group(
    client: httpx.Client,
    ui_server: str,
    headers: dict,
    group_id: str,
    description: str,
    supplier_ids: list[str],
) -> None:
    client.post(
        f"{ui_server}/ui/common/v1/sessions/",
        headers=headers,
        json={"ClientPlatformApp": "Web", "SessionType": "User"},
    )
    try:
        # The open body is a bare JSON string, not an object.
        opened = check(
            client.post(
                f"{ui_server}/ui/full/v1/window/",
                headers=headers,
                content=json.dumps(MENU),
            ),
            "open window",
        )
        window_id = opened["Result"]

        def set_field(datawindow: str, field: str, value: str, row: int | None = None) -> None:
            body = {
                "WindowId": window_id,
                "DatawindowName": datawindow,
                "FieldName": field,
                "Value": value,
            }
            if row is not None:
                body["Row"] = row
            check(
                client.put(f"{ui_server}/ui/full/v2/data/data", headers=headers, json=body),
                f"set {datawindow}.{field}",
            )

        set_field(HDR, "supplier_group_id", group_id)
        set_field(HDR, "supplier_group_desc", description)

        for row, supplier_id in enumerate(supplier_ids, start=1):
            if row > 1:  # row 1 already exists when the window opens
                check(
                    client.post(
                        f"{ui_server}/ui/full/v2/data/row",
                        headers=headers,
                        json={
                            "WindowId": window_id,
                            "DatawindowName": LINE,
                            "PageName": LINE_TAB,
                        },
                    ),
                    "add line row",
                )
            set_field(LINE, "supplier_id", supplier_id, row=row)

        check(
            client.post(
                f"{ui_server}/ui/full/v2/window/tools",
                headers=headers,
                json={
                    "WindowId": window_id,
                    "ToolName": "Quick.Save",
                    "DatawindowName": None,
                    "FieldName": None,
                    "Row": 0,
                    "Text": None,
                },
            ),
            "Quick.Save",
        )

        state = client.get(
            f"{ui_server}/ui/full/v2/window", headers=headers, params={"id": window_id}
        ).json()
        print("after save:", state["Result"]["Caption"])  # "...: (New)" once committed
    finally:
        client.delete(
            f"{ui_server}/ui/common/v1/sessions/windowmenu",
            headers=headers,
            params={"menuId": MENU},
        )
        client.delete(f"{ui_server}/ui/common/v1/sessions/", headers=headers)
```

#### C#

```csharp
// Create a P21 supplier group through the web client's ui/full surface.
// Assumes `token` and `uiServer` from the standard handshake - see
// docs/00-Authentication.md.
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;

const string Menu = "m_suppliergroupmaintenance";
const string Hdr = "suppliergrphdr";
const string Line = "suppliergrpline";
const string LineTab = "TP_SUPPLIERGRPLINE";

static async Task<JsonElement> CheckAsync(HttpResponseMessage response, string step)
{
    // Success on this surface is Success + State, not the HTTP status.
    var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync()).RootElement;
    var ok = body.TryGetProperty("Success", out var success) && success.GetBoolean()
             && body.TryGetProperty("State", out var state) && state.GetString() == "Normal";
    if (!ok)
    {
        throw new InvalidOperationException($"{step} failed: {body}");
    }

    return body;
}

async Task CreateSupplierGroupAsync(
    HttpClient client,
    string uiServer,
    string groupId,
    string description,
    IReadOnlyList<string> supplierIds)
{
    await client.PostAsJsonAsync(
        $"{uiServer}/ui/common/v1/sessions/",
        new { ClientPlatformApp = "Web", SessionType = "User" });

    try
    {
        // The open body is a bare JSON string, not an object.
        var openBody = new StringContent(
            JsonSerializer.Serialize(Menu), Encoding.UTF8, "application/json");
        var opened = await CheckAsync(
            await client.PostAsync($"{uiServer}/ui/full/v1/window/", openBody), "open window");
        var windowId = opened.GetProperty("Result").GetString();

        async Task SetFieldAsync(string datawindow, string field, string value, int? row = null)
        {
            var body = new Dictionary<string, object?>
            {
                ["WindowId"] = windowId,
                ["DatawindowName"] = datawindow,
                ["FieldName"] = field,
                ["Value"] = value,
            };
            if (row is not null)
            {
                body["Row"] = row;
            }

            await CheckAsync(
                await client.PutAsJsonAsync($"{uiServer}/ui/full/v2/data/data", body),
                $"set {datawindow}.{field}");
        }

        await SetFieldAsync(Hdr, "supplier_group_id", groupId);
        await SetFieldAsync(Hdr, "supplier_group_desc", description);

        for (var row = 1; row <= supplierIds.Count; row++)
        {
            if (row > 1) // row 1 already exists when the window opens
            {
                await CheckAsync(
                    await client.PostAsJsonAsync(
                        $"{uiServer}/ui/full/v2/data/row",
                        new { WindowId = windowId, DatawindowName = Line, PageName = LineTab }),
                    "add line row");
            }

            await SetFieldAsync(Line, "supplier_id", supplierIds[row - 1], row);
        }

        await CheckAsync(
            await client.PostAsJsonAsync(
                $"{uiServer}/ui/full/v2/window/tools",
                new
                {
                    WindowId = windowId,
                    ToolName = "Quick.Save",
                    DatawindowName = (string?)null,
                    FieldName = (string?)null,
                    Row = 0,
                    Text = (string?)null,
                }),
            "Quick.Save");
    }
    finally
    {
        await client.DeleteAsync($"{uiServer}/ui/common/v1/sessions/windowmenu?menuId={Menu}");
        await client.DeleteAsync($"{uiServer}/ui/common/v1/sessions/");
    }
}
```

<!-- /tabs -->

### Gotchas

- **The open body must be a raw JSON string.** `"m_suppliergroupmaintenance"`, quoted — not `{"menuSearchString": "..."}`. An object body returns 400 with both halves of the complaint: `Unexpected character encountered while parsing value: {. Path '', line 1, position 1.` and `The menuSearchString field is required.`
- **No session, no window.** Skip `POST /ui/common/v1/sessions/` and the open returns an **empty response body** — no JSON, nothing to parse.
- **`GET .../window/tools` is 405.** Tools are POST-only here; there is no listing endpoint the way [`GET /v2/tools`](#running-tools-buttons) works on the Interactive API. Take the tool names from the web client's own network traffic, or from the equivalent Interactive window.
- **A bad menu class is indistinguishable from a window you cannot reach.** Both return `400 {"ErrorMessage":"Window <<m_whatever>> is not available or user does not have permission to open it."}` — verified identical for a fabricated name and for `m_zipcodemaintenance`, a real window that is classic-desktop-only. Check `frame_menu` before concluding the name is wrong.
- **It is not only an escape hatch.** Windows that *do* have service names open here too (`m_customermaintenance` → `w_customer_maint_sheet`, verified), so the surface is a general one. That is not a reason to prefer it over a registered service.
- **Verify the write independently**, as everywhere else in this repo. The cleared caption tells you the window committed, not what it wrote.

> **Credit:** [Alex Westemeier](https://github.com/AWestemeier) — surface reverse-engineered from the web client and first verified in production (August 2026); re-verified here on 26.1.5940.0.

## Managing Business Rules Through the DynaChange Organizer

**No service enables, disables or scopes a DynaChange business rule** — the Transaction service list has none, the 26.1 rules service (`api/rules`, `api/rules/execute`, `api/rules/unload`) only executes or unloads rule code, and `frame_menu` registers no rule-maintenance window with a service name. **The route is a tool.** Every open window carries the DynaChange Organizer tool **`dc.organizer.rule`** ("Rules"). Running it opens **`w_business_rule_organizer`** ("Business Rule Organizer") as a response window, and that window can switch a rule on or off and change who it runs for.

This is how you take a rule such as the [Item Issues Detected save rule](03-Transaction-API.md#item-issues-detected-popup-root-cause-and-data-fix) out of an integration's path: scope it to specific roles or users and leave the API user out.

| Step | Call | Result |
|---|---|---|
| Session | `POST /api/ui/interactive/sessions/` `{"SessionType": "Auto", "ResponseWindowHandlingEnabled": true}` | An `Auto` session answers some prompts itself ([details](#sessiontype-auto-answers-some-prompts-itself)); none was met on this path |
| Host window | `POST /v2/window` `{"ServiceName": "Customer"}` | Any registered service works as the host |
| Open the organizer | `POST /v2/tools` `{"WindowId": "<host>", "ToolName": "dc.organizer.rule"}` | `Status: 3`; the organizer's id is `windowid` on the `windowopened` event |
| Read the rules | `GET /v2/data?id=<organizer>` | `LIST.list` holds one row per rule |
| Select a rule | `PUT /v2/row` `{"WindowId": "<organizer>", "DatawindowName": "list", "Row": n}` | `Status: 1` |
| Enable / disable | `PUT /v2/change` `{"WindowId": "<organizer>", "List": [{"TabName": "LIST", "DatawindowName": "list", "FieldName": "row_status_flag", "Value": "Inactive"}]}` | `Status: 1`. Values are `"Active"` / `"Inactive"` |
| Scope: stop running for all users | same call, `FieldName: "run_for_all_flag"`, `Value: "OFF"` | `Status: 1` |
| Scope: open the permissions tab | `PUT /v2/tab` `{"WindowId": "<organizer>", "PageName": "MANAGE_PERMISSIONS"}` | Builds `business_rule_x_role` (`role`, `selected`) and `business_rule_x_users` (`users_id`, `selected`) for the selected rule |
| Scope: pick a user or role | `PUT /v2/row` on `business_rule_x_users` or `business_rule_x_role`, then `PUT /v2/change` with `TabName: "MANAGE_PERMISSIONS"`, `FieldName: "selected"`, `Value: "ON"` | `Status: 1` |
| Commit | `POST /v2/tools` `{"WindowId": "<organizer>", "ToolName": "cb_apply"}` | `Status: 1` |
| Close | `POST /v2/tools` `{"WindowId": "<organizer>", "ToolName": "cb_cancel"}`, then `DELETE /v2/window?id=<host>` and `DELETE /sessions/` | `Status: 1` with a `close` event |

**Confirmed by read-back:** `business_rule.row_status_flag` went `704` → `705` → `704` (Active → Inactive → Active), with `date_last_modified` updated on each apply, read through the `p21_view_business_rule` OData view. `run_for_all_flag` went `Y` → `N` with one user and one role ticked, and the ticks were still there after the organizer was closed and reopened. The `business_rule_x_users` / `business_rule_x_roles` rows themselves could not be read back: no OData view exposes them, and the raw tables returned 401 for the tester's user.

**Gotchas:**

- **`Row` inside a `/v2/change` item is ignored.** The edit lands on the **active** row. Without a `PUT /v2/row` first, a change returned `Status: 1` and did not land on the row it named. Always select the row first.
- **Display values, not codes.** `row_status_flag` takes `"Active"` / `"Inactive"`; the checkboxes (`run_for_all_flag`, `selected`) take `"ON"` / `"OFF"`.
- **Closing with an unapplied edit raises a prompt** (`Status: 3` and a new window) instead of closing. Run `cb_apply` first.
- **The grid has no `business_rule_uid` column.** Match a row on `rule_name` + `field_name` + `window_title`; `rule_name` alone is not unique.
- **The list covers rules for all windows**, not only the host window's — but only non-internal rules (`internal_rule_flag = 'N'`).
- `LIST.list` columns: `apply_during_save_flag`, `class_name`, `field_name`, `front_counter_flag`, `log_rule_verbosity`, `multirow_flag`, `order_entry_flag`, `rma_entry_flag`, `row_status_flag`, `rule_name`, `rule_type_cd`, `run_for_all_flag`, `run_type_cd`, `window_title`.
- The organizer also exposes `cb_import`, `cb_export`, `cb_delete` and `cb_sqlrule` ("Create Pre-SQL Rule"). They were not run.
- **The same tool works on the [`ui/full` surface](#the-uifull-surface-the-web-clients-own-rest-api)** (`POST ui/full/v2/window/tools`), where the fields take codes (`705`, `"N"`, `"Y"`) instead of display values.

**A rule change made in SQL was not seen by API sessions.** Setting `business_rule.row_status_flag`, `run_for_all_flag` or the `business_rule_x_roles` rows directly in the database left the API running the old rules: the Transaction API, the async endpoint and a new Interactive session all still raised the rule's callback, even with every rule on the window inactive (26.1 test tenant, December 2026; detail in [03 § Scoping or switching off the rule](03-Transaction-API.md#scoping-or-switching-off-the-rule-in-the-database-does-not-reach-a-running-api)). This differs from the scoping in the credit below, which was made through the organizer; whether a change applied through the organizer reaches an API session already running was not tested.

**Still open:** whether role scoping is honored for a consumer-key token's `username`, and whether a user without DynaChange rights gets the `dc.organizer.rule` tool at all (the verified run used an admin user). Test both with the account your integration runs as.

> **Credit:** [@yeshayak](https://github.com/yeshayak) — verified on a 26.1 test database, reported October 2026 (disable, re-enable and user/role scoping, each confirmed over OData and reverted). Filed under [#167](https://github.com/mrwuss/p21-api-documentation/issues/167). Disable and re-enable re-run here as below; scoping not re-run.

**Runnable example:** [`dynachange_rule_toggle.py`](../examples/python/recipes/dynachange_rule_toggle.py) and `examples/csharp/Recipes/DynaChangeRuleToggle.cs` (Recipes menu 32) open the organizer from a `Customer` host window, find one rule by `rule_name` + `field_name` + `window_title`, switch it to the opposite status with `cb_apply`, read `row_status_flag` back from `p21_view_business_rule`, then restore the original status and read it back again. Python and C# examples run on play 26.1.5950.0, 2026-10-10, on an active report-window rule: `704` → `705` → `704` each run, `date_last_modified` stamped on each apply, rule left active. The organizer's `LIST.list` held 60 rows against 66 in the view, consistent with internal rules being left out.

## Verifying Writes (Don't Trust Save Status Alone)

An Interactive save (`PUT /api/ui/interactive/v2/data`) can return `Status: 1` with a `savesucceeded` event for the **primary** datawindow (`tp_1_dw_1`) even when a change staged into a **child grid** on another tab never actually persisted. The overall call looks fully successful.

Why status alone is not a reliable "it persisted" signal:

- `savesucceeded` / `Status` reflect the main-window save, not necessarily every sub-record you touched. Verified live: a save that persisted a `po_hdr_notepad` child row still reported `savesucceeded` only for `tp_1_dw_1` — and a save whose note had silently misfiled to the *wrong* table looked byte-for-byte identical (`Status: 1`, `savesucceeded`).
- Status-code semantics differ across P21 versions (e.g., an empty/not-found record surfaces differently on 25.2 vs 26.1), so status alone is not portable.
- The **save response** does not include the new auto-generated key (e.g., `note_id`) for an inserted child row. For notepad rows the key is visible earlier — it appears in the parent grid's data (`GET /api/ui/interactive/v2/window?id=`) as soon as the popup commits — but only a read-back proves it actually reached the database.
- **`GET /v2/data` is not a reliable read-back either.** It returns a *subset* of the window's datawindows, and which ones appear **varies between calls** — verified on 26.1.5894.1, where the same window returned `tp_1_dw_1` + `tp_17_dw_17` after a load but `ship_to` + `tp_17_dw_17` after a change, omitting `tp_1_dw_1` entirely. A datawindow's absence tells you nothing about its field's value. Activate the field's tab first to force its datawindow into the response, or verify out-of-band as below.

**Recommendation:** for records where correctness matters, **read the record back after writing** — out-of-band, not via `/v2/data` — and confirm it exists before treating the write as done — e.g., `POST /api/v2/transaction/get` for the target DataElement (see [Transaction API](03-Transaction-API.md)), or an OData/report read where the table is exposed. Verified live: after the header-note recipe, `transaction/get` keyed by `po_no` returned the `TABPAGE_7.tp_7_dw_7` row with its server-generated `note_id`, and after the misfile scenario it proved the note was in `tp_21_dw_21` instead. This is version-proof, unlike trusting the save's status.

---

## Best Practices

1. **Always end sessions** - Use context managers or try/finally
2. **Handle response windows** - Check for blocked status
3. **Change tabs before fields** - Tab selection required for REST
4. **Find field names in P21** - Use SQL Information dialog
5. **Save before close** - Unsaved changes are lost
6. **Keep sessions short** - Long sessions consume server resources (pool default: 5 instances)
7. **Log window IDs** - Helps debugging
8. **Use SessionType wisely** - `Auto` for background processes, `User` for interactive integrations; an `Auto` session [answers some prompts itself](#sessiontype-auto-answers-some-prompts-itself), so a session that must see its dialogs leaves `SessionType` out or sends `User`
9. **Read back after writing** - Save status can report success without persisting a sub-record (see [Verifying Writes](#verifying-writes-dont-trust-save-status-alone))

---

## Common Errors

| Error | Cause | Solution |
|-------|-------|----------|
| 401 Unauthorized | Invalid/expired token | Re-authenticate |
| "Session not found" | Session ended/timed out | Start new session |
| "Blocked" status | Response window opened | Handle the dialog |
| "Field not found" | Wrong field/datawindow name | Check SQL Information |
| "Window not open" | Window was closed | Re-open the window |

---

## Session vs Transaction API

| Feature | Interactive API | Transaction API |
|---------|-----------------|-----------------|
| Stateful | Yes | No |
| Response windows | Handled | Cause failures |
| Business logic | Full validation | Full validation |
| Complexity | Higher | Lower |
| Performance | Slower | Faster |
| Use case | Complex workflows | Bulk operations |

---

## Known Issues and Workarounds

### Row Selection Synchronization Bug (List → Detail)

When working with windows that have a list/detail pattern (e.g., Item Maintenance with `invloclist` and `inv_loc_detail`), there is a synchronization issue where selecting a row in the list does not immediately update the detail view.

**Symptom:** After selecting row N in a list datawindow and navigating to the detail tab, the detail shows the **previous** row's data instead of row N.

**Pattern observed:**
```text
Row 0 selected → Detail shows row 0 (correct - first selection)
Row 1 selected → Detail shows row 0 (1 behind)
Row 2 selected → Detail shows row 1 (1 behind)
Row 3 selected → Detail shows row 2 (1 behind)
...
Row 5 selected → Detail shows row 4 (1 behind)
```

**Workaround:** Select row N+1 after selecting row N to "push" row N's data through to the detail view.

The calls below are the middle of a sequence — they assume a session, an open `Item` window (`window_id`) with an item already loaded, and the location list populated. Note that `product_group_id` is exactly the field whose GL-account dialog is described in [Response Windows](#response-windows); run it knowingly.

> Full runnable version of the surrounding session/window/save scaffold: [Linking Price Page to Price Book](#example-linking-price-page-to-price-book)

<!-- tabs -->

#### Python

```python
# To edit row 5 (last row in a 6-row list):

# 1. Select target row
await client.put(f"{ui_url}/api/ui/interactive/v2/row", headers=headers,
    json={"WindowId": window_id, "DatawindowName": "invloclist", "Row": 5})

# 2. Select row N+1 to push row N's data through (can be non-existent)
await client.put(f"{ui_url}/api/ui/interactive/v2/row", headers=headers,
    json={"WindowId": window_id, "DatawindowName": "invloclist", "Row": 6})

# 3. Now go to detail tab - it will show row 5's data
await client.put(f"{ui_url}/api/ui/interactive/v2/tab", headers=headers,
    json={"WindowId": window_id, "PageName": "TABPAGE_18"})

# 4. Change the field and save
await client.put(f"{ui_url}/api/ui/interactive/v2/change", headers=headers,
    json={"WindowId": window_id, "List": [
        {"TabName": "TABPAGE_18", "DatawindowName": "inv_loc_detail", "FieldName": "product_group_id", "Value": "NEW_VALUE"}
    ]})
await client.put(
    f"{ui_url}/api/ui/interactive/v2/data",
    headers=headers, json=window_id,
)
```

#### C#

```csharp
// To edit row 5 (last row in a 6-row list):

// 1. Select target row
await http.PutAsJsonAsync($"{uiUrl}/api/ui/interactive/v2/row",
    new { WindowId = windowId, DatawindowName = "invloclist", Row = 5 });

// 2. Select row N+1 to push row N's data through (can be non-existent)
await http.PutAsJsonAsync($"{uiUrl}/api/ui/interactive/v2/row",
    new { WindowId = windowId, DatawindowName = "invloclist", Row = 6 });

// 3. Now go to detail tab - it will show row 5's data
await http.PutAsJsonAsync($"{uiUrl}/api/ui/interactive/v2/tab",
    new { WindowId = windowId, PageName = "TABPAGE_18" });

// 4. Change the field and save
await http.PutAsJsonAsync($"{uiUrl}/api/ui/interactive/v2/change",
    new
    {
        WindowId = windowId,
        List = new[]
        {
            new { TabName = "TABPAGE_18", DatawindowName = "inv_loc_detail", FieldName = "product_group_id", Value = "NEW_VALUE" }
        }
    });
await http.PutAsync($"{uiUrl}/api/ui/interactive/v2/data",
    new StringContent($"\"{windowId}\"", System.Text.Encoding.UTF8, "application/json"));
```

<!-- /tabs -->

**Affected Windows:**
- Item Maintenance (`Item` service) - Location Detail tab
- Likely other windows with list/detail patterns

**Note:** This issue may be specific to certain P21 versions or configurations. Test thoroughly with your environment.

**Related trap — never `select_row` on the detail form itself.** A single-row detail form (e.g. `inv_loc_detail`) is *bound* to the currently-selected parent list row. Sending `PUT /v2/row` against the **detail** datawindow does not select within the detail — it re-selects the *parent* list (row N on the detail = row N on `invloclist`) and **silently flips which record the detail is bound to**, typically to the list's first row. The edit then lands on the wrong location while every call reports success. Select only the parent list row, edit the detail directly, and assert the detail shows exactly the intended record before and after the change (abort without saving on mismatch). The Transaction API's nested pattern keys by `location_id` and has no such trap. *(Credit: [Alex Westemeier](https://github.com/AWestemeier))*

### Rows Are 1-Based; Row 0 Is Invalid

Grid rows are numbered from **1**. After a tab switch to a grid, the first row is already selected (`ActiveRow` `1`). Verified on a test tenant, 26.1.6004.0 (November 2026), on the PurchaseOrder line grid (`tp_17_dw_17`, three lines) and notes grid (`tp_7_dw_7`):

| `PUT /api/ui/interactive/v2/row` | Result |
|---|---|
| `Row` 1, 2 or 3 | `Status: 1`; `ActiveRow` becomes that row |
| `Row` 1 when row 1 is already active | `Status: 1` |
| `Row` 0 | HTTP 400 `{"ErrorMessage": "Invalid row"}` |
| `Row` 4 (past the end), or `Row` 1 on an empty grid | HTTP 400 `{"ErrorMessage": "Invalid row"}` |

Earlier builds were documented answering `Row` 0 with HTTP 422. The fix is the same: never send 0, and read a grid's `TotalRows` before you select a row in it. Guard helper only — it makes no call of its own:

> Full runnable version of the row/tab calls it wraps: [Linking Price Page to Price Book](#example-linking-price-page-to-price-book)

<!-- tabs -->

#### Python

```python
async def select_row_safe(window: Window, row: int, datawindow_name: str):
    """Select a grid row. Rows are 1-based; Row 0 answers HTTP 400 "Invalid row"."""
    if row < 1:
        raise ValueError(f"grid rows start at 1, got {row}")
    await window.change_row(row, datawindow_name)
```

#### C#

```csharp
public async Task SelectRowSafeAsync(Window window, int row, string datawindowName)
{
    // Rows are 1-based; Row 0 answers HTTP 400 "Invalid row".
    if (row < 1)
    {
        throw new ArgumentOutOfRangeException(nameof(row), "grid rows start at 1");
    }
    await window.ChangeRowAsync(row, datawindowName);
}
```

<!-- /tabs -->

**Important:** This is different from the [row selection synchronization bug](#row-selection-synchronization-bug-list-detail) documented above. That bug is about list-to-detail data sync being one row behind. This section is about how rows are numbered.

### Key Fields Commit the Cursor (Later Fields Silently Ignored)

Sending a grid row's **key field** in a `change` request commits the row cursor — any field in the same `List` (or a later call) that follows the key field is **silently ignored** (the call still returns a success status). Example: on the JobContractPricing BINS grid, `contract_bin_id` is the key; if it appears before the quantity fields, the quantities never land.

**Guidance:**

- When only *changing* values on an already-selected row, **don't send the key field at all** — select the row, then change the non-key fields.
- When the key field must be sent (identifying a row by value), send it **last**.
- After the save, read the values back — a silently-dropped edit is indistinguishable from success by status code alone (see [Verifying Writes](#verifying-writes-dont-trust-save-status-alone)).

*(Credit: [Alex Westemeier](https://github.com/AWestemeier))*

### Numeric Values: Send Integer Strings for Whole Numbers

When setting numeric fields, send whole numbers as integer strings (`"30"`), not float-formatted strings (`"30.0"`) — some windows reject or mishandle the float form. Format values the way a user would type them.

---

## v1 vs v2 API Differences

> **Upgrading P21?** Version-specific middleware changes that break interactive integrations are cataloged in [P21 Breaking Changes by Version](14-Breaking-Changes.md) — 25.2's required `DatawindowName`, and on 2026.1 `SessionId`→`Id`, nonexistent-record loads, **sequential fail-fast batched changes**, and **a bad `DatawindowName` eating the next request on that window**. The registry is **build-indexed**: the Accept-header 500 and its ghost sessions are **fixed in 26.1.5940.0**, so [read your build](14-Breaking-Changes.md#reading-the-middleware-version) before trusting any entry.


> **Important:** Some P21 servers only support v2 endpoints (v1 returns 404). Always try v2 first.

### Summary Table

| Operation | v1 | v2 |
|-----------|----|----|
| **Change** | `ChangeRequests` array (a silent no-op on 26.1.5950.0; [see above](#data-operations-v1-legacy)) | `List` array |
| **Change field ref** | `DataWindowName` (capital W) | `TabName` + `DatawindowName` (lowercase w) — **required in 25.2+** |
| **Save** | `{"WindowId": "..."}` | `"..."` (just GUID string) |
| **Tab change** | `PagePath: {PageName: "..."}` | `PageName: "..."` (direct) |
| **Row change** | `RowNumber` | `Row` |
| **Row datawindow** | `DataWindowName` | `DatawindowName` (lowercase w) |

### Change Request Format

**v1:**
```json
{
    "WindowId": "...",
    "ChangeRequests": [
        {"DataWindowName": "form", "FieldName": "item_id", "Value": "ABC"}
    ]
}
```

**v2:**
```json
{
    "WindowId": "...",
    "List": [
        {"TabName": "FORM", "FieldName": "item_id", "Value": "ABC", "DatawindowName": "form"}
    ]
}
```

### Save Format

**v1:** `{"WindowId": "abc-123..."}`

**v2:** `"abc-123..."` (just the GUID string - this is critical!)

### Tab Change Format

**v1:**
```json
{"WindowId": "...", "PagePath": {"PageName": "TABPAGE_17"}}
```

**v2:**
```json
{"WindowId": "...", "PageName": "TABPAGE_17"}
```

### Row Change Format

**v1:**
```json
{"WindowId": "...", "DataWindowName": "list", "RowNumber": 0}
```

**v2:**
```json
{"WindowId": "...", "DatawindowName": "list", "Row": 1}
```

The v2 `Row` is 1-based; see [Rows are 1-based; Row 0 is invalid](#rows-are-1-based-row-0-is-invalid). The v1 body is shown as it was documented; how v1 numbers rows was not tested.

### Get Window Data / Close Window

**v2:** Use `?id=` query parameter:

```http
GET /api/ui/interactive/v2/data?id={windowId}
DELETE /api/ui/interactive/v2/window?id={windowId}
DELETE /api/ui/interactive/v2/data?id={windowId}
```

---

## Troubleshooting v2 Issues

| Error | Cause | Solution |
|-------|-------|----------|
| 404 on v1 | Server only supports v2 | Use v2 endpoints |
| 422 "Window ID was not provided" | Save payload wrapped in object | Send just the GUID string for v2 |
| 500 on tab change | Using PagePath wrapper | Use PageName directly for v2 |
| Field change doesn't persist | Missing TabName | Include TabName in change request |

---

## Operational Patterns

Patterns discovered through production use of the Interactive API. These cover behaviors that are not documented in the official SDK but are consistent and reproducible.

### Tab Unlock Sequences

Certain windows have tabs that start disabled and unlock progressively as prerequisite fields are populated. The API communicates unlock state via `tabpageenabled` events in responses.

**Example: JobContractPricing**

On window open, 7 tabs are disabled: `CUSTSHIPTOCONSIGN`, `BINS`, `VALUES`, `BIN_ITEMS`, `ITEM_BIN_NOTES`, `SHIPTOCONSIGNCONTROL`, `CONSIGNMENTISSUES`. The unlock sequence is:

1. Set `contract_no` on `FORM` — enables `CUSTOMER_SHIP_TO`
2. Create a customer/ship_to combination on `CUSTOMER_SHIP_TO`, then set `customer_id` and `ship_to_id` on `FORM` — enables `SHIP_TO_ITEM`
3. Set `item_id` on `SHIP_TO_ITEM` and dismiss the scan lookup dialog — enables `VALUES`, `BINS`, `BIN_ITEMS`, `ITEM_BIN_NOTES` simultaneously

> **Important:** P21 rejects setting `customer_id` or `ship_to_id` on the FORM header directly. You must create the combination on `CUSTOMER_SHIP_TO` first. Error: *"Before selecting a Customer ID or Ship To ID, make sure that the combination exists in the Customer/Ship To tab."*

**Example: JobContractPricing — EXISTING contract (BINS editing).** The sequence above is the *creation* flow. For an existing contract, the combination already exists and the recipe differs (verified; credit: [Alex Westemeier](https://github.com/AWestemeier)):

1. Load the contract by setting `job_no`, `customer_id`, and `ship_to_id` on `FORM/d_dw_job_price_hdr` (three separate change calls). **Load by `job_no`, not `contract_no`** — renewals can leave the same `contract_no` on two header rows, while `job_no` is unique.
2. Change to the `CUSTOMER_SHIP_TO` tab and **select the ship-to's grid row** — the BINS tab only unlocks after the ship-to row is selected. Skipping this (or loading by `contract_no` alone) leaves it disabled with *"Tab page is disabled and cannot be selected."*
3. Per line: `JOBPRICELINE` tab → select the line's row → `BINS` tab → the grid is **filtered to the selected ship-to**, so it has exactly one row per line — `select_row("bins", 1)` always targets the right bin. Edit the quantity fields.
4. One `save()` at the end persists every edit in the session (save per ship-to on large runs so a mid-run failure doesn't lose everything).

> For bulk bin-quantity changes, the Transaction API with `IgnoreDisabled: true` is faster — see [Editing Bin Quantities](03-Transaction-API.md#editing-bin-quantities-on-an-existing-contract). Use this interactive recipe when a Transaction-API edge case appears or the contract is expired-adjacent work that needs window logic.

**Detecting tab unlock events** — an event parser plus the single change call that triggers the unlock; it runs inside an established session and window:

> Full runnable version of that change call: [Linking Price Page to Price Book](#example-linking-price-page-to-price-book)

<!-- tabs -->

#### Python

```python
def check_tab_unlocks(result: dict) -> list[str]:
    """Extract tab unlock events from an API response.

    Args:
        result: The parsed JSON response from a change/save operation.

    Returns:
        List of tab names that were just enabled.
    """
    unlocked: list[str] = []
    for event in result.get("Events", []):
        if event.get("Name") == "tabpageenabled":
            for kv in event.get("Data", []):
                if kv.get("Key") == "pagename":
                    unlocked.append(kv["Value"])
    return unlocked


# Usage: monitor unlocks as you populate fields
result = await client.put(
    f"{ui_url}/api/ui/interactive/v2/change",
    headers=headers,
    json={
        "WindowId": window_id,
        "List": [{
            "TabName": "FORM",
            "DatawindowName": "form",
            "FieldName": "contract_no",
            "Value": "1001"
        }]
    }
)
response = result.json()
unlocked = check_tab_unlocks(response)
# unlocked == ["CUSTOMER_SHIP_TO"]
```

#### C\#

```csharp
public List<string> CheckTabUnlocks(JsonElement result)
{
    // Extract tab unlock events from an API response.
    var unlocked = new List<string>();
    var events = result["Events"] as JsonElement ?? new JsonElement();

    foreach (var evt in events)
    {
        if (evt["Name"]?.ToString() == "tabpageenabled")
        {
            var data = evt["Data"] as JsonElement ?? new JsonElement();
            foreach (var kv in data)
            {
                if (kv["Key"]?.ToString() == "pagename")
                    unlocked.Add(kv["Value"]!.ToString());
            }
        }
    }
    return unlocked;
}

// Usage: monitor unlocks as you populate fields
var payload = new JsonElement
{
    ["WindowId"] = windowId,
    ["List"] = new JsonElement
    {
        new JsonElement
        {
            ["TabName"] = "FORM",
            ["DatawindowName"] = "form",
            ["FieldName"] = "contract_no",
            ["Value"] = "1001"
        }
    }
};
var content = new StringContent(payload.ToString(), Encoding.UTF8, "application/json");
var response = await http.PutAsync($"{uiUrl}/api/ui/interactive/v2/change", content);
var result = JsonElement.Parse(await response.Content.ReadAsStringAsync());
var unlocked = CheckTabUnlocks(result);
// unlocked == ["CUSTOMER_SHIP_TO"]
```

<!-- /tabs -->

**General guidance:** Always check `tabpageenabled` events when working with multi-tab windows. Do not attempt to switch to a disabled tab — the API will return an error. Query the window definition (`GET /api/ui/interactive/v2/window?id={windowId}`) to see current tab states via `TabPageList[].Enabled`.

### add_row with Status=2 (Failure)

When calling `add_row`, P21 returns `Status: 2` (Failure) if the **previous** row has incomplete or invalid data. Despite the failure status, the new row **is still created** and ready for data entry. This is expected P21 behavior, not a hard error.

**Example:** `add_row("bins")` returns Status=2 with message *"Required value missing for Bin ID on row 1"* — but row 2 is created and editable.

**Guidance:** When adding multiple rows in sequence, expect Status=2 on subsequent `add_row` calls if prior rows are not fully populated. Do not treat Status=2 as a fatal error in this context — check the messages to determine whether the failure is about the previous row's validation or a real problem. Drop-in replacement for the plain add-row call, taking an existing `window_id`:

> Full runnable version of that call in context: [Linking Price Page to Price Book](#example-linking-price-page-to-price-book)

<!-- tabs -->

#### Python

```python
import logging

import httpx

logger = logging.getLogger(__name__)


async def add_row_tolerant(
    window_id: str,
    datawindow_name: str,
    headers: dict[str, str],
    client: httpx.AsyncClient,
    ui_url: str,
) -> dict:
    """Add a row, tolerating Status=2 from incomplete previous rows.

    Args:
        window_id: The active window ID.
        datawindow_name: Target datawindow (e.g., "bins").
        headers: Request headers with auth token.
        client: httpx async client.
        ui_url: UI server base URL.

    Returns:
        Parsed response dict.

    Raises:
        RuntimeError: If the failure is not a previous-row validation issue.
    """
    response = await client.post(
        f"{ui_url}/api/ui/interactive/v2/row",
        headers=headers,
        json={"WindowId": window_id, "DatawindowName": datawindow_name},
    )
    response.raise_for_status()
    result = response.json()

    status = result.get("Status", 0)
    if status == 2:
        messages = [m.get("Text", "") for m in result.get("Messages", [])]
        # Previous-row validation warnings are expected — row was still added
        if any("required value missing" in m.lower() for m in messages):
            logger.info(
                "add_row returned Status=2, row added"
            )
            return result
        # Unexpected failure — raise
        raise RuntimeError(f"add_row failed: {messages}")

    return result
```

#### C\#

```csharp
public async Task<JsonElement> AddRowTolerantAsync(
    string windowId,
    string datawindowName,
    HttpClient http,
    string uiUrl)
{
    // Add a row, tolerating Status=2 from incomplete previous rows.
    var payload = new JsonElement
    {
        ["WindowId"] = windowId,
        ["DatawindowName"] = datawindowName
    };
    var content = new StringContent(payload.ToString(), Encoding.UTF8, "application/json");
    var response = await http.PostAsync($"{uiUrl}/api/ui/interactive/v2/row", content);
    response.EnsureSuccessStatusCode();

    var result = JsonElement.Parse(await response.Content.ReadAsStringAsync());
    var status = result["Status"]?.Value<int>() ?? 0;

    if (status == 2)
    {
        var messages = result["Messages"]?
            .Select(m => m["Text"]?.ToString() ?? "")
            .ToList() ?? new List<string>();

        // Previous-row validation warnings are expected — row was still added
        if (messages.Any(m => m.Contains("required value missing", StringComparison.OrdinalIgnoreCase)))
        {
            Console.WriteLine($"add_row returned Status=2 (previous row incomplete), row added");
            return result;
        }
        // Unexpected failure — raise
        throw new InvalidOperationException($"add_row failed: {string.Join("; ", messages)}");
    }

    return result;
}
```

<!-- /tabs -->

### Response Window Types

Response windows fall into distinct categories based on what interactions they support. All four types are `POST /tools`-drivable under `ResponseWindowHandlingEnabled: true`; what varies is whether there's a *form* to fill in before dismissing.

| Type | Example | Buttons | Field Input | Dismiss Method |
|------|---------|---------|-------------|----------------|
| **Button-only dialog** | `w_rule_callback_response` | `cb_1` through `cb_5` | N/A | `POST /tools` with button name |
| **Form + button dialog** | `w_inventory_scan_lookup` | `cb_ok`, `cb_cancel` | See editability note below | `POST /tools` with button name |
| **Editable form dialog** | `w_notepad_response_lite` | `cb_select_all`, `cb_ok` | **Editable with `TabName: null`** | Fill fields, then `POST /tools` |
| **Message box** | `w_message` | `cb_1`/`cb_2`/`cb_3` (Yes/No/Cancel, varies) — discoverable via `GET /tools` | N/A — `GET /window?id={id}` returns empty `Datawindows`/`TabPageList` | `POST /tools` with button name when `true`; auto-answered with the default when `false` |

**Editability (reconciled July 2026):** earlier testing (April 2026) concluded form-type response windows could only be dismissed — `GET /data` returned 400 and `PUT /change` returned 500 with *"Tab with name FORM does not exist"*. Those change attempts addressed the popup's fields with `TabName: "FORM"`. Later work showed form-style response windows **are editable** when the change request uses **`TabName: null`** with the popup's window ID — verified end-to-end on `w_notepad_response_lite` (see [PurchaseOrder Notepad Writes](#purchaseorder-notepad-writes-header-vs-line)). If a popup's fields reject edits, retry with `TabName: null` before concluding the window is dismiss-only.

**Message box (`w_message`) — reconciled September 2026:** under `ResponseWindowHandlingEnabled: true`, a `w_message` blocks (`Status: 3`, `windowopened` event), `GET /window?id={id}` returns its `Definition.Name: "w_message"` and `Title`, `GET /tools?windowId={id}` lists its buttons, and `POST /tools` answers it — the same four calls as every other row. It has no fields, so it's the one type `TabName: null` doesn't apply to. See the [worked example](#worked-example-w_message-save-changes-before-closing) above.

**Inspecting and dismissing response windows** — takes the `response_window_id` from a `windowopened` event, so it only runs once something has opened a popup:

> Full runnable version: [Recipe: Add a Header Note](#recipe-add-a-header-note)

<!-- tabs -->

#### Python

```python
import logging

import httpx

logger = logging.getLogger(__name__)


async def handle_response_window(
    window_id: str,
    response_window_id: str,
    headers: dict[str, str],
    client: httpx.AsyncClient,
    ui_url: str,
    button: str = "cb_cancel",
) -> dict:
    """Inspect a response window and dismiss it via button click.

    Args:
        window_id: The parent window ID.
        response_window_id: The response window ID from the windowopened event.
        headers: Request headers with auth token.
        client: httpx async client.
        ui_url: UI server base URL.
        button: Button name to click (default: cb_cancel).

    Returns:
        Parsed response from the tool click.
    """
    # Step 1: Discover available buttons
    tools_resp = await client.get(
        f"{ui_url}/api/ui/interactive/v2/tools",
        headers=headers,
        params={"windowId": response_window_id},
    )
    tools_resp.raise_for_status()
    tools = tools_resp.json()
    available = [t.get("Name") or t.get("ToolName") for t in tools]
    logger.info("Response window %s has buttons: %s", response_window_id, available)

    # Step 2: Click the desired button
    click_resp = await client.post(
        f"{ui_url}/api/ui/interactive/v2/tools",
        headers=headers,
        json={"WindowId": response_window_id, "ToolName": button},
    )
    click_resp.raise_for_status()
    return click_resp.json()
```

#### C\#

```csharp
public async Task<JsonElement> HandleResponseWindowAsync(
    string windowId,
    string responseWindowId,
    HttpClient http,
    string uiUrl,
    string button = "cb_cancel")
{
    // Step 1: Discover available buttons
    var toolsResp = await http.GetAsync(
        $"{uiUrl}/api/ui/interactive/v2/tools?windowId={responseWindowId}");
    toolsResp.EnsureSuccessStatusCode();

    var tools = JsonElement.Parse(await toolsResp.Content.ReadAsStringAsync());
    var available = tools.Select(t => t["Name"]?.ToString() ?? t["ToolName"]?.ToString()).ToList();
    Console.WriteLine($"Response window {WindowId} has buttons: {Buttons}",
        responseWindowId, string.Join(", ", available));

    // Step 2: Click the desired button
    var payload = new JsonElement
    {
        ["WindowId"] = responseWindowId,
        ["ToolName"] = button
    };
    var content = new StringContent(payload.ToString(), Encoding.UTF8, "application/json");
    var clickResp = await http.PostAsync($"{uiUrl}/api/ui/interactive/v2/tools", content);
    clickResp.EnsureSuccessStatusCode();

    return JsonElement.Parse(await clickResp.Content.ReadAsStringAsync());
}
```

<!-- /tabs -->

> **Note:** The `GET /tools` endpoint uses `?windowId=` (not `?id=`). See the [query parameter inconsistency note](#data-operations-v2-recommended) in the Endpoints section.

### UOM Auto-Population

When setting `item_id` via the Interactive API, P21 validates the unit of measure against the item's valid UOM list. Setting an invalid `uom` value results in HTTP 422 with *"Invalid uom value"*.

**Best practice:** Do **not** set `uom` explicitly — let P21 auto-populate it from the item master data. The API fills in the item's default selling or purchasing UOM automatically after `item_id` is set. Only override `uom` if you have confirmed the target value exists in the item's UOM list.

### Timeout Recommendations

Recommended HTTP timeouts based on production experience with large payloads:

| Operation | Recommended Timeout | Notes |
|-----------|-------------------|-------|
| `submit_transaction` (Transaction API, 100+ lines) | 300s | Large payloads with many line items |
| `save_data` (Interactive API) | 120s | Business logic validation can be slow |
| `select_row` / `change_fields` | 60s | Individual field operations |
| Default for all operations | 60s minimum | P21 server processing varies by load |

> These are guidelines from production use. Adjust based on data volume and server performance. The default `httpx` timeout of 5 seconds is almost always too low for P21 operations.

---

## Related

- [Authentication](00-Authentication.md)
- [API Selection Guide](01-API-Selection-Guide.md)
- [Transaction API](03-Transaction-API.md)
- [Production & Labor API](12-Production-Labor-API.md) - TimeEntry, ProductionOrder, and labor services
- [Batch Processing Patterns](09-Batch-Processing-Patterns.md) - Production batch processing, async client, error recovery
- [examples/python/interactive/](https://github.com/mrwuss/p21-api-documentation/tree/master/examples/python/interactive/) - Working examples
