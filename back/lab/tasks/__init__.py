"""Each task family can register its own input adapter and evaluator."""
import json
from . import d1, d2, d3, d4, d5, d6, excel_lookup, invoice

EXAMPLES = {
    "d2.tra-nhieu-ma": excel_lookup,
    "d4.tong-tien-hoa-don": invoice,
}

FOCUS = {"d1": d1.FOCUS, "d2": d2.FOCUS, "d3": d3.FOCUS, "d4": d4.FOCUS, "d5": d5.FOCUS, "d6": d6.FOCUS}


def adapter(task):
    if task.split == "examples":
        return EXAMPLES.get(task.name.rsplit(".", 1)[0])


def prompt(task):
    handler = adapter(task)
    if handler:
        return "Giải bài từ dữ liệu được cung cấp. Chỉ trả JSON hợp lệ.", handler.prepare(task)
    domain, family, _ = task.name.split('.', 2)
    focus = FOCUS[domain][family]
    return ("Chỉ lập kế hoạch bằng tiếng Việt, tối đa 5 bước. Chưa có môi trường để "
            "thực thi. Không bịa kết quả. " + focus), task.instruction


def evaluate(task, answer):
    # Read the reference only after inference, never include it in messages.
    handler = adapter(task)
    gold = json.loads((task.path / "tests/gold.json").read_text(encoding="utf8"))
    expected = handler.expected(gold)
    try:
        data = json.loads(answer.removeprefix("```json").removesuffix("```").strip())
    except ValueError:
        return {"error": "Phản hồi không phải JSON hợp lệ"}
    if not isinstance(data, dict):
        return {"error": "Cần một đối tượng JSON"}
    wrong = [k for k, v in expected.items() if type(data.get(k)) is not type(v) or data[k] != v]
    return {"total": len(expected), "wrong": wrong, "extra": sorted(data.keys() - expected.keys())}




