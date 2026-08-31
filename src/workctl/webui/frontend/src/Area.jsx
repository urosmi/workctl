import React, { useCallback, useEffect, useState } from "react";
import { api, ApiConflict } from "./api.js";
import { useToast } from "./App.jsx";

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

  if (error) return <div className="pad error">{error}</div>;
  if (!area) return <div className="pad">loading…</div>;

  const readOnly = area.read_only;

  const onDrop = (toCol) => (ev) => {
    ev.preventDefault();
    const id = ev.dataTransfer.getData("text/plain");
    setDrag(null);
    if (!id) return;
    const fromCol = findColumn(area, id);
    if (!fromCol || fromCol === toCol || readOnly) return;

    const snapshot = area;
    setArea(moveCard(area, id, fromCol, toCol)); // optimistic
    settle(api.setStatus(id, toCol), { optimistic: { revert: () => setArea(snapshot) } });
  };

  const selectedCard = selected && findCard(area, selected);

  return (
    <div className="pad area-view">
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
                draggable={!readOnly && !card.from_meeting}
                onDragStart={(e) => {
                  e.dataTransfer.setData("text/plain", card.id);
                  e.dataTransfer.effectAllowed = "move";
                  setDrag({ id: card.id, from: col });
                }}
                onDragEnd={() => setDrag(null)}
                onClick={() => setSelected(card.id)}
              />
            ))}
          </div>
        ))}
      </div>

      {selectedCard && (
        <DetailPanel
          card={selectedCard}
          readOnly={readOnly}
          onClose={() => setSelected(null)}
          onSave={(patch, revert) => settle(api.patchTask(selectedCard.id, patch), { optimistic: { revert } })}
        />
      )}
    </div>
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

function DetailPanel({ card, readOnly, onClose, onSave }) {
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
