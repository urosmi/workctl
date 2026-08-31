import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Overview } from "./Overview.jsx";
import { Area } from "./Area.jsx";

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

  const pushToast = useCallback((text, kind = "info") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((ts) => [...ts, { id, text, kind }]);
    setTimeout(() => setToasts((ts) => ts.filter((t) => t.id !== id)), 4000);
  }, []);

  const areaMatch = path.match(/^\/area\/(.+)$/);

  return (
    <ToastCtx.Provider value={pushToast}>
      <header className="app-header">
        <button className="link" onClick={() => navigate("/")}>
          workctl
        </button>
        {areaMatch && <span className="crumb">/ {decodeURIComponent(areaMatch[1])}</span>}
      </header>
      <main>
        {areaMatch ? (
          <Area name={decodeURIComponent(areaMatch[1])} />
        ) : (
          <Overview />
        )}
      </main>
      <ToastHost toasts={toasts} />
    </ToastCtx.Provider>
  );
}
