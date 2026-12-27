# Spicy food, acidic food and gout

Status: complete in Kidney Health (0.58.0); Feed Me follows. The design is [note 69](../research/69-spicy-acid-gout.md).

* Done: server rules, profile field (schema step 75), settings, the browser twins, the two choices in Settings, the gout field in Profile,
  iCloud key lists, help, docs, handbook, vectors.
* Also done: going back a version keeps the settings it knows (`_without_unknown_fields` in `app/settings_store.py`).
* Gout is in Feed Me only (the owner, 2026-12-27). It was taken out of Kidney Health after 0.58.0.
* Decided: gout is in the profile and never in iCloud. Points are small and join the preference term, so limits win. No purine numbers.
* Check with: `python -m pytest -n 4 --dist loadfile`, `python -m pytest -m safety`, `node tests/js/run_vectors.mjs`.
