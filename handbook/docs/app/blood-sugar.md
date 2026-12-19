---
title: Blood sugar
description: "Write down your blood sugar readings, see the range each one is in, and see them on a chart in Trends. The app never suggests a dose."
slug: blood-sugar
audience: [app-user, patient, caregiver]
applies_to: [all]
status: draft
reviewed_by: ""
reviewed_on: null
last_checked: 2026-12-19
fact_checked: 2026-12-19
sources: [TIR19, A26-6, ARCH]
---

# Blood sugar

**Add → Blood sugar** writes down one reading. The button shows when your profile says you have diabetes, or once you have
saved a reading. Anyone else can start from **Settings → Profile → Log a blood sugar reading**. Type the number, pick **mg/dL** or **mmol/L**, and say when you took it:
**Fasting**, **Before a meal**, **After a meal**, **Bedtime** or **Other**. A time and a note are optional. Nothing is saved until
you press **Save**.

The **Blood sugar** card on **Today** shows the day's readings. It only appears if your profile says you have diabetes or once you
have saved a reading, so it stays out of the way for everyone else.

## What the colours mean

Each reading shows the range it is in, in words and in colour. The ranges are the usual targets for people with diabetes
([time in range consensus][TIR19]; [ADA 2026 §6][A26-6]):

| Words | mg/dL | mmol/L |
|---|---|---|
| Very low | below 54 | below 3.0 |
| Low | 54 to 69 | 3.0 to 3.8 |
| In range | 70 to 180 | 3.9 to 10.0 |
| High | 181 to 250 | 10.1 to 13.9 |
| Very high | above 250 | above 13.9 |

Your care team may give you other targets. The app does not say what to do about a reading and never suggests a dose. A Low or
Very low reading shows a link to [Treating a low](../t1d/treating-a-low.md).

## Trends

**Trends** shows your readings on a chart with the in-range band shaded, how many were in each range, and a list of every reading.

## Your data

Readings stay on your server. They are in your export (`blood_sugar.csv` and `export.json`) and come back with an import. They
are never sent to an AI provider or the assistant. Reading them from Apple Health is planned.
