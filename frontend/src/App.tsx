import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { AlertsPage } from "./pages/AlertsPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { DailyEntryPage } from "./pages/DailyEntryPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ImportPage } from "./pages/ImportPage";
import { ItemsPage } from "./pages/ItemsPage";
import { LoginPage } from "./pages/LoginPage";
import { MyEntriesPage } from "./pages/MyEntriesPage";
import { OrdersPage } from "./pages/OrdersPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PeoplePage } from "./pages/PeoplePage";
import { PredictionsPage } from "./pages/PredictionsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RegisterPage } from "./pages/RegisterPage";
import { RestaurantsPage } from "./pages/RestaurantsPage";
import { WeeklyReportPage } from "./pages/WeeklyReportPage";
import type { Role } from "./types";

function RoleRoute({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) {
    const fallback = user.role === "owner" ? "/overview" : user.role === "manager" ? "/predictions" : "/entry";
    return <Navigate to={fallback} replace />;
  }
  return <>{children}</>;
}

function ProtectedRoutes() {
  const { ready, user } = useAuth();
  if (!ready) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-muted bg-bg">Loading...</div>;
  }
  if (!user) return <Navigate to="/login" replace />;
  return <AppShell />;
}

function DefaultRedirect() {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "owner") return <Navigate to="/overview" replace />;
  if (user.role === "manager") return <Navigate to="/predictions" replace />;
  return <Navigate to="/entry" replace />;
}

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route element={<ProtectedRoutes />}>
            <Route index element={<DefaultRedirect />} />
            <Route
              path="/overview"
              element={
                <RoleRoute roles={["owner"]}>
                  <OverviewPage />
                </RoleRoute>
              }
            />
            <Route
              path="/entry"
              element={
                <RoleRoute roles={["owner", "manager", "staff"]}>
                  <DailyEntryPage />
                </RoleRoute>
              }
            />
            <Route
              path="/imports"
              element={
                <RoleRoute roles={["owner", "manager", "staff"]}>
                  <ImportPage />
                </RoleRoute>
              }
            />
            <Route
              path="/my-entries"
              element={
                <RoleRoute roles={["staff"]}>
                  <MyEntriesPage />
                </RoleRoute>
              }
            />
            <Route
              path="/approvals"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <ApprovalsPage />
                </RoleRoute>
              }
            />
            <Route
              path="/predictions"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <PredictionsPage />
                </RoleRoute>
              }
            />
            <Route
              path="/orders"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <OrdersPage />
                </RoleRoute>
              }
            />
            <Route
              path="/alerts"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <AlertsPage />
                </RoleRoute>
              }
            />
            <Route
              path="/items"
              element={
                <RoleRoute roles={["owner"]}>
                  <ItemsPage />
                </RoleRoute>
              }
            />
            <Route
              path="/people"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <PeoplePage />
                </RoleRoute>
              }
            />
            <Route
              path="/restaurants"
              element={
                <RoleRoute roles={["owner"]}>
                  <RestaurantsPage />
                </RoleRoute>
              }
            />
            <Route
              path="/history"
              element={
                <RoleRoute roles={["manager"]}>
                  <HistoryPage />
                </RoleRoute>
              }
            />
            <Route
              path="/evaluation"
              element={
                <RoleRoute roles={["owner"]}>
                  <EvaluationPage />
                </RoleRoute>
              }
            />
            <Route
              path="/reports/weekly"
              element={
                <RoleRoute roles={["owner"]}>
                  <WeeklyReportPage />
                </RoleRoute>
              }
            />
            <Route path="/profile" element={<ProfilePage />} />
          </Route>
          <Route path="*" element={<DefaultRedirect />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
