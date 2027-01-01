import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { Switch } from "../../ui/switch";
import { TabsContent } from "../../ui/tabs";
import { Clock } from "lucide-react";

const VALID_BEFORE = [1, 2, 3, 5, 7];
const VALID_AFTER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

export function RemindersTab({
  reminderSettings,
  setReminderSettings,
  reminderSaving,
  toggleReminderBeforeDay,
  toggleReminderAfterDay,
  handleSaveReminderSettings
}) {
  return (
    <>
      <TabsContent value="reminders" className="mt-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Clock className="w-5 h-5" />
              Global WhatsApp Reminder Schedule
            </CardTitle>
            <p className="text-sm text-slate-500">
              Configure when reminders are sent for all operators with the WhatsApp Notifications add-on.
            </p>
          </CardHeader>
          <CardContent className="space-y-6">
            {/* Enable/Disable */}
            <div className="flex items-center justify-between p-4 bg-slate-50 rounded-lg">
              <div>
                <p className="font-medium text-sm">Enable Automated Reminders</p>
                <p className="text-xs text-slate-500">When disabled, no reminders are sent to any subscriber</p>
              </div>
              <Switch
                checked={reminderSettings.enabled}
                onCheckedChange={(v) => setReminderSettings(s => ({ ...s, enabled: v }))}
              />
            </div>

            {/* Before Due */}
            <div className="space-y-2">
              <Label>Remind Days BEFORE Due Date</Label>
              <div className="flex flex-wrap gap-2">
                {VALID_BEFORE.map(d => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => toggleReminderBeforeDay(d)}
                    className={`px-4 py-2 rounded-lg text-sm font-medium border transition-colors ${
                      reminderSettings.remind_before_due.includes(d)
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-700 border-slate-200 hover:border-slate-400"
                    }`}
                  >
                    {d}d
                  </button>
                ))}
              </div>
            </div>

            {/* On Due Date */}
            <div className="flex items-center justify-between p-4 bg-slate-50 rounded-lg">
              <div>
                <p className="font-medium text-sm">Remind on Due Date</p>
                <p className="text-xs text-slate-500">Send a reminder on the day the payment is due</p>
              </div>
              <Switch
                checked={reminderSettings.remind_on_due}
                onCheckedChange={(v) => setReminderSettings(s => ({ ...s, remind_on_due: v }))}
              />
            </div>

            {/* After Due */}
            <div className="space-y-2">
              <Label>Remind Days AFTER Due Date</Label>
              <div className="flex flex-wrap gap-2">
                {VALID_AFTER.map(d => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => toggleReminderAfterDay(d)}
                    className={`px-4 py-2 rounded-lg text-sm font-medium border transition-colors ${
                      reminderSettings.remind_after_due.includes(d)
                        ? "bg-red-600 text-white border-red-600"
                        : "bg-white text-slate-700 border-slate-200 hover:border-red-300"
                    }`}
                  >
                    {d}d
                  </button>
                ))}
              </div>
            </div>

            {/* Max Reminders */}
            <div className="space-y-2">
              <Label>Max Reminders per Invoice</Label>
              <Input
                type="number"
                min={1}
                max={20}
                value={reminderSettings.max_reminders_per_invoice}
                onChange={(e) => setReminderSettings(s => ({ ...s, max_reminders_per_invoice: parseInt(e.target.value) || 1 }))}
                className="w-28"
              />
              <p className="text-xs text-slate-500">Maximum 20 reminders per invoice</p>
            </div>

            <Button onClick={handleSaveReminderSettings} disabled={reminderSaving}>
              {reminderSaving ? "Saving..." : "Save Reminder Settings"}
            </Button>
          </CardContent>
        </Card>
      </TabsContent>
    </>
  );
}
