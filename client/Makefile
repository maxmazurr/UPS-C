.PHONY: check test run
PYTHON ?= python3

check:
	$(PYTHON) -m compileall -q .

test:
	cd .. && $(PYTHON) -m unittest discover -s client/tests -v

run:
	$(PYTHON) app.py
