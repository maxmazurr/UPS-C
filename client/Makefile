# Build and run the Python client (Linux or Windows with GNU make).
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
VENV_PYTHON := .venv/Scripts/python
else
PYTHON ?= python3
VENV_PYTHON := .venv/bin/python
endif

.PHONY: all check run clean

all: check

.venv/installed: requirements.txt
	$(PYTHON) -m venv .venv
	$(VENV_PYTHON) -m pip install --disable-pip-version-check -r requirements.txt
	$(VENV_PYTHON) -c "open('$@', 'w').close()"

check: .venv/installed
	$(VENV_PYTHON) -m compileall -q $(wildcard *.py)
	$(VENV_PYTHON) -c "import tkinter, customtkinter, PIL, app; print('Client build OK')"

run: .venv/installed
	$(VENV_PYTHON) app.py

clean:
	$(PYTHON) -c "import shutil; [shutil.rmtree(p, True) for p in ('.venv', '__pycache__')]"
