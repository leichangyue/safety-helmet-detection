import unittest

from monitoring.runtime import contains_violation


class ViolationRuleTest(unittest.TestCase):
    def test_helmet_on_another_person_does_not_suppress_violation(self):
        self.assertTrue(contains_violation(
            [(0, 0, 50, 100), (8, 5, 24, 30), (55, 0, 95, 100), (65, 5, 85, 30)],
            ["person", "head", "person", "safety_helmet"],
        ))

    def test_unrelated_head_does_not_trigger(self):
        self.assertFalse(contains_violation(
            [(0, 0, 35, 100), (45, 5, 65, 30)], ["person", "head"],
        ))

    def test_helmeted_person_does_not_trigger(self):
        self.assertFalse(contains_violation(
            [(0, 0, 50, 100), (8, 5, 24, 30)], ["person", "safety_helmet"],
        ))
