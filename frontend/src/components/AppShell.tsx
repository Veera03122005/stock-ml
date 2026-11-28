import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  CheckSquare,
  ClipboardList,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  History,
  LogOut,
  Menu,
  Package,
  ShoppingCart,
  Sparkles,
  Store,
  UserCircle,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Role } from "../types";

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  roles: Role[];
  bottom?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/overview", label: "Overview", icon: <BarChart3 className="w-4 h-4" />, roles: ["owner"], bottom: true },
  { to: "/entry", label: "Today's Entry", icon: <ClipboardList className="w-4 h-4" />, roles: ["owner", "manager", "staff"], bottom: true },
  { to: "/imports", label: "Import Sheet", icon: <FileSpreadsheet className="w-4 h-4" />, roles: ["owner", "manager", "staff"] },
  { to: "/my-entries", label: "My Entries", icon: <History className="w-4 h-4" />, roles: ["staff"], bottom: true },
  { to: "/approvals", label: "Approvals", icon: <CheckSquare className="w-4 h-4" />, roles: ["owner", "manager"], bottom: true },
  { to: "/predictions", label: "Predictions", icon: <Sparkles className="w-4 h-4" />, roles: ["owner", "manager"], bottom: true },
  { to: "/orders", label: "Order List", icon: <ShoppingCart className="w-4 h-4" />, roles: ["owner", "manager"], bottom: true },
  { to: "/alerts", label: "Alerts", icon: <Bell className="w-4 h-4" />, roles: ["owner", "manager"] },
  { to: "/items", label: "Items", icon: <Package className="w-4 h-4" />, roles: ["owner"] },
  { to: "/people", label: "People", icon: <Users className="w-4 h-4" />, roles: ["owner", "manager"] },
  { to: "/restaurants", label: "Restaurants", icon: <Store className="w-4 h-4" />, roles: ["owner"] },
  { to: "/history", label: "History", icon: <History className="w-4 h-4" />, roles: ["manager"] },
  { to: "/reports/weekly", label: "Weekly Report", icon: <FileText className="w-4 h-4" />, roles: ["owner"] },
  { to: "/evaluation", label: "Evaluation", icon: <FlaskConical className="w-4 h-4" />, roles: ["owner"] },
  { to: "/profile", label: "Profile", icon: <UserCircle className="w-4 h-4" />, roles: ["owner", "manager", "staff"], bottom: true },
];

export function AppShell() {
  const { user, restaurants, selectedRid, setSelectedRid, selectedRestaurant, logout, mockMode } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [alertCount, setAlertCount] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!user || user.role === "staff" || !selectedRid) {
      setAlertCount(0);
      return;
    }
    const fetchCount = () => {
      api
        .getAlerts(selectedRid)
        .then((res) => setAlertCount(res.count))
        .catch(() => setAlertCount(0));
    };
    fetchCount();
    window.addEventListener("smartstock:alerts-updated", fetchCount);
    return () => window.removeEventListener("smartstock:alerts-updated", fetchCount);
  }, [user, selectedRid, location.pathname]);

  if (!user) return null;

  const allowedNav = NAV_ITEMS.filter((item) => item.roles.includes(user.role)).map((item) => {
    if (item.to === "/people" && user.role === "manager") {
      return { ...item, label: "Staff" };
    }
    return item;
  });

  const bottomNav = allowedNav.filter((i) => i.bottom).slice(0, 4);

  const roleBadgeColor =
    user.role === "owner"
      ? "bg-emerald-100 text-emerald-800 border-emerald-200"
      : user.role === "manager"
      ? "bg-amber-100 text-amber-800 border-amber-200"
      : "bg-sky-100 text-sky-800 border-sky-200";

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col items-center">
      <div className="w-full max-w-[430px] min-h-screen bg-white shadow-sm border-x border-slate-200 flex flex-col relative pb-20">
        {/* Top Header */}
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-3 py-2.5 print:hidden">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                aria-label="Toggle navigation menu"
                onClick={() => setMenuOpen(true)}
                className="p-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-100"
              >
                <Menu className="w-5 h-5" />
              </button>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-sm tracking-tight text-slate-900 truncate">SmartStock AI</span>
                  {mockMode && (
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-purple-100 text-purple-700">
                      MOCK
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-slate-500 truncate">{user.name}</div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              {user.role !== "staff" && (
                <NavLink
                  to="/alerts"
                  title="Alerts"
                  aria-label="Alerts"
                  className="relative p-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-100"
                >
                  <Bell className="w-4 h-4" />
                  {alertCount > 0 && (
                    <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold flex items-center justify-center">
                      {alertCount > 9 ? "9+" : alertCount}
                    </span>
                  )}
                </NavLink>
              )}
              <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${roleBadgeColor}`}>
                {user.role}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Restaurant selector (Owner picks any owned; Manager/Staff shows assigned) */}
          <div className="mt-2">
            {user.role === "owner" ? (
              restaurants.length > 0 ? (
                <div className="flex items-center gap-2">
                  <Store className="w-4 h-4 text-emerald-600 shrink-0" />
                  <select
                    aria-label="Select restaurant"
                    value={selectedRid ?? ""}
                    onChange={(e) => setSelectedRid(Number(e.target.value))}
                    className="w-full text-xs font-medium bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1.5 text-slate-800 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  >
                    {restaurants.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} ({r.city})
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5 flex items-center justify-between">
                  <span>No restaurants yet</span>
                  <NavLink to="/restaurants" className="font-semibold underline">
                    Create one
                  </NavLink>
                </div>
              )
            ) : (
              <div className="flex items-center gap-1.5 text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5">
                <Store className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                <span className="truncate font-medium">
                  {selectedRestaurant ? `${selectedRestaurant.name} (${selectedRestaurant.city})` : "No restaurant assigned"}
                </span>
              </div>
            )}
          </div>
        </header>

        {/* Slide-over role-aware drawer */}
        {menuOpen && (
          <div className="fixed inset-0 z-50 flex justify-center bg-slate-900/40" onClick={() => setMenuOpen(false)}>
            <div
              className="w-full max-w-[430px] flex"
              onClick={(e) => e.stopPropagation()}
            >
              <aside className="w-72 bg-white h-full shadow-xl flex flex-col p-4">
                <div className="flex items-center justify-between pb-3 border-b border-slate-200">
                  <div>
                    <div className="font-bold text-slate-900">SmartStock AI</div>
                    <div className="text-xs text-slate-500 capitalize">{user.role} Workspace</div>
                  </div>
                  <button
                    type="button"
                    aria-label="Close menu"
                    onClick={() => setMenuOpen(false)}
                    className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <nav className="mt-3 flex-1 space-y-1 overflow-y-auto">
                  {allowedNav.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      onClick={() => setMenuOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                          isActive
                            ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                            : "text-slate-700 hover:bg-slate-100"
                        }`
                      }
                    >
                      {item.icon}
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
                </nav>

                <button
                  type="button"
                  onClick={handleLogout}
                  className="mt-4 flex items-center justify-center gap-2 w-full py-2.5 rounded-xl border border-rose-200 text-rose-700 text-sm font-semibold hover:bg-rose-50"
                >
                  <LogOut className="w-4 h-4" />
                  Sign out
                </button>
              </aside>
            </div>
          </div>
        )}

        {/* Main Screen Content */}
        <main className="flex-1 p-3.5 overflow-x-hidden">
          <Outlet />
        </main>

        {/* Bottom Mobile Tab Bar */}
        <nav className="fixed bottom-0 left-1/2 -translate-x-1/2 z-20 w-full max-w-[430px] bg-white border-t border-x border-slate-200 grid grid-cols-4 px-1 py-1.5 print:hidden">
          {bottomNav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-0.5 py-1 rounded-lg text-[11px] font-medium ${
                  isActive ? "text-emerald-700 bg-emerald-50" : "text-slate-500"
                }`
              }
            >
              {item.icon}
              <span className="truncate max-w-[82px]">{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}
