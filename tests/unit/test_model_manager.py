import unittest

from base import ROOT  # noqa: F401  (sets the import path)

from unibot.model_manager import HEAVY_JOB, ManagedModel


class ModelManagerTest(unittest.TestCase):
    def test_loads_on_use_and_unloads_when_idle(self):
        now, loads = [0.0], []
        model = ManagedModel(lambda: loads.append(1) or "model", idle_seconds=60, clock=lambda: now[0])
        self.assertFalse(model.loaded)
        self.assertEqual(model.run(str.upper), "MODEL")
        model.run(str.upper)
        self.assertEqual(len(loads), 1)
        now[0] = 30
        self.assertFalse(model.unload_if_idle())
        now[0] = 90
        self.assertTrue(model.unload_if_idle())
        self.assertFalse(model.loaded)
        model.run(str.upper)
        self.assertEqual(len(loads), 2)

    def test_never_unloads_during_a_job(self):
        model = ManagedModel(lambda: "model", idle_seconds=0)
        self.assertFalse(model.run(lambda _: model.unload_if_idle()))
        self.assertFalse(HEAVY_JOB.locked())


if __name__ == "__main__":
    unittest.main()
