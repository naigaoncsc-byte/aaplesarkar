import { useEffect, useState, useCallback } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { CalendarClock, MessageSquare, PhoneCall, ExternalLink, X, RefreshCw, History } from "lucide-react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { formatBill } from "@/lib/format";

const inr = (n) => "Rs. " + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });

function daysOverdue(dateStr) {
  if (!dateStr) return 0;
  const then = new Date(dateStr + "T00:00:00").getTime();
  const now = Date.now();
  if (Number.isNaN(then)) return 0;
  return Math.max(0, Math.floor((now - then) / (1000 * 60 * 60 * 24)));
}

export default function OverdueFollowUpsDialog({ open, onOpenChange, onCountChange }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const nav = useNavigate();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      // Yesterday and earlier = overdue (customer's promised date has passed)
      const yesterday = (() => {
        const d = new Date(); d.setDate(d.getDate() - 1);
        return d.toISOString().slice(0, 10);
      })();
      const { data } = await api.get("/follow-ups", {
        params: { status: "pending", date_to: yesterday },
      });
      setItems(data || []);
      if (typeof onCountChange === "function") onCountChange((data || []).length);
    } catch {
      setItems([]);
      if (typeof onCountChange === "function") onCountChange(0);
    } finally { setLoading(false); }
  }, [onCountChange]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (open) load(); }, [open, load]);

  const openWhatsApp = (r) => {
    const raw = String(r.mobile || "").replace(/\D/g, "");
    if (!raw) return;
    const phone = raw.length === 10 ? `91${raw}` : raw;
    const promised = r.follow_up_date;
    const msg = `Hello ${r.customer_name || "Sir/Madam"},%0A%0AAs per our conversation, the payment for ${formatBill(r.doc_no)} (${r.service_name || "service"}) was promised on ${promised}. Your pending balance of ${inr(r.balance)} is still outstanding.%0A%0AKindly clear at your earliest convenience.%0A%0AThank you,%0ASHREE SAMARTH CONSULTANCY`;
    window.open(`https://wa.me/${phone}?text=${msg}`, "_blank");
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="bg-white max-w-5xl max-h-[85vh] overflow-hidden flex flex-col p-0"
        data-testid="overdue-followups-dialog"
      >
        <DialogHeader className="px-6 pt-6 pb-4 border-b border-red-200 bg-gradient-to-r from-red-50 to-white">
          <DialogTitle className="flex items-center gap-2 text-red-900">
            <CalendarClock className="h-5 w-5 text-red-600" />
            Overdue Follow-Ups — Broken Promises
          </DialogTitle>
          <DialogDescription className="text-slate-600">
            {items.length > 0
              ? `${items.length} customer${items.length > 1 ? "s" : ""} promised to pay by a past date but the balance is still outstanding.`
              : loading
              ? "Loading overdue follow-ups…"
              : "No overdue follow-ups. Every promised date is in the future."}
          </DialogDescription>
        </DialogHeader>

        <div className="flex-1 overflow-auto px-6 py-4">
          {items.length === 0 && !loading ? (
            <div className="flex flex-col items-center justify-center py-16 text-slate-400">
              <CalendarClock className="h-12 w-12 text-emerald-500 mb-3" />
              <div className="text-sm font-semibold text-slate-600">All caught up!</div>
              <div className="text-xs">No follow-ups have broken promised dates.</div>
            </div>
          ) : (
            <table className="w-full text-sm crm-table" data-testid="overdue-followups-table">
              <thead className="bg-slate-50 text-slate-600 text-[10px] uppercase tracking-wider sticky top-0">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold">Customer</th>
                  <th className="px-3 py-2 text-left font-semibold">Mobile</th>
                  <th className="px-3 py-2 text-left font-semibold">Doc No</th>
                  <th className="px-3 py-2 text-left font-semibold">Service</th>
                  <th className="px-3 py-2 text-right font-semibold">Balance</th>
                  <th className="px-3 py-2 text-left font-semibold">Promised</th>
                  <th className="px-3 py-2 text-right font-semibold">Days Late</th>
                  <th className="px-3 py-2 text-left font-semibold">Last Note</th>
                  <th className="px-3 py-2 text-right font-semibold w-40">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((r) => (
                  <tr key={r.id} data-testid={`overdue-fu-row-${r.id}`}>
                    <td className="px-3 py-2 font-semibold text-slate-800">{r.customer_name || "—"}</td>
                    <td className="px-3 py-2 font-mono-num text-slate-700">{r.mobile || "—"}</td>
                    <td className="px-3 py-2 font-mono-num text-slate-600">{formatBill(r.doc_no)}</td>
                    <td className="px-3 py-2 text-slate-600 text-xs">{r.service_name || "—"}</td>
                    <td className="px-3 py-2 text-right font-mono-num font-bold text-red-600">{inr(r.balance)}</td>
                    <td className="px-3 py-2 text-xs text-slate-700">{r.follow_up_date}</td>
                    <td className="px-3 py-2 text-right">
                      <span className="inline-flex px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-red-100 text-red-700 border border-red-200">
                        {daysOverdue(r.follow_up_date)}d
                      </span>
                    </td>
                    <td className="px-3 py-2 text-slate-600 text-xs max-w-xs truncate" title={r.last_note}>{r.last_note || "—"}</td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-1.5 justify-end">
                        <Button
                          size="sm"
                          onClick={() => openWhatsApp(r)}
                          className="h-7 px-2 bg-emerald-600 hover:bg-emerald-700 text-white text-[11px]"
                          data-testid={`overdue-wa-${r.id}`}
                        >
                          <MessageSquare className="h-3 w-3 mr-1" /> WhatsApp
                        </Button>
                        <a href={`tel:${r.mobile}`} className="p-1 rounded hover:bg-slate-100" title="Call"><PhoneCall className="h-3.5 w-3.5 text-emerald-700" /></a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="px-6 py-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between">
          <div className="text-[11px] text-slate-500">
            To add a new note or extend the promised date, open the <span className="font-semibold">Follow-Up</span> page.
          </div>
          <div className="flex items-center gap-2">
            <Button
              onClick={load}
              disabled={loading}
              variant="outline"
              className="h-8 text-xs font-semibold"
              data-testid="overdue-followups-refresh"
            >
              <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </Button>
            <Button
              onClick={() => { onOpenChange(false); nav("/app/follow-up"); }}
              className="h-8 bg-[color:var(--brand-navy)] hover:bg-slate-800 text-white text-xs font-semibold"
              data-testid="overdue-followups-open-page"
            >
              <ExternalLink className="h-3.5 w-3.5 mr-1.5" /> Open Follow-Up Page
            </Button>
            <Button
              onClick={() => onOpenChange(false)}
              className="h-8 bg-[#2E77E6] hover:bg-[#2361C4] text-white text-xs font-semibold"
              data-testid="overdue-followups-close"
            >
              <X className="h-3.5 w-3.5 mr-1.5" /> Close
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
