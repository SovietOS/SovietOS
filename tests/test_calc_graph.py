import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

import calc_page
import web_app
from FakeOs import FakeOS, CALC_URL


class CalcCommandTests(unittest.TestCase):
    def test_calc_without_args_opens_gui_even_offline(self):
        r = FakeOS().execute("calc")
        self.assertEqual(r["action"], "open_url")
        self.assertEqual(r["url"], CALC_URL)

    def test_calc_with_expression_stays_inline(self):
        r = FakeOS().execute("calc 2+2*(3-1)")
        self.assertEqual(r["output"], "6")
        self.assertIsNone(r["action"])

    def test_graph_opens_graph_mode_with_functions(self):
        r = FakeOS().execute("graph sin(x); x^2/4")
        self.assertEqual(r["action"], "open_url")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(r["url"]).query)
        self.assertEqual(q["mode"], ["graph"])
        self.assertEqual(q["f"], ["sin(x); x^2/4"])

    def test_graph_without_args_and_aliases(self):
        for cmd in ("graph", "plot", "gfx"):
            self.assertEqual(FakeOS().execute(cmd)["url"], CALC_URL + "?mode=graph")

    def test_help_lists_commands(self):
        out = FakeOS().execute("help")["output"]
        self.assertIn("graph", out)
        self.assertIn("calc", out)


class CalcPageTests(unittest.TestCase):
    def test_page_has_both_modes_and_escapes_config(self):
        h = calc_page.render_calculator("graph", ["</script><b>"], "1+1")
        self.assertIn('data-m="calc"', h)
        self.assertIn('data-m="graph"', h)
        self.assertIn('<canvas id="cv">', h)
        self.assertNotIn("</script><b>", h)
        self.assertIn('"mode": "graph"', h)

    def test_unknown_mode_falls_back_to_calc(self):
        self.assertIn('"mode": "calc"', calc_page.render_calculator("bogus"))


class CalcRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = web_app.ThreadingHTTPServer(('127.0.0.1', 0), web_app.SovietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.server.server_address[1])

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def get(self, sid, url):
        path = '/__sos/api/proxy?' + urllib.parse.urlencode({'sid': sid, 'entry': '1', 'url': url})
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as resp:
                return resp.status, resp.read().decode('utf-8')
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode('utf-8')

    def session(self, connected, locked=False):
        sid = 'calc-route-test-0001'
        s = web_app.get_os(sid)
        s.connected, s.locked = connected, locked
        s.touch_activity()
        return sid

    def test_calc_page_works_offline(self):
        status, body = self.get(self.session(False), CALC_URL + '?mode=graph&f=' + urllib.parse.quote('sin(x);x^2'))
        self.assertEqual(status, 200)
        self.assertIn('id="cv"', body)
        self.assertIn('sin(x)', body)

    def test_calc_page_blocked_when_locked(self):
        status, _ = self.get(self.session(True, locked=True), CALC_URL)
        self.assertEqual(status, 403)


if __name__ == '__main__':
    unittest.main()
