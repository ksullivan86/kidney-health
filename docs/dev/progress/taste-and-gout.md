# Spicy food, acidic food and gout

Status: in progress. The design is [note 69](../research/69-spicy-acid-gout.md).

* Done: server rules, profile field (schema step 75), settings, the browser twins, the two choices in Settings, the gout field in Profile,
  iCloud key lists, help, docs, handbook, vectors.
* Next: full tests, a walk through in a browser, the pull request, then the same in Feed Me (ask the roadmap thread before opening that one).
* Decided: gout is in the profile and never in iCloud. Points are small and join the preference term, so limits win. No purine numbers.
* Check with: `python -m pytest -n 4 --dist loadfile`, `python -m pytest -m safety`, `node tests/js/run_vectors.mjs`.
