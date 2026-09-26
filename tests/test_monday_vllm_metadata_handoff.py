from __future__ import annotations

import asyncio
import unittest

from scripts.turn_credit_pilot_train import _generate_with_exact_metadata


class _FakeEngine:
    def __init__(self, output):
        self.output = output
        self.requests = []

    async def generate(self, request):
        self.requests.append(request)
        return self.output


class _FakeClient:
    def __init__(self, engines):
        self.engines = engines


class MetadataHandoffTests(unittest.TestCase):
    def test_single_engine_passthrough_preserves_exact_metadata_and_routed_input(self) -> None:
        output = {
            "responses": ["echo hi</command>"],
            "stop_reasons": ["stop"],
            "generated_token_counts": [3],
            "engine_stop_details": [{"finish_reason": "stop", "stop_reason": "</command>"}],
        }
        engine = _FakeEngine(output)
        client = _FakeClient([engine])
        engine_input = {
            "prompt_token_ids": [[11, 12]],
            "trajectory_ids": ["trajectory-1"],
            "sampling_params": {"seed": 17},
        }

        actual = asyncio.run(_generate_with_exact_metadata(client, engine_input))

        self.assertIs(actual, output)
        self.assertEqual(
            engine.requests,
            [{"prompt_token_ids": [[11, 12]], "sampling_params": {"seed": 17}}],
        )

    def test_single_engine_passthrough_fails_closed_for_multiple_engines(self) -> None:
        first = _FakeEngine({})
        second = _FakeEngine({})

        with self.assertRaisesRegex(RuntimeError, "exactly one inference engine"):
            asyncio.run(
                _generate_with_exact_metadata(
                    _FakeClient([first, second]),
                    {"prompt_token_ids": [[1]], "sampling_params": {}},
                )
            )

        self.assertEqual(first.requests, [])
        self.assertEqual(second.requests, [])

    def test_single_engine_passthrough_fails_closed_when_exact_metadata_is_missing(self) -> None:
        engine = _FakeEngine({"responses": ["ok"], "stop_reasons": ["stop"]})

        with self.assertRaisesRegex(RuntimeError, "exact generated_token_counts value"):
            asyncio.run(
                _generate_with_exact_metadata(
                    _FakeClient([engine]),
                    {"prompt_token_ids": [[1]], "sampling_params": {}},
                )
            )
