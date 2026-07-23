import { useEffect, useState } from "react";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { Pencil, Trash2 } from "lucide-react";
import { PageToolbar, EmptyState, StatusPill } from "@/components/PageToolbar";
import CrudDialog from "@/components/CrudDialog";
import ImportButton from "@/components/ImportButton";
import { usePermission } from "@/lib/permissions";

export function makeResourcePage({ resource, testid, title, columns, fields, exportName, importable, permissionModule }) {
  return function ResourcePage() {
    const canImport = usePermission(permissionModule || title, "import");
    const [rows, setRows] = useState([]);
    const [q, setQ] = useState("");
    const [open, setOpen] = useState(false);
    const [editing, setEditing] = useState(null);

    const load = async () => {
      const { data } = await api.get(`/${resource}`, { params: q ? { q } : {} });
      setRows(data);
    };
    useEffect(() => { load(); /* eslint-disable-next-line */ }, [q]);

    const save = async (form) => {
      try {
        if (editing) {
          await api.put(`/${resource}/${editing.id}`, { ...editing, ...form });
          toast.success("Updated");
        } else {
          await api.post(`/${resource}`, form);
          toast.success("Created");
        }
        await load();
      } catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
    };

    const del = async (r) => {
      if (!window.confirm("Delete this record?")) return;
      try {
        await api.delete(`/${resource}/${r.id}`);
        toast.success("Deleted");
        await load();
      } catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
    };

    return (
      <div data-testid={testid}>
        <PageToolbar
          onNew={() => { setEditing(null); setOpen(true); }}
          newLabel={`New ${title}`}
          exportName={exportName || resource}
          searchValue={q}
          onSearchChange={setQ}
        />
        <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm crm-table">
              <thead className="bg-slate-50 text-slate-600 text-[11px] uppercase tracking-wider">
                <tr>
                  <th className="px-3 py-2.5 text-left font-semibold w-10">Sr.</th>
                  {columns.map((c) => (
                    <th key={c.key} className="px-3 py-2.5 text-left font-semibold">{c.label}</th>
                  ))}
                  <th className="px-3 py-2.5 text-right font-semibold w-24">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r, i) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 text-slate-500 font-mono-num">{i + 1}</td>
                    {columns.map((c) => (
                      <td key={c.key} className={`px-3 py-2 ${c.mono ? "font-mono-num" : ""} ${c.className || ""}`}>
                        {c.render ? c.render(r) : (c.key === "active" ? <StatusPill active={r.active !== false} /> : (r[c.key] ?? ""))}
                      </td>
                    ))}
                    <td className="px-3 py-2">
                      <div className="flex justify-end gap-1">
                        <button data-testid="edit-btn" onClick={() => { setEditing(r); setOpen(true); }} className="p-1.5 hover:bg-slate-100 rounded text-[color:var(--brand-teal)]"><Pencil className="h-4 w-4" /></button>
                        <button data-testid="delete-btn" onClick={() => del(r)} className="p-1.5 hover:bg-red-50 rounded text-red-600"><Trash2 className="h-4 w-4" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {rows.length === 0 && <EmptyState />}
          </div>
        </div>
        <CrudDialog open={open} setOpen={setOpen} title={editing ? `Edit ${title}` : `New ${title}`} fields={fields} value={editing} onSave={save} />
      </div>
    );
  };
}

export const Agents = makeResourcePage({
  resource: "agents",
  testid: "agents-page",
  title: "Agent",
  importable: true,
  permissionModule: "Agent",
  columns: [
    { key: "name", label: "Name" },
    { key: "mobile", label: "Mobile Number", mono: true },
    { key: "active", label: "Status" },
  ],
  fields: [
    { name: "name", label: "Name", required: true },
    { name: "mobile", label: "Mobile Number", type: "mobile", required: true },
    { name: "active", label: "Status", type: "boolean" },
  ],
});

export const Services = makeResourcePage({
  resource: "services",
  testid: "services-page",
  title: "Service",
  columns: [
    { key: "name", label: "Service Name" },
    { key: "active", label: "Status" },
  ],
  fields: [
    { name: "name", label: "Service Name", required: true },
    { name: "active", label: "Status", type: "boolean" },
  ],
});

export const Branches = makeResourcePage({
  resource: "branches",
  testid: "branches-page",
  title: "Branch",
  columns: [
    { key: "name", label: "Branch Name" },
    { key: "code", label: "Code", mono: true },
    { key: "email", label: "Login Email", mono: true },
    { key: "phone", label: "Phone", mono: true },
    { key: "active", label: "Status" },
  ],
  fields: [
    { name: "name", label: "Branch Name", required: true },
    { name: "code", label: "Code" },
    { name: "email", label: "Login Email", type: "email" },
    { name: "password", label: "Password (leave blank to keep)", type: "password" },
    { name: "phone", label: "Phone", type: "mobile" },
    { name: "working_hours", label: "Working Hours", full: false },
    { name: "address", label: "Address", type: "textarea", full: true },
    { name: "active", label: "Status", type: "boolean" },
  ],
});

export const PaymentTypes = makeResourcePage({
  resource: "payment-types",
  testid: "payment-types-page",
  title: "Payment Type",
  columns: [
    { key: "payment_type", label: "Payment Type" },
    { key: "code", label: "Code", mono: true },
    { key: "abbreviation", label: "Abbreviation" },
    { key: "sort_order", label: "Sort Order", mono: true },
  ],
  fields: [
    { name: "payment_type", label: "Payment Type", required: true },
    { name: "code", label: "Code" },
    { name: "abbreviation", label: "Abbreviation" },
    { name: "sort_order", label: "Sort Order", type: "number" },
    { name: "active", label: "Status", type: "boolean" },
  ],
});

export const DailyStatus = makeResourcePage({
  resource: "daily-status",
  testid: "daily-status-page",
  title: "Daily Status",
  columns: [
    { key: "date", label: "Date", mono: true },
    { key: "operator", label: "Operator" },
    { key: "total_receipts", label: "Total Receipts", mono: true },
    { key: "cash_amount", label: "Cash", mono: true, render: (r) => "₹" + Number(r.cash_amount || 0).toLocaleString("en-IN") },
    { key: "online_amount", label: "Online", mono: true, render: (r) => "₹" + Number(r.online_amount || 0).toLocaleString("en-IN") },
    { key: "total_amount", label: "Total", mono: true, render: (r) => "₹" + Number(r.total_amount || 0).toLocaleString("en-IN") },
    { key: "remark", label: "Remark" },
  ],
  fields: [
    { name: "date", label: "Date", type: "date", required: true },
    { name: "operator", label: "Operator" },
    { name: "total_receipts", label: "Total Receipts", type: "number" },
    { name: "cash_amount", label: "Cash Amount", type: "number" },
    { name: "online_amount", label: "Online Amount", type: "number" },
    { name: "total_amount", label: "Total Amount", type: "number" },
    { name: "remark", label: "Remark", type: "textarea", full: true },
  ],
});
