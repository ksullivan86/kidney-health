Status: complete

# Security audit of 2026-12-24 (both apps)

Asked by the owner: "make sure you also do a security audit". Scope: everything added since the audit of 2026-12-19, in Kidney
Health and Feed Me, and the running apps as a whole.

## How it was checked

* Read: the recipe book, recipe search, shopping lists, prices, receipts, menu and recipe photos, pack sizes, Ask's change card, the
  AI choices, the iPhone app's allow list and its scanner.
* Every `/api` route was sent about 12 broken requests (huge and negative numbers, control characters, very long text, SQL and
  script text, wrong types): 3,972 requests, signed in as an admin.
* A running server was asked from another site, with a false host name, without sign-in and for files outside the app.
* Known weak packages: `pip-audit` on both lock files. Keys and tokens: a search of the history since 2026-12-01.

## Found and fixed

| What | How bad | Where | Fix |
|---|---|---|---|
| `opentelemetry-api` 1.45.0, which FastAPI brings in, has two known faults (CVE-2026-114603, CVE-2026-126360) | Not rated here | Both | 1.46.1 |
| `pytest` 8.4.2 has a known fault (PYSEC-2026-1845). Only the tests use it | Not rated here | Both | 9.2.0 |
| The page reader follows redirects itself, so a recipe page could send it on to a home address | Medium | Both, before release | The address it ends at must be public too |
| The weekly scan of the published image was switched off in Feed Me | Medium | Feed Me | It now scans Feed Me's image |
| An id too big for the database gave a server error on four routes. Nothing was shown or changed | Low | Both | It is 404 |
| A recipe step with a 13-digit or longer number could stop that recipe from opening | Low | Both | No timer is made of it |
| Four host names of the owner's lab were in a public design note | Low | Kidney Health | Taken out. They stay in the history |

## Checked, no change needed

* Another person's lists, recipes, collections and prices are 404. `tests/test_isolation_v03.py` fails when a new table has no such test.
* Receipts and lab reports go only to the local AI. An admin's limit on cloud AI holds for "Try another AI" too.
* What the AI reads (a page, a menu, a receipt) is data. It can only fill a form the person checks.
* The browser code has no HTML sinks. The page's rules refuse inline scripts and other sites.
* Requests from another site are 403, a false host name is 400, and no sign-in is 401.
* No keys or tokens were found in either history.

## Left

* Feed Me's images are not signed (Kidney Health's are). They are pinned by digest in the lab.
* Feed Me has no CodeQL: GitHub runs it for free only on public repositories. The shared code is checked in Kidney Health.
* Not tested: a real iPhone, the lab's own set-up and sign-in service, and a break-in test by an outside firm.
