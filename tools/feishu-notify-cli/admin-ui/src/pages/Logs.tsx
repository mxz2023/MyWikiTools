import { useEffect, useState } from "react";
import { api } from "../api";

export default function Logs() {
  const [service, setService] = useState("bridge");
  const [q, setQ] = useState("");
  const [text, setText] = useState("");
  const [path, setPath] = useState("");

  function load() {
    api.logs(service, 120, q).then((body) => {
      setPath(body.path ?? "");
      setText((body.lines ?? []).join("\n") || (body.hint ?? "(空)"));
    });
  }

  useEffect(() => {
    load();
  }, [service]);

  return (
    <>
      <h2>日志</h2>
      <div className="row" style={{ marginBottom: "0.75rem" }}>
        <select value={service} onChange={(e) => setService(e.target.value)}>
          <option value="bridge">bridge</option>
          <option value="admin">admin</option>
        </select>
        <input
          type="search"
          placeholder="关键字"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <button className="btn" type="button" onClick={load}>
          刷新
        </button>
      </div>
      {path && <p className="hint">{path}</p>}
      <div className="log-box">{text}</div>
    </>
  );
}