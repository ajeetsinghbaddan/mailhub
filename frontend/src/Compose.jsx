import { useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "./api.js";
import { formatSize } from "./format.js";
import { PaperclipIcon, SendIcon, TrashIcon, XIcon } from "./icons.jsx";

const MAX_TOTAL_BYTES = 18 * 1024 * 1024;
const splitAddresses = (text) => text.split(/[,;]/).map((s) => s.trim()).filter(Boolean);

export default function Compose({ accounts, initial, onClose, onSent }) {
  const startingValues = {
    account_id: String(initial.account_id ?? accounts[0]?.id ?? ""),
    to: initial.to ?? "",
    cc: initial.cc ?? "",
    bcc: "",
    subject: initial.subject ?? "",
    body: initial.body ?? "",
  };
  const [form, setForm] = useState(startingValues);
  const [showCc, setShowCc] = useState(Boolean(initial.cc));
  const [showQuote, setShowQuote] = useState(false);
  const [formError, setFormError] = useState("");
  const [files, setFiles] = useState([]);
  const [forwarded, setForwarded] = useState(initial.attachments ?? []);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);

  const totalBytes =
    files.reduce((sum, f) => sum + f.size, 0) + forwarded.reduce((sum, a) => sum + (a.size || 0), 0);
  const overLimit = totalBytes > MAX_TOTAL_BYTES;

  const send = useMutation({
    mutationFn: () => {
      const data = new FormData();
      data.append("payload", JSON.stringify({
        account_id: Number(form.account_id),
        to: splitAddresses(form.to),
        cc: splitAddresses(form.cc),
        bcc: splitAddresses(form.bcc),
        subject: form.subject,
        body: form.body + (initial.quote ?? ""),   // your text + the quoted original
        reply_to_message_id: initial.reply_to_message_id ?? null,
        forward_attachment_ids: forwarded.map((a) => a.id),
      }));
      files.forEach((file) => data.append("files", file));
      return api("/send", { method: "POST", body: data });
    },
    onSuccess: onSent,
  });

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const addFiles = (fileList) => setFiles((current) => [...current, ...Array.from(fileList)]);
  const isDirty = JSON.stringify(form) !== JSON.stringify(startingValues) || files.length > 0;

  const discard = () => {
    if (!isDirty || window.confirm("Discard this message?")) onClose();
  };

  const submit = (event) => {
    event?.preventDefault();
    if (!form.account_id) return setFormError("Add an email account first.");
    if (splitAddresses(form.to).length === 0) return setFormError("Add at least one recipient.");
    if (overLimit) return setFormError(`Attachments are over ${formatSize(MAX_TOTAL_BYTES)}. Remove some files.`);
    setFormError("");
    send.mutate();
  };

  const onKeyDown = (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") submit(event);
    else if (event.key === "Escape") discard();
  };

  // Ctrl+V with an image or file on the clipboard → attach it
  const onPaste = (event) => {
    if (event.clipboardData.files.length > 0) {
      event.preventDefault();
      addFiles(event.clipboardData.files);
    }
  };

  const onDragOver = (event) => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    setDragging(true);
  };
  const onDragLeave = (event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
  };
  const onDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    if (event.dataTransfer.files.length) addFiles(event.dataTransfer.files);
  };

  const error = formError || (send.isError && send.error.message);
  const hasAttachments = files.length > 0 || forwarded.length > 0;

  return (
    <form className="compose" onSubmit={submit} onKeyDown={onKeyDown} onPaste={onPaste}
          onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      {dragging && <div className="drop-overlay">Drop files to attach</div>}

      <header className="compose-head">
        <span>{initial.title ?? "New message"}</span>
        <button type="button" className="icon-btn" onClick={discard} title="Close (Esc)">
          <XIcon size={16} />
        </button>
      </header>

      <div className="compose-row">
        <span>From</span>
        <select value={form.account_id} onChange={update("account_id")}>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.display_name ? `${a.display_name} <${a.email}>` : a.email}
            </option>
          ))}
        </select>
      </div>
      <div className="compose-row">
        <span>To</span>
        <input value={form.to} onChange={update("to")} autoFocus={!initial.to}
               placeholder="name@example.com, another@example.com" />
        {!showCc && (
          <button type="button" className="link-btn" onClick={() => setShowCc(true)}>Cc / Bcc</button>
        )}
      </div>
      {showCc && (
        <>
          <div className="compose-row">
            <span>Cc</span>
            <input value={form.cc} onChange={update("cc")} />
          </div>
          <div className="compose-row">
            <span>Bcc</span>
            <input value={form.bcc} onChange={update("bcc")} />
          </div>
        </>
      )}
      <div className="compose-row">
        <span>Subject</span>
        <input value={form.subject} onChange={update("subject")} />
      </div>

      <div className="compose-body-wrap">
        <textarea className="compose-body" value={form.body} onChange={update("body")}
                  autoFocus={Boolean(initial.to)} placeholder="Write your message…  (paste or drop files to attach)" />
        {initial.quote && (
          <>
            <button type="button" className="quote-toggle" onClick={() => setShowQuote(!showQuote)}
                    title={showQuote ? "Hide quoted text" : "Show quoted text"}>
              •••
            </button>
            {showQuote && <pre className="quoted-preview">{initial.quote.trim()}</pre>}
          </>
        )}
      </div>

      {hasAttachments && (
        <div className="compose-attachments">
          {forwarded.map((a) => (
            <span key={`fwd-${a.id}`} className="att-chip">
              <PaperclipIcon size={13} />
              <span className="truncate">{a.filename}</span>
              <span className="meta">{formatSize(a.size)}</span>
              <button type="button" aria-label={`Remove ${a.filename}`}
                      onClick={() => setForwarded(forwarded.filter((x) => x.id !== a.id))}>
                <XIcon size={12} />
              </button>
            </span>
          ))}
          {files.map((file, index) => (
            <span key={`new-${index}-${file.name}`} className="att-chip">
              <PaperclipIcon size={13} />
              <span className="truncate">{file.name}</span>
              <span className="meta">{formatSize(file.size)}</span>
              <button type="button" aria-label={`Remove ${file.name}`}
                      onClick={() => setFiles(files.filter((_, i) => i !== index))}>
                <XIcon size={12} />
              </button>
            </span>
          ))}
        </div>
      )}

      {error && <p className="error compose-error">{error}</p>}

      <footer className="compose-foot">
        <button className="btn btn-primary" disabled={send.isPending}>
          <SendIcon size={15} /> {send.isPending ? (hasAttachments ? "Uploading & sending…" : "Sending…") : "Send"}
        </button>
        <button type="button" className="icon-btn" title="Attach files" onClick={() => fileInput.current.click()}>
          <PaperclipIcon size={17} />
        </button>
        <input
          ref={fileInput}
          type="file"
          multiple
          hidden
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <span className={`meta ${overLimit ? "over" : ""}`}>
          {hasAttachments ? `${formatSize(totalBytes)} of ${formatSize(MAX_TOTAL_BYTES)}` : "Ctrl + Enter to send"}
        </span>
        <button type="button" className="icon-btn" onClick={discard} title="Discard">
          <TrashIcon size={16} />
        </button>
      </footer>
    </form>
  );
}