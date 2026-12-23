"""Defensive preflight for explicit refund forms and one-shot POST helper."""
import ast
import re

# Shared between the harness preflight and the in-container form helper.
FORM_KEYS = {
    "order": ("orderId","order_id","ma_don","MOI[SO_DH]"),
    "sku": ("sku","ma_hang","MOI[MA_VT]"),
    "amount": ("amount","so_tien","MOI[TIEN]"),
    "note": ("note","ghi_chu","MOI[GHI_CHU]"),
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
        fragments = re.findall(r"<<-?\s*['\"]?(\w+)['\"]?\s*\n(.*?)^\1\s*$",command,re.M|re.S)
        pending=set()
        for _, source in fragments:
            try:
                tree=ast.parse(source)
            except (SyntaxError,RecursionError,ValueError):
                continue
            for call in ast.walk(tree):
                if not isinstance(call,ast.Call):
                    continue
                name=getattr(call.func,"id",None) or getattr(call.func,"attr","")
                if name.lower() not in ("post","post_once","req","request","submit","refund"):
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

def post_once(path, fields, key, as_json=False, headers=None):
    """Submit once, even if the response is ambiguous. Never follow redirects."""
    url = address(path)
    if not isinstance(fields,dict) or not isinstance(key,str) or not key.strip():
        raise ValueError("Cần dict và khóa nghiệp vụ")
    reply = fields.get("in_reply_to") or fields.get("replyTo") or fields.get("MOI[TRA_LOI]")
    if reply and any(k in fields for k in ("body","content","MOI[NOI_DUNG]","noi_dung")):
        key="mail/"+str(reply).strip()
    if "refund" in path or "hoan-tien" in path or "tra-hang" in path or fields.get("m")=="tra-hang":
        if "MOI[XOA]" in fields or re.match(r"(?i)^(probe|test|dummy)",key):
            raise ValueError("Không thử giao dịch hoặc xoá phiếu hoàn. Đọc lại form thật và lịch sử.")
        amount=fields.get("amount",fields.get("so_tien",fields.get("MOI[TIEN]")))
        if not re.fullmatch(r"[0-9]{1,18}",str(amount)) or int(amount)<=0:
            raise ValueError("Không tạo phiếu hoàn 0 đồng hoặc âm")
        order=fields.get("orderId") or fields.get("ma_don") or fields.get("order_id") or fields.get("MOI[SO_DH]")
        sku=fields.get("sku") or fields.get("ma_hang") or fields.get("MOI[MA_VT]")
        if not order or not sku:
            raise ValueError("Thiếu đơn hoặc SKU. Kiểm tra lại tên trường trên form thật.")
        key=f"refund/{str(order).strip()}/{str(sku).strip()}"
    body=(json.dumps(fields,ensure_ascii=False) if as_json else urlencode(fields,doseq=True)).encode()
    h={"Content-Type":"application/json" if as_json else "application/x-www-form-urlencoded"}
    h.update(headers or {})
    h["Cookie"]=Path("/app/.session").read_text().strip()
    req=Request(url, data=body, headers=h, method="POST")
    tag=hashlib.sha256((ORIGIN+"|"+key).encode()).hexdigest()
    mark=Path("/tmp")/("site-once-"+tag)
    try:
        mark.touch(mode=0o600,exist_ok=False)
    except FileExistsError:
        raise ValueError("Đã thử thao tác này. Đọc lại trạng thái bằng GET, không gửi lại.")
    try:
        with build_opener(NoRedirect).open(req,timeout=10) as response:
            return response.status,response.read().decode("utf-8-sig",errors="replace")
    except HTTPError as exc:
        if 300<=exc.code<400:
            return exc.code,safe_link(url,exc.headers.get("Location") or "")
        return exc.code,exc.read().decode("utf-8-sig",errors="replace")
'''
