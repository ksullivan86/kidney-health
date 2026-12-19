# 54 · Blood sugar: log it, see it on a chart, see when it was low or high

| | |
|---|---|
| Status | Planned 2026-12-19. Step 1 in progress. |
| Owner's words | "a blood sugar log ... with Apple Health" (2026-12-19). On the choice card the owner picked "Log, chart and low/high colors" and added: "make it so its not in the way of everyone who dosnt use it". |
| Changes | Note 10 left glucose out ("no glucose, insulin or medicines"). This note brings in glucose **readings only**. Insulin, medicines and dosing stay out, always (CLAUDE.md). |
| Sources | International Consensus on Time in Range ([TIR19](../../../handbook/sources.yml)); ADA Standards of Care 2026, section 6 ([A26-6](../../../handbook/sources.yml)). |

## 1. What it is

* A reading: date, time (optional), the number, when it was taken (**Fasting**, **Before a meal**, **After a meal**,
  **Bedtime**, **Other**), and a note.
* Shown in mg/dL or mmol/L, as the person picks. Stored in mg/dL. mmol/L = mg/dL ÷ 18.0 (one decimal).
* Each reading gets one of five colours and words. The numbers are the consensus ranges for people with diabetes (TIR19 table 1,
  A26-6 hypoglycaemia levels):

| Words | mg/dL | mmol/L |
|---|---|---|
| Very low | below 54 | below 3.0 |
| Low | 54 to 69 | 3.0 to 3.8 |
| In range | 70 to 180 | 3.9 to 10.0 |
| High | 181 to 250 | 10.1 to 13.9 |
| Very high | above 250 | above 13.9 |

* The words name the range and nothing more. The app never says what to do about a reading, never names a dose, and never
  warns against treating a low. A Low or Very low reading shows a link to the handbook page **Treating a low**.
* The ranges are the general consensus. A person's care team may set other targets; a later step can let the person change the
  range edges, as targets can be changed today.

## 2. Out of the way for everyone else

* No new setting. **Add → Blood sugar** is always there, at the end of the list.
* The **Blood sugar** card on Today and the chart in Trends only show for a person who has diabetes in their profile or who has
  saved at least one reading. Everyone else never sees them.
* In the iPhone app, Apple Health glucose is only read after the person taps **Read from Apple Health** on that card.

## 3. Data (one schema step)

`glucose_readings(id, user_id → users ON DELETE CASCADE, date, time, mg_dl REAL 20..600, context, note ≤ 200, source manual |
apple_health | import, source_key, created_at, updated_at)`, index on `(user_id, date)`, unique `(user_id, source_key)` when set.
At most 50 readings a day (a storage bound, not a clinical number).

Routes, all `current_user`, scoped by `user.id`, not yours is 404:

* `GET /api/glucose?start=&end=` → `{readings: [...], show: bool}`; each reading carries `band` (`very_low` … `very_high`).
* `POST /api/glucose`, `PUT /api/glucose/{id}`, `DELETE /api/glucose/{id}`.

The export and import carry the readings. The demo has a JS twin (`engine/glucose.js`, `mock/glucose.js`) checked by
`tests/data/glucose_vectors.json`. Readings are never sent to an AI provider or the assistant.

## 4. Steps

1. Server, twin, vectors, Today card, Add sheet, Trends chart with the in-range band, export and import, docs.
2. iPhone: read and write `HKQuantityTypeIdentifierBloodGlucose` through the existing Health bridge, after the person asks.
3. Feed Me gets both through the upstream merge.
