from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/formal_v23"
sys.path.insert(0, str(SCRIPTS))

import task04_lr_low_recovery170_launcher as launcher  # noqa: E402
from task04_lr_low_recovery171_runtime_env import (  # noqa: E402
    BOOTSTRAP_REL,
    EXPECTED_ENV,
    PYTHONPATH_SUFFIX,
    build_runtime_environment_diff,
    build_trainer_environment,
)


class Recovery171RealPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve(strict=True))
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(strict=True)
        self.dispatch_root = self.root / "status/v5_dispatch"
        self.auth = hashlib.sha256(b"synthetic authorization identity").hexdigest()
        self.state = self.dispatch_root / self.auth[:16]
        self.output_roots = {
            "run_root": str(self.root / "runs/lr_low_recovery169_v5"),
            "endpoint_root": str(self.root / "runs/lr_low_recovery169_v5_endpoint"),
            "compatibility_root": str(self.root / "compat/lr_low_recovery169_v5_update10"),
        }
        self.resource = self.root / "status/lr_low_recovery170_v5_train_start_resource_preflight.json"
        self.run_started = self.root / "runs/lr_low_recovery169_v5/status/RUN_STARTED.json"
        self.bindings = launcher.expected_v5_dispatch_bindings(
            auth_sha256=self.auth,
            state_dir=self.state,
            host="lh4090-node031",
            dispatcher_sha256=hashlib.sha256(b"dispatcher").hexdigest(),
            wrapper_sha256=hashlib.sha256(b"wrapper").hexdigest(),
            launcher_sha256=hashlib.sha256(b"shell launcher").hexdigest(),
            scientific_launcher_python_sha256=hashlib.sha256(b"python launcher").hexdigest(),
        )

    def _write_state(self, *, mutate=None, omit: str | None = None, extra: str | None = None) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc).isoformat()
        for index, name in enumerate(launcher.DISPATCH_MARKER_NAMES):
            if name == omit:
                continue
            marker = {
                **self.bindings,
                "status": launcher.DISPATCH_MARKER_STATUSES[name],
                "utc": now,
                "remote_pid": os.getpid(),
                **{counter: 0 for counter in launcher.DISPATCH_COUNTER_FIELDS},
            }
            if mutate is not None:
                marker = mutate(name, marker)
            (self.state / name).write_text(json.dumps(marker, sort_keys=True) + "\n", encoding="utf-8")
        if extra is not None:
            (self.state / extra).write_text("unexpected\n", encoding="utf-8")

    def _reset_namespace(self) -> None:
        shutil.rmtree(self.root)
        self.root.mkdir()

    def _validate(self):
        return launcher.validate_v5_dispatch_state_and_outputs(
            dispatch_root=self.dispatch_root,
            auth_sha256=self.auth,
            expected_bindings=self.bindings,
            output_roots=self.output_roots,
            resource_preflight_path=self.resource,
            run_started_path=self.run_started,
        )

    def test_exact_real_shaped_dispatch_state_is_an_input_not_collision(self):
        self._write_state()
        result = self._validate()
        self.assertEqual(result["status"], "TASK04_RECOVERY171_REAL_PATH_PREFLIGHT_PASS")
        self.assertTrue(result["scientific_outputs_absent"])
        self.assertEqual(result["identity_children"], [self.auth[:16]])
        self.assertEqual(result["validated_markers"], list(launcher.DISPATCH_MARKER_NAMES))
        self.assertTrue(all(not Path(path).exists() for path in self.output_roots.values()))
        self.assertFalse(self.resource.exists())
        self.assertFalse(self.run_started.exists())

    def test_wrong_identity_auth_or_launcher_hash_fails_closed(self):
        mutations = (
            ("dispatch_identity_sha256", "f" * 64),
            ("authorization_sha256", "e" * 64),
            ("launcher_sha256", "d" * 64),
            ("scientific_launcher_python_sha256", "c" * 64),
        )
        for key, value in mutations:
            with self.subTest(key=key):
                self._reset_namespace()
                self._write_state(mutate=lambda _name, item, k=key, v=value: {**item, k: v})
                with self.assertRaises(RuntimeError):
                    self._validate()
                shutil.rmtree(self.dispatch_root)

    def test_missing_each_transport_marker_fails_closed(self):
        for name in launcher.DISPATCH_MARKER_NAMES:
            with self.subTest(missing=name):
                self._reset_namespace()
                self._write_state(omit=name)
                with self.assertRaisesRegex(RuntimeError, "unknown, missing"):
                    self._validate()
                shutil.rmtree(self.dispatch_root)

    def test_unknown_identity_marker_or_extra_field_fails_closed(self):
        cases = (
            ("unknown_identity", None, None),
            (None, "UNEXPECTED.json", None),
            (None, None, "extra-field"),
        )
        for unknown_child, unknown_file, extra_field in cases:
            with self.subTest(unknown_child=unknown_child, unknown_file=unknown_file, extra_field=extra_field):
                self._reset_namespace()
                self._write_state()
                if unknown_child is not None:
                    (self.dispatch_root / unknown_child).mkdir()
                if unknown_file is not None:
                    (self.state / unknown_file).write_text("{}\n", encoding="utf-8")
                if extra_field is not None:
                    marker_path = self.state / launcher.DISPATCH_MARKER_NAMES[0]
                    marker = json.loads(marker_path.read_text(encoding="utf-8"))
                    marker[extra_field] = True
                    marker_path.write_text(json.dumps(marker), encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    self._validate()
                shutil.rmtree(self.dispatch_root)

    def test_each_scientific_output_collision_fails_closed(self):
        collision_paths = [
            Path(self.output_roots["run_root"]),
            self.run_started,
            self.resource,
        ]
        for path in collision_paths:
            with self.subTest(collision=path):
                self._reset_namespace()
                self._write_state()
                if path == Path(self.output_roots["run_root"]):
                    path.mkdir(parents=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("collision\n", encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "output collision"):
                    self._validate()
                shutil.rmtree(self.dispatch_root)

    def test_nonzero_or_boolean_pre_scientific_counters_fail_closed(self):
        for counter, value in (("model_calls", 1), ("generation", False), ("evaluation", 0.0)):
            with self.subTest(counter=counter, value=value):
                self._reset_namespace()
                self._write_state(mutate=lambda _name, item, k=counter, v=value: {**item, k: v})
                with self.assertRaisesRegex(RuntimeError, "counter"):
                    self._validate()
                shutil.rmtree(self.dispatch_root)

    def test_real_launcher_switch_false_stops_before_auth_or_execution(self):
        with mock.patch.object(launcher, "V5_EXECUTION_ENABLED", False), mock.patch.object(
            launcher, "execute_enabled_v5", side_effect=AssertionError("execution path must remain unreachable")
        ), mock.patch.object(
            sys, "argv", ["task04_lr_low_recovery170_launcher.py", "--bundle-root", str(self.root), "--auth-sha256", self.auth]
        ):
            with self.assertRaisesRegex(SystemExit, "disabled before auth, resource checks, or output creation"):
                launcher.main()


class Recovery171RuntimeEnvironmentTests(unittest.TestCase):
    def test_protocol167_runtime_environment_parity_is_exact(self):
        report = build_runtime_environment_diff(ROOT, ROOT)
        self.assertEqual(report["status"], "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_PARITY_PASS", report["differences"])
        self.assertEqual(report["pythonpath_entry_count"], 9)
        self.assertTrue(report["pythonpath_order_preserved"])
        self.assertTrue(report["only_allowed_bundle_root_relocation"])
        self.assertEqual(report["normalized_reference"], report["normalized_v5"])
        self.assertEqual(report["normalized_v5"]["bootstrap_sha256"], report["normalized_reference"]["bootstrap_sha256"])
        self.assertTrue(report["normalized_v5"]["bootstrap_path"].endswith(BOOTSTRAP_REL.as_posix()))

    def test_actual_launcher_environment_builder_preserves_exact_order(self):
        base = {"KEEP_THIS": "unchanged", "PYTHONPATH": "discard-this-only-as-an-overridden-key"}
        env = build_trainer_environment(base, bundle_root=ROOT)
        expected = [str(ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime"), *(str(path) for path in PYTHONPATH_SUFFIX)]
        self.assertEqual(env["PYTHONPATH"].split(os.pathsep), expected)
        for name, value in EXPECTED_ENV.items():
            self.assertEqual(env[name], value)
        self.assertEqual(env["KEEP_THIS"], "unchanged")
        self.assertEqual(base["PYTHONPATH"], "discard-this-only-as-an-overridden-key")


if __name__ == "__main__":
    unittest.main()
