import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { navigate } from "./App.jsx";

// Existing meetings are read-only in the dashboard (dashboard-spec.md §6.3, §9).
// Editing a past note is done in your editor; there is no rewrite path here.

export function Meetings() {
  const [meetings, setMeetings] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.meetings().then((r) => setMeetings(r.meetings)).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="pad error">{error}</div>;
  if (!meetings) return <div className="pad">loading…</div>;
  if (meetings.length === 0) return <div className="pad muted">No meeting notes yet. Use ＋ Notes to add one.</div>;

  const byArea = {};
  for (const m of meetings) (byArea[m.area || "general"] ??= []).push(m);

  return (
    <div className="pad">
      <h1>Meetings</h1>
      {Object.keys(byArea)
        .sort()
        .map((area) => (
          <div key={area} className="meeting-group">
            <h2 className="meeting-area">{area}</h2>
            <ul className="meeting-list">
              {byArea[area].map((m) => (
                <li key={m.slug}>
                  <button className="link" onClick={() => navigate(`/meetings/${encodeURIComponent(m.slug)}`)}>
                    {m.date} — {m.title}
                  </button>
                  {m.people.length > 0 && (
                    <span className="meeting-people">
                      {m.people.map((p) => (
                        <span key={p} className="chip">@{p}</span>
                      ))}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
    </div>
  );
}

export function MeetingDetail({ slug }) {
  const [note, setNote] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    setError(null);
    api.meeting(slug).then(setNote).catch((e) => setError(e.message));
  }, [slug]);

  useEffect(() => {
    load();
  }, [load]);

  if (error) return <div className="pad error">{error}</div>;
  if (!note) return <div className="pad">loading…</div>;

  return (
    <div className="pad meeting-detail">
      <div className="row-between">
        <h1>{note.title}</h1>
        <button className="link" onClick={() => navigate("/meetings")}>
          all meetings
        </button>
      </div>
      <div className="muted">
        {note.date}
        {note.area && ` · ${note.area}`}
        {note.people.length > 0 && ` · ${note.people.map((p) => `@${p}`).join(" ")}`}
      </div>

      {note.actions.length > 0 && (
        <>
          <h2 className="section">Actions</h2>
          <ul className="meeting-actions">
            {note.actions.map((a) => (
              <li key={a.id}>
                <span className="card-id">{a.id}</span>
                <span className={`pill pill-${a.status.toLowerCase()}`}>{a.status}</span>
                {a.title}
                {a.due && <span className={a.overdue ? "due overdue" : "due"}> due {a.due}</span>}
              </li>
            ))}
          </ul>
        </>
      )}

      <h2 className="section">Note</h2>
      <pre className="note-body">{note.body}</pre>
      <p className="muted">Read-only. Edit past notes in your own editor, then Refresh.</p>
    </div>
  );
}
