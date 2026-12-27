# 67 · Siri, hands free

| | |
|---|---|
| Status | Built 2026-12-26. Tried in the simulator. Not tried with a voice on a real iPhone. |
| Owner's words | "do we have siri shortcuts setup in the apps?" and "yes i want hands free shortcuts" (2026-12-26) |
| Builds on | The log on the phone (note 38), Ask without a server ([note 59](59-ask-without-a-server.md)), one target per nutrient (note 28 §4.5). |

## 1. What it does

Log food, water, weight and blood pressure, add to the shopping list, hear what is left today, and undo. The app does not open and the
phone is not touched. The five actions from 2026-12-19 that open the camera stay.

## 2. Apple's rules

* An app has at most ten App Shortcuts. Receipt and recipe became one, "Add this receipt / recipe", to stay at ten.
* Each phrase names the app. A phrase holds at most one value, and the value comes from a list the app gives Siri, never free words. So
  "Log two eggs in …" cannot be one sentence. "Log food in …" asks, and then takes any words.
* An action runs in the background when it does not set `openAppWhenRun`. `authenticationPolicy` says whether a locked phone may run it.

## 3. How it works

The log lives in the web page's storage, and a second writer would conflict with it. So Siri's action starts the app's one page with no
screen, and the page does the work. The screen takes the same page over when the app is opened.

Rules are in the page only: `js/engine/voice.js` (words) and `js/mock/voice.js` (what to look up, ask, save and say). Swift sends a
request, asks what the page asks, and says what the page says.

## 4. Safety

* **Nothing is saved on a guess.** A food is saved with no question only when what was said names it, or the person has eaten it before. When
  several fit, Siri offers them. When one fits but was not named, Siri asks "Did you mean …?". An unclear amount is asked.
* Siri says back each food with its amount and meal. **Undo** takes back the last save, unless it was changed since.
* **A low comes first.** "4 glucose tablets for a low" is saved with no question, as a low treatment, and said back. When the food is not
  known, Siri says to treat the low first and log it later. A low-treatment food is never held up by a question about it.
* A request sent twice saves once.
* What is left uses the targets of Today: one number, or a min and a max when the person set both. It gives numbers, no advice.
* Siri never speaks of insulin or medicine, and never stops anyone from logging a treatment for a low.
* Food look-up is the person's own foods, then USDA when it is on. No AI.

## 5. A locked phone

| | Phone locked | Phone unlocked | App's Face ID lock on |
|---|---|---|---|
| Log food, water, a reading, a shopping item | Yes | Yes | Yes |
| My usual or planned meal | No, it would say what is in the log | Yes | No |
| What is left, undo | iOS asks to unlock first | Yes | No |
| Names Siri knows | Kept on the phone | Kept on the phone | Cleared |

## 6. What only a real iPhone can show

* That Siri hears the app's name and the phrases.
* That iOS lets the page run long enough while the phone is locked or another app is open. The simulator test times this, but the simulator
  is not as strict.
* That one-sentence names ("Log coffee in …") are offered soon after a food is first logged.
