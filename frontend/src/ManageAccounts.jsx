import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";
import { COLORS } from "./AddAccount.jsx";
import { TrashIcon, XIcon } from "./icons.jsx";

export default function ManageAccounts({ accounts, onClose, onAdd }) {
  const [selectedId, setSelectedId] = useState(accounts[0]?.id ?? null);
  const selected = accounts.find((a) => a.id === selectedId);

  const status = useQuery({
    queryKey: ["sync-status"],
    queryFn: () => api("/accounts/status"),
    refetchInterval: 5000,
  });

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className="modal modal-wide" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-title-row">
          <h2 className="card-title">Accounts</h2>
          <button className="icon-btn" onClick={onClose} title="Close"><XIcon size={16} /></button>
        </div>

        <div className="manage">
          <div className="manage-list">
            {accounts.map((a) => (
              <button key={a.id} className={`manage-item ${a.id === selectedId ? "active" : ""}`}
                      onClick={() => setSelectedId(a.id)}>
                <span className="dot" style={{ background: a.color }} />
                <span className="truncate">{a.display_name || a.email}</span>
              </button>
            ))}
            <button className="link-btn" onClick={onAdd}>+ Add account</button>
          </div>

          {selected ? (
            <AccountForm
              key={selected.id}
              account={selected}
              syncStatus={status.data?.find((s) => s.account_id === selected.id)}
              onRemoved={() => setSelectedId(null)}
            />
          ) : (
            <div className="empty-list">Select an account</div>
          )}
        </div>
      </div>
    </div>
  );
}

function AccountForm({ account, syncStatus, onRemoved }) {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState(false);
  const [form, setForm] = useState({
    display_name: account.display_name ?? "",
    color: account.color,
    password: "",
    username: account.username ?? account.email,
    imap_host: account.imap_host ?? "",
    imap_port: account.imap_port ?? 993,
    smtp_host: account.smtp_host ?? "",
    smtp_port: account.smtp_port ?? 465,
  });

  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, imap_port: Number(form.imap_port), smtp_port: Number(form.smtp_port) };
      if (!body.password) delete body.password; // blank = keep current password
      return api(`/accounts/${account.id}`, { method: "PATCH", body });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["accounts"] });
      setForm((f) => ({ ...f, password: "" }));
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    },
  });

  const remove = useMutation({
    mutationFn: () => api(`/accounts/${account.id}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["accounts"] });
      queryClient.invalidateQueries({ queryKey: ["threads"] });
      onRemoved();
    },
  });

  const confirmRemove = () => {
    const ok = window.confirm(
      `Remove ${account.email} from MailHub?\n\nIts emails are removed from MailHub only. Nothing is deleted on the mail server.`
    );
    if (ok) remove.mutate();
  };

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const statusText = syncStatus?.status ?? "not running";
  const statusClass = statusText.startsWith("error") ? "err" : syncStatus ? "ok" : "";

  return (
    <form className="manage-form" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <div>
        <strong>{account.email}</strong>
        <div className="status-line">
          <span className={`status-dot ${statusClass}`} /> Sync: {statusText}
        </div>
      </div>

      <label>
        Your name <span className="optional">(sender name + sidebar label)</span>
        <input value={form.display_name} onChange={update("display_name")} placeholder="e.g. Shahid Mollick" />
      </label>

      <div className="field">
        <span>Colour</span>
        <div className="swatches">
          {COLORS.map((c) => (
            <button key={c} type="button" aria-label={`Colour ${c}`}
                    className={`swatch ${form.color.toLowerCase() === c ? "active" : ""}`}
                    style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />
          ))}
        </div>
      </div>

      <label>
        New password <span className="optional">(leave blank to keep the current one)</span>
        <input type="password" value={form.password} onChange={update("password")} autoComplete="new-password" />
      </label>

      <label>
        Username
        <input value={form.username} onChange={update("username")} />
      </label>

      <div className="server-grid">
        <label>IMAP server<input required value={form.imap_host} onChange={update("imap_host")} /></label>
        <label>Port<input type="number" required value={form.imap_port} onChange={update("imap_port")} /></label>
        <label>SMTP server<input required value={form.smtp_host} onChange={update("smtp_host")} /></label>
        <label>Port<input type="number" required value={form.smtp_port} onChange={update("smtp_port")} /></label>
      </div>

      {save.isError && <p className="error">{save.error.message}</p>}
      {remove.isError && <p className="error">{remove.error.message}</p>}

      <div className="modal-actions spread">
        <button type="button" className="btn btn-danger" onClick={confirmRemove} disabled={remove.isPending}>
          <TrashIcon size={15} /> {remove.isPending ? "Removing…" : "Remove account"}
        </button>
        <div className="actions-right">
          {saved && <span className="saved">Saved ✓</span>}
          <button className="btn btn-primary" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save changes"}
          </button>
        </div>
      </div>
    </form>
  );
}