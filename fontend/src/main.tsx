import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Play,
  Search,
  ChevronRight,
  X,
  CheckCircle2,
  Boxes,
  FileSpreadsheet,
  Folder,
  ScanText,
  Mail,
  ClipboardCheck,
  LayoutGrid,
  Terminal,
  ArrowRight,
} from "lucide-react";
import "@fontsource/be-vietnam-pro/latin-400.css";
import "@fontsource/be-vietnam-pro/vietnamese-400.css";
import "@fontsource/be-vietnam-pro/latin-600.css";
import "@fontsource/be-vietnam-pro/vietnamese-600.css";
import "./style.css";

import Submission from "./Submission";
import { Vnpt, useVnpt } from "./Vnpt";
type Task = {
  sample: boolean;
  name: string;
  split: string;
  mode: string;
  instruction: string;
};
const labels = {
  idle: "Chưa chạy",
  queued: "Chờ",
  running: "Đang chạy",
  passed: "Đạt",
  failed: "Lỗi",
};
type Result = {
  status: keyof typeof labels;
  steps: { title: string; error: string }[];
  ms?: number;
};
type Run = { running: boolean; results: Record<string, Result> };
const groups = [
  "Tất cả tác vụ",
  "Kho & bán hàng",
  "Bảng tính & kế toán",
  "Tệp & hệ thống",
  "Đọc chứng từ",
  "Thư & nghiệp vụ",
  "Xử lý yêu cầu",
];
const icons = [
  LayoutGrid,
  Boxes,
  FileSpreadsheet,
  Folder,
  ScanText,
  Mail,
  ClipboardCheck,
];
async function request(path: string, names?: string[]) {
  const r = await fetch(
    "/api/" + path,
    names
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(names),
        }
      : undefined,
  );
  if (!r.ok) throw Error("HTTP " + r.status);
  return r.json();
}

function App() {
  const api = useVnpt();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [run, setRun] = useState<Run>({ running: false, results: {} });
  const [group, setGroup] = useState(0),
    [query, setQuery] = useState(""),
    [split, setSplit] = useState("all"),
    [mode, setMode] = useState(""),
    [selected, select] = useState<Task>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    let off = false,
      timer: number;
    async function poll() {
      try {
        if (!tasks.length) setTasks(await request("tasks"));
        const state = await request("run");
        if (!off) {
          setRun(state);
          setError("");
          timer = window.setTimeout(poll, state.running ? 250 : 2000);
        }
      } catch {
        if (!off) {
          setError("Mất kết nối với Python. Đang thử lại…");
          timer = window.setTimeout(poll, 2000);
        }
      }
    }
    poll();
    return () => {
      off = true;
      clearTimeout(timer);
    };
  }, [tasks.length, busy]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") select(undefined);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const pool = tasks.filter((t) => split === "all" || t.split === split);
  const belongs = (t: Task, i: number) =>
    !i || t.name.startsWith("d" + i + ".");
  const visible = pool.filter(
    (t) =>
      belongs(t, group) &&
      (!mode || mode === t.mode) &&
      t.name.includes(query.trim().toLowerCase().replaceAll(" ", "-")),
  );
  const status = (t: Task) => run.results[t.name]?.status || "idle";
  const count = (s: string) => visible.filter((t) => status(t) === s).length;
  const done = count("passed") + count("failed");
  const locked = busy || run.running;
  async function start(list: Task[]) {
    setBusy(true);
    try {
      setRun(
        await request(
          "run",
          list.map((t) => t.name),
        ),
      );
      setError("");
    } catch {
      setError("Không thể bắt đầu lượt kiểm tra.");
    } finally {
      setBusy(false);
    }
  }
  const detail = selected && run.results[selected.name];
  return (
    <>
      <header>
        <strong>
          <span className="logo">
            <Activity />
          </span>{" "}
          Track 2 Lab
        </strong>
        <span className="brand">VNPT AI Hackathon 2026</span>
        <span className="online">
          <i className={error ? "failed" : "passed"} />
          {error ? "Mất kết nối" : "Máy cục bộ"}
        </span>
      </header>
      <div className="shell">
        <nav>
          <h4>Nhóm tác vụ</h4>
          {groups.map((title, i) => {
            const Icon = icons[i];
            return (
              <button
                key={i}
                className={i === group ? "active" : ""}
                onClick={() => setGroup(i)}
              >
                <Icon size={18} />
                {title}
                <small>{pool.filter((t) => belongs(t, i)).length}</small>
              </button>
            );
          })}
          <div className="note">
            <Terminal size={18} /> Python · Track 2<br />
            Bộ đề public-100
          </div>
        </nav>
        <main>
          <div className="row title">
            <div>
              <h1>Kiểm thử bộ đề</h1>
              <p>
                Kiểm tra cấu trúc, cấu hình và checksum. Không gọi AI hay chấm
                điểm.
              </p>
            </div>
            <button
              className="primary"
              disabled={locked || !visible.length}
              onClick={() => start(visible)}
            >
              <Play size={16} fill="currentColor" />
              {locked
                ? "Đang kiểm tra…"
                : "Chạy kiểm tra (" + visible.length + ")"}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <Submission />
          <Vnpt api={api} />
          <section className="progress">
            <div className="row">
              <strong>
                {group ? "D" + group + " · " : ""}
                {groups[group]}
              </strong>
              <span className="total">
                {done} / {visible.length} đã kiểm tra
              </span>
            </div>
            <div className="track">
              {visible.map((t) => (
                <button
                  key={t.name}
                  aria-label={t.name}
                  title={t.name + " · " + labels[status(t)]}
                  className={status(t)}
                  onClick={() => select(t)}
                />
              ))}
            </div>
            <div className="legend">
              {(["passed", "failed", "running", "idle"] as const).map((s) => (
                <span key={s}>
                  <i className={s} />
                  {s === "idle" ? "Còn lại" : labels[s]}{" "}
                  <b>{count(s) + (s === "idle" ? count("queued") : 0)}</b>
                </span>
              ))}
            </div>
          </section>
          <div className="row tools">
            <div className="tabs">
              {[
                ["all", "Tất cả"],
                ["examples", "Ví dụ"],
                ["public", "Public"],
              ].map(([v, label]) => (
                <button
                  key={v}
                  className={v === split ? "chosen" : ""}
                  onClick={() => setSplit(v)}
                >
                  {label}
                </button>
              ))}
            </div>
            <label>
              <Search size={17} />
              <input
                aria-label="Tìm tác vụ"
                placeholder="Tìm mã tác vụ…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <select
              aria-label="Môi trường"
              value={mode}
              onChange={(e) => setMode(e.target.value)}
            >
              <option value="">Mọi môi trường</option>
              {["Web", "GUI", "X11", "File"].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </div>
          <section className="list">
            <div className="grid head">
              <span>Tác vụ</span>
              <span>Bộ đề</span>
              <span>Môi trường</span>
              <span>Trạng thái</span>
              <span>Thời gian</span>
            </div>
            {visible.map((t) => (
              <button
                className="grid item"
                key={t.name}
                onClick={() => select(t)}
              >
                <span>
                  <b className={"tag " + t.name.slice(0, 2)}>
                    {t.name.slice(0, 2).toUpperCase()}
                  </b>
                  {t.name.slice(3)}
                </span>
                <span>{t.split === "public" ? "Public" : "Ví dụ"}</span>
                <span>{t.mode}</span>
                <span>
                  <i className={status(t)} />
                  {labels[status(t)]}
                </span>
                <span>
                  {run.results[t.name]?.ms != null
                    ? run.results[t.name].ms + " ms"
                    : "—"}
                </span>
                <ChevronRight size={16} />
              </button>
            ))}
            {!visible.length && (
              <p>
                {tasks.length ? "Không có tác vụ phù hợp." : "Đang tải bộ đề…"}
              </p>
            )}
          </section>
        </main>
      </div>
      {selected && (
        <div className="shade" onClick={() => select(undefined)}>
          <aside
            role="dialog"
            aria-label="Chi tiết tác vụ"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row">
              <strong>{selected.name}</strong>
              <button aria-label="Đóng" onClick={() => select(undefined)}>
                <X />
              </button>
            </div>
            <h3>
              <i className={status(selected)} />
              {labels[status(selected)]}
            </h3>
            {detail?.steps.map((s) => (
              <p key={s.title}>
                {s.error ? "✗" : <CheckCircle2 size={15} color="#14936d" />}{" "}
                {s.title} {s.error}
              </p>
            ))}
            <button
              className="primary"
              disabled={locked}
              onClick={() => start([selected])}
            >
              Kiểm tra riêng bài này <ArrowRight size={16} />
            </button>
            <Vnpt api={api} task={selected} />
            <h3>Đề bài</h3>
            <article>{selected.instruction}</article>
          </aside>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
