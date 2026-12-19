"""Check that transferable bundles contain the game, not machine-local data."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile


class ReleaseTests(unittest.TestCase):
    def test_transferable_bundles(self):
        builder = Path(__file__).with_name('build_release.py')
        self.assertTrue(builder.is_file(), 'Missing release builder')
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, str(builder), '--output', directory,
                            '--version', 'test-build'], check=True)
            root = Path(directory)
            linux = root / 'TicTacToe-Linux-test-build.tar.gz'
            windows = root / 'TicTacToe-Windows-test-build.zip'
            # The client is built with make, the server (Linux only) with CMake.
            required = {'TicTacToe/Makefile', 'TicTacToe/Dokumentace.pdf',
                        'TicTacToe/client/app.py', 'TicTacToe/client/session.py',
                        'TicTacToe/client/assets/paper/texture.png',
                        'TicTacToe/client/requirements.txt', 'TicTacToe/client/Makefile',
                        'TicTacToe/START-HERE.md'}
            with tarfile.open(linux) as archive:
                names = set(archive.getnames())
                self.assertTrue(required <= names)
                self.assertIn('TicTacToe/server/src/commands.c', names)
                self.assertIn('TicTacToe/server/CMakeLists.txt', names)
                script = archive.getmember('TicTacToe/install-linux.sh')
                self.assertTrue(script.mode & 0o111)
                self.assertNotIn(b'\r', archive.extractfile(script).read())
                self.assertNotIn(b'\r', archive.extractfile('TicTacToe/Makefile').read())
                self.assertNotIn(b'\r', archive.extractfile('TicTacToe/client/Makefile').read())
                self.assertFalse(any(m.issym() or m.islnk() for m in archive.getmembers()))
            with zipfile.ZipFile(windows) as archive:
                names.update(archive.namelist())
                self.assertTrue(required <= set(archive.namelist()))
                # Plain make on Windows has no Unix tools to run the recipes with.
                for makefile in ('TicTacToe/Makefile', 'TicTacToe/client/Makefile'):
                    self.assertNotRegex(archive.read(makefile).decode(), r'(?m)^\t@?(touch|rm|cp|mkdir|printf)\b')
                self.assertIn('TicTacToe/Play-Windows.bat', archive.namelist())
                self.assertIn('TicTacToe/Preview-Windows.bat', archive.namelist())
                self.assertIn(b'client\\run.bat" --demo', archive.read('TicTacToe/Preview-Windows.bat'))
                self.assertNotIn(b'\n', archive.read('TicTacToe/client/run.bat').replace(b'\r\n', b''))
            for name in names:
                self.assertFalse(set(Path(name).parts) & {'.git', '.venv', '__pycache__', 'logs'})
                self.assertNotEqual(Path(name).name, 'session.json')
                self.assertFalse(name.startswith('/') or '..' in Path(name).parts)
            for line in (root / 'SHA256SUMS.txt').read_text().splitlines():
                digest, name = line.split('  ', 1)
                self.assertEqual(sha256((root / name).read_bytes()).hexdigest(), digest)


if __name__ == '__main__':
    unittest.main()
