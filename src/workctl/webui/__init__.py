"""The optional local dashboard (``docs/dashboard-spec.md``, ADR 0002).

This package is an **additive layer**. Dependency direction is one way:
``webui`` imports ``workctl`` core freely; core never imports ``webui``. Remove
this directory and the CLI is unchanged.

Every mutation shells out to the ``work`` CLI as a subprocess (``webui.work``);
the dashboard never writes markdown or the index itself. Reads query the index
directly — a read is not a write.

Requires the ``dashboard`` extra (``pip install 'workctl[dashboard]'``) for
FastAPI + uvicorn. ``webui.cli`` and ``webui.data`` stay import-light so the
core CLI can probe availability without importing the web stack.
"""
