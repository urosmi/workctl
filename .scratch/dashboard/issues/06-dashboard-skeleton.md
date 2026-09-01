# `work dashboard` — walking skeleton, packaging, and build pipeline

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §2, §3, §8, §10; `docs/adr/0002-writable-board-via-the-dashboard.md` §1, §3.

## What to build

The end-to-end skeleton for the optional dashboard — the tracer bullet is
`pip install -e .[dashboard] && work dashboard` opening a working page.

- **Extra**: `pip install workctl[dashboard]` pulls `fastapi` + `uvicorn`. A
  bare `pip install workctl` has no web dependencies.
- **Package**: `src/workctl/webui/` — a package the core **never imports**.
  Dependency direction is one way: `webui → core`.
- **Subcommand gating**: `work dashboard` registers only when the extra is
  installed; the bare CLI prints a clear "install workctl[dashboard]" message.
- **Launch**: bind `127.0.0.1` only (**never** `0.0.0.0`); pick the first free
  port from 8787 upward; `--port N` forces one; open the default browser,
  `--no-open` suppresses; one uvicorn worker, single foreground process, Ctrl-C
  stops it — no PID file, no daemon, no auto-restart.
- **Frontend**: a React SPA under `src/workctl/webui/frontend/` (source, not
  packaged), Vite. A build target (`just build-webui`) emits a bundle committed
  to `src/workctl/webui/static/` and shipped in the wheel. `pip install` and CI
  never need node; CI stays `pytest` + `ruff` on Python 3.11–3.13.

The served page can be a trivial placeholder in this slice.

## Acceptance criteria

- [ ] `pip install workctl` has no web dependencies; `pip install workctl[dashboard]` adds fastapi + uvicorn
- [ ] `work dashboard` is absent (with the install hint) unless the extra is installed
- [ ] Server binds `127.0.0.1` only — verified it does not accept off-host connections
- [ ] Port selection starts at 8787 and climbs; `--port` forces; `--no-open` suppresses the browser
- [ ] Ctrl-C stops the single foreground process cleanly; no PID file / daemon / restart
- [ ] `just build-webui` produces the bundle; the committed `static/` bundle is what ships and is served
- [ ] CI stays pytest + ruff on Python 3.11–3.13, no node
- [ ] `core` imports nothing from `webui` (checked, e.g. an import-direction test)

## Blocked by

None - can start immediately.

## Comments

**Implemented (2026-09-01).** `src/workctl/webui/` package (core never imports it —
`tests/test_webui.py::test_core_never_imports_webui_at_module_level`). `dashboard`
extra in `pyproject.toml` pulls `fastapi` + `uvicorn`; `work dashboard`
(`cli.py:cmd_dashboard`) prints the install hint when the extra is absent and
otherwise lazy-imports `webui.server`. `server._free_port` starts at 8787 and
climbs; `--port` forces, `--no-open` skips the browser; single foreground
`uvicorn.run` bound to `127.0.0.1`. React SPA under `webui/frontend/` (Vite);
`make build-webui` emits the bundle committed to `webui/static/` and shipped in
the wheel (`[tool.hatch.build.targets.wheel] exclude` drops `frontend/`). CI
unchanged — `pytest` + `ruff`, no node. Tests in `tests/test_webui.py`.
