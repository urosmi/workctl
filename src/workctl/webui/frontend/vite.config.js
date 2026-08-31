import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built bundle is committed to src/workctl/webui/static/ and shipped in the
// wheel (dashboard-spec.md §2). Absolute `base` so a hard reload on a deep SPA
// route (/area/<name>) still resolves /assets/* to the mount in server.py.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: "../static",
    emptyOutDir: true,
  },
});
