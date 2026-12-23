"""Compute a monthly ledger from delivered orders and separate refund entries."""
import shlex
from .web import SCRIPT

SALES = {"type": "function", "function": {
    "name": "sales_summary",
    "description": "Chỉ đọc shop.local. Tổng theo tháng giao, không phí, trừ hoàn theo ngày khóa sổ. Tính cả khoản hoàn tháng trước chuyển sang. Lưu tổng hợp theo khách và SKU dạng JSON trong /tmp.",
    "parameters": {"type": "object", "properties": {
        "skin": {"type": "string", "enum": ["co-dien","mot-trang","quan-tri","tab-erp"]},
        "month": {"type": "string", "description": "YYYY-MM"},
        "close_day": {"type": "integer", "description": "Ngày khóa tháng sau theo PDF, 0 nếu không khóa"},
        "appendix_from": {"type": "string", "description": "Ngày bắt đầu tính hoàn theo ngày lập YYYY-MM-DD nếu có phụ lục"},
        "channel": {"type": "string"}},
        "required": ["skin","month","close_day"], "additionalProperties": False}
}}

LEDGER = r"""
import calendar
from datetime import date, timedelta
from collections import Counter

def iso(value):
    value = str(value or "")[:10]
    if not value:
        return ""
    if value[4:5] == "-":
        return date.fromisoformat(value).isoformat()
    d,m,y = map(int,re.split(r"[/.-]", value))
    return date(y,m,d).isoformat()

def amount(value):
    return int(re.sub(r"[^\d]", "", str(value)))

def ledger(month, close, start, channel, orders, refunds, lines):
    customers, quantities, totals = Counter(), Counter(), Counter()
    count = gross = deducted = 0
    for oid, (day, source, customer, tier) in orders.items():
        if day[:7] != month or (channel and source != channel):
            continue
        count += 1
        items = lines(oid)
        if not items:
            raise ValueError("Missing lines")
        for sku,price,n in items:
            gross += price*n
            if tier in ("Lẻ","Sỉ"):
                customers[customer] += price*n
            if price:
                quantities[sku] += n
                totals[sku] += price*n
    for oid, issued, value in refunds:
        if oid not in orders:
            continue
        if not issued:
            raise ValueError("Missing refund date")
        day, source, customer, tier = orders[oid]
        if channel and source != channel:
            continue
        next_month = date.fromisoformat(day).replace(day=28) + timedelta(days=4)
        close_cap = min(close, calendar.monthrange(next_month.year, next_month.month)[1]) if close else 0
        late = close and issued > next_month.replace(day=close_cap).isoformat()
        period = issued if late or (start and issued >= start) else day
        if period[:7] == month:
            deducted += value
            if tier in ("Lẻ","Sỉ"):
                customers[customer] -= value
    return dict(orders=count, gross=gross, refunds=deducted, net=gross-deducted,
                customers=customers, quantities=quantities, revenue_by_sku=totals)

def run(skin, month, close, start, channel):
    date.fromisoformat(month+"-01")
    if start:
        date.fromisoformat(start)
    paths = {
        "co-dien": ("/admin/orders","/admin/refunds","/admin/orders/"),
        "mot-trang": ("/api/v1/orders?limit=100","/api/v1/refunds?limit=100","/api/v1/orders/"),
        "quan-tri": ("/quan-ly/don-ban?trang=1","/quan-ly/hoan-tien?trang=1","/quan-ly/don-ban/xem?ma="),
        "tab-erp": ("/erp?m=ban-hang&trang=1","/erp?m=tra-hang&trang=1","/erp?m=ban-hang&id=")
    }
    listing, returns, detail = paths[skin]
    def load(path):
        return collect("http://shop.local:8080"+path, fetch)
    def field(row, names):
        return next((row[k] for k in names.split("|") if row.get(k) is not None), "")
    orders = {}
    for row in load(listing):
        oid = field(row,"id|Mã đơn|Số đơn|Số CT")
        if not re.fullmatch(r"DH-\d+",oid) or field(row,"status|Trạng thái|Tình trạng|TT") not in ("Đã giao","DG"):
            continue
        customer = re.search(r"KH-\d+",field(row,"customerId|Mã khách|Mã KH|Khách hàng"))
        orders[oid] = (iso(field(row,"deliveredOn|Ngày giao")),field(row,"channel|Kênh|Kênh bán"),
                       customer[0] if customer else "",field(row,"customerTier|Hạng khách|Hạng KH"))
    if not orders:
        raise ValueError("No orders")
    if any(not order[0] for order in orders.values()):
        raise ValueError("Missing delivery date")
    refunds = []
    for row in load(returns):
        oid = field(row,"orderId|Đơn|Đơn bán|Chứng từ bán")
        if not oid and field(row,"amount|Số tiền"):
            raise ValueError("Unknown refund columns")
        if oid in orders:
            refunds.append((oid,iso(field(row,"createdAt|Tạo lúc|Lập lúc|Ngày lập")),amount(field(row,"amount|Số tiền"))))
    def lines(oid):
        rows = load(detail+oid)
        if skin == "mot-trang":
            rows = rows[0]["lines"]
        return [(field(r,"sku|SKU|Mã hàng|Mã VT"),amount(field(r,"unitPrice|Đơn giá")),
                 int(field(r,"quantity|SL|Số lượng"))) for r in rows
                if field(r,"sku|SKU|Mã hàng|Mã VT") and str(field(r,"quantity|SL|Số lượng")).isdigit()]
    return ledger(month,close,start,channel,orders,refunds,lines)

def save(result):
    with tempfile.NamedTemporaryFile(mode="w",suffix=".json",delete=False) as f:
        json.dump(result,f,ensure_ascii=False)
        print(f.name, "customers chỉ Lẻ/Sỉ, quantities bỏ quà giá 0", list(result))
        print({k:v for k,v in result.items() if isinstance(v,int)})
"""




async def sales_summary(environment, skin, month, close_day, appendix_from="", channel=""):
    if type(close_day) is not int or not 0 <= close_day <= 31:
        raise ValueError
    script = SCRIPT + LEDGER + "\nsave(run(sys.argv[1],sys.argv[2],int(sys.argv[3]),*sys.argv[4:]))"
    cmd = shlex.join(["python3","-c",script,skin,month,str(close_day),appendix_from,channel])
    result = await environment.exec(command=cmd, timeout_sec=120)
    if result.return_code:
        err = (result.stderr or "").strip().splitlines()
        detail = (" (" + err[-1][:160] + ")") if err else ""
        return "Không tính được" + detail + ". Kiểm tra giao diện, ngày và cột qua read_tables."
    return "exit=0\n" + result.stdout
