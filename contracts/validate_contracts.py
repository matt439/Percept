#!/usr/bin/env python3
"""Validate the design contracts and adversarial boundary examples; no browser is used.

Requires jsonschema >= 4. This checks contract syntax and selected temporal invariants,
not the correctness of an extractor, perception model, isolation or human validity.
"""
from __future__ import annotations
import copy
import json
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

HERE = Path(__file__).resolve().parent
SCHEMA_NAMES = ('capture', 'view', 'action', 'persona', 'action-result', 'experiment')
SCHEMAS = {n: json.loads((HERE / f'{n}.schema.json').read_text()) for n in SCHEMA_NAMES}
VALIDATORS = {n: Draft202012Validator(s, format_checker=FormatChecker()) for n, s in SCHEMAS.items()}

class ContractError(ValueError):
    """Private diagnostic; never forward this exception text to the study agent."""

def example(name: str) -> dict[str, Any]:
    return json.loads((HERE / 'examples' / f'{name}.illustrative.json').read_text())

def validate(name: str, value: dict[str, Any]) -> None:
    VALIDATORS[name].validate(value)

def inside(point: dict, rect: dict) -> bool:
    return (rect['x'] <= point['x'] < rect['x'] + rect['width']
            and rect['y'] <= point['y'] < rect['y'] + rect['height'])

def in_viewport(point: dict, view: dict) -> bool:
    d = view['viewport_css_px']
    return 0 <= point['x'] < d['width'] and 0 <= point['y'] < d['height']

def refs(view: dict) -> set[str]:
    return {r['ref'] for r in view['observed_regions']}

def evidence_set(view: dict) -> set[tuple[str, str]]:
    return {(view['view_id'], r) for r in refs(view)}

def check_view(view: dict, persona: dict) -> None:
    """Check the constrained visual envelope. Public chunks alone cannot prove a charge."""
    validate('view', view)
    validate('persona', persona)
    rows = view['observed_regions']
    if len(refs(view)) != len(rows):
        raise ContractError('duplicate_ref')
    if view['focus_ref'] is not None and view['focus_ref'] not in refs(view):
        raise ContractError('unobserved_focus')
    ring_refs = [r['ref'] for r in rows if 'focus_ring' in r['visible_cues']]
    if ring_refs != ([view['focus_ref']] if view['focus_ref'] is not None else []):
        raise ContractError('focus_must_match_observed_ring')
    if not ring_refs and set(view['allowed_key_chords']) & {'Enter', 'Space'}:
        raise ContractError('activation_requires_observed_focus')
    if 'Control+A' in view['allowed_key_chords'] and not any(
            r['ref'] == view['focus_ref'] and r['can_type_if_focused'] for r in rows):
        raise ContractError('select_all_requires_observed_field')
    if not in_viewport(view['fixation_css_px'], view):
        raise ContractError('fixation_outside_viewport')
    sensor = persona['enforced_sensor']
    if sensor['gaze']['min_dwell_ms'] > sensor['gaze']['max_dwell_ms']:
        raise ContractError('invalid_dwell_interval')
    if view['geometry_grid_css_px'] != sensor['geometry_grid_css_px']:
        raise ContractError('wrong_geometry_grid')
    if len(rows) > sensor['field']['max_observed_regions']:
        raise ContractError('too_many_observed_regions')
    if len(view['peripheral_cues']) > sensor['field']['max_peripheral_regions']:
        raise ContractError('too_many_peripheral_cues')
    aperture = sensor['field']['aperture']
    dims = view['viewport_css_px']
    gaze = view['fixation_css_px']
    field_left = max(0, gaze['x'] + aperture['x'] * dims['width'])
    field_top = max(0, gaze['y'] + aperture['y'] * dims['height'])
    field_right = min(dims['width'], gaze['x'] + (aperture['x'] + aperture['width']) * dims['width'])
    field_bottom = min(dims['height'], gaze['y'] + (aperture['y'] + aperture['height']) * dims['height'])
    for region in rows + view['peripheral_cues']:
        box = region['bounds_css_px']
        if (box['x'] < field_left or box['y'] < field_top
                or box['x'] + box['width'] > field_right
                or box['y'] + box['height'] > field_bottom):
            raise ContractError('region_outside_declared_aperture')
    reading = sensor['reading']
    looks_used = persona['run_budget']['max_looks'] - view['budgets']['looks_remaining']
    actions_used = persona['run_budget']['max_actions'] - view['budgets']['actions_remaining']
    if not 0 <= looks_used <= actions_used:
        raise ContractError('look_and_action_budgets_disagree')
    remaining = view['budgets']['read_words_remaining']
    if not looks_used and remaining:
        raise ContractError('reading_budget_before_first_look')
    region_looks = looks_used if reading['repeated_looks_may_reveal_more'] else min(looks_used, 1)
    word_count = 0
    for row in rows:
        chunks = row['observed_text_chunks'] or []
        count = sum(len(s.split()) for s in chunks)  # Example language: English.
        if count > region_looks * reading['max_words_per_region']:
            raise ContractError('region_read_budget_exceeded')
        if chunks and row['reading_availability'] in ('unavailable', 'not_text'):
            raise ContractError('unavailable_text_exposed')
        if row['appearance']['contrast'] == 'unknown' and chunks and sensor['reading']['unknown_contrast_policy'] == 'suppress_text':
            raise ContractError('unknown_contrast_text_exposed')
        if row['appearance']['hue'] not in ('neutral', 'unknown') and sensor['color_discrimination'] == 'luminance_only':
            raise ContractError('color_information_exposed')
        word_count += count
        # Projection must clip reported boxes. Exact pixels still require trusted QA.
        b = row['bounds_css_px']
        if b['width'] <= 0 or b['height'] <= 0 or b['x'] < 0 or b['y'] < 0 or b['x'] + b['width'] > view['viewport_css_px']['width'] or b['y'] + b['height'] > view['viewport_css_px']['height']:
            raise ContractError('observed_region_outside_viewport')
    # Prior acquisitions can be eligible again. Only newly acquired words consume
    # the current look's allowance. This is an upper bound on visible words over
    # the episode, exact for one look. The private word ledger checks each charge.
    if word_count + remaining > looks_used * reading['max_words_per_look']:
        raise ContractError('read_budget_double_counted')
    for key, maximum in [('actions_remaining', persona['run_budget']['max_actions']), ('looks_remaining', persona['run_budget']['max_looks']), ('memory_items_remaining', persona['memory']['max_items'])]:
        if view['budgets'][key] > maximum:
            raise ContractError('budget_above_persona_limit')
    if view['budgets']['read_words_remaining'] > sensor['reading']['max_words_per_look']:
        raise ContractError('read_budget_above_persona_limit')

def check_action(action: dict, view: dict, persona: dict, *, used_action_ids=frozenset(), known_evidence=frozenset(), retained_evidence=frozenset(), wait_used_ms=0) -> None:
    """Admission checks only. No hidden target resolution or browser action occurs."""
    validate('action', action)
    check_view(view, persona)
    if action['action_id'] in used_action_ids:
        raise ContractError('replayed_action_id')
    if action['view_id'] != view['view_id']:
        raise ContractError('stale_view')
    kind = action['type']
    if kind != 'stop' and view['budgets']['actions_remaining'] == 0:
        raise ContractError('action_budget_exhausted')
    if kind in ('look', 'pointer', 'scroll'):
        p = action['at_css_px'] if kind == 'scroll' else action['point_css_px']
        if not in_viewport(p, view):
            raise ContractError('point_outside_viewport')
    if kind == 'pointer':
        allowed = ('click_and_hover',) if action['operation'] == 'click' else ('hover', 'click_and_hover')
        candidates = [r for r in view['observed_regions'] if inside(action['point_css_px'], r['bounds_css_px']) and r['pointer_permission'] in allowed]
        if 'perceived_ref' in action:
            if action['perceived_ref'] not in refs(view):
                raise ContractError('stale_or_unobserved_ref')
            candidates = [r for r in candidates if r['ref'] == action['perceived_ref']]
        if not candidates:
            raise ContractError('unobserved_or_disallowed_pointer_region')
    elif kind == 'scroll':
        if not any(inside(action['at_css_px'], r['bounds_css_px']) for r in view['observed_regions']):
            raise ContractError('scroll_requires_observed_region')
    elif kind == 'look':
        if view['budgets']['looks_remaining'] == 0:
            raise ContractError('look_budget_exhausted')
        g = persona['enforced_sensor']['gaze']
        if not g['min_dwell_ms'] <= action['dwell_ms'] <= g['max_dwell_ms']:
            raise ContractError('dwell_outside_preset')
    elif kind == 'key':
        if action['chord'] not in view['allowed_key_chords']:
            raise ContractError('key_not_allowed_in_view')
        if action['chord'] == 'Control+A' and not any(r['ref'] == view['focus_ref']
                and r['can_type_if_focused'] and 'focus_ring' in r['visible_cues'] for r in view['observed_regions']):
            raise ContractError('select_all_requires_observed_field')
    elif kind == 'type_text':
        focused = next((r for r in view['observed_regions'] if r['ref'] == view['focus_ref']), None)
        if focused is None or not focused['can_type_if_focused'] or 'focus_ring' not in focused['visible_cues']:
            raise ContractError('text_requires_observed_focused_field')
    elif kind == 'wait':
        if wait_used_ms + action['duration_ms'] > persona['run_budget']['max_wait_total_ms']:
            raise ContractError('total_wait_budget_exhausted')
    elif kind == 'stop':
        if not set(retained_evidence) <= set(known_evidence):
            raise ContractError('retained_evidence_has_no_receipt')
        allowed_evidence = set(retained_evidence) | evidence_set(view)
        cited = list(action['evidence'])
        for item in action['answer_items']:
            cited += item['evidence']
        if any((e['view_id'], e['ref']) not in allowed_evidence for e in cited):
            raise ContractError('unobserved_report_evidence')


def check_transition(action: dict, result: dict, old_view: dict, next_view: dict | None, persona: dict) -> None:
    """Check a successful admitted action's public transition; does not judge task success.

    Rejected/stale submissions are counted in a separate trusted attempt ledger. The
    production executor must enforce an attempt cap even when admission fails.
    """
    check_action(action, old_view, persona)
    validate('action-result', result)
    if result['action_id'] != action['action_id'] or result['view_id'] != action['view_id']:
        raise ContractError('result_request_mismatch')
    if action['type'] == 'stop':
        if result['new_view_id'] is not None or next_view is not None or result['evidence_refs']:
            raise ContractError('terminal_stop_has_view')
        return
    if result['status'] not in ('applied', 'no_effect', 'timeout'):
        raise ContractError('transition_requires_admitted_action_result')
    if next_view is None or result['new_view_id'] != next_view['view_id']:
        raise ContractError('missing_or_wrong_next_view')
    check_view(next_view, persona)
    if next_view['view_id'] == old_view['view_id'] or refs(next_view) & refs(old_view):
        raise ContractError('view_or_refs_reused')
    if not set(result['evidence_refs']) <= refs(next_view):
        raise ContractError('feedback_reference_not_observed')
    if next_view['budgets']['actions_remaining'] != old_view['budgets']['actions_remaining'] - 1:
        raise ContractError('action_budget_not_debited')
    acquired_look = action['type'] == 'look' and result['status'] in ('applied', 'no_effect')
    expected_looks = old_view['budgets']['looks_remaining'] - int(acquired_look)
    if next_view['budgets']['looks_remaining'] != expected_looks:
        raise ContractError('look_budget_not_debited')
    if not acquired_look and next_view['budgets']['read_words_remaining'] > old_view['budgets']['read_words_remaining']:
        raise ContractError('reading_budget_refreshed_without_look')


def check_text_acquisition(action: dict, result: dict, next_view: dict, prior_acquired: set[tuple[str, str, str]], private_projection: dict[str, list[dict[str, str]]]) -> None:
    """Optional private acquisition-ledger guard; never send its ledger to the agent.

    Each receipt has a stable source_key, per-text-run content_revision and exact
    text. This guard checks previously charged acquisition, not visual eligibility,
    valid source ranges or geometry. Those still require an actual projection engine.
    """
    charged_look = action['type'] == 'look' and result['status'] in ('applied', 'no_effect')
    for region in next_view['observed_regions']:
        chunks = region['observed_text_chunks'] or []
        receipts = private_projection.get(region['ref'], [])
        if [r['text'] for r in receipts] != chunks:
            raise ContractError('projection_chunk_without_matching_receipt')
        if not charged_look:
            for r in receipts:
                key = (r['source_key'], r['content_revision'], r['text'])
                if key not in prior_acquired:
                    raise ContractError('new_text_without_charged_look')


def check_word_acquisition(action, result, next_view, persona, *, prior_acquired, charged_by_ref, projected_by_ref):
    """Audit a constrained transition with trusted per-word receipts (revision, source, index, text).

    charged_by_ref includes words charged but suppressed by public representation
    limits. projected_by_ref lists word receipts in public order. Neither mapping
    nor the returned acquisition history belongs in a policy observation.
    """
    check_view(next_view, persona)
    if (result['new_view_id'] != next_view['view_id'] or result['action_id'] != action['action_id']
            or result['view_id'] != action['view_id']):
        raise ContractError('acquisition_transition_mismatch')
    if (set(charged_by_ref) | set(projected_by_ref)) - refs(next_view):
        raise ContractError('word_receipt_outside_current_view')
    reading = persona['enforced_sensor']['reading']
    fresh = set()
    charged_look = action['type'] == 'look' and result['status'] in ('applied', 'no_effect')
    for region in next_view['observed_regions']:
        ref = region['ref']
        charged = charged_by_ref.get(ref, ())
        if len(charged) > reading['max_words_per_region']:
            raise ContractError('per_look_region_charge_exceeded')
        if charged and not charged_look:
            raise ContractError('charge_without_look')
        for word in charged:
            if word in prior_acquired or word in fresh:
                raise ContractError('word_charged_twice')
            fresh.add(word)
        words = projected_by_ref.get(ref, ())
        chunks = region['observed_text_chunks'] or []
        if [word[-1] for word in words] != [w for chunk in chunks for w in chunk.split()]:
            raise ContractError('projected_words_without_matching_receipt')
        if any(word not in prior_acquired and word not in charged for word in words):
            raise ContractError('projected_word_without_acquisition')
    if charged_look and len(fresh) + next_view['budgets']['read_words_remaining'] != reading['max_words_per_look']:
        raise ContractError('look_charge_and_remaining_budget_disagree')
    return prior_acquired | fresh


def self_test() -> int:
    count = 0
    def ok(label, f):
        nonlocal count
        f()
        count += 1
        print(f'PASS {label}')
    def rejects(label, f):
        def rejected():
            try:
                f()
            except (ValidationError, ContractError):
                return
            raise AssertionError(f'{label}: unexpectedly accepted')
        ok(label, rejected)
    for name, schema in SCHEMAS.items():
        ok(f'schema {name}', lambda s=schema: Draft202012Validator.check_schema(s))
    for path in sorted((HERE/'examples').glob('*.illustrative.json')):
        name = path.name.split('.illustrative')[0]
        schema_name = {'action-stop':'action','view-next':'view'}.get(name,name)
        data = json.loads(path.read_text())
        ok(f'example {name}', lambda n=schema_name,d=data: validate(n,d))
    for path in sorted((HERE/'personas').glob('*.json')):
        data=json.loads(path.read_text())
        ok(f'persona preset {path.stem}',lambda d=data:validate('persona',d))
    baseline=json.loads((HERE/'personas/attentive-foveated-baseline.json').read_text())
    for name,field in [('short-reading-only',('reading','max_words_per_region')),('larger-text-only',('reading','min_font_size_css_px')),('narrow-field-only',('field','aperture'))]:
        candidate=json.loads((HERE/'personas'/f'{name}.json').read_text())
        def matched(c=candidate, f=field):
            normalized=copy.deepcopy(c)
            for key in ('persona_id','preset_name'):
                normalized[key]=baseline[key]
            normalized['enforced_sensor'][f[0]][f[1]]=baseline['enforced_sensor'][f[0]][f[1]]
            assert normalized==baseline, 'unmatched persona factor'
        ok(f'matched single factor {name}',matched)
    v, p, a = example('view'), example('persona'), example('action')
    ok('valid current pointer', lambda: check_action(a,v,p))
    narrow = copy.deepcopy(p)
    narrow['enforced_sensor']['field']['aperture'] = {'x': -0.1, 'y': -0.1, 'width': 0.2, 'height': 0.2}
    rejects('off-field regions cannot leak through a valid view envelope', lambda: check_view(v,narrow))
    ok('unknown measurements remain null', lambda: assert_unknowns(example('capture')))
    for key in ('selector','accessible_name','full_text','dom_id','hidden_count'):
        bad=copy.deepcopy(v);bad['observed_regions'][0][key]='forbidden'
        rejects(f'view rejects {key}',lambda d=bad:validate('view',d))
    for key in ('selector','javascript','navigate','locator','force'):
        bad=copy.deepcopy(a);bad[key]='forbidden'
        rejects(f'action rejects {key}',lambda d=bad:validate('action',d))
    bad=copy.deepcopy(a);bad['view_id']='view-xxxxxxxx'
    rejects('stale view',lambda:check_action(bad,v,p))
    bad=copy.deepcopy(a);bad['perceived_ref']='ref-xxxxxxxx'
    rejects('stale or unseen ref',lambda:check_action(bad,v,p))
    bad=copy.deepcopy(a);bad['point_css_px']['x']=393
    rejects('offscreen pointer boundary',lambda:check_action(bad,v,p))
    bad=copy.deepcopy(a);bad['point_css_px']={'x':300,'y':120};bad.pop('perceived_ref')
    rejects('peripheral-only region cannot be clicked',lambda:check_action(bad,v,p))
    bad=copy.deepcopy(v);bad['observed_regions'][1]['pointer_permission']='none'
    rejects('observed region without permission',lambda:check_action(a,bad,p))
    bad=copy.deepcopy(a);bad['point_css_px']={'x':30,'y':210}
    rejects('reference and point must agree',lambda:check_action(bad,v,p))
    base={k:a[k] for k in ('schema_version','kind','action_id','view_id')}
    typed={**base,'type':'type_text','text':'Temporary starter'}
    ok('observed focused text field',lambda:check_action(typed,v,p))
    select_all={**base,'type':'key','chord':'Control+A'}
    ok('select contents of observed focused field',lambda:check_action(select_all,v,p))
    button_focus=copy.deepcopy(v)
    button_focus['observed_regions'][0]['can_type_if_focused']=False
    rejects('select all requires an editable focus target',lambda:check_action(select_all,button_focus,p))
    rejects('cannot advertise select all on a button',lambda:check_view(button_focus,p))
    bad=copy.deepcopy(v);bad['focus_ref']=None
    rejects('unfocused text entry',lambda:check_action(typed,bad,p))
    key={**base,'type':'key','chord':'Tab'}
    unfocused=copy.deepcopy(v)
    unfocused['focus_ref']=None
    unfocused['observed_regions'][0]['visible_cues']=[]
    unfocused['allowed_key_chords']=['Tab','Shift+Tab','Escape']
    ok('traversal without an observed focus ring',lambda:check_action(key,unfocused,p))
    rejects('hidden activation cannot be advertised',lambda:check_view(
        dict(unfocused,allowed_key_chords=['Tab','Enter']),p))
    rejects('focus ref requires a matching visible ring',lambda:check_view(
        dict(unfocused,focus_ref=unfocused['observed_regions'][0]['ref']),p))
    rejects('key must be offered in this view',lambda:check_action(dict(key,chord='Delete'),v,p))
    look={**base,'type':'look','point_css_px':{'x':300,'y':120},'dwell_ms':200}
    ok('look may inspect a new viewport region',lambda:check_action(look,v,p))
    bad=copy.deepcopy(v);bad['budgets']['looks_remaining']=0
    rejects('exhausted look budget',lambda:check_action(look,bad,p))
    scroll={**base,'type':'scroll','at_css_px':{'x':160,'y':360},'delta_x_css_px':0,'delta_y_css_px':200}
    ok('scroll at observed region',lambda:check_action(scroll,v,p))
    bad=copy.deepcopy(scroll);bad['at_css_px']={'x':300,'y':120}
    rejects('scroll cannot target peripheral-only region',lambda:check_action(bad,v,p))
    wait={**base,'type':'wait','duration_ms':2000}
    rejects('cumulative wait budget',lambda:check_action(wait,v,p,wait_used_ms=7000))
    rejects('replayed action id',lambda:check_action(a,v,p,used_action_ids={a['action_id']}))
    bad=copy.deepcopy(v);bad['observed_regions'][1]['ref']=bad['observed_regions'][0]['ref']
    rejects('duplicate view refs',lambda:check_view(bad,p))
    bad=copy.deepcopy(v);bad['observed_regions'][1]['reading_availability']='unavailable'
    rejects('text exposed from unreadable region',lambda:check_view(bad,p))
    bad=copy.deepcopy(v);bad['observed_regions'][1]['observed_text_chunks']=['This exposes many more than three words']
    rejects('reading limit',lambda:check_view(bad,p))
    bad=copy.deepcopy(v);bad['budgets'].update(looks_remaining=20,read_words_remaining=0)
    rejects('initial constrained view cannot contain words',lambda:check_view(bad,p))
    bad=copy.deepcopy(v);bad['budgets']['read_words_remaining']=6
    rejects('new words and remaining allowance exceed a single look',lambda:check_view(bad,p))
    cumulative=example('view-next')
    cumulative['observed_regions'][1]['observed_text_chunks']=['Use this visible control']
    cumulative['budgets'].update(actions_remaining=38,looks_remaining=18,read_words_remaining=6)
    ok('two paid looks can expose a cumulative chunk',lambda:check_view(cumulative,p))
    fixed_prefix=copy.deepcopy(p)
    fixed_prefix['enforced_sensor']['reading']['repeated_looks_may_reveal_more']=False
    rejects('fixed-prefix reader cannot accumulate a longer region',lambda:check_view(cumulative,fixed_prefix))
    next_v, result=example('view-next'),example('action-result')
    ok('valid public transition',lambda:check_transition(a,result,v,next_v,p))
    bad=copy.deepcopy(next_v);bad['budgets']['actions_remaining']=40
    rejects('transition budget increase',lambda:check_transition(a,result,v,bad,p))
    bad=copy.deepcopy(result);bad['action_id']='action-xxxxxxxx'
    rejects('action result correlation',lambda:check_transition(a,bad,v,next_v,p))
    bad=copy.deepcopy(next_v);bad['observed_regions'][1]['ref']=v['observed_regions'][1]['ref']
    rejects('references rotate across views',lambda:check_transition(a,result,v,bad,p))
    bad=copy.deepcopy(result);bad['evidence_refs']=['ref-xxxxxxxx']
    rejects('result cannot cite unobserved target',lambda:check_transition(a,bad,v,next_v,p))
    bad=copy.deepcopy(result);bad['oracle_success']=True
    rejects('oracle outcome absent from public result',lambda:validate('action-result',bad))
    bad=copy.deepcopy(result);bad['feedback_code']='stale_view'
    rejects('result status and feedback must agree',lambda:validate('action-result',bad))
    bad=copy.deepcopy(next_v);bad['observed_regions'][1]['observed_text_chunks']=None;bad['observed_regions'][1]['reading_availability']='unavailable';bad['budgets']['read_words_remaining']=6
    rejects('ordinary refresh cannot replenish reading',lambda:check_transition(a,result,v,bad,p))
    private_projection={next_v['observed_regions'][0]['ref']:[{'source_key':'text-a','content_revision':'rev-a','text':'Name'}],next_v['observed_regions'][1]['ref']:[{'source_key':'text-b','content_revision':'rev-b','text':'Use this'}]}
    prior_acquired={('text-a','rev-a','Name'),('text-b','rev-b','Use this')}
    ok('passive refresh retains only acquired text',lambda:check_text_acquisition(a,result,next_v,prior_acquired,private_projection))
    new_view=copy.deepcopy(next_v);new_view['observed_regions'][1]['observed_text_chunks']=['98 open slots']
    new_projection=copy.deepcopy(private_projection);new_projection[next_v['observed_regions'][1]['ref']]=[{'source_key':'text-c','content_revision':'rev-c','text':'98 open slots'}]
    rejects('passive refresh cannot acquire new text',lambda:check_text_acquisition(a,result,new_view,prior_acquired,new_projection))
    ok('charged look permits new acquisition receipts',lambda:check_text_acquisition(look,result,new_view,prior_acquired,new_projection))
    rejects('projection text must match private receipt',lambda:check_text_acquisition(a,result,new_view,prior_acquired,private_projection))
    # This second look retains the first three words and charges two newly seen
    # words. The overcharge control still fits the public two-look envelope.
    ok('second paid look preserves earlier words',lambda:check_transition(look,result,v,cumulative,p))
    first_ref, second_ref = [r['ref'] for r in cumulative['observed_regions']]
    name = (0,0,0,'Name')
    words = [(0,1,i,w) for i,w in enumerate('Use this visible control'.split())]
    projection = {first_ref:[name], second_ref:words}
    def audit(action=look, prior=frozenset((name, *words[:2])), charged=None, projected=None, view=cumulative):
        check_word_acquisition(action, result, view, p, prior_acquired=prior,
                               charged_by_ref={second_ref:words[2:]} if charged is None else charged,
                               projected_by_ref=projection if projected is None else projected)
    ok('receipt ledger charges only the newly acquired words',audit)
    rejects('four new words cannot be charged to a three-word region', lambda:audit(
        prior={name}, charged={second_ref:words}))
    rejects('retained positions cannot be charged twice',lambda:audit(charged={second_ref:words[1:]}))
    rejects('same word at a different source position needs a charge',lambda:audit(
        projected={**projection,first_ref:[(0,1,99,'Name')]}))
    rejects('passive transition cannot admit an acquisition charge',lambda:audit(action=a))
    rejects('word charges must account for remaining look allowance',lambda:audit(view=dict(
        cumulative,budgets=dict(cumulative['budgets'],read_words_remaining=7))))
    stop=example('action-stop')
    ok('bounded stop report',lambda:check_action(stop,v,p))
    bad=copy.deepcopy(stop);bad['evidence']=[{'view_id':'view-xxxxxxxx','ref':'ref-xxxxxxxx'}]
    rejects('fabricated report evidence',lambda:check_action(bad,v,p))
    old_reference=('view-zzzzzzzz','ref-zzzzzzzz')
    remembered=copy.deepcopy(stop);remembered['evidence']=[{'view_id':old_reference[0],'ref':old_reference[1]}]
    rejects('evicted evidence cannot be cited from trace',lambda:check_action(remembered,v,p,known_evidence={old_reference}))
    ok('retained evidence validated against receipt',lambda:check_action(remembered,v,p,known_evidence={old_reference},retained_evidence={old_reference}))
    rejects('memory cannot invent past receipt',lambda:check_action(remembered,v,p,retained_evidence={old_reference}))
    print(f'\n{count} checks passed. Contract validation only; no browser, persona trial or human study ran.')
    return count


def assert_unknowns(capture: dict) -> None:
    style=capture['nodes'][0]['text_runs'][0]['style']
    assert style['x_height_css_px'] is None
    assert style['effective_contrast_ratio'] is None
    assert style['background_rgba'] is None
    validate('capture',capture)

if __name__=='__main__':
    self_test()
