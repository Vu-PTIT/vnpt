"""Defensive preflight for explicit refund forms and one-shot POST helper."""
import ast
import re

# Shared between the harness preflight and the in-container form helper.
FORM_KEYS = {
    "order": ("orderId","order_id","ma_don","MOI[SO_DH]","SO_DH"),
    "sku": ("sku","ma_hang","MOI[MA_VT]","MA_VT"),
    "amount": ("amount","so_tien","MOI[TIEN]","TIEN"),
    "note": ("note","ghi_chu","MOI[GHI_CHU]","GHI_CHU"),
}


def refund_fields(data):
    return {key:next((data[n] for n in names if n in data),None)
            for key,names in FORM_KEYS.items()}


class RefundGuard:
    """Guard recognized literal requests, without executing the submitted shell."""
    def __init__(self, instruction):
        self.tickets = set(re.findall(r"\bYC-\d+\b",instruction))
        self.seen = set()

    def inspect(self, command):
        if not isinstance(command,str) or len(command)>50000:
            return ""
        # Only explicit calls with literal payloads are actionable. Dynamic
        # scripts should call sitekit.post_once, which checks actual values.
        fragments = [s for _, s in re.findall(r"<<-?\s*['\"]?(\w+)['\"]?\s*\n(.*?)^\1\s*$",command,re.M|re.S)]
        if re.search(r"(?:tra-hang|hoan-tien|refund)", command, re.I) and re.search(r"['\"](?:TIEN|MOI\[TIEN\]|amount|so_tien)['\"]\s*:\s*['\"]?-?0['\"]?\b", command):
            return "Chặn hoàn tiền không dương. Không tạo phiếu thử hoặc phiếu 0 đồng. Đọc quy chế và đơn gốc, từ chối thì không ghi."
        if not fragments and "python3" in command:
            fragments = [command]
        pending=set()
        for source in fragments:
            try:
                tree=ast.parse(source)
            except (SyntaxError,RecursionError,ValueError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict):
                    data={k.value:v.value for k,v in zip(node.keys,node.values)
                          if isinstance(k,ast.Constant) and isinstance(v,ast.Constant)}
                    entry=refund_fields(data)
                    if entry["order"] and entry["sku"] and entry["amount"] is not None:
                        amount=entry["amount"]
                        if not re.fullmatch(r"[0-9]{1,18}",str(amount)) or int(amount)<=0:
                            return "Chặn hoàn tiền không dương. Không tạo phiếu thử hoặc phiếu 0 đồng. Đọc quy chế và đơn gốc, từ chối thì không ghi."
            for call in ast.walk(tree):
                if not isinstance(call,ast.Call):
                    continue
                name=getattr(call.func,"id",None) or getattr(call.func,"attr","")
                if name.lower() not in ("post","post_once","req","request","submit","refund","urlencode"):
                    continue
                for arg in [*call.args,*(kw.value for kw in call.keywords)]:
                    if not isinstance(arg,ast.Dict):
                        continue
                    data={k.value:v.value for k,v in zip(arg.keys,arg.values)
                          if isinstance(k,ast.Constant) and isinstance(v,ast.Constant)}
                    entry=refund_fields(data)
                    if not entry["order"] or not entry["sku"]:
                        continue
                    amount=entry["amount"]
                    if amount is not None and (not re.fullmatch(r"[0-9]{1,18}",str(amount)) or int(amount)<=0):
                        return "Chặn hoàn tiền không dương. Không tạo phiếu thử. Đọc quy chế và đơn gốc, từ chối thì không ghi."
                    if self.tickets and entry["note"] is not None and entry["note"] not in self.tickets:
                        return "Chặn phiếu sai mã yêu cầu trong ghi chú. Xác minh đúng YC trong đề."
                    key=(entry["order"],entry["sku"])
                    if key in self.seen or key in pending:
                        return "Đã có lần thử hoàn cho đơn và SKU này. GET lại lịch sử trước khi kết luận. Không lập phiếu bù hay hoàn lần hai."
                    pending.add(key)
        self.seen.update(pending)
        return ""


POST_ONCE = r'''
import hashlib
from urllib.error import HTTPError

def _marker(key):
    tag = hashlib.sha256((ORIGIN+"|"+key).encode()).hexdigest()
    return Path("/tmp")/("site-once-"+tag)

def _alias(key):
    tag = hashlib.sha256((ORIGIN+"|"+key).encode()).hexdigest()
    return Path("/tmp")/("site-alias-"+tag)

def _read_marker(mark, canonical=None):
    try:
        return json.loads(mark.read_text(encoding="utf8"))
    except (ValueError, OSError):
        out = {"status":"unconfirmed"}
        if canonical:
            out["key"] = canonical
        return out

def receipt(key):
    """Read a saved form/status summary by raw or canonical key without resending."""
    if not isinstance(key, str) or not key.strip():
        return {"status":"unknown"}
    mark = _marker(key)
    if mark.is_file():
        return _read_marker(mark, key)
    alias = _alias(key)
    if alias.is_file():
        try:
            canonical = alias.read_text(encoding="utf8").strip()
            if canonical:
                m2 = _marker(canonical)
                if m2.is_file():
                    return _read_marker(m2, canonical)
        except OSError:
            pass
    return {"status":"unknown"}

def receipts():
    """List saved post_once receipts for the current origin."""
    found = {}
    root = Path("/tmp")
    try:
        files = sorted(root.glob("site-once-*"))
    except OSError:
        return found
    for p in files:
        try:
            data = json.loads(p.read_text(encoding="utf8"))
        except (ValueError, OSError):
            continue
        if data.get("origin") and data.get("origin") != ORIGIN:
            continue
        k = data.get("key") or p.name
        summary = {"status": data.get("status")}
        if "location" in data:
            summary["location"] = data["location"]
        if data.get("forms"):
            summary["forms_count"] = len(data["forms"])
        if data.get("text"):
            summary["text"] = data["text"][:180]
        found[k] = summary
    return found

def confirm_fields(form):
    """Extract (action, fields_dict) from an inspected/receipt confirmation form."""
    if not isinstance(form, dict) or not form.get("action"):
        raise ValueError("Form không hợp lệ hoặc thiếu action")
    data = {}
    for f in form.get("fields", []):
        name = f.get("name") or ""
        if not name or f.get("disabled"):
            continue
        ftype = f.get("type") or ""
        if ftype == "select":
            opts = f.get("options") or []
            sel = next((o for o in opts if o.get("selected") and o.get("value") is not None), None)
            if sel is None and opts and opts[0].get("value") is not None:
                sel = opts[0]
            if sel is not None:
                data[name] = sel["value"]
        elif "value" in f:
            data[name] = f["value"]
        elif ftype == "hidden":
            raise ValueError(f"Trường ẩn {name} bị ẩn giá trị, đọc lại form hoặc kiểm tra trước khi gửi")
    return form["action"], data

def reply_once(mid, to, subject, body, page="/mail"):
    """Submit one reply using the live compose form, without guessing its action."""
    if not all(isinstance(v, str) and v.strip() for v in (mid,to,subject,body)):
        raise ValueError("Thiếu mã thư, người nhận, tiêu đề hoặc nội dung")
    candidates = []
    field_sets = (
        ("to", "subject", "body", {"in_reply_to", "reply_to", "replyTo", "inReplyTo"}),
        ("nguoi_nhan", "tieu_de", "noi_dung", {"tra_loi", "ma_thu_goc", "thu_goc", "in_reply_to"}),
        ("MOI[NGUOI_NHAN]", "MOI[TIEU_DE]", "MOI[NOI_DUNG]", {"MOI[TRA_LOI]"}),
    )
    for form in inspect(page).get("forms", []):
        if form["method"] != "POST" or not form["action"]:
            continue
        fields = {f["name"]:f for f in form["fields"] if f["name"] and not f.get("disabled")}
        matched = None
        for k_to, k_sub, k_body, reply_keys in field_sets:
            replies = set(fields) & reply_keys
            if len(replies) == 1 and {k_to, k_sub, k_body} <= fields.keys():
                matched = {k_to:to, k_sub:subject, k_body:body, replies.pop():mid}
                break
        if matched is None:
            continue
        data = dict(matched)
        for name, field in fields.items():
            if name in data:
                if field["type"] == "hidden" and field.get("value") != data[name]:
                    raise ValueError("Mã thư hoặc trường ẩn không khớp")
            elif field["type"] == "hidden" and "value" in field:
                data[name] = field["value"]
            elif field.get("required") or field["type"] == "hidden":
                raise ValueError("Thiếu trường bắt buộc, đọc lại form thật")
        candidates.append((form["action"], data))
    if len(candidates) != 1:
        raise ValueError("Không xác định được duy nhất một form trả lời. Chưa gửi.")
    path, data = candidates[0]
    return post_once(path, data, "mail/"+mid)

def post_once(path, fields, key, as_json=False, headers=None):
    """Submit once, even if the response is ambiguous. Never follow redirects."""
    url = address(path)
    if not isinstance(fields,dict) or not isinstance(key,str) or not key.strip():
        raise ValueError("Cần dict và khóa nghiệp vụ")
    raw_key = key.strip()
    key = raw_key
    if globals().get("TASK_FAMILY") == "don-hang-b2b":
        endpoint = urlsplit(url).path.rstrip("/")
        note = str(fields.get("note", ""))
        if re.search(r"(?i)(?:^|[\W_])(probe|test|dummy|demo|thử)(?:$|[\W_])", key+" "+note):
            raise ValueError("Không tạo đơn thử. Chỉ tạo đơn thật sau khi đã xác minh đủ mặt hàng.")
        if re.search(r"(?i)/(cancel|delete|remove|huy|xoa)$", endpoint):
            raise ValueError("Đề không cho phép hủy hoặc xóa. Đọc lại đơn hiện có.")
        if endpoint.endswith("/orders/new") or endpoint.endswith("/api/v1/orders"):
            customer = str(fields.get("customer_id") or fields.get("customerId") or "").strip()
            if not customer:
                raise ValueError("Thiếu mã khách hàng. Kiểm tra form tạo đơn.")
            key = "order/"+customer
        elif re.search(r"/orders/[^/]+/items$", endpoint) and fields.get("sku"):
            key = "item/"+endpoint+"/"+str(fields["sku"]).strip()
    is_confirm = bool(
        re.search(r"xac.?nhan|confirm", path, re.I)
        or any(re.search(r"xac.?nhan|confirm|gui.?that", str(k), re.I) for k in fields)
    )
    reply = next((fields.get(k) for k in ("in_reply_to","inReplyTo","replyTo","reply_to","tra_loi","ma_thu_goc","thu_goc","MOI[TRA_LOI]") if fields.get(k)), None)
    if reply and any(k in fields for k in ("body","content","MOI[NOI_DUNG]","noi_dung","tieu_de","subject")):
        prefix = "mail-confirm/" if is_confirm else "mail/"
        key = prefix + str(reply).strip()
    elif "refund" in path or "hoan-tien" in path or "tra-hang" in path or fields.get("m")=="tra-hang":
        if "MOI[XOA]" in fields or "XOA" in fields or re.match(r"(?i)^(probe|test|dummy)",key):
            raise ValueError("Không thử giao dịch hoặc xoá phiếu hoàn. Đọc lại form thật và lịch sử.")
        amount=next((fields[k] for k in ("amount","so_tien","MOI[TIEN]","TIEN") if k in fields), None)
        if not re.fullmatch(r"[0-9]{1,18}",str(amount)) or int(amount)<=0:
            raise ValueError("Không tạo phiếu hoàn 0 đồng hoặc âm")
        order=next((fields.get(k) for k in ("orderId","ma_don","order_id","MOI[SO_DH]","SO_DH") if fields.get(k)), None)
        sku=next((fields.get(k) for k in ("sku","ma_hang","MOI[MA_VT]","MA_VT") if fields.get(k)), None)
        if not order or not sku:
            raise ValueError("Thiếu đơn hoặc SKU. Kiểm tra lại tên trường trên form thật.")
        prefix = "refund-confirm/" if is_confirm else "refund/"
        key=f"{prefix}{str(order).strip()}/{str(sku).strip()}"
    elif is_confirm and not key.startswith("confirm/"):
        key = "confirm/" + key
    body=(json.dumps(fields,ensure_ascii=False) if as_json else urlencode(fields,doseq=True)).encode()
    h={"Content-Type":"application/json" if as_json else "application/x-www-form-urlencoded"}
    h.update(headers or {})
    h["Cookie"]=Path("/app/.session").read_text().strip()
    req=Request(url, data=body, headers=h, method="POST")
    mark=_marker(key)
    try:
        mark.touch(mode=0o600,exist_ok=False)
    except FileExistsError:
        saved = _read_marker(mark, key)
        extra = f"key={key!r}, status={saved.get('status', 'unconfirmed')}"
        if saved.get("forms"):
            extra += f", có {len(saved['forms'])} form"
        raise ValueError(f"Đã thử thao tác này ({extra}). Đọc sitekit.receipt({key!r}) và GET trạng thái, không gửi lại.")
    if raw_key != key:
        try:
            _alias(raw_key).write_text(key, encoding="utf8")
        except OSError:
            pass
    try:
        with build_opener(NoRedirect).open(req,timeout=10) as response:
            status = response.status
            result = response.read().decode("utf-8-sig",errors="replace")
    except HTTPError as exc:
        status = exc.code
        if 300<=exc.code<400:
            result = safe_link(url,exc.headers.get("Location") or "")
        else:
            result = exc.read().decode("utf-8-sig",errors="replace")
    # The marker already exists, including on network failure. Only persist
    # sanitized metadata, never raw HTML or session. A 200 may need confirmation.
    try:
        info = {"origin":ORIGIN, "key":key, "path":safe_link(url, path) or path, "status":status}
        if raw_key != key:
            info["raw_key"] = raw_key
        if 300 <= status < 400:
            info["location"] = result
        elif result:
            parsed = inspect_page(url, result)
            if parsed.get("forms"):
                info["forms"] = parsed["forms"][:8]
            if parsed.get("text"):
                clean = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", parsed["text"])
                info["text"] = clean[:600]
        mark.write_text(json.dumps(info,ensure_ascii=False),encoding="utf8")
    except (OSError, ValueError, TypeError):
        pass
    return status,result
'''
