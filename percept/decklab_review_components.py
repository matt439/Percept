"""Exercise selected Deck Lab UI branches in pinned, guarded component fixtures."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .decklab_review import REVISION, write_json
from .decklab_review_inventory import load_inventory


# This harness has no rendering or browser input. Its tests cover a specific assertion
# inside each feature, using Deck Lab's DOM/event doubles, request fakes, or API fixtures.
CHECKS = (
    ("Choose a library picture", "test_library_ui.CoverPickerTests.test_the_picker_chooses_and_saves_with_undo", "Chooses, saves and undoes the library picture through the picker controller."),
    ("Save usual opponents", "test_deck_opponents_ui.DeckOpponentsUiTests.test_overview_links_use_resolved_titles_and_update_after_save", "Updates opponent links after the fake save and displays resolved titles."),
    ("Rename a deck", "test_deck_rename_ui.DeckRenameUiTests.test_rename_posts_the_reviewed_destination_and_preserves_the_current_view", "Posts the reviewed destination and preserves the current deck view."),
    ("Retire and restore a deck", "test_deck_retirement_ui.DeckRetirementUiTests.test_restore_requires_confirmation_and_binds_the_retirement_revision", "Requires confirmation before restore and binds the retired revision to the request."),
    ("Browse product decks and pairings", "test_library_ui.LibraryShelfTests.test_products_fold_and_remember_and_their_caption_fits_the_viewer", "Checks that the library product fold remembers its selection and opens the product caption."),
    ("Find and sort decks", "test_library_ui.LibraryShelfTests.test_sorts_ready_first_recently_changed_and_name", "Switches the library between ready-first, recency and name order."),
    ("Paste or import a public deck link", "test_editor_import_review_ui.EditorImportReviewUiTests.test_public_link_hands_off_once_to_review_with_marks_and_no_draft_change_before_apply", "Hands a stubbed public link to review once and preserves the draft before Apply."),
    ("Reuse selected cards from another deck", "test_editor_import_review_ui.EditorImportReviewUiTests.test_source_picker_opens_normal_review_and_requires_explicit_add_after_reading_marks", "Reuses the import review and requires explicit Add for selected source cards."),
    ("Categorise and reuse labels", "test_category_suggest_ui.CategorySuggestUiTests.test_remembered_choices_are_read_on_demand_without_replacing_typed_value_and_keep_one_undo", "Loads remembered labels on demand without overwriting the value being typed and preserves an Undo."),
    ("Find a replacement for a problem card", "test_deck_replacements_ui.DeckReplacementsUiTests.test_a_spell_never_cast_gets_its_free_replacements", "Offers only free replacements for a spell flagged as never cast."),
    ("Maintain the deck write-up", "test_editor_ui.EditorPageTests.test_the_write_up_goes_in_the_draft_and_the_save", "Includes the edited write-up in the draft and the save request."),
    ("Try a change to a visible deck", "test_editor_import_review_ui.EditorImportReviewUiTests.test_readonly_transition_ignores_pending_result_but_initial_public_try_change_keeps_local_paste", "Ignores pending results after a read-only transition and allows local paste in the public proposal editor."),
    ("Compare two decklists", "test_compare_ui.CompareUiTests.test_two_decks_side_by_side", "Renders two selected saved decks side by side."),
    ("Compare shared copies and results", "test_compare_ui.CompareUiTests.test_the_cards_both_use_with_the_pools_cover", "Shows shared cards and the matching coverage of the pool."),
    ("Reduce or remove copies", "test_collection_guards_ui.CollectionGuardsUiTests.test_remove_quick_pick_and_cancel_or_confirm_in_use", "Checks quick removal, cancellation and explicit confirmation for copies already in use."),
    ("Find loose copies or incomplete records", "test_collection_locations_bulk_ui.CollectionLocationBulkUiTests.test_location_filter_composes_with_search_and_existing_filters", "Combines location filters with existing filters and search."),
    ("Find spare cards", "test_collection_spares_ui.SpareUiTests.test_reason_and_copy_use_all_server_matching_lines_without_prices_or_writes", "Copies all matching spare rows without price columns or writes."),
    ("Edit details or locations in bulk", "test_collection_locations_bulk_ui.CollectionLocationBulkUiTests.test_selected_save_sends_only_frozen_keys_and_both_hashes", "Saves only the previewed row keys and both expected hashes."),
    ("File new arrivals", "test_collection_add_filing_ui.CollectionAddFilingUiTests.test_listed_printing_add_uses_only_the_new_copies_and_preserves_add_request", "Offers filing advice for the newly added copies while preserving the add request."),
    ("Scan token cards", "test_tokens_scan_ui.TokenScanUiTests.test_photos_fill_the_pending_list_and_add_sends_one_change", "Stages photos through synthetic scan replies and saves the reviewed tokens as one change."),
    ("Check what a deck makes", "test_feature_ui_tokens.TokensUiTests.test_deck_page_tokens_section_and_header_chip", "Renders the deck's tokens section and corresponding header link."),
    ("Maintain token and reminder cards", "test_feature_ui_tokens.TokensUiTests.test_token_same_card_and_conflict_reapply", "Checks same-card handling and reapplying after a token write conflict."),
    ("Estimate how many to bring", "test_feature_ui_tokens.TokensUiTests.test_deck_page_token_rows_keep_forge_estimates_short", "Renders concise token estimates using synthetic Forge evidence."),
    ("Record and redistribute packed tokens", "test_feature_ui_tokens.TokensUiTests.test_plan_packed_token_cards_previews_then_applies", "Previews and explicitly applies a packed-token plan."),
    ("Buy a tested change", "test_variant_queue_ui.VariantQueueUiTests.test_review_then_one_explicit_save_uses_only_server_receipt", "Adds a reviewed proposal to the queue once using only the fixture receipt."),
    ("Where these go", "test_receipt_destinations_ui.ReceiptDestinationTests.test_the_recorded_page_draws_readiness_from_the_apply_answer", "Renders post-receipt filing readiness from the apply response."),
    ("Order and check corrections", "test_shopping_order_edit_ui.ShoppingOrderEditInteractionTests.test_record_fields_preserve_unknowns_and_preview_all_effects_before_save", "Preserves unknown fields and previews the effects of a correction before saving."),
    ("Review and reconcile import problems", "test_collection_import_groups_ui.CollectionImportGroupsUiTests.test_exclusion_review_lists_valid_problem_and_basic_rows_without_losing_control_focus", "Shows valid, problematic and basic rows during exclusion review while retaining focus."),
    ("Scan a stack with a live camera", "test_collection_scan_live_ui.CollectionLiveCaptureTests.test_identical_copies_and_unsure_card_join_the_reviewed_batch_once_each", "Stages duplicate recognized copies and an uncertain card from a fake live camera once each."),
    ("Scan a binder page or scanner batch", "test_collection_scan_grid_ui.CollectionScanGridTests.test_full_resolution_crops_skip_empty_slots_and_only_retry_unstaged_copies", "Builds full-resolution crops, skips empty slots and retries only unstaged copies with fixture inputs."),
    ("Split, cancel and remove", "test_shopping_order_split_ui.ShoppingOrderSplitInteractionTests.test_cards_checks_both_resulting_parts_preview_before_token_only_save", "Reviews both parts of a split order and saves only with the issued token."),
    ("Split, cancel and remove", "test_shopping_order_cancel_ui.ShoppingOrderCancelInteractionTests.test_remove_requires_reason_restores_without_opt_out_and_applies_only_token", "Requires a removal reason and checks the fixture save uses the reviewed token."),
    ("Physical corrections", "test_receipt_destinations_ui.ReceiptDestinationTests.test_partial_apply_uses_reviewed_rows_and_metadata_after_later_board_edits", "Uses the reviewed rows and metadata for a partial delivery despite later form changes."),
    ("Whole, mixed and partial arrivals", "test_receipt_destinations_ui.ReceiptDestinationTests.test_received_tokens_and_product_kind_choice_are_frozen_independently_of_the_board", "Freezes token copies and the product condition independently of subsequent checklist edits."),
    ("Export cards or a member’s space", "test_accounts_ui.AccountsUiTests.test_download_saves_the_spaces_collection_for_whoever_sees_it", "Downloads the requested collection using a viewer with access in the fixture."),
    ("Export cards or a member’s space", "test_member_tools_ui.MemberToolsUiTests.test_home_and_other_public_space_have_no_personal_download", "Keeps the personal-space export away from the home and other public spaces."),
    ("Retain differences among copies", "test_collection_bulk_ui.CollectionBulkUiTests.test_old_and_counted_merge_notes_both_count_once_but_copy_marks_do_not", "Verifies combined merge-note counts and keeps per-copy marks distinct."),
    ("Reuse scanning for counts", "test_scan_audit_capture_ui.AuditCaptureTests.test_deck_counts_confirmed_names_across_printings_and_can_correct_one_copy", "Counts confirmed names across printings and lets the synthetic review correct a single copy."),
    ("Review uncertain scans and metadata", "test_collection_scan_ui.CollectionScanUiTests.test_language_is_as_read_else_not_recorded_and_goes_to_the_preview", "Carries recognized language to preview and leaves uncertain language unset."),
    ("Register a Secret Lair drop", "test_precon_drops.DropUiTests.test_cards_only_preview_and_success_never_navigate_to_or_construct_a_deck", "Previews and records cards-only intake without creating or navigating to a deck."),
    ("Record or change an accessory", "test_feature_ui_accessories.AccessoriesUiTests.test_accessory_edit_conflict_reapplies_onto_the_latest", "Reapplies an accessory edit against the latest fixture values after conflict."),
    ("Accessory pictures", "test_accessory_upload_ui.AccessoryUploadInteractionTests.test_replacement_crop_and_row_are_saved_in_one_request", "Carries replacement photo crop and accessory row in the same request."),
    ("Share or transfer a design", "test_feature_ui_accessories.AccessoriesUiTests.test_kit_picker_shares_or_moves_sleeves_and_kit_chip_words", "Checks the kit picker's share and move options and their resulting text."),
    ("Intact-product kit", "test_feature_ui_accessories.AccessoriesUiTests.test_accessories_page_draws_and_goes_busy", "Checks assignment carries the exact product holder and optimistic hash."),
    ("Collection and published equipment", "test_feature_ui_accessories.AccessoriesUiTests.test_directly_opened_deck_choices_follow_the_returned_permission", "Respects returned permissions for directly opened kit choices."),
    ("Fit, shortage and missing-kit checks", "test_feature_ui_accessories.AccessoriesUiTests.test_picker_prioritizes_boxes_that_fit_and_keeps_moves_and_clear_available", "Lists the fitting boxes first and retains move and clear actions."),
    ("Record and use a printing's location", "test_collection_locations_bulk_ui.CollectionLocationBulkUiTests.test_selected_save_sends_only_frozen_keys_and_both_hashes", "Applies changes to the selected exact printing keys against both saved hashes."),
    ("Configure a space's storage", "test_storage_setup_ui.StorageSetupUiTests.test_add_a_binder_preview_then_save_with_the_revision_read", "Previews an added binder, then sends the observed revision on save."),
    ("Filing rules", "test_storage_setup_ui.StorageSetupUiTests.test_filing_guide_follows_each_drafts_rule_before_preview", "Updates filing guidance to follow the selected draft rule before preview."),
    ("Choose the physical sideboard", "test_assembly_sections_ui.AssemblySectionsUiTests.test_custom_quantities_are_bounded_and_stale_fields_do_not_change_the_recipe", "Bounds entered sideboard quantities and ignores stale fields when building the packing recipe."),
    ("Physical placeholders", "test_assembly_sheets_ui.AssemblySheetsUiTests.test_save_standins_is_explicit_and_refreshes_once_with_compare_and_swap", "Requires explicit save for stand-ins, checks the expected revision, and refreshes once."),
    ("Exact printings in the box", "test_box_check_printings_ui.BoxCheckPrintingsUiTests.test_changed_choices_are_reviewed_then_sent_with_the_date", "Reviews changed printing choices and sends them with the observed check date."),
    ("Run a draw and mana check", "test_practice_insights_ui.PracticeInsightUiTests.test_new_model_uses_current_list_and_background_polls_only_after_request", "Runs a model against the current list and polls only after a request."),
    ("Inspect complete combos", "test_commander_readiness_ui.CommanderReadinessUiTests.test_the_stats_panel_lists_combos_too", "Displays complete combos in the analysis panel."),
    ("Check answers to opposing threats", "test_stats_answers_ui.AnswersUiTests.test_each_kind_with_targeted_mass_and_speed", "Separates targeted and mass answers and distinguishes their speed."),
    ("Find common cards for a commander", "test_deck_edhrec_ui.DeckEdhrecUiTests.test_the_page_choice_narrows_the_ideas", "Narrows the displayed Commander ideas to the chosen fixture category."),
    ("Find combos one card away", "test_near_combos_ui.NearCombosUiTests.test_free_pieces_first_with_price_and_bracket", "Puts combos with a free piece first and includes price and bracket information."),
    ("See bracket effects while adding cards", "test_editor_game_changer_ui.EditorGameChangerUiTests.test_the_last_checks_bracket_says_when_it_would_pass_the_target", "Shows when the draft check detects a bracket above the declared aim."),
    ("See official changes that affect decks", "test_library_official_ui.LibraryOfficialTests.test_the_changed_cards_and_the_decks_holding_them", "Lists changed cards and the decks that contain them from fixture reference data."),
    ("Track outside tests across edits", "test_gauntlet_history_ui.GauntletHistoryUiTests.test_each_list_and_step", "Displays the saved list and result for each step in fixture history."),
    ("Simulated development", "test_forge_development.DevelopmentUiTests.test_real_renderer_shows_observed_ranges_unknown_data_and_ignores_stale_profile", "Displays observed ranges and unknowns while ignoring a stale profile response."),
    ("Simulated card performance", "test_forge_cardlog3.PageWordsTests.test_a_cards_words", "Checks card performance wording for early, mixed and sparse fixture evidence."),
    ("Recover after a connection or page failure", "test_version_ui.VersionInteractionTests.test_connection_failure_replaces_current_claim_and_later_recovers", "Replaces the current-version claim on connection failure and restores it after a successful retry."),
    ("Choose or switch person", "test_shell_ui.ShellUiTests.test_this_is_my_device_skips_who_and_the_away_timeout", "Shows the chooser after the shared-device timeout and simulates choosing another member."),
    ("Remember this device", "test_shell_ui.ShellUiTests.test_this_is_my_device_skips_who_and_the_away_timeout", "Simulates a returning user who selected This is my device without forcing the chooser or away timeout."),
    ("Status while doing other things", "test_arrival_notices_ui.ArrivalNoticeUiTests.test_dismiss_waits_for_undo_then_saves_only_for_the_same_person", "Offers Undo on notice dismissal and scopes the delayed save to the same profile."),
    ("Notice a save on another device", "test_change_signal_ui.ChangeSignalUiTests.test_signal_drops_the_cache_group_without_reloading_or_touching_a_draft_and_unknown_is_not_zero", "Handles a synthetic remote revision signal while preserving the draft and distinguishing unknown counts."),
    ("Search result availability", "test_global_search_ui.GlobalSearchUiTests.test_results_say_their_deck_use_in_short_form", "Renders the availability and deck-use summary on synthetic search results."),
    ("Appearance", "test_server.ApiEndpointTests.test_settings_round_trip", "Reads, changes and rereads a synthetic profile's theme through the owned loopback API fixture."),
    ("Browse card art", "test_card_viewer_navigation_ui.CardViewerNavigationUiTests.test_flip_keeps_open_details_scroll_and_current_focus", "Flips the card while retaining open details, scroll position and focus in the DOM double."),
    ("Look up Commander interactions", "test_card_viewer_combos_ui.CardViewerCombosUiTests.test_collapsed_fold_lists_pieces_commander_floor_link_date_credit_and_cap", "Opens the combo disclosure and checks parts, bracket floor, source credit and limit."),
    ("Pricing settings", "test_pricing_setting_ui.PricingSettingUiTests.test_listing_controls_default_to_every_copy_and_save_explicit_independent_restrictions", "Persists explicit independent listing restrictions from their default state using a fake endpoint."),
    ("Commander night", "test_commander_night_ui.CommanderNightUiTests.test_save_sends_only_entered_values_and_observed_revision", "Sends the venue form's entered values and observed revision to the fake write endpoint."),
    ("Set up members", "test_settings_member_add_ui.SettingsMemberAddUiTests.test_save_posts_only_reviewed_creation_fields_and_original_receipts", "Sends only reviewed member creation fields and original receipts to the fake write endpoint."),
    ("Visit history", "test_visits.VisitsUiTests.test_the_settings_page_lists_each_profile", "Lists each synthetic profile in the settings visit history."),
    ("Version and update status", "test_version_ui.VersionInteractionTests.test_server_restart_and_browser_reload_are_independent_warnings", "Displays separate warnings for server restart and browser reload."),
    ("Restart the server", "test_settings_restart_ui.SettingsRestartUiTests.test_confirmed_restart_posts_and_waits_for_a_new_server", "Posts the confirmed restart to a fake endpoint, then waits for simulated service recovery."),
    ("Database maintenance history", "test_settings_maintenance_ui.SettingsMaintenanceUiTests.test_manual_refresh_clears_old_health_coalesces_clicks_and_keeps_its_button", "Clears stale maintenance history, coalesces repeated refreshes and retains the refresh action."),
    ("Simulation policy and workers", "test_version_ui.VersionInteractionTests.test_why_runs_cant_start_shows_beside_each_run_control", "Shows the simulation restriction beside each disabled run action."),
    ("Reference facts to review", "test_reviewed.SettingsLineUiTests.test_an_admin_sees_the_line_when_a_group_is_due", "Shows an administrator the due reference review notice."),
    ("Downloaded source health", "test_settings_data_sources_ui.SettingsDataSourcesUiTests.test_an_admin_reads_it_only_when_asked_and_sees_each_source", "Loads the source health data on demand and shows each synthetic source."),
    ("Page-error references", "test_operator_observability_ui.ErrorReferenceUiTests.test_settings_named_home_admin_only_and_late_answers_keep_their_original_page", "Restricts page error references to the home admin and preserves the original page for late responses."),
    ("Set deck details", "test_quick_editor_ui.QuickEditorUiTests.test_details_edit_the_collections_list_and_kit", "Edits archetype, sleeves and box through the quick editor, preserving the physically built list."),
    ("Product decks and pairings", "test_api_decks.DeckViewTests.test_pairings_in_either_order", "Loads the same synthetic Beginner Box list for either order of its two halves and refuses invalid or repeated halves."),
    ("Read the play guide", "test_deck_page_ui.DeckPageUiTests.test_guide_destination_opens_cards_and_focuses_after_reading_restore", "Follows the guide destination to the Cards tab and restores focus to the guide."),
    ("Dated shop reference", "test_shopping_buying_ui.ShoppingBuyingInteractionTests.test_canonical_reference_price_and_check_date_are_visible_without_card_data_or_image", "Displays the saved price and reference check date even when card data and images are absent."),
    ("Follow-ups and history", "test_shopping_ui.ShoppingInteractionTests.test_order_history_searches_card_names_and_both_token_faces_locally", "Searches previous orders by card names and either token face in fixture data."),
    ("Follow-ups and history", "test_shopping_ui.ShoppingInteractionTests.test_done_marks_a_follow_up_after_its_undo_time", "Completes an outstanding physical check after its short Undo period."),
    ("Published product contents", "test_sealed.ProductListTests.test_shoppings_preview_offers_the_list_with_its_bonus_card", "Uses synthetic published contents to add a separately flagged bonus card to the order preview."),
    ("Follow up on a storage difference", "test_collection_storage_map_ui.StorageMapUiTests.test_stale_reload_refreshes_the_collapsed_rows_follow_up_status", "Reloads a conflicting audit and refreshes the follow-up indicators and focus without leaving the section."),
    ("Storage map", "test_collection_storage_map_ui.StorageMapUiTests.test_section_search_accepts_exact_printing_with_hash_and_location_queries", "Finds precise printings in the map by collector number and location."),
    ("Current storage capacity", "test_collection_storage_map_ui.StorageMapUiTests.test_capacity_uses_each_collections_current_container_counts", "Uses each fixture collection's current container capacity and counts."),
    ("Audit a storage section", "test_collection_storage_map_ui.StorageMapUiTests.test_count_review_payload_and_saved_differences_are_section_scoped", "Reviews and saves a count difference scoped to the selected section."),
    ("Accessory catalogue", "test_feature_ui_accessories.AccessoriesUiTests.test_accessories_page_draws_and_goes_busy", "Renders the fixture accessory catalogue and its busy state during a request."),
    ("Choose sleeves and a box", "test_assembly_sheets_ui.AssemblySheetsUiTests.test_confirmation_saves_kit_with_build_once_and_cancel_writes_nothing", "Confirms chosen kit with a build once and asserts cancellation sends no write."),
    ("Build or review the physical box", "test_box_check_ui.BoxCheckUiTests.test_deck_review_loads_the_box_count_without_the_packing_checklist_or_modal", "Opens a dedicated physical count from a built deck and checks its scope."),
    ("Choose decks that must exist together", "test_assembly_completion_ui.AssemblyCompletionUiTests.test_combined_shortage_link_previews_only_visible_distinct_planned_lists", "Previews the combined shortage for distinct visible planned lists."),
    ("Allocate competing copies", "test_assembly_overlap_ui.AssemblyOverlapUiTests.test_confirmed_competition_counts_copies_once_and_keeps_current_data_immutable", "Counts contested confirmed copies once without mutating the existing plan."),
    ("Pull, transfer and return cards", "test_assembly_sheets_ui.AssemblySheetsUiTests.test_transfer_review_names_both_boxes_and_cancel_keeps_them_as_they_were", "Names both boxes in the proposed transfer and preserves them when cancelled."),
    ("Resume packing", "test_assembly_checklist_ui.AssemblyChecklistUiTests.test_selection_printing_kit_and_checked_pull_resume_together", "Resumes chosen printings, kit and checked pulls from a saved synthetic plan."),
    ("Finish the build", "test_assembly_completion_ui.AssemblyCompletionUiTests.test_multiple_decks_finish_together_and_keep_the_original_checked_tasks", "Completes multiple fixture decks together and preserves their checked tasks."),
    ("Count a deck box by hand", "test_box_check_ui.BoxCheckUiTests.test_focused_count_can_pause_with_explicit_zero_blank_rows_and_an_unfinished_extra", "Pauses a manual count with distinct zeroes, blanks and an unfinished extra."),
    ("Act on a box discrepancy", "test_box_check_ui.BoxCheckUiTests.test_box_scan_can_keep_the_observed_sections_and_explicitly_correct_the_record", "Preserves observed sections and explicitly corrects the synthetic physical record."),
    ("Review the box", "test_box_check_ui.BoxCheckUiTests.test_section_aware_deficits_excess_and_explicit_extra_do_not_cancel_each_other", "Keeps deficits, excess and explicit extra copies distinct by section in review."),
    ("Take a built deck apart", "test_assembly_takeapart_ui.AssemblyTakeApartUiTests.test_success_done_removes_only_taken_deck_and_preserves_other_exact_recipe", "Removes only the selected physical deck and retains the other deck's exact recipe."),
    ("Scan a deck for differences", "test_box_check_ui.BoxCheckUiTests.test_box_scan_finds_card_in_wrong_section_and_saves_only_once_physical_box_is_fixed", "Detects a wrong section through synthetic scanning and records a corrected count after an explicit fix."),
    ("Print a box label", "test_deck_label_ui.DeckLabelUiTests.test_prints_the_deck_identity_even_with_a_long_route", "Prepares the expected deck identity for the print callback using the DOM double."),
)

WORKER = """
import json
from pathlib import Path
import sys
import unittest

from scripts import test_fixtures

class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes[test.id()] = 'pass'

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes[test.id()] = 'skip'

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = 'fail'

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes[test.id()] = 'error'

runner = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult)
result = runner.run(test_fixtures.load(sys.argv[2:]))
Path(sys.argv[1]).write_text(json.dumps(result.outcomes), encoding='utf-8')
raise SystemExit(not result.wasSuccessful())
"""


def check_components(decklab: Path, fixture_python: Path, output: Path) -> dict:
    decklab, fixture_python, output = decklab.resolve(), fixture_python.resolve(), output.absolute()
    if decklab in (output, *output.parents):
        raise ValueError("Write component evidence outside the Deck Lab checkout")
    if any(path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (output, *output.parents)):
        raise ValueError("Choose a component evidence directory without links or junctions")
    inventory = load_inventory(decklab, REVISION)
    features_by_name = {feature["name"]: feature for feature in inventory["features"]}
    selections = {}
    for name, test, assertion in CHECKS:
        feature = features_by_name[name]
        if feature["scope"] not in {"player-browser", "admin-browser"}:
            raise ValueError(f"Unexpected component fixture feature: {name}")
        selections.setdefault(name, []).append({"id": f"decklab.tests.{test}", "assertion": assertion})
    test_ids = sorted({check["id"] for checks in selections.values() for check in checks})
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required to exercise the UI component fixtures")
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("DECKLAB_", "PERCEPT_", "PG", "NODE_", "PYTHON"))}
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    node_version = subprocess.check_output([node, "--version"], env=env, timeout=10, text=True).strip()
    python_version = subprocess.check_output([str(fixture_python), "--version"], env=env, timeout=10,
                                             text=True).strip()
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "unittest.log"
    with TemporaryDirectory(prefix="percept-decklab-components-") as temporary:
        temp = Path(temporary)
        archive = temp / "decklab.zip"
        snapshot = temp / "source"
        subprocess.run(["git", "-C", str(decklab), "archive", "--format=zip", "-o", str(archive), REVISION],
                       check=True, timeout=60, env=env)
        archive_hash = sha256(archive.read_bytes()).hexdigest()
        with ZipFile(archive) as file:
            file.extractall(snapshot)
        if (snapshot / "decklab" / "config.json").exists():
            raise ValueError("Component fixture snapshot includes the private configuration filename")
        results_file = temp / "results.json"
        with log_path.open("xb") as log:
            process = subprocess.run([str(fixture_python), "-c", WORKER, str(results_file), *test_ids], cwd=snapshot,
                                     env=env, stdout=log, stderr=subprocess.STDOUT, timeout=240, check=False)
        outcomes = json.loads(results_file.read_text(encoding="utf-8")) if results_file.exists() else {}

    rows = []
    for name, checks in selections.items():
        for check in checks:
            check["status"] = outcomes.get(check["id"], "unrun")
        statuses = {check["status"] for check in checks}
        rows.append({"feature_id": features_by_name[name]["id"], "feature_name": name, "checks": checks,
                     "status": "pass" if statuses == {"pass"} else "incomplete"})
    index = {
        "kind": "decklab-ui-components", "revision": REVISION, "inventory_sha256": inventory["source_sha256"],
        "source_archive_sha256": archive_hash, "component_manifest_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "log": log_path.name, "log_sha256": sha256(log_path.read_bytes()).hexdigest(),
        "node_version": node_version, "python_version": python_version, "exit_code": process.returncode,
        "archive_removed": not temp.exists(),
        "limits": ["Tests use guarded synthetic component fixtures and request doubles.",
                   "A passing case covers its named branch. Browser discovery, geometry, hardware and live services require separate evidence."],
        "counts": {"features": len(rows), "features_passed": sum(row["status"] == "pass" for row in rows),
                   "checks": len(test_ids), "statuses": dict(Counter(outcomes.get(test, "unrun") for test in test_ids))},
        "results": rows,
    }
    write_json(output / "index.json", index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--fixture-python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    index = check_components(args.decklab, args.fixture_python, args.output)
    print(json.dumps(index["counts"]))
    return int(index["exit_code"] != 0 or index["counts"]["features_passed"] != index["counts"]["features"])


if __name__ == "__main__":
    raise SystemExit(main())
