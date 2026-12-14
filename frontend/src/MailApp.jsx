import { useEffect, useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api.js";
import AddAccount from "./AddAccount.jsx";
import Compose from "./Compose.jsx";
import { InboxIcon } from "./icons.jsx";
import ManageAccounts from "./ManageAccounts.jsx";
import Sidebar from "./Sidebar.jsx";
import ThreadList from "./ThreadList.jsx";
import ThreadView from "./ThreadView.jsx";
import { useLiveUpdates } from "./useLiveUpdates.js";

const FOLDER_TITLES = { inbox: "Inbox", sent: "Sent" };

export default function MailApp({ user }) {
  const queryClient = useQueryClient();
  const [folder, setFolder] = useState("inbox");
  const [accountId, setAccountId] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [compose, setCompose] = useState(null); // null = closed, otherwise the draft
  const [modal, setModal] = useState(null);     // null | "add" | "manage"
  const [toast, setToast] = useState("");

  useLiveUpdates();

  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api("/accounts") });
  const accountList = accounts.data ?? [];

  const listKey = ["threads", folder, accountId];
  const threads = useInfiniteQuery({
    queryKey: listKey,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ folder });
      if (accountId) params.set("account_id", accountId);
      if (pageParam) params.set("before", pageParam);
      return api(`/threads?${params}`);
    },
    initialPageParam: null,
    getNextPageParam: (lastPage) => lastPage.next_before,
  });
  const items = useMemo(() => threads.data?.pages.flatMap((p) => p.items) ?? [], [threads.data]);

  const move = useMutation({
    mutationFn: ({ id, action }) => api(`/threads/${id}/${action}`, { method: "POST" }),
    onMutate: async ({ id }) => {
      await queryClient.cancelQueries({ queryKey: listKey });
      const previous = queryClient.getQueryData(listKey);
      queryClient.setQueryData(listKey, (data) =>
        data && {
          ...data,
          pages: data.pages.map((p) => ({ ...p, items: p.items.filter((t) => t.id !== id) })),
        }
      );
      return { previous };
    },
    onError: (_error, _vars, context) => queryClient.setQueryData(listKey, context.previous),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["threads"] }),
  });

  const moveThread = (id, action) => {
    if (id === selectedId) {
      const index = items.findIndex((t) => t.id === id);
      const next = items[index + 1] ?? items[index - 1];
      setSelectedId(next ? next.id : null);
    }
    move.mutate({ id, action });
  };

  // A fresh _id each time means a new Compose window (see `key` below)
  const openCompose = (draft = {}) => setCompose({ ...draft, _id: Date.now() });

  // Auto-hide the toast after 3 seconds
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 3000);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const onKeyDown = (event) => {
      if (modal || compose) return;
      if (event.target.closest("input, textarea, select, [contenteditable]")) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;

      const index = items.findIndex((t) => t.id === selectedId);
      if (event.key === "j") setSelectedId(items[Math.min(index + 1, items.length - 1)]?.id ?? null);
      else if (event.key === "k") setSelectedId(items[Math.max(index - 1, 0)]?.id ?? null);
      else if (event.key === "e" && selectedId) moveThread(selectedId, "archive");
      else if (event.key === "#" && selectedId) moveThread(selectedId, "trash");
      else if (event.key === "c") openCompose({ account_id: accountId ?? undefined });
      else if (event.key === "Escape") setSelectedId(null);
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  return (
    <div className="app">
      <Sidebar
        user={user}
        accounts={accountList}
        folder={folder}
        accountId={accountId}
        onFolder={(value) => { setFolder(value); setSelectedId(null); }}
        onAccount={(value) => { setAccountId(value); setSelectedId(null); }}
        onCompose={() => openCompose({ account_id: accountId ?? undefined })}
        onAddAccount={() => setModal("add")}
        onManageAccounts={() => setModal("manage")}
      />
      <ThreadList
        title={FOLDER_TITLES[folder]}
        query={threads}
        items={items}
        accounts={accountList}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onMove={moveThread}
      />
      <main className="reader">
        {selectedId ? (
          <ThreadView
            key={selectedId}
            threadId={selectedId}
            accounts={accountList}
            onAction={(action) => moveThread(selectedId, action)}
            onCompose={openCompose}
          />
        ) : (
          <div className="empty-state">
            <div className="empty-icon"><InboxIcon size={28} /></div>
            <h3>No conversation selected</h3>
            <p>Pick one from the list, or use your keyboard.</p>
            <div className="kbd-row">
              <kbd>c</kbd> compose · <kbd>j</kbd><kbd>k</kbd> move · <kbd>e</kbd> archive · <kbd>#</kbd> delete
            </div>
          </div>
        )}
      </main>

      {compose && (
        <Compose
          key={compose._id}
          accounts={accountList}
          initial={compose}
          onClose={() => setCompose(null)}
          onSent={() => { setCompose(null); setToast("Message sent"); }}
        />
      )}
      {modal === "add" && <AddAccount onClose={() => setModal(null)} />}
      {modal === "manage" && (
        <ManageAccounts accounts={accountList} onClose={() => setModal(null)} onAdd={() => setModal("add")} />
      )}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}