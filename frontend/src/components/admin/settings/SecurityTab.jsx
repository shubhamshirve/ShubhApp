import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { TabsContent } from "../../ui/tabs";
import {
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  Lock,
  RefreshCw,
  Shield,
} from "lucide-react";

export function SecurityTab({
  adminProfileForm,
  setAdminProfileForm,
  profileSaving,
  handleUpdateAdminProfile,
  pwForm,
  setPwForm,
  pwLoading,
  showPw,
  setShowPw,
  handleChangePassword,
  securitySettings,
  setSecuritySettings,
  securitySaving,
  showSecurityKeys,
  setShowSecurityKeys,
  handleSaveSecuritySettings,
  cacheClearing,
  handleClearBrowserCache
}) {
  return (
    <>
      <TabsContent value="security" className="mt-6">
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Shield className="w-5 h-5" /> Cryptography Keys
              </CardTitle>
              <p className="text-sm text-slate-500">Manage critical system security keys.</p>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSaveSecuritySettings} className="space-y-4">
                <div className="space-y-2">
                  <Label>JWT Secret</Label>
                  <div className="relative">
                    <Input
                      type={showSecurityKeys.jwt ? "text" : "password"}
                      value={securitySettings.jwt_secret}
                      onChange={(e) => setSecuritySettings(s => ({ ...s, jwt_secret: e.target.value }))}
                      placeholder={securitySettings.jwt_secret_preview || "Enter new JWT secret"}
                    />
                    <button
                      type="button"
                      onClick={() => setShowSecurityKeys(p => ({ ...p, jwt: !p.jwt }))}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showSecurityKeys.jwt ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <p className="text-xs text-slate-400">Used for signing authentication tokens. Change requires app restart.</p>
                </div>
                <div className="space-y-2">
                  <Label>Backup Encryption Password</Label>
                  <div className="relative">
                    <Input
                      type={showSecurityKeys.backup ? "text" : "password"}
                      value={securitySettings.backup_password}
                      onChange={(e) => setSecuritySettings(s => ({ ...s, backup_password: e.target.value }))}
                      placeholder={securitySettings.backup_password_preview || "Enter backup encryption password"}
                    />
                    <button
                      type="button"
                      onClick={() => setShowSecurityKeys(p => ({ ...p, backup: !p.backup }))}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showSecurityKeys.backup ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <p className="text-xs text-slate-400">Encrypts all system backups. Store securely for recovery.</p>
                </div>
                <Button type="submit" disabled={securitySaving} className="w-full">
                  {securitySaving ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Saving...</> : "Save Security Settings"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Shield className="w-5 h-5" /> Admin Profile
              </CardTitle>
              <p className="text-sm text-slate-500">Update the display name shown across the admin panel.</p>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleUpdateAdminProfile} className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="admin_name">Admin Name</Label>
                  <Input
                    id="admin_name"
                    value={adminProfileForm.name}
                    onChange={(e) => setAdminProfileForm({ name: e.target.value })}
                    placeholder="Enter admin name"
                  />
                </div>
                <Button type="submit" disabled={profileSaving} className="w-full">
                  {profileSaving ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Saving...</> : "Save Admin Name"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Database className="w-5 h-5" /> Browser Cache
              </CardTitle>
              <p className="text-sm text-slate-500">Clear stale dashboard and API data stored in this browser.</p>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                Use this if dashboard values look outdated after login. Login now also clears the app cache automatically.
              </div>
              <Button type="button" onClick={handleClearBrowserCache} disabled={cacheClearing} className="w-full">
                {cacheClearing ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Clearing...</> : "Clear Browser Cache"}
              </Button>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2 max-w-lg">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Lock className="w-5 h-5" /> Change Password
              </CardTitle>
              <p className="text-sm text-slate-500">Update your admin account password.</p>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleChangePassword} className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="current_password">Current Password</Label>
                  <div className="relative">
                    <Input
                      id="current_password"
                      type={showPw.current ? "text" : "password"}
                      value={pwForm.current_password}
                      onChange={(e) => setPwForm(f => ({ ...f, current_password: e.target.value }))}
                      required
                      placeholder="Enter current password"
                    />
                    <button type="button" tabIndex={-1}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                      onClick={() => setShowPw(s => ({ ...s, current: !s.current }))}>
                      {showPw.current ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="new_password">New Password</Label>
                  <div className="relative">
                    <Input
                      id="new_password"
                      type={showPw.new ? "text" : "password"}
                      value={pwForm.new_password}
                      onChange={(e) => setPwForm(f => ({ ...f, new_password: e.target.value }))}
                      required
                      placeholder="At least 6 characters"
                    />
                    <button type="button" tabIndex={-1}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                      onClick={() => setShowPw(s => ({ ...s, new: !s.new }))}>
                      {showPw.new ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="confirm_password">Confirm New Password</Label>
                  <div className="relative">
                    <Input
                      id="confirm_password"
                      type={showPw.confirm ? "text" : "password"}
                      value={pwForm.confirm_password}
                      onChange={(e) => setPwForm(f => ({ ...f, confirm_password: e.target.value }))}
                      required
                      placeholder="Repeat new password"
                    />
                    <button type="button" tabIndex={-1}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                      onClick={() => setShowPw(s => ({ ...s, confirm: !s.confirm }))}>
                      {showPw.confirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                {pwForm.new_password && pwForm.confirm_password && (
                  <p className={`text-sm flex items-center gap-1 ${pwForm.new_password === pwForm.confirm_password ? "text-green-600" : "text-red-500"}`}>
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {pwForm.new_password === pwForm.confirm_password ? "Passwords match" : "Passwords do not match"}
                  </p>
                )}
                <Button type="submit" disabled={pwLoading} className="w-full">
                  {pwLoading ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Changing...</> : <><Shield className="w-4 h-4 mr-2" /> Change Password</>}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </TabsContent>
    </>
  );
}
