"""Read Harbor result files without changing a job. Run python -m lab.report JOB ..."""
from argparse import ArgumentParser
from .submission import job_detail


def report(names):
    rows = []
    tokens = limits = 0
    for name in names:
        data, status = job_detail(name)
        if status != 200:
            raise ValueError("Không tìm thấy job hợp lệ")
        for trial in data["trials"]:
            used = trial.get("tokens", 0)
            errors = trial.get("rate_limits", 0)
            tokens += used
            limits += errors
            reward = trial["reward"]
            note = trial["error_type"] or ("step_limit" if trial.get("step_limit") else trial["status"])
            rows.append(f"| {name} | {trial['group']} | {reward if reward is not None else '—'} "
                        f"| {trial['steps']} | {used} | {errors} | {note} |")
    return "\n".join(["| Job | Nhóm | Reward | Bước | Token | 429 | Trạng thái |",
                      "|---|---|---:|---:|---:|---:|---|", *rows,
                      "", f"Tổng {tokens} token ghi nhận, {limits} phản hồi 429."])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+")
    print(report(parser.parse_args().jobs))

