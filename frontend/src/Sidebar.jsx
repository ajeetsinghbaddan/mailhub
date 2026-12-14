import { api } from "./api.js";
import Avatar from "./Avatar.jsx";
import { InboxIcon, LayersIcon, LogoutIcon, PenIcon, SendIcon, SettingsIcon } from "./icons.jsx";

const FOLDERS = [
  { role: "inbox", label: "Inbox", Icon: InboxIcon },
  { role: "sent", label: "Sent", Icon: SendIcon },
];

export default function Sidebar({
  user, accounts, folder, accountId,
  onFolder, onAccount, onCompose, onAddAccount, onManageAccounts,
}) {
  const logout = async () => {
    await api("/auth/logout", { method: "POST" });
    window.location.reload();
  };

  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark">M</span>
        <span className="brand-name">MailHub</span>
      </div>

      <button className="compose-btn" onClick={onCompose} title="Compose (c)">
        <PenIcon size={17} />
        <span className="nav-label">Compose</span>
      </button>

      <nav className="nav-group">
        <p className="nav-title">Mailboxes</p>
        {FOLDERS.map(({ role, label, Icon }) => (
          <button key={role} className={`nav ${folder === role ? "active" : ""}`} onClick={() => onFolder(role)}>
            <Icon />
            <span className="nav-label">{label}</span>
          </button>
        ))}
      </nav>

      <nav className="nav-group">
        <div className="nav-title-row">
          <p className="nav-title">Accounts</p>
          <button className="icon-btn" onClick={onManageAccounts} title="Manage accounts">
            <SettingsIcon size={15} />
          </button>
        </div>
        <button className={`nav ${accountId === null ? "active" : ""}`} onClick={() => onAccount(null)}>
          <LayersIcon />
          <span className="nav-label">All accounts</span>
        </button>
        {accounts.map((a) => (
          <button key={a.id} className={`nav ${accountId === a.id ? "active" : ""}`}
                  onClick={() => onAccount(a.id)} title={a.email}>
            <span className="dot" style={{ background: a.color, boxShadow: `0 0 0 3px ${a.color}33` }} />
            <span className="nav-label">{a.display_name || a.email}</span>
          </button>
        ))}
        <button className="nav nav-add" onClick={onAddAccount}>
          <span className="plus">+</span>
          <span className="nav-label">Add account</span>
        </button>
      </nav>

      <div className="spacer" />

      <div className="user-card">
        <Avatar name={user.username} size={30} />
        <span className="nav-label">{user.username}</span>
        <button className="icon-btn" onClick={logout} title="Sign out"><LogoutIcon size={16} /></button>
      </div>
    </aside>
  );
}