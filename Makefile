PYTHON ?= python
PROFILE := $(word 2,$(MAKECMDGOALS))
PROFILE_FLAG := $(if $(PROFILE),--$(PROFILE),)

.PHONY: help install run check clean

help:
	@echo "Commands:"
	@echo "  make install      Install Python dependencies and Chromium"
	@echo "  make run          Run with configs/config.json"
	@echo "  make run ann      Run with configs/ann.json"
	@echo "  make check        Run compile and ruff checks"
	@echo "  make clean        Remove Python cache files"

install:
	$(PYTHON) -m pip install -r requirements.txt
	$(PYTHON) -m pip install -e .
	$(PYTHON) -m playwright install chromium

run:
	$(PYTHON) -m ees_stay_verification $(PROFILE_FLAG)

check:
	$(PYTHON) -m compileall ees_stay_verification
	$(PYTHON) -m ruff check ees_stay_verification

clean:
	find . -type d \( -name __pycache__ -o -name .pytest_cache -o -name .mypy_cache \) -prune -exec rm -rf {} +

%:
	@:
