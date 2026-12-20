"""One saved guest identity; no account, password or database is needed.

File: client/session.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from .protocol import validate_field


MAX_SAVED = 8


class GuestSession:
    """Saved guest keys by server and name, kept in ~/.tictactoe/session.json.

    With the key a restarted client returns to its game on the server.
    Keeping recent keys also prevents a rejected name attempt from erasing
    the player's active session key.
    """

    def __init__(self, path: Path | None = None) -> None:
        """Load the saved values; a missing or damaged file is ignored."""
        self.path = path if path is not None else Path.home() / '.tictactoe' / 'session.json'
        self._entries: list[dict] = []
        try:
            if self.path.stat().st_size > 8192:
                return
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                return
            raw_list = data.get('saved')
            candidates = list(raw_list) if isinstance(raw_list, list) else []
            candidates.append(data)
            for item in candidates:
                entry = self._valid_entry(item)
                if entry is not None:
                    self._put_entry(entry)
        except (OSError, ValueError, KeyError, TypeError):
            self._entries = []

    @classmethod
    def _valid_entry(cls, record: object) -> dict | None:
        """Return a clean entry dict, or None if any field is invalid."""
        if not isinstance(record, dict):
            return None
        try:
            host, port, name, key = record['host'], record['port'], record['name'], record['key']
            cls._validate(host, port, name)
            if not isinstance(key, str) or not re.fullmatch(r'[0-9a-f]{64}', key):
                return None
            return {'host': host, 'port': port, 'name': name, 'key': key}
        except (ValueError, KeyError, TypeError):
            return None

    def _put_entry(self, entry: dict) -> None:
        """Insert or move one entry to the end and bound the saved list."""
        self._entries = [item for item in self._entries
                         if (item['host'], item['port'], item['name']) != (entry['host'], entry['port'], entry['name'])]
        self._entries.append(entry)
        if len(self._entries) > MAX_SAVED:
            self._entries = self._entries[-MAX_SAVED:]

    def _save(self) -> None:
        """Atomically write the saved entries to disk."""
        if not self._entries:
            self.path.unlink(missing_ok=True)
            return
        last = self._entries[-1]
        payload = dict(last, saved=self._entries)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(payload, stream)
                stream.write('\n')
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _validate(host: str, port: int, name: str) -> None:
        """Raise ValueError if the address, the port or the name is not usable."""
        validate_field(host, 253, 'server address')
        if any(ch.isspace() for ch in host):
            raise ValueError('Server address cannot contain spaces.')
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Enter a port from 1 to 65535.')
        validate_field(name, 32, 'name')

    @property
    def settings(self) -> dict[str, str]:
        """Values for the login form, with defaults on the first start."""
        last = self._entries[-1] if self._entries else {}
        return {'host': last.get('host', '127.0.0.1'),
                'port': str(last.get('port', 5000)),
                'name': last.get('name', '')}

    def prepare(self, host: str, port: int, name: str) -> str:
        """Return the key for this server and name; a new combination gets a new saved key."""
        self._validate(host, port, name)
        for index, item in enumerate(self._entries):
            if (item['host'], item['port'], item['name']) == (host, port, name):
                if index != len(self._entries) - 1:
                    self._put_entry(item)
                    self._save()
                return item['key']
        entry = {'host': host, 'port': port, 'name': name, 'key': secrets.token_hex(32)}
        self._put_entry(entry)
        # Save before the first request: even a lost reply can be retried safely.
        self._save()
        return entry['key']

    def forget(self, host: str, port: int, name: str) -> None:
        """Drop a rejected server/name key without touching older saved identities."""
        before = len(self._entries)
        self._entries = [item for item in self._entries
                         if (item['host'], item['port'], item['name']) != (host, port, name)]
        if len(self._entries) != before:
            try:
                self._save()
            except OSError:
                pass
