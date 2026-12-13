import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { PageBoundary } from "./PageBoundary";
import "@fontsource-variable/archivo/wdth.css"; // tự phục vụ font, CSP chặn Google Fonts

const ChatRoute = lazy(() => import("./ChatRoute"));
const StudioRoot = lazy(() => import("./studio/StudioRoot"));

const root = document.getElementById("root");

if (!root) {
  throw new Error("Frontend root element was not found");
}

// /chat: giao diện trò chuyện gốc. Các đường dẫn khác: giao diện Studio (/, /login, /register, /studio).
createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <PageBoundary><Suspense fallback={<div role="status" style={{ minHeight: "100vh", display: "grid", placeItems: "center", font: "500 15px system-ui, sans-serif", color: "#5b6472", background: "#f5f6f2" }}>Đang mở OrchestrIQ Studio…</div>}>
        <Routes>
          <Route path="/chat/*" element={<ChatRoute />} />
          <Route path="*" element={<StudioRoot />} />
        </Routes>
      </Suspense></PageBoundary>
    </BrowserRouter>
  </StrictMode>,
);
