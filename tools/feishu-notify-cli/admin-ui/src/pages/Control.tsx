import { useEffect, useState } from "react";
import { api } from "../api";

export default function Control() {
  const [harness, setHarness] = useState("codex");
  const [readOnly, setReadOnly] = useState(true);
  const [options, setOptions] = useState<
    { id: string; label: string; allowed: boolean }[]
  >([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    Promise.all([api.bridgeConfig(), api.harnesses()])
      .then(([cfg, hs]) => {
        setHarness(cfg.default_harness);
        setReadOnly(cfg.read_only);
        setOptions(hs);
      })
      .catch((e) => setErr(String(e)));
  }, []);

  async function save() {
    setErr("");
    setMsg("");
    try {
      const res = await api.patchBridge({
        default_harness: harness,
        read_only: readOnly,
      });
      setMsg(
        res.reloaded
          ? "已保存并重载 Bridge"
          : "已保存",
      );
    } catch (e) {
      setErr(String(e));
    }
  }

  return (
    <>
      <h2>运行控制</h2>
      <div className="card">
        <div className="row" style={{ marginBottom: "0.75rem" }}>
          <label>Harness</label>
          <select
            value={harness}
            onChange={(e) => setHarness(e.target.value)}
          >
            {options.map((o) => (
              <option key={o.id} value={o.id} disabled={!o.allowed}>
                {o.label}
                {!o.allowed ? "（只读不可用）" : ""}
              </option>
            ))}
          </select>
        </div>
        <div className="row" style={{ marginBottom: "0.75rem" }}>
          <label>
            <input
              type="checkbox"
              checked={readOnly}
              onChange={(e) => setReadOnly(e.target.checked)}
            />{" "}
            飞书入站只读
          </label>
        </div>
        <button className="btn primary" type="button" onClick={save}>
          保存并重载 Bridge
        </button>
        {msg && <p className="ok">{msg}</p>}
        {err && <p className="err">{err}</p>}
      </div>
      <p className="hint">
        命令行等效：<code>fnotify monitor status</code> ·{" "}
        <code>fnotify monitor restart</code>
      </p>
    </>
  );
}