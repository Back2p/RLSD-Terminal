from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


SOURCE = Path(__file__).with_name("task94_eval.py")
SPEC = importlib.util.spec_from_file_location("task94_eval_under_test", SOURCE)
assert SPEC is not None and SPEC.loader is not None
task94 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = task94
SPEC.loader.exec_module(task94)


HOST_GPUS = [
    {"index": str(i), "uuid": uuid}
    for i, uuid in enumerate(sorted(task94.EXPECTED_GPU_UUIDS))
]


class Task94PreclaimTests(unittest.TestCase):
    def test_unset_visibility_means_all_frozen_host_gpus(self):
        self.assertEqual(set(task94.parse_visible_devices(None, HOST_GPUS, key="CUDA_VISIBLE_DEVICES")),
                         task94.EXPECTED_GPU_UUIDS)

    def test_all_keyword_resolves_frozen_host_gpus(self):
        self.assertEqual(set(task94.parse_visible_devices("all", HOST_GPUS, key="NVIDIA_VISIBLE_DEVICES")),
                         task94.EXPECTED_GPU_UUIDS)

    def test_indices_and_uuids_resolve_to_same_devices(self):
        self.assertEqual(task94.parse_visible_devices("0,1", HOST_GPUS, key="CUDA_VISIBLE_DEVICES"),
                         [HOST_GPUS[0]["uuid"], HOST_GPUS[1]["uuid"]])
        self.assertEqual(task94.parse_visible_devices(HOST_GPUS[0]["uuid"], HOST_GPUS,
                                                       key="CUDA_VISIBLE_DEVICES"),
                         [HOST_GPUS[0]["uuid"]])

    def test_empty_and_hidden_visibility_are_rejected(self):
        for value in ("", "  ", "-1", "none", "void", "nodevfiles"):
            with self.subTest(value=value), self.assertRaises(task94.GateError):
                task94.parse_visible_devices(value, HOST_GPUS, key="CUDA_VISIBLE_DEVICES")

    def test_unknown_duplicate_and_alias_duplicate_visibility_are_rejected(self):
        bad_values = ("GPU-not-present", "0,0", f"0,{HOST_GPUS[0]['uuid']}", "0,")
        for value in bad_values:
            with self.subTest(value=value), self.assertRaises(task94.GateError):
                task94.parse_visible_devices(value, HOST_GPUS, key="CUDA_VISIBLE_DEVICES")

    def test_effective_visibility_requires_four_devices(self):
        with mock.patch.dict(os.environ, {
            "CUDA_VISIBLE_DEVICES": "0,1,2",
            "NVIDIA_VISIBLE_DEVICES": "all",
        }, clear=True):
            with self.assertRaisesRegex(task94.GateError, "requires at least 4"):
                task94.validate_gpu_visibility_environment(HOST_GPUS)

    def test_stable_host_identity_ignores_utilization_but_not_identity_or_memory(self):
        baseline = {"gpus": [
            {"index": i, "uuid": g["uuid"], "memory_used_mib": 0, "utilization_percent": 0}
            for i, g in enumerate(HOST_GPUS)
        ], "compute_pids": []}
        noisy = {"gpus": [dict(g, utilization_percent=2) for g in baseline["gpus"]], "compute_pids": []}
        self.assertEqual(task94._stable_gpu_identity_use(baseline), task94._stable_gpu_identity_use(noisy))
        changed_uuid = {"gpus": [dict(g) for g in noisy["gpus"]], "compute_pids": []}
        changed_uuid["gpus"][0]["uuid"] = "GPU-not-frozen"
        self.assertNotEqual(task94._stable_gpu_identity_use(baseline), task94._stable_gpu_identity_use(changed_uuid))
        changed_memory = {"gpus": [dict(g) for g in noisy["gpus"]], "compute_pids": []}
        changed_memory["gpus"][0]["memory_used_mib"] = 1
        self.assertNotEqual(task94._stable_gpu_identity_use(baseline), task94._stable_gpu_identity_use(changed_memory))
        with_pid = {"gpus": baseline["gpus"], "compute_pids": [12345]}
        self.assertNotEqual(task94._stable_gpu_identity_use(baseline), task94._stable_gpu_identity_use(with_pid))

    def test_shared_ray_address_is_rejected(self):
        with mock.patch.dict(os.environ, {"RAY_ADDRESS": "auto"}, clear=True):
            with self.assertRaisesRegex(task94.GateError, "existing/shared Ray cluster"):
                task94.validate_gpu_visibility_environment(HOST_GPUS)

    def test_task93_dependency_is_exact_pinned_copy_outside_sealed_root(self):
        packaged = Path(__file__).with_name("task93_eval.py")
        self.assertTrue(packaged.is_file())
        self.assertEqual(task94.sha_file(packaged), task94.TASK93_ADAPTER_SHA256)
        self.assertEqual(task94.TASK93_ADAPTER.name, "task93_eval.py")
        self.assertEqual(task94.TASK93_ADAPTER.parent, task94.TASK94_SOURCE_ROOT)
        self.assertNotEqual(task94.TASK93_ADAPTER.parent, task94.TASK93_ROOT)

    def test_negative_control_runs_real_stdlib_only_subprocess(self):
        task94.TASK94_ENTRYPOINT = SOURCE
        old_cuda = os.environ.pop("CUDA_VISIBLE_DEVICES", None)
        try:
            result = task94._negative_cuda_control()
        finally:
            if old_cuda is not None:
                os.environ["CUDA_VISIBLE_DEVICES"] = old_cuda
        self.assertTrue(result["passed"])
        self.assertFalse(result["result"]["torch_imported"])
        self.assertFalse(result["result"]["ray_imported"])
        self.assertFalse(result["result"]["claim_exists"])

    def test_ray_shutdown_precedes_temporary_session_directory_removal(self):
        real_tempdir = tempfile.TemporaryDirectory
        observed: dict[str, object] = {}

        class TrackingTempDir:
            def __init__(self, *args, **kwargs):
                self._inner = real_tempdir(*args, **kwargs)
                self.name = self._inner.name

            def __enter__(self):
                self._inner.__enter__()
                observed["path"] = Path(self.name)
                return self.name

            def __exit__(self, *args):
                observed["removed_after_exit"] = True
                return self._inner.__exit__(*args)

        fake_ray = types.ModuleType("ray")
        fake_ray.is_initialized = lambda: False
        fake_ray.init = lambda **kwargs: observed.update({"initialized": True})
        fake_ray.cluster_resources = lambda: {"CPU": 8.0, "GPU": 8.0}
        fake_ray.shutdown = lambda: observed.update({
            "shutdown_path_existed": Path(observed["path"]).is_dir(),
            "shutdown_called": True,
        })
        fake_ray.get = lambda refs, timeout: [
            {
                "worker_index": i,
                "ray_gpu_ids": [float(i)],
                "CUDA_VISIBLE_DEVICES": str(i),
                "torch_cuda_available": True,
                "torch_cuda_device_count": 1,
                "cuda_initialized_before_after": [False, False],
            }
            for i in range(4)
        ]

        def fake_remote(**resources):
            def decorate(function):
                class Remote:
                    @staticmethod
                    def remote(index):
                        return index
                return Remote
            return decorate

        fake_ray.remote = fake_remote
        previous = sys.modules.get("ray")
        with mock.patch.object(task94, "_ray_processes", return_value=[]), \
                mock.patch.object(tempfile, "TemporaryDirectory", TrackingTempDir), \
                mock.patch.dict(sys.modules, {"ray": fake_ray}):
            result = task94.run_ray_gpu_visibility_probe(HOST_GPUS)
        if previous is None:
            sys.modules.pop("ray", None)
        else:
            sys.modules["ray"] = previous

        self.assertEqual(result["status"], "RAY_GPU_VISIBILITY_4_OF_4_PASS")
        self.assertTrue(observed["shutdown_called"])
        self.assertTrue(observed["shutdown_path_existed"])
        self.assertTrue(observed["removed_after_exit"])
        self.assertEqual(result["unique_ray_gpu_ids"], [0, 1, 2, 3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
