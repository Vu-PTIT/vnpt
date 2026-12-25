import { useState } from "react";
import { Activity, Clock3 } from "lucide-react";
import "./diagnostics.css";

export type Diagnosis = {
  effects?: string[];
  flags?: string[];
  live?: { step:number; model:string; chunks:number; chars:number };
  diagnostics?: {
    totals: Record<string, number>;
    steps: {
      model: string;
      phase: string;
      actions: string[];
      error: boolean;
      elapsed: number;
    }[];
  };
};

const labels: Record<string, string> = {
  effects: "Cần đối chiếu giao dịch",
  limit: "Chạm giới hạn bước",
  timeout: "Hết thời gian",
  rate: "HTTP 429",
  screen: "Sai tham số chụp",
  images: "Đọc lại ảnh ≥ 2 lần",
  repeat: "Có dấu hiệu lặp",
  tools: "Lỗi công cụ hoặc đầu ra",
  checks: "Chưa đạt kiểm tra",
  model: "Model trả về khác yêu cầu",
};
const phases: Record<string, string> = {
  inspect: "Khảo sát",
  execute: "Thực hiện",
  review: "Rà soát",
  recover: "Sửa lỗi",
  finish: "Hoàn tất",
};
const fmt = (n: number) =>
  n.toLocaleString("vi-VN", { maximumFractionDigits: 1 });

export function BatchSignals({
  trials,
  models,
  modelTokens = {},
  selected,
  select,
}: {
  trials: Diagnosis[];
  models: Record<string, number>;
  modelTokens?: Record<string, number>;
  selected: string;
  select: (s: string) => void;
}) {
  const weights: Record<string, number> = { "v-flash": 1, "v-swift": 2, "v-pro": 4 };
  const counts = Object.entries(labels)
    .map(([key, label]) => ({
      key,
      label,
      n: trials.filter((t) => t.flags?.includes(key)).length,
    }))
    .filter((x) => x.n || x.key === selected)
    .sort((a, b) => b.n - a.n);
  const rows = Object.entries(models).sort((a, b) => b[1] - a[1]);
  const total = rows.reduce((s, [, n]) => s + n, 0);
  if (!total && !counts.length) return null;
  return (
    <section className="batch-signals" aria-label="Phân tích lượt chạy">
      <div>
        <h4>
          <Activity size={17} />
          Chẩn đoán theo bài
        </h4>
        <p>Chọn một dấu hiệu để lọc. Một bài có thể có nhiều dấu hiệu.</p>
        <div className="signals-list">
          {counts.map(({ key, label, n }) => (
            <button
              key={key}
              type="button"
              aria-pressed={selected === key}
              onClick={() => select(selected === key ? "" : key)}
            >
              {label} <b>{n}</b>
            </button>
          ))}
          {!counts.length && <span>Chưa ghi nhận dấu hiệu trong log.</span>}
        </div>
      </div>
      {total > 0 && (
        <div>
          <h4>{fmt(total)} lượt yêu cầu model có phản hồi</h4>
          <div className="share-track" aria-hidden="true">
            {rows.map(([m, n]) => (
              <i
                key={m}
                data-model={m}
                style={{ width: (100 * n) / total + "%" }}
              />
            ))}
          </div>
          {rows.map(([m, n]) => {
            const tok = modelTokens[m] ?? 0;
            const eq = tok * (weights[m] ?? 2);
            return (
              <div className="share-row" key={m}>
                <i data-model={m} />
                {m}
                <strong>
                  {fmt(n)}
                  {tok > 0 ? ` · ${(eq / 1e6).toFixed(2)}M EQ` : ""}
                </strong>
                <span>{fmt((n * 100) / total)}%</span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function StepTrace({ trial }: { trial: Diagnosis }) {
  const [selected, setSelected] = useState<number | null>(null);
  const d = trial.diagnostics;
  if (!d?.steps.length) return null;
  const index = Math.min(selected ?? d.steps.length - 1, d.steps.length - 1);
  const current = d.steps[index];
  const stats = d.totals;
  return (
    <details className="step-trace">
      <summary>Xem {d.steps.length} bước</summary>
      {!!(stats.duplicates || stats.blocked || stats.stagnant) && (
        <div>Trùng tham số {stats.duplicates ?? 0} · Chặn lặp {stats.blocked ?? 0} · Ảnh lặp {stats.stagnant ?? 0}</div>
      )}
      <div className="step-track">
        {d.steps.map((step, i) => (
          <button
            type="button"
            key={i}
            data-model={step.model}
            className={step.error ? "step-failed" : ""}
            onClick={() => setSelected(i)}
            aria-pressed={index === i}
            title={step.model + " · " + (step.actions.join(", ") || "Phản hồi")}
            aria-label={"Bước " + (i + 1) + " " + step.model}
          >
            {i + 1}
          </button>
        ))}
      </div>
      <div>
        <b>{current.model}</b> ·{" "}
        {phases[current.phase] || "Bước " + (index + 1)}
        {current.elapsed > 0 && " · " + fmt(current.elapsed) + "s"}
      </div>
      <div>
        {current.actions.join(", ") || "Phản hồi văn bản"}
        {current.error && " · Lỗi công cụ"}
      </div>
      {stats.api_s !== undefined && (
        <div className="step-clock">
          <Clock3 size={13} /> Tổng thời gian ghi nhận
          <br />
          Chờ {fmt(stats.queue_s ?? 0)}s · API {fmt(stats.api_s)}s · Tool{" "}
          {fmt(stats.tool_s ?? 0)}s
        </div>
      )}
      {(trial.flags ?? []).map((k) => (
        <div key={k}>{labels[k]}</div>
      ))}
    </details>
  );
}
