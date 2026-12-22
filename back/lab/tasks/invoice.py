import base64


def prepare(task):
    image, = (task.path / "environment/files/hoa_don").glob("*.png")
    raw = base64.b64encode(image.read_bytes()).decode("ascii")
    return [{"type": "text", "text": task.instruction + (
        "\nTrong lần thử này trả một JSON duy nhất gồm tong_tien (số nguyên), "
        "ngay (chuỗi dd/mm/yyyy), tong_so_luong (số nguyên). Đọc từng dòng trước khi cộng.")},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + raw}}]


def expected(gold):
    return gold["truong"]

