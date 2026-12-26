# 66 Several years at a glance, and the full history from Whoop and Withings

Asked for by the owner on 2026-12-26, after seeing the first Health history: "i want to see trends and long term data and trends. most
eaten foods, when most cal are eaten, active days, cal burn(whoop data, make more chart and use more whoop data, use the withings data i
want an overall view of the health for multi years".

## What the companies give

| | Whoop v2 | Withings `getmeas` |
|---|---|---|
| How far back | Everything the account has. No `start` means no limit | Everything. `startdate` and `enddate` |
| Order and size | Newest first, 25 a page | By page, with an offset |
| Limits | 100 requests a minute, 10,000 a day | Not published for this call; an answer 601 means slow down |
| More with today's permission | Sleep stages, sleep needed, efficiency, consistency, breathing rate, blood oxygen, skin temperature, average heart rate, zones, distance | Body fat (6), muscle (76), water (77), bone (88) |
| Needs a new permission | Nothing we use | Steps, activity and sleep (`user.activity`) |

Sources: Whoop's [API reference](https://developer.whoop.com/api) and [rate limits](https://developer.whoop.com/docs/developing/rate-limiting);
Withings' [API reference](https://developer.withings.com/api-reference).

Asking everyone to connect again for steps is a poor trade while Whoop or the phone gives activity, so that is left for later.

## Choices

1. **Older data comes in steps.** Up to three a company every 10 minutes, newest first, and it carries on after a restart. New data
   always comes first. A failure waits 6 hours and does not touch the connection's status.
2. **Computed on read.** Six years of full days take about 0.2 seconds by month and 0.1 seconds by day (570 kB before compression). A
   stored summary would be more writes on the lab's disk and one more thing to keep right.
3. **An active day** is a workout, a strain of 10 or more, or "I was more active today". Whoop calls 10 to 13 moderate
   ([WHOOP 101](https://developer.whoop.com/docs/whoop-101)). Finished Whoop days without any of these are 0. Days without a Whoop and
   without a tap are unknown and left out.
4. **Recovery bands** are Whoop's own: 67 to 100, 34 to 66, 0 to 33
   ([Whoop](https://www.whoop.com/au/en/thelocker/how-does-whoop-recovery-work-101/)). They are drawn as three steps of one colour. Red and
   green would judge the day.
5. **Time of day is when the food was logged.** The log keeps a meal, not a time. Food logged on a later day would put breakfast at
   midnight, so it is left out, and the page says so.
6. **A month is one point, and an empty month is a space.** No line crosses it. A month on its own is a dot.
7. **The last 12 months against the 12 before.** Whole years, so summer is not compared with winter. It takes 10 days in each.
8. **One colour.** Parts of a bar are steps of it. A second line is grey and dashed, so colour is never the only difference.
9. **No verdicts.** The page says up, down or the same. It does not say better or worse, and names no cause.
