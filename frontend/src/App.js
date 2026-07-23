import "@/App.css";
import "@/index.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import Layout from "@/components/Layout";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import Customers from "@/pages/Customers";
import { Agents, Services, PaymentTypes, DailyStatus, Branches } from "@/pages/ResourcePages";
import Receipts from "@/pages/Receipts";
import MISReport from "@/pages/MISReport";
import Reports from "@/pages/Reports";
import ReceiptView from "@/pages/ReceiptView";
import { DailyAssignedService, DailyLoginService } from "@/pages/AssignedService";
import Company from "@/pages/Company";
import Users from "@/pages/Users";
import RolePermissions from "@/pages/RolePermissions";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-400">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function AdminOnly({ children }) {
  const { user } = useAuth();
  if (user?.role !== "admin") return <Navigate to="/" replace />;
  return children;
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/receipt/:id" element={<ReceiptView />} />
          <Route
            path="/"
            element={
              <Protected>
                <Layout />
              </Protected>
            }
          >
            <Route index element={<Dashboard />} />
            <Route path="customers" element={<Customers />} />
            <Route path="agents" element={<Agents />} />
            <Route path="services" element={<Services />} />
            <Route path="receipts" element={<Receipts />} />
            <Route path="daily-assigned-service" element={<DailyAssignedService />} />
            <Route path="daily-login-service" element={<DailyLoginService />} />
            <Route path="daily-status" element={<DailyStatus />} />
            <Route path="mis-report" element={<MISReport />} />
            <Route path="reports" element={<Reports />} />
            <Route path="payment-types" element={<PaymentTypes />} />
            <Route path="branches" element={<AdminOnly><Branches /></AdminOnly>} />
            <Route path="company" element={<AdminOnly><Company /></AdminOnly>} />
            <Route path="users" element={<AdminOnly><Users /></AdminOnly>} />
            <Route path="role-permissions" element={<AdminOnly><RolePermissions /></AdminOnly>} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
