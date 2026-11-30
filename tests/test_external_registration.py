from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from percept.suite import main
from percept.suite_adapters import load_registration
from percept.suite_matrix import input_hashes
from percept.suite_report import write_report
from percept.suite_tasks import plan_cases


class ExternalRegistrationTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.external = self.root / "app with spaces"
        self.external.mkdir()
        (self.external / "label.py").write_text('TITLE = "Outside app"\n', encoding="utf-8")
        (self.external / "launch.py").write_text(
            "import json, sys\nfrom label import TITLE\nfrom percept.core import ROOT\n"
            "print(json.dumps([TITLE, *sys.argv[1:]]))\n", encoding="utf-8")
        self.path = self.external / "registration.py"
        self.path.write_text(
            "from dataclasses import replace\nfrom percept.suite_adapters import get_adapter\n"
            "from .label import TITLE\n"
            "ADAPTER = replace(get_adapter(), id='outside', title=TITLE, launcher='launch.py', "
            "fixture_files=(), policy_files=('label.py',), evaluator_files=('percept/step_evidence.py',))\n",
            encoding="utf-8")

    def test_cli_loads_catalog_and_preview_from_explicit_path(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(0, main(["list", "--adapter", str(self.path)]))
            self.assertEqual(0, main(["preview", "--adapter", str(self.path), "--scenario", "csv-guidance",
                                      "--profile", "reference", "--rendering", "default", "--strategy", "coverage"]))
        self.assertIn("csv-guidance", output.getvalue())
        self.assertIn("1 matched pair, 2 fresh fixtures", output.getvalue())
        self.assertFalse((self.external / "__pycache__").exists())

    def test_fixture_process_can_import_local_siblings_and_percept(self):
        adapter = load_registration(self.path)
        spec = plan_cases(["broken-fixture"], catalog=adapter.scenarios)[0]
        command = adapter.command(self.external, self.root / "run", spec, spec.candidate,
                                  omit_placement=True, fixture_python=sys.executable,
                                  browser=None, revision=adapter.pin, max_looks=None, playwright=None)
        arguments = json.loads(subprocess.check_output(command, text=True))
        self.assertEqual("Outside app", arguments[0])
        self.assertEqual(str(self.external), arguments[arguments.index("--source") + 1])
        self.assertEqual(adapter.pin, arguments[arguments.index("--revision") + 1])
        self.assertIn("--broken-fixture", arguments)
        self.assertFalse((self.external / "__pycache__").exists())

    def test_role_inputs_travel_with_registration_and_detect_changed_or_missing_files(self):
        adapter = load_registration(self.path)
        inputs = input_hashes(adapter)
        self.assertTrue({"adapter/registration.py", "adapter/launch.py", "adapter/label.py",
                         "percept/step_evidence.py", "percept/external_launcher.py"}.issubset(inputs))
        moved = self.root / "moved"
        shutil.copytree(self.external, moved)
        other = load_registration(moved / self.path.name)
        self.assertEqual(inputs, input_hashes(other))
        (moved / "label.py").write_text('TITLE = "Changed app"\n', encoding="utf-8")
        self.assertNotEqual(inputs["adapter/label.py"], input_hashes(other)["adapter/label.py"])
        for name in ("missing.py", "../outside.py"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                input_hashes(replace(other, policy_files=(name,)))

    def test_saved_evidence_cannot_select_executable_registration(self):
        matrix = self.root / "matrix.json"
        matrix.write_text(json.dumps(dict(kind="percept-suite", version=2, application="outside",
                                          application_revision="a" * 40, adapter=str(self.path))), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Supply its trusted registration"):
            write_report(matrix, self.root / "replay")
        other = replace(load_registration(self.path), id="another")
        with self.assertRaisesRegex(ValueError, "registration disagrees"):
            write_report(matrix, self.root / "replay", adapter=other)
