"""Always isolate tests from real mailbox settings and network connections."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import mail_cli


class MailTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "config"
        clean = {k: v for k, v in os.environ.items() if not k.startswith("MAIL_")}
        clean["MAIL_CLI_CONFIG_DIR"] = str(self.root)
        environ = patch.dict(os.environ, clean, clear=True)
        environ.start()
        self.addCleanup(environ.stop)
        block = patch("socket.create_connection", side_effect=AssertionError("unexpected connection"))
        block.start()
        self.addCleanup(block.stop)

    def cli(self, *args, stdin="", status=0):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            result = mail_cli.main(args)
        self.assertEqual(result, status, err.getvalue())
        if status:
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def cli_json(self, *args, **kwargs):
        return json.loads(self.cli("--json", *args, **kwargs))
