"""Build source bundles with paper assets; never copy a local environment/identity."""
import argparse
from datetime import date
from hashlib import sha256
import io
from pathlib import Path
import re
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def collect():
    files = {}
    names = ['README.md', 'Makefile', 'Play-Windows.bat', 'Preview-Windows.bat', 'install-linux.sh',
             'client/Makefile', 'server/config.txt', 'server/CMakeLists.txt', 'server/PROTOCOL.md']
    for folder, suffixes in (
        ('client', {'.py', '.bat', '.txt'}),
        ('client/assets', {'.png', '.md'}),
        ('client/tests', {'.py'}),
        ('server/src', {'.c', '.h'}),
        ('server/tests', {'.c', '.py'}),
    ):
        paths = (ROOT / folder).glob('*')
        if folder == 'client/assets':
            paths = (ROOT / folder).rglob('*')
        names.extend(path.relative_to(ROOT).as_posix() for path in paths
                     if path.is_file() and path.suffix in suffixes)
    for name in names:
        path = ROOT / name
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != ROOT.parent):
            raise ValueError(f'Refusing symlink: {name}')
        data = path.read_bytes()
        # make and the shell need LF line endings, whatever the Windows checkout uses.
        if path.suffix in {'.sh', '.bat'} or path.name == 'Makefile':
            data = data.replace(b'\r\n', b'\n')
            if path.suffix == '.bat':
                data = data.replace(b'\n', b'\r\n')
        files[name] = data
    files['START-HERE.md'] = (ROOT / 'docs/lan-testing.md').read_bytes()
    # The distributed entry guide must not link to developer-only source notes.
    files['README.md'] = files['START-HERE.md']
    doc_pdf = ROOT / 'docs/dokumentace/Dokumentace.pdf'
    if doc_pdf.is_file():
        files['Dokumentace.pdf'] = doc_pdf.read_bytes()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--version', default=date.today().isoformat())
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', args.version):
        parser.error('Version must be a simple filename label.')
    files = collect()
    args.output.mkdir(parents=True, exist_ok=True)
    linux = args.output / f'TicTacToe-Linux-{args.version}.tar.gz'
    windows = args.output / f'TicTacToe-Windows-{args.version}.zip'
    with tarfile.open(linux, 'w:gz') as archive:
        for name, data in sorted(files.items()):
            member = tarfile.TarInfo('TicTacToe/' + name)
            member.size = len(data)
            member.mode = 0o755 if name.endswith('.sh') else 0o644
            archive.addfile(member, io.BytesIO(data))
    with zipfile.ZipFile(windows, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            if name.startswith('server/') or name == 'install-linux.sh':
                continue
            archive.writestr('TicTacToe/' + name, data)
    checksums = ''.join(f'{sha256(path.read_bytes()).hexdigest()}  {path.name}\n'
                        for path in (linux, windows))
    (args.output / 'SHA256SUMS.txt').write_text(checksums, encoding='ascii', newline='\n')
    for path in (linux, windows):
        print(f'{path} ({path.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
