import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { KindBadge, navigate, useToast } from "./App.jsx";

const STATES = ["Todo", "Doing", "Blocked", "Done"];

export function Overview() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState(null);

  // Opening the dashboard runs a full scan first (dashboard-spec.md §5) — the
  // same write the session-end hook performs.
  const load = useCallback(
    async (withScan) => {
      setBusy(true);
      setError(null);
      try {
        setData(withScan ? await api.scan() : await api.overview());
      } catch (e) {
        setError(e.message);
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  useEffect(() => {
    load(true);
  }, [load]);

  const refresh = async () => {
    await load(true);
    toast("scanned all areas", "info");
  };

  if (error) return <div className="pad error">{error}</div>;
  if (!data) return <div className="pad">loading…</div>;

  return (
    <div className="pad">
      <div className="row-between">
        <h1>Areas</h1>
        <div className="muted">
          <button className="btn" onClick={refresh} disabled={busy}>
            {busy ? "scanning…" : "Refresh"}
          </button>
          {data.last_scan && <span className="ts"> last scan {data.last_scan.slice(0, 19).replace("T", " ")}</span>}
        </div>
      </div>

      <div className="card-grid">
        {data.areas.map((a) => (
          <button
            key={a.name}
            className={`area-card${a.type === "repo" ? " is-repo" : ""}`}
            onClick={() => navigate(`/area/${encodeURIComponent(a.name)}`)}
          >
            <div className="area-card-head">
              <span className="area-title">
                <span className="area-name">{a.name}</span>
                <KindBadge type={a.type} />
              </span>
              <span className="prefix">{a.prefix}</span>
            </div>
            {a.repo_missing && <div className="banner-sm">repo directory missing</div>}
            <div className="counts">
              {STATES.map((s) => (
                <span key={s} className="count">
                  <span className="count-n">{a.counts[s] ?? 0}</span>
                  <span className="count-l">{s}</span>
                </span>
              ))}
            </div>
            <div className="flags">
              {a.overdue > 0 && <span className="flag flag-overdue">{a.overdue} overdue</span>}
              {a.stale > 0 && <span className="flag flag-stale">{a.stale} stale</span>}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
