import { useEffect, useState } from "react";
import { PackageCheck } from "lucide-react";
import "./submission.css";

type State = {
  active: boolean;
  action: string;
  batch: string;
  code: number | null;
  configured: boolean;
  jobs: string[];
  archives: Record<string, number>;
  lines: string[];
};
const actions = {
  doctor: "Kiểm tra môi trường",
  oracle: "Chạy Oracle",
  agent: "Thử TeamAgent",
  run: "Chạy 100 bài",
  resume: "Chạy tiếp",
  pack: "Đóng gói ZIP",
};
type Action = keyof typeof actions;
export default function Submission() {
  const [info, setInfo] = useState<State>();
  const [batch, setBatch] = useState("");
  const [parallel, setParallel] = useState(2);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let closed = false;
    async function update() {
      try {
        const r = await fetch("/api/submission");
        if (!r.ok) throw Error();
        const data = await r.json();
        if (!closed) setInfo(data);
      } catch {
        if (!closed) setInfo(undefined);
      }
    }
    update();
    const t = setInterval(update, 2500);
    return () => {
      closed = true;
      clearInterval(t);
    };
  }, []);
  async function run(action: Action) {
    const official = ["run", "resume", "pack"].includes(action);
    if (official && !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}$/.test(batch)) {
      setError(
        "Mã tối đa 40 ký tự, bắt đầu bằng chữ ASCII hoặc số, cho phép thêm - và _.",
      );
      return;
    }
    const note = {
      doctor: "Có thể tải khoảng 1,3 GB image Docker.",
      oracle: "Chạy 6 ví dụ bằng Docker.",
      agent: "Chạy 6 ví dụ qua gateway, có dùng token.",
      run: "Chạy batch chính thức trên 100 bài, có dùng token. TeamAgent hiện mới có công cụ shell.",
      resume: "Chạy lại các lượt đủ điều kiện, có dùng token.",
      pack: "Tạo ZIP trong kit. Chưa tải lên cổng thi.",
    };
    if (
      !confirm(
        actions[action] +
          (official ? " · " + batch : "") +
          "?\n" +
          note[action],
      )
    )
      return;
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/submission", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, batch, parallel }),
      });
      const data = await r.json();
      if (!r.ok) setError(data.error);
      else setInfo(data);
    } catch {
      setError("Không kết nối được với backend.");
    } finally {
      setBusy(false);
    }
  }
  const button = (k: Action) => (
    <button disabled={!info || busy || info.active} onClick={() => run(k)}>
      {actions[k]}
    </button>
  );
  const zip = info?.archives[batch];
  return (
    <details className="submission">
      <summary>
        <PackageCheck size={19} /> Nộp bài Track 2{" "}
        <span>
          {!info
            ? "Đang kết nối"
            : info.active
              ? "Đang chạy " + info.action
              : info.configured
                ? "Đã có .env.team"
                : "Thiếu .env.team"}
        </span>
      </summary>
      <div className="panel">
        <h3>1. Kiểm tra trước khi chạy</h3>
        <p>
          Ubuntu WSL · Docker · Harbor 0.27.0. Doctor có thể tải image. Oracle
          cần đạt 1,0 trên từng ví dụ. TeamAgent dùng token.
        </p>
        <div>
          {button("doctor")}
          {button("oracle")}
          {button("agent")}
        </div>
        <h3>2. Batch chính thức</h3>
        <p>
          Mỗi bài public một lượt. Nếu gián đoạn, dùng lại mã để chạy tiếp.
          Không ghép lượt từ nhiều batch.
        </p>
        <div>
          <label>
            Mã batch
            <input
              list="jobs"
              value={batch}
              placeholder="Ví dụ b0005"
              maxLength={40}
              onChange={(e) => {
                setBatch(e.target.value);
                setError("");
              }}
            />
          </label>
          <datalist id="jobs">
            {info?.jobs.map((j) => (
              <option key={j} value={j} />
            ))}
          </datalist>
          <label>
            Song song
            <input
              type="number"
              min={1}
              max={100}
              value={parallel}
              onChange={(e) => setParallel(+e.target.value)}
            />
          </label>
          {button("run")}
          {button("resume")}
        </div>
        <h3>3. Đóng gói và nộp</h3>
        <p>
          Kiểm tra cảnh báo trước khi tải ZIP lên cổng thi. Không sửa job hoặc
          ZIP. Tối đa 200 MB và 5 lần/ngày theo giờ Việt Nam. Mã đã qua bước
          nhận không dùng lại được.
        </p>
        <div>
          {button("pack")}
          {typeof zip === "number" && (
            <code>
              kit/batch_{batch}.zip · {(zip / 1e6).toFixed(2)} MB
            </code>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        {info?.action && (
          <div className="log" aria-live="polite">
            <b>
              {info.active
                ? "Đang chạy"
                : info.code === 0
                  ? "Lệnh hoàn tất · xem cảnh báo bên dưới"
                  : "Lệnh lỗi · mã " + info.code}{" "}
              {info.batch}
            </b>
            <pre>{info.lines.join("\n")}</pre>
          </div>
        )}
      </div>
    </details>
  );
}
