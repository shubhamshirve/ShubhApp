import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../App";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Eye, EyeOff, LogIn, Wifi, Receipt, TrendingUp } from "lucide-react";
import { sanitize } from "../utils/sanitize";

const Login = () => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const { login } = useAuth();
  const navigate = useNavigate();

  const validateEmail = (val) => {
    if (!val.trim()) return "Email is required";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val.trim())) return "Enter a valid email address";
    return "";
  };

  const validatePassword = (val) => {
    if (!val || val.length < 6) return "Password must be at least 6 characters";
    return "";
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const emailErr = validateEmail(email);
    const passwordErr = validatePassword(password);
    if (emailErr || passwordErr) {
      setFieldErrors({ email: emailErr, password: passwordErr });
      return;
    }
    setLoading(true);
    try {
      const user = await login(sanitize(email), password);
      toast.success("Login successful!");
      if (user.role === "admin") {
        navigate("/admin");
      } else {
        navigate("/operator");
      }
    } catch (error) {
      toast.error(error.response?.data?.detail || "Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Left side - Branding */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-center items-center p-12 bg-[#0a4d7a] border-r border-[#073554]">
        <div className="max-w-md text-center text-white">
          <div className="inline-flex items-center justify-center w-28 h-28 bg-white rounded-xl mx-auto mb-6 p-3">
            <img 
              src="/ebill-logo.svg" 
              alt="E-Bill" 
              className="w-full h-full object-contain"
            />
          </div>
          <h1 className="text-4xl font-heading font-bold tracking-tight mb-2">E-Bill</h1>
          <p className="text-base mb-8 text-[#e6f0f7]">ISP &amp; Cable Billing Solutions</p>
          
          <div className="space-y-3 text-left">
            <div className="flex items-center gap-4 p-4 bg-white/10 border border-white/15 rounded-lg">
              <div className="w-10 h-10 rounded-lg bg-emerald-600 flex items-center justify-center shrink-0">
                <Wifi className="w-5 h-5 text-white" />
              </div>
              <div>
                <p className="font-semibold text-sm">ISP Billing</p>
                <p className="text-xs text-[#e6f0f7]/90">Automated broadband &amp; cable invoicing</p>
              </div>
            </div>
            <div className="flex items-center gap-4 p-4 bg-white/10 border border-white/15 rounded-lg">
              <div className="w-10 h-10 rounded-lg bg-[#0d65a0] flex items-center justify-center shrink-0">
                <Receipt className="w-5 h-5 text-white" />
              </div>
              <div>
                <p className="font-semibold text-sm">GST Compliant</p>
                <p className="text-xs text-[#e6f0f7]/90">Tax invoices &amp; reconciliation reports</p>
              </div>
            </div>
            <div className="flex items-center gap-4 p-4 bg-white/10 border border-white/15 rounded-lg">
              <div className="w-10 h-10 rounded-lg bg-emerald-600 flex items-center justify-center shrink-0">
                <TrendingUp className="w-5 h-5 text-white" />
              </div>
              <div>
                <p className="font-semibold text-sm">Collection Tracking</p>
                <p className="text-xs text-[#e6f0f7]/90">Real-time ledger, UPI &amp; WhatsApp reminders</p>
              </div>
            </div>
          </div>
          
          <p className="mt-8 text-xs text-[#e6f0f7]/75">
            by Teasy Services
          </p>
        </div>
      </div>

      {/* Right side - Login Form */}
      <div className="flex-1 flex items-center justify-center p-6 bg-slate-50">
        <div className="w-full max-w-md">
          {/* Mobile Logo */}
          <div className="text-center mb-8 lg:hidden">
            <img 
              src="/ebill-logo.svg" 
              alt="E-Bill" 
              className="w-16 h-16 mx-auto mb-3"
            />
            <h1 className="text-2xl font-heading font-bold text-[#0f172a]">E-Bill</h1>
            <p className="text-sm text-[#475569] mt-1">ISP &amp; Cable Billing Solutions</p>
          </div>

          <Card className="border-slate-200 shadow-sm">
            <CardHeader className="space-y-1 pb-4">
              <CardTitle className="text-xl font-heading font-bold text-slate-900">Welcome Back</CardTitle>
              <CardDescription>Sign in to your account to continue</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="email" className="text-slate-700">Email</Label>
                  <Input
                    id="email"
                    type="email"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => { setEmail(e.target.value); if (fieldErrors.email) setFieldErrors((p) => ({ ...p, email: "" })); }}
                    onBlur={(e) => setFieldErrors((p) => ({ ...p, email: validateEmail(e.target.value) }))}
                    required
                    className={fieldErrors.email ? "border-red-500" : ""}
                    data-testid="login-email"
                  />
                  {fieldErrors.email && <p className="text-xs text-red-500 mt-1">{fieldErrors.email}</p>}
                </div>

                <div className="space-y-2">
                  <Label htmlFor="password" className="text-slate-700">Password</Label>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPassword ? "text" : "password"}
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => { setPassword(e.target.value); if (fieldErrors.password) setFieldErrors((p) => ({ ...p, password: "" })); }}
                      onBlur={(e) => setFieldErrors((p) => ({ ...p, password: validatePassword(e.target.value) }))}
                      required
                      className={`pr-10 ${fieldErrors.password ? "border-red-500" : ""}`}
                      data-testid="login-password"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  {fieldErrors.password && <p className="text-xs text-red-500 mt-1">{fieldErrors.password}</p>}
                </div>

                <div className="text-right">
                  <Link 
                    to="/forgot-password" 
                    className="text-sm text-[#0a4d7a] hover:text-[#0d65a0] font-medium"
                  >
                    Forgot Password?
                  </Link>
                </div>

                <Button
                  type="submit"
                  className="w-full bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white"
                  disabled={loading}
                  data-testid="login-submit"
                >
                  {loading ? (
                    <span className="flex items-center gap-2">
                      <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></span>
                      Signing in...
                    </span>
                  ) : (
                    <span className="flex items-center gap-2">
                      <LogIn className="w-4 h-4" />
                      Sign in
                    </span>
                  )}
                </Button>
              </form>

              <div className="mt-6 text-center">
                <p className="text-sm text-slate-500">
                  Don't have an account?{" "}
                  <Link to="/register" className="text-[#0a4d7a] hover:text-[#0d65a0] font-medium">
                    Register as Operator
                  </Link>
                </p>
              </div>
            </CardContent>
          </Card>

          <p className="mt-6 text-center text-xs text-slate-500">
            © 2026 E-Bill by Teasy Services. All rights reserved.
          </p>
        </div>
      </div>
    </div>
  );
};

export default Login;
