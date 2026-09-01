# Dev tasks. CI needs none of these — it runs `ruff` + `pytest` on Python only.

.PHONY: test lint build-webui

test:
	pytest -q

lint:
	ruff check .

# Rebuild the dashboard SPA and refresh the committed bundle in
# src/workctl/webui/static/ (dashboard-spec.md §2). Needs node; commit the result.
build-webui:
	cd src/workctl/webui/frontend && npm ci && npm run build
	@echo "built -> src/workctl/webui/static/ (commit the change)"
