// The API sends UTC times without a "Z" (e.g. "2026-12-12T01:30:00").
// Adding "Z" tells JavaScript it's UTC, so it converts to IST correctly.
function toDate(value) {
  if (!value) return null;
  return new Date(value.endsWith("Z") ? value : value + "Z");
}

export function formatListDate(value) {
  const date = toDate(value);
  if (!date) return "";
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  if (date.getFullYear() === now.getFullYear()) {
    return date.toLocaleDateString([], { day: "numeric", month: "short" });
  }
  return date.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
}

export function formatFullDate(value) {
  const date = toDate(value);
  return date ? date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
}

export function formatSize(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

// Split a plain-text email into the new part and its quoted history
export function splitQuoted(text) {
  const lines = (text || "").split("\n");
  const index = lines.findIndex(
    (line, i) => /^On .+wrote:\s*$/.test(line.trim()) || (i > 0 && line.startsWith(">"))
  );
  if (index === -1) return { own: text || "", quoted: "" };
  return {
    own: lines.slice(0, index).join("\n").trimEnd(),
    quoted: lines.slice(index).join("\n"),
  };
}