"""FastAPI app + launcher for ``work dashboard`` (``dashboard-spec.md`` §3, §7).

Imports FastAPI at module load, so it is reachable only with the ``dashboard``
extra installed. The core CLI checks for that before importing this module.
"""

from __future__ import annotations

import re
import socket
import webbrowser
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..parse import CANONICAL_STATUSES
from . import data, since
from .work import WorkError, run_work

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_PORT = 8787


# --- request bodies -----------------------------------------------------------


class StatusIn(BaseModel):
    status: str


class PatchIn(BaseModel):
    title: str | None = None
    due: str | None = None
    clear_due: bool = False
    people: list[str] | None = None
    tags: list[str] | None = None


class NewTaskIn(BaseModel):
    area: str
    title: str


class PromoteIn(BaseModel):
    status: str = "Todo"


class PersonIn(BaseModel):
    slug: str
    name: str


class MeetingIn(BaseModel):
    title: str
    date: str | None = None
    area: str | None = None
    people: list[str] = []
    body: str = ""


# --- helpers -----------------------------------------------------------------


def _conflict() -> HTTPException:
    # 409: `work` aborted because the file changed under it (ADR 0002 decision 2).
    return HTTPException(status_code=409, detail={"reload": True, "message": "changed on disk, reloaded"})


def _run_mutation(vault: Path, *args: str, stdin: str | None = None) -> str:
    try:
        return run_work(vault, *args, stdin=stdin)
    except WorkError as e:
        if e.is_conflict:
            raise _conflict() from e
        raise HTTPException(status_code=400, detail={"reload": False, "message": e.message}) from e


_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _slugify(text: str) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", text.strip().lower())).strip("-")


def _free_meeting_slug(vault: Path, date: str, base: str) -> str:
    """``base``, then ``base-2``, ``base-3``… until ``meetings/<date>-<slug>.md`` is free."""
    mdir = vault / "meetings"
    slug, n = base, 1
    while (mdir / f"{date}-{slug}.md").exists():
        n += 1
        slug = f"{base}-{n}"
    return slug


def _diff_flags(desired: list[str], current: list[str], add: str, rm: str) -> list[str]:
    flags: list[str] = []
    for v in desired:
        if v not in current:
            flags += [add, v]
    for v in current:
        if v not in desired:
            flags += [rm, v]
    return flags


# --- app --------------------------------------------------------------------


def create_app(vault: Path) -> FastAPI:
    app = FastAPI(title="workctl dashboard", docs_url=None, redoc_url=None)

    @app.get("/api/overview")
    def get_overview() -> dict:
        return data.overview(vault)

    @app.post("/api/scan")
    def post_scan() -> dict:
        # Opening the dashboard and pressing Refresh both land here. `work scan`
        # across all areas is itself a write (spec §5) — same as the session-end hook.
        _run_mutation(vault, "scan")
        return data.overview(vault)

    @app.get("/api/area/{name}")
    def get_area(name: str) -> dict:
        try:
            return data.area_detail(vault, name)
        except data.UnknownArea as e:
            raise HTTPException(status_code=404, detail=f"no area {name!r}") from e

    @app.post("/api/task/{task_id}/status")
    def set_status(task_id: str, body: StatusIn) -> dict:
        if body.status not in CANONICAL_STATUSES:
            raise HTTPException(status_code=422, detail=f"status must be one of {CANONICAL_STATUSES}")
        row = data.task_row(vault, task_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"no task {task_id!r}")
        _run_mutation(vault, "set", task_id, "--status", body.status)
        return {"area": data.area_detail(vault, row["area"])}

    @app.patch("/api/task/{task_id}")
    def patch_task(task_id: str, body: PatchIn) -> dict:
        row = data.task_row(vault, task_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"no task {task_id!r}")

        args: list[str] = ["set", task_id]
        if body.title is not None:
            args += ["--title", body.title]
        if body.clear_due:
            args += ["--clear-due"]
        elif body.due is not None:
            args += ["--due", body.due]
        if body.people is not None or body.tags is not None:
            cur_people, cur_tags = data.task_people_tags(vault, task_id)
            if body.people is not None:
                args += _diff_flags(body.people, cur_people, "--add-person", "--rm-person")
            if body.tags is not None:
                args += _diff_flags(body.tags, cur_tags, "--add-tag", "--rm-tag")

        if len(args) > 2:
            _run_mutation(vault, *args)
        return {"area": data.area_detail(vault, row["area"])}

    # --- issue 11: add a task to a column -----------------------------------

    @app.get("/api/areas")
    def get_areas() -> dict:
        return {"areas": data.areas_list(vault)}

    @app.post("/api/task")
    def new_task(body: NewTaskIn) -> dict:
        title = body.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="title must not be empty")
        try:
            data.area_detail(vault, body.area)
        except data.UnknownArea as e:
            raise HTTPException(status_code=404, detail=f"no area {body.area!r}") from e
        _run_mutation(vault, "new", body.area, title)
        return {"area": data.area_detail(vault, body.area)}

    # --- issue 12: promote a meeting action on first drag -----------------

    @app.post("/api/task/{task_id}/promote")
    def promote_task(task_id: str, body: PromoteIn) -> dict:
        if body.status not in CANONICAL_STATUSES:
            raise HTTPException(status_code=422, detail=f"status must be one of {CANONICAL_STATUSES}")
        row = data.task_row(vault, task_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"no task {task_id!r}")
        if not row["source_file"].startswith("meetings/"):
            # Already promoted (or never a meeting action). The board is stale.
            raise HTTPException(
                status_code=409,
                detail={"reload": True, "message": f"{task_id} is already a tracked task"},
            )
        dest = row["area"]
        detail = next((a for a in data.areas_list(vault) if a["name"] == dest), None)
        if detail is None:
            raise HTTPException(
                status_code=400,
                detail={"reload": False, "message": f"area {dest!r} is not registered"},
            )
        if detail["repo_missing"]:
            raise HTTPException(
                status_code=400,
                detail={"reload": False, "message": f"repo for area {dest!r} is missing — restore it first"},
            )
        _run_mutation(vault, "move", task_id, dest)
        if body.status != "Todo":
            _run_mutation(vault, "set", task_id, "--status", body.status)
        return {"area": data.area_detail(vault, dest)}

    # --- issue 13: people type-ahead + inline person create ---------------

    @app.get("/api/people")
    def get_people(q: str = "") -> dict:
        return {"people": data.people_search(vault, q)}

    @app.post("/api/person")
    def new_person(body: PersonIn) -> dict:
        slug = body.slug.strip().lower()
        name = body.name.strip()
        if not _SLUG_RE.match(slug):
            raise HTTPException(status_code=422, detail="slug must be a lowercase slug")
        if not name:
            raise HTTPException(status_code=422, detail="name must not be empty")
        _run_mutation(vault, "person", "add", slug, "--name", name)
        _run_mutation(vault, "scan")
        return {"person": {"slug": slug, "name": name}}

    # --- issue 13: compose a new meeting note ------------------------------

    @app.post("/api/meeting")
    def new_meeting(body: MeetingIn) -> dict:
        title = body.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="title must not be empty")
        base = _slugify(title)
        if not base:
            raise HTTPException(status_code=422, detail="title has no slug-able characters")
        date = body.date or data._today()
        if not _DATE_RE.match(date):
            raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD")
        if body.area and body.area not in {a["name"] for a in data.areas_list(vault)}:
            raise HTTPException(status_code=404, detail=f"no area {body.area!r}")

        slug = _free_meeting_slug(vault, date, base)
        args = ["meeting", "new", slug, "--date", date]
        if body.area:
            args += ["--area", body.area]
        for p in body.people:
            args += ["--person", p]
        args += ["--body", "-"]
        note_body = body.body if body.body.strip() else "## Notes\n\n\n## Actions\n-\n"
        _run_mutation(vault, *args, stdin=note_body)
        _run_mutation(vault, "scan")
        # The note lives at meetings/<date>-<slug>.md; its stem is the id the
        # read-only view (issue 14) addresses it by.
        stem = f"{date}-{slug}"
        return {"slug": stem, "date": date, "meetings": data.meetings_list(vault)}

    # --- issue 14: read-only view of existing meetings -------------------

    @app.get("/api/meetings")
    def get_meetings() -> dict:
        return {"meetings": data.meetings_list(vault)}

    @app.get("/api/meeting/{slug}")
    def get_meeting(slug: str) -> dict:
        try:
            return data.meeting_detail(vault, slug)
        except data.UnknownMeeting as e:
            raise HTTPException(status_code=404, detail=f"no meeting {slug!r}") from e

    @app.delete("/api/meeting/{slug}")
    def delete_meeting(slug: str) -> dict:
        try:
            data.meeting_detail(vault, slug)
        except data.UnknownMeeting as e:
            raise HTTPException(status_code=404, detail=f"no meeting {slug!r}") from e
        # `work meeting rm` moves the note to archive/meetings/ and rescans.
        _run_mutation(vault, "meeting", "rm", slug)
        return {"meetings": data.meetings_list(vault)}

    # --- issue 15: "since last visit" strip ------------------------------

    @app.get("/api/since")
    def get_since() -> dict:
        return since.changes_since(vault)

    @app.post("/api/since/ack")
    def post_since_ack() -> dict:
        return {"cursor": since.ack(vault)}

    _mount_spa(app)
    return app


def _mount_spa(app: FastAPI) -> None:
    """Serve the committed React bundle; fall back to index.html for SPA routes."""
    index = STATIC_DIR / "index.html"
    if (STATIC_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        candidate = (STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and STATIC_DIR.resolve() in candidate.parents:
            return FileResponse(candidate)
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(
            status_code=404,
            detail="dashboard bundle missing — run `make build-webui` (see docs/dashboard-spec.md §2)",
        )


# --- launch ----------------------------------------------------------------


def _free_port(start: int = DEFAULT_PORT, tries: int = 100) -> int:
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"no free port in {start}..{start + tries}")


def launch(vault: Path, *, port: int | None = None, open_browser: bool = True) -> int:
    import uvicorn

    chosen = port or _free_port()
    app = create_app(vault)
    url = f"http://127.0.0.1:{chosen}"
    print(f"  serving {url}  (vault: {vault})")
    if open_browser:
        print("  opening browser… (Ctrl-C to stop)")
        webbrowser.open(url)
    else:
        print("  (Ctrl-C to stop)")
    # 127.0.0.1 only, one worker, foreground. No PID file, no reload (ADR 0002 decision 3).
    uvicorn.run(app, host="127.0.0.1", port=chosen, workers=1, log_level="warning")
    return 0
