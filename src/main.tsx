import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import "./App.css";
import { installTheme } from "./design/theme";
import { loadEngine } from "./engine";
import { App } from "./App";

// Colours first, so the first frame is already in the right theme.
installTheme();

const root = createRoot(document.getElementById("root")!);
loadEngine().then(
  () =>
    root.render(
      <StrictMode>
        <App />
      </StrictMode>
    ),
  () => root.render(<p style={{ padding: 24 }}>Chartaurus could not load all of its files. Please start it again.</p>)
);
