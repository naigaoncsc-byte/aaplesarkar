import { useEffect, useState, useCallback } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { AlarmClock, PhoneCall, MessageSquare, X, RefreshCw } from "lucide-react";
import api from "@/lib/api";
import { formatBill } from "@/lib/format";
import { toast } from "sonner";

const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });

export default function UrgentDialog({ open, onOpenChange, onCountChange }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/dashboard/urgent");
      setItems(data?.items || []);
      if (onCountChange) onCountChange(data?.count || 0);
    } finally { setLoading(false); }
  }, [onCountChange]);

  useEffect(() => { if (open) load(); }, [open, load]);

  const clearUrgent = async (row) => {
    try {
      await api.patch(`/receipts/${row.id}/urgent`, { is_urgent: false });
      toast.success(`Removed urgent flag on ${formatBill(row.doc_no)}`);
      await load();
    } catch { toast.error("Could not update"); }
  };

  const openWhatsApp = (row) => {
    if (!row.mobile) return toast.error("No mobile number on record");
    const msg = `Hello ${row.customer_name || "Sir/Madam"},%0A%0AYour urgent request has been received at SHREE SAMARTH CONSULTANCY.%0A%0AApplication: ${formatBill(row.doc_no)}%0AService: ${row.service_name || ""}%0AStatus: ${row.status}%0A%0AWe are prioritising your work and will keep you updated.%0A%0AThank you.`;
    window.open(`https://wa.me/91${row.mobile}?text=${msg}`, "_blank");
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-5xl bg-white w-[calc(100vw-1.5rem)] sm:w-full" data-testid="urgent-dialog">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <AlarmClock className="h-5 w-5 text-red-600" />
            <DialogTitle className="font-display text-xl tracking-tight text-red-700">
              Urgent Work
            </DialogTitle>
          </div>
          <DialogDescription>
            Applications flagged as urgent by the customer — priority follow-up recommended.
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center justify-between mb-2">
          <div className="text-sm text-slate-600">
            <span className="font-bold text-red-700">{items.length}</span> urgent items
          </div>
          <Button size="sm" variant="outline" onClick={load} disabled={loading} data-testid="urgent-refresh">
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>

        <div className="max-h-[60vh] overflow-y-auto border border-slate-200 rounded">
          {items.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">No urgent applications right now.</div>
          ) : (
            <table className="w-full text-sm crm-table">
              <thead className="bg-red-50 text-red-800 text-[10px] uppercase tracking-wider sticky top-0">
                <tr>
                  <th className="px-3 py-2 text-left font-bold">Doc No</th>
                  <th className="px-3 py-2 text-left font-bold">Customer</th>
                  <th className="px-3 py-2 text-left font-bold">Mobile</th>
                  <th className="px-3 py-2 text-left font-bold">Service</th>
                  <th className="px-3 py-2 text-left font-bold w-64">Reason</th>
                  <th className="px-3 py-2 text-left font-bold">Operator</th>
                  <th className="px-3 py-2 text-left font-bold">Status</th>
                  <th className="px-3 py-2 text-right font-bold">Balance</th>
                  <th className="px-3 py-2 text-right font-bold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((r) => (
                  <tr key={r.id} className="bg-red-50/40 hover:bg-red-50">
                    <td className="px-3 py-2 font-mono-num font-semibold text-slate-800">{formatBill(r.doc_no)}</td>
                    <td className="px-3 py-2 font-semibold">{r.customer_name || "—"}</td>
                    <td className="px-3 py-2 font-mono-num text-slate-600">{r.mobile || "—"}</td>
                    <td className="px-3 py-2 text-slate-700">{r.service_name || "—"}</td>
                    <td className="px-3 py-2 text-xs text-red-700 italic max-w-[260px]">
                      <div className="line-clamp-2" title={r.urgent_reason || ""}>{r.urgent_reason || "—"}</div>
                    </td>
                    <td className="px-3 py-2 text-slate-600">{r.operator || "—"}</td>
                    <td className="px-3 py-2">
                      <span className="inline-flex px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-amber-100 text-amber-700 border border-amber-200">
                        {r.status || "Pending"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right font-mono-num text-red-600 font-semibold">{inr(r.balance)}</td>
                    <td className="px-3 py-2">
                      <div className="flex gap-1 justify-end">
                        {r.mobile && (
                          <>
                            <a href={`tel:${r.mobile}`} className="p-1.5 hover:bg-emerald-100 rounded text-emerald-700" title="Call"><PhoneCall className="h-4 w-4" /></a>
                            <button onClick={() => openWhatsApp(r)} className="p-1.5 hover:bg-green-100 rounded text-green-700" title="WhatsApp"><MessageSquare className="h-4 w-4" /></button>
                          </>
                        )}
                        <button
                          onClick={() => clearUrgent(r)}
                          className="p-1.5 hover:bg-slate-100 rounded text-slate-600"
                          title="Clear urgent flag"
                          data-testid={`urgent-clear-${r.id}`}
                        >
                          <X className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
