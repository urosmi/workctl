// Thin fetch wrapper. Every mutating call can come back 409 with {reload:true}
// when `work` aborted on a concurrent external edit (ADR 0002 decision 2); the
// caller catches ApiConflict, toasts, and refetches.

export class ApiConflict extends Error {
  constructor(message) {
    super(message || "changed on disk, reloaded");
    this.name = "ApiConflict";
  }
}

export class ApiError extends Error {}

async function request(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 409) {
    const data = await res.json().catch(() => ({}));
    throw new ApiConflict(data?.detail?.message);
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = data?.detail;
    throw new ApiError(typeof detail === "string" ? detail : detail?.message || res.statusText);
  }
  return res.json();
}

export const api = {
  overview: () => request("GET", "/api/overview"),
  scan: () => request("POST", "/api/scan"),
  areas: () => request("GET", "/api/areas"),
  area: (name) => request("GET", `/api/area/${encodeURIComponent(name)}`),
  setStatus: (id, status) => request("POST", `/api/task/${encodeURIComponent(id)}/status`, { status }),
  patchTask: (id, patch) => request("PATCH", `/api/task/${encodeURIComponent(id)}`, patch),
  addTask: (area, title) => request("POST", "/api/task", { area, title }),
  promote: (id, status) => request("POST", `/api/task/${encodeURIComponent(id)}/promote`, { status }),
  people: (q) => request("GET", `/api/people?q=${encodeURIComponent(q)}`),
  createPerson: (slug, name) => request("POST", "/api/person", { slug, name }),
  meetings: () => request("GET", "/api/meetings"),
  meeting: (slug) => request("GET", `/api/meeting/${encodeURIComponent(slug)}`),
  createMeeting: (payload) => request("POST", "/api/meeting", payload),
  deleteMeeting: (slug) => request("DELETE", `/api/meeting/${encodeURIComponent(slug)}`),
  since: () => request("GET", "/api/since"),
  ackSince: () => request("POST", "/api/since/ack"),
};
