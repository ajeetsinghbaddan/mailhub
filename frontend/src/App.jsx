import { useQuery } from "@tanstack/react-query";
import { api } from "./api.js";
import Login from "./Login.jsx";
import MailApp from "./MailApp.jsx";
import Setup from "./Setup.jsx";

export default function App() {
  const setup = useQuery({ queryKey: ["setup"], queryFn: () => api("/auth/setup") });
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api("/auth/me"),
    enabled: setup.data?.needs_setup === false,
  });

  if (setup.isError) {
    return (
      <div className="center">
        <div>
          <p>Can't reach the server. Is the backend running?</p>
          <button className="btn" onClick={() => setup.refetch()}>Try again</button>
        </div>
      </div>
    );
  }
  if (!setup.data) return <div className="center">Loading…</div>;
  if (setup.data.needs_setup) return <Setup />;

  if (me.isError) return <Login />;
  if (!me.data) return <div className="center">Loading…</div>;
  return <MailApp user={me.data} />;
}