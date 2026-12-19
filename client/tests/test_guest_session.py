"""A guest's saved identity survives restarts and stays scoped to one server/name."""
import json
from pathlib import Path
import tempfile
import unittest

from client.session import GuestSession


class GuestSessionTests(unittest.TestCase):
    def test_key_survives_restart_and_changes_with_name_or_server(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            session = GuestSession(path)
            first = session.prepare('127.0.0.1', 5000, 'Alice')
            self.assertRegex(first, r'^[0-9a-f]{64}$')
            restored = GuestSession(path)
            self.assertEqual(restored.prepare('127.0.0.1', 5000, 'Alice'), first)
            self.assertNotEqual(restored.prepare('127.0.0.1', 5000, 'Bob'), first)
            self.assertNotEqual(restored.prepare('127.0.0.1', 5001, 'Alice'), first)
            self.assertEqual(restored.settings['name'], 'Alice')

    def test_bad_file_is_ignored_and_invalid_name_does_not_replace_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            path.write_text('{broken', encoding='utf-8')
            session = GuestSession(path)
            first = session.prepare('localhost', 5000, 'Alice')
            for name in ('', 'a;b', 'a' * 33, '\u0410\u043b\u0438\u0441\u0430'):
                with self.assertRaises(ValueError):
                    session.prepare('localhost', 5000, name)
            self.assertEqual(GuestSession(path).prepare('localhost', 5000, 'Alice'), first)
            path.write_text(json.dumps({'host': 'localhost', 'port': 5000,
                                        'name': 'Alice', 'key': 'bad'}), encoding='utf-8')
            self.assertNotEqual(GuestSession(path).prepare('localhost', 5000, 'Alice'), first)

    def test_rejected_name_attempt_preserves_existing_session_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            session = GuestSession(path)
            alice_key = session.prepare('127.0.0.1', 5000, 'Alice')
            bob_key = session.prepare('127.0.0.1', 5000, 'Bob')
            self.assertNotEqual(bob_key, alice_key)
            # Even before explicit forget, Alice's saved key survives a restart.
            self.assertEqual(GuestSession(path).prepare('127.0.0.1', 5000, 'Alice'), alice_key)
            # After NAME_IN_USE, forgetting Bob restores Alice as the last saved identity.
            session.prepare('127.0.0.1', 5000, 'Bob')
            session.forget('127.0.0.1', 5000, 'Bob')
            reloaded = GuestSession(path)
            self.assertEqual(reloaded.settings['name'], 'Alice')
            self.assertEqual(reloaded.prepare('127.0.0.1', 5000, 'Alice'), alice_key)


if __name__ == '__main__':
    unittest.main()
