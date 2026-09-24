import { useEffect, useState } from "react";

export default function App() {
  const [ready, setReady] = useState<string>("comprobando...");

  useEffect(() => {
    fetch("/healthz")
      .then((r) => r.json())
      .then((d) => setReady(d.status))
      .catch(() => setReady("error"));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "2rem" }}>
      <h1>LocalStem Studio</h1>
      <p>Fase 0 · hola mundo. Backend: <span data-testid="health">{ready}</span></p>
    </main>
  );
}