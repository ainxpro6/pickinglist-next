from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler
import base64
import ipaddress
import io
import json
import os
import socket
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

# Ensure sibling modules (ubah1, ubah2) are importable on Vercel and locally
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ubah1 import main as process_pdf
from ubah2 import main as process_excel

ALLOWED_EXTENSIONS = {"pdf", "xlsx", "xls"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
REQUEST_TIMEOUT_SECONDS = 15


class ProcessError(Exception):
    """Structured error with HTTP status code for API responses."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_extension_from_content_type(content_type: str):
    content_type = content_type.lower()
    if "pdf" in content_type:
        return "pdf"
    if "excel" in content_type or "spreadsheet" in content_type:
        return "xlsx"
    return None


def _validate_public_url(url: str) -> str:
    """Validate URL scheme and block private/loopback/link-local targets (SSRF guard)."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ProcessError("URL tidak valid. Gunakan protokol http:// atau https://.", 400)

    hostname = parsed.hostname
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ProcessError("Host URL tidak dapat dijangkau. Periksa kembali URL Anda.", 400) from exc

    if not addr_info:
        raise ProcessError("Host URL tidak valid.", 400)

    for entry in addr_info:
        ip_str = entry[4][0]
        # Strip IPv6 zone ID if present
        ip_str = ip_str.split("%", 1)[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ProcessError("URL mengarah ke alamat jaringan yang tidak diizinkan.", 400)

    return url.strip()


class _SafeRedirectHandler(HTTPRedirectHandler):
    """Re-validate redirect targets against SSRF rules."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_from_url(url: str):
    """Fetch file from a validated public URL and return (BytesIO, extension)."""
    safe_url = _validate_public_url(url)
    opener = build_opener(_SafeRedirectHandler)
    req = Request(safe_url, headers={"User-Agent": "Mozilla/5.0"})

    try:
        with opener.open(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit() and int(content_length) > MAX_FILE_BYTES:
                raise ProcessError("Ukuran file dari link melebihi batas maksimal 10MB.", 400)

            chunks = []
            total_read = 0
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                total_read += len(chunk)
                if total_read > MAX_FILE_BYTES:
                    raise ProcessError("Ukuran file dari link melebihi batas maksimal 10MB.", 400)
                chunks.append(chunk)

            raw_bytes = b"".join(chunks)
            content_type = response.headers.get("Content-Type", "").lower()
            ext = get_extension_from_content_type(content_type)
            if ext is None:
                path_lower = urlparse(safe_url).path.lower()
                if path_lower.endswith(".xlsx"):
                    ext = "xlsx"
                elif path_lower.endswith(".xls"):
                    ext = "xls"
                else:
                    ext = "pdf"

            return io.BytesIO(raw_bytes), ext
    except ProcessError:
        raise
    except HTTPError as exc:
        if exc.code == 404:
            raise ProcessError("Link tidak ditemukan (404). Periksa kembali URL Anda.", 400) from exc
        raise ProcessError(f"Gagal mengakses link. Status Code: {exc.code}", 400) from exc
    except URLError as exc:
        raise ProcessError("Gagal koneksi server. Pastikan link benar dan aktif.", 400) from exc
    except TimeoutError as exc:
        raise ProcessError("Waktu koneksi ke link habis. Silakan coba lagi.", 400) from exc


def _normalize_records(data_records):
    normalized = []
    for record in data_records:
        qty_raw = record.get("Qty", record.get("Total Kuantitas", 0))
        try:
            qty_val = int(qty_raw) if qty_raw not in (None, "") else 0
        except (TypeError, ValueError):
            qty_val = 0

        normalized.append({
            "Nama Produk": str(record.get("Nama Produk") or record.get("Nama produk") or ""),
            "Varian": str(record.get("Varian") or record.get("Nama varian") or ""),
            "SKU": str(record.get("SKU") or ""),
            "Qty": qty_val,
        })
    return normalized


def process_input(file_bytes=None, filename=None, pdf_url=None):
    """Shared processing pipeline for both Vercel serverless handler and local CLI."""
    file_obj = None
    file_extension = None

    if file_bytes is not None:
        if len(file_bytes) == 0:
            raise ProcessError("File yang diupload kosong.", 400)
        if len(file_bytes) > MAX_FILE_BYTES:
            raise ProcessError("Ukuran file melebihi batas maksimal 10MB.", 400)

        if not filename or not allowed_file(filename):
            raise ProcessError(
                "Format file tidak diizinkan! Hanya PDF (.pdf) dan Excel (.xlsx/.xls) yang diperbolehkan.",
                400,
            )
        file_extension = filename.rsplit(".", 1)[1].lower()
        file_obj = io.BytesIO(file_bytes)
    elif pdf_url and pdf_url.strip():
        file_obj, file_extension = _fetch_from_url(pdf_url.strip())
    else:
        raise ProcessError("Mohon pilih file atau masukkan link terlebih dahulu!", 400)

    if file_extension == "pdf":
        data_records = process_pdf(file_obj)
    elif file_extension in {"xlsx", "xls"}:
        data_records = process_excel(file_obj)
    else:
        raise ProcessError("Format file tidak didukung.", 400)

    if not data_records:
        raise ProcessError("Data tidak ditemukan atau file kosong.", 400)

    return _normalize_records(data_records)


def _parse_multipart(content_type_header: str, body: bytes):
    """Parse multipart/form-data without deprecated cgi module (Python 3.13+ compatible)."""
    header_prefix = f"Content-Type: {content_type_header}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    message = BytesParser(policy=email_policy).parsebytes(header_prefix + body)

    file_bytes = None
    filename = None
    pdf_url = None

    if not message.is_multipart():
        return file_bytes, filename, pdf_url

    for part in message.iter_parts():
        disposition = part.get("Content-Disposition", "")
        if not disposition:
            continue
        field_name = part.get_param("name", header="content-disposition")
        part_filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""

        if field_name == "file" and part_filename:
            file_bytes = payload
            filename = part_filename
        elif field_name == "pdf_url":
            pdf_url = payload.decode("utf-8", errors="replace").strip()

    return file_bytes, filename, pdf_url


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            content_type_header = self.headers.get("Content-Type", "")
            content_length_raw = self.headers.get("Content-Length", "0")
            try:
                content_length = int(content_length_raw)
            except ValueError:
                content_length = 0

            if content_length <= 0:
                self._send_json(400, {
                    "success": False,
                    "message": "Request body kosong.",
                })
                return

            if content_length > MAX_FILE_BYTES + (2 * 1024 * 1024):
                self._send_json(413, {
                    "success": False,
                    "message": "Ukuran file melebihi batas maksimal 10MB.",
                })
                return

            if "multipart/form-data" not in content_type_header:
                self._send_json(400, {
                    "success": False,
                    "message": "Content-Type harus multipart/form-data.",
                })
                return

            body = self.rfile.read(content_length)
            file_bytes, filename, pdf_url = _parse_multipart(content_type_header, body)

            normalized = process_input(
                file_bytes=file_bytes,
                filename=filename,
                pdf_url=pdf_url,
            )
            self._send_json(200, {"success": True, "data": normalized})

        except ProcessError as exc:
            self._send_json(exc.status_code, {"success": False, "message": exc.message})
        except ValueError as exc:
            self._send_json(400, {"success": False, "message": str(exc)})
        except Exception as exc:
            print(f"System Error: {repr(exc)}", file=sys.stderr)
            self._send_json(500, {
                "success": False,
                "message": f"Terjadi kesalahan sistem: {str(exc)}",
            })

    def do_GET(self):
        """Handle GET requests with pdf_url query parameter."""
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        pdf_url = params.get("pdf_url", [""])[0].strip()

        if not pdf_url:
            self._send_json(400, {
                "success": False,
                "message": "Parameter pdf_url diperlukan.",
            })
            return

        try:
            normalized = process_input(pdf_url=pdf_url)
            self._send_json(200, {"success": True, "data": normalized})
        except ProcessError as exc:
            self._send_json(exc.status_code, {"success": False, "message": exc.message})
        except ValueError as exc:
            self._send_json(400, {"success": False, "message": str(exc)})
        except Exception as exc:
            print(f"System Error: {repr(exc)}", file=sys.stderr)
            self._send_json(500, {
                "success": False,
                "message": f"Terjadi kesalahan: {str(exc)}",
            })

    def _send_json(self, status_code, data):
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"))


def _run_cli():
    """Local dev entrypoint invoked by Next.js route via stdin JSON."""
    try:
        raw_stdin = sys.stdin.read()
        input_data = json.loads(raw_stdin) if raw_stdin.strip() else {}

        file_bytes = None
        filename = input_data.get("filename")
        pdf_url = input_data.get("pdf_url")

        if input_data.get("file_base64"):
            file_bytes = base64.b64decode(input_data["file_base64"])

        normalized = process_input(
            file_bytes=file_bytes,
            filename=filename,
            pdf_url=pdf_url,
        )
        print(json.dumps({"success": True, "data": normalized}, ensure_ascii=False, allow_nan=False))
    except ProcessError as exc:
        print(json.dumps({"success": False, "message": exc.message}, ensure_ascii=False))
    except ValueError as exc:
        print(json.dumps({"success": False, "message": str(exc)}, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"success": False, "message": f"Terjadi kesalahan sistem: {str(exc)}"}, ensure_ascii=False))


if __name__ == "__main__":
    _run_cli()
