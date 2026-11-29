import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { ServerWakingBanner } from "./components/ServerWakingBanner";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import type { Role } from "./types";

const AlertsPage = lazy(() => import("./pages/AlertsPage").then((m) => ({ default: m.AlertsPage })));
const ApprovalsPage = lazy(() => import("./pages/ApprovalsPage").then((m) => ({ default: m.ApprovalsPage })));
const DailyEntryPage = lazy(() => import("./pages/DailyEntryPage").then((m) => ({ default: m.DailyEntryPage })));
const DevicesPage = lazy(() => import("./pages/DevicesPage").then((m) => ({ default: m.DevicesPage })));
const EvaluationPage = lazy(() => import("./pages/EvaluationPage").then((m) => ({ default: m.EvaluationPage })));
const HistoryPage = lazy(() => import("./pages/HistoryPage").then((m) => ({ default: m.HistoryPage })));
const ImportPage = lazy(() => import("./pages/ImportPage").then((m) => ({ default: m.ImportPage })));
const ItemsPage = lazy(() => import("./pages/ItemsPage").then((m) => ({ default: m.ItemsPage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then((m) => ({ default: m.LoginPage })));
const MyEntriesPage = lazy(() => import("./pages/MyEntriesPage").then((m) => ({ default: m.MyEntriesPage })));
const OrdersPage = lazy(() => import("./pages/OrdersPage").then((m) => ({ default: m.OrdersPage })));
const OverviewPage = lazy(() => import("./pages/OverviewPage").then((m) => ({ default: m.OverviewPage })));
const PeoplePage = lazy(() => import("./pages/PeoplePage").then((m) => ({ default: m.PeoplePage })));
const PredictionsPage = lazy(() => import("./pages/PredictionsPage").then((m) => ({ default: m.PredictionsPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const RegisterPage = lazy(() => import("./pages/RegisterPage").then((m) => ({ default: m.RegisterPage })));
const RestaurantsPage = lazy(() => import("./pages/RestaurantsPage").then((m) => ({ default: m.RestaurantsPage })));
const WeeklyReportPage = lazy(() => import("./pages/WeeklyReportPage").then((m) => ({ default: m.WeeklyReportPage })));

function PageFallback() {
  return <div className="min-h-screen flex items-center justify-center text-sm text-muted bg-bg">Loading...</div>;
}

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
          <ServerWakingBanner />
          <BrowserRouter>
            <Suspense fallback={<PageFallback />}>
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
              path="/devices"
              element={
                <RoleRoute roles={["owner", "manager"]}>
                  <DevicesPage />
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
            </Suspense>
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
