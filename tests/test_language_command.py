import unittest
from pathlib import Path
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
        self.assertIn("English", result["output"])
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



    def test_music_command_response_is_english_after_lang_set(self):
        system = FakeOS()
        system.connected = True
        system.execute("lang_set eng")
        result = system.execute("music kino")
        self.assertIn("Opening collection: Kino", result["output"])
        self.assertIn("Kino", result["output"])
        self.assertEqual(result["action"], "open_url")

    def test_frontend_handles_manual_language_switch_and_persists_it(self):
        app_js = (Path(__file__).resolve().parents[1] / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('data.action === "language"', app_js)
        self.assertIn('saveLanguagePreference(data.language)', app_js)
        self.assertIn('localStorage.setItem(LANGUAGE_KEY, normalized)', app_js)
        self.assertIn('openInViewer(currentViewerUrl, { remember: false })', app_js)


if __name__ == "__main__":
    unittest.main()
