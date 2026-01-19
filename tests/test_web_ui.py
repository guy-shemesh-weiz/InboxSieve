import os
import shutil
import tempfile
import unittest

from src.web_app import create_app


class TestWebUI(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.app = create_app(config_dir=self.tmpdir)
        self.app.testing = True
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def test_index_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"InboxSieve", response.data)

    def test_add_rule(self):
        response = self.client.post(
            "/rules",
            data={
                "rule_name": "Test Rule",
                "cond_from": "example.com",
                "action_archive": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Rule added", response.data)


if __name__ == "__main__":
    unittest.main()
