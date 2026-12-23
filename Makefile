PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

.PHONY: help dev config lint fmt test cov check run ui bot demo clean ui-test

help:
	@grep -E '^[a-z]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

$(VENV)/pyvenv.cfg: pyproject.toml  # новые зависимости доставляются и в старое окружение
	test -x $(BIN)/python || $(PY) -m venv $(VENV)
	$(BIN)/pip install -q -U pip
	$(BIN)/pip install -q -e ".[dev]"
	@touch $@

dev: $(VENV)/pyvenv.cfg  ## собрать окружение и поставить dev-зависимости

config: config.example.yaml  ## создать локальный config.yaml
	@test -e config.yaml || cp config.example.yaml config.yaml
	@echo "config.yaml готов — правь searches под себя"

lint: dev  ## ruff, pyflakes и mypy
	$(BIN)/ruff check .
	$(BIN)/pyflakes src tests
	$(BIN)/mypy src/lotvizor

fmt: dev  ## форматирование и автофиксы
	$(BIN)/ruff format .
	$(BIN)/ruff check --fix .

test: dev  ## юнит-тесты
	$(BIN)/pytest

cov: dev  ## тесты с покрытием
	$(BIN)/pytest --cov --cov-report=term-missing

ui-test: dev  ## страница в jsdom с подставными площадками (нужен Node.js)
	cd tests/ui && npm ci --silent
	$(BIN)/python -m tests.ui.serve 8811 & pid=$$!; sleep 3; \
	  node tests/ui/smoke.mjs 8811; code=$$?; kill $$pid; exit $$code

check: lint test  ## то же, что гоняет CI

run: dev config  ## разовый прогон по config.yaml
	$(BIN)/lotvizor config.yaml once

ui: dev config  ## веб-приложение на 127.0.0.1:8765
	$(BIN)/lotvizor config.yaml ui --no-browser --port 8765

bot: dev config  ## Telegram-бот, токен из .env
	$(BIN)/lotvizor config.yaml bot

demo: dev  ## конвейер на фикстурах, без сети
	$(BIN)/lotvizor config.example.yaml demo

clean:  ## снести окружение и кэши
	rm -rf $(VENV) .pytest_cache .ruff_cache .coverage
