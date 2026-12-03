"""Load the ranked workflows and detailed tasks from Deck Lab's tracked inventory."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import subprocess


SOURCE_PATH = "decklab/design/feature-inventory.md"
PLAYER_TIERS = {"Core", "High", "Supporting", "Specialized"}
TIERS = PLAYER_TIERS | {"Operator", "Development"}
DECLARED_TOTALS = re.compile(
    r"\*\*(\d+) player tasks\*\* and \*\*(\d+) administrator or operator tasks\*\*, "
    r"plus (\d+) restricted or development entries"
)
MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
HARDWARE = "physical device or native dialog"
ENGINE = "installed simulation engine"
NETWORK = "configured service or external data source"
ACCOUNT = "configured household or external sign-in"

# These are dependencies for some branches, whose browser surfaces may still be exercised.
DEPENDENCIES = {
    "Paste or import a public deck link": (NETWORK,),
    "Print missing-card proxies": (HARDWARE,),
    "Scan a single card or enter its name": (HARDWARE,),
    "Review uncertain scans and metadata": (HARDWARE,),
    "Save a scan or take it to another session": (HARDWARE,),
    "Scan a stack with a live camera": (HARDWARE,),
    "Scan a binder page or scanner batch": (HARDWARE,),
    "Reuse scanning for counts": (HARDWARE,),
    "Scan token cards": (HARDWARE,),
    "Dated shop reference": (NETWORK,),
    "Audit a storage section": (HARDWARE,),
    "Scan a deck for differences": (HARDWARE,),
    "Print a box label": (HARDWARE,),
    "Standard outside test": (ENGINE,),
    "Test a draft change": (ENGINE,),
    "Test a precon before buying": (ENGINE,),
    "Simulate a four-player Commander pod": (ENGINE,),
    "Cross-check with another simulator": (ENGINE,),
    "Remember this device": (ACCOUNT,),
    "Sign in from outside home": (ACCOUNT,),
    "Home Screen launch": (HARDWARE,),
    "Set up members": (ACCOUNT,),
    "Restart the server": (NETWORK,),
}

# Each entry describes assertions present in a specific Deck Lab fixture script.
# A passing run can corroborate these assertions, separately from Percept policy results.
# Direct checks exercise the core synthetic behaviour in a row. Partial checks cover a
# part of the goal, a single entry path or a mounted/read-only presentation.
SUITE_SOURCE_CHECKS = (
    ("composition", "composition.js", "direct", "Opens the library Preview and Cards and verifies the retained library selection.",
     ("Open a saved deck", "Browse the deck shelf")),
    ("composition", "composition.js", "partial", "Measures library filters and checks an empty filtered address.",
     ("Find and sort decks",)),
    ("phone-workflows", "phone-workflows.js:deckCards", "direct", "Opens Missing, Pictures, Category, card viewer and the substitute sheet from populated Cards.",
     ("Read the decklist", "Find a substitute for a shortage")),
    ("phone-workflows", "phone-workflows.js:deckCards", "direct", "Reads a public deck without issuing the lookup for its private inventory.",
     ("Visibility within a shared record",)),
    ("deck-evaluation", "deck-evaluation.js:addPersonalCopy", "direct", "Adds an exact personal printing, verifies the revised shortage and updates that printing through Edit copies.",
     ("See what the collection covers", "Browse exact printings", "Enter or correct one printing")),
    ("deck-evaluation", "deck-evaluation.js:addPersonalCopy", "partial", "Uses the Free now and exact-printing filter and reopens the filtered address in one collection.",
     ("Search the recorded pool", "Find an available copy")),
    ("capture", "repair-checks.js:checkGuideDestination", "direct", "Follows How to play, checks anchoring, focus, Back and Forward.",
     ("Read the play guide",)),
    ("deck-evaluation", "deck-evaluation.js:archives", "direct", "Checks the legacy address, archived list/table, public boundaries and archive integrity after a save.",
     ("Read an older Alternative list", "Read an older availability table")),
    ("deck-evaluation", "deck-evaluation.js:personalImport", "direct", "Creates a personal Commander deck from a pasted list and verifies the saved list.",
     ("Start a deck",)),
    ("deck-evaluation", "deck-evaluation.js:personalImport", "partial", "Imports a pasted list. External deck URLs are an additional intake path.",
     ("Paste or import a public deck link",)),
    ("editor", "editor.js", "direct", "Exercises ordinary editor actions including phone quantity steppers, draft checks, row Undo and Commander entry.",
     ("Edit on a phone, tablet or computer", "Find cards for the draft", "Edit lines and sections", "Recover an unsaved edit")),
    ("editor", "editor.js", "partial", "Opens the wishlist filter in the editor and finds a card from that source.",
     ("Wishlist in deck building",)),
    ("deck-evaluation", "deck-evaluation.js:compare,checkDeckRecords", "direct", "Compares proposed and saved lists, keeps and resumes a draft in a fresh browser, and independently checks recorded deck state.",
     ("Check a draft and save it", "Keep a draft across devices", "Read and recover earlier versions")),
    ("precon-ideas", "precon-ideas.js:discoverIdea", "direct", "Saves an idea from a ranked published precon and verifies unchanged stock.",
     ("Find a deck to build from the pool",)),
    ("precon-ideas", "precon-ideas.js:discoverCommanderIdea", "direct", "Saves an idea from the library's commander search and verifies unchanged stock.",
     ("Find commanders the collection supports",)),
    ("precon-ideas", "precon-ideas.js:discoverIdea,discoverCommanderIdea", "partial", "Tests standings and idea creation from the library. The Collection menu is a separate entry path.",
     ("Explore decks using recorded cards",)),
    ("precon-ideas", "precon-ideas.js:startIdea", "direct", "Records an owned copy through the intake review independently of opening a published list as an idea.",
     ("Register a preconstructed deck you own",)),
    ("precon-ideas", "precon-ideas.js:startIdea,viewLegacy", "partial", "Opens the tests for a saved published idea and opens an older saved precon result.",
     ("Test a precon before buying",)),
    ("precon-bonus", "precon-bonus.js", "partial", "Uses invented Secret Lair contents and exercises bonus-card review with intercepted requests.",
     ("Register a Secret Lair drop",)),
    ("deck-evaluation", "deck-evaluation.js:consideringMove", "direct", "Adds and saves a Considering entry, then moves it to the Sideboard.",
     ("Keep cards to consider",)),
    ("phone-workflows", "phone-workflows.js:deckCards", "partial", "Groups a saved list by Category. Assigning, reusing and suggesting labels are additional branches.",
     ("Categorise and reuse labels",)),
    ("draft-recovery", "draft-recovery.js", "direct", "Downloads archived drafts and checks isolation across signed-in profiles.",
     ("Download an older or inaccessible draft",)),
    ("draft-recovery", "draft-recovery.js", "direct", "Verifies the exact kit notes downloaded by both signed-in profiles.",
     ("Recover notes on former home accessories",)),
    ("deck-evaluation", "deck-evaluation.js:analysis,reviewManaSwap", "direct", "Checks analysis and curve content and verifies a colour-source swap in the proposed editor list.",
     ("Check local deck rules", "Inspect the curve", "Check colour requirements")),
    ("deck-evaluation", "deck-evaluation.js:analysis", "partial", "Checks population and analysis content. Land formulas and every role breakdown are additional branches.",
     ("Check land count", "Inspect composition and roles", "Find an owned card for a role")),
    ("compare-baselines", "compare-baselines.js", "direct", "Chooses the saved History and published comparison sides and checks differences.",
     ("Compare against a baseline",)),
    ("compare-baselines", "compare-baselines.js", "partial", "Exercises History and published baseline comparisons. Two ordinary saved decks are another entry path.",
     ("Compare two decklists",)),
    ("deck-evaluation", "deck-evaluation.js:checkDeckRecords", "direct", "Checks real list and play-sheet downloads and categorized clipboard fallback.",
     ("Export a decklist", "Take a play sheet to the table")),
    ("deck-evaluation", "deck-evaluation.js:checkProxySheet", "direct", "Verifies card-sized text when proxy art is unreadable and checks sheet cleanup after intercepted printing.",
     ("Print missing-card proxies",)),
    ("hierarchy-forms-cards", "hierarchy-forms-cards.js", "partial", "Checks Spare, the calculation disclosure and uncertain assignments. The price-free export is a separate action.",
     ("Find spare cards",)),
    ("deck-evaluation", "deck-evaluation.js:collectionAndVisits", "partial", "Reaches the visible CSV option. The personal ZIP export is another branch.",
     ("Export cards or a member’s space",)),
    ("first-use", "first-use.js:verifyFileImport", "direct", "Previews source rows for a plain text file, saves once and recovers a lost confirmation through import history.",
     ("Import a collection file",)),
    ("first-use", "first-use.js:verifyFileImport", "partial", "Checks a withheld import confirmation and duplicate warning. Invalid or ambiguous source rows are additional branches.",
     ("Review and reconcile import problems",)),
    ("first-use", "first-use.js:verifyScannedImport", "direct", "Saves exact rows from injected OCR and typed name entry in fixture collections.",
     ("Scan a single card or enter its name",)),
    ("first-use", "first-use.js:pile,verifyScannedImport", "partial", "Checks alternate printing, capture review, CSV download and a fixture save. Device capture and parked scan recovery need separate evidence.",
     ("Review uncertain scans and metadata", "Save a scan or take it to another session", "Scan a stack with a live camera", "Scan a binder page or scanner batch")),
    ("first-use", "first-use.js:empty,pile", "direct", "Verifies Help and empty Collection entry, small-pile mode and the primary Add action.",
     ("Terminology and first use", "Start with a small pile")),
    ("first-use", "first-use.js:verifyFileImport,verifyScannedImport", "direct", "Imports and scans in separate fixture collections and verifies the home ledger remains unchanged.",
     ("Home and personal spaces",)),
    ("buying-list", "buying-list.js:printingCounts", "partial", "Reads distinct printings after receipt. Same-printing metadata differences need their own check.",
     ("Retain differences among copies",)),
    ("packing-checklist", "packing-checklist.js:reviewBuiltBox", "partial", "Reuses synthetic scanning in a missing-only box section. Physical capture needs separate evidence.",
     ("Reuse scanning for counts", "Scan a deck for differences")),
    ("families", "families.js:tokenWalkthrough", "direct", "Finds the same physical paired-face token by both names and checks the reopened row.",
     ("Find a physical token card",)),
    ("families", "families.js:tokenWalkthrough", "partial", "Opens the token edit form and the missing-token viewer. Save and incoming token states are additional branches.",
     ("Maintain token and reminder cards", "Find missing tokens and deliveries")),
    ("assembly-counters", "assembly-counters.js", "direct", "Saves a fixture die or counter and checks its take-along and print-list presentation.",
     ("Keep dice and counters", "Token cards, reminders and counters", "Take-along list")),
    ("assembly-counters", "assembly-counters.js", "partial", "Opens a populated packed-token state. Reallocation preview and save are additional actions.",
     ("Record and redistribute packed tokens",)),
    ("buying-list", "buying-list.js:inspectList", "direct", "Selects competing decks, verifies combined shortage and copies the purchase list.",
     ("Shopping list", "Review and copy")),
    ("buying-list", "buying-list.js:inspectList", "partial", "Checks one cheapest-printing estimate alongside the combined quantities.",
     ("Cost to finish a deck",)),
    ("buying-list", "buying-list.js", "direct", "Adds a required copy to the fixture purchase queue and verifies that availability remains unchanged until arrival.",
     ("Shared purchase queue",)),
    ("wishlist-checks", "wishlist-checks.js", "direct", "Adds an entry, changes notes, verifies a withheld acknowledgement and checks privacy across profiles.",
     ("Private wishlist",)),
    ("buying-list", "buying-list.js:checklist,linkedChecklist,checklistWhenCountsFail", "direct", "Saves and reopens private copy decisions with lost-confirmation recovery and a separate saved-deck checklist and fallback.",
     ("Private checklist without a complete collection", "Checklist for a saved deck", "Decide what to look for or buy")),
    ("shopping-reviews", "shopping-reviews.js", "partial", "Previews and applies a saved shop quote using an invented source. It uses no configured shop.",
     ("Dated shop reference",)),
    ("buying-list", "buying-list.js:placeOrder,receive", "direct", "Saves fixture orders, opens exact and partial receipt checklists and verifies one alternate printing and the remaining pending stock after an incomplete reply.",
     ("Incoming deliveries", "Record an order", "Receipt checklist", "Physical corrections", "Whole, mixed and partial arrivals", "Resume, review and record")),
    ("buying-list", "buying-list.js:pack", "partial", "Verifies that received copies immediately become available to packing. Filing advice and later reminders are separate surfaces.",
     ("Where these go", "File new arrivals")),
    ("order-queue-undo", "order-queue-undo.js", "partial", "Uses intercepted Activity Undo for order, product and received corrections. The ordinary order-edit and split/cancel actions are separate.",
     ("Follow-ups and history", "Order and check corrections", "Split, cancel and remove")),
    ("shopping-reviews", "shopping-reviews.js", "partial", "Previews an invented product CSV. Published contents lookup is a separate action.",
     ("Published product contents",)),
    ("packing-checklist", "packing-checklist.js:openFromCollection", "direct", "Opens the kit catalogue and checks fitting sleeves and box selection persistence and inventory capacity in both spaces.",
     ("Accessory catalogue", "Choose sleeves and a box", "Current storage capacity")),
    ("hierarchy-secondary", "hierarchy-secondary.js", "partial", "Mounts the actual kit picker with synthetic capacity mismatch and checks the result presentation.",
     ("Fit, shortage and missing-kit checks",)),
    ("accessory-photo-record", "accessory-photo-record.js", "partial", "Exercises Activity Undo of accessory-photo metadata with intercepted writes. Adding and replacing photos are separate.",
     ("Accessory pictures",)),
    ("product-kit-undo", "product-kit-undo.js", "partial", "Exercises a historical kit reversal. Initial product-kit assignment is a separate action.",
     ("Intact-product kit",)),
    ("packing-checklist", "packing-checklist.js:reviewStorageAudit", "direct", "Finds an exact printing, saves a count discrepancy and reopens the audit while maintaining the collection quantity.",
     ("Storage map", "Audit a storage section")),
    ("ui-priorities", "ui-priorities.js", "partial", "Opens Storage setup and previews a synthetic filing change. Saving and checking the resulting setup are separate.",
     ("Configure a space's storage", "Filing rules")),
    ("packing-checklist", "packing-checklist.js:reviewBuiltBox,reviewCorrectedBox", "direct", "Starts a box check, counts, saves and verifies the corrected box releases a copy while preserving the intended deck.",
     ("Build or review the physical box", "Count a deck box by hand", "Act on a box discrepancy", "Review the box")),
    ("packing-checklist", "packing-checklist.js:transferCopy", "direct", "Chooses multiple decks, checks combined shortage and a contested copy, reopens the packing checklist and completes build, transfer and breakdown.",
     ("Choose decks that must exist together", "Allocate competing copies", "Pull, transfer and return cards", "Resume packing", "Finish the build", "Take a built deck apart")),
    ("packing-checklist", "packing-checklist.js:transferCopy", "partial", "Verifies exact printings survive transfers. Choosing and splitting scanned printings need separate checks.",
     ("Exact printings in the box",)),
    ("packing-checklist", "packing-checklist.js:printedLabel", "direct", "Checks both deck and product label content using a fixture print stub.",
     ("Print a box label",)),
    ("practice-insights", "practice-insights.js", "direct", "Opens a saved model and asserts opening hands, land drops, colour waits and commander/partner timing.",
     ("Inspect opening hands and land drops", "Inspect colour and mana use", "Check commander timing")),
    ("practice-insights", "practice-insights.js", "partial", "Opens and changes the view of a saved model only. Starting a draw check needs a separate result.",
     ("Run a draw and mana check",)),
    ("deck-evaluation", "deck-evaluation.js:analysis", "direct", "Checks the draw odds for a named card in the reviewed list.",
     ("Calculate draw odds",)),
    ("deck-evaluation", "deck-evaluation.js:reviewCommanderDisclosures", "direct", "Asserts the named offending card, a bracket mismatch, named Game Changer, the source disclosure and venue privacy.",
     ("Check Commander legality", "Review bracket and pregame disclosures")),
    ("deck-cuts", "deck-cuts.js", "direct", "Reviews possible cuts, moves a card to Considering and uses Undo in the draft.",
     ("Review possible cuts",)),
    ("bracket-fixes", "bracket-fixes.js", "direct", "Exercises blocked, unknown and overlap cases in the target-bracket cut and swap chooser.",
     ("Find cuts to meet a bracket target",)),
    ("deck-evaluation", "deck-benchmark.js:deckBenchmark", "direct", "Verifies frozen list/sample, start, stop, saved result and interrupted run against intercepted engine calls.",
     ("Standard outside test", "Read an outside test", "Monitor and stop runs", "Recover interrupted work")),
    ("deck-evaluation", "deck-benchmark.js:deckBenchmark", "partial", "Checks the current saved test's list ID and archive. Multi-revision trend comparison needs a separate walkthrough.",
     ("Track outside tests across edits",)),
    ("deck-evaluation", "deck-benchmark.js:earlierDuel", "direct", "Opens the older duel history and verifies saved head-to-head identity and counts.",
     ("Browse saved head-to-head results",)),
    ("deck-evaluation", "deck-benchmark.js:earlierDuel", "partial", "Opens an individual matchup and verifies its participants and game count. Detailed distributions need a separate check.",
     ("Inspect one matchup",)),
    ("hierarchy-secondary", "hierarchy-secondary.js", "partial", "Mounts the library test badges with invented records and measures stale-state presentation.",
     ("Spot tested decks in the library",)),
    ("deck-evaluation", "deck-evaluation.js:compare,reviewPairedEvidence", "direct", "Sends the same-size frozen proposal, opens the saved test and list IDs and verifies return to the open results history.",
     ("Test a draft change", "Read and act on a change test")),
    ("forge-pods", "forge-pods.js", "direct", "Checks seat choice, frozen list IDs, start, withheld acknowledgement, Stop, and partial-result ranges using intercepted runs.",
     ("Simulate a four-player Commander pod",)),
    ("forge-pods", "forge-pods.js", "partial", "Opens a partial result with remaining games. Restarting the remaining games is a separate condition.",
     ("Read and resume simulated pods",)),
    ("crosscheck", "crosscheck.js", "direct", "Uses normal analysis entry, a frozen request and synthetic two-engine results, withheld-start recovery and Stop.",
     ("Cross-check with another simulator",)),
    ("families", "families.js:settingsSections", "partial", "Opens settings sections and checks focus and worker policy controls, without persisting administration changes.",
     ("Control who can run and how much CPU to use", "Simulation policy and workers", "Pricing settings", "Set up members", "Database maintenance history")),
    ("deck-evaluation", "deck-evaluation.js:collectionAndVisits", "partial", "Opens the Visits section with no recorded visits as an admin and checks that a member sees the admin-only notice.",
     ("Visit history",)),
    ("phone-workflows", "phone-workflows.js", "partial", "Opens the home venue notes from Commander Analysis and checks reader privacy. Persisting edited venue settings is a separate check.",
     ("Commander night",)),
    ("shell-layout", "shell-layout.js:navigationChecks,landscapeMenus", "direct", "Verifies top and bottom navigation priority and controls on phone and wider viewports, including landscape menus.",
     ("Navigate on a phone, tablet or desktop",)),
    ("shell-layout", "shell-layout.js:keyboardChecks,landscapeMenus", "partial", "Checks keyboard actions and focus movement. Screen readers and OS assistive modes need different evidence.",
     ("Keyboard and assistive navigation",)),
    ("families", "families.js:qualifyFailedReads", "partial", "Verifies failure and recovery UI for injected read failures in fixture routes.",
     ("Recover after a connection or page failure",)),
    ("queue-workload", "queue-workload.js", "partial", "Checks a fixture queue run indicator and metadata. Arrival and update notices are other conditions.",
     ("Status while doing other things",)),
    ("shell-layout", "search-results-check.js", "direct", "Keeps deck search usable during an injected card-search failure, checks Retry and retained focus.",
     ("Global search",)),
    ("card-viewer-details", "card-viewer-details.js:lookupFromSearch,exactPrintingFromShortlist", "direct", "Opens Rules and injected Rulings, verifies emitted printing links and observed focus, and chooses an exact Foil printing.",
     ("Read the card or look up a ruling", "Link to a particular card", "Choose a printing and finish")),
    ("shell-layout", "shell-layout.js:collectionViewerUseChecks,collectionFindChecks", "direct", "Follows own and held deck-use links and checks the readability of long uses in the card viewer.",
     ("Find your copies and the decks using them",)),
    ("families", "families.js:sharingWalkthrough", "direct", "Previews collection-and-token sharing, withholds its acknowledgement, verifies reader access, then revokes it and verifies refusal.",
     ("Public or Private by category", "Preview sharing")),
    ("collection-undo", "collection-undo.js", "direct", "Filters Changes, reviews the exact inverse row, submits once through the synthetic write and verifies the reversal alongside the original.",
     ("Browse the change history", "Review and save an undo")),
    ("phone-workflows", "phone-workflows.js:historyDownload", "partial", "Verifies both participating profiles’ exact fixture JSON download and mixed-duel privacy. Other download kinds need separate checks.",
     ("Download past games and sideboard plans",)),
    ("draft-recovery", "draft-recovery.js", "partial", "Recovers an initially failed game history download and verifies saved lists and a redacted opposing list in the resulting JSON.",
     ("Download past games and sideboard plans",)),
)

# Some suite summaries preserve a named result after its assertion. A report can promote
# such a mapping to case evidence only when the qualification index confirms the result.
NAMED_SUITE_RESULTS = {
    ("buying-list", "buying-list.js", "Shared purchase queue"): "results.0.queueVisibleAfterAdding",
    ("buying-list", "buying-list.js:inspectList", "Shopping list"): "results.0.home",
    ("buying-list", "buying-list.js:inspectList", "Review and copy"): "results.0.home",
    ("buying-list", "buying-list.js:printingCounts", "Retain differences among copies"): "results.0.printingsAfterPartial",
    ("buying-list", "buying-list.js:checklist,linkedChecklist,checklistWhenCountsFail", "Private checklist without a complete collection"): "results.0.recoveredChecklistSave",
    ("buying-list", "buying-list.js:placeOrder,receive", "Whole, mixed and partial arrivals"): "results.0.recoveredPartialArrival",
    ("buying-list", "buying-list.js:placeOrder,receive", "Resume, review and record"): "results.0.recoveredPartialArrival",
    ("buying-list", "buying-list.js:placeOrder,receive", "Physical corrections"): "results.0.printingsAfterPartial",
    ("deck-evaluation", "deck-evaluation.js:addPersonalCopy", "See what the collection covers"): "personal_missing_after_add",
    ("deck-evaluation", "deck-evaluation.js:collectionAndVisits", "Visit history"): "home_collection.visit_report",
    ("deck-evaluation", "deck-evaluation.js:consideringMove", "Keep cards to consider"): "manual_move",
    ("deck-evaluation", "deck-evaluation.js:analysis,reviewManaSwap", "Check colour requirements"): "mana_swaps_from_analysis",
    ("deck-evaluation", "deck-evaluation.js:checkDeckRecords", "Export a decklist"): "deck_records",
    ("deck-evaluation", "deck-evaluation.js:checkDeckRecords", "Take a play sheet to the table"): "deck_records",
    ("deck-evaluation", "deck-evaluation.js:checkProxySheet", "Print missing-card proxies"): "proxy_sheet",
    ("deck-evaluation", "deck-evaluation.js:reviewCommanderDisclosures", "Check Commander legality"): "commander_disclosures",
    ("deck-evaluation", "deck-evaluation.js:reviewCommanderDisclosures", "Review bracket and pregame disclosures"): "commander_disclosures",
    ("deck-evaluation", "deck-benchmark.js:deckBenchmark", "Standard outside test"): "home_test",
    ("deck-evaluation", "deck-benchmark.js:deckBenchmark", "Read an outside test"): "home_test",
    ("deck-evaluation", "deck-benchmark.js:earlierDuel", "Browse saved head-to-head results"): "home_test.earlier_duel",
    ("deck-evaluation", "deck-benchmark.js:earlierDuel", "Inspect one matchup"): "home_test.earlier_duel",
    ("deck-evaluation", "deck-evaluation.js:compare,reviewPairedEvidence", "Test a draft change"): "paired_evidence",
    ("deck-evaluation", "deck-evaluation.js:compare,reviewPairedEvidence", "Read and act on a change test"): "paired_evidence",
    ("draft-recovery", "draft-recovery.js", "Download an older or inaccessible draft"): "recovered",
    ("draft-recovery", "draft-recovery.js", "Download past games and sideboard plans"): "game_history",
    ("packing-checklist", "packing-checklist.js:openFromCollection", "Current storage capacity"): "results.0.storageCapacity",
    ("packing-checklist", "packing-checklist.js:reviewStorageAudit", "Audit a storage section"): "results.0.savedStorageAuditWithoutChangingCopies",
    ("packing-checklist", "packing-checklist.js:reviewStorageAudit", "Storage map"): "results.0.savedStorageAuditWithoutChangingCopies",
    ("packing-checklist", "packing-checklist.js:reviewBuiltBox", "Scan a deck for differences"): "results.0.reviewedScanFindingsOnPhone",
    ("packing-checklist", "packing-checklist.js:reviewBuiltBox,reviewCorrectedBox", "Act on a box discrepancy"): "results.0.correctedBoxAndReleasedCopy",
    ("packing-checklist", "packing-checklist.js:reviewBuiltBox,reviewCorrectedBox", "Review the box"): "results.0.reviewedBoxOnPhone",
    ("packing-checklist", "packing-checklist.js:transferCopy", "Pull, transfer and return cards"): "results.0.confirmedTransfer",
    ("packing-checklist", "packing-checklist.js:transferCopy", "Resume packing"): "results.0.resumed",
    ("precon-ideas", "precon-ideas.js:discoverIdea", "Find a deck to build from the pool"): "spaces.home.discovery_idea",
    ("precon-ideas", "precon-ideas.js:discoverCommanderIdea", "Find commanders the collection supports"): "spaces.home.commander_idea",
    ("precon-ideas", "precon-ideas.js:startIdea", "Register a preconstructed deck you own"): "spaces.home.owned",
    ("precon-ideas", "precon-ideas.js:startIdea,viewLegacy", "Test a precon before buying"): "spaces.home.legacy_tested_list",
    ("wishlist-checks", "wishlist-checks.js", "Private wishlist"): "wishlist.homeSaveRecovered",
}

# These links connect detailed feature rows to the ranked walkthroughs that explicitly
# call for their behaviour. A row may be relevant to more than one ranked walkthrough.
WORKFLOW_FEATURES = {
    1: ("Open a saved deck", "Read the decklist", "Browse the deck shelf", "Find and sort decks",
        "See what the collection covers", "Edit on a phone, tablet or computer", "Edit lines and sections",
        "Check a draft and save it", "Find a substitute for a shortage"),
    2: ("Search the recorded pool", "Find an available copy", "Browse exact printings",
        "Enter or correct one printing", "Find loose copies or incomplete records"),
    3: ("Build or review the physical box", "Choose decks that must exist together", "Allocate competing copies",
        "Resume packing", "Count a deck box by hand", "Act on a box discrepancy", "Review the box",
        "Scan a deck for differences", "Exact printings in the box"),
    4: ("Check local deck rules", "Inspect the curve", "Check land count", "Check colour requirements",
        "Inspect composition and roles", "Compare two decklists", "Compare against a baseline",
        "Check a draft and save it"),
    5: ("Standard outside test", "Read an outside test", "Track outside tests across edits",
        "Test a draft change", "Read and act on a change test"),
    6: ("Shopping list", "Review and copy", "Shared purchase queue", "Private checklist without a complete collection"),
    7: ("Check Commander legality", "Review bracket and pregame disclosures", "Inspect complete combos"),
    8: ("Accessory catalogue", "Choose sleeves and a box", "Fit, shortage and missing-kit checks",
        "Record and use a printing's location", "Storage map", "Audit a storage section", "Follow up on a storage difference"),
    9: ("Incoming deliveries", "Record an order", "Receipt checklist", "Physical corrections",
        "Whole, mixed and partial arrivals", "Resume, review and record"),
    10: ("Import a collection file", "Review and reconcile import problems", "Scan a single card or enter its name",
         "Review uncertain scans and metadata", "Scan a stack with a live camera", "Scan a binder page or scanner batch"),
    11: ("Global search", "Read the card or look up a ruling", "Find your copies and the decks using them",
         "Link to a particular card", "Choose a printing and finish"),
    12: ("Find a physical token card", "Find missing tokens and deliveries", "Keep dice and counters",
         "Token cards, reminders and counters", "Take-along list"),
    13: ("Find a deck to build from the pool", "Find commanders the collection supports", "Start a deck",
         "Register a preconstructed deck you own"),
    14: ("Keep a draft across devices", "Read and recover earlier versions", "Private wishlist"),
    15: ("Private checklist without a complete collection", "Checklist for a saved deck", "Decide what to look for or buy"),
    16: ("Public or Private by category", "Preview sharing", "Browse the change history", "Review and save an undo"),
    17: ("Simulate a four-player Commander pod", "Read and resume simulated pods", "Cross-check with another simulator",
         "Monitor and stop runs"),
    18: ("Export a decklist", "Print missing-card proxies", "Take a play sheet to the table",
         "Read and recover earlier versions", "Read an older Alternative list", "Read an older availability table",
         "Download past games and sideboard plans"),
}


def _suite_checks_by_name() -> dict:
    checks_by_name = {}
    for suite, source, coverage, assertion, names in SUITE_SOURCE_CHECKS:
        for name in names:
            check = {
                "suite": suite, "source": f"decklab/ui_review/{source}",
                "coverage": coverage, "assertion": assertion,
            }
            if result := NAMED_SUITE_RESULTS.get((suite, source, name)):
                check["check"] = result
            checks_by_name.setdefault(name, []).append(check)
    return checks_by_name


def _workflow_ranks_by_name() -> dict:
    ranks_by_name = {}
    for rank, names in WORKFLOW_FEATURES.items():
        for name in names:
            ranks_by_name.setdefault(name, []).append(rank)
    return ranks_by_name


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _scope(importance: str, area: str, section: str, name: str) -> str:
    if importance in PLAYER_TIERS:
        return "player-browser"
    if importance == "Development":
        return "development"
    if section == "Administration in the browser" or name == "Control who can run and how much CPU to use":
        return "admin-browser"
    if area == "Self-hosting and operator tools" and section == "Running and maintaining a Deck Lab server":
        return "operator-infrastructure"
    return "operator-cli"


def parse_inventory(source: str, revision: str) -> dict:
    """Parse source rows and keep their one-based lines and literal review instructions."""
    workflows = {}
    walkthroughs = {}
    features = []
    area = section = ""
    suite_checks = _suite_checks_by_name()
    workflow_ranks = _workflow_ranks_by_name()

    for line_number, line in enumerate(source.splitlines(), 1):
        if line.startswith("## "):
            area, section = line[3:], ""
            continue
        if line.startswith("### "):
            section = line[4:]
            continue
        if not line.startswith("| ") or not line.endswith(" |"):
            continue
        cells = [cell.strip() for cell in line[1:-1].split("|")]
        if cells[0].isdigit():
            rank = int(cells[0])
            if area == "Features by importance":
                _, linked_name, expected_use, distinguishing_feature = cells
                link = MARKDOWN_LINK.fullmatch(linked_name)
                if not link or rank in workflows:
                    raise ValueError(f"Invalid ranked workflow at inventory line {line_number}")
                workflows[rank] = {
                    "rank": rank, "name": link[1], "anchor": link[2],
                    "expected_use": expected_use, "distinguishing_feature": distinguishing_feature,
                    "source_line": line_number,
                }
            if section.startswith("Walk through the "):
                _, walkthrough, suggested_suites = cells
                if rank in walkthroughs:
                    raise ValueError(f"Duplicate workflow walkthrough at inventory line {line_number}")
                walkthroughs[rank] = {
                    "walkthrough": walkthrough, "suggested_suites": re.findall(r"`([\w-]+)`", suggested_suites),
                    "walkthrough_line": line_number,
                }
        elif len(cells) == 3 and cells[1] in TIERS:
            name, importance, description = cells
            features.append({
                "id": f"{_slug(section)}/{_slug(name)}", "area": area, "section": section,
                "name": name, "importance": importance, "description": description,
                "scope": _scope(importance, area, section, name),
                "dependencies": list(DEPENDENCIES.get(name, ())), "source_line": line_number,
                "suite_checks": suite_checks.get(name, []), "workflow_ranks": workflow_ranks.get(name, []),
            })

    expected_ranks = set(range(1, len(workflows) + 1))
    if not workflows or set(workflows) != expected_ranks or set(walkthroughs) != expected_ranks:
        raise ValueError("Deck Lab inventory ranks and walkthroughs do not match")
    if len({feature["id"] for feature in features}) != len(features):
        raise ValueError("Deck Lab inventory has duplicate detailed feature IDs")
    by_importance = Counter(feature["importance"] for feature in features)
    totals = DECLARED_TOTALS.search(source)
    observed_totals = (sum(by_importance[tier] for tier in PLAYER_TIERS),
                       by_importance["Operator"], by_importance["Development"])
    if not totals or tuple(map(int, totals.groups())) != observed_totals:
        raise ValueError(f"Deck Lab inventory declares different feature totals from {observed_totals}")

    return {
        "revision": revision, "source_path": SOURCE_PATH,
        "source_sha256": sha256(source.encode("utf-8")).hexdigest(),
        "workflows": [workflows[rank] | walkthroughs[rank] for rank in sorted(expected_ranks)],
        "features": features,
        "counts": {
            "workflows": len(workflows), "features": len(features),
            "by_importance": dict(sorted(by_importance.items())),
            "by_scope": dict(sorted(Counter(feature["scope"] for feature in features).items())),
        },
    }


def load_inventory(decklab: Path, revision: str) -> dict:
    """Read the exact Git object used by the review, independent of working-tree edits."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Deck Lab revision must be a full lowercase Git commit ID")
    source = subprocess.check_output(
        ["git", "-C", str(decklab), "show", f"{revision}:{SOURCE_PATH}"], timeout=20,
    ).decode("utf-8")
    return parse_inventory(source, revision)
