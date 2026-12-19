# Standard GNU Make entrypoint for KIV/UPS (GNU/Linux server + client; Windows client).
#   make                             build server (Linux) and client (.venv + GUI deps + checks)
#   make server                      configure and build server/build/TicTacToeServer (Release)
#   make client                      build client .venv and verify module imports
#   make run-server [CONFIG=path]    start TicTacToeServer (default: server/config.txt)
#   make run-client                  start the graphical client
#   make test                        run quick server CTest, client unit tests and integration
#   make test-all                    run full server CTest (incl. 120 s timers), client and integration
#   make clean                       remove server/build and client/.venv

BUILD_DIR ?= server/build
CONFIG ?=
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
else
PYTHON ?= python3
endif

.PHONY: all server client run-server run-client test test-all clean help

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
test:
	$(MAKE) -C client test

test-all: test
else
test: server client
	ctest --test-dir "$(BUILD_DIR)" --output-on-failure -LE slow
	$(MAKE) -C client test
	$(PYTHON) client/tests/integration.py "$(BUILD_DIR)/TicTacToeServer"

test-all: server client
	ctest --test-dir "$(BUILD_DIR)" --output-on-failure
	$(MAKE) -C client test
	$(PYTHON) client/tests/integration.py "$(BUILD_DIR)/TicTacToeServer"
endif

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
	$(PYTHON) -c "import pathlib, shutil, sys; b = pathlib.Path(sys.argv[1]); [shutil.rmtree(p, True) if p.is_dir() else p.unlink(missing_ok=True) for p in (b / n for n in ('CMakeCache.txt', 'CMakeFiles', 'CTestTestfile.cmake', 'DartConfiguration.tcl', 'Makefile', 'Testing', 'cmake_install.cmake'))]; any(b.iterdir()) or b.rmdir()" "$$b"
endif

help:
	$(info Targets:)
	$(info   make                              Build server (Linux) and client)
	$(info   make server                       Build C11 server (Release))
	$(info   make client                       Build Python client (.venv + checks))
	$(info   make run-server [CONFIG=file]     Run TicTacToeServer)
	$(info   make run-client                   Run graphical client)
	$(info   make test                         Run quick server + client + integration tests)
	$(info   make test-all                     Run full server (incl. 120 s) + client + integration)
	$(info   make clean                        Remove server/build and client/.venv)
	@cd .
