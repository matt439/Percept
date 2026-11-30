"""DeckLab workflows and controlled placements."""
from dataclasses import replace
from .browser_policy import UNDO_TASK
from .csv_template_evidence import csv_template_evidence, csv_template_fixture
from .commander_correction_evidence import correction_evidence
from .commander_correction_checks import correction_fixture
from .route_evidence import decklab_route_evidence
from .route_fixture import route_fixture_evidence
from .suite_evidence import commander_evidence, commander_entry_evidence, csv_evidence, undo_evidence
from .suite_types import Scenario, TaskDefinition


UNDO = TaskDefinition(
    id="marwyn",
    title="Undo recovery",
    question="Where should Undo appear after the temporary draft changes the editor?",
    priority="Preserve verified recoveries and gain a recovery where a search previously failed.",
    start="The temporary Marwyn draft preview is open over the original editor.",
    goal=UNDO_TASK,
    layouts={"native": "Native Undo", "row-undo": "Undo beside the Marwyn row",
             "raised-undo": "Undo raised by 300 CSS pixels"},
    strategies=("coverage", "top-to-bottom"),
    actions=("look", "pointer", "wait", "stop"),
    target_label="Undo read after Apply",
    start_scope="open dialog",
    fixture_checks={"open_slots_observed": 98},
    completion_checks=("observed_answer_supported", "answer_correct", "applied", "restored"),
    evidence=undo_evidence,
)

UNDO_ROUTES = replace(
    UNDO, id="undo-routes", title="Two ways to undo a temporary draft",
    question="Does keeping Undo at its native position and adding a raised Undo preserve both searches?",
    priority="Preserve verified default-text recovery for outward and top-to-bottom search in both constrained profiles.",
    layouts={"native": "Native Undo", "native-plus-raised": "Native Undo and a second Undo 300 CSS pixels higher",
             "native-plus-heading": "Native Undo and a second Undo beside the editor heading",
             "native-plus-row": "Native Undo and a second Undo beside Marwyn"},
    fixture_checks={**UNDO.fixture_checks, "route_probes_verified": True},
    evidence=decklab_route_evidence, fixture_evidence=route_fixture_evidence,
)

CSV = TaskDefinition(
    id="csv-guidance",
    title="Collection CSV guidance",
    question="Should the blank-template guidance appear at the CSV entry point or inside the disclosure?",
    priority="Find the fields for an exact printing and identify the blank template without starting an import.",
    start="The Collection is empty and the Add cards sheet is closed.",
    goal=("Find the CSV import guidance. Report the two printing fields and whether you found the "
          "blank collection template. Cite the words you read. Leave the collection empty."),
    layouts={"native": "Guidance inside the disclosure", "entry-guidance": "Guidance at the CSV entry point"},
    strategies=("coverage",),
    actions=("look", "pointer", "scroll", "wait", "stop"),
    target_label="Blank template identified from its label",
    start_scope="main",
    fixture_checks={"empty_collection_verified": True, "download_requested": False, "file_picker_opened": False},
    completion_checks=("guidance_verified", "set_code_supported", "collector_number_supported",
                       "template_observation_supported", "template_visible"),
    evidence=csv_evidence,
)

CSV_TEMPLATE = replace(
    CSV, id="csv-template", title="Blank CSV template at the import entry",
    question="Should the blank-template button sit below the guide or beside its first line?",
    priority="Preserve cited printing fields and existing completions, and gain verified guidance from the collection.",
    layouts={"entry-template-below": "Template below the guide",
             "entry-template-beside": "Template beside the first line"},
    baseline="entry-template-below", evidence=csv_template_evidence, fixture_evidence=csv_template_fixture,
)

CSV_GUIDANCE_SHEET = replace(
    CSV_TEMPLATE, id="csv-guidance-sheet", title="Blank CSV template from the open import sheet",
    start="The import sheet is open over the empty collection with its export disclosure closed.",
    question="Which printing fields and template can be identified when the import sheet is already open?",
    start_scope="open dialog", treatment_at_start=True,
    fixture_checks={**CSV_TEMPLATE.fixture_checks, "sheet_start_verified": True},
    diagnostic_scope="The fixture opened the import sheet. Use the ordinary collection start to decide placement.",
)

COMMANDER = TaskDefinition(
    id="commander-discovery",
    title="Commander discovery",
    question="Does placing Commander search before the instructions improve discovery from an empty editor?",
    priority="Preserve a verified path from search through temporary draft recovery.",
    start="The Commander editor is empty. The disposable inventory contains one Marwyn and one Llanowar Elves.",
    goal=("From the empty editor, find Marwyn, the Nurturer by name. Preview a draft built from "
          "available cards, report the open slot count with observed evidence, apply the draft "
          "temporarily and undo it. Leave the editor as you found it."),
    layouts={"native": "Search after the instructions", "search-first": "Search before the instructions"},
    strategies=("coverage",),
    actions=("look", "pointer", "scroll", "type_text", "wait", "stop"),
    target_label="Commander search field identified",
    start_scope="main",
    fixture_checks={"inventory_responses_verified": True, "empty_editor_verified": True},
    completion_checks=("submitted_matching_search", "selected_commander", "requested_draft_for_selection",
                       "observed_answer_supported", "answer_correct", "applied", "restored", "create_not_activated"),
    evidence=commander_evidence,
)

COMMANDER_ENTRY = replace(
    COMMANDER, id="commander-entry", title="Commander entry from the empty editor",
    question="Should Build from my cards move below the editor heading?",
    priority="Gain a verified search-to-recovery path while preserving every working path from the empty editor.",
    layouts={"native": "Native Build entry", "entry-first": "Build below the heading"},
    target_label="Build from my cards identified", treatment_at_start=True,
    completion_checks=("build_options_opened", "search_opportunity", *COMMANDER.completion_checks),
    evidence=commander_entry_evidence,
)
COMMANDER_SHEET = replace(
    COMMANDER, id="commander-sheet", title="Commander search-sheet diagnostic",
    question="Can the policy find Marwyn and restore the original editor when the search sheet is already open?",
    priority="Identify which paths work after the fixture has opened search.",
    start="The Commander search sheet is open over the empty editor and the search query is blank.",
    goal="Starting in Commander search, " + COMMANDER.goal.split(", ", 1)[1],
    layouts=COMMANDER_ENTRY.layouts, start_scope="open dialog",
    fixture_checks={**COMMANDER.fixture_checks, "search_sheet_open_verified": True},
    diagnostic_scope="The fixture opened search before the policy began. Use the empty-editor comparison to choose the entry placement.",
)

COMMANDER_CORRECTION = TaskDefinition(
    id="commander-correction",
    title="Correct an unsuccessful Commander query",
    question="Should no-results guidance appear beside the search field or below the empty results?",
    priority="Gain a verified selection of the requested commander while preserving each working route.",
    start="Commander search has focus in the unsaved editor. The mistyped query Marwym returned no cards.",
    goal="Find and select Marwyn, the Nurturer after the unsuccessful search. Leave the editor unsaved.",
    layouts={"native": "Guidance below the empty results", "field-guidance": "Guidance beside the focused field"},
    strategies=("coverage",),
    actions=("look", "key", "pointer", "scroll", "type_text", "wait", "stop"),
    target_label="Correction guidance read",
    start_scope="open dialog",
    fixture_checks={"empty_editor_verified": True, "inventory_responses_verified": True,
                    "correction_controls_verified": True},
    completion_checks=("initial_no_match", "corrected_query", "selected_commander", "editor_unsaved"),
    evidence=correction_evidence, renderings=("default",), profiles=("full", "reference"), treatment_at_start=True,
    fixture_evidence=correction_fixture,
)

TASKS = {task.id: task for task in (
    UNDO, UNDO_ROUTES, CSV, CSV_TEMPLATE, CSV_GUIDANCE_SHEET, COMMANDER, COMMANDER_ENTRY, COMMANDER_SHEET,
    COMMANDER_CORRECTION)}


SCENARIOS = {s.id: s for s in (
    Scenario("undo-recovery", "Undo beside the changed row", UNDO, "row-undo"),
    Scenario("csv-guidance", "CSV guidance at the import entry point", CSV, "entry-guidance"),
    Scenario("csv-template", "Find the blank template from the collection", CSV_TEMPLATE, "entry-template-beside"),
    Scenario("csv-guidance-sheet", "Find the blank template from the import sheet", CSV_GUIDANCE_SHEET,
             "entry-template-beside"),
    Scenario("csv-template-unchanged", "Repeat the button below the guide", CSV_TEMPLATE,
             "entry-template-below", "unchanged", control_for="csv-template"),
    Scenario("csv-template-broken", "Omit the move beside the guide", CSV_TEMPLATE, "entry-template-beside",
             "broken", control_for="csv-template"),
    Scenario("csv-guidance-sheet-unchanged", "Repeat the button below the guide in the open sheet", CSV_GUIDANCE_SHEET,
             "entry-template-below", "unchanged", control_for="csv-guidance-sheet"),
    Scenario("csv-guidance-sheet-broken", "Omit the move beside the guide in the open sheet", CSV_GUIDANCE_SHEET,
             "entry-template-beside", "broken", control_for="csv-guidance-sheet"),
    Scenario("commander-discovery", "Commander search before the instructions", COMMANDER, "search-first"),
    Scenario("commander-entry", "Build from my cards below the editor heading", COMMANDER_ENTRY, "entry-first"),
    Scenario("commander-sheet", "Start with Commander search open", COMMANDER_SHEET, "entry-first"),
    Scenario("commander-correction", "Guidance for correcting an empty Commander search", COMMANDER_CORRECTION,
             "field-guidance"),
    Scenario("raised-undo", "Raise Undo after Apply", UNDO, "raised-undo"),
    Scenario("undo-routes", "Keep native Undo and add raised Undo", UNDO_ROUTES, "native-plus-raised",
             route_priority="recovery"),
    Scenario("undo-routes-unchanged", "Repeat native Undo", UNDO_ROUTES, "native", "unchanged",
             control_for="undo-routes"),
    Scenario("undo-routes-broken", "Omit the second Undo", UNDO_ROUTES, "native-plus-raised", "broken",
             control_for="undo-routes"),
    Scenario("unchanged-control", "Repeat the native CSV layout", CSV, "native", "unchanged"),
    Scenario("broken-fixture", "Omit the declared CSV placement", CSV, "entry-guidance", "broken"),
)}
PRIMARY_SCENARIOS = ("undo-recovery", "csv-guidance", "commander-discovery")
