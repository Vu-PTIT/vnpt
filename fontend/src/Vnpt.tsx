import { useState } from "react";
import { Sparkles } from "lucide-react";
import "./vnpt.css";

type Report = {
  kind: "ping" | "sample" | "plan";
  model: string;
  ms: number;
  tokens: number | null;
  answer: string;
  id: string;
  evaluation?: {
    error?: string;
    wrong: string[];
    extra: string[];
    total: number;
  };
};

export function useVnpt() {
  const [model, setModel] = useState("v-swift");
  const [pending, setPending] = useState("");
  const [reports, setReports] = useState<Record<string, Report | string>>({});
  async function send(name: string) {
    setPending(name);
    try {
      const response = await fetch("/api/vnpt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model, task: name === "ping" ? null : name }),
      });
      const report = await response.json();
      setReports((prev) => ({
        ...prev,
        [name]: response.ok ? report : report.error || "Lỗi khi gọi VNPT",
      }));
    } catch {
      setReports((prev) => ({
        ...prev,
        [name]: "Không nhận được phản hồi từ máy chủ.",
      }));
    } finally {
      setPending("");
    }
  }
  return { model, setModel, pending, reports, send };
}

export function Vnpt({
  api,
  task,
}: {
  api: ReturnType<typeof useVnpt>;
  task?: { name: string; sample: boolean };
}) {
  const key = task?.name ?? "ping";
  const report = api.reports[key];
  const waiting = api.pending === key;
  const label = !task
    ? "Thử kết nối"
    : task.sample
      ? "Giải thử với AI"
      : "Lập kế hoạch";
  return (
    <section className="vnpt">
      <div className="actions">
        <strong>
          <Sparkles size={17} />
          VNPT AI
        </strong>
        <select
          aria-label="Model VNPT"
          value={api.model}
          disabled={!!api.pending}
          onChange={(e) => api.setModel(e.target.value)}
        >
          <option value="v-swift">V Swift</option>
          <option value="v-flash">V Flash</option>
          <option value="v-pro">V Pro</option>
        </select>
        <button disabled={!!api.pending} onClick={() => api.send(key)}>
          {waiting ? "Đang gọi…" : label}
        </button>
      </div>
      <p>
        {!task
          ? "Mở một bài để thử AI. Hai bài ví dụ Excel D2 và hóa đơn D4 có đối chiếu đáp án."
          : task.sample
            ? "Gửi đề và dữ liệu mẫu để đối chiếu từng trường. Chưa chấm qua Docker."
            : "Chỉ gửi đề để lập kế hoạch, chưa thực thi tác vụ."}{" "}
        Mỗi lần gọi dùng token của đội.
      </p>
      <div aria-live="polite">
        {waiting ? (
          "Đang đợi phản hồi từ " + api.model
        ) : typeof report === "string" ? (
          <p role="alert">{report}</p>
        ) : (
          report && (
            <>
              <strong>
                {report.kind === "ping"
                  ? "Đã kết nối"
                  : report.kind === "sample"
                    ? "Kết quả thử"
                    : "Kế hoạch đề xuất"}{" "}
                · {report.model} · {report.tokens ?? "?"} token · {report.ms} ms
              </strong>
              {report.evaluation && (
                <p>
                  {report.evaluation.error ??
                    report.evaluation.total -
                      report.evaluation.wrong.length +
                      " / " +
                      report.evaluation.total +
                      " trường đúng" +
                      (report.evaluation.wrong.length
                        ? " · Sai hoặc thiếu " +
                          report.evaluation.wrong.join(", ")
                        : "") +
                      (report.evaluation.extra.length
                        ? " · Thừa " + report.evaluation.extra.join(", ")
                        : "")}
                </p>
              )}
              {report.kind !== "ping" && <article>{report.answer}</article>}
              <small>{report.id}</small>
            </>
          )
        )}
      </div>
    </section>
  );
}
