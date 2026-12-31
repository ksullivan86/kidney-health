Status: complete

# Who can see what, both apps (2026-12-31)

Asked by the owner. Kidney Health 0.69.0 and Feed Me 0.69.0.

A script made two households, an outsider and someone who left, each with marked data. It then called every `/api` route as each of them (all
verbs, ids 1 to 8) and every Kitchen Wall route, and looked for the marks and for changed rows.

* Done here: Kitchen Wall tokens end when their maker leaves, and the wall names only what the household shares (`app/kitchen.py`,
  `app/household.py`, tests in `tests/test_kitchen.py`). Feed Me's pantry activity has its own changes, in that repository.
* Nothing else found: outsider, housemate and former member reached only their own or shared rows. Photos lose their location. Lab reports go to
  the local model only. A phone drops the server's shopping lists when it is no longer connected, and they never go to iCloud.
* Not tried: a real iPhone, iCloud, Kitchen Wall, Authentik, or the owner's server.
