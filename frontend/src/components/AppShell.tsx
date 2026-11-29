import React, { useEffect, useRef, useState } from "react";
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
  Moon,
  Package,
  Scale,
  ShoppingCart,
  Sparkles,
  Store,
  Sun,
  UserCircle,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { Badge } from "./Badge";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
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
  { to: "/devices", label: "Devices", icon: <Scale className="w-4 h-4" />, roles: ["owner", "manager"] },
  { to: "/people", label: "People", icon: <Users className="w-4 h-4" />, roles: ["owner", "manager"] },
  { to: "/restaurants", label: "Restaurants", icon: <Store className="w-4 h-4" />, roles: ["owner"] },
  { to: "/history", label: "History", icon: <History className="w-4 h-4" />, roles: ["manager"] },
  { to: "/reports/weekly", label: "Weekly Report", icon: <FileText className="w-4 h-4" />, roles: ["owner"] },
  { to: "/evaluation", label: "Evaluation", icon: <FlaskConical className="w-4 h-4" />, roles: ["owner"] },
  { to: "/profile", label: "Profile", icon: <UserCircle className="w-4 h-4" />, roles: ["owner", "manager", "staff"], bottom: true },
];

export function AppShell() {
  const { user, restaurants, selectedRid, setSelectedRid, selectedRestaurant, logout, mockMode } = useAuth();
  const { resolvedTheme, toggleTheme } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const [alertCount, setAlertCount] = useState(0);
  const [bellPopKey, setBellPopKey] = useState(0);
  const prevAlertCountRef = useRef(0);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!user || user.role === "staff" || !selectedRid) {
      prevAlertCountRef.current = 0;
      setAlertCount(0);
      return;
    }
    const fetchCount = () => {
      api
        .getAlerts(selectedRid)
        .then((res) => {
          if (res.count > prevAlertCountRef.current) {
            setBellPopKey((k) => k + 1);
          }
          prevAlertCountRef.current = res.count;
          setAlertCount(res.count);
        })
        .catch(() => {
          prevAlertCountRef.current = 0;
          setAlertCount(0);
        });
    };
    fetchCount();
    window.addEventListener("smartstock:alerts-updated", fetchCount);
    return () => window.removeEventListener("smartstock:alerts-updated", fetchCount);
  }, [user, selectedRid, location.pathname]);

  if (!user) return null;

  const allowedNav = NAV_ITEMS.filter((item) => {
    if (!item.roles.includes(user.role)) return false;
    if (item.to === "/devices" && selectedRestaurant?.entry_mode !== "sensor") return false;
    return true;
  }).map((item) => {
    if (item.to === "/people" && user.role === "manager") {
      return { ...item, label: "Staff" };
    }
    return item;
  });

  const bottomNav = allowedNav.filter((i) => i.bottom).slice(0, 4);
  const activeBottomIdx = bottomNav.findIndex((i) => location.pathname === i.to || location.pathname.startsWith(`${i.to}/`));

  const roleTone = user.role === "owner" ? "brand" : user.role === "manager" ? "warn" : "info";

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-bg text-text flex flex-col items-center">
      <div className="w-full max-w-[430px] min-h-screen bg-bg border-x border-line flex flex-col relative pb-24">
        {/* Top Header */}
        <header className="sticky top-0 z-30 bg-card/95 backdrop-blur border-b border-line px-3.5 py-2.5 print:hidden">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                aria-label="Toggle navigation menu"
                onClick={() => setMenuOpen(true)}
                className="p-2 rounded-ctl border border-line text-text hover:bg-bg min-h-[38px] min-w-[38px] flex items-center justify-center"
              >
                <Menu className="w-4 h-4" />
              </button>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold text-[15px] tracking-tight text-text truncate">SmartStock AI</span>
                  {mockMode && <Badge tone="info">MOCK</Badge>}
                </div>
                <div className="text-[11px] text-muted truncate">{user.name}</div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={resolvedTheme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                title={resolvedTheme === "dark" ? "Light mode" : "Dark mode"}
                className="p-2 rounded-ctl border border-line text-text hover:bg-bg min-h-[36px] min-w-[36px] flex items-center justify-center"
              >
                {resolvedTheme === "dark" ? <Sun className="w-4 h-4 text-warn" /> : <Moon className="w-4 h-4 text-muted" />}
              </button>

              {user.role !== "staff" && (
                <NavLink
                  to="/alerts"
                  title="Alerts"
                  aria-label="Alerts"
                  className="ss-pressable relative p-2 rounded-ctl border border-line text-text hover:bg-bg min-h-[36px] min-w-[36px] flex items-center justify-center"
                >
                  <Bell className="w-4 h-4" />
                  {alertCount > 0 && (
                    <span
                      key={bellPopKey}
                      className="ss-pop absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-pill bg-bad text-on-brand text-[10px] font-bold flex items-center justify-center"
                    >
                      {alertCount > 9 ? "9+" : alertCount}
                    </span>
                  )}
                </NavLink>
              )}

              <Badge tone={roleTone}>{user.role}</Badge>

              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                aria-label="Sign out"
                className="p-2 rounded-ctl text-muted hover:text-bad hover:bg-bad-bg min-h-[36px] min-w-[36px] flex items-center justify-center"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Restaurant selector */}
          <div className="mt-2">
            {user.role === "owner" ? (
              restaurants.length > 0 ? (
                <div className="flex items-center gap-2">
                  <Store className="w-4 h-4 text-brand shrink-0" />
                  <select
                    aria-label="Select restaurant"
                    value={selectedRid ?? ""}
                    onChange={(e) => setSelectedRid(Number(e.target.value))}
                    className="ss-input w-full text-xs font-medium py-1.5"
                  >
                    {restaurants.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} ({r.city})
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="text-xs text-warn bg-warn-bg border border-warn/25 rounded-ctl px-3 py-2 flex items-center justify-between">
                  <span>No restaurants yet</span>
                  <NavLink to="/restaurants" className="font-semibold underline">
                    Create one
                  </NavLink>
                </div>
              )
            ) : (
              <div className="flex items-center gap-1.5 text-xs text-muted bg-bg border border-line rounded-ctl px-3 py-2">
                <Store className="w-3.5 h-3.5 text-brand shrink-0" />
                <span className="truncate font-medium text-text">
                  {selectedRestaurant ? `${selectedRestaurant.name} (${selectedRestaurant.city})` : "No restaurant assigned"}
                </span>
              </div>
            )}
          </div>
        </header>

        {/* Slide-over drawer */}
        {menuOpen && (
          <div className="fixed inset-0 z-50 flex justify-center bg-text/30 backdrop-blur-[1px]" onClick={() => setMenuOpen(false)}>
            <div className="w-full max-w-[430px] flex" onClick={(e) => e.stopPropagation()}>
              <aside className="w-72 bg-card border-r border-line h-full shadow-card flex flex-col p-4">
                <div className="flex items-center justify-between pb-3 border-b border-line">
                  <div>
                    <div className="font-semibold text-[15px] text-text">SmartStock AI</div>
                    <div className="text-xs text-muted capitalize">{user.role} Workspace</div>
                  </div>
                  <button
                    type="button"
                    aria-label="Close menu"
                    onClick={() => setMenuOpen(false)}
                    className="p-2 rounded-ctl text-muted hover:bg-bg"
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
                        `ss-pressable flex items-center gap-2.5 px-3 min-h-[42px] rounded-ctl text-sm font-medium ${
                          isActive
                            ? "bg-brand-soft text-brand font-semibold"
                            : "text-text hover:bg-bg"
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
                  className="ss-btn mt-4 w-full border border-bad/30 bg-bad-bg text-bad text-sm"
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

        {/* Bottom Mobile Tab Bar with sliding active indicator */}
        <nav
          aria-label="Bottom navigation"
          style={{ paddingBottom: "max(6px, env(safe-area-inset-bottom))" }}
          className="fixed bottom-0 left-1/2 -translate-x-1/2 z-20 w-full max-w-[430px] bg-card border-t border-x border-line px-1 pt-1 print:hidden"
        >
          <div className="relative grid grid-cols-4">
            {activeBottomIdx >= 0 && (
              <div
                aria-hidden="true"
                style={{
                  width: `${100 / Math.max(1, bottomNav.length)}%`,
                  transform: `translateX(${activeBottomIdx * 100}%)`,
                  transition: "transform var(--dur-fast) var(--ease-out)",
                }}
                className="pointer-events-none absolute top-0 left-0 h-0.5 flex justify-center"
              >
                <span className="w-10 h-full rounded-pill bg-brand" />
              </div>
            )}
            {bottomNav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `ss-pressable flex flex-col items-center justify-center gap-0.5 py-1.5 rounded-ctl text-[11px] font-medium ${
                    isActive ? "text-brand font-semibold" : "text-muted"
                  }`
                }
              >
                {item.icon}
                <span className="truncate max-w-[82px]">{item.label}</span>
              </NavLink>
            ))}
          </div>
        </nav>
      </div>
    </div>
  );
}
