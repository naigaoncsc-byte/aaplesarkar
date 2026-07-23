import { useEffect, useMemo, useState } from "react";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Save, Check } from "lucide-react";
import { useSearchParams } from "react-router-dom";

export default function RolePermissions() {
  const [users, setUsers] = useState([]);
  const [selected, setSelected] = useState("");
  const [schema, setSchema] = useState({ modules: [], actions: [] });
  const [perms, setPerms] = useState({});
  const [params] = useSearchParams();

  useEffect(() => {
    (async () => {
      const [u, s] = await Promise.all([api.get("/users"), api.get("/permissions/schema")]);
      setUsers(u.data);
      setSchema(s.data);
      const initialUser = params.get("user") || u.data.find((x) => x.role === "staff")?.id || u.data[0]?.id;
      if (initialUser) setSelected(initialUser);
    })();
    // eslint-disable-next-line
  }, []);

  useEffect(() => {
    if (!selected) return;
    api.get(`/users/${selected}/permissions`).then((r) => setPerms(r.data.permissions || {}));
  }, [selected]);

  const selectedUser = useMemo(() => users.find((u) => u.id === selected), [users, selected]);
  const isAdminUser = selectedUser?.role === "admin";

  const toggle = (module, action) => {
    if (isAdminUser) return;
    setPerms((p) => ({
      ...p,
      [module]: { ...(p[module] || {}), [action]: !((p[module] || {})[action]) },
    }));
  };

  const toggleRow = (module) => {
    if (isAdminUser) return;
    const cur = perms[module] || {};
    const allOn = schema.actions.every((a) => cur[a]);
    const next = {};
    schema.actions.forEach((a) => (next[a] = !allOn));
    setPerms((p) => ({ ...p, [module]: next }));
  };

  const toggleColumn = (action) => {
    if (isAdminUser) return;
    const allOn = schema.modules.every((m) => (perms[m] || {})[action]);
    const next = { ...perms };
    schema.modules.forEach((m) => {
      next[m] = { ...(next[m] || {}), [action]: !allOn };
    });
    setPerms(next);
  };

  const save = async () => {
    try {
      await api.put(`/users/${selected}/permissions`, { permissions: perms });
      toast.success("Permissions saved");
    } catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
  };

  return (
    <div className="space-y-4" data-testid="role-permissions-page">
      <div className="bg-white border border-slate-200 rounded-md p-4 flex flex-wrap items-center gap-3">
        <Select value={selected} onValueChange={setSelected}>
          <SelectTrigger className="h-10 w-72 bg-amber-50 border-amber-300" data-testid="perm-user-select">
            <SelectValue placeholder="Select staff" />
          </SelectTrigger>
          <SelectContent className="bg-white">
            {users.map((u) => (
              <SelectItem key={u.id} value={u.id}>
                {u.name} — {u.role} ({u.email})
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button
          onClick={save}
          disabled={isAdminUser}
          className="h-10 bg-[color:var(--brand-teal)] hover:bg-[color:var(--brand-teal-hover)] text-white"
          data-testid="perm-save-btn"
        >
          <Save className="h-4 w-4 mr-1.5" /> Save Permission
        </Button>
        <div className="flex-1" />
        {isAdminUser && (
          <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-1.5">
            * Admins already have full access — no extra permissions needed.
          </div>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-100 text-slate-700 text-[11px] uppercase tracking-wider">
                <th className="px-3 py-3 text-left font-semibold w-64 sticky left-0 bg-slate-100 z-10">Menu</th>
                {schema.actions.map((a) => (
                  <th key={a} className="px-3 py-3 text-center font-semibold">
                    <button
                      onClick={() => toggleColumn(a)}
                      className="uppercase tracking-wider hover:text-[color:var(--brand-teal)] transition-colors"
                      data-testid={`perm-col-${a}`}
                    >{a}</button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {schema.modules.map((m) => {
                const row = perms[m] || {};
                const allOn = schema.actions.every((a) => row[a]);
                return (
                  <tr key={m} className={allOn ? "bg-emerald-50/40" : ""}>
                    <td className="px-3 py-2 sticky left-0 bg-inherit z-10">
                      <button
                        onClick={() => toggleRow(m)}
                        className="text-left font-semibold text-slate-800 hover:text-[color:var(--brand-teal)] transition-colors"
                        data-testid={`perm-row-${m.replace(/\s+/g, "-").toLowerCase()}`}
                      >{m}</button>
                    </td>
                    {schema.actions.map((a) => {
                      const on = !!row[a] || isAdminUser;
                      return (
                        <td key={a} className="px-3 py-2 text-center">
                          <button
                            onClick={() => toggle(m, a)}
                            disabled={isAdminUser}
                            data-testid={`perm-${m.replace(/\s+/g, "-").toLowerCase()}-${a}`}
                            className={`h-6 w-6 rounded border transition-all duration-200 flex items-center justify-center mx-auto ${
                              on
                                ? "bg-[color:var(--brand-teal)] border-[color:var(--brand-teal)] text-white"
                                : "bg-white border-slate-300 hover:border-slate-500"
                            }`}
                          >
                            {on && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
