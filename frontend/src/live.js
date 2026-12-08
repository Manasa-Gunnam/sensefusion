// Live connection to the backend. Reconnects automatically.
export function connect(onMessage, onStatus) {
  let ws;
  let closed = false;
  let retry;

  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onopen = () => onStatus(true);
    ws.onmessage = (e) => onMessage(JSON.parse(e.data));
    ws.onclose = () => {
      onStatus(false);
      if (!closed) retry = setTimeout(open, 1500);
    };
    ws.onerror = () => ws.close();
  };

  open();
  return () => {
    closed = true;
    clearTimeout(retry);
    if (ws) ws.close();
  };
}

export const post = (path) => fetch(path, { method: "POST" }).catch(() => {});
