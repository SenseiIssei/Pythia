import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { translations } from "./scripts/i18n-plugin";
import { studies } from "./scripts/studies-plugin";

// Tauri-friendly Vite config (mirrors Odysync).
export default defineConfig({
  plugins: [translations(), react(), studies()],
  clearScreen: false,
  server: {
    port: 5174,
    strictPort: true,
    // Cargo's build output lives under the same root. Watching it crashes the
    // dev server with EBUSY on Windows whenever `npm run server` rebuilds and
    // holds a .pdb open.
    watch: { ignored: ["**/target/**", "**/src-tauri/target/**"] },
  },
  // Only what the bundle may carry. `TAURI_` would also match build secrets
  // such as TAURI_SIGNING_PRIVATE_KEY; `TAURI_ENV_` is what the Tauri CLI sets
  // for the frontend (platform, arch, debug).
  envPrefix: ["VITE_", "TAURI_ENV_"],
});
