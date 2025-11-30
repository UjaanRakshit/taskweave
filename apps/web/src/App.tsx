import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "@/auth/AuthContext";
import { Loading } from "@/ui/common";
import { ThemeToggle } from "@/ui/ThemeToggle";
import { AuthPage } from "@/pages/AuthPage";
import { WorkflowListPage } from "@/pages/WorkflowListPage";
import { WorkflowEditorPage } from "@/pages/WorkflowEditorPage";
import { RunListPage } from "@/pages/RunListPage";
import { RunDetailPage } from "@/pages/RunDetailPage";
import { ApiKeysPage } from "@/pages/ApiKeysPage";

function TopBar() {
  const { me, logout } = useAuth();
  return (
    <div className="topbar">
      <span className="brand">TaskWeave</span>
      <nav>
        <NavLink to="/workflows" className={({ isActive }) => (isActive ? "active" : "")}>
          Workflows
        </NavLink>
        <NavLink to="/runs" className={({ isActive }) => (isActive ? "active" : "")}>
          Runs
        </NavLink>
        <NavLink to="/api-keys" className={({ isActive }) => (isActive ? "active" : "")}>
          API Keys
        </NavLink>
      </nav>
      <span className="spacer" />
      <span className="muted mono">{me?.user_id ? "session" : me?.kind}</span>
      <ThemeToggle />
      <button className="ghost" onClick={() => void logout()}>
        Log out
      </button>
    </div>
  );
}

export function App() {
  const { me, loading } = useAuth();

  if (loading) return <Loading label="Starting" />;
  if (!me) return <AuthPage />;

  return (
    <div className="app-shell">
      <TopBar />
      <div className="content">
        <div className="container">
          <Routes>
            <Route path="/workflows" element={<WorkflowListPage />} />
            <Route path="/workflows/:id" element={<WorkflowEditorPage />} />
            <Route path="/runs" element={<RunListPage />} />
            <Route path="/runs/:id" element={<RunDetailPage />} />
            <Route path="/api-keys" element={<ApiKeysPage />} />
            <Route path="*" element={<Navigate to="/workflows" replace />} />
          </Routes>
        </div>
      </div>
    </div>
  );
}
