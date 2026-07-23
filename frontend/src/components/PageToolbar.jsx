import { useState } from "react";
import { Download, Plus, Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import api from "@/lib/api";

export function PageToolbar({ onNew, onExport, exportName, searchValue, onSearchChange, extra, newLabel = "New", canNew = true }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 flex flex-wrap items-center gap-3 mb-4">
      {canNew && onNew && (
        <Button
          data-testid="toolbar-new-btn"
          onClick={onNew}
          className="bg-[color:var(--brand-teal)] hover:bg-[color:var(--brand-teal-hover)] text-white h-9 rounded-md"
        >
          <Plus className="h-4 w-4 mr-1.5" /> {newLabel}
        </Button>
      )}
      <div className="flex-1" />
      {onSearchChange && (
        <div className="relative">
          <Search className="h-4 w-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <Input
            data-testid="toolbar-search"
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search…"
            className="h-9 pl-8 w-64"
          />
        </div>
      )}
      {extra}
      {exportName && (
        <Button
          data-testid="toolbar-export-btn"
          onClick={() => onExport ? onExport() : downloadExport(exportName)}
          className="bg-[color:var(--brand-ochre)] hover:bg-[color:var(--brand-ochre-hover)] text-white h-9 rounded-md"
        >
          <Download className="h-4 w-4 mr-1.5" /> Export Excel
        </Button>
      )}
    </div>
  );
}

export async function downloadExport(resource) {
  const res = await api.get(`/export/${resource}`, { responseType: "blob" });
  const url = window.URL.createObjectURL(new Blob([res.data]));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${resource}.xlsx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export function EmptyState({ label = "No records yet" }) {
  return (
    <div className="py-16 text-center text-slate-400 text-sm" data-testid="empty-state">
      {label}
    </div>
  );
}

export function StatusPill({ active }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${
        active ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "bg-slate-100 text-slate-500 border border-slate-200"
      }`}
    >
      {active ? "Active" : "Inactive"}
    </span>
  );
}

export function useDialog() {
  const [open, setOpen] = useState(false);
  const [item, setItem] = useState(null);
  return { open, setOpen, item, setItem };
}
