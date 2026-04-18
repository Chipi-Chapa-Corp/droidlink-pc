VENV := .venv
PYTHON := $(VENV)/bin/python

.DEFAULT_GOAL := help

.PHONY: help venv start check smoke test clean

help:
	@printf "Commands:\n"
	@printf "  make venv   Create .venv and open an activated shell\n"
	@printf "  make start  Start the GTK app\n"
	@printf "  make check  Run a Python syntax check\n"
	@printf "  make smoke  Run syntax and smoke checks\n"
	@printf "  make test   Alias for make smoke\n"
	@printf "  make clean  Remove generated Python cache files\n"

$(PYTHON):
	python3 -m venv --system-site-packages $(VENV)

venv: $(PYTHON)
	@printf "\nVirtualenv ready at $(VENV).\n"
	@printf "Opening an activated shell. Run 'exit' to leave it.\n\n"
	@bash -c 'source "$(VENV)/bin/activate" && exec "$${SHELL:-bash}" -i'

start: $(PYTHON)
	$(PYTHON) -m src.main

check:
	python3 -m py_compile main.py src/main.py src/components/*.py src/utils/*.py tests/smoke.py

smoke: check
	python3 tests/smoke.py

test: smoke

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
