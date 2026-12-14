import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";

export default function Login() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ username: "", password: "", totp: "" });

  const login = useMutation({
    mutationFn: () => api("/auth/login", { method: "POST", body: form }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["me"] }),
  });

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={(e) => { e.preventDefault(); login.mutate(); }}>
        <div className="brand">
          <span className="brand-mark">M</span>
          <span className="brand-name">MailHub</span>
        </div>
        <p className="login-sub">All your inboxes, one calm place.</p>

        <label>
          Username
          <input value={form.username} onChange={update("username")} autoComplete="username" autoFocus />
        </label>
        <label>
          Password
          <input type="password" value={form.password} onChange={update("password")}
                 autoComplete="current-password" />
        </label>
        <label>
          Authenticator code <span className="optional">(if enabled)</span>
          <input value={form.totp} onChange={update("totp")} inputMode="numeric" maxLength={6}
                 autoComplete="one-time-code" placeholder="123456" />
        </label>

        {login.isError && <p className="error">{login.error.message}</p>}
        <button className="btn btn-primary" disabled={login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}