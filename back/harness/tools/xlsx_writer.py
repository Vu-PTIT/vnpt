"""Small XLSX helpers deployed inside the isolated task for use by shell scripts.

The source string is combined with XLSX from workbook.py. It deliberately
supports static scalar values, not formulas, styles or general OOXML authoring.
"""

WRITER = r'''
from pathlib import Path
import os, tempfile, math

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
ET.register_namespace("", MAIN)
ET.register_namespace("r", REL)

def _xml(el):
    return ET.tostring(el, encoding="utf-8", xml_declaration=True)

def _main(tag):
    return "{"+MAIN+"}"+tag

def _index(ref):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", ref)
    if not match:
        raise ValueError("Invalid cell: "+ref)
    col = 0
    for letter in match[1]:
        col = 26*col + ord(letter)-64
    row = int(match[2])
    if col>16384 or row>1048576:
        raise ValueError("Cell outside sheet")
    return row,col

def _letters(n):
    text = ""
    while n:
        n, pos = divmod(n-1,26)
        text = chr(pos+65)+text
    return text

def _apply(root, updates):
    data = root.find(_main("sheetData"))
    rows = {int(x.get("r")):x for x in data.findall(_main("row"))}
    for key,value in updates.items():
        r,c = _index(key)
        if r not in rows:
            if value is None:
                continue
            rows[r] = ET.SubElement(data,_main("row"),r=str(r))
        row = rows[r]
        cell = row.find(_main("c")+"[@r='"+key+"']")
        if cell is None:
            if value is None:
                continue
            cell = ET.SubElement(row,_main("c"),r=key)
        for child in list(cell):
            cell.remove(child)
        cell.attrib.pop("t",None)
        if value is None:
            continue
        if isinstance(value,str):
            if len(value)>32767 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]",value):
                raise ValueError("Invalid text at "+key)
            cell.set("t","inlineStr")
            txt = ET.SubElement(ET.SubElement(cell,_main("is")),_main("t"))
            txt.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
            txt.text = value
        elif isinstance(value,(int,float,Decimal)) and type(value)!=bool and math.isfinite(value):
            cell.set("t","n")
            ET.SubElement(cell,_main("v")).text = str(value)
        else:
            raise TypeError("Use str, number or None at "+key)
    for row in rows.values():
        row[:] = sorted(row,key=lambda x: _index(x.get("r"))[1] if x.tag==_main("c") else 20000)
    data[:] = [rows[n] for n in sorted(rows)]
    dim = root.find(_main("dimension"))
    if dim is not None:
        indexes = [_index(c.get("r")) for c in data.iter(_main("c"))]
        if indexes:
            dim.set("ref","A1:"+_letters(max(x[1] for x in indexes))+str(max(x[0] for x in indexes)))

def _write(path, parts):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp = Path(f.name)
    try:
        with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as out:
            for name, content in parts.items():
                out.writestr(name,content)
        workbook(temp)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def patch(src,dst,changes):
    """changes = {sheet_name: {"A2": 12, "C5": None}}"""
    if Path(src).resolve()==Path(dst).resolve():
        raise ValueError("Output must differ from source")
    with zipfile.ZipFile(src) as z:
        parts = {k:z.read(k) for k in z.namelist()}
    targets = {node.get("Id"):node.get("Target") for node in ET.fromstring(parts["xl/_rels/workbook.xml.rels"])}
    sheets = ET.fromstring(parts["xl/workbook.xml"]).findall(".//{*}sheet")
    byname = {s.get("name"):s.get("{"+REL+"}id") for s in sheets}
    for name,updates in changes.items():
        part = posixpath.normpath(posixpath.join("xl",targets[byname[name]])).lstrip("/")
        sheet = ET.fromstring(parts[part])
        _apply(sheet,updates)
        parts[part]=_xml(sheet)
    _write(dst,parts)

def create(dst,sheet,rows):
    """Write one new sheet from lists of strings/numbers/None including header."""
    if not sheet or len(sheet)>31 or re.search(r"[\\/*?:\[\]]",sheet):
        raise ValueError("Invalid sheet name")
    root=ET.Element(_main("worksheet"))
    ET.SubElement(root,_main("sheetData"))
    _apply(root,{_letters(j)+str(i):v for i,row in enumerate(rows,1) for j,v in enumerate(row,1)})
    wb=ET.Element(_main("workbook"))
    node=ET.SubElement(ET.SubElement(wb,_main("sheets")),_main("sheet"),name=sheet,sheetId="1")
    node.set("{"+REL+"}id","rId1")
    def rels(kind,target):
        rel=ET.Element("Relationships",xmlns=PKG)
        ET.SubElement(rel,"Relationship",Id="rId1",Type=REL+"/"+kind,Target=target)
        return _xml(rel)
    types=ET.Element("Types",xmlns=CT)
    ET.SubElement(types,"Default",Extension="rels",ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(types,"Default",Extension="xml",ContentType="application/xml")
    for part,kind in [("workbook.xml","sheet.main"),("worksheets/sheet1.xml","worksheet")]:
        ET.SubElement(types,"Override",PartName="/xl/"+part,ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml."+kind+"+xml")
    _write(dst,{"[Content_Types].xml":_xml(types),"_rels/.rels":rels("officeDocument","xl/workbook.xml"),
        "xl/workbook.xml":_xml(wb),"xl/_rels/workbook.xml.rels":rels("worksheet","worksheets/sheet1.xml"),
        "xl/worksheets/sheet1.xml":_xml(root)})
'''
