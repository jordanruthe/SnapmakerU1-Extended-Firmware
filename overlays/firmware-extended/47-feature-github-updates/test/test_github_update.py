#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Needs PyYAML and curl. The fake GitHub API and Klipper are on this machine.
#   python3 test/test_github_update.py

import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, "../root/usr/local/sbin/github-update")
UPGRADE_YAML = os.path.join(
    HERE, "../../40-feature-upgrade-firmware/root/usr/local/share/"
    "firmware-config/functions/18_firmware_upgrade.yaml")

loader = importlib.machinery.SourceFileLoader("github_update", HELPER)
helper = importlib.util.module_from_spec(
    importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(helper)

IMAGE = b"firmware image" * 100
DOWNLOAD = "https://github.com/someone/fork/releases/download/rolling/"


def asset(version="2.0-new", profile="extended", **changes):
    name = f"U1_{profile}_{version}_upgrade.bin"
    return {"name": name, "size": len(IMAGE), "state": "uploaded",
            "digest": "sha256:" + hashlib.sha256(IMAGE).hexdigest(),
            "browser_download_url": DOWNLOAD + name,
            "updated_at": "2030-01-02T00:00:00Z", **changes}


class Server(BaseHTTPRequestHandler):
    status, body = 200, b""

    def do_GET(self):
        image = self.path == "/image"
        self.send_response(200 if image else Server.status)
        self.end_headers()
        self.wfile.write(IMAGE if image else Server.body)

    def log_message(self, *args):
        pass


class GithubUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        helper.API = self.base = f"http://127.0.0.1:{server.server_port}"
        for name, value in (
                ("TAG_FILE", "rolling"), ("PROFILE_FILE", "extended"),
                ("SOURCE_FILE", "https://github.com/someone/fork"),
                ("BUILD_TIME_FILE", "1700000000"), ("EXTENDED_CFG", "")):
            setattr(helper, name, self.write(name, value))
        helper.VERSION_FILES = (self.write("version", "1.0-old"),)
        helper.STATE_DIR = f"{self.tmp}/state"
        helper.BOOT_MARK = f"{self.tmp}/boot"
        helper.LATEST_JSON = f"{self.tmp}/latest.json"
        helper.DESC_JSON = f"{self.tmp}/desc.json"
        # an apprise-notifiers that records calls; FAIL makes one notifier fail
        self.sends = f"{self.tmp}/sends"
        helper.APPRISE = self.write("apprise", f"""#!/bin/sh
shift
echo "$@:$APPRISE_BODY" >> {self.sends}
[ "$1" = good ] || echo "Sent: good"
if [ -e {self.tmp}/FAIL ]; then echo "FAILED: bad: offline"; exit 1; fi
echo "Sent: bad"
""")
        os.chmod(helper.APPRISE, 0o755)
        self.release([asset(profile="extended-afc", version="9.9"), asset()])

    def write(self, name, text):
        with open(f"{self.tmp}/{name}", "w") as f:
            f.write(text)
        return f"{self.tmp}/{name}"

    def release(self, assets, status=200):
        Server.status = status
        Server.body = json.dumps({
            "assets": assets,
            "body": "## Recent merges\n\n- abc Add a thing\n\n## Checksums\n- no\n",
        }).encode()

    def run_helper(self, command="check"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = helper.main(["github-update", command])
        self.assertNotIn("Traceback", out.getvalue())
        return code, out.getvalue()

    def pending(self):
        try:
            with open(helper.LATEST_JSON) as f, open(helper.DESC_JSON) as d:
                return json.load(f), json.load(d)
        except FileNotFoundError:
            return None

    def test_outcomes(self):
        code, out = self.run_helper()
        self.assertEqual(code, 0, out)
        for text in ("Update available: 2.0-new", "abc Add a thing"):
            self.assertIn(text, out)
        self.assertNotIn("- no", out)
        self.assertEqual(self.pending()[1]["fullversion"], "2.0-new")

        # offline or rate limited: an earlier result stays
        self.release([], status=403)
        code, out = self.run_helper()
        self.assertEqual(code, 1)
        self.assertIn("rate limit", out)
        self.assertIsNotNone(self.pending())

        for assets, status, text, want in (
                ([asset("1.0-old")], 200, "Up to date", 0),
                ([asset(updated_at="2020-01-01T00:00:00Z")], 200, "is newer", 0),
                ([asset(profile="extended-afc")], 200, "No build for profile", 0),
                ([asset(digest=None)], 200, "no SHA256 digest", 1),
                ([asset(browser_download_url="https://github.com/x/y/releases/download/a")],
                 200, "does not belong", 1),
                ([asset(browser_download_url="http://github.com/someone/fork/releases/download/a")],
                 200, "does not belong", 1),
                ([], 404, "no release at tag", 1),
                (None, 200, "unexpected answer", 1)):
            self.release([asset()])
            self.run_helper()
            self.release(assets, status)
            code, out = self.run_helper()
            self.assertEqual(code, want, out)
            self.assertIn(text, out)
            if "tag" not in text and "answer" not in text:
                self.assertIsNone(self.pending(), text)
        Server.body = b"<html>"
        self.assertIn("unexpected answer", self.run_helper()[1])
        helper.API = "http://127.0.0.1:1"
        self.assertIn("cannot reach GitHub", self.run_helper()[1])

    def test_mirror_result_is_untouched(self):
        mirror = {"code": 200, "data": {"url": "https://mirror/x", "note": ""}}
        self.write("latest.json", json.dumps(mirror))
        self.write("desc.json", '{"sha256": "mirror"}')
        self.assertIn("was not staged", self.run_helper()[1])
        self.release([asset("1.0-old")])
        self.run_helper()
        self.assertEqual(self.pending(), (mirror, {"sha256": "mirror"}))

    def test_schedule_and_notify(self):
        self.write("FAIL", "")
        self.assertEqual(self.run_helper("scheduled"), (0, ""))
        self.run_helper("scheduled")  # not due: nothing sent
        os.remove(f"{self.tmp}/FAIL")
        os.remove(helper.BOOT_MARK)  # reboot
        self.run_helper("scheduled")  # retries the failed notifier only
        os.remove(helper.BOOT_MARK)
        self.run_helper("scheduled")  # once per version
        with open(self.sends) as f:
            lines = f.read().splitlines()
        self.assertEqual([line.split(":")[0] for line in lines], ["", "good"])
        self.assertIn("2.0-new", lines[0])

        os.remove(helper.BOOT_MARK)
        os.remove(helper.LATEST_JSON)
        helper.EXTENDED_CFG = self.write("cfg", "[updates]\ngithub_check: disabled\n")
        self.run_helper("scheduled")
        self.assertIsNone(self.pending())

    def install(self, state=None):
        """Run the Install action of firmware-config as it is, with its paths
        redirected. Returns (exit code, output, flashed)."""
        with open(UPGRADE_YAML) as f:
            items = yaml.safe_load(f)["quick_actions"]["upgrades"]["items"]
        code = items["firmware-upgrade-install"]["cmd"][2]
        flashed = f"{self.tmp}/flashed"
        stub = self.write("systemUpgrade.sh", f"#!/bin/sh\ncat \"$3\" > {flashed}\n")
        os.chmod(stub, 0o755)
        klippy = f"{self.tmp}/klippy.sock"
        for old, new in (
                ("/tmp/.firmware-upgrade-latest.json", helper.LATEST_JSON),
                ("/tmp/.firmware-upgrade-latest-desc.json", helper.DESC_JSON),
                ("/userdata/firmware_upgrade.bin", f"{self.tmp}/upgrade.bin"),
                ("/home/lava/bin/systemUpgrade.sh", stub),
                ("/home/lava/printer_data/comms/klippy.sock", klippy)):
            self.assertIn(old, code)
            code = code.replace(old, new)
        # curl for the GitHub URL, served here; anything else is a 404
        curl = self.write("curl", f"""#!{sys.executable}
import os, sys
args = [("{self.base}/image" if a == "{DOWNLOAD}U1_extended_2.0-new_upgrade.bin"
         else a) for a in sys.argv[1:]]
os.execv("/usr/bin/curl", ["curl", *args])
""")
        os.chmod(curl, 0o755)
        if state:
            server = socket.socket(socket.AF_UNIX)
            server.bind(klippy)
            server.listen()

            def answer():
                conn = server.accept()[0]
                conn.recv(4096)
                conn.sendall(json.dumps({"id": 1, "result": {"status": {
                    "print_stats": {"state": state}}}}).encode() + b"\x03")
                conn.close()

            thread = threading.Thread(target=answer, daemon=True)
            thread.start()
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            env={**os.environ, "PATH": f"{self.tmp}:{os.environ['PATH']}"})
        if state:
            thread.join(5)
            server.close()
            os.remove(klippy)
        done = os.path.exists(flashed)
        if done:
            with open(flashed, "rb") as f:
                self.assertEqual(f.read(), IMAGE)
        return out.returncode, out.stdout + out.stderr, done

    def test_install_action(self):
        self.run_helper()
        for state in ("printing", "paused"):
            code, out, done = self.install(state)
            self.assertEqual((code, done), (1, False), out)
            self.assertIn(f"A print is {state}", out)
        code, out, done = self.install()  # Klipper down: warn, go on
        self.assertEqual((code, done), (0, True), out)
        self.assertIn("WARNING", out)
        # installed: the new build reports up to date
        self.write("version", "2.0-new")
        self.assertIn("Up to date", self.run_helper()[1])

    def test_install_of_replaced_asset(self):
        self.run_helper()
        self.write("latest.json", json.dumps({"data": {"url": f"{self.base}0/gone"}}))
        code, out, done = self.install("standby")
        self.assertEqual((code, done), (1, False), out)
        self.assertIn("check for updates again", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
