import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";

export default function Setup() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ username: "", password: "", confirm: "" });
  const [twoFactor, setTwoFactor] = useState(null); // { secret, qr } when 2FA is on
  const [code, setCode] = useState("");
  const [formError, setFormError] = useState("");

  const enable2fa = useMutation({
    mutationFn: () =>
      api(`/auth/setup/totp?${new URLSearchParams({ username: form.username || "MailHub" })}`, {
        method: "POST",
      }),
    onSuccess: (data) => setTwoFactor(data),
  });

  const create = useMutation({
    mutationFn: () =>
      api("/auth/setup", {
        method: "POST",
        body: {
          username: form.username.trim(),
          password: form.password,
          totp_secret: twoFactor?.secret ?? null,
          totp_code: twoFactor ? code : null,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["setup"] });
      queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  const toggle2fa = () => {
    if (twoFactor) {
      setTwoFactor(null);
      setCode("");
    } else {
      enable2fa.mutate();
    }
  };

  const submit = (event) => {
    event.preventDefault();
    if (form.username.trim().length < 3) return setFormError("Username must be at least 3 characters.");
    if (form.password.length < 12) return setFormError("Password must be at least 12 characters.");
    if (form.password !== form.confirm) return setFormError("Passwords don't match.");
    if (twoFactor && code.length !== 6) return setFormError("Enter the 6-digit code from your authenticator app.");
    setFormError("");
    create.mutate();
  };

  const error =
    formError ||
    (create.isError && create.error.message) ||
    (enable2fa.isError && enable2fa.error.message);

  return (
    <div className="login-page">
      <form className="login-card setup-card" onSubmit={submit}>
        <div className="brand">
          <span className="brand-mark">M</span>
          <span className="brand-name">MailHub</span>
        </div>

        <div>
          <h2 className="card-title">Create your account</h2>
          <p className="login-sub">First-time setup. This will be the only login for this MailHub.</p>
        </div>

        <label>
          Username
          <input value={form.username} onChange={update("username")} autoComplete="username" autoFocus />
        </label>
        <label>
          Password <span className="optional">(min 12 characters)</span>
          <input type="password" value={form.password} onChange={update("password")} autoComplete="new-password" />
        </label>
        <label>
          Confirm password
          <input type="password" value={form.confirm} onChange={update("confirm")} autoComplete="new-password" />
        </label>

        <div className="toggle-row">
          <div>
            <strong>Two-factor authentication</strong>
            <p className="meta">Ask for a 6-digit code from your phone when signing in.</p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={Boolean(twoFactor)}
            className={`switch ${twoFactor ? "on" : ""}`}
            onClick={toggle2fa}
            disabled={enable2fa.isPending}
          >
            <span />
          </button>
        </div>

        {twoFactor && (
          <div className="totp-box">
            <div className="qr">
              <img src={twoFactor.qr} alt="QR code for your authenticator app" width={152} height={152} />
            </div>
            <div className="totp-steps">
              <p><strong>1.</strong> Scan with Google Authenticator, Microsoft Authenticator or Authy.</p>
              <p className="meta">Can't scan? Enter this key instead:</p>
              <code className="secret">{twoFactor.secret}</code>
              <label>
                <span><strong>2.</strong> Enter the 6-digit code</span>
                <input
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                  inputMode="numeric"
                  maxLength={6}
                  placeholder="123456"
                  autoComplete="one-time-code"
                />
              </label>
            </div>
          </div>
        )}

        {error && <p className="error">{error}</p>}

        <button className="btn btn-primary" disabled={create.isPending}>
          {create.isPending ? "Creating account…" : "Create account"}
        </button>
      </form>
    </div>
  );
}