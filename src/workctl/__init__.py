"""workctl — a local-first personal-assistant substrate.

Markdown files are authoritative; the SQLite index is derived and disposable.
The ``work`` CLI keeps the two consistent: it scans ``areas/*/tasks.md``,
``<repo>/.work/tasks.md`` and ``meetings/*.md``, mints stable IDs, resolves
people aliases, and answers read queries (``status``, ``board``, ``stale``,
``who``, ``prep``) straight from the index.
"""

__version__ = "0.1.0"
