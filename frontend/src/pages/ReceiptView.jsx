import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import axios from "axios";
import { Printer, MessageCircle, Loader2 } from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function ReceiptView() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    axios
      .get(`${API}/public/receipts/${id}`)
      .then((r) => setData(r.data))
      .catch((e) => setErr(e?.response?.data?.detail || "Receipt not found"));
  }, [id]);

  if (err) return <div className="p-10 text-center text-red-600 font-semibold">{err}</div>;
  if (!data) return (
    <div className="p-10 flex items-center justify-center gap-2 text-slate-400">
      <Loader2 className="h-4 w-4 animate-spin" /> Loading receipt…
    </div>
  );

  const r = data.receipt;
  const i = data.issuer || {};
  const shareUrl = window.location.href;

  const doPrint = () => window.print();

  const doWhatsApp = () => {
    const msg = [
      `*${i.name}* — Receipt Slip`,
      i.phone ? `Contact: ${i.phone}` : "",
      i.address ? `Address: ${i.address}` : "",
      ``,
      `*Receipt No:* ${shortDocNo(r.doc_no)}`,
      `*Date:* ${formatDate(r.doc_date)}`,
      `*Customer:* ${r.customer_name || "-"}`,
      `*Mobile:* ${r.mobile || "-"}`,
      `*Service:* ${r.service_name || "-"}`,
      ``,
      `View / verify: ${shareUrl}`,
      ``,
      `Thank you for your Service!`,
    ].filter(Boolean).join("\n");
    const number = (r.mobile || "").replace(/\D/g, "");
    const numPart = number ? `91${number}` : "";
    const url = `https://wa.me/${numPart}?text=${encodeURIComponent(msg)}`;
    window.open(url, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="min-h-screen bg-slate-100 py-6 px-4 print:bg-white print:py-0">
      <div className="max-w-2xl mx-auto">
        {/* Action bar (hidden when printing) */}
        <div className="flex justify-end gap-2 mb-4 print:hidden">
          <button
            onClick={doWhatsApp}
            data-testid="receipt-whatsapp-btn"
            className="h-10 px-4 rounded-md bg-[#25D366] hover:bg-[#1FB258] text-white font-semibold flex items-center gap-2 shadow-sm"
          >
            <MessageCircle className="h-4 w-4" /> Send via WhatsApp
          </button>
          <button
            onClick={doPrint}
            data-testid="receipt-print-btn"
            className="h-10 px-4 rounded-md bg-slate-800 hover:bg-slate-900 text-white font-semibold flex items-center gap-2 shadow-sm"
          >
            <Printer className="h-4 w-4" /> Print
          </button>
        </div>

        {/* Receipt Card */}
        <div className="bg-white rounded-md shadow-sm border border-slate-200 overflow-hidden print:shadow-none print:border-0" data-testid="receipt-slip">
          {/* Header */}
          <div className="px-6 py-5 border-b border-slate-200 flex items-start gap-5">
            <div className="shrink-0 border border-slate-200 rounded p-2 bg-white text-center">
              <QRCodeSVG value={shareUrl} size={82} level="M" includeMargin={false} />
              <div className="text-[9px] text-slate-500 mt-1 tracking-wide">Scan to verify</div>
            </div>
            <div className="flex-1 min-w-0">
              <h1 className="font-display text-2xl font-black tracking-tight text-slate-900 leading-tight">
                {i.name || "SHREE SAMARTH CONSULTANCY"}
              </h1>
              {i.phone && (
                <div className="text-sm text-slate-600 mt-1">
                  <span className="font-semibold">Contact:</span> <span className="font-mono-num">{i.phone}</span>
                </div>
              )}
              {i.address && (
                <div className="text-sm text-slate-600 mt-1 leading-snug">
                  <span className="font-semibold">Address:</span> {i.address}
                  {i.phone ? <span>. <span className="font-semibold">Contact:</span> <span className="font-mono-num">{i.phone}</span></span> : null}
                </div>
              )}
              {i.email && (
                <div className="text-xs text-slate-500 mt-1"><span className="font-semibold">Email:</span> {i.email}</div>
              )}
            </div>
          </div>

          {/* Receipt No / Date */}
          <div className="px-6 py-4 grid grid-cols-2 border-b border-slate-200 text-sm">
            <div>Receipt No: <span className="font-bold font-mono-num text-slate-900">{shortDocNo(r.doc_no)}</span></div>
            <div className="text-right">Date: <span className="font-bold text-slate-900">{formatDate(r.doc_date)}</span></div>
          </div>

          {/* Customer / Mobile */}
          <div className="px-6 py-4 grid grid-cols-2 border-b border-slate-200 text-sm">
            <div>Customer: <span className="font-bold uppercase tracking-wide text-slate-900">{r.customer_name || "-"}</span></div>
            <div className="text-right">Mobile: <span className="font-bold font-mono-num text-slate-900">{r.mobile || "-"}</span></div>
          </div>

          {/* Service Table */}
          <div className="px-6 py-4">
            <div className="border border-slate-200 rounded-md overflow-hidden">
              <div className="bg-slate-50 px-4 py-2 border-b border-slate-200 font-semibold text-slate-700 text-sm">
                Service Name
              </div>
              <div className="px-4 py-3">
                <div className="font-semibold text-slate-900">{r.service_name || "-"}</div>
                {r.application_id && (
                  <div className="text-xs text-slate-500 italic mt-0.5">{r.application_id}</div>
                )}
              </div>
            </div>
          </div>

          {/* Footer */}
          <div className="px-6 py-4 border-t border-slate-200 text-center text-xs text-slate-500 space-y-1">
            {i.working_hours && (
              <div>Working Days: <span className="text-slate-700">{i.working_hours}</span></div>
            )}
            <div className="italic">Note: Documents, certificates, and cards will not be issued without providing a receipt.</div>
            <div className="pt-3 flex items-center justify-center gap-3 text-slate-600">
              <span className="font-semibold">Thank you for your Service!</span>
              <span className="text-slate-300">|</span>
              <span>System Generated on: {formatDateTime(r.created_at)}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function formatDate(iso) {
  if (!iso) return "-";
  try {
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
  } catch { return iso; }
}
function shortDocNo(v) {
  if (!v) return "-";
  const parts = String(v).split("/");
  const last = parts[parts.length - 1] || String(v);
  const m = last.match(/\d+/);
  return (m ? m[0] : last).padStart(7, "0");
}
function formatDateTime(iso) {
  if (!iso) return "-";
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch { return iso; }
}
