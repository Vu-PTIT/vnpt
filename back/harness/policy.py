"""Route from the instruction only. No host task metadata at inference."""
import re

from .prompts import CRITERIA, FOCUS, guidance

# Stable cues instead of IDs, dates or fixture answers.
CUES = {
    "d1": {"tra-cuu-doanh-so":"báo cáo doanh số", "cap-nhat-gia-hang-loat":"định giá bán",
           "dieu-chinh-ton-kho":"kiểm kê hàng hóa", "duyet-phieu-chi-gui":"phần mềm duyệt phiếu chi",
           "nhap-kho-theo-giao-hang":"quy trình nhập kho"},
    "d2": {"tra-nhieu-ma":"lookup table", "bang-cong-luong":"bảng lương", "cong-theo-thang":"sổ chi",
           "dien-gia-tri":"bảng điểm", "duyet-chi-quy":"quy_che_chi_tien_mat", "duyet-don-nghi-phep":"bảng công",
           "duyet-thanh-toan-ncc":"de_nghi_tt.xlsx", "max-theo-nhom":"sáp nhập","tach-thanh-dong":"mỗi dòng một đơn"},
    "d3": {"chuyen-du-lieu-cu":"du_lieu_cu", "don-thu-muc-chung":"quy_che_don_dep", "khoi-phuc-sao-luu":"sao lưu",
           "phan-tich-nhat-ky":"/app/logs", "ra-soat-du-lieu-ca-nhan":"dữ liệu cá nhân", "sua-cau-hinh":"/app/config"},
    "d4": {"tong-tien-hoa-don":"tong_so_luong", "doi-chieu-nhap-kho":"mặt hàng nhận thiếu", "hoa-don-viet-tay":"phiếu thu",
           "tim-hoa-don":"tong_ca_ba_hoa_don", "tong-theo-cua-hang":"bang_ke.xlsx", "tra-danh-sach":"danh_sach.pdf",
           "trich-cong-van":"cong_van.pdf", "xem-bao-cao":"tỷ suất lợi nhuận", "xem-hop-dong":"hợp đồng lao động",
           "xem-tim-hoa-don":"ten_cua_hang"},
    "d5": {"xep-lich-phong-van":"phỏng vấn", "cap-nhat-thong-tin-khach":"cập nhật hồ sơ",
           "chon-nha-cung-cap":"báo giá", "doi-chieu-ba-ben":"đối chiếu ba bên", "don-hang-b2b":"bang_gia.xlsx",
           "ho-so-du-thau":"dự thầu","tra-cuu-bao-hanh":"bảo hành"},
    "d6": {"huy-doi-don":"hủy, đổi đơn", "ap-dung-ma-giam-gia":"mã giảm giá", "cong-tac-phi":"công tác phí",
           "duyet-nghi-phep":"đơn nghỉ đang chờ", "han-muc-cong-no":"duyệt công nợ", "hoan-tien":"hoàn tiền"}
}


def classify(text):
    text = text.casefold()
    for domain, families in CUES.items():
        for family, cue in families.items():
            if cue in text:
                return domain, family
    return "general", ""


def choose(models, domain, step, failed=False, visual=False):
    available = {m.rsplit("/", 1)[-1]: m for m in models}
    if visual:
        target = "v-swift"
    elif failed or (step == 0 and domain in ("d1", "d3", "d5", "d6", "general")):
        target = "v-pro"
    elif domain in ("d5", "d6") and step >= 6:
        target = "v-pro"
    elif domain == "d2" or (domain == "d3" and step >= 2):
        target = "v-flash"
    else:
        target = "v-swift"
    return available.get(target, models[0])


def outputs(text):
    return sorted(set(re.findall(r"/app/output/[\w./-]+?\.(?:xlsx|json|csv|txt)\b", text)))
