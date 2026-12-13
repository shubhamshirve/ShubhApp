import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { TabsContent } from "../../ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../ui/table";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../../ui/dialog";
import {
  AlertTriangle,
  Clock,
  Database,
  Download,
  HardDrive,
  Plus,
  RefreshCw,
  RotateCcw,
  Shield,
  Trash2,
} from "lucide-react";
import { DEFAULT_PAGE_SIZE, PaginationControls, paginateItems } from "../../ListControls";

export function BackupTab({
  backups,
  backupPage,
  setBackupPage,
  creating,
  settings,
  DEFAULT_SETTINGS,
  fetchBackups,
  handleCreateBackup,
  handleDownload,
  handleDeleteBackup,
  restoreTarget,
  setRestoreTarget,
  restorePassword,
  setRestorePassword,
  restoring,
  handleRestore,
  formatDate,
  formatSize
}) {
  return (
    <>
      <TabsContent value="backup" className="mt-6 space-y-4">
        {/* Stats */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Card className="bg-blue-50 border-blue-100">
            <CardContent className="p-4 flex items-center gap-3">
              <Database className="w-8 h-8 text-blue-600" />
              <div>
                <p className="text-2xl font-bold text-blue-700">{backups.length}</p>
                <p className="text-sm text-blue-600">Total Backups</p>
              </div>
            </CardContent>
          </Card>
          <Card className="bg-emerald-50 border-emerald-100">
            <CardContent className="p-4 flex items-center gap-3">
              <Clock className="w-8 h-8 text-emerald-600" />
              <div>
                <p className="text-sm font-bold text-emerald-700">{backups.filter(b => b.type === "auto").length} Auto</p>
                <p className="text-xs text-emerald-600">Daily at {settings?.cron_backup_time || DEFAULT_SETTINGS.cron_backup_time} IST</p>
              </div>
            </CardContent>
          </Card>
          <Card className="bg-amber-50 border-amber-100">
            <CardContent className="p-4 flex items-center gap-3">
              <HardDrive className="w-8 h-8 text-amber-600" />
              <div>
                <p className="text-sm font-bold text-amber-700">
                  {formatSize(backups.reduce((s, b) => s + (b.size_kb || 0), 0))}
                </p>
                <p className="text-xs text-amber-600">Total Storage</p>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Database className="w-5 h-5" /> Available Backups
            </CardTitle>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" onClick={fetchBackups}>
                <RefreshCw className="w-4 h-4 mr-1" /> Refresh
              </Button>
              <Button size="sm" onClick={handleCreateBackup} disabled={creating}>
                {creating ? <><RefreshCw className="w-4 h-4 mr-1 animate-spin" /> Creating...</> : <><Plus className="w-4 h-4 mr-1" /> Create Backup</>}
              </Button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Created At</TableHead>
                  <TableHead>Filename</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Size</TableHead>
                  <TableHead>Records</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {backups.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={6} className="text-center py-10 text-slate-500">
                      <Database className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                      No backups yet. Click "Create Backup" to start.
                    </TableCell>
                  </TableRow>
                ) : paginateItems(backups, backupPage, DEFAULT_PAGE_SIZE).pagedItems.map((b) => (
                  <TableRow key={b.id}>
                    <TableCell className="text-sm">{formatDate(b.created_at)}</TableCell>
                    <TableCell className="font-mono text-xs text-slate-600">{b.filename}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        b.type === "auto" ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-700"
                      }`}>{b.type === "auto" ? "Auto" : "Manual"}</span>
                    </TableCell>
                    <TableCell className="text-sm">{formatSize(b.size_kb || 0)}</TableCell>
                    <TableCell className="text-sm">{(b.total_records || 0).toLocaleString()}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-2">
                        <Button variant="outline" size="sm"
                          className="text-blue-600 hover:bg-blue-50 border-blue-200"
                          onClick={() => handleDownload(b)}
                        >
                          <Download className="w-3.5 h-3.5 mr-1" /> Download
                        </Button>
                        <Button variant="outline" size="sm"
                          className="text-amber-600 hover:bg-amber-50 border-amber-200"
                          onClick={() => { setRestoreTarget(b); setRestorePassword(""); }}
                        >
                          <RotateCcw className="w-3.5 h-3.5 mr-1" /> Restore
                        </Button>
                        <Button variant="outline" size="sm"
                          className="text-red-600 hover:bg-red-50"
                          onClick={() => handleDeleteBackup(b.id)}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <PaginationControls
              currentPage={paginateItems(backups, backupPage, DEFAULT_PAGE_SIZE).safePage}
              totalItems={backups.length}
              pageSize={DEFAULT_PAGE_SIZE}
              onPageChange={setBackupPage}
              itemLabel="backups"
            />
          </CardContent>
        </Card>
      </TabsContent>

    <Dialog open={!!restoreTarget} onOpenChange={() => { setRestoreTarget(null); setRestorePassword(""); }}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-amber-700">
            <AlertTriangle className="w-5 h-5" /> Confirm Restore
          </DialogTitle>
          <DialogDescription>
            This will <strong>replace ALL current data</strong> with the backup from{" "}
            <span className="font-medium">{restoreTarget && formatDate(restoreTarget.created_at)}</span>.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 mt-2">
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
            <p className="text-xs text-amber-700">
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" />
              All current data will be replaced. This cannot be undone.
            </p>
          </div>
          <div className="space-y-2">
            <Label className="flex items-center gap-2"><Shield className="w-4 h-4" /> Confirm Password</Label>
            <Input type="password" placeholder="Enter backup password" value={restorePassword}
              onChange={(e) => setRestorePassword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleRestore()}
            />
          </div>
          <div className="flex gap-2">
            <Button variant="outline" className="flex-1" onClick={() => setRestoreTarget(null)}>Cancel</Button>
            <Button className="flex-1 bg-amber-600 hover:bg-amber-700" onClick={handleRestore}
              disabled={restoring || !restorePassword}
            >
              {restoring ? <><RefreshCw className="w-4 h-4 mr-1 animate-spin" /> Restoring...</> : <><RotateCcw className="w-4 h-4 mr-1" /> Restore Now</>}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
    </>
  );
}
