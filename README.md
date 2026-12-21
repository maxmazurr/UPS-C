# Piškvorky (KIV/UPS)

Síťová hra Piškvorky 10×10 (5 v řadě) pro více hráčů v architektuře klient–server.

- **Server:** jazyk C11, BSD sockety, neblokující `poll()` event loop (`server/src/`).
- **Klient:** Python 3.10+, grafické rozhraní CustomTkinter, vlastní síťová vrstva ze standardní knihovny (`client/`).
- **Dokumentace:** [Dokumentace.pdf](Dokumentace.pdf) (pravidla, protokol, architektura, postup překladu a spuštění).

## Struktura projektu

```text
├── Dokumentace.pdf        # Kompletní dokumentace (KIV/UPS)
├── Makefile               # Překlad a spuštění serveru i klienta
├── Play-Windows.bat       # Spuštění klienta na MS Windows
├── server/
│   ├── CMakeLists.txt
│   ├── config.txt         # Výchozí konfigurace (ip, port, lobbies_count, max_players)
│   └── src/               # Zdrojové soubory serveru v C11
└── client/
    ├── Makefile
    ├── requirements.txt   # Závislosti GUI (customtkinter, Pillow)
    └── *.py               # Zdrojové soubory klienta v Pythonu
```

## Požadavky

- **Linux (server + klient):** `gcc` / `clang`, `cmake` (3.16+), `make`, `python3` (3.10+), `python3-venv`, `python3-tk`
- **MS Windows (klient):** Python 3.10+ s podporou Tcl/Tk

## Překlad a spuštění

### Linux (server a klient)

```sh
make                        # přeloží server (server/build/TicTacToeServer) a připraví klienta
make run-server             # spustí server s výchozím server/config.txt
make run-client             # spustí grafického klienta
```

### Parametry serveru

Server načítá `config.txt` z aktuálního adresáře, případně jiný konfigurační soubor nebo volby z příkazové řádky (volby mají přednost před konfiguračním souborem):

```sh
./server/build/TicTacToeServer --help
./server/build/TicTacToeServer server/config.txt
./server/build/TicTacToeServer --ip 0.0.0.0 --port 5000 --rooms 5 --max-players 20
```

Dostupné volby:
- `-h, --help` — zobrazí nápovědu
- `-c, --config <cesta>` — cesta ke konfiguračnímu souboru
- `-i, --ip <IPv4>` — IPv4 adresa rozhraní (např. `0.0.0.0` pro všechna rozhraní)
- `-p, --port <1-65535>` — TCP port
- `-r, --rooms <1-32>` — počet herních místností
- `-m, --max-players <1-1024>` — maximální počet současných hráčů

### MS Windows (klient)

Spusťte `Play-Windows.bat` (nebo `make client` a `make run-client`). Skript vytvoří lokální `.venv`, doinstaluje GUI knihovny a otevře okno klienta.

V klientovi zadejte přezdívku a v **Server settings** IP adresu a port běžícího serveru.

## Logování a obnova spojení

- Server zapisuje události do `server.log` (v pracovním adresáři, rotace při 2 MiB).
- Klient zapisuje události do `~/.tictactoe/client.log` (`%USERPROFILE%\.tictactoe\client.log` na Windows) a ukládá klíč sezení do `session.json` pro automatický návrat do rozehrané partie po restartu.
