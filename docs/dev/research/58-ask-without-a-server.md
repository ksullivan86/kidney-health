# 58 · Ask without a server

| | |
|---|---|
| Status | Built 2026-12-24. Not yet tried on a real iPhone. |
| Owner's words | "do everything on the roadmap" (2026-12-24). The item: Ask with Apple's on-device AI, your own AI key, or a local or cloud AI you point the app at, when no server is paired. |
| Builds on | The Ask chat (`app/ai/chat.py`), the phone's own AIs ([note 39](39-iphone-app-with-a-server.md) §6.5 and §6.6). |

## 1. What changed since note 39

Note 39 left Ask on the server, because the phone had none of the checks. Now it has all of them:

| Part | On the server | On the device |
|---|---|---|
| A low, an emergency | `safety_check` | `askjudge.js` `safetyOutcome` |
| The loop, the dose check, the number check | `app/ai/chat.py` | `js/engine/askjudge.js` |
| Looking things up | `app/mcp/tools.py`, `planner_tools.py` | `js/mock/ask_here.js` |
| The cards | `app/ai/chat_save.py`, `chat_entry.py`, `chat_shopping.py`, `chat_preference.py` | `js/mock/ask_here.js` |
| One message | `app/ai/routes.py` `run_chat` | `js/mock/ask_run.js` |

The two are held together by tests. `tests/data/ask_vectors.json` is made from the server's code and replayed on the twin.
`tests/test_ask_here.py` sets up the same person on both and compares about 90 calls. `tests/js/ask_run.mjs` runs whole messages.

## 2. The order

1. The app's own rules. A low or an emergency gets its card with no AI, even with AI off.
2. The server's AI, while the phone syncs both ways.
3. The person's own AI.
4. Apple's on-device model.

An AI that cannot be reached at its first call passes the message to the next. Later calls never move: a conversation is not
finished on another AI. The ticks on the Ask screen pick any mix (`?only=local,cloud,own,device`).

## 3. The person's own AI

* **A key** from OpenAI, OpenRouter or Nous Portal, or **an address the person types**. One at a time.
* The page sends the conversation, the person block, the condition and the date. The app adds the rules, the tools and the reply
  format from `ai-prompts.json`. The page cannot send a system message, a condition of its own or an odd date (`AskRequest`).
* The rules are the server's, word for word, except where they name a tool only a server has: recipe search, web search and
  sending feedback.
* It is asked for plain JSON and gets one chance to put a bad reply right, as on the server.
* The conversation is cut to 55,000 characters for a company's AI and 24,000 for one at home. The rules and tools add about 17,000.
  An AI at home needs a window of about 16,000 tokens.

**The typed address** (`AIAddress`):

* HTTPS anywhere. Plain HTTP only at home: a private IP address, a `.local` name or a name with no dots.
* The iOS exceptions in `KidneyHealth-Info.plist` are the same ranges. From iOS 17 an app must list IP ranges itself
  ([Apple](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking)).
* No name, password or question mark part in the address, and no redirects.
* A key is optional. A saved key is never sent to another provider or another typed host.
* The page is told the host and whether it is at home, so the consent sheet and the warnings say the right thing.

**Privacy.** Note 39's rules stay. Lab reports never go to it, wherever it runs. A request that holds the person's name or birth
month is not sent, and that covers what Ask looked up as well as what was typed.

## 4. Apple's on-device model

It reads about 4,096 tokens for everything, so Ask has a short form:

* Short rules (`prompts.CHAT_SHORT_PROMPT`) and one block of data of at most 5,000 characters: the last few messages and what was
  looked up. A long result loses whole parts, never half a number, and says that more was left out.
* The model fills in a flat form (`AskReply`), which cannot be badly shaped. `fromShort` turns it into the same step.
* It has every tool of the full form except remembering a taste, which needs a food's number.
* The same checks run on every answer.

## 5. Saving

Always a card first. Nothing is written until the person presses Save, and pressing twice saves once.

## 6. Not done

* A try on a real iPhone, with Apple's model and with an AI at home. The tests use stand-ins.
* The server's privacy filter for names of other people and places. The device sends only what the feature needs.
* A list of models to pick from. The person types the model's name.
