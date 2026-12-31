# Numbers that disagree between screens (audit, 2026-12-31)

Asked by the owner after protein typed by hand did not show on every screen. Check: `python tools/e2e/numbers_agree.py` (about two minutes).

Found by setting every target to a number of its own and reading each screen, on the web and in the iPhone app's page. All were in both
apps unless it says Feed Me.

1. Plan and the bars on Trends held an active day, or a day of the weekly planner, against the usual targets. Today used the day's own.
2. "Days over" in the summary (Today, Trends, Visit prep) did the same.
3. Plan several days planned every day against the first day's targets.
4. Ask: "check this meal" used the usual targets, and "today" the day's own.
5. The iPhone app's page showed the usual targets for up to 15 minutes after an active day was set on another device.
6. Protein is usually "at least". It was left out of "Left today" (Feed Me), the plan's "day with this plan", Plan from a menu, a Health coach's
   view of a day and of a suggestion. Plan's label for it had no number.
7. Feed Me: with only calories and macros set, meal ideas said that no targets were set.
8. Feed Me: with a weight goal on, "Suggest targets" listed new calories and macros that it did not fill in, and its protein choice put in
   amounts for other calories than the goal's.
9. "Using the targets in your profile" named numbers that are not in the profile on such a day.

Fixed at the source: `activity.targets_by_day` (twin `_targetsOn`), `KH.rules.targetOf`, `M.dayTargetPulls`.
Averages still compare with the usual target. Not checked on a real iPhone or iPad.
