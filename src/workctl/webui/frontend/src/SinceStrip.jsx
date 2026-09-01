import React, { useEffect, useState } from "react";
import { api } from "./api.js";

// "Since last visit" (dashboard-spec.md §6.4). Backed by its own cursor at
// .state/dashboard-seen.json — independent of `work ack` / `work diff`. On the
// first load we read the change list, then advance *only* the dashboard cursor,
// so a reload shows nothing new. Dismiss just hides it for this session.

export function SinceStrip() {
  const [changes, setChanges] = useState(null);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const res = await api.since();
        if (!live) return;
        setChanges(res.changes || []);
        if ((res.changes || []).length > 0) await api.ackSince();
      } catch {
        /* a missing / empty events table is not an error — just no strip */
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  if (dismissed || !changes || changes.length === 0) return null;

  return (
    <div className="since-strip">
      <div className="since-head">
        <strong>Since your last visit</strong>
        <span className="muted">
          {" "}
          — {changes.length} task{changes.length === 1 ? "" : "s"} changed
        </span>
        <button className="link since-x" onClick={() => setDismissed(true)}>
          dismiss
        </button>
      </div>
      <ul className="since-list">
        {changes.map((c) => (
          <li key={c.task_id}>
            <span className="card-id">{c.task_id}</span> {c.title}
            <span className="muted"> — {c.events.join("; ")}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
