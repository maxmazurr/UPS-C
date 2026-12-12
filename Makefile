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
	cmake -S server -B $(BUILD_DIR) -DCMAKE_BUILD_TYPE=Release
	$(MAKE) -C $(BUILD_DIR)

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
	ctest --test-dir $(BUILD_DIR) --output-on-failure -LE slow
	$(MAKE) -C client test
	$(PYTHON) client/tests/integration.py $(BUILD_DIR)/TicTacToeServer

test-all: server client
	ctest --test-dir $(BUILD_DIR) --output-on-failure
	$(MAKE) -C client test
	$(PYTHON) client/tests/integration.py $(BUILD_DIR)/TicTacToeServer
endif

clean:
	$(MAKE) -C client clean
	rm -rf $(BUILD_DIR)

help:
	@printf "Targets:\n"
	@printf "  make                              Build server (Linux) and client\n"
	@printf "  make server                       Build C11 server (Release)\n"
	@printf "  make client                       Build Python client (.venv + checks)\n"
	@printf "  make run-server [CONFIG=file]     Run TicTacToeServer\n"
	@printf "  make run-client                   Run graphical client\n"
	@printf "  make test                         Run quick server + client + integration tests\n"
	@printf "  make test-all                     Run full server (incl. 120 s) + client + integration\n"
	@printf "  make clean                        Remove server/build and client/.venv\n"
