# 64 Health history: detailed analytics over everything recorded

Asked for by the owner on 2026-12-26: "a cool health history or something that adds a whole bunch of analytics ... detailed analytics
where i can deep dive into the data".

## What other apps offer

| App | What it does with a person's numbers |
|---|---|
| WHOOP | A trend view per measure over a week, month or 6 months, and Journal impact: recovery on days with a behaviour against days without |
| Exist | A list of what goes with what ("you sleep more on days you ..."), with how sure it is |
| Correlate, Bevel | Two measures against each other, also a day apart |
| Gyroscope | One page a day with everything on it |
| Shotsy and other peptide apps | Weight, side effects and doses on one time line |

Common gaps: they count missing days as zero, call a link a cause, and list so many links that some are chance.

## What was built

Five looks at one set of numbers: Overview, One measure, Compare, Before and after, One day. See ARCHITECTURE.md, "Health history".

## Choices

1. **The server adds up days and the browser does the rest.** One read of about 125 kB for 400 full days (before compression) serves
   every look. Nothing is stored.
2. **A gap is a gap.** Averages say how many days they rest on. Today's running totals are left out until the day is over.
3. **Weights before and after dialysis are separate measures.** Fluid makes them differ, so one average would mislead.
4. **Changed more than usual.** The difference of two averages against its standard error, times two. Days next to each other are alike,
   so the count is first cut to `n (1 - r) / (1 + r)`, where `r` is how alike neighbours are. Without this, slow measures such as
   weight would always look changed.
5. **Moved with it.** Spearman rank correlation, because one odd day must not decide. At least 21 days with both. Same day, the day
   before and the day after are tried, and Benjamini and Hochberg (1995) limits chance finds to about 5 % over all pairs tried.
   Measures worked out from each other are never offered.
6. **Words before numbers.** "When Sleep was higher, Recovery tended to be higher" comes first, the coefficient last. The page says that
   a link is not a cause.
7. **No advice.** These limits are the project's own choices, not clinical numbers. The page never says that a number is good or bad.
8. **One chart, one measure.** Two measures are never on one chart with two scales.
9. **Only the person.** Shares do not open it. It would need its own permission, because it combines areas a person may have shared
   separately.

## Not built

* A share of this page with the Care team.
* Marks on the charts for days when something changed. Peptides (note 65) add the first ones.
