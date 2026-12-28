# 65 Peptides

Sully asked on 2026-12-26 for logging and charts for people who take peptides, "not just a GLP1 many others". The rules come from
[two-apps.md](../two-apps.md): it records, it does not advise.

## What others do

Trackers for GLP-1s and other peptides offer an injection log, places to inject, reminders, side effects, weight charts, a vial
calculator and a curve of the estimated level in the body. We took the log, the places, the schedule and the charts.

We left out:

* **The vial calculator and any amount the app works out.** A slip there is a wrong dose. The rule forbids it.
* **The estimated level.** It needs a half-life for each peptide. For many of them no good number exists, and a curve looks like fact.
* **A list of peptides with usual amounts.** The name is free text.

## Data

Schema step 71. `peptide_logs` has one row each time: date, time, name, amount, unit, place, note. `peptide_schedules` has one number of
days for each name. A name is the same in any letter case, and keeps its first spelling. An amount keeps four decimals.

Insulin is refused by name and by brand (`INSULIN_NAME` in `app/models.py`, and its twin in `js/engine/peptides.js`), because this app
keeps no insulin amounts. A new brand goes in both.

No unit is chosen for a new name. "mg" and "mcg" are a thousand times apart, so the person picks.

## On the Health history page

All of it is in the browser, `js/engine/history.js`:

* `addPeptides`: each name becomes a measure, the sum logged each day in the unit used last. Other units are counted, not converted.
* `changes`: a first log, or a new amount that the next log repeats. One odd day is not a change.
* `daysSince`: a measure's average by days since the last log, up to the usual gap and at most 14 days. It needs 3 days for each bar. It
  is hidden for something taken daily.
* "Days with" leaves out the time before the first log. Otherwise it would compare taking it with not having started.

## Privacy

It is like the blood sugar log: never to an AI, the assistant or the Care team, never in iCloud, never in the app's own log. It is in the
person's export and import, and goes with the account.

In the iPhone app the server's log is the phone's log while the two are paired both ways. Logs made before that, or offline, are sent
once.

## The reminder (schema step 73)

The owner asked on 2026-12-26: "if its optional then yes". It is a tick on the peptide's own card, off by default.

* It goes out once, on the last log plus the person's own number of days, at the time they chose. A log on that day or later stops it.
* The words are "Time to log your peptide." A lock screen is public, so there is no name, and there is never an amount.
* In a browser the server sends it (`app/peptides.py people_due`, `app/reminders.py run_due`). In the iPhone app the phone gives it by itself
  (`js/mock/phone_reminders.js`), also when the log is on a server: the phone keeps only the dates and times.
* An import does not turn reminders on.

## Logging again (2026-12-27)

The owner asked for earlier doses "to repeat or add and edit", and for the log to be on Add.

* **Add has a Peptides card**, below the ways to add food, only for someone who logged one in the last 180 days. It replaces the Peptide
  button. That button stayed hidden until Today had been opened, although the app opens on Add. Blood sugar had the same fault.
* **Log again** is one tap: the last name, amount and unit, with the date and time of now. Undo is in the same row.
* **The place is asked for, not copied,** when it is a place on the body. People change it each time, and a copied place would be a wrong
  record. By mouth, nose and skin are copied.
* **Your earlier logs** in the sheet are the person's own, each name, amount and unit once, newest first. A tap fills the boxes, and nothing is
  saved until Save.
* All of it is in the browser, from the logs the server already gives. No schema step and no new route.
