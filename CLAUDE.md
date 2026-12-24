# Project: P21 API Documentation

> Comprehensive documentation and working examples for all P21 APIs.

## Quick Context

This project provides developer-focused documentation for Prophet 21's integration APIs. All content is based on official Epicor SDK documentation and verified working implementations - no guesses or assumptions.

## How to Navigate (read this before opening docs)

The numbered docs are the deep *manual* — several exceed 1,000 lines. **Do not read a whole doc for one task.** The routing flow is:

1. Read this file (you're here).
2. Open **[docs/INDEX.md](docs/INDEX.md)** — a task → section-anchor map.
3. Load **only the linked section(s)** your task needs.

When editing docs, keep INDEX.md's anchors in sync (renaming a heading breaks its index entry), and add an index row for any new task-worthy section.

The APIs covered and when to use each: [README](https://github.com/mrwuss/p21-api-documentation/blob/master/README.md#apis-covered) and the [selection guide](docs/01-API-Selection-Guide.md).

## Where the detail lives

| Topic | File |
|---|---|
| Known issues and verified hazards: the routing table to the docs | `.claude/rules/hazards.md` (loads when you open `docs/`, `examples/`, `definitions/` or `postman/`) |
| Project structure: every folder and the repo tooling in `scripts/` | `.claude/rules/structure.md` |

> **API behavior facts live in `docs/`, never in this file or in `.claude/rules/`** — one source of truth prevents drift. When you verify something new, write it into the linked doc and add an INDEX.md row.

## Running Scripts

Install `requirements.txt` and copy `.env.example` to `.env` with your P21 credentials. Confirm that `P21_BASE_URL` names a test tenant before you run an example.

```bash
python examples/python/odata/01_basic_query.py
```

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `P21_BASE_URL` | Yes | Test or production base URL from local settings |
| `P21_USERNAME` | Yes* | P21 API username |
| `P21_PASSWORD` | Yes* | P21 API password |
| `P21_CONSUMER_KEY` | No | Consumer key GUID (alternative to username/password) |
| `P21_CONSUMER_USERNAME` | No | P21 username for consumer key auth (required for Interactive API) |
| `P21_VERIFY_SSL` | No | Set `true` to verify TLS certificates; example ships `false` for test tenants |

*Not required when using consumer key authentication. See [Authentication docs](docs/00-Authentication.md).

## Content Sources

All documentation is derived from:
1. **Official SDK Docs**: Epicor P21 SDK documentation
2. **Working Code**: Verified production implementations
3. **Actual Testing**: Verified against P21 test environments
4. **The community**: P21WWUG forum topics, conference sessions, and colleagues' scripts — a **lead, never a fact until re-verified here**. Cite the person (public profile only; never link a private repo), state the build you verified on, and say so inline when you *couldn't* verify. See [CONTRIBUTING § Provenance and Attribution](https://github.com/mrwuss/p21-api-documentation/blob/master/CONTRIBUTING.md#provenance-and-attribution).

## Key Principles

- **Facts only** - No guesses about undocumented behavior
- **Verified examples** - All code runs without errors
- **Real payloads** - Request/response examples from actual API calls
- **Known issues documented** - Session pool contamination, async limitations
