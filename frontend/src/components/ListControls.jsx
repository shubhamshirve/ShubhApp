import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./ui/button";
import { TableHead } from "./ui/table";

export const DEFAULT_PAGE_SIZE = 15;

export function toggleSortConfig(prev, field) {
  if (prev?.field === field) {
    return { field, order: prev.order === "desc" ? "asc" : "desc" };
  }
  return { field, order: "desc" };
}

export function sortItemsByField(items, sortConfig, valueGetter) {
  if (!Array.isArray(items) || !sortConfig?.field) return items || [];
  const { field, order } = sortConfig;
  const dir = order === "asc" ? 1 : -1;
  return [...items].sort((a, b) => {
    const rawA = valueGetter ? valueGetter(a, field) : a?.[field];
    const rawB = valueGetter ? valueGetter(b, field) : b?.[field];
    const numA = Number(rawA ?? 0);
    const numB = Number(rawB ?? 0);
    if (!Number.isNaN(numA) && !Number.isNaN(numB)) {
      return (numA - numB) * dir;
    }
    return String(rawA ?? "").localeCompare(String(rawB ?? ""), undefined, {
      numeric: true,
      sensitivity: "base",
    }) * dir;
  });
}

export function paginateItems(items, currentPage, pageSize = DEFAULT_PAGE_SIZE) {
  const list = Array.isArray(items) ? items : [];
  const totalItems = list.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(Math.max(1, currentPage || 1), totalPages);
  const startIdx = (safePage - 1) * pageSize;
  const pagedItems = list.slice(startIdx, startIdx + pageSize);
  return { pagedItems, totalItems, totalPages, safePage, startIdx };
}

export function SortableAmountHead({
  label,
  field,
  sortConfig,
  onSort,
  align = "left",
  className = "",
  asTh = false,
}) {
  const isActive = sortConfig?.field === field;
  const Icon = !isActive
    ? ArrowUpDown
    : sortConfig.order === "asc"
    ? ArrowUp
    : ArrowDown;

  const content = (
    <button
      type="button"
      onClick={() => onSort(field)}
      className={`inline-flex items-center gap-1 cursor-pointer hover:text-slate-900 select-none font-inherit ${
        align === "right" ? "ml-auto justify-end" : ""
      }`}
    >
      <span>{label}</span>
      <Icon className={`w-3.5 h-3.5 ${isActive ? "text-slate-900" : "text-slate-400"}`} />
    </button>
  );

  if (asTh) {
    return (
      <th
        className={`px-4 py-3 font-medium text-slate-600 ${
          align === "right" ? "text-right" : "text-left"
        } ${className}`}
      >
        {content}
      </th>
    );
  }

  return (
    <TableHead
      className={`${align === "right" ? "text-right" : ""} ${className}`}
    >
      {content}
    </TableHead>
  );
}

export function PaginationControls({
  currentPage,
  totalItems,
  pageSize = DEFAULT_PAGE_SIZE,
  onPageChange,
  itemLabel = "items",
  className = "",
  dataTestId,
}) {
  const totalPages = Math.max(1, Math.ceil((totalItems || 0) / pageSize));
  if (!totalItems || totalItems <= pageSize) return null;

  const safePage = Math.min(Math.max(1, currentPage || 1), totalPages);
  const start = (safePage - 1) * pageSize + 1;
  const end = Math.min(safePage * pageSize, totalItems);

  const pageNumbers = Array.from({ length: totalPages }, (_, i) => i + 1)
    .filter((p) => p === 1 || p === totalPages || Math.abs(p - safePage) <= 1)
    .reduce((acc, p, idx, arr) => {
      if (idx > 0 && arr[idx - 1] !== p - 1) acc.push("...");
      acc.push(p);
      return acc;
    }, []);

  return (
    <div
      className={`flex flex-col sm:flex-row items-center justify-between gap-3 px-4 py-3 border-t border-slate-100 ${className}`}
      data-testid={dataTestId}
    >
      <p className="text-xs sm:text-sm text-slate-500">
        Showing <span className="font-medium text-slate-700">{start}–{end}</span> of{" "}
        <span className="font-medium text-slate-700">{totalItems.toLocaleString()}</span> {itemLabel}
      </p>
      <div className="flex flex-wrap items-center justify-center gap-1">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={safePage <= 1}
          onClick={() => onPageChange(safePage - 1)}
          className="h-8 px-2.5"
        >
          <ChevronLeft className="w-4 h-4 mr-0.5" />
          Prev
        </Button>
        {pageNumbers.map((item, idx) =>
          item === "..." ? (
            <span key={`dots-${idx}`} className="px-1 text-slate-400 text-xs">
              …
            </span>
          ) : (
            <Button
              key={item}
              type="button"
              variant={item === safePage ? "default" : "outline"}
              size="sm"
              className="h-8 w-8 p-0 text-xs"
              onClick={() => onPageChange(item)}
            >
              {item}
            </Button>
          )
        )}
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={safePage >= totalPages}
          onClick={() => onPageChange(safePage + 1)}
          className="h-8 px-2.5"
        >
          Next
          <ChevronRight className="w-4 h-4 ml-0.5" />
        </Button>
      </div>
    </div>
  );
}
