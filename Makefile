PYTHON ?= python
PROFILE := $(word 2,$(MAKECMDGOALS))
PROFILE_FLAG := $(if $(PROFILE),--$(PROFILE),)

.PHONY: help install gui run test check build-app clean

help:
	@echo "Commands:"
	@echo "  make install      Install dependencies and Chromium"
	@echo "  make gui          Open the graphical application"
	@echo "  make run          Run CLI with configs/config.json"
	@echo "  make run ann      Run CLI with configs/ann.json"
	@echo "  make test         Run automated tests"
	@echo "  make check        Run tests, compile and ruff checks"
	@echo "  make build-app    Build a standalone application"
	@echo "  make clean        Remove caches and build artifacts"

install:
	$(PYTHON) -m pip install -r requirements.txt
	$(PYTHON) -m pip install -e .
	$(PYTHON) -m playwright install chromium

gui:
	$(PYTHON) -m ees_stay_verification.gui

run:
	$(PYTHON) -m ees_stay_verification $(PROFILE_FLAG)

test:
	$(PYTHON) -m unittest discover -s tests

check: test
	$(PYTHON) -m compileall ees_stay_verification
	$(PYTHON) -m ruff check ees_stay_verification
	$(PYTHON) -m ruff check tests
	$(PYTHON) -m ruff check scripts

build-app:
	$(PYTHON) -m pip install -e ".[build]"
	PLAYWRIGHT_BROWSERS_PATH=0 $(PYTHON) -m playwright install chromium
	$(PYTHON) scripts/build_app.py

clean:
	find . -type d \( -name __pycache__ -o -name .pytest_cache -o -name .mypy_cache \) -prune -exec rm -rf {} +
	find build dist -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null || true

%:
	@:
