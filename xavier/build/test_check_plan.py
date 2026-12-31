import unittest
from check_plan import check_plan


class PlanSafetyTests(unittest.TestCase):
    def test_permits_non_gpu_dependencies(self):
        check_plan({"install": [{"metadata": {"name": "numpy"}}]})

    def test_blocks_torch_replacement(self):
        with self.assertRaises(ValueError):
            check_plan({"install": [{"metadata": {"name": "torch"}}]})

    def test_blocks_torchvision_replacement(self):
        with self.assertRaises(ValueError):
            check_plan({"install": [{"metadata": {"name": "torchvision"}}]})


if __name__ == "__main__":
    unittest.main()
