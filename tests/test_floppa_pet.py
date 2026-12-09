import time
import unittest
from pathlib import Path

from FakeOs import FakeOS

ROOT = Path(__file__).resolve().parents[1]


class FloppaInteractionTests(unittest.TestCase):
    def setUp(self):
        self.os = FakeOS()

    def test_pet_feed_play_dance_return_a_floppa_act(self):
        for cmd, act in (("floppa pet", "pet"), ("floppa feed fish", "feed"), ("floppa play", "play"), ("floppa dance", "dance")):
            r = self.os.execute(cmd)
            self.assertEqual(r["action"], "floppa_act", cmd)
            self.assertEqual(r["act"], act, cmd)
            self.assertTrue(r["say"])

    def test_russian_aliases_work(self):
        self.assertEqual(self.os.execute("floppa погладить")["act"], "pet")
        self.assertEqual(self.os.execute("floppa покормить рыбу")["act"], "feed")

    def test_feed_uses_the_chosen_food_and_rejects_unknown_food(self):
        r = self.os.execute("floppa feed milk")
        self.assertEqual(r["emoji"], "🥛")
        r = self.os.execute("floppa feed pizza")
        self.assertEqual(r["act"], "mood")                 # no animation, just a hint
        self.assertIn("sausage", r["output"])

    def test_full_floppa_refuses_food(self):
        for _ in range(3):
            self.os.execute("floppa feed sausage")
        r = self.os.execute("floppa feed fish")
        self.assertEqual(r["act"], "mood")
        self.assertIn("сыт", r["output"])

    def test_sleep_blocks_feeding_but_allows_petting_and_wake(self):
        self.assertTrue(self.os.execute("floppa sleep")["pet_sleeping"])
        self.assertTrue(self.os.get_telemetry()["pet_sleeping"])
        self.assertIn("floppa wake", self.os.execute("floppa feed")["output"])
        self.assertEqual(self.os.execute("floppa pet")["act"], "pet")
        self.assertFalse(self.os.execute("floppa wake")["pet_sleeping"])
        self.assertFalse(self.os.get_telemetry()["pet_sleeping"])

    def test_wake_when_already_awake_and_double_sleep(self):
        self.assertIn("не спит", self.os.execute("floppa wake")["output"])
        self.os.execute("floppa sleep")
        self.assertIn("уже спит", self.os.execute("floppa sleep")["output"])

    def test_five_quick_pets_trigger_a_dance(self):
        acts = [self.os.execute("floppa pet")["act"] for _ in range(5)]
        self.assertEqual(acts[-1], "dance")

    def test_mood_shows_three_bars(self):
        out = self.os.execute("floppa mood")["output"]
        self.assertEqual(out.count("%"), 3)
        self.assertIn("[", out)

    def test_hungry_after_time_passes(self):
        self.os.pet["fed_at"] -= 600                       # ten minutes without food
        r = self.os.execute("floppa mood")
        self.assertIn("голоден", r["output"])
        self.assertEqual(self.os.execute("floppa feed fish")["act"], "feed")

    def test_too_tired_to_play(self):
        self.os.pet["energy"], self.os.pet["energy_at"] = 5.0, time.time()
        r = self.os.execute("floppa play")
        self.assertEqual(r["act"], "mood")
        self.assertIn("floppa sleep", r["output"])

    def test_hidden_floppa_cannot_be_petted(self):
        self.os.execute("floppa off")
        r = self.os.execute("floppa pet")
        self.assertIsNone(r["action"])
        self.assertIn("floppa on", r["output"])

    def test_english_output_is_not_overwritten_by_translation_layer(self):
        self.os.execute("lang_set eng")
        r = self.os.execute("floppa feed fish")
        self.assertEqual(r["action"], "floppa_act")
        self.assertIn("eats the fish", r["output"])
        self.assertIn("[FLOPPA]", self.os.execute("floppa mood")["output"])
        self.assertIn("Fullness", self.os.execute("floppa mood")["output"])

    def test_old_floppa_toggle_still_works(self):
        r = self.os.execute("floppa toggle")
        self.assertEqual(r["action"], "girl_visibility")

    def test_help_lists_the_new_commands_in_both_languages(self):
        self.assertIn("floppa pet | feed", self.os.execute("help")["output"])
        self.os.execute("lang_set eng")
        self.assertIn("floppa pet | feed", self.os.execute("help")["output"])


class FloppaClientAssetTests(unittest.TestCase):
    def test_client_and_css_support_the_interactions(self):
        js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")
        for token in ("floppa_act", "handleFloppaAct", "setSleeping", 'case "feed"', "petClickBusy"):
            self.assertIn(token, js)
        for token in (".cat-dock.purring", ".cat-dock.eating", ".cat-dock.dancing", ".cat-dock.sleeping", "@keyframes cat-sleep"):
            self.assertIn(token, css)
        self.assertIn('iframe.viewer-frame[src="about:blank"]{pointer-events:none}', css)


if __name__ == "__main__":
    unittest.main()
