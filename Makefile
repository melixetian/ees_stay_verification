APP_SERVICE ?= ees-stay-verification
PYTHON ?= python3
PROFILE := $(word 2,$(MAKECMDGOALS))
PROFILE_FLAG := $(if $(PROFILE),--$(PROFILE),)

.PHONY: help build run local-run check clean

help:
	@echo "Commands:"
	@echo "  make build        Build the Docker image"
	@echo "  make run          Run with configs/config.json"
	@echo "  make run ann      Run with configs/ann.json"
	@echo "  make local-run    Run locally with PYTHONPATH=src"
	@echo "  make check        Run compile and ruff checks"
	@echo "  make clean        Remove Python cache files"

build:
	docker compose build

run:
	docker compose run --rm $(APP_SERVICE) ees-stay-verification $(PROFILE_FLAG)

local-run:
	PYTHONPATH=src $(PYTHON) -m ees_stay_verification $(PROFILE_FLAG)

check:
	$(PYTHON) -m compileall src
	PYTHONPATH=src ruff check src

clean:
	find . -type d \( -name __pycache__ -o -name .pytest_cache -o -name .mypy_cache \) -prune -exec rm -rf {} +

%:
	@:
