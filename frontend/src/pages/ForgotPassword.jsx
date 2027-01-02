import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import axios from "axios";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { ArrowLeft, Mail, KeyRound, Check, Loader2 } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL || ""}/api`;

const ForgotPassword = () => {
  const [step, setStep] = useState(1); // 1: email, 2: otp, 3: new password
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [recoveryId, setRecoveryId] = useState("");
  const [loading, setLoading] = useState(false);
  const [emailMasked, setEmailMasked] = useState("");
  const navigate = useNavigate();

  const handleRequestOTP = async (e) => {
    e.preventDefault();
    if (!email.trim()) { toast.error("Email is required"); return; }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { toast.error("Please enter a valid email"); return; }
    
    setLoading(true);
    try {
      const res = await axios.post(`${API}/auth/forgot-password`, { email, method: "email" });
      setRecoveryId(res.data.recovery_id);
      setEmailMasked(res.data.email_masked || "");
      toast.success("Recovery code sent!");
      setStep(2);
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to send recovery code");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOTP = async (e) => {
    e.preventDefault();
    if (!otp.trim() || otp.length !== 6) { 
      toast.error("Please enter a valid 6-digit OTP"); 
      return; 
    }
    
    setLoading(true);
    try {
      await axios.post(`${API}/auth/verify-recovery-otp`, { recovery_id: recoveryId, otp });
      toast.success("OTP verified!");
      setStep(3);
    } catch (error) {
      toast.error(error.response?.data?.detail || "Invalid OTP");
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    if (!newPassword || newPassword.length < 6) { 
      toast.error("Password must be at least 6 characters"); 
      return; 
    }
    if (newPassword !== confirmPassword) { 
      toast.error("Passwords don't match"); 
      return; 
    }
    
    setLoading(true);
    try {
      await axios.post(`${API}/auth/reset-password`, { recovery_id: recoveryId, new_password: newPassword });
      toast.success("Password reset successfully!");
      navigate("/login");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to reset password");
    } finally {
      setLoading(false);
    }
  };

  const handleResendOTP = async () => {
    setLoading(true);
    try {
      await axios.post(`${API}/auth/resend-recovery-otp?recovery_id=${recoveryId}`);
      toast.success("New OTP sent!");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to resend OTP");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex">
      {/* Left side - Branding */}
      <div 
        className="hidden lg:flex lg:w-1/2 flex-col justify-center items-center p-12 bg-[#0a4d7a] border-r border-[#073554]"

      >
        <div className="max-w-md text-center text-white"><div className="w-28 h-28 mx-auto mb-6 bg-white rounded-xl p-3 flex items-center justify-center border border-slate-200 shadow-sm">
          <img 
            src="/ebill-logo.svg" 
            alt="E-Bill" 
            className="w-full h-full object-contain"
          />
          </div><h1 className="text-4xl font-heading font-bold tracking-tight mb-3">E-Bill</h1>
          <p className="text-lg mb-8 text-[#e6f0f7]">ISP & Cable Billing Solutions</p>
          
          <div className="space-y-3 text-left">
            <div className={`flex items-center gap-3 p-3 rounded-lg border ${step >= 1 ? 'bg-white/10 border-white/15' : 'bg-white/5 border-white/5'}`}>
              <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 tabular-nums ${step > 1 ? 'bg-emerald-600' : 'bg-white/15'}`}>
                {step > 1 ? <Check className="w-4 h-4 text-white" /> : <span className="text-sm">1</span>}
              </div>
              <span className="text-sm">Enter your email</span>
            </div>
            <div className={`flex items-center gap-3 p-3 rounded-lg border ${step >= 2 ? 'bg-white/10 border-white/15' : 'bg-white/5 border-white/5'}`}>
              <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 tabular-nums ${step > 2 ? 'bg-emerald-600' : step >= 2 ? 'bg-white/15' : 'bg-white/5'}`}>
                {step > 2 ? <Check className="w-4 h-4 text-white" /> : <span className="text-sm">2</span>}
              </div>
              <span className="text-sm">Verify OTP</span>
            </div>
            <div className={`flex items-center gap-3 p-3 rounded-lg border ${step >= 3 ? 'bg-white/10 border-white/15' : 'bg-white/5 border-white/5'}`}>
              <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 tabular-nums ${step === 3 ? 'bg-white/15' : 'bg-white/5'}`}>
                <span className="text-sm">3</span>
              </div>
              <span className="text-sm">Set new password</span>
            </div>
          </div>
          
          <p className="mt-8 text-sm text-[#e6f0f7]/75">by Teasy Services</p>
        </div>
      </div>

      {/* Right side - Form */}
      <div className="flex-1 flex items-center justify-center p-6 bg-slate-50">
        <div className="w-full max-w-md">
          {/* Mobile Logo */}
          <div className="text-center mb-8 lg:hidden">
            <img src="/ebill-logo.svg" alt="E-Bill" className="w-16 h-16 mx-auto mb-3" />
            <h1 className="text-2xl font-heading font-bold text-slate-900">E-Bill</h1>
            <p className="text-sm text-slate-600 mt-1">Password Recovery</p>
          </div>

          <Card className="border-slate-200 shadow-sm bg-white">
            <CardHeader className="space-y-1 pb-4">
              <Link to="/login" className="inline-flex items-center text-sm font-medium text-[#0a4d7a] hover:text-[#0d65a0] mb-2">
                <ArrowLeft className="w-4 h-4 mr-1" />
                Back to Login
              </Link>
              <CardTitle className="text-xl font-heading font-bold text-slate-900">
                {step === 1 && "Forgot Password"}
                {step === 2 && "Verify OTP"}
                {step === 3 && "Set New Password"}
              </CardTitle>
              <CardDescription>
                {step === 1 && "Enter your email to receive a recovery code"}
                {step === 2 && `Enter the 6-digit code sent to ${emailMasked || 'your email address'}`}
                {step === 3 && "Create a new secure password for your account"}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {/* Step 1: Email Input */}
              {step === 1 && (
                <form onSubmit={handleRequestOTP} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="email" className="text-slate-700 font-medium">Email Address</Label>
                    <Input
                      id="email"
                      type="email"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required

                    />
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
                    <div className="flex items-center gap-2 font-medium text-slate-800">
                      <Mail className="w-4 h-4 text-slate-500" />
                      Recovery OTP will be sent to your email.
                    </div>
                  </div>

                  <Button
                    type="submit"
                    className="w-full bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white"

                    disabled={loading}
                  >
                    {loading ? (
                      <span className="flex items-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Sending...
                      </span>
                    ) : (
                      "Send Recovery Code"
                    )}
                  </Button>
                </form>
              )}

              {/* Step 2: OTP Verification */}
              {step === 2 && (
                <form onSubmit={handleVerifyOTP} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="otp" className="text-slate-700 font-medium">Enter 6-digit OTP</Label>
                    <Input
                      id="otp"
                      type="text"
                      placeholder="000000"
                      value={otp}
                      onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                      maxLength={6}
                      required
                      className="text-center text-2xl font-mono tabular-nums tracking-widest"
                    />
                  </div>

                  <Button
                    type="submit"
                    className="w-full bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white"

                    disabled={loading}
                  >
                    {loading ? (
                      <span className="flex items-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Verifying...
                      </span>
                    ) : (
                      "Verify OTP"
                    )}
                  </Button>

                  <div className="text-center">
                    <button
                      type="button"
                      onClick={handleResendOTP}
                      disabled={loading}
                      className="text-sm font-medium text-[#0a4d7a] hover:text-[#0d65a0]"
                    >
                      Didn't receive code? Resend
                    </button>
                  </div>
                </form>
              )}

              {/* Step 3: New Password */}
              {step === 3 && (
                <form onSubmit={handleResetPassword} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="newPassword" className="text-slate-700 font-medium">New Password</Label>
                    <Input
                      id="newPassword"
                      type="password"
                      placeholder="Enter new password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      required
                      minLength={6}

                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="confirmPassword" className="text-slate-700 font-medium">Confirm Password</Label>
                    <Input
                      id="confirmPassword"
                      type="password"
                      placeholder="Confirm new password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      required
                      minLength={6}

                    />
                  </div>

                  <Button
                    type="submit"
                    className="w-full bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white"

                    disabled={loading}
                  >
                    {loading ? (
                      <span className="flex items-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Resetting...
                      </span>
                    ) : (
                      <span className="flex items-center gap-2">
                        <KeyRound className="w-4 h-4" />
                        Reset Password
                      </span>
                    )}
                  </Button>
                </form>
              )}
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

export default ForgotPassword;
