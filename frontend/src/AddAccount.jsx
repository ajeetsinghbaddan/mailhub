import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";

const PRESETS = {
  gmail: {
    label: "Gmail", imap_host: "imap.gmail.com", smtp_host: "smtp.gmail.com",
    hint: "Use an App Password, not your normal password: myaccount.google.com/apppasswords (needs 2-Step Verification on).",
  },
  zoho: {
    label: "Zoho", imap_host: "imappro.zoho.in", smtp_host: "smtppro.zoho.in",
    hint: "Business accounts use imappro/smtppro. Personal @zoho.in accounts: change to imap.zoho.in / smtp.zoho.in. Enable IMAP in Zoho Mail settings first.",
  },
  hostinger: {
    label: "Hostinger", imap_host: "imap.hostinger.com", smtp_host: "smtp.hostinger.com",
    hint: "Use the mailbox password you set in hPanel.",
  },
  yahoo: {
    label: "Yahoo", imap_host: "imap.mail.yahoo.com", smtp_host: "smtp.mail.yahoo.com",
    hint: "Generate an app password in Yahoo Account Security.",
  },
  other: {
    label: "Other", imap_host: "", smtp_host: "",
    hint: "Find the IMAP and SMTP settings in your email provider's help pages.",
  },
};

export const COLORS = ["#6366f1", "#10b981", "#f59e0b", "#ec4899", "#3b82f6", "#ef4444", "#14b8a6", "#8b5cf6"];

export default function AddAccount({ onClose }) {
  const queryClient = useQueryClient();
  const [provider, setProvider] = useState("gmail");
  const [showServer, setShowServer] = useState(false);
  const [form, setForm] = useState({
    email: "", display_name: "", password: "", color: COLORS[0],
    imap_host: PRESETS.gmail.imap_host, imap_port: 993,
    smtp_host: PRESETS.gmail.smtp_host, smtp_port: 465,
  });

  const connect = useMutation({
    mutationFn: () =>
      api("/accounts", {
        method: "POST",
        body: {
          ...form,
          email: form.email.trim(),
          display_name: form.display_name.trim() || null,
          imap_port: Number(form.imap_port),
          smtp_port: Number(form.smtp_port),
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["accounts"] });
      onClose();
    },
  });

  // Close with Escape
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const pickProvider = (key) => {
    setProvider(key);
    setForm({ ...form, imap_host: PRESETS[key].imap_host, smtp_host: PRESETS[key].smtp_host });
    setShowServer(key === "other");
  };

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <form
        className="modal"
        onMouseDown={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); connect.mutate(); }}
      >
        <h2 className="card-title">Connect an email account</h2>

        <div className="provider-row">
          {Object.entries(PRESETS).map(([key, p]) => (
            <button key={key} type="button" className={`chip ${provider === key ? "active" : ""}`}
                    onClick={() => pickProvider(key)}>
              {p.label}
            </button>
          ))}
        </div>
        <p className="hint">{PRESETS[provider].hint}</p>

        <label>
          Email address
          <input type="email" required value={form.email} onChange={update("email")} autoFocus
                 placeholder="you@company.com" />
        </label>
        <label>
          Name in sidebar <span className="optional">(optional)</span>
          <input value={form.display_name} onChange={update("display_name")} placeholder="e.g. Zlice" />
        </label>
        <label>
          Password / App password
          <input type="password" required value={form.password} onChange={update("password")}
                 autoComplete="off" />
        </label>

        <div className="field">
          <span className="field-label">Colour</span>
          <div className="swatches">
            {COLORS.map((c) => (
              <button key={c} type="button" aria-label={`Colour ${c}`}
                      className={`swatch ${form.color === c ? "active" : ""}`}
                      style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />
            ))}
          </div>
        </div>

        <button type="button" className="link-btn" onClick={() => setShowServer(!showServer)}>
          {showServer ? "▾" : "▸"} Server settings
        </button>
        {showServer && (
          <div className="server-grid">
            <label>IMAP server<input required value={form.imap_host} onChange={update("imap_host")} /></label>
            <label>Port<input type="number" required value={form.imap_port} onChange={update("imap_port")} /></label>
            <label>SMTP server<input required value={form.smtp_host} onChange={update("smtp_host")} /></label>
            <label>Port<input type="number" required value={form.smtp_port} onChange={update("smtp_port")} /></label>
          </div>
        )}

        {connect.isError && <p className="error">{connect.error.message}</p>}

        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={connect.isPending}>
            {connect.isPending ? "Testing connection…" : "Connect"}
          </button>
        </div>
      </form>
    </div>
  );
}