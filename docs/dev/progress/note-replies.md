Status: in progress

# Replies to notes, note alerts and food swaps (design note 37 phases 2a to 2c; design notes 21 and 29)

Branch `claude/project-thread-qw7wde` in both apps. Base: `claude/eating-pattern` here, `claude/cook-together` in Feed Me.

## Done

* Step 64 (`m064_note_replies.py`) and `app/care_notes.py`: a reply is a row of `care_notes` with `reply_to`.
* `app/note_alerts.py`: "you have a new note" by email or notification, off by default, at most one of each a day.
* Step 65 (`m065_swap_suggestions.py`) and `app/care_suggestions.py`: `swap_entry_id` makes a suggestion a food swap.
* The screens (`notes.js`, `suggestions.js`, `careplan.js`, `reminders.js`), the demo's twins, the iPhone app's allow list for replies.

## Decisions

* A reply needs the note read first, and a writer who can still read answers. Else the person is told to talk to them directly.
* A reply has the note's checks. One about a low says "If you are low now, treat it first."
* How new notes are told is chosen in the web app only. The iPhone app shows no choice.
* Alerts cover replies too, for whoever wrote the note.
* A swap never touches a food planned for a low, or one eaten, moved or changed since it was suggested.

## Checks

    python -m pytest tests/test_note_replies.py tests/test_note_alerts.py tests/test_care_swaps.py tests/test_care_notes.py
    node tests/js/care_notes_demo.test.mjs; node tests/js/notes_ui.test.mjs; node tests/js/server_care.mjs
    python3 tools/e2e/clinician_notes.py --out /tmp/kh-notes      # 42 checks
