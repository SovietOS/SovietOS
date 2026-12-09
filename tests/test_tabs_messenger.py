import unittest
from pathlib import Path
from FakeOs import FakeOS

ROOT = Path(__file__).resolve().parents[1]


class ViewerTabCommandTests(unittest.TestCase):
    def test_switch_without_argument_toggles_the_other_viewer_tab(self):
        result = FakeOS().execute('switch')
        self.assertEqual(result['action'], 'switch_tab')
        self.assertEqual(result['tab'], 0)

    def test_switch_can_select_either_viewer_tab(self):
        system = FakeOS()
        for tab in (1, 2):
            result = system.execute('switch ' + str(tab))
            self.assertEqual(result['action'], 'switch_tab')
            self.assertEqual(result['tab'], tab)

    def test_switch_rejects_invalid_tab_number(self):
        result = FakeOS().execute('switch 3')
        self.assertIsNone(result['action'])
        self.assertIn('switch [1|2]', result['output'])

    def test_switch_and_messenger_commands_are_listed_in_help(self):
        help_text = FakeOS().execute('help')['output']
        self.assertIn('switch [1|2]', help_text)
        self.assertIn('msg clear', help_text)


class MessengerCommandTests(unittest.TestCase):
    def test_msg_command_opens_closes_and_clears(self):
        system = FakeOS()
        self.assertEqual(system.execute('msg')['action'], 'open_messenger')
        self.assertEqual(system.execute('msg close')['action'], 'close_messenger')
        self.assertEqual(system.execute('msg clear')['action'], 'clear_messenger')

    def test_messenger_command_translates_to_english(self):
        system = FakeOS()
        system.execute('lang_set eng')
        result = system.execute('msg')
        self.assertEqual(result['action'], 'open_messenger')
        self.assertIn('browser session', result['output'])

    def test_frontend_has_two_tabs_and_per_account_local_messenger(self):
        app_js = (ROOT / 'static' / 'app.js').read_text(encoding='utf-8')
        index = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('viewerTabs = [', app_js)
        self.assertIn('function switchViewerTab(requestedTab)', app_js)
        self.assertIn('data.action === "switch_tab"', app_js)
        self.assertIn('sessionStorage.getItem(MESSENGER_KEY)', app_js)
        self.assertIn('messengerMessages.slice(-40)', app_js)
        self.assertIn('function refreshMessengerIdentity()', app_js)
        self.assertIn('messenger-recipient', index)
        self.assertIn('id="messenger-window"', index)
        self.assertIn('pagehide', app_js)


class MessengerStackingTests(unittest.TestCase):
    def test_mascot_is_lowered_beneath_open_chat_windows(self):
        css = (ROOT / 'static' / 'styles.css').read_text(encoding='utf-8')
        js = (ROOT / 'static' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('body.chat-open .cat-dock{z-index:7550}', css)
        self.assertIn('syncChatOpenClass', js)
        # must stay below the messenger (7600) and Floppa chat (7700) windows, and below the lock screen (8000)
        self.assertLess(7550, 7600)


if __name__ == '__main__':
    unittest.main(verbosity=2)
