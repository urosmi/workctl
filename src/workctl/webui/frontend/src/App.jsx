import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Overview } from "./Overview.jsx";
import { Area } from "./Area.jsx";
import { Meetings, MeetingDetail } from "./Meetings.jsx";
import { MeetingEditor } from "./MeetingEditor.jsx";
import { SinceStrip } from "./SinceStrip.jsx";

// --- tiny path router --------------------------------------------------------

export function navigate(to) {
  window.history.pushState({}, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function useRoute() {
  const [path, setPath] = useState(window.location.pathname);
  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  return path;
}

// --- toasts -----------------------------------------------------------------

const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);

// --- shared bits -----------------------------------------------------------

// Marks whether an area is backed by a git repo (tasks in `<repo>/.work/tasks.md`)
// or is a standalone vault area (tasks in `areas/<name>/tasks.md`).
export function KindBadge({ type }) {
  const repo = type === "repo";
  return (
    <span
      className={`kind-badge kind-${repo ? "repo" : "area"}`}
      title={
        repo
          ? "Repo area — tasks live in the repo at <repo>/.work/tasks.md"
          : "Standalone area — tasks live in the vault"
      }
    >
      {repo ? "⎇ repo" : "area"}
    </span>
  );
}

function ToastHost({ toasts }) {
  return (
    <div className="toast-host">
      {toasts.map((t) => (
        <div key={t.id} className={`toast toast-${t.kind}`}>
          {t.text}
        </div>
      ))}
    </div>
  );
}

// --- app ------------------------------------------------------------------

export function App() {
  const path = useRoute();
  const [toasts, setToasts] = useState([]);
  const [editorOpen, setEditorOpen] = useState(false);

  const pushToast = useCallback((text, kind = "info") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((ts) => [...ts, { id, text, kind }]);
    setTimeout(() => setToasts((ts) => ts.filter((t) => t.id !== id)), 4000);
  }, []);

  const areaMatch = path.match(/^\/area\/(.+)$/);
  const meetingMatch = path.match(/^\/meetings\/(.+)$/);
  const meetingsList = path === "/meetings";

  let crumb = null;
  if (areaMatch) crumb = decodeURIComponent(areaMatch[1]);
  else if (meetingMatch) crumb = `meetings / ${decodeURIComponent(meetingMatch[1])}`;
  else if (meetingsList) crumb = "meetings";

  return (
    <ToastCtx.Provider value={pushToast}>
      <header className="app-header">
        <button className="link" onClick={() => navigate("/")}>
          workctl
        </button>
        {crumb && <span className="crumb">/ {crumb}</span>}
        <div className="header-actions">
          <button className="link" onClick={() => navigate("/meetings")}>
            Meetings
          </button>
          <button className="btn btn-sm" onClick={() => setEditorOpen(true)}>
            ＋ Notes
          </button>
        </div>
      </header>
      <SinceStrip />
      <main>
        {areaMatch ? (
          <Area name={decodeURIComponent(areaMatch[1])} />
        ) : meetingMatch ? (
          <MeetingDetail slug={decodeURIComponent(meetingMatch[1])} />
        ) : meetingsList ? (
          <Meetings />
        ) : (
          <Overview />
        )}
      </main>
      {editorOpen && (
        <MeetingEditor
          onClose={() => setEditorOpen(false)}
          onSaved={(slug) => {
            setEditorOpen(false);
            pushToast("meeting note saved", "info");
            navigate(`/meetings/${encodeURIComponent(slug)}`);
          }}
        />
      )}
      <ToastHost toasts={toasts} />
    </ToastCtx.Provider>
  );
}
