# ccda-organizer-time

Status: complete

Task: ROADMAP "Health-data imports: what is left": read a C-CDA result dated only on its Result Organizer.

## Done
- `app/static/js/engine/ccda_labs.js`: `dateOf(obs, today, tz, organizer)`: own effectiveTime value, else own low; else the nearest
  enclosing organizer *if it carries the Result Organizer templateId* (low, else value, else high); else "no date" as before. An own
  date that is bad is still refused (own wins). observationsOf now carries the nearest organizer.
- `tests/js/gen_ccda_labs_vectors.mjs`: `timedOrganizer(time, ...)`, `undatedLabs`; two old cases ("blank" and "the day") now use an
  undated organizer so they still pin "no date"; four new cases. Vectors regenerated (35 cases).
- `tests/test_ccda_labs_ui.py`: "high" added to the allowed element set.
- `tools/e2e/regress.py`: the 2026-03-15 HbA1c is now dated only on its own organizer (same expected page text).
- Verified: `node tests/js/run_vectors.mjs` (ccda 37 checks), pytest tests/test_ccda_labs.py tests/test_ccda_labs_ui.py tests/test_frontend_shell.py.

## Decisions
- A nullFlavor effectiveTime on the observation falls back too (R2.1 makes it 1..1, so files that date the organizer write a nullFlavor).
- Only a Result Organizer (templateId ...4.1) lends its date, and only the nearest organizer.

## Also done
- Chromium walk `regress.py --only 375-light --no-pytest --no-probes`: 149 passed, 0 failed.
- pytest: test_ccda_labs, test_ccda_labs_ui, test_fhir_labs, test_handbook_content, test_frontend_shell pass.
- Docs: targets-and-labs.md (Day bullet, with the HL7 sources checked 2026-12-07), ARCHITECTURE.md (C-CDA contract), handbook
  targets-and-warnings.md, ROADMAP (struck), CHANGELOG Unreleased/Changed.
- Committed locally, not pushed (orchestrator pushes).
