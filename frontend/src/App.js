import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster, toast } from "sonner";
import { createContext, useContext, useState, useEffect, useMemo, useRef } from "react";
import axios from "axios";
import { hasPermission, hasAnyPermission } from "./utils/permissions";

// Pages
import Login from "./pages/Login";
import Register from "./pages/Register";
import ForgotPassword from "./pages/ForgotPassword";
import AdminDashboard from "./pages/admin/Dashboard";
import AdminOperators from "./pages/admin/Operators";
import AdminSaaSPlans from "./pages/admin/SaaSPlans";
import AdminAuditLogs from "./pages/admin/AuditLogs";
import AdminSettings from "./pages/admin/Settings";
import AdminReports from "./pages/admin/Reports";
import OperatorDashboard from "./pages/operator/Dashboard";
import OperatorSubscribers from "./pages/operator/Subscribers";
import OperatorPlans from "./pages/operator/Plans";
import OperatorInvoices from "./pages/operator/Invoices";
import OperatorPayments from "./pages/operator/Payments";
import OperatorExpenses from "./pages/operator/Expenses";
import OperatorStaff from "./pages/operator/Staff";
import OperatorReports from "./pages/operator/Reports";
import OperatorSettings from "./pages/operator/Settings";
import OperatorSubscription from "./pages/operator/Subscription";
import OperatorAnnouncements from "./pages/operator/Announcements";
import SubscriberLedgerPage from "./pages/operator/SubscriberLedgerPage";
import AdminBackup from "./pages/admin/Backup";
import OperatorAuditLogs from "./pages/operator/AuditLogs";
import AdminDiscountCodes from "./pages/admin/DiscountCodes";
import AdminWhatsAppTemplates from "./pages/admin/WhatsAppTemplates";
import AdminWhatsAppStats from "./pages/admin/WhatsAppStats";
import AdminErrorLogs from "./pages/admin/ErrorLogs";
import AdminLandingPage from "./pages/admin/LandingPage";
import AdminWallets from "./pages/admin/Wallets";
import AdminSupport from "./pages/admin/Support";
import OperatorWallet from "./pages/operator/Wallet";
import OperatorSupport from "./pages/operator/Support";
import OperatorWhatsAppStats from "./pages/operator/WhatsAppStats";
import PublicInvoice from "./pages/PublicInvoice";

// Theme Context
import { ThemeProvider } from "./contexts/ThemeContext";
import { clearBrowserCache } from "./lib/browserCache";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "";
export const API = `${BACKEND_URL}/api`;

// Auth Context
const AuthContext = createContext(null);

export const useAuth = () => useContext(AuthContext);

const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [features, setFeatures] = useState({});
  const FEATURES_STALE_MS = 5 * 60 * 1000;
  const featuresCacheRef = useRef({ key: "", fetchedAt: 0, data: {} });
  const loggingOutRef = useRef(false);

  const loadFeatures = async (role, operatorId = null, { force = false } = {}) => {
    if (role === "operator" || role === "staff") {
      const cacheKey = `${role}:${operatorId || ""}`;
      const cached = featuresCacheRef.current;
      if (
        !force &&
        cached.key === cacheKey &&
        Date.now() - cached.fetchedAt < FEATURES_STALE_MS
      ) {
        setFeatures(cached.data);
        return cached.data;
      }
      try {
        const res = await axios.get(`${API}/operator/features`, {
          withCredentials: true
        });
        const data = res.data || {};
        featuresCacheRef.current = { key: cacheKey, fetchedAt: Date.now(), data };
        setFeatures(data);
        return data;
      } catch {
        setFeatures({});
        return {};
      }
    } else {
      featuresCacheRef.current = { key: "", fetchedAt: 0, data: {} };
      setFeatures({});
      return {};
    }
  };

  const refreshCurrentUser = async ({ forceFeatures = false } = {}) => {
    try {
      const response = await axios.get(`${API}/auth/me`, {
        withCredentials: true  // Send cookies with request
      });
      setUser(response.data);
      await loadFeatures(response.data.role, response.data.operator_id, { force: forceFeatures });
      return response.data;
    } catch (error) {
      setUser(null);
      return null;
    }
  };

  useEffect(() => {
    const initAuth = async () => {
      try {
        await refreshCurrentUser();
      } catch (error) {
        // No valid session
      }
      setLoading(false);
    };
    initAuth();
  }, []);

  const login = async (email, password) => {
    const response = await axios.post(
      `${API}/auth/login`, 
      { email, password },
      { withCredentials: true }  // Allow cookies to be set
    );
    const { user: userData } = response.data;
    loggingOutRef.current = false;
    featuresCacheRef.current = { key: "", fetchedAt: 0, data: {} };
    await clearBrowserCache();
    setUser(userData);
    await loadFeatures(userData.role, userData.operator_id, { force: true });
    return userData;
  };

  const register = async (data) => {
    const response = await axios.post(
      `${API}/auth/register`, 
      data,
      { withCredentials: true }
    );
    const { user: userData } = response.data;
    loggingOutRef.current = false;
    featuresCacheRef.current = { key: "", fetchedAt: 0, data: {} };
    await clearBrowserCache();
    setUser(userData);
    await loadFeatures(userData.role, userData.operator_id, { force: true });
    return userData;
  };

  const logout = async () => {
    try {
      await axios.post(
        `${API}/auth/logout`,
        {},
        { withCredentials: true }
      );
    } catch (error) {
      // Ignore errors on logout
    }
    featuresCacheRef.current = { key: "", fetchedAt: 0, data: {} };
    setUser(null);
    setFeatures({});
  };

  // Create axios instance with credentials and 401 session-expiry handler
  const authAxios = useMemo(() => {
    const instance = axios.create({
      baseURL: API,
      withCredentials: true  // Always send cookies
    });

    instance.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response?.status === 401 && user && !loggingOutRef.current) {
          loggingOutRef.current = true;
          toast.error("Session expired. Please log in again.");
          logout().finally(() => {
            loggingOutRef.current = false;
          });
        }
        return Promise.reject(error);
      }
    );

    return instance;
  }, [user]);

  const contextValue = useMemo(
    () => ({ 
      user, 
      loading, 
      login, 
      register, 
      logout, 
      authAxios, 
      features, 
      refreshCurrentUser, 
      clearBrowserCache 
    }),
    [user, loading, features, authAxios]
  );

  return (
    <AuthContext.Provider value={contextValue}>
      {children}
    </AuthContext.Provider>
  );
};

// Protected Route Component
const ProtectedRoute = ({ children, allowedRoles, requiredPermission, anyPermissions }) => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    if (user.role === "admin") {
      return <Navigate to="/admin" replace />;
    }
    return <Navigate to="/operator" replace />;
  }

  if (user.role === "staff") {
    if (requiredPermission && !hasPermission(user, requiredPermission)) {
      return <Navigate to="/operator" replace />;
    }
    if (anyPermissions && !hasAnyPermission(user, anyPermissions)) {
      return <Navigate to="/operator" replace />;
    }
  }

  return children;
};

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Toaster position="top-right" richColors closeButton />
        <Routes>
          {/* Public Routes */}
          <Route path="/" element={<Navigate to="/login" replace />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/invoice/:invoiceRef" element={<PublicInvoice />} />

          {/* Admin Routes */}
          <Route path="/admin" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminDashboard />
            </ProtectedRoute>
          } />
          <Route path="/admin/operators" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminOperators />
            </ProtectedRoute>
          } />
          <Route path="/admin/saas-plans" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminSaaSPlans />
            </ProtectedRoute>
          } />
          <Route path="/admin/audit-logs" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminAuditLogs />
            </ProtectedRoute>
          } />
          <Route path="/admin/settings" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminSettings />
            </ProtectedRoute>
          } />
          <Route path="/admin/reports" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminReports />
            </ProtectedRoute>
          } />
          <Route path="/admin/backup" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminBackup />
            </ProtectedRoute>
          } />
          <Route path="/admin/discount-codes" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminDiscountCodes />
            </ProtectedRoute>
          } />
          <Route path="/admin/whatsapp-templates" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminWhatsAppTemplates />
            </ProtectedRoute>
          } />
          <Route path="/admin/whatsapp-stats" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminWhatsAppStats />
            </ProtectedRoute>
          } />
          <Route path="/admin/error-logs" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminErrorLogs />
            </ProtectedRoute>
          } />
          <Route path="/admin/wallets" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminWallets />
            </ProtectedRoute>
          } />
          <Route path="/admin/support" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminSupport />
            </ProtectedRoute>
          } />
          <Route path="/admin/landing-page" element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminLandingPage />
            </ProtectedRoute>
          } />

          {/* Operator Routes */}
          <Route path="/operator" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]}>
              <OperatorDashboard />
            </ProtectedRoute>
          } />
          <Route path="/operator/subscribers" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="view_subscribers">
              <OperatorSubscribers />
            </ProtectedRoute>
          } />
          <Route path="/operator/subscribers/:subscriberId/ledger" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="view_subscribers">
              <SubscriberLedgerPage />
            </ProtectedRoute>
          } />
          <Route path="/operator/plans" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="view_plans">
              <OperatorPlans />
            </ProtectedRoute>
          } />
          <Route path="/operator/invoices" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="view_invoices">
              <OperatorInvoices />
            </ProtectedRoute>
          } />
          <Route path="/operator/payments" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} anyPermissions={["view_invoices", "view_reports"]}>
              <OperatorPayments />
            </ProtectedRoute>
          } />
          <Route path="/operator/expenses" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="manage_expenses">
              <OperatorExpenses />
            </ProtectedRoute>
          } />
          <Route path="/operator/staff" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorStaff />
            </ProtectedRoute>
          } />
          <Route path="/operator/reports" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]} requiredPermission="view_reports">
              <OperatorReports />
            </ProtectedRoute>
          } />
          <Route path="/operator/settings" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorSettings />
            </ProtectedRoute>
          } />
          <Route path="/operator/subscription" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorSubscription />
            </ProtectedRoute>
          } />
          <Route path="/operator/announcements" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorAnnouncements />
            </ProtectedRoute>
          } />
          <Route path="/operator/audit-logs" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorAuditLogs />
            </ProtectedRoute>
          } />
          <Route path="/operator/wallet" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorWallet />
            </ProtectedRoute>
          } />
          <Route path="/operator/support" element={
            <ProtectedRoute allowedRoles={["operator", "staff"]}>
              <OperatorSupport />
            </ProtectedRoute>
          } />
          <Route path="/operator/whatsapp-stats" element={
            <ProtectedRoute allowedRoles={["operator"]}>
              <OperatorWhatsAppStats />
            </ProtectedRoute>
          } />
          {/* Default Route */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
