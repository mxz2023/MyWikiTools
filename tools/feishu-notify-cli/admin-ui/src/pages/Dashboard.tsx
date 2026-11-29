import { useEffect, useState } from "react";
import { api } from "../api";

export default function Dashboard() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api
      .monitorStatus()
      .then(setData)
      .catch((e) => setErr(String(e)));
  }, []);

  const services = (data?.services as { id: string; running: boolean; url?: string }[]) ?? [];
  const hints = (data?.hints as string[]) ?? [];

  return (
    <>
      <h2>总览</h2>
      {err && <p className="err">{err}</p>}
      <div className="card grid">
        {services.map((s) => (
          <div className="stat" key={s.id}>
            <strong>{s.running ? "运行中" : "未运行"}</strong>
            <span>{s.id}</span>
          </div>
        ))}
        <div className="stat">
          <strong>{String(data?.harness ?? "—")}</strong>
          <span>harness</span>
        </div>
        <div className="stat">
          <strong>{data?.read_only ? "是" : "否"}</strong>
          <span>只读</span>
        </div>
      </div>
      <div className="card">
        <p className="hint">提示</p>
        <ul>
          {hints.map((h) => (
            <li key={h}>{h}</li>
          ))}
        </ul>
      </div>
    </>
  );
}