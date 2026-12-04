### Defensive settings for make:
#     https://tech.davis-hansson.com/p/make/
SHELL:=bash
.ONESHELL:
.SHELLFLAGS:=-eu -o pipefail -O inherit_errexit -c
.SILENT:
.DELETE_ON_ERROR:
MAKEFLAGS+=--warn-undefined-variables
MAKEFLAGS+=--no-builtin-rules

# We like colors
# From: https://coderwall.com/p/izxssa/colored-makefile-for-golang-projects
RED=`tput setaf 1`
GREEN=`tput setaf 2`
RESET=`tput sgr0`
YELLOW=`tput setaf 3`

# Python checks
UV?=uv

# installed?
ifeq (, $(shell which $(UV) ))
  $(error "UV=$(UV) not found in $(PATH)")
endif

BACKEND_FOLDER=$(shell dirname $(realpath $(firstword $(MAKEFILE_LIST))))

VENV_FOLDER=$(BACKEND_FOLDER)/.venv

# Documentation
DOCS_DIR=docs
DOCS_BUILDDIR=$(DOCS_DIR)/_build
DOCS_SPHINXOPTS?=
DOCS_VALEOPTS?=
# Read the Docs sets it; a local run of docs-rtd writes here instead.
READTHEDOCS_OUTPUT?=$(DOCS_BUILDDIR)/rtd
DOCS_VALEFILES=$(shell find $(DOCS_DIR) -type f -name "*.md" -not -path "$(DOCS_BUILDDIR)/*" -not -path "$(DOCS_DIR)/_styles/*" -print)
BIN_FOLDER=$(VENV_FOLDER)/bin

all: build

# Add the following 'help' target to your Makefile
# And add help text after each target name starting with '\#\#'
.PHONY: help
help: ## This help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

$(VENV_FOLDER): ## Install dependencies
	@echo "$(GREEN)==> Install environment$(RESET)"
	@uv sync

.PHONY: install
install: $(VENV_FOLDER) ## Install the project

.PHONY: clean
clean: ## Clean environment
	@echo "$(RED)==> Cleaning environment and build$(RESET)"
	rm -rf $(VENV_FOLDER) .python-version .ruff_cache .pytest_cache uv.lock

# QA
.PHONY: lint
lint: $(VENV_FOLDER) ## Check code base according to our standards
	@echo "$(GREEN)==> Lint codebase$(RESET)"
	@uvx ruff@latest check --fix --config $(BACKEND_FOLDER)/pyproject.toml
	@uvx pyroma@latest -d .
	@uvx check-python-versions@latest .
	@uv run mypy src

.PHONY: format
format: $(VENV_FOLDER) ## Fix code base according to our standards
	@echo "$(GREEN)==> Format codebase$(RESET)"
	@uvx ruff@latest check --select I --fix --config $(BACKEND_FOLDER)/pyproject.toml
	@uvx ruff@latest format --config $(BACKEND_FOLDER)/pyproject.toml

.PHONY: check
check: format lint ## Check and fix code base according to Plone standards

############################################
# Tests
############################################
.PHONY: test
test: $(VENV_FOLDER) ## Test the code with pytest
	@echo "🚀 Testing code: Running pytest"
	@uv run pytest

.PHONY: test-coverage
test-coverage: $(VENV_FOLDER) ## Test the code with pytest
	@echo "🚀 Testing code: Running pytest"
	@uv run pytest --cov=repoplone --cov-report term-missing

############################################
# Documentation
############################################
.PHONY: docs
docs: $(VENV_FOLDER) ## Build the documentation (warnings are errors)
	@echo "$(GREEN)==> Build documentation$(RESET)"
	@uv run --group docs sphinx-build -W --keep-going -b html $(DOCS_DIR) "$(DOCS_BUILDDIR)/html" $(DOCS_SPHINXOPTS)

.PHONY: docs-rtd
docs-rtd: $(VENV_FOLDER) ## Build the pull request preview on Read the Docs (same build as docs)
	@echo "$(GREEN)==> Build documentation preview$(RESET)"
	@uv run --group docs sphinx-build -W --keep-going -b html $(DOCS_DIR) "$(READTHEDOCS_OUTPUT)/html" $(DOCS_SPHINXOPTS)

.PHONY: docs-livehtml
docs-livehtml: $(VENV_FOLDER) ## Rebuild the documentation on changes, with live reload in the browser
	@uv run --group docs sphinx-autobuild --ignore "*.swp" --port 8050 -b html $(DOCS_DIR) "$(DOCS_BUILDDIR)/html" $(DOCS_SPHINXOPTS)

.PHONY: docs-linkcheck
docs-linkcheck: $(VENV_FOLDER) ## Check that all links in the documentation resolve
	@echo "$(GREEN)==> Check documentation links$(RESET)"
	@uv run --group docs sphinx-build -b linkcheck $(DOCS_DIR) "$(DOCS_BUILDDIR)/linkcheck"

.PHONY: docs-vale
docs-vale: $(VENV_FOLDER) ## Check the documentation with Vale
	@echo "$(GREEN)==> Check documentation with Vale$(RESET)"
	@uv run --group docs vale sync
	@uv run --group docs vale --no-wrap $(DOCS_VALEOPTS) $(DOCS_VALEFILES)

.PHONY: docs-generate
docs-generate: $(VENV_FOLDER) ## Regenerate the command line reference
	@echo "$(GREEN)==> Generate the command line reference$(RESET)"
	@uv run --group docs python docs/_generate/cli.py

.PHONY: docs-generate-check
docs-generate-check: $(VENV_FOLDER) ## Fail when the command line reference is out of date
	@echo "$(GREEN)==> Check the command line reference$(RESET)"
	@uv run --group docs python docs/_generate/cli.py --check

.PHONY: docs-check
docs-check: $(VENV_FOLDER) ## Run the commands of the documentation pages and compare their output (PAGE=..., UPDATE=1)
	@echo "$(GREEN)==> Check the commands of the documentation$(RESET)"
	@uv run python docs/_checks/run.py $(if $(UPDATE),--update) $(PAGE)

.PHONY: docs-clean
docs-clean: ## Remove the built documentation
	rm -rf "$(DOCS_BUILDDIR)"

############################################
# Release
############################################
.PHONY: changelog
changelog: $(VENV_FOLDER) ## Display a draft of the changelog
	@echo "🚀 Display the draft for the changelog"
	@uv run towncrier --draft

.PHONY: release
release: $(VENV_FOLDER) ## Release the package with RepoPlone (make release VERSION=2.0.0)
	@echo "🚀 Release package"
	@uv run repoplone release $(VERSION)