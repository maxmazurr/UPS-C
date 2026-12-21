# Build and run the KIV/UPS Tic-Tac-Toe server (C11) and client (Python).
BUILD_DIR ?= server/build
CONFIG ?=
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
else
PYTHON ?= python3
endif

.PHONY: all server client run-server run-client clean help

ifeq ($(OS),Windows_NT)
all: client
else
all: server client
endif

server:
	cmake -S server -B "$(BUILD_DIR)" -DCMAKE_BUILD_TYPE=Release
	cmake --build "$(BUILD_DIR)"

client:
	$(MAKE) -C client

run-server: server
	@root="$$(pwd)"; \
	bin="$(BUILD_DIR)/TicTacToeServer"; \
	case "$$bin" in /*) ;; *) bin="$$root/$$bin" ;; esac; \
	if [ -n "$(CONFIG)" ]; then \
		cfg="$(CONFIG)"; \
		case "$$cfg" in /*) ;; *) cfg="$$root/$$cfg" ;; esac; \
		cd server && exec "$$bin" "$$cfg"; \
	else \
		cd server && exec "$$bin"; \
	fi

run-client:
	$(MAKE) -C client run

ifeq ($(OS),Windows_NT)
clean:
	$(MAKE) -C client clean
else
clean:
	$(MAKE) -C client clean
	@b="$(BUILD_DIR)"; \
	if [ ! -e "$$b" ]; then exit 0; fi; \
	if [ ! -f "$$b/CMakeCache.txt" ] || [ -e "$$b/CMakeLists.txt" ] || \
	   ! grep -q '^CMAKE_PROJECT_NAME:STATIC=TicTacToeServer$$' "$$b/CMakeCache.txt"; then \
		echo "Skipping clean (not a TicTacToeServer build dir): $$b"; \
		exit 0; \
	fi; \
	cmake --build "$$b" --target clean || true; \
	$(PYTHON) -c "import pathlib, shutil, sys; b = pathlib.Path(sys.argv[1]); [shutil.rmtree(p, True) if p.is_dir() else p.unlink(missing_ok=True) for p in (b / n for n in ('CMakeCache.txt', 'CMakeFiles', 'Makefile', 'cmake_install.cmake'))]; any(b.iterdir()) or b.rmdir()" "$$b"
endif

help:
	$(info Targets:)
	$(info   make                           Build server (Linux) and client)
	$(info   make server                    Build C11 server)
	$(info   make client                    Set up client virtual environment and verify imports)
	$(info   make run-server [CONFIG=file]  Start TicTacToeServer (default: server/config.txt))
	$(info   make run-client                Start the graphical client)
	$(info   make clean                     Remove build artifacts and client/.venv)
	@cd .
