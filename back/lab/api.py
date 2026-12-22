"""Local dashboard only. No arbitrary prompts, filenames or model endpoints."""
import asyncio
from threading import Lock

from .vnpt import call, MODELS

active = Lock()


def invoke(payload, tasks):
    if not isinstance(payload, dict) or set(payload) != {"model", "task"}:
        return {"error": "Thiếu model hoặc task"}, 400
    model, name = payload["model"], payload["task"]
    if model not in MODELS or (name is not None and (not isinstance(name, str) or name not in tasks)):
        return {"error": "Model hoặc tác vụ không hợp lệ"}, 400
    if not active.acquire(blocking=False):
        return {"error": "VNPT đang xử lý yêu cầu khác"}, 409
    try:
        return asyncio.run(call(model, tasks.get(name))), 200
    except RuntimeError as exc:
        return {"error": str(exc) if str(exc).startswith(("VNPT ", "Không kết nối", "Phản hồi")) else "Lỗi VNPT"}, 502
    except ValueError:
        return {"error": "Kiểm tra api-keys.json và tính toàn vẹn của đề."}, 422
    except Exception:
        return {"error": "Không xử lý được dữ liệu hoặc phản hồi VNPT."}, 502
    finally:
        active.release()

