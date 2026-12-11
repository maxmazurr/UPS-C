"""One saved guest identity; no account, password or database is needed."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from .protocol import validate_field


class GuestSession:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else Path.home() / '.tictactoe' / 'session.json'
        self._record: dict = {}
        try:
            if self.path.stat().st_size > 4096:
                return
            record = json.loads(self.path.read_text(encoding='utf-8'))
            self._validate(record['host'], record['port'], record['name'])
            if not isinstance(record['key'], str) or not re.fullmatch(r'[0-9a-f]{64}', record['key']):
                return
            self._record = record
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @staticmethod
    def _validate(host: str, port: int, name: str) -> None:
        validate_field(host, 253, 'server address')
        if any(ch.isspace() for ch in host):
            raise ValueError('Server address cannot contain spaces.')
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Enter a port from 1 to 65535.')
        validate_field(name, 32, 'name')

    @property
    def settings(self) -> dict[str, str]:
        return {'host': self._record.get('host', '127.0.0.1'),
                'port': str(self._record.get('port', 5000)),
                'name': self._record.get('name', '')}

    def prepare(self, host: str, port: int, name: str) -> str:
        self._validate(host, port, name)
        if all(self._record.get(k) == v for k, v in (('host', host), ('port', port), ('name', name))):
            return self._record['key']
        record = dict(host=host, port=port, name=name, key=secrets.token_hex(32))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Save before the first request: even a lost reply can be retried safely.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(record, stream)
                stream.write('\n')
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self._record = record
        return record['key']
