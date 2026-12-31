"""Two-person isolation for the v0.3 data (note 07 §4.10, §9 N5; ARCHITECTURE "M2 API" sections).

``tests/test_isolation.py`` is the M1 matrix (log, foods, meals, profile, keys, sessions, exports). This
module adds the tables of schema steps 4–7 and keeps the matrix complete: every table of the final
schema that holds a person's rows must be listed in :data:`MATRIX` with the tests that prove another
person never sees or changes those rows, so a new per-person table cannot ship without one.

Person A (the admin) creates one of every v0.3 thing: a lab result, a "Not for me" food, personal
guidance settings, an entry with an offline ``client_id``, AI activity (consent, a call, usage) and an
own AI provider with a key. Person B must get 404 on A's ids, see none of A's rows in lists, settings,
suggestions or the export, be able to reuse A's ``client_id`` for B's own entry, and deleting B's
account must leave every one of A's rows in place.
"""
from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from typing import Any, Iterator

import pytest

import test_reset_email
import test_ai_chat_save
import test_ai_routes as ai_tests
import test_api_tokens
import test_auth_coverage
import test_data_import
import test_making
import test_batches
import test_migration_m060
import test_migration_m061
import test_cooks
import test_meal_offers
import test_migration_m068
import test_migration_m070
import test_preps
import test_migration_m042
import test_household
import test_migration_m043
import test_export_delete
import test_isolation
import test_lab_photo
import test_log_if_match
import test_mcp_write
import test_oidc
import test_passkeys
import test_sharing
import test_totp
import test_body
import test_care_team
import test_care_team_full
import test_glucose
import test_peptides
import test_recipes
import test_recipe_more
import test_prices
import test_shopping_lists
import test_symptoms
import test_test_accounts
import test_feedback_roadmap
import test_feedback_screenshots
import test_connected_devices
import test_device_history
import test_activity
import test_migration_m030
import test_migration_m072
import test_migration_m031
import test_whoop
import test_list_sync
import test_migration_m032
import test_reminders
import test_migration_m035
import test_care_notes
import test_note_alerts
import test_note_replies
import test_app_sync
import test_migration_m037
import test_migration_m038
import test_sync_feed
import test_pantry
import test_pantry_links
import test_pantry_takes
import test_recipe_apps
import test_migration_m041
import test_migration_m078
import test_food_checks
import test_migration_m079
import test_phone_rows
from ai_support import FakeProvider, attach, chat
from conftest import DAY, HTTPS_URL, TestClient, add_user, find_food, sign_in
from app.config import AiEnv
from app.main import create_app

CLIENT_ID = "6f1c2a9e-3b7d-4e8a-9c0f-1d2e3f4a5b6c"
OWN_KEY = "sk-own-isolation-0123456789abcdefXYZ9"
GUIDANCE_A = {"enabled": True, "carb_tolerance_g": 15, "hypo_dose_g": 20, "exclude_categories": ["Sweets & Snacks"],
              "show_plan_builder": True, "show_insights": False, "ai_enrich": False, "learn_from_log": False,
              "like_categories": ["Fruits"], "less_categories": ["Dairy & Alternatives"], "hidden_usual_meals": ["dinner:5x4,9x2"],
              "plan_repeat_meals": ["breakfast"], "plan_snack": True, "repeat_ok_foods": [], "repeat_ok_meals": []}

# Every table with a person's rows (a ``user_id`` or ``owner_user_id`` column) and the tests that prove a
# second person can neither see nor change them. Tables without a person (``barcode_cache`` holds product
# data only, never who scanned) are in SHARED_OR_SYSTEM with the reason.
MATRIX: dict[str, tuple[str, ...]] = {
    "log_entries": ("test_isolation.test_b_gets_404_on_every_id_bearing_route_of_a",
                    "test_isolation.test_b_never_sees_a_rows_in_lists_summaries_and_search",
                    "test_isolation_v03.test_client_ids_are_per_person",
                    "test_log_if_match.test_not_yours_is_404_even_with_a_valid_version",  # PUT / DELETE with If-Match (offline edits)
                    "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs", "test_data_import.test_a_crafted_food_id_never_reaches_another_persons_food"),  # POST /api/me/import writes only the caller's rows
    "foods": ("test_isolation.test_deleting_a_custom_food_only_counts_the_owners_references",
              "test_isolation.test_barcode_lookup_never_matches_another_persons_custom_food",
              "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs", "test_data_import.test_a_crafted_food_id_never_reaches_another_persons_food"),
    "user_food_links": ("test_isolation.test_shared_usda_row_links_without_exposing_and_unlink_is_per_person",
                        "test_data_import.test_a_usda_food_is_linked_when_the_server_has_the_shared_row"),
    "meal_making": ("test_making.test_someone_elses_meal_is_not_found",),  # schema step 40: a saved meal's photo and order
    "household_members": ("test_household.test_another_household_never_sees_or_changes_ours",  # households, step 43 (note 44)
                          "test_household.test_nobody_can_take_another_out_or_delete_the_household",
                          "test_migration_m043.test_a_step_42_database_gains_the_tables_and_they_cascade"),
    "batches": ("test_batches.test_someone_elses_batch_is_not_found",  # Cook a batch, step 42 (note 43)
                "test_household.test_another_household_never_sees_or_changes_ours",
                "test_batches.test_a_batch_may_only_name_foods_you_may_use",
                "test_migration_m042.test_a_step_41_database_gains_the_table_and_it_cascades"),
    "preps": ("test_preps.test_someone_elses_prep_is_not_found",  # Meal prep, step 60 (note 56)
              "test_preps.test_a_household_shares_the_containers_but_not_the_log",
              "test_migration_m060.test_a_step_59_database_gains_the_tables_and_they_cascade"),
    "prep_uses": ("test_preps.test_a_household_shares_the_containers_but_not_the_log",
                  "test_migration_m060.test_a_step_59_database_gains_the_tables_and_they_cascade"),
    "cooks": ("test_cooks.test_someone_elses_pot_is_not_found",  # Cook together, step 61 (note 57)
              "test_cooks.test_a_household_fills_one_pot", "test_cooks.test_leaving_hands_the_pot_on_and_hides_the_name",
              "test_migration_m061.test_a_step_60_database_gains_the_table_and_it_cascades"),
    "meal_offers": ("test_meal_offers.test_only_the_household_and_only_the_person_it_was_sent_to",  # a shared meal, step 68 (note 61)
                    "test_meal_offers.test_a_tuned_meal_reaches_the_other_log_only_when_they_add_it",
                    "test_migration_m068.test_a_step_67_database_gains_the_table_and_it_cascades"),
    "pantry_items": ("test_pantry.test_someone_elses_item_is_not_found",  # the pantry, step 41 (note 41)
                     "test_pantry.test_an_item_may_only_name_a_food_you_may_use",
                     "test_household.test_another_household_never_sees_or_changes_ours",  # shared in a household, step 43
                     "test_migration_m041.test_a_step_40_database_gains_the_tables_and_they_cascade"),
    "phone_rows": ("test_phone_rows.test_the_marks_are_per_person",  # rows the iPhone app sent, step 78
                   "test_migration_m078.test_a_step_77_database_gains_the_table_and_it_cascades"),
    "food_checks": ("test_food_checks.test_a_check_is_the_persons_own_and_ends_when_the_numbers_change",  # Open Food Facts foods checked, step 79
                    "test_migration_m079.test_a_step_78_database_gains_the_table_and_it_cascades"),
    "pantry_takes": ("test_pantry_takes.test_another_person_cannot_touch_it",  # what an entry took out, step 66
                     "test_pantry_takes.test_the_step_runs_twice"),
    "pantry_links": ("test_pantry_links.test_another_person_never_sees_or_uses_a_link",
                     "test_pantry_links.test_the_key_is_write_only_and_sealed_for_its_owner",
                     "test_migration_m041.test_a_step_40_database_gains_the_tables_and_they_cascade",
                     "test_recipe_apps.test_another_person_never_reads_recipes_through_a_link"),  # recipes read with it (note 42)
    "meal_templates": ("test_isolation.test_b_gets_404_on_every_id_bearing_route_of_a", "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs", "test_data_import.test_a_crafted_food_id_never_reaches_another_persons_food"),
    "user_profiles": ("test_isolation.test_b_never_sees_a_rows_in_lists_summaries_and_search", "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs"),
    "user_settings": ("test_isolation_v03.test_guidance_preferences_are_per_person", "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs"),
    "sessions": ("test_isolation.test_sessions_are_per_person",),
    "secrets": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",),
    "usage_daily": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",),
    "auth_tokens": ("test_auth_coverage.test_admin_routes_are_403_for_people_who_are_not_admins",
                    "test_export_delete.test_delete_account_needs_confirmation_and_password_and_cascades"),
    "lab_results": ("test_isolation_v03.test_lab_results_are_per_person", "test_data_import.test_importing_another_persons_file_gives_you_copies_and_changes_nothing_of_theirs"),
    "symptoms": ("test_symptoms.test_a_second_person_never_sees_or_changes_the_first_persons_symptoms",
                 "test_symptoms.test_deleting_an_account_deletes_its_symptoms_and_only_its_own"),  # step 15
    "weights": ("test_body.test_a_second_person_never_sees_or_changes_the_first_persons_rows",
                "test_body.test_deleting_an_account_deletes_its_rows_and_only_its_own"),  # step 18
    "blood_pressures": ("test_body.test_a_second_person_never_sees_or_changes_the_first_persons_rows",
                        "test_body.test_deleting_an_account_deletes_its_rows_and_only_its_own"),  # step 18
    "glucose_readings": ("test_glucose.test_another_person_cannot_read_or_change_a_reading",
                         "test_glucose.test_deleting_an_account_deletes_its_readings_and_only_its_own"),  # step 54
    "peptide_logs": ("test_peptides.test_another_person_cannot_read_or_change_a_log",
                     "test_peptides.test_deleting_an_account_deletes_its_logs_and_only_its_own"),  # step 71
    "peptide_schedules": ("test_peptides.test_another_person_cannot_read_or_change_a_log",
                          "test_peptides.test_deleting_an_account_deletes_its_logs_and_only_its_own"),  # step 71
    "shopping_lists": ("test_shopping_lists.test_another_persons_list_is_404",  # step 55 (note 53): Just me or Household
                       "test_shopping_lists.test_household_lists_are_shared_and_just_me_lists_are_not",
                       "test_shopping_lists.test_deleting_an_account_deletes_its_own_lists_and_keeps_the_households"),
    "recipe_details": ("test_recipes.test_another_persons_recipe_and_list_are_404",  # step 56 (note 53 step 8)
                       "test_recipes.test_deleting_an_account_deletes_its_recipe_rows_and_only_its_own"),
    "recipe_collections": ("test_recipe_more.test_another_persons_collection_is_404",  # step 57 (note 55 step 2)
                           "test_recipe_more.test_deleting_an_account_deletes_its_collections_and_only_its_own"),
    "recipe_collection_meals": ("test_recipe_more.test_another_persons_collection_is_404",
                                "test_recipe_more.test_deleting_an_account_deletes_its_collections_and_only_its_own"),
    "food_prices": ("test_prices.test_another_persons_prices_are_404_and_never_show",  # step 59 (note 53 step 3)
                    "test_prices.test_deleting_an_account_deletes_its_prices_and_only_its_own"),
    "recipe_cooks": ("test_recipes.test_another_persons_recipe_and_list_are_404",
                     "test_recipes.test_deleting_an_account_deletes_its_recipe_rows_and_only_its_own"),
    "food_preferences": ("test_isolation_v03.test_guidance_preferences_are_per_person",
                         "test_isolation_v03.test_food_preferences_the_learned_list_and_the_group_choices_never_cross_between_people",  # note 09: /preferences, /learned
                         "test_data_import.test_a_crafted_food_id_never_reaches_another_persons_food"),
    "ai_providers": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",),
    "ai_consents": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",
                    "test_lab_photo.test_consent_and_activity_are_per_person_and_the_other_person_reads_nothing_of_it"),  # lab report photos: consent purpose "labs" (step 16)
    "ai_usage": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",),
    "ai_audit": ("test_isolation_v03.test_ai_activity_and_own_provider_are_per_person",
                 "test_lab_photo.test_consent_and_activity_are_per_person_and_the_other_person_reads_nothing_of_it"),
    "api_tokens": ("test_api_tokens.test_another_persons_tokens_are_invisible_and_404",),  # assistant access, step 10
    "assistant_request_keys": ("test_mcp_write.test_a_key_is_independent_for_another_token_and_for_another_person",),  # step 11
    "assistant_ask_keys": ("test_ai_chat_save.test_a_request_id_is_independent_for_another_person",),  # step 13
    "totp_factors": ("test_totp.test_one_persons_two_step_sign_in_is_their_own",  # two-step sign-in, step 22 (note 17)
                     "test_totp.test_the_secret_is_sealed_and_bound_to_its_owner",
                     "test_totp.test_deleting_the_account_deletes_its_two_step_rows"),
    "totp_recovery_codes": ("test_totp.test_one_persons_two_step_sign_in_is_their_own",
                            "test_totp.test_deleting_the_account_deletes_its_two_step_rows"),
    "passkeys": ("test_passkeys.test_rename_and_remove_and_not_yours_is_404",  # passkeys, step 23 (note 18)
                 "test_passkeys.test_the_challenge_works_once_and_only_for_its_person",
                 "test_passkeys.test_deleting_the_account_deletes_its_passkeys"),
    "shares": ("test_sharing.test_another_persons_ended_or_unknown_share_is_the_same_404",  # sharing, step 24 (note 19)
               "test_sharing.test_an_area_that_was_not_shared_is_404",
               "test_sharing.test_deleting_either_account_deletes_its_shares"),
    "care_invites": ("test_care_team.test_cancel_accept_decline_and_lapse",  # the Care team, step 27 (note 25)
                     "test_care_team.test_isolation_a_helper_of_ana_reaches_neither_kim_nor_their_own_log",
                     "test_care_team.test_the_migration_makes_old_shares_viewers"),
    "care_suggestions": ("test_care_team_full.test_a_helper_of_ana_never_reaches_kims_meals_or_suggestions",  # step 31 (note 29)
                         "test_care_team_full.test_no_thanks_and_what_the_suggester_sees",
                         "test_care_team_full.test_every_new_route_is_the_same_404_when_it_is_not_yours_now",
                         "test_migration_m031.test_suggestions_check_and_cascade"),
    "care_notes": ("test_care_notes.test_a_note_is_only_ever_seen_by_the_person_and_its_author",  # step 36 (note 37)
                   "test_care_notes.test_every_note_route_is_the_same_404_when_it_is_not_yours_now",
                   "test_care_notes.test_deleting_the_authors_account_keeps_the_note_for_the_person",
                   "test_care_notes.test_step_36_runs_on_a_database_at_step_34_or_35",
                   "test_note_replies.test_a_reply_is_only_for_the_notes_writer",  # replies, step 64
                   "test_note_replies.test_the_persons_account_takes_notes_and_replies_with_it"),
    "note_alerts": ("test_note_alerts.test_off_until_asked_and_what_each_way_needs",  # step 64: only yes or no, and when
                    "test_note_alerts.test_who_is_never_told"),
    "feedback": ("test_test_accounts.test_feedback_is_for_everyone_and_admins_read_it",  # step 28 (note 26), everyone step 52 (note 51)
                 "test_test_accounts.test_reset_deletes_what_they_made_and_starts_again",
                 "test_feedback_roadmap.test_anyone_sends_a_problem_or_an_idea_and_sees_only_their_own"),
    "feedback_screenshots": ("test_feedback_screenshots.test_only_the_sender_and_admins_open_a_screenshot",  # pictures, step 67
                             "test_feedback_screenshots.test_a_screenshot_goes_with_the_account_even_when_the_item_stays"),
    "feedback_votes": ("test_feedback_roadmap.test_votes_once_each_not_your_own_and_only_accepted",  # +1s on the roadmap (note 51)
                       "test_feedback_roadmap.test_deleting_an_account_takes_new_items_and_keeps_the_roadmap_without_a_name"),
    "oidc_links": ("test_oidc.test_another_persons_link_is_404",  # sign-in with a provider, step 26 (note 24)
                   "test_oidc.test_a_provider_account_linked_to_someone_else_is_refused",
                   "test_oidc.test_deleting_the_account_deletes_its_links"),
    "email_tokens": ("test_reset_email.test_a_link_confirms_only_its_own_account_and_goes_with_it",  # step 34 (note 34)
                     "test_reset_email.test_a_link_for_an_older_address_does_not_confirm_a_newer_one"),
    "app_sync_rows": ("test_app_sync.test_another_persons_rows_and_client_ids_never_mix",  # the iPhone app's rows, step 37 (note 38)
                      "test_app_sync.test_deleting_the_account_deletes_its_receipts_and_only_its_own",
                      "test_app_sync.test_where_each_token_works",
                      "test_migration_m037.test_a_step_36_database_gains_the_table_checks_and_cascades"),
    "sync_changes": ("test_migration_m038.test_deleting_an_account_deletes_its_changes_and_writes_no_tombstone",  # step 38 (note 39)
                     "test_migration_m038.test_ids_are_unique_per_person_and_checked",
                     "test_sync_feed.test_another_persons_rows_never_reach_the_feed_or_the_writes"),
    "sync_purged": ("test_migration_m038.test_deleting_an_account_deletes_its_changes_and_writes_no_tombstone",),
    "reminders": ("test_reminders.test_another_persons_ids_are_404",  # reminders by phone notification, step 35 (note 35)
                  "test_reminders.test_deleting_the_account_deletes_its_reminders_and_devices",
                  "test_migration_m035.test_a_step_34_database_gains_the_tables_check_and_cascade"),
    "push_subscriptions": ("test_reminders.test_another_persons_ids_are_404",
                           "test_reminders.test_the_same_browser_moves_to_the_account_that_turned_it_on_last",
                           "test_migration_m035.test_a_step_34_database_gains_the_tables_check_and_cascade"),
    "list_sync": ("test_list_sync.test_another_person_never_sees_or_uses_it",  # your own list app, step 32 (note 30)
                  "test_list_sync.test_the_key_is_write_only_and_sealed_for_its_owner",
                  "test_migration_m032.test_a_step_31_database_gains_the_table_and_runs_twice",
                  "test_recipe_apps.test_another_person_never_reads_recipes_through_a_link"),  # recipes read with it (note 42)
    "device_connections": ("test_connected_devices.test_another_persons_connection_is_404",  # connected devices, step 29 (note 27)
                           "test_connected_devices.test_one_withings_account_belongs_to_one_person_here",
                           "test_connected_devices.test_deleting_the_account_deletes_its_connection_and_ledger"),
    "device_imports": ("test_connected_devices.test_the_ledger_skips_what_was_seen_and_a_deleted_reading_stays_deleted",
                       "test_connected_devices.test_deleting_the_account_deletes_its_connection_and_ledger"),
    "activity_days": ("test_whoop.test_people_never_see_each_others_whoop",  # Whoop, step 30 (note 28)
                      "test_activity.test_people_never_see_or_change_each_others",
                      "test_activity.test_a_care_team_view_needs_the_activity_area",
                      "test_migration_m030.test_activity_tables_cascade_and_check"),
    "body_composition": ("test_device_history.test_people_never_see_each_others_years",  # step 72 (note 66)
                         "test_migration_m072.test_step_72_keeps_what_is_there_and_the_new_table_goes_with_the_account"),
    "activity_workouts": ("test_whoop.test_people_never_see_each_others_whoop",
                          "test_whoop.test_disconnect_revokes_with_the_persons_token_and_can_delete"),
    "more_active_days": ("test_activity.test_people_never_see_or_change_each_others",
                         "test_migration_m070.test_step_70_adds_the_table_and_it_goes_with_the_account"),
    "activity_extra": ("test_activity.test_people_never_see_or_change_each_others",
                       "test_migration_m030.test_activity_tables_cascade_and_check"),
}
SHARED_OR_SYSTEM = {
    "users": "the accounts themselves (admins only, tests/test_auth_coverage.py)",
    "audit_log": "security events: a person reads only their own (GET /api/me/activity), admins all",
    "barcode_cache": "product data only, never who scanned (note 03 §9 B7)",
    "instance_settings": "server settings (admins only)",
    "login_failures": "HMAC of a name, no person",
    "profile": "the frozen v0.2 row, never read after schema step 3",
    "meta": "schema version and counters",
    "sqlite_sequence": "SQLite internal",
    "households": "a household's name only; who is in it is household_members (note 44 §2.1)",
    "household_invites": "a household's one-time codes, hashed; only people in it list or cancel them (tests/test_household.py)",
    "household_asks": "invites by user name; the household's are 404 to others, and only the person asked can answer one "
                      "(tests/test_household.py)",
    "household_plan": "a household's meal plan, scoped by household_id; another household's row is 404 (tests/test_household_plan.py)",
    "kitchen_tokens": "a household's Kitchen Wall tokens, hashed; only people in it make or remove them, and a token reaches only its "
                      "household (tests/test_kitchen.py)",
    "kitchen_changes": "which of a household's pantry items and planned meals changed; read only through a Kitchen Wall token, "
                       "scoped by household_id (tests/test_kitchen_changes.py)",
    "kitchen_purged": "per household, how far old tombstones of kitchen_changes were removed (tests/test_kitchen_changes.py)",
    "homes": "a household's homes, scoped by household_id; another household's home is 404 (tests/test_homes.py)",
    "household_days": "no route reads or writes it since 0.64: it was the schedule of where a household is",
    "shopping_items": "the rows of a shopping list, reached only through a list the person sees; another person's list is 404 "
                      "(tests/test_shopping_lists.py)",
    "pantry_photos": "the photo of a pantry item, reached only through an item the person sees; another person's item is 404 "
                     "(tests/test_pantry_photos.py)",
    "product_photos": "photos of products by barcode, fetched for the server, never who asked (tests/test_pantry_photos.py)",
}
MODULES = {"test_reset_email": test_reset_email, "test_feedback_roadmap": test_feedback_roadmap,
           "test_feedback_screenshots": test_feedback_screenshots, "test_isolation": test_isolation, "test_export_delete": test_export_delete,
           "test_auth_coverage": test_auth_coverage, "test_api_tokens": test_api_tokens,
           "test_mcp_write": test_mcp_write, "test_data_import": test_data_import,
           "test_ai_chat_save": test_ai_chat_save, "test_symptoms": test_symptoms, "test_glucose": test_glucose, "test_peptides": test_peptides, "test_shopping_lists": test_shopping_lists, "test_recipes": test_recipes, "test_prices": test_prices, "test_recipe_more": test_recipe_more, "test_body": test_body, "test_lab_photo": test_lab_photo,
           "test_log_if_match": test_log_if_match, "test_totp": test_totp,
           "test_passkeys": test_passkeys, "test_sharing": test_sharing, "test_oidc": test_oidc, "test_care_team": test_care_team,
           "test_test_accounts": test_test_accounts, "test_connected_devices": test_connected_devices, "test_device_history": test_device_history,
           "test_whoop": test_whoop, "test_activity": test_activity, "test_migration_m030": test_migration_m030, "test_migration_m072": test_migration_m072,
           "test_care_team_full": test_care_team_full, "test_migration_m031": test_migration_m031,
           "test_list_sync": test_list_sync, "test_migration_m032": test_migration_m032,
           "test_reminders": test_reminders, "test_migration_m035": test_migration_m035, "test_care_notes": test_care_notes,
           "test_note_replies": test_note_replies, "test_note_alerts": test_note_alerts,
           "test_app_sync": test_app_sync, "test_migration_m037": test_migration_m037, "test_migration_m038": test_migration_m038,
           "test_sync_feed": test_sync_feed, "test_making": test_making,
           "test_batches": test_batches, "test_preps": test_preps, "test_migration_m060": test_migration_m060, "test_cooks": test_cooks, "test_meal_offers": test_meal_offers, "test_migration_m068": test_migration_m068, "test_migration_m070": test_migration_m070, "test_migration_m061": test_migration_m061, "test_migration_m042": test_migration_m042, "test_pantry": test_pantry, "test_pantry_links": test_pantry_links, "test_pantry_takes": test_pantry_takes, "test_recipe_apps": test_recipe_apps,
           "test_migration_m041": test_migration_m041, "test_migration_m078": test_migration_m078, "test_phone_rows": test_phone_rows, "test_food_checks": test_food_checks, "test_migration_m079": test_migration_m079, "test_household": test_household, "test_migration_m043": test_migration_m043}


def _tables_with_people(conn: sqlite3.Connection) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({name})")]
        out[name] = [c for c in cols if c in ("user_id", "owner_user_id", "to_user_id")]
    return out


def test_every_per_person_table_is_in_the_matrix(tmp_path, foods_json):
    from conftest import make_settings
    with TestClient(create_app(make_settings(tmp_path, foods_json))) as c:
        conn = sqlite3.connect(c.app.state.settings.db_path)
        try:
            tables = _tables_with_people(conn)
        finally:
            conn.close()
    personal = {t for t, cols in tables.items() if cols}
    assert personal == set(MATRIX), f"add these tables to MATRIX with an isolation test: {sorted(personal - set(MATRIX))}"
    assert set(tables) == set(MATRIX) | set(SHARED_OR_SYSTEM), sorted(set(tables) ^ (set(MATRIX) | set(SHARED_OR_SYSTEM)))
    here = globals()
    for table, tests in MATRIX.items():
        for ref in tests:
            module, name = ref.split(".")
            source = here if module == "test_isolation_v03" else vars(MODULES[module])
            assert callable(source.get(name)), f"{table}: {ref} does not exist"


# --------------------------------------------------------------------------- the v0.3 pair


@pytest.fixture
def pair(tmp_path, foods_json) -> Iterator[tuple[TestClient, TestClient, dict[str, Any]]]:
    settings = ai_tests.ai_settings(tmp_path, foods_json)
    assert isinstance(settings.ai, AiEnv)
    with TestClient(create_app(settings), base_url=HTTPS_URL) as a:
        sign_in(a)
        ai_tests.enable(a)
        b = add_user(a, "sam")
        banana = find_food(a, "banana")
        lab = a.post("/api/labs", json={"analyte": "potassium", "value": 5.2, "unit": "mmol/L", "taken_on": DAY,
                                       "note": "A's lab"})
        assert lab.status_code == 201, lab.text
        assert a.put(f"/api/guidance/not-for-me/{banana['id']}").status_code == 200
        assert a.patch("/api/me/settings", json={"guidance": GUIDANCE_A}).status_code == 200
        entry = a.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": banana["id"], "client_id": CLIENT_ID})
        assert entry.status_code == 201, entry.text
        pid = ai_tests.ready(a)
        with attach(a.app, FakeProvider([chat(ai_tests.IDEAS)])):
            assert a.post("/api/ai/next-meal", json={"meal": "dinner", "date": DAY}).status_code == 200
        own = a.put("/api/me/ai/provider", json={"preset": "openai", "model": "gpt-6-luna", "api_key": OWN_KEY})
        assert own.status_code == 200, own.text
        things = {"banana": banana, "lab": lab.json(), "entry": entry.json(), "provider_id": pid, "own": own.json()["own"]}
        yield a, b, things


def test_lab_results_are_per_person(pair):
    a, b, t = pair
    assert b.get("/api/labs").json()["labs"] == []
    assert b.get("/api/labs", params={"analyte": "potassium"}).json()["labs"] == []
    assert b.delete(f"/api/labs/{t['lab']['id']}").status_code == 404
    assert [lab["id"] for lab in a.get("/api/labs").json()["labs"]] == [t["lab"]["id"]]  # B's delete changed nothing
    assert b.get("/api/profile/suggested-targets").status_code == 400  # B has no weight; A's lab is not B's
    b.put("/api/profile", json={"weight_kg": 70})
    suggestion = b.get("/api/profile/suggested-targets").json()
    assert suggestion["derived"]["labs_used"]["potassium"] is None and suggestion["alerts"] == []


def test_guidance_preferences_are_per_person(pair):
    a, b, t = pair
    banana = t["banana"]["id"]
    assert [f["food_id"] for f in a.get("/api/guidance/not-for-me").json()["foods"]] == [banana]
    assert b.get("/api/guidance/not-for-me").json()["foods"] == []
    assert b.delete(f"/api/guidance/not-for-me/{banana}").status_code == 404
    assert [f["food_id"] for f in a.get("/api/guidance/not-for-me").json()["foods"]] == [banana]
    a_setting = a.get("/api/me/settings").json()["settings"]["guidance"]
    b_setting = b.get("/api/me/settings").json()["settings"]["guidance"]
    assert a_setting["value"] == {**GUIDANCE_A, "eating_pattern": "everything", "no_grapefruit": False, "spice": "any", "acid": "any"} and a_setting["source"] == "user"
    assert b_setting["source"] != "user" and b_setting["value"]["exclude_categories"] == []
    b.put("/api/profile", json={"targets": ai_tests.TARGETS})
    r = b.get("/api/guidance/next-meal", params={"meal": "lunch", "date": DAY, "explain": "true"}).json()
    assert r["status"] == "ok"
    assert r["explain"]["not_eligible"].get(str(banana)) != "not_for_me"  # A's "Not for me" is not B's


def test_food_preferences_the_learned_list_and_the_group_choices_never_cross_between_people(pair):
    """Note 09: person A sets every kind of preference and food-group choice and logs a habit; person B's suggestions, plan,
    low-treatment options, lists and learned items are exactly what they were, and B cannot read, change or delete A's rows."""
    a, b, t = pair
    banana = t["banana"]["id"]
    b.put("/api/profile", json={"targets": ai_tests.TARGETS})
    a.put("/api/profile", json={"targets": ai_tests.TARGETS})
    q = {"meal": "lunch", "date": DAY, "limit": 20, "explain": "true"}

    def b_view() -> dict[str, Any]:
        return {"fits": b.get("/api/guidance/next-meal", params=q).json(),
                "plan": b.post("/api/guidance/plan-day", json={"date": DAY}).json(),
                "plan_days": b.post("/api/guidance/plan-days", json={"start": DAY, "days": 3}).json(),
                "low": b.get("/api/guidance/hypo-options").json(), "prefs": b.get("/api/guidance/preferences").json(),
                "learned": b.get("/api/guidance/learned").json(), "not_for_me": b.get("/api/guidance/not-for-me").json(),
                "settings": b.get("/api/me/settings").json()["settings"]["guidance"]}

    before = b_view()
    assert before["prefs"]["foods"] == [] and before["learned"]["items"] == [] and before["not_for_me"]["foods"] == []
    # A: a like (replacing the "Not for me" the fixture set), a less often, a neutral, group choices, the switch, and a habit
    assert a.put(f"/api/guidance/preferences/{banana}", json={"preference": "like"}).status_code == 200
    apple, water = find_food(a, "apple"), find_food(a, "water")
    assert a.put(f"/api/guidance/preferences/{apple['id']}", json={"preference": "less", "source": "ask"}).status_code == 200
    assert a.put(f"/api/guidance/preferences/{water['id']}", json={"preference": "neutral"}).status_code == 200
    for day in ("2026-10-01", "2026-10-02", "2026-10-03"):
        assert a.post("/api/log", json={"date": day, "meal": "lunch", "food_id": banana}).status_code == 201
    assert b_view() == before
    assert a.get("/api/guidance/learned").json()["learn_from_log"] is False  # GUIDANCE_A switched it off
    a_rows = {f["food_id"]: (f["preference"], f["source"]) for f in a.get("/api/guidance/preferences").json()["foods"]}
    assert a_rows == {banana: ("like", "person"), apple["id"]: ("less", "ask"), water["id"]: ("neutral", "person")}
    # B cannot see, change or delete A's rows, and A's custom entry food is not B's to mark
    assert b.delete(f"/api/guidance/preferences/{banana}").status_code == 404
    assert b.delete(f"/api/guidance/not-for-me/{banana}").status_code == 404
    own = a.post("/api/log/quick", json={"date": DAY, "meal": "lunch", "name": "A's own stew",
                                          "nutrients": {"carbs_g": 20, "protein_g": 10, "potassium_mg": 50}}).json()["food_id"]
    assert b.put(f"/api/guidance/preferences/{own}", json={"preference": "like"}).status_code == 404
    assert a.put(f"/api/guidance/preferences/{own}", json={"preference": "like"}).status_code == 200
    assert "A's own stew" not in json.dumps(b_view())
    # B's own choice on the same shared food is B's alone and A's row is untouched
    assert b.put(f"/api/guidance/preferences/{banana}", json={"preference": "not_for_me"}).status_code == 200
    assert a.get("/api/guidance/preferences").json()["foods"][0]["preference"] in ("like", "less", "neutral")
    assert {f["food_id"]: f["preference"] for f in a.get("/api/guidance/preferences").json()["foods"]}[banana] == "like"
    # B's export holds only B's rows
    with zipfile.ZipFile(io.BytesIO(b.get("/api/me/export.zip").content)) as z:
        rows = json.loads(z.read("export.json"))["food_preferences"]
    assert [(r["food_id"], r["preference"]) for r in rows] == [(banana, "not_for_me")]


def test_client_ids_are_per_person(pair):
    a, b, t = pair
    first = b.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": t["banana"]["id"], "client_id": CLIENT_ID})
    assert first.status_code == 201 and first.json()["id"] != t["entry"]["id"]
    again = b.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": t["banana"]["id"], "client_id": CLIENT_ID})
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]  # B's own repeat, not A's row
    batch = b.post("/api/log/batch", json={"entries": [{"date": DAY, "meal": "snack", "food_id": t["banana"]["id"],
                                                        "client_id": CLIENT_ID}]})
    assert batch.status_code == 200 and batch.json()["results"][0]["result"] == "existing"
    assert batch.json()["results"][0]["id"] == first.json()["id"]
    a_rows = [e for e in a.get("/api/log", params={"date": DAY}).json()["entries"] if e["client_id"] == CLIENT_ID]
    assert [e["id"] for e in a_rows] == [t["entry"]["id"]]


def test_ai_activity_and_own_provider_are_per_person(pair):
    a, b, t = pair
    assert len(a.get("/api/ai/audit").json()["events"]) == 1
    assert b.get("/api/ai/audit").json()["events"] == []
    me = b.get("/api/me/ai").json()
    assert me["own"] is None and not me["consents"]
    assert b.delete(f"/api/ai/consent/{t['provider_id']}").status_code == 404
    assert b.delete(f"/api/ai/consent/{t['own']['id']}").status_code == 404
    # AI usage (ai_usage) counts per person: A's call uses A's shared allowance, not B's.
    a_ai, b_ai = a.get("/api/me/ai").json(), b.get("/api/me/ai").json()
    assert a_ai["daily_limit"] == b_ai["daily_limit"] == 30
    assert (a_ai["remaining_today"], b_ai["remaining_today"]) == (29, 30)
    rows = a.get("/api/admin/ai-usage").json()["usage"]
    assert {r["username"] for r in rows} == {"admin"} and sum(r["requests"] for r in rows) == 1
    # A's own provider and its key are A's only: invisible to B, never shown to anyone.
    text = json.dumps(b.get("/api/me/ai").json()) + json.dumps(a.get("/api/me/ai").json())
    assert OWN_KEY not in text and OWN_KEY[-8:] not in text
    assert b.delete("/api/me/ai/provider").status_code in (204, 404)
    assert a.get("/api/me/ai").json()["own"]["id"] == t["own"]["id"]
    # Naming A's own provider as a "shared" choice never makes it B's: only shared rows resolve.
    assert b.patch("/api/me/ai", json={"opt_in": True, "provider": f"shared:{t['own']['id']}"}).status_code == 200
    status = b.get("/api/ai/status").json()
    assert status["available"] is False and status["provider"] is None and status["reason"] == "not_configured"


def test_exports_hold_only_the_callers_v03_data(pair):
    a, b, t = pair
    for client, mine in ((a, True), (b, False)):
        r = client.get("/api/me/export.zip")
        assert r.status_code == 200, r.text
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            doc = json.loads(z.read("export.json"))
            labs_csv = z.read("labs.csv").decode("utf-8")
        assert bool(doc["lab_results"]) is mine and ("A's lab" in labs_csv) is mine
        assert bool(doc["food_preferences"]) is mine
        assert bool(doc["ai_audit"]) is mine and bool(doc["ai_consents"]) is mine and bool(doc["ai_usage"]) is mine
        assert (doc["ai_provider"] is not None) is mine
        assert any(e.get("client_id") == CLIENT_ID for e in doc["log_entries"]) is mine
        assert OWN_KEY not in json.dumps(doc)


def test_deleting_one_person_leaves_the_others_v03_rows(pair):
    a, b, t = pair
    b.post("/api/labs", json={"analyte": "phosphate", "value": 1.2, "unit": "mmol/L", "taken_on": DAY})
    b.put(f"/api/guidance/not-for-me/{t['banana']['id']}")
    conn = sqlite3.connect(a.app.state.settings.db_path)
    try:
        counts = lambda uid: {table: conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (uid,)).fetchone()[0]  # noqa: E731
                              for table in ("lab_results", "food_preferences", "ai_audit", "ai_usage", "ai_consents", "log_entries")}
        b_id = b.get("/api/me").json()["id"]
        before = counts(1)
        assert counts(b_id)["lab_results"] == 1 and counts(b_id)["food_preferences"] == 1
        from conftest import USER_PASSWORD
        assert b.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
        assert counts(b_id) == dict.fromkeys(before, 0)
        assert counts(1) == before and all(before[k] >= 1 for k in before)
        assert conn.execute("SELECT COUNT(*) FROM ai_providers WHERE owner_user_id = 1").fetchone()[0] == 1
    finally:
        conn.close()
