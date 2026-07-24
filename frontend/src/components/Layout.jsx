import Sidebar from "@/components/Sidebar";
import { Outlet, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { useAuth } from "@/context/AuthContext";

const TITLES = {
  "/": "Dashboard",
  "/customers": "Customer List",
  "/agents": "Agent List",
  "/services": "Service List",
  "/receipts": "Receipts",
  "/daily-assigned-service": "Daily Assigned Service",
  "/daily-login-service": "Daily Login Service",
  "/daily-status": "Daily Status",
  "/mis-report": "MIS Report",
  "/reports": "Reports",
  "/payment-types": "Payment Type",
  "/branches": "Branches",
  "/company": "Company Info",
  "/users": "Staff / Users",
  "/role-permissions": "Role Permissions",
};

export default function Layout() {
  const { user } = useAuth();
  const loc = useLocation();
  const title = TITLES[loc.pathname] || "";

  return (
    <div className="min-h-screen flex bg-[color:var(--canvas)]">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 sticky top-0 z-30 bg-white border-b border-slate-200 flex items-center px-6 gap-6">
          <div className="font-display font-bold text-[15px] tracking-tight text-slate-900">
            SHREE SAMARTH CONSULTANCY
          </div>
          <div className="flex-1" />
          <div className="text-xs text-slate-500 hidden sm:block">
            {new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "short", year: "numeric" })}
          </div>
          <div className="text-xs font-semibold text-slate-700 border-l border-slate-200 pl-6">
            {user?.email}
          </div>
        </header>
        <div className="px-6 pt-6 pb-2 flex items-baseline justify-between">
          <h1 className="font-display font-black text-3xl tracking-tight text-slate-900" data-testid="page-title">
            {title}
          </h1>
          <div className="text-xs text-slate-500 font-mono-num">
            Home <span className="mx-1">/</span> <span className="text-slate-700">{title}</span>
          </div>
        </div>
        <main className="flex-1 px-6 py-4">
          <Outlet />
        </main>
        <Toaster richColors position="top-right" />
      </div>
    </div>
  );
}
