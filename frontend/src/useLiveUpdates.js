import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";

export function useLiveUpdates() {
  const queryClient = useQueryClient();

  useEffect(() => {
    const source = new EventSource("/api/events");
    source.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === "new_mail") {
        queryClient.invalidateQueries({ queryKey: ["threads"] });
      }
    };
    return () => source.close();
  }, [queryClient]);
}