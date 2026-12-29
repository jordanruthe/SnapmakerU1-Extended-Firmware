# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Needs apprise and jinja2. Sends only to a server on 127.0.0.1.
#   python3 test/test_apprise_notifiers.py

import configparser
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import jinja2

HELPER = os.path.join(os.path.dirname(__file__), "..",
                      "root/usr/local/sbin/apprise-notifiers")
loader = importlib.machinery.SourceFileLoader("apprise_notifiers", HELPER)
helper = importlib.util.module_from_spec(
    importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(helper)

SECRET = "s3cretTOKENvalue123"
RECEIVED = []


class Server(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        RECEIVED.append(json.loads(body))
        self.send_response(404 if "fail" in self.path else 200)
        self.end_headers()

    def log_message(self, *args):
        pass


class AppriseNotifiers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        helper.CONFIG_DIR = tmp.name
        helper.MAIN_CONFIG = f"{tmp.name}/moonraker.conf"
        helper.CONFIG = f"{tmp.name}/extended/moonraker/06_apprise_notifiers.cfg"
        os.makedirs(os.path.dirname(helper.CONFIG))
        self.hand = f"{tmp.name}/extended/moonraker/10_hand.cfg"
        with open(self.hand, "w") as f:
            f.write("[notifier byhand]\nurl: json://localhost\nevents: *\n")
        with open(helper.MAIN_CONFIG, "w") as f:
            f.write("[server]\n[include extended/moonraker/*.cfg]\n")
        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"json://user:{SECRET}@127.0.0.1:{server.server_port}"

    def run_helper(self, *args, name="phone", url="", events=""):
        env = {"APPRISE_NAME": name, "APPRISE_URL": url,
               "APPRISE_EVENTS": events}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(helper, "drop_privileges"), \
                redirect_stdout(out), redirect_stderr(out):
            code = helper.main(["apprise-notifiers", *args])
        self.assertNotIn(SECRET, out.getvalue())
        return code, out.getvalue()

    def moonraker_options(self, name):
        """Parse and render CONFIG by Moonraker's rules"""
        with open(helper.CONFIG) as f:
            text = f.read()
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string("\n".join(helper.clean_lines(text)))
        return dict(parser[f"notifier {name}"])

    def render(self, template, **context):
        env = jinja2.Environment("{%", "%}", "{", "}")
        return env.from_string(template).render(context).strip()

    def test_add_replace_remove(self):
        self.assertEqual(self.run_helper("configured")[0], 1)
        self.assertEqual(self.run_helper("add", url=self.base)[0], 0)
        self.assertEqual(self.run_helper("add", name="two", url=self.base,
                                         events="Error, started")[0], 0)
        self.assertEqual(self.run_helper("add", url=self.base + "/new")[0], 0)
        self.assertEqual(stat.S_IMODE(os.stat(helper.CONFIG).st_mode), 0o600)
        self.assertEqual(self.run_helper("list-line")[1].strip(),
                         "phone (json): complete, error, cancelled, paused; "
                         "two (json): error, started")
        with open(helper.CONFIG) as f:
            self.assertNotIn(SECRET, f.read())
        url = self.moonraker_options("phone")["url"]
        self.assertEqual(self.render(url), self.base + "/new")

        self.assertEqual(self.run_helper("remove")[0], 0)
        self.assertEqual(self.run_helper("remove", name="byhand")[0], 1)
        self.assertEqual(self.run_helper("remove", name="two")[0], 0)
        self.assertFalse(os.path.exists(helper.CONFIG))
        self.assertTrue(os.path.exists(self.hand))

    def test_url_round_trip(self):
        for tail in ("/a{b}c", "/{%x%}{#y#}", "/p #q ;r \\#s", "/%20$ä'\"\\n"):
            url = self.base + tail
            encoded = helper.encode_url(url)
            line = next(helper.clean_lines(f"url: {encoded}"))
            self.assertEqual(self.render(line[5:]), url)

    def test_templates(self):
        stats = {"filename": "cube.gcode", "message": "jam"}
        args = {"event_args": [stats, stats], "event_message": ""}
        self.assertEqual(self.render(helper.TITLE, event_name="complete"),
                         "Print complete")
        self.assertEqual(self.render(helper.BODY, event_name="error", **args),
                         "cube.gcode - jam")
        self.assertEqual(self.render(helper.BODY, event_name="remote_action",
                                     event_args=[], event_message="hi"), "hi")

    def test_rejected_input(self):
        for kwargs in (
                {"url": f"nosuchservice://{SECRET}"},
                {"url": f"json://{SECRET}\n[server]"},
                {"url": self.base, "name": "a]\n[server"},
                {"url": self.base, "name": "byhand"},
                {"url": self.base, "events": "finished"},
                {"url": f"syslog://{SECRET}"},
                {"url": f"discord://1/{SECRET}?template=/etc/passwd"},
                {"url": f"mailtos://a:{SECRET}@example.com?pgpprv=/etc/passwd"},
                {"url": f"{self.base} {self.base}/two"}):
            code, out = self.run_helper("add", **kwargs)
            self.assertEqual(code, 1, (kwargs, out))
            self.assertFalse(os.path.exists(helper.CONFIG), kwargs)

    def test_broken_file(self):
        with open(helper.CONFIG, "w") as f:
            f.write(f"url {SECRET}\n")
        for command in ("list-line", "add", "test"):
            code, out = self.run_helper(command, url=self.base)
            self.assertEqual(code, 1)
            self.assertIn("syntax error", out)

    def test_send(self):
        del RECEIVED[:]
        self.run_helper("add", url=self.base)
        self.run_helper("add", name="broken", url=self.base + "/fail")
        code, out = self.run_helper("test")
        self.assertEqual(code, 1)
        self.assertIn("Sent: phone", out)
        self.assertIn("FAILED: broken", out)
        self.assertIn("404", out)
        self.assertEqual(RECEIVED[0]["title"], "Test notification")
        self.assertEqual(self.run_helper("test", "phone")[0], 0)

        # send skips the names that already got the message
        del RECEIVED[:]
        with mock.patch.dict(os.environ, {"APPRISE_TITLE": "Update",
                                          "APPRISE_BODY": "2.0 is out"}):
            code, out = self.run_helper("send", "broken")
        self.assertEqual((code, out.strip()), (0, "Sent: phone"))
        self.assertEqual([(m["title"], m["message"]) for m in RECEIVED],
                         [("Update", "2.0 is out")])


if __name__ == "__main__":
    unittest.main()
