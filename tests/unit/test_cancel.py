import unittest

import base
from unibot.cancel import is_cancel
from unibot.limits import Limiter


class CancelTest(unittest.TestCase):
    def test_only_a_pure_cancellation_counts(self):
        for text in ("never mind", "forget it", "actually no, forget it", "stop", "cancel that please", "ok leave it, thanks",
                     "quick question: actually no, forget it", "nevermind", "no, drop it."):
            self.assertTrue(is_cancel(text), text)
        for text in ("can I abort my thesis?", "can I abort my thesis", "how do I stop that subscription",
                     "what happens if I leave it unpaid", "cancel my exam registration", "I forgot my password", "no", ""):
            self.assertFalse(is_cancel(text), text)


class EquipmentWordsTest(base.DataTest):
    def test_equipment_is_not_respelled(self):
        from unibot import spell
        for word in "beamer blinds touchpad faucet dispenser escalator copier whiteboard projector".split():
            self.assertEqual(spell.correct(word), word)


class LimiterTest(unittest.TestCase):
    def test_window_slides(self):
        limiter = Limiter(2, 60)
        limiter.hit("a", now=0)
        limiter.hit("a", now=30)
        self.assertGreater(limiter.wait("a", now=31), 0)
        self.assertEqual(limiter.wait("b", now=31), 0)
        self.assertEqual(limiter.wait("a", now=61), 0)


if __name__ == "__main__":
    unittest.main()
