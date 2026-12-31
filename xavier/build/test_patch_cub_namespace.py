import unittest
from patch_cub_namespace import OLD, NEW, patched_bytes, validate_current


class CubPatchTests(unittest.TestCase):
    def test_changes_only_selection_condition(self):
        original = b"#pragma once\n" + OLD + b"\n#define USE_GLOBAL_CUB_WRAPPED_NAMESPACE() true\n"
        self.assertEqual(patched_bytes(original), original.replace(OLD, NEW))

    def test_accepts_already_patched_without_further_change(self):
        original = OLD + b"\n"
        expected = patched_bytes(original)
        self.assertEqual(validate_current(original, expected), expected)

    def test_rejects_other_header_changes(self):
        with self.assertRaises(ValueError):
            validate_current(OLD + b"\n", OLD + b"\nother changes")

    def test_rejects_missing_or_ambiguous_condition(self):
        for original in (b"unrecognized header", OLD + b"\n" + OLD):
            with self.assertRaises(ValueError):
                patched_bytes(original)


if __name__ == "__main__":
    unittest.main()
