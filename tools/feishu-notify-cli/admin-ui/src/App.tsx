import { NavLink, Route, Routes } from "react-router-dom";
import Control from "./pages/Control";
import Dashboard from "./pages/Dashboard";
import Logs from "./pages/Logs";

const NAV = [
  { to: "/", label: "总览" },
  { to: "/control", label: "运行控制" },
  { to: "/logs", label: "日志" },
];

export default function App() {
  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>fnotify</h1>
        <div className="sub">飞书 Bridge 后管</div>
        <nav className="nav">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === "/"}
              className={({ isActive }) => (isActive ? "active" : "")}
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/control" element={<Control />} />
          <Route path="/logs" element={<Logs />} />
        </Routes>
      </main>
    </div>
  );
}