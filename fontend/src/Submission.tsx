import { useEffect, useState } from "react";
import { PackageCheck, RefreshCw, Square } from "lucide-react";
import "./submission.css";
import { BatchSignals, StepTrace, type Diagnosis } from "./Diagnostics";

type Counts = {
  total: number;
  ok: number;
  error: number;
  running: number;
  pending: number;
};

type JobSummary = {
  name: string;
  status: "running" | "done" | "stopped";
  counts: Counts;
  avg_reward: number | null;
  exceptions: Record<string, number>;
  mtime: number;
};

type GroupStats = Counts & { avg_reward: number | null };

type TrialItem = Diagnosis & {
  task: string;
  group: string;
  trial: string;
  status: "ok" | "error" | "running" | "pending";
  reward: number | null;
  f: number | null;
  g: number | null;
  p: number | null;
  steps: number;
  rate_limits?: number;
  failed_gates?: string[];
  failed_checks?: string[];
  step_limit?: boolean;
  time_limit?: boolean;
  tokens?: number;
  models?: string[];
  model_calls?: Record<string, number>;
  has_trajectory: boolean;
  duration_s: number | null;
  agent: string;
  model: string;
  error_type: string;
  error_message: string;
};

type JobDetail = {
  name: string;
  status: "running" | "done" | "stopped";
  parallel: number | null;
  started_at: string | null;
  updated_at: string | null;
  finished_at: string | null;
  counts: Counts;
  avg_reward: number | null;
  exceptions: Record<string, number>;
  groups: Record<string, GroupStats>;
  trials: TrialItem[];
  model_calls?: Record<string, number>;
};

type State = {
  active: boolean;
  stopping?: boolean;
  action: string;
  batch: string;
  code: number | null;
  configured: boolean;
  jobs: string[];
  job_summaries?: JobSummary[];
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

const trialStatusLabel: Record<TrialItem["status"], string> = {
  ok: "Xong",
  error: "Lỗi",
  running: "Đang chạy",
  pending: "Chờ",
};

const jobStatusLabel: Record<JobDetail["status"], string> = {
  running: "Đang chạy",
  done: "Hoàn tất",
  stopped: "Chưa hoàn tất",
};

export default function Submission() {
  const [info, setInfo] = useState<State>();
  const [batch, setBatch] = useState("");
  const [parallel, setParallel] = useState(1);
  const [domain, setDomain] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [stopMsg, setStopMsg] = useState("");

  const [selectedJob, setSelectedJob] = useState("");
  const [detail, setDetail] = useState<JobDetail>();
  const [statusFilter, setStatusFilter] = useState<"all" | TrialItem["status"]>(
    "all",
  );
  const [groupFilter, setGroupFilter] = useState("all");
  const [signal, setSignal] = useState("");
  useEffect(() => {
    setSignal("");
  }, [selectedJob]);
  const [search, setSearch] = useState("");

  useEffect(() => {
    let closed = false;
    async function update() {
      try {
        const r = await fetch("/api/submission");
        if (!r.ok) throw Error();
        const data: State = await r.json();
        if (!closed) {
          setInfo(data);
          setSelectedJob((prev) => {
            if (data.active && data.batch) return data.batch;
            if (prev && data.jobs.includes(prev)) return prev;
            const first = data.job_summaries?.[0]?.name || data.jobs[0] || "";
            return first;
          });
        }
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

  useEffect(() => {
    if (!selectedJob) {
      setDetail(undefined);
      return;
    }
    let closed = false;
    async function loadDetail() {
      try {
        const r = await fetch(
          "/api/submission/job?name=" + encodeURIComponent(selectedJob),
        );
        if (!r.ok) return;
        const data: JobDetail = await r.json();
        if (!closed) setDetail(data);
      } catch {
        // Keep last good snapshot on transient network hiccup
      }
    }
    loadDetail();
    const t = setInterval(loadDetail, 2500);
    return () => {
      closed = true;
      clearInterval(t);
    };
  }, [selectedJob]);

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
      oracle: "Chạy ví dụ đã chọn bằng Docker.",
      agent: "Chạy ví dụ đã chọn qua gateway, có dùng token.",
      run: "Chạy batch chính thức trên 100 bài, có dùng token. Kiểm tra điểm ví dụ trước khi chạy.",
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
        body: JSON.stringify({ action, batch, parallel, domain }),
      });
      const data = await r.json();
      if (!r.ok) setError(data.error);
      else {
        setInfo(data);
        if (official) setSelectedJob(batch);
      }
    } catch {
      setError("Không kết nối được với backend.");
    } finally {
      setBusy(false);
    }
  }

  async function stopRun(targetBatch?: string) {
    const canStop = Boolean(
      info?.active || (detail && detail.counts.running > 0),
    );
    if (!canStop || stopping || info?.stopping) return;
    const name = targetBatch || info?.batch || detail?.name || "";
    if (
      !confirm(
        "Dừng lượt đang chạy" +
          (name ? " · " + name : "") +
          "?\nCác bài đã hoàn tất sẽ được giữ nguyên để chạy tiếp bằng Chạy tiếp.",
      )
    )
      return;
    setStopping(true);
    setError("");
    setStopMsg("");
    try {
      const r = await fetch("/api/submission/stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(name ? { batch: name } : {}),
      });
      const data = await r.json();
      if (!r.ok) {
        setStopMsg(data.error || "Không dừng được lượt đang chạy.");
      } else {
        setInfo(data);
        setStopMsg(
          "Đã gửi tín hiệu dừng. Chờ vài giây để tiến trình thoát hẳn.",
        );
      }
    } catch {
      setStopMsg("Không kết nối được với backend.");
    } finally {
      setStopping(false);
    }
  }

  const button = (k: Action) => (
    <button disabled={!info || busy || info.active} onClick={() => run(k)}>
      {actions[k]}
    </button>
  );
  const zip = info?.archives[batch];
  const summaries = info?.job_summaries ?? [];
  const latest = summaries[0];
  const filteredTrials = (detail?.trials ?? []).filter((t) => {
    if (signal && !t.flags?.includes(signal)) return false;
    if (statusFilter !== "all" && t.status !== statusFilter) return false;
    if (groupFilter !== "all" && t.group !== groupFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (
        !t.task.toLowerCase().includes(q) &&
        !t.error_type.toLowerCase().includes(q) &&
        !t.error_message.toLowerCase().includes(q)
      ) {
        return false;
      }
    }
    return true;
  });

  const total = detail?.counts.total || 0;
  const pct = (n: number) => (total > 0 ? (n / total) * 100 : 0);

  return (
    <details className="submission">
      <summary>
        <PackageCheck size={19} /> Nộp bài Track 2{" "}
        <span>
          {!info
            ? "Đang kết nối"
            : info.active
              ? "Đang chạy " +
                info.action +
                (info.batch ? " · " + info.batch : "")
              : latest
                ? `${latest.name}: ${latest.counts.ok + latest.counts.error}/${latest.counts.total} (${latest.counts.ok} xong, ${latest.counts.error} lỗi)`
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
          <select
            aria-label="Nhóm ví dụ"
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
          >
            <option value="">Cả 6 ví dụ</option>
            {["d1", "d2", "d3", "d4", "d5", "d6"].map((d) => (
              <option key={d} value={d}>
                {d.toUpperCase()}
              </option>
            ))}
          </select>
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
            <div className="log-head">
              <b>
                {info.active
                  ? info.stopping
                    ? "Đang dừng..."
                    : "Đang chạy"
                  : info.code === 0
                    ? "Lệnh hoàn tất · xem cảnh báo bên dưới"
                    : "Lệnh lỗi · mã " + info.code}{" "}
                {info.batch}
              </b>
              {info.active && (
                <button
                  type="button"
                  className="stop-btn"
                  disabled={stopping || info.stopping}
                  onClick={() => stopRun(info.batch)}
                >
                  <Square size={12} fill="currentColor" />
                  {stopping || info.stopping ? "Đang dừng..." : "Dừng chạy"}
                </button>
              )}
            </div>
            <pre>{info.lines.join("\n")}</pre>
          </div>
        )}

        <h3>4. Theo dõi tiến độ & kết quả từng bài</h3>
        {summaries.length === 0 ? (
          <p className="muted">
            Chưa có lượt chạy Harbor nào trong <code>kit/jobs/</code>.
          </p>
        ) : (
          <div className="monitor">
            <div className="job-tabs" role="tablist" aria-label="Danh sách job">
              {summaries.map((j) => {
                const done = j.counts.ok + j.counts.error;
                const active = selectedJob === j.name;
                return (
                  <button
                    key={j.name}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    className={
                      "job-tab" + (active ? " active" : "") + " st-" + j.status
                    }
                    onClick={() => {
                      setSelectedJob(j.name);
                      setStatusFilter("all");
                      setGroupFilter("all");
                    }}
                  >
                    <strong>{j.name}</strong>
                    <span>
                      {done}/{j.counts.total}
                      {j.counts.error > 0 ? ` · ${j.counts.error} lỗi` : ""}
                      {j.avg_reward !== null
                        ? ` · điểm ${j.avg_reward.toFixed(2)}`
                        : ""}
                    </span>
                  </button>
                );
              })}
            </div>

            {detail && (
              <div className="job-board">
                <div className="job-head">
                  <div className="job-head-info">
                    <strong className="job-title">{detail.name}</strong>
                    <span className={"pill st-" + detail.status}>
                      {info?.active &&
                      info.stopping &&
                      info.batch === detail.name
                        ? "Đang dừng..."
                        : jobStatusLabel[detail.status]}
                    </span>
                    {detail.parallel && (
                      <span className="meta">Song song: {detail.parallel}</span>
                    )}
                    {detail.avg_reward !== null && (
                      <span className="pill score">
                        Điểm TB: {detail.avg_reward.toFixed(3)}
                      </span>
                    )}
                  </div>
                  <div className="job-head-actions">
                    <span className="meta live-note">
                      <RefreshCw
                        size={13}
                        className={
                          detail.status === "running" ||
                          detail.counts.running > 0
                            ? "spin"
                            : ""
                        }
                      />
                      Tự cập nhật mỗi 2,5s
                    </span>
                    {(info?.active || detail.counts.running > 0) && (
                      <button
                        type="button"
                        className="stop-btn"
                        disabled={stopping || info?.stopping}
                        onClick={() => stopRun(detail.name)}
                      >
                        <Square size={12} fill="currentColor" />
                        {stopping || info?.stopping
                          ? "Đang dừng..."
                          : "Dừng chạy"}
                      </button>
                    )}
                  </div>
                </div>

                {stopMsg && (
                  <p className="stop-msg" role="status">
                    {stopMsg}
                  </p>
                )}

                {detail.status === "stopped" &&
                  detail.counts.running > 0 &&
                  !info?.active && (
                    <p className="interrupted-note">
                      Batch này hiện không còn tiến trình chạy trên dashboard (
                      {detail.counts.running} bài bị ngắt giữa chừng ở lần
                      trước). Dùng <strong>Chạy tiếp</strong> ở mục 2 với mã{" "}
                      <code>{detail.name}</code> để tiếp tục.
                    </p>
                  )}

                <div
                  className="progress-bar"
                  aria-label={`Tiến độ ${detail.counts.ok + detail.counts.error} trên ${total}`}
                >
                  <span
                    className="seg ok"
                    style={{ width: pct(detail.counts.ok) + "%" }}
                  />
                  <span
                    className="seg running"
                    style={{ width: pct(detail.counts.running) + "%" }}
                  />
                  <span
                    className="seg error"
                    style={{ width: pct(detail.counts.error) + "%" }}
                  />
                </div>

                <div className="stats-grid">
                  <div className="stat-box">
                    <span>Tiến độ</span>
                    <strong>
                      {detail.counts.ok + detail.counts.error} / {total}
                    </strong>
                  </div>
                  <div className="stat-box ok">
                    <span>Hoàn thành</span>
                    <strong>{detail.counts.ok}</strong>
                  </div>
                  <div className="stat-box error">
                    <span>Lỗi</span>
                    <strong>{detail.counts.error}</strong>
                  </div>
                  <div className="stat-box running">
                    <span>Đang chạy</span>
                    <strong>{detail.counts.running}</strong>
                  </div>
                  <div className="stat-box pending">
                    <span>Chờ</span>
                    <strong>{detail.counts.pending}</strong>
                  </div>
                </div>

                <BatchSignals
                  trials={detail.trials}
                  models={detail.model_calls ?? {}}
                  selected={signal}
                  select={(s) => {
                    setSignal(s);
                    setSearch("");
                    setGroupFilter("all");
                    setStatusFilter("all");
                  }}
                />

                {Object.keys(detail.exceptions).length > 0 && (
                  <div className="exc-bar">
                    <span className="meta">Loại lỗi:</span>
                    {Object.entries(detail.exceptions).map(([type, count]) => (
                      <span key={type} className="pill err-chip">
                        {type}: {count}
                      </span>
                    ))}
                  </div>
                )}

                <div className="group-grid">
                  <button
                    type="button"
                    className={
                      "group-card" + (groupFilter === "all" ? " active" : "")
                    }
                    onClick={() => setGroupFilter("all")}
                  >
                    <strong>Tất cả</strong>
                    <span>
                      {detail.counts.ok}/{total} xong
                    </span>
                  </button>
                  {Object.entries(detail.groups).map(([g, st]) => (
                    <button
                      key={g}
                      type="button"
                      className={
                        "group-card" + (groupFilter === g ? " active" : "")
                      }
                      onClick={() =>
                        setGroupFilter(groupFilter === g ? "all" : g)
                      }
                    >
                      <strong>{g}</strong>
                      <span>
                        {st.ok}/{st.total} xong
                        {st.error > 0 ? ` · ${st.error} lỗi` : ""}
                        {st.avg_reward !== null
                          ? ` · ${st.avg_reward.toFixed(2)}`
                          : ""}
                      </span>
                    </button>
                  ))}
                </div>

                <div className="trial-filters">
                  {(["all", "ok", "error", "running", "pending"] as const).map(
                    (st) => (
                      <button
                        key={st}
                        type="button"
                        className={
                          "filter-btn" + (statusFilter === st ? " active" : "")
                        }
                        onClick={() => setStatusFilter(st)}
                      >
                        {st === "all"
                          ? `Tất cả (${total})`
                          : `${trialStatusLabel[st]} (${detail.counts[st]})`}
                      </button>
                    ),
                  )}
                  <input
                    className="trial-search"
                    type="search"
                    value={search}
                    placeholder="Lọc theo tên bài hoặc lỗi..."
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>

                {signal && (
                  <div className="exc-bar">
                    <span>
                      Đang hiển thị {filteredTrials.length} / {total} bài
                    </span>
                    <button type="button" onClick={() => setSignal("")}>
                      Bỏ lọc chẩn đoán
                    </button>
                  </div>
                )}
                <div className="trial-table-wrap">
                  <table className="trial-table">
                    <thead>
                      <tr>
                        <th>Bài thi</th>
                        <th>Nhóm</th>
                        <th>Trạng thái</th>
                        <th>Điểm</th>
                        <th>Bước</th>
                        <th>Thời gian</th>
                        <th>Chi tiết / Lỗi</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredTrials.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="empty-row">
                            Không có bài nào khớp bộ lọc.
                          </td>
                        </tr>
                      ) : (
                        filteredTrials.map((t) => (
                          <tr key={t.task} className={"row-" + t.status}>
                            <td className="task-col">
                              <code>{t.task}</code>
                            </td>
                            <td>
                              <span className="grp-tag">{t.group}</span>
                            </td>
                            <td>
                              <span className={"pill st-" + t.status}>
                                {trialStatusLabel[t.status]}
                              </span>
                            </td>
                            <td>
                              {t.reward !== null ? (
                                <span className="score-txt">
                                  {t.reward.toFixed(3)}
                                  {t.f !== null && t.g !== null && t.p !== null
                                    ? ` (${t.f}/${t.g}/${t.p})`
                                    : ""}
                                </span>
                              ) : (
                                "—"
                              )}
                            </td>
                            <td>
                              {t.has_trajectory
                                ? `${t.steps} bước`
                                : t.status === "ok"
                                  ? "Thiếu"
                                  : "—"}
                            </td>
                            <td>
                              {t.duration_s !== null
                                ? `${t.duration_s.toFixed(1)}s`
                                : "—"}
                            </td>
                            <td className="err-col">
                              {!!t.models?.length && (
                                <div className="meta">
                                  {t.models
                                    .map((m) =>
                                      t.model_calls?.[m]
                                        ? m + " × " + t.model_calls[m]
                                        : m,
                                    )
                                    .join(" · ")}{" "}
                                  · {t.tokens?.toLocaleString("vi-VN")} token
                                </div>
                              )}
                              {t.effects?.map((issue) => (
                                <div key={issue} className="effect-warning">
                                  {issue}
                                </div>
                              ))}
                              {t.live && <div role="status" className="meta">
                                Bước {t.live.step} · {t.live.model} · {t.live.chunks
                                  ? "Đang nhận " + t.live.chunks + " phần · " + t.live.chars + " ký tự"
                                  : "Chờ phản hồi"}
                              </div>}
                              <StepTrace trial={t} />
                              {!!t.rate_limits && (
                                <div role="status">
                                  HTTP 429 × {t.rate_limits}
                                </div>
                              )}
                              {t.time_limit && (
                                <div>
                                  Chạm giới hạn thời gian · đã kiểm tra định
                                  dạng tệp
                                </div>
                              )}
                              {t.step_limit && (
                                <div>Hết bước · đã kiểm tra định dạng tệp</div>
                              )}
                              {!!t.failed_gates?.length && (
                                <div>
                                  Vi phạm điều kiện bắt buộc ·{" "}
                                  {t.failed_gates.join(", ")}
                                </div>
                              )}
                              {!!t.failed_checks?.length && (
                                <details>
                                  <summary>
                                    {t.failed_checks.length} mục chưa đạt
                                  </summary>
                                  {t.failed_checks.join(", ")}
                                </details>
                              )}
                              {t.error_type ? (
                                <span>
                                  <strong>{t.error_type}</strong>
                                  {t.error_message
                                    ? `: ${t.error_message}`
                                    : ""}
                                </span>
                              ) : t.model && !t.models?.length ? (
                                <span className="meta">
                                  {t.agent} · mặc định {t.model}
                                </span>
                              ) : !t.models?.length &&
                                !t.rate_limits &&
                                !t.step_limit &&
                                !t.failed_gates?.length &&
                                !t.failed_checks?.length ? (
                                <span className="meta">—</span>
                              ) : null}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </details>
  );
}
