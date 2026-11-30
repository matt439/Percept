import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from percept.core import ROOT
from percept.decklab import SUITE
from percept.suite_report import replay_step_anchor, write_report


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.links = []
        self.tags = []
        self.words = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag == 'a' and 'href' in attrs:
            self.links.append(attrs['href'])

    def handle_data(self, data):
        self.words.append(data.strip())


class SuiteReportTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.matrix = self.root / 'matrix.json'
        self.output = self.root / 'export'
        examples = ROOT / 'contracts' / 'examples'

        def evidence(trace, evaluation, summary):
            return evaluation['evidence']

        task = SimpleNamespace(id='example', title='Entry form', evidence=evidence, baseline='native',
                               question='Where should the entry control go?', priority='Preserve successful entry',
                               target_label='Use this', profiles=('full',), renderings=('default',),
                               strategies=('coverage',), diagnostic_scope=None,
                               layouts={'native': 'Original placement', 'near-entry': 'Beside the field'})
        self.task = task
        def adapter(app):
            if app not in ('decklab', 'second-app'):
                raise ValueError('Unknown suite application')
            scenarios = {name: SimpleNamespace(title='Entry placement', task=task, candidate='near-entry',
                                                control=control)
                         for name, control in [('entry-placement', None), ('broken-fixture', 'broken')]}
            return SimpleNamespace(title='DeckLab' if app == 'decklab' else 'Second app', tasks={task.id: task},
                                   evidence_dir=SUITE if app == 'decklab' else 'second-evidence', scenarios=scenarios)
        registry = patch('percept.suite_report.get_adapter', side_effect=adapter)
        registry.start()
        self.addCleanup(registry.stop)

        def example(name):
            return json.loads((examples / f'{name}.illustrative.json').read_bytes())

        self.step = dict(view=example('view'), action=example('action'), receipt=example('action-result'))
        self.trace = dict(trace=[self.step], private_capture='private capture marker')
        self.base = self.episode('native')
        self.candidate = self.episode('near-entry')
        self.pair = dict(task='example', task_title='Entry form', scenario='entry-placement', title='Entry placement',
                         candidate='near-entry', profile='full', scan_strategy='coverage', rendering='default',
                         control=None, control_expectation_met=None, comparable=True, outcome='unchanged',
                         observed_look_delta=0, reasons=[],
                         target_label='Use this', question='Where should the entry control go?',
                         priority='Preserve successful entry', baseline_label='Original placement',
                         candidate_label='Beside the field', baseline=self.base, candidate_run=self.candidate)

    def episode(self, layout):
        result = dict(directory='episodes/' + layout, layout=layout, fixture_qualified=True,
                      policy_valid=True, verified_success=True,
                      treatment_reached=True, first_read_step=1, first_read_looks=0,
                      milestones=[dict(label='Entry accepted', verified=True, steps=[1])])
        self.save_trace(result)
        return result

    def save_trace(self, episode):
        target = self.root / episode['directory'] / SUITE / 'policy-trace.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        keys = ('milestones', 'treatment_reached', 'first_read_looks', 'first_read_step')
        if 'routes' in episode:
            keys += ('routes',)
        evaluation = dict(verified_success=episode['verified_success'], evidence={key: episode[key] for key in keys})
        trace = dict(self.trace, evaluation=evaluation)
        content = json.dumps(trace).encode('utf-8')
        target.write_bytes(content)
        summary = dict(task='example', layout=episode['layout'], rendering=dict(name='default'),
                       policy=dict(evaluation=evaluation, profile='full', scan_strategy='coverage'))
        (target.parent / 'summary.json').write_text(json.dumps(summary), encoding='utf-8')
        episode['trace_sha256'] = hashlib.sha256(content).hexdigest()

    def export(self, *, qualified=True, matrix_fields=None, on_episode=None):
        matrix = dict(kind='percept-decklab-suite', version=1, pairs=[self.pair],
                      qualified_suite=qualified, unchanged_inputs=True,
                      private_proof='private proof marker')
        matrix.update(matrix_fields or {})
        self.matrix.write_text(json.dumps(matrix), encoding='utf-8')
        return write_report(self.matrix, self.output, on_episode=on_episode)

    def test_portable_report_links_to_both_cited_steps_and_exports_only_projections(self):
        self.step['private_selector'] = 'private selector marker'
        self.step['view']['observed_regions'][0]['observed_text_chunks'] = ['<captured-tag>Projected words</captured-tag>']
        self.save_trace(self.candidate)
        page = self.export().rename(self.root / 'relocated.html').read_text(encoding='utf-8')
        doc = Document(page)
        self.assertIn('Projected words', page)
        self.assertNotIn('captured-tag', doc.tags)
        for private in ('private capture marker', 'private selector marker', 'private proof marker', str(self.root)):
            self.assertNotIn(private, page)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        self.assertIn('#pair-1-baseline-1', doc.links)
        self.assertIn('#pair-1-candidate-1', doc.links)
        self.assertTrue(all(href.startswith('#') and href[1:] in doc.ids for href in doc.links))

    def test_replay_attributes_two_simultaneous_readings_and_one_activation(self):
        self.candidate['routes'] = {
            'native': dict(first_read_step=1, first_read_looks=0, activation_step=1),
            'secondary': dict(first_read_step=1, first_read_looks=0, activation_step=None),
        }
        self.save_trace(self.candidate)
        self.candidate['routes']['secondary']['activation_step'] = 1
        with self.assertRaisesRegex(ValueError, 'recovery routes disagree'):
            self.export()
        self.candidate['routes']['secondary']['activation_step'] = None
        page = self.export().read_text(encoding='utf-8')
        for label in ('Native control', 'Second control'):
            self.assertIn(f'{label}</strong> · First read at <a href="#pair-1-candidate-1">', page)
        self.assertEqual(page.count('Activated at <a href="#pair-1-candidate-1">'), 1)

    def test_csv_measurements_in_a_matrix_require_matching_saved_fixture_evidence(self):
        self.candidate["csv_template_geometry"] = {"mode": "beside", "actual": {}}
        with self.assertRaisesRegex(ValueError, "CSV template geometry disagrees"):
            self.export()

    def test_second_application_uses_its_own_evidence_and_the_same_deep_links(self):
        for run in (self.base, self.candidate):
            directory = self.root / run['directory']
            (directory / SUITE).rename(directory / 'second-evidence')
            (directory / 'run.json').write_text(json.dumps(dict(source=dict(pinned_archive_commit='b' * 40))))
        matrix_fields = dict(kind='percept-suite', version=2, application='second-app', application_revision='b' * 40)
        with self.assertRaisesRegex(ValueError, 'revision disagrees'):
            self.export(matrix_fields={**matrix_fields, 'application_revision': 'a' * 40})
        visited = []
        page = self.export(matrix_fields=matrix_fields, on_episode=lambda *args: visited.append(args)).read_text('utf-8')
        doc = Document(page)
        self.assertIn('Second app layout comparisons', page)
        self.assertNotIn('DeckLab', page)
        self.assertIn('b' * 12, doc.words)
        self.assertEqual(visited, [(1, 'baseline', [self.step]), (1, 'candidate', [self.step])])
        self.assertIn(replay_step_anchor(1, 'candidate', 1), doc.ids)
        for values in ((True, 'candidate', 1), (1, '../steps', 1), (1, 'baseline', 0)):
            with self.assertRaises(ValueError):
                replay_step_anchor(*values)

    def test_private_or_invalid_revision_and_unauthored_metadata_fail_export(self):
        fields = dict(kind='percept-suite', version=2, application='second-app', application_revision='private/path')
        with self.assertRaisesRegex(ValueError, 'pinned application revision'):
            self.export(matrix_fields=fields)
        self.pair['priority'] = 'private fixture details'
        with self.assertRaisesRegex(ValueError, 'authored definition'):
            self.export()

    def test_qualified_miss_preserves_verdict_and_censored_look_difference(self):
        self.candidate.update(verified_success=False, first_read_step=None, first_read_looks=None,
                              milestones=[dict(label='Entry accepted', verified=False, steps=[])])
        self.save_trace(self.candidate)
        self.pair.update(outcome='lost', observed_look_delta=None)
        words = ' '.join(Document(self.export().read_text(encoding='utf-8')).words)
        self.assertIn('Only Original placement completed the task.', words)
        self.assertIn('qualified · Independent policy verdict Missed', words)
        self.assertIn('Paired first-reading difference unavailable.', words)
        self.assertIn('No verified reading.', words)

    def test_diagnostic_verdict_is_scoped_to_its_authored_start(self):
        scope = 'The fixture began inside the open form.'
        self.pair['diagnostic_scope'] = scope
        with self.assertRaisesRegex(ValueError, 'authored definition'):
            self.export()
        self.task.diagnostic_scope = scope
        words = ' '.join(Document(self.export().read_text(encoding='utf-8')).words)
        self.assertIn(scope, words)
        self.assertNotIn('no reason to change placement', words)

    def test_deliberately_broken_fixture_cannot_receive_layout_advice(self):
        self.candidate.update(fixture_qualified=False, treatment_reached=None, policy_valid=False, verified_success=None,
                              first_read_step=None, first_read_looks=None, milestones=[], trace_sha256=None)
        self.pair.update(comparable=False, scenario='broken-fixture', control='broken', control_expectation_met=True,
                         outcome='inconclusive', observed_look_delta=None,
                         reasons=['Candidate treatment did not qualify: private fixture detail'])
        words = ' '.join(Document(self.export().read_text(encoding='utf-8')).words)
        self.assertIn('Expected fixture rejection verified', words)
        self.assertIn('unqualified · Independent policy verdict Unavailable', words)
        self.assertIn('Inconclusive.', words)
        self.assertIn('Projected steps unavailable.', words)
        self.assertNotIn('private fixture detail', words)

    def test_qualified_fixture_with_unavailable_policy_evidence(self):
        self.candidate.update(policy_valid=False, treatment_reached=None, verified_success=None, trace_sha256=None,
                              milestones=[], first_read_step=None, first_read_looks=None)
        self.pair.update(comparable=False, outcome='inconclusive', observed_look_delta=None,
                         reasons=['The candidate policy trace is unavailable.'])
        with self.assertRaisesRegex(ValueError, 'suite verdict'):
            self.export(qualified=True)
        words = ' '.join(Document(self.export(qualified=False).read_text(encoding='utf-8')).words)
        self.assertIn('Fixture qualified · Independent policy verdict Unavailable', words)
        self.assertIn('Projected steps unavailable.', words)
        self.assertIn('Suite checks incomplete', words)

    def test_recheck_fixture_measurements_even_when_policy_trace_is_missing(self):
        self.candidate.update(policy_valid=False, treatment_reached=None, verified_success=None, trace_sha256=None,
                              milestones=[], first_read_step=None, first_read_looks=None)
        self.pair.update(comparable=False, outcome='inconclusive', observed_look_delta=None,
                         reasons=['The candidate policy trace is unavailable.'])
        self.task.fixture_evidence = lambda summary, directory: summary['layout'] == 'native'
        with self.assertRaisesRegex(ValueError, 'fixture evidence'):
            self.export(qualified=False)

    def test_unmet_authoring_control_cannot_pass_suite(self):
        self.pair.update(control='broken', control_expectation_met=False)
        with self.assertRaisesRegex(ValueError, 'suite verdict'):
            self.export(qualified=True)
        self.assertFalse((self.output / 'index.html').exists())

    def test_pair_ending_before_placement_leaves_the_decision_open(self):
        for run in (self.candidate, self.base):
            run.update(treatment_reached=False, verified_success=False, first_read_step=None, first_read_looks=None,
                       milestones=[])
            self.save_trace(run)
        self.pair.update(observed_look_delta=None)
        words = ' '.join(Document(self.export().read_text(encoding='utf-8')).words)
        self.assertIn('Placement remains undecided.', words)
        self.assertIn('Neither layout completed the task.', words)

    def test_unsupported_success_claim_and_fabricated_look_delta_fail_export(self):
        self.pair.update(outcome='gained')
        with self.assertRaisesRegex(ValueError, 'outcome'):
            self.export()
        self.pair.update(outcome='unchanged', observed_look_delta=1)
        with self.assertRaisesRegex(ValueError, 'difference'):
            self.export()

    def test_matching_matrix_outcome_and_verdict_cannot_override_saved_evaluation(self):
        self.candidate['verified_success'] = False
        self.pair['outcome'] = 'lost'
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())

    def test_matching_matrix_look_count_and_delta_cannot_invent_a_paid_look(self):
        self.candidate['first_read_looks'] = 1
        self.pair['observed_look_delta'] = 1
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())

    def test_treatment_opportunity_must_agree_with_recorded_evidence(self):
        self.candidate['treatment_reached'] = False
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())

    def test_trace_path_must_stay_inside_the_suite_directory(self):
        self.candidate['directory'] = '../another-suite'
        with self.assertRaisesRegex(ValueError, 'inside'):
            self.export()

    def test_relabeling_or_swapping_layouts_cannot_reverse_advice(self):
        self.pair.update(baseline=self.candidate, candidate_run=self.base)
        with self.assertRaisesRegex(ValueError, 'layout'):
            self.export()
        self.pair.update(baseline=self.base, candidate_run=self.candidate,
                         candidate_label=self.pair['baseline_label'])
        with self.assertRaisesRegex(ValueError, 'layout'):
            self.export()

    def test_altered_trace_fails_export(self):
        trace = self.root / self.base['directory'] / SUITE / 'policy-trace.json'
        trace.write_bytes(trace.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())

    def test_replay_rejects_private_fields_inside_a_projection(self):
        self.step['view']['selector'] = 'private selector marker'
        self.save_trace(self.candidate)
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())

    def test_cited_step_must_exist(self):
        self.candidate['milestones'][0]['steps'] = [2]
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.output / 'index.html').exists())


if __name__ == '__main__':
    unittest.main()
