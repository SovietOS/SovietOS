import unittest
from FakeOs import FakeOS


class LanguageCommandTests(unittest.TestCase):
    def test_russian_is_the_first_run_default(self):
        system = FakeOS()
        self.assertEqual(system.language, "rus")
        self.assertEqual(system.get_telemetry()["language"], "rus")

    def test_lang_set_switches_both_directions(self):
        system = FakeOS()
        result = system.execute("lang_set eng")
        self.assertEqual(system.language, "eng")
        self.assertEqual(result["action"], "language")
        self.assertEqual(result["language"], "eng")
        result = system.execute("lang_set rus")
        self.assertEqual(system.language, "rus")
        self.assertEqual(result["language"], "rus")

    def test_lang_set_invalid_value_does_not_change_language(self):
        system = FakeOS()
        result = system.execute("lang_set french")
        self.assertEqual(system.language, "rus")
        self.assertIn("lang_set eng", result["output"])

    def test_help_lists_language_command(self):
        system = FakeOS()
        self.assertIn("lang_set eng", system.execute("help")["output"])
        system.execute("lang_set eng")
        self.assertIn("lang_set rus", system.execute("help")["output"])


if __name__ == "__main__":
    unittest.main()
