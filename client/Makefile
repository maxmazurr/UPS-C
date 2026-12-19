# Client build with a standard tool (GNU make), on Linux or on Windows with make.
#   make        create the client's own virtual environment (.venv), install the
#               pinned GUI libraries and compile and import-check every module
#   make run    start the game
#   make test   run the client unit tests
#   make clean  remove the environment and compiled files
# Needs Python 3.10+ with Tk (Ubuntu/Debian: python3-venv and python3-tk).
# Recipes use only Python: Windows has no touch, rm or shell wildcards.

ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
VENV_PYTHON := .venv/Scripts/python
else
PYTHON ?= python3
VENV_PYTHON := .venv/bin/python
endif

.PHONY: all check run test clean

all: check

# Reinstall only when the pinned versions change.
.venv/installed: requirements.txt
	$(PYTHON) -m venv .venv
	$(VENV_PYTHON) -m pip install --disable-pip-version-check -r requirements.txt
	$(VENV_PYTHON) -c "open('$@', 'w').close()"

check: .venv/installed
	$(VENV_PYTHON) -m compileall -q $(wildcard *.py) tests
	$(VENV_PYTHON) -c "import tkinter, customtkinter, PIL, app; print('Client build OK')"

run: .venv/installed
	$(VENV_PYTHON) app.py

test: .venv/installed
	cd .. && "client/$(VENV_PYTHON)" -m unittest discover -s client/tests -v

clean:
	$(PYTHON) -c "import shutil; [shutil.rmtree(p, True) for p in ('.venv', '__pycache__', 'tests/__pycache__')]"
