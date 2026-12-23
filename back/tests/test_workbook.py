import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import subprocess
import shlex
import sys
import os
from openpyxl import load_workbook

from harness.tools.workbook import XLSX, WRITER, preview
from lab.catalog import catalog


class WorkbookTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "test.xlsx"
        self.scope = {}
        exec(XLSX + WRITER, self.scope)

    def test_new_workbook(self):
        rows = [["Tên", "Tiền"],["Đỗ Hà",12345],["=kept as text",None]]
        self.scope["create"](self.out,"Tong hop",rows)
        book = load_workbook(self.out)
        self.assertEqual(book.sheetnames, ["Tong hop"])
        self.assertEqual(list(book.active.values),list(map(tuple, rows)))
        self.assertEqual(book.active["A3"].data_type, "s")
        book.close()

    def test_patch_all_task_workbooks(self):
        n = 0
        for task in catalog().values():
            path = task.path/"environment/files/data.xlsx"
            if not path.exists():
                continue
            n += 1
            with self.subTest(task=task.name):
                book = load_workbook(path)
                first = book.sheetnames[0]
                before = list(book.active.values)
                self.scope["patch"](path,self.out,{first:{"AA580":123}})
                result = load_workbook(self.out)
                self.assertEqual(result.sheetnames, book.sheetnames)
                self.assertEqual(result[first]["AA580"].value, 123)
                self.assertEqual(list(result[first].iter_rows(max_row=len(before),max_col=len(before[0]),values_only=True)),before)
                book.close()
                result.close()
        self.assertGreater(n,0)

    def test_no_source_overwrite(self):
        self.scope["create"](self.out,"Bảng",[[1]])
        with self.assertRaises(ValueError):
            self.scope["patch"](self.out,self.out,{"Bảng":{"A1":2}})

    async def test_materialize_helper(self):
        test = self
        class Local:
            async def exec(self,command,timeout_sec):
                args = shlex.split(command)
                args[0] = sys.executable
                r = subprocess.run(args, capture_output=True, encoding="utf8", timeout=timeout_sec,
                                   env={**os.environ, "TMPDIR":test.tmp.name, "TEMP":test.tmp.name, "TMP":test.tmp.name})
                test.assertEqual(r.returncode,0,r.stderr)
                directory = Path(r.stdout.splitlines()[0])
                test.assertTrue((directory / "sheetkit.py").is_file())
                test.assertEqual(directory.parent.resolve(),Path(test.tmp.name).resolve())
                test.assertTrue(directory.name.startswith("xlsx_"))
                return SimpleNamespace(stdout="/tmp/xlsx_mock\n",return_code=0)
        self.assertIn("sheetkit",await preview(Local(),"/app/output/bang_ke.xlsx"))
