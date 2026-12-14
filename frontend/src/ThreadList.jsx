import { useEffect, useMemo, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import Avatar from "./Avatar.jsx";
import { formatListDate } from "./format.js";
import { ArchiveIcon, PaperclipIcon, TrashIcon } from "./icons.jsx";

const ROW_HEIGHT = 88;

function SkeletonRow() {
  return (
    <div className="row skeleton">
      <span className="sk sk-avatar" />
      <div className="row-main">
        <div className="sk sk-line" style={{ width: "40%" }} />
        <div className="sk sk-line" style={{ width: "75%" }} />
        <div className="sk sk-line" style={{ width: "90%" }} />
      </div>
    </div>
  );
}

export default function ThreadList({ title, query, items, accounts, selectedId, onSelect, onMove }) {
  const scrollRef = useRef(null);
  const colors = useMemo(() => Object.fromEntries(accounts.map((a) => [a.id, a.color])), [accounts]);

  const virtualizer = useVirtualizer({
    count: items.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 10,
  });
  const rows = virtualizer.getVirtualItems();
  const lastVisible = rows.length ? rows[rows.length - 1].index : -1;

  const { hasNextPage, isFetchingNextPage, fetchNextPage } = query;
  useEffect(() => {
    if (lastVisible >= items.length - 10 && hasNextPage && !isFetchingNextPage) fetchNextPage();
  }, [lastVisible, items.length, hasNextPage, isFetchingNextPage, fetchNextPage]);

  useEffect(() => {
    const index = items.findIndex((t) => t.id === selectedId);
    if (index >= 0) virtualizer.scrollToIndex(index, { align: "auto" });
  }, [selectedId]); // eslint-disable-line react-hooks/exhaustive-deps

  const unread = items.filter((t) => t.unread_count > 0).length;

  return (
    <section className="list">
      <header className="list-header">
        <h2>{title}</h2>
        {unread > 0 && <span className="meta">{unread} unread</span>}
      </header>

      <div className="list-scroll" ref={scrollRef}>
        {query.isLoading && Array.from({ length: 8 }, (_, i) => <SkeletonRow key={i} />)}
        {!query.isLoading && items.length === 0 && <div className="empty-list">Nothing here. Enjoy the quiet ✨</div>}

        <div style={{ height: virtualizer.getTotalSize(), position: "relative" }}>
          {rows.map((row) => {
            const t = items[row.index];
            return (
              <div
                key={t.id}
                className={`row ${t.id === selectedId ? "selected" : ""} ${t.unread_count ? "unread" : ""}`}
                style={{ position: "absolute", top: 0, left: 0, width: "100%", height: ROW_HEIGHT,
                         transform: `translateY(${row.start}px)` }}
                onClick={() => onSelect(t.id)}
              >
                <Avatar name={t.from_name} email={t.from_email} />
                <div className="row-main">
                  <div className="row-top">
                    <span className="from">{t.from_name || t.from_email}</span>
                    {t.message_count > 1 && <span className="pill">{t.message_count}</span>}
                    <span className="date">{formatListDate(t.last_message_at)}</span>
                  </div>
                  <div className="subject">
                    {t.unread_count > 0 && <span className="unread-dot" />}
                    <span className="truncate">{t.subject || "(no subject)"}</span>
                  </div>
                  <div className="snippet">
                    {t.has_attachments && <PaperclipIcon size={13} />}
                    <span className="truncate">{t.snippet}</span>
                  </div>
                </div>

                <span className="account-bar" style={{ background: colors[t.account_id] }} />

                <div className="row-actions">
                  <button className="icon-btn" title="Archive (e)"
                          onClick={(e) => { e.stopPropagation(); onMove(t.id, "archive"); }}>
                    <ArchiveIcon size={16} />
                  </button>
                  <button className="icon-btn" title="Delete (#)"
                          onClick={(e) => { e.stopPropagation(); onMove(t.id, "trash"); }}>
                    <TrashIcon size={16} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        {isFetchingNextPage && <div className="loading-more">Loading more…</div>}
      </div>
    </section>
  );
}