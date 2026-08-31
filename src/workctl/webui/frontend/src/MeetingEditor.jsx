import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { useToast } from "./App.jsx";

const SEED = "## Notes\n\n\n## Actions\n-\n";
const DRAFT_KEY = "workctl.meeting-draft";

function today() {
  return new Date().toISOString().slice(0, 10);
}

function readDraft() {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

// New-meeting-note editor (dashboard-spec.md §6.3). Composes the whole note
// through `work meeting new --body -`; the dashboard never writes the file.
export function MeetingEditor({ onClose, onSaved }) {
  const toast = useToast();
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(today());
  const [area, setArea] = useState("");
  const [people, setPeople] = useState([]); // [{slug, name}]
  const [body, setBody] = useState(SEED);
  const [areas, setAreas] = useState([]);
  const [saving, setSaving] = useState(false);
  const [recovered, setRecovered] = useState(false);
  const draftRef = useRef(null);

  useEffect(() => {
    api.areas().then((r) => setAreas(r.areas)).catch(() => setAreas([]));
    const d = readDraft();
    if (d && (d.title || (d.body && d.body !== SEED) || (d.people || []).length)) {
      draftRef.current = d;
      setRecovered(true);
    }
  }, []);

  // Mirror to localStorage every few seconds while the editor is open.
  useEffect(() => {
    const snapshot = { title, date, area, people, body };
    const t = setInterval(() => {
      try {
        localStorage.setItem(DRAFT_KEY, JSON.stringify(snapshot));
      } catch {
        /* private mode / quota — the draft is a convenience, not load-bearing */
      }
    }, 3000);
    return () => clearInterval(t);
  }, [title, date, area, people, body]);

  const clearDraft = () => {
    try {
      localStorage.removeItem(DRAFT_KEY);
    } catch {
      /* ignore */
    }
  };

  const recover = () => {
    const d = draftRef.current;
    setTitle(d.title || "");
    setDate(d.date || today());
    setArea(d.area || "");
    setPeople(d.people || []);
    setBody(d.body || SEED);
    setRecovered(false);
  };

  const save = async () => {
    if (!title.trim()) {
      toast("give the note a title", "warn");
      return;
    }
    setSaving(true);
    try {
      const res = await api.createMeeting({
        title: title.trim(),
        date,
        area: area || null,
        people: people.map((p) => p.slug),
        body,
      });
      clearDraft();
      onSaved(res.slug);
    } catch (e) {
      toast(e.message, "error");
      setSaving(false);
    }
  };

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <aside className="panel panel-wide" onClick={(e) => e.stopPropagation()}>
        <div className="row-between">
          <h2>New meeting note</h2>
          <button className="link" onClick={onClose}>close</button>
        </div>

        {recovered && (
          <div className="banner">
            An unsaved draft was found.{" "}
            <button className="link" onClick={recover}>recover it</button> ·{" "}
            <button className="link" onClick={() => { clearDraft(); setRecovered(false); }}>discard</button>
          </div>
        )}

        <label>Title</label>
        <input value={title} autoFocus onChange={(e) => setTitle(e.target.value)} />

        <label>Date</label>
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />

        <label>Area</label>
        <select value={area} onChange={(e) => setArea(e.target.value)}>
          <option value="">(general)</option>
          {areas.map((a) => (
            <option key={a.name} value={a.name}>
              {a.name}
            </option>
          ))}
        </select>

        <label>People</label>
        <PeoplePicker people={people} setPeople={setPeople} toast={toast} />

        <label>Body</label>
        <textarea className="note-editor" value={body} onChange={(e) => setBody(e.target.value)} rows={16} />
        <p className="muted">
          Action lines under <code>## Actions</code> use the normal task grammar and default to the
          area&apos;s prefix.
        </p>

        <button className="btn" disabled={saving || !title.trim()} onClick={save}>
          {saving ? "saving…" : "Save"}
        </button>
      </aside>
    </div>
  );
}

function PeoplePicker({ people, setPeople, toast }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!q.trim()) {
      setHits([]);
      return;
    }
    let live = true;
    const t = setTimeout(async () => {
      try {
        const r = await api.people(q);
        if (live) setHits(r.people);
      } catch {
        /* ignore */
      }
    }, 150);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [q]);

  const add = (p) => {
    if (!people.some((x) => x.slug === p.slug)) setPeople([...people, p]);
    setQ("");
    setHits([]);
  };

  const createAndAdd = async () => {
    const slug = q.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
    if (!slug) return;
    setBusy(true);
    try {
      const r = await api.createPerson(slug, q.trim());
      add({ slug: r.person.slug, name: r.person.name });
    } catch (e) {
      toast(e.message, "error");
    } finally {
      setBusy(false);
    }
  };

  const exact = hits.some((h) => h.slug === q.trim().toLowerCase());

  return (
    <div className="people-picker">
      <div className="chips">
        {people.map((p) => (
          <span key={p.slug} className="chip chip-rm" onClick={() => setPeople(people.filter((x) => x.slug !== p.slug))}>
            @{p.slug} ✕
          </span>
        ))}
      </div>
      <input value={q} placeholder="name or alias…" onChange={(e) => setQ(e.target.value)} />
      {q.trim() && (
        <div className="typeahead">
          {hits.map((h) => (
            <button key={h.slug} className="typeahead-row" onClick={() => add(h)}>
              {h.name} <span className="muted">@{h.slug}</span>
            </button>
          ))}
          {!exact && (
            <button className="typeahead-row typeahead-new" disabled={busy} onClick={createAndAdd}>
              {busy ? "creating…" : `Create person «${q.trim()}»`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
