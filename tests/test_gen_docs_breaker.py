"""gen-docs stops fast when the docs models are out of credit or unreachable (circuit breaker)."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUOTA = {"error": {"message": "You have no credits remaining.", "type": "insufficient_quota", "code": "credit_balance_exhausted"}}


class Model(BaseHTTPRequestHandler):
    """POST /chat/completions: `paid` is out of credit; `local` hangs (or answers when Model.local_ok)."""

    calls, local_ok = [], False

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.calls.append(body["model"])
        if body["model"] == "paid":
            data = json.dumps(QUOTA).encode()
            self.send_response(429)
        elif Model.local_ok:
            data = json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode()
            self.send_response(200)
        else:
            time.sleep(3)  # longer than DOCS_FALLBACK_TIMEOUT below
            return
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Breaker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def run_docs(self):
        Model.calls = []
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENAI_", "DOCS_"))}
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run(git + ["init", "-q"], cwd=d, check=True)
            (pathlib.Path(d) / "README.md").write_text("# demo\nA demo project.\n")
            for n in range(20):  # four map batches of six
                (pathlib.Path(d) / f"mod{n}.py").write_text(f"def f{n}():\n    return {n}\n")
            subprocess.run(git + ["add", "-A"], cwd=d, check=True)
            subprocess.run(git + ["commit", "-qm", "x"], cwd=d, check=True)
            env.update(
                {
                    "OPENAI_API_KEY": "k",
                    "OPENAI_BASE_URL": f"http://127.0.0.1:{self.srv.server_port}",
                    "OPENAI_MODEL": "paid",
                    "DOCS_FALLBACK_MODEL": "local",
                    "DOCS_FALLBACK_TIMEOUT": "1",
                    "REPO_NAME": "demo",
                }
            )
            t = time.monotonic()
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen-docs.py")], cwd=d, env=env, capture_output=True, text=True, timeout=120)
            return r, time.monotonic() - t, list(Model.calls)

    def test_out_of_credit_and_slow_fallback_stops_after_one_call_each(self):
        Model.local_ok = False
        r, secs, calls = self.run_docs()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(calls, ["paid", "local"])
        self.assertLess(secs, 15)
        self.assertIn("docs model unavailable", r.stderr)

    def test_out_of_credit_model_is_not_asked_again(self):
        Model.local_ok = True
        r, _, calls = self.run_docs()
        self.assertEqual(calls.count("paid"), 1, calls)
        self.assertGreater(calls.count("local"), 1, calls)


if __name__ == "__main__":
    unittest.main()
