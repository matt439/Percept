# Percept

Percept is an experimental usability harness. It asks whether a layout change affects what a policy discovers when the policy must explicitly look around. The policy receives structured text and shape observations, not screenshots or unrestricted DOM/AX data. The task evaluator can see private state; the policy cannot.

Percept's goal is to explain which design to choose and why. A developer should be able to compare layouts for a task in their own app, see which task outcomes support a choice, and open the exact steps that explain it. The first worked example will compare Undo placements at default and enlarged text. The [long-term roadmap](docs/ROADMAP.md) develops the replay, perception models, reusable tasks and regression checks that make this advice useful across applications.

## Run locally

Requires Python 3.10+ and the dependencies in the original contracts bundle.

```powershell
python -m pip install -r contracts/requirements.txt
python contracts/validate_contracts.py
python -m unittest discover -s tests -v
python -m percept.demo
```

The synthetic demonstration applies a temporary setting, reads the new status, and finds Undo. Only Undo's placement differs. The CLI runs an identical rule-based scan policy across each layout with reference, narrow-field and full-structured engineering conditions. Use `--seed 17` to choose a reproducible trace identity; the policy itself is deterministic and this flag does not randomize the scene. Use `--trace <new-file>` for structured evidence. Prefer the ignored `artifacts/` directory.

The profiles are engineering apertures in CSS pixels. This experiment does not predict human behaviour, represent glaucoma, or test a person. The synthetic keyboard, scroll, typed input and external policy adapters are deliberately not enabled. The model of reading uses synthetic word boxes and cumulative acquisition under explicit looks, not measured glyph visibility. The full-structured control is intentionally allowed immediate text. Colour and contrast simulation beyond coarse cues and a text legibility threshold is not implemented.

The [Validation notes](docs/VALIDATION.md) cover the screenshot-free DeckLab fixture, Commander discovery, paired Undo experiments with deterministic and local LLM policies, and the CSV guidance benchmark. Constrained profiles pay for a new look before reading newly exposed text.

Generate the [offline Undo design brief](docs/VALIDATION.md#offline-undo-design-brief) to see the placement recommendation, the outcomes for each search strategy, and the trace steps behind them.

## Project docs

- [Documentation](docs/README.md) links the original plan, design contracts and exploratory ideas.
- [TODO.md](TODO.md#now) tracks open work.
- [AGENTS.md](AGENTS.md) covers contributor workflow, repo layout and verification.
