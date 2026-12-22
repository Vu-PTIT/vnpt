import json

from openpyxl import load_workbook


def prepare(task):
    workbook = load_workbook(task.path / "environment/files/data.xlsx", data_only=True)
    try:
        sheet = workbook["Sheet1"]
        lookup = {code: group for code, group in sheet.iter_rows(
            min_row=5, min_col=7, max_col=8, values_only=True) if code}
        rows = {}
        for i in range(5, 12):
            codes = (sheet[f"C{i}"].value or "").split(";")
            rows[f"D{i}"] = [lookup[c.strip()] for c in codes if c.strip() in lookup]
    finally:
        workbook.close()
    return task.instruction + "\nNhóm đã tra theo từng ô đích: " + json.dumps(rows, ensure_ascii=False) + (
        "\nChỉ loại trùng trong từng ô, sắp theo số nhóm và nối bằng dấu phẩy rồi khoảng trắng. "
        "Chỉ trả JSON gồm các khóa D5 đến D11 và chuỗi cần điền. Ô trống ghi null.")


def expected(gold):
    return {k.split("!")[-1]: v for k, v in gold["groups"][0]["cells"].items()}

