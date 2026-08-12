.PHONY: install dev test lint clean build docker run help

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
	awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install ARES from source
	pip install -e .

dev: ## Install with development dependencies
	pip install -e ".[dev,ai]"

test: ## Run test suite
	pytest -v --cov=ares --cov-report=term-missing

test-fast: ## Run fast tests only
	pytest -v -m "not slow and not network"

test-slow: ## Run slow/integration tests
	pytest -v -m "slow or network or integration"

lint: ## Run linters
	ruff check src/ares tests/
	ruff format --check src/ares tests/

format: ## Format code
	ruff format src/ares tests/
	ruff check --fix src/ares tests/

typecheck: ## Run type checker
	mypy src/ares

clean: ## Clean build artifacts
	rm -rf build/ dist/ *.egg-info/ .pytest_cache/ .coverage
	rm -rf htmlcov/ .mypy_cache/ .ruff_cache/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

build: clean ## Build distribution packages
	pip install build
	python -m build

docker: ## Build Docker image
	docker build -t ares:latest .

docker-run: ## Run in Docker
	docker run -it --rm \
		-v ~/.ares:/root/.ares \
		-v /var/run/docker.sock:/var/run/docker.sock \
		ares:latest

release: build ## Build and upload to PyPI
	pip install twine
	twine upload dist/*

scan: ## Run a quick scan (example: make scan TARGET=example.com)
	ares scan --target $(TARGET) --quick

report: ## Generate report (example: make report FORMAT=html)
	ares report generate --format $(FORMAT)

workspace: ## List workspaces
	ares workspace list

init: ## Initialize ARES home directory
	ares init
