import unittest

from handoff.task86.build_sft_dataset import (
    action_target,
    make_action_labels,
    parse_frozen_action,
)


class ParserContractTests(unittest.TestCase):
    def test_command_uses_last_parser_match(self):
        raw = "reasoning <command>ignored</command> <command>printf ok</command>"
        parsed = parse_frozen_action(raw)
        self.assertEqual(parsed, {"type": "command", "command": "printf ok"})
        self.assertEqual(action_target(parsed, raw), "<command>printf ok</command>")

    def test_done_has_parser_priority_and_reasoning_is_not_target(self):
        raw = "<think>private reasoning</think><action>done</action>"
        parsed = parse_frozen_action(raw)
        self.assertEqual(parsed, {"type": "done", "command": None})
        self.assertEqual(action_target(parsed, raw), "<action>done</action>")
        self.assertNotIn("private reasoning", action_target(parsed, raw))

    def test_command_named_done_is_done(self):
        raw = "<command> done </command>"
        parsed = parse_frozen_action(raw)
        self.assertEqual(parsed, {"type": "done", "command": None})

    def test_invalid_output_has_no_sft_target(self):
        raw = "unstructured response"
        parsed = parse_frozen_action(raw)
        self.assertEqual(parsed["type"], "invalid")
        self.assertIsNone(action_target(parsed, raw))


class ActionMaskTests(unittest.TestCase):
    def test_only_contiguous_action_and_im_end_are_labeled(self):
        ids = [10, 11, 12, 13, 14, 15]
        labels, mask = make_action_labels(ids, [2, 3], 4)
        self.assertEqual(mask, [0, 0, 1, 1, 1, 0])
        self.assertEqual(labels, [-100, -100, 12, 13, 14, -100])

    def test_noncontiguous_action_rejected(self):
        with self.assertRaisesRegex(ValueError, "contiguous"):
            make_action_labels([1, 2, 3, 4], [1, 3], 4)

    def test_eos_must_immediately_follow_action(self):
        with self.assertRaisesRegex(ValueError, "immediately"):
            make_action_labels([1, 2, 3, 4], [1, 2], 0)

    def test_empty_action_rejected(self):
        with self.assertRaisesRegex(ValueError, "nonempty"):
            make_action_labels([1, 2], [], 1)


if __name__ == "__main__":
    unittest.main()
