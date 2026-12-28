const PERMISSION_IMPLIED_BY = {
  view_subscribers: ["manage_subscribers"],
  view_invoices: ["manage_invoices"],
  view_plans: ["manage_plans"],
};

export function hasPermission(user, permission) {
  if (!user) return false;
  if (user.role !== "staff") return true;
  if (!permission) return true;
  const perms = new Set(user.permissions || []);
  if (perms.has(permission)) return true;
  const implied = PERMISSION_IMPLIED_BY[permission] || [];
  return implied.some((p) => perms.has(p));
}

export function hasAnyPermission(user, permissions = []) {
  if (!user) return false;
  if (user.role !== "staff") return true;
  if (!permissions || permissions.length === 0) return true;
  return permissions.some((p) => hasPermission(user, p));
}
