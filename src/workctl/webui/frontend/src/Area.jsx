import React, { useCallback, useEffect, useState } from "react";
import { api, ApiConflict } from "./api.js";
import { KindBadge, navigate, useToast } from "./App.jsx";

const COLUMNS = ["Todo", "Doing", "Blocked", "Done"];

export function Area({ name }) {
  const toast = useToast();
  const [area, setArea] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null); // task id
  const [drag, setDrag] = useState(null); // {id, from}

  const load = useCallback(async () => {
    setError(null);
    try {
      setArea(await api.area(name));
    } catch (e) {
      setError(e.message);
    }
  }, [name]);

  useEffect(() => {
    load();
  }, [load]);

  // Turn any mutation result / failure into fresh state (dashboard-spec.md §4).
  const settle = useCallback(
    async (promise, { optimistic } = {}) => {
      try {
        const res = await promise;
        if (res?.area) setArea(res.area);
        else await load();
      } catch (e) {
        if (e instanceof ApiConflict) toast(e.message, "warn");
        else toast(e.message, "error");
        if (optimistic) optimistic.revert();
        await load();
      }
    },
    [load, toast],
  );

  const backBtn = (
    <button className="link back-link" onClick={() => navigate("/")}>
      ← Overview
    </button>
  );

  if (error)
    return (
      <div className="pad">
        {backBtn}
        <div className="error">{error}</div>
      </div>
    );
  if (!area)
    return (
      <div className="pad">
        {backBtn}
        <div>loading…</div>
      </div>
    );

  const readOnly = area.read_only;

  const onDrop = (toCol) => (ev) => {
    ev.preventDefault();
    const id = ev.dataTransfer.getData("text/plain");
    setDrag(null);
    if (!id) return;
    const fromCol = findColumn(area, id);
    if (!fromCol || fromCol === toCol || readOnly) return;

    const card = findCard(area, id);
    const snapshot = area;
    setArea(moveCard(area, id, fromCol, toCol)); // optimistic
    // First drag of a meeting action promotes it (work move) then applies the
    // drop (work set --status) — dashboard-spec.md §6.2, issue 12.
    const call = card?.from_meeting ? api.promote(id, toCol) : api.setStatus(id, toCol);
    settle(call, { optimistic: { revert: () => setArea(snapshot) } });
  };

  const addTask = (title) =>
    settle(api.addTask(name, title));

  const selectedCard = selected && findCard(area, selected);

  return (
    <div className="pad area-view">
      {backBtn}
      <div className="area-head">
        <h1>{area.area}</h1>
        <KindBadge type={area.type} />
        <span className="prefix">{area.prefix}</span>
      </div>
      {readOnly && (
        <div className="banner">
          This area&apos;s repo directory is missing — read-only. Restore the repo, then Refresh.
        </div>
      )}
      <div className="board">
        {COLUMNS.map((col) => (
          <div
            key={col}
            className={`column${drag && drag.from !== col && !readOnly ? " column-target" : ""}`}
            onDragOver={(e) => !readOnly && e.preventDefault()}
            onDrop={onDrop(col)}
          >
            <div className="column-head">
              {col} <span className="col-n">{area.columns[col].length}</span>
            </div>
            {area.columns[col].map((card) => (
              <Card
                key={card.id}
                card={card}
                draggable={!readOnly}
                onDragStart={(e) => {
                  e.dataTransfer.setData("text/plain", card.id);
                  e.dataTransfer.effectAllowed = "move";
                  setDrag({ id: card.id, from: col });
                }}
                onDragEnd={() => setDrag(null)}
                onClick={() => setSelected(card.id)}
              />
            ))}
            {col === "Todo" && !readOnly && <AddTask onAdd={addTask} />}
          </div>
        ))}
      </div>

      {selectedCard && (
        <DetailPanel
          card={selectedCard}
          readOnly={readOnly || !!selectedCard.from_meeting}
          hint={selectedCard.from_meeting ? "Drag this card to promote it before editing fields." : null}
          onClose={() => setSelected(null)}
          onSave={(patch, revert) => settle(api.patchTask(selectedCard.id, patch), { optimistic: { revert } })}
        />
      )}
    </div>
  );
}

function AddTask({ onAdd }) {
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");

  const submit = (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    onAdd(title.trim());
    setTitle("");
    setOpen(false);
  };

  if (!open)
    return (
      <button className="add-task" onClick={() => setOpen(true)}>
        ＋ Add task
      </button>
    );

  return (
    <form className="add-task-form" onSubmit={submit}>
      <input
        autoFocus
        value={title}
        placeholder="task title…"
        onChange={(e) => setTitle(e.target.value)}
        onBlur={() => !title.trim() && setOpen(false)}
      />
      <button className="btn btn-sm" type="submit" disabled={!title.trim()}>
        add
      </button>
    </form>
  );
}

function Card({ card, ...handlers }) {
  return (
    <div className="card" {...handlers}>
      <div className="card-top">
        <span className="card-id">{card.id}</span>
        {card.stale != null && <span className="badge badge-stale">stale {card.stale}d</span>}
        {card.from_meeting && <span className="badge badge-from">from: {card.from_meeting}</span>}
      </div>
      <div className="card-title">{card.title}</div>
      <div className="card-meta">
        {card.due && <span className={card.overdue ? "due overdue" : "due"}>due {card.due}</span>}
        {card.people.map((p) => (
          <span key={p} className="chip">@{p}</span>
        ))}
        {card.tags.map((t) => (
          <span key={t} className="tag">+{t}</span>
        ))}
      </div>
    </div>
  );
}

function DetailPanel({ card, readOnly, hint, onClose, onSave }) {
  const [title, setTitle] = useState(card.title);
  const [due, setDue] = useState(card.due || "");
  const [people, setPeople] = useState(card.people.join(", "));
  const [tags, setTags] = useState(card.tags.join(", "));

  useEffect(() => {
    setTitle(card.title);
    setDue(card.due || "");
    setPeople(card.people.join(", "));
    setTags(card.tags.join(", "));
  }, [card]);

  const list = (s) => s.split(/[,\s]+/).map((x) => x.trim()).filter(Boolean);
  const dirty =
    title !== card.title ||
    (due || "") !== (card.due || "") ||
    list(people).join(",") !== card.people.join(",") ||
    list(tags).join(",") !== card.tags.join(",");

  const save = () => {
    const patch = {};
    if (title !== card.title) patch.title = title;
    if ((due || "") !== (card.due || "")) {
      if (due) patch.due = due;
      else patch.clear_due = true;
    }
    patch.people = list(people);
    patch.tags = list(tags);
    onSave(patch);
    onClose();
  };

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <aside className="panel" onClick={(e) => e.stopPropagation()}>
        <div className="row-between">
          <h2>{card.id}</h2>
          <button className="link" onClick={onClose}>close</button>
        </div>

        {hint && <div className="banner">{hint}</div>}

        <label>Title</label>
        <input value={title} disabled={readOnly} onChange={(e) => setTitle(e.target.value)} />

        <label>Due</label>
        <div className="row">
          <input type="date" value={due} disabled={readOnly} onChange={(e) => setDue(e.target.value)} />
          {due && !readOnly && (
            <button className="link" onClick={() => setDue("")}>clear</button>
          )}
        </div>

        <label>People (space or comma separated slugs)</label>
        <input value={people} disabled={readOnly} onChange={(e) => setPeople(e.target.value)} />

        <label>Tags</label>
        <input value={tags} disabled={readOnly} onChange={(e) => setTags(e.target.value)} />

        {!readOnly && (
          <button className="btn" disabled={!dirty} onClick={save}>
            Save
          </button>
        )}

        <hr />
        <div className="ro-block">
          <label>Status</label>
          <div>{card.status}</div>
          <label>Body</label>
          <pre>{card.body || "—"}</pre>
          {card.note_path && (
            <>
              <label>Note</label>
              <div className="mono">{card.note_path}</div>
            </>
          )}
          <label>Source file</label>
          <div className="mono">{card.source_file}</div>
        </div>
      </aside>
    </div>
  );
}

// --- helpers on the area payload -------------------------------------------

function findColumn(area, id) {
  for (const col of COLUMNS) if (area.columns[col].some((c) => c.id === id)) return col;
  return null;
}
function findCard(area, id) {
  for (const col of COLUMNS) {
    const hit = area.columns[col].find((c) => c.id === id);
    if (hit) return hit;
  }
  return null;
}
function moveCard(area, id, from, to) {
  const card = area.columns[from].find((c) => c.id === id);
  if (!card) return area;
  return {
    ...area,
    columns: {
      ...area.columns,
      [from]: area.columns[from].filter((c) => c.id !== id),
      [to]: [...area.columns[to], { ...card, status: to }].sort((a, b) => (a.id < b.id ? -1 : 1)),
    },
  };
}
