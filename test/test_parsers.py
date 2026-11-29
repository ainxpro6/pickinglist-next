import base64
import io
import json
import os
import subprocess
import sys
import unittest

import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_DIR = os.path.join(ROOT_DIR, "api")
TEST_DIR = os.path.dirname(os.path.abspath(__file__))

if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

import process as api_process
import ubah1
import ubah2


class TestPdfParser(unittest.TestCase):
    def test_sample_pdf_extraction(self):
        pdf_path = os.path.join(TEST_DIR, "sample.pdf")
        rows = ubah1.main(pdf_path)
        self.assertEqual(len(rows), 32)
        self.assertEqual(rows[0]["SKU"], "BABYHAPPY-M34")
        self.assertEqual(rows[0]["Qty"], 28)
        self.assertEqual(rows[-1]["SKU"], "MKB30ML-CHAMOMILE")
        self.assertEqual(rows[-1]["Qty"], 1)
        for row in rows:
            self.assertLessEqual(len(row["Nama Produk"]), 90)
            self.assertTrue(row["SKU"])
            self.assertGreater(row["Qty"], 0)

    def test_sample2_pdf_extraction(self):
        pdf_path = os.path.join(TEST_DIR, "sample2.pdf")
        rows = ubah1.main(pdf_path)
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]["SKU"], "MERRIES-L44")
        self.assertEqual(rows[0]["Qty"], 62)
        self.assertEqual(rows[-1]["SKU"], "MYBABYTELON-145ML")
        self.assertEqual(rows[-1]["Qty"], 1)
        for row in rows:
            self.assertLessEqual(len(row["Nama Produk"]), 90)


class TestExcelParser(unittest.TestCase):
    def test_excel_handles_nan_and_sorts(self):
        df = pd.DataFrame(
            {
                " Nama produk ": ["Produk A", "Produk B", "Produk A"],
                "Nama varian": [None, "Merah", None],
                "SKU": ["SKU-A", "SKU-B", "SKU-A"],
                "Total Kuantitas": ["2", 10, 2],
            }
        )
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        buf.seek(0)

        records = ubah2.main(buf)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["SKU"], "SKU-B")
        self.assertEqual(records[0]["Qty"], 10)
        self.assertEqual(records[1]["Nama varian"], "")
        # Ensure strict JSON serialization (no NaN)
        serialized = json.dumps(records, allow_nan=False)
        self.assertIn("SKU-A", serialized)

    def test_excel_missing_columns_raises_value_error(self):
        df = pd.DataFrame({"Wrong Col": ["x"]})
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        buf.seek(0)

        with self.assertRaises(ValueError):
            ubah2.main(buf)


class TestApiProcess(unittest.TestCase):
    def test_ssrf_blocks_private_and_invalid_urls(self):
        for bad_url in [
            "ftp://example.com/list.pdf",
            "http://127.0.0.1/secret.pdf",
            "http://169.254.169.254/latest/meta-data/",
            "http://localhost:3000/test.pdf",
        ]:
            with self.assertRaises(api_process.ProcessError):
                api_process._validate_public_url(bad_url)

    def test_multipart_parser(self):
        boundary = "----TestBoundary123"
        pdf_bytes = b"%PDF-1.4\nfake"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="test.pdf"\r\n'
            f"Content-Type: application/pdf\r\n\r\n"
        ).encode("utf-8") + pdf_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        parsed_bytes, filename, pdf_url = api_process._parse_multipart(
            f"multipart/form-data; boundary={boundary}", body
        )
        self.assertEqual(parsed_bytes, pdf_bytes)
        self.assertEqual(filename, "test.pdf")
        self.assertIsNone(pdf_url)

    def test_cli_processes_sample_pdf(self):
        pdf_path = os.path.join(TEST_DIR, "sample2.pdf")
        with open(pdf_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")

        payload = json.dumps({"file_base64": b64, "filename": "sample2.pdf"})
        proc = subprocess.run(
            [sys.executable, os.path.join(API_DIR, "process.py")],
            input=payload,
            text=True,
            capture_output=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        self.assertTrue(result["success"])
        self.assertEqual(len(result["data"]), 10)
        self.assertEqual(result["data"][0]["SKU"], "MERRIES-L44")

    def test_rejects_disallowed_extension(self):
        with self.assertRaises(api_process.ProcessError):
            api_process.process_input(file_bytes=b"hello", filename="notes.txt")


if __name__ == "__main__":
    unittest.main()
