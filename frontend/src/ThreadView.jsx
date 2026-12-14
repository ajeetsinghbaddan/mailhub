import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";
import Avatar from "./Avatar.jsx";
import EmailFrame from "./EmailFrame.jsx";
import { formatFullDate, formatSize, splitQuoted } from "./format.js";
import {
  ArchiveIcon, ForwardIcon, PaperclipIcon, ReplyAllIcon, ReplyIcon, StarIcon, TrashIcon,
} from "./icons.jsx";

const names = (list) => (list ?? []).map((a) => a.name || a.email).join(", ");


// ── Drafts for reply / reply all / forward ──
function withPrefix(prefix, subject) {
  const s = subject || "";
  return new RegExp(`^${prefix}:`, "i").test(s) ? s : `${prefix}: ${s}`;
}

function quote(m) {
  const own = splitQuoted(m.body_text).own || m.snippet || "";
  const lines = own.split("\n").map((line) => `> ${line}`).join("\n");
  return `\n\nOn ${formatFullDate(m.sent_at)}, ${m.from_name || m.from_email} wrote:\n${lines}`;
}

function replyDraft(m, thread, myEmail, replyAll) {
  const me = myEmail.toLowerCase();
  const notMe = (list) => (list ?? []).map((a) => a.email).filter((e) => e && e.toLowerCase() !== me);
  const sentByMe = (m.from_email || "").toLowerCase() === me;

  const to = sentByMe ? notMe(m.to) : [m.from_email, ...(replyAll ? notMe(m.to) : [])];
  const cc = replyAll ? notMe(m.cc) : [];

  return {
    title: replyAll ? "Reply all" : "Reply",
    account_id: thread.account_id,
    to: [...new Set(to)].join(", "),
    cc: cc.join(", "),
    subject: withPrefix("Re", thread.subject),
    quote: quote(m),
    reply_to_message_id: m.id,
  };
}

function forwardDraft(m, thread) {
  const from = m.from_name ? `${m.from_name} <${m.from_email}>` : m.from_email;
  return {
    title: "Forward",
    account_id: thread.account_id,
    attachments: m.attachments.filter((a) => !a.content_id),
    subject: withPrefix("Fwd", thread.subject),
    quote:
      `\n\n---------- Forwarded message ----------\n` +
      `From: ${from}\nDate: ${formatFullDate(m.sent_at)}\nSubject: ${thread.subject ?? ""}\nTo: ${names(m.to)}\n\n` +
      (m.body_text || m.snippet || ""),
  };
}

function PlainBody({ text }) {
  const [open, setOpen] = useState(false);
  const { own, quoted } = splitQuoted(text);
  return (
    <>
      {own && <pre className="plain">{own}</pre>}
      {quoted && (
        <button type="button" className="quote-toggle" onClick={() => setOpen(!open)}
                title={open ? "Hide quoted text" : "Show quoted text"}>
          •••
        </button>
      )}
      {quoted && open && <pre className="plain quoted">{quoted}</pre>}
    </>
  );
}

export default function ThreadView({ threadId, accounts, onAction, onCompose }) {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["thread", threadId],
    queryFn: () => api(`/threads/${threadId}`),
  });

  const markRead = useMutation({
    mutationFn: () => api(`/threads/${threadId}/read`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["threads"] });
      queryClient.invalidateQueries({ queryKey: ["thread", threadId] });
    },
  });

  const star = useMutation({
    mutationFn: ({ id, value }) => api(`/messages/${id}`, { method: "PATCH", body: { is_starred: value } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["thread", threadId] }),
  });

  const hasUnread = data?.messages.some((m) => !m.is_read) ?? false;
  useEffect(() => {
    if (hasUnread) markRead.mutate();
  }, [threadId, hasUnread]); // eslint-disable-line react-hooks/exhaustive-deps

  if (isLoading) {
    return (
      <div className="thread">
        <div className="thread-header"><div className="sk sk-line" style={{ width: "55%", height: 22 }} /></div>
        <div className="message">
          <div className="sk sk-line" style={{ width: "30%" }} />
          <div className="sk sk-line" />
          <div className="sk sk-line" style={{ width: "80%" }} />
        </div>
      </div>
    );
  }
  if (isError) return <div className="empty-state"><p>{error.message}</p></div>;

  const count = data.messages.length;
  const last = data.messages[count - 1];
  const myEmail = accounts.find((a) => a.id === data.account_id)?.email ?? "";

  return (
    <div className="thread">
      <header className="thread-header">
        <div className="thread-title">
          <h1>{data.subject || "(no subject)"}</h1>
          <span className="meta">{count} message{count > 1 ? "s" : ""}</span>
        </div>
        <div className="thread-actions">
          <button className="btn" onClick={() => onAction("archive")} title="Archive (e)">
            <ArchiveIcon size={16} /> Archive
          </button>
          <button className="btn btn-danger" onClick={() => onAction("trash")} title="Delete (#)">
            <TrashIcon size={16} /> Delete
          </button>
        </div>
      </header>

      <div className="messages">
        {data.messages.map((m) => {
          const files = m.attachments.filter((a) => !a.content_id);
          return (
            <article key={m.id} className="message">
              <div className="message-head">
                <Avatar name={m.from_name} email={m.from_email} size={40} />
                <div className="message-from">
                  <div className="from-line">
                    <strong>{m.from_name || m.from_email}</strong>
                    {m.from_name && <span className="meta truncate">{m.from_email}</span>}
                  </div>
                  <div className="meta truncate">
                    to {names(m.to) || "—"}{m.cc?.length ? ` · cc ${names(m.cc)}` : ""}
                  </div>
                </div>
                <span className="meta nowrap">{formatFullDate(m.sent_at)}</span>
                <button className={`icon-btn star ${m.is_starred ? "on" : ""}`} title="Star"
                        onClick={() => star.mutate({ id: m.id, value: !m.is_starred })}>
                  <StarIcon size={17} fill={m.is_starred ? "currentColor" : "none"} />
                </button>
              </div>

              <div className="message-body">
                {m.body_html ? (
                  <EmailFrame html={m.body_html} attachments={m.attachments} />
                ) : (
                  <PlainBody text={m.body_text} />
                )}
              </div>

              {files.length > 0 && (
                <div className="attachments">
                  {files.map((a) => (
                    <a key={a.id} className="attachment" href={`/api/attachments/${a.id}`}>
                      <PaperclipIcon size={15} />
                      <span className="truncate">{a.filename}</span>
                      <span className="meta nowrap">{formatSize(a.size)}</span>
                    </a>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </div>

      <div className="reply-bar">
        <button className="btn" onClick={() => onCompose(replyDraft(last, data, myEmail, false))}>
          <ReplyIcon size={16} /> Reply
        </button>
        <button className="btn" onClick={() => onCompose(replyDraft(last, data, myEmail, true))}>
          <ReplyAllIcon size={16} /> Reply all
        </button>
        <button className="btn" onClick={() => onCompose(forwardDraft(last, data))}>
          <ForwardIcon size={16} /> Forward
        </button>
      </div>
    </div>
  );
}