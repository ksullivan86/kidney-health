# 68 Shared households

Asked for by the owner on 2026-12-26: "i dont want it to be mine it should belong to anyone who is given access, the person who invites
people just started it. make it so it cant be removed it someone is still a member. it should be easy to invite anyone who is already on the
server to the household and select there user name and they should get a notification in there ios app, web app and or email and they should be
able to easily accept". And, for two homes with two pantries: open "the pantry of the home/household you are currently in", by location, "but
also switchable".

It changes the household of [note 44](44-kitchen-wall-link.md) §2.1 and the homes of [note 47](47-homes.md).

## Whose it is

| Before | Now |
|---|---|
| Owners rename, invite, add homes, make Kitchen Wall tokens | Everyone in it does |
| An owner can take someone out | Nobody can. The server's admin can, for the day it is really needed |
| The last owner cannot leave | Anyone can leave at any time |
| Ends when the last one leaves | The same. There is no way to delete it before that |

The step that moves existing households over makes everyone the same. It keeps one thing as it was: whose recipes a Kitchen Wall shows.
Owners' were shown and members' were not, and nobody should find their recipes on the wall because of an update.

## Inviting

* **A list of names, and nothing else.** Name and user name of the active accounts, for people who are in a household. No word about who is
  in which household. That someone uses this app at all can say something about their health, so the admin can turn the list off, and it is never
  shown while strangers may register. With it off, an unknown name gets the same answer as a known one.
* **The person has to say yes.** Nothing is shared before that. Joining from another household asks a second time.
* **7 days, one at a time.** A "no" shows to the household, and asking again starts over. An invite ends when its sender leaves.
* **The alert names nobody,** because it can show on a lock screen: "You are invited to join a household. Open the app to answer." At most one
  a day for each person and household, so it cannot be used to pester someone.

| Where they are told | Needs |
|---|---|
| Card at the top of Today, line on Add | Nothing |
| Browser notification | Notifications on in that browser, `REMINDERS_ENABLED` |
| Email | A confirmed address, `EMAIL_ENABLED` |
| iPhone notification | Notifications allowed, the app paired both ways |

**Why the iPhone notification can be late.** A server can only wake an iPhone app through Apple's push service, with a key of the app's maker
on every server that runs this. We have no such key to give out. So the app looks itself, at most once an hour, when iOS lets it run in the background
(`BGAppRefreshTask`). Apple chooses the time from how often the app is used, and never runs it after it was swiped away
([Apple](https://developer.apple.com/documentation/backgroundtasks/bgapprefreshtask)).

## Finding it

The first release hid the part of Settings in the iPhone app when it had no server, or an older one. The owner looked and found nothing: "i
dont see how you can join a household, nothing in settings says this" (2026-12-26). So:

* **Settings → Household is always there,** above Account, and its button is the first in the menu at the top. Only the demo and a server without accounts have none.
* **It says what is missing** and has one button: connect, connect again, or try again. When the app gets connected it draws itself again.
* **Joining comes first.** Three steps with the person's own name in them, before any invite came. Then a code, then starting one.
* **Someone already in one** reads how to move to another.

## The home you are in

* **Compared on the phone.** The server has where the homes are. The phone has where it is. Only the phone puts the two together, and it never sends
  or keeps its own position.
* **Rough on purpose.** A home's place is rounded to 3 decimals, about 100 m. That tells a house from a lake cabin and does not point at
  a front door. The wall never gets it.
* **One look, while the app is open.** "When In Use" permission, asked only from a tap, one position to about 100 m, kept in memory for 5 minutes.
* **Within 1 km counts as there.** A phone that gives only a rough position (Precise Location off) counts when just one home fits.
* **The person's tap wins.** A home picked by hand stays until the phone is at another home. Without a position, the pantry opens at the home the
  household is at that day, as before.
* **The day's home stays a choice.** Food you log comes out of the pantry of the day's home, for everyone. When the phone is somewhere else, the
  page offers **We are at Lake today** and does not change it by itself: one person at the store near the lake should not move the whole house.

## Kitchen Wall

Its token stays tied to its household. A token set on the server used to find its household by name at every start. Now anyone can rename
a household, so the row keeps the name it was first found by (`asked_name`).

## Not built

* Being in two households at once. Two homes in one household cover the house and the lake.
* Instant iPhone notifications, for the reason above.
