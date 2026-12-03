"""Tanmay owns paper ingestion, PDF extraction and page-aware passages."""
import http.client
import ipaddress
import os
import re
import socket
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Callable

from research_agent.discovery import fixture_records
from research_agent.models import Document, Paper, Passage

MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_PAGE_COUNT = 200
MAX_CHUNK_SIZE = 1200
DOWNLOAD_SOCKET_TIMEOUT = 10
DOWNLOAD_DEADLINE = 30
DOWNLOAD_CHUNK_SIZE = 64 * 1024
MAX_REDIRECTS = 3
ALLOWED_DOWNLOAD_HOSTS = frozenset({"arxiv.org"})
_NUMBER_PATTERN = re.compile(
    r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?![\w.])"
)
_NEW_ARXIV_ID_PATTERN = re.compile(r"\d{4}\.\d{4,5}(?:v[1-9]\d*)?")
_OLD_ARXIV_ID_PATTERN = re.compile(
    r"([A-Za-z][A-Za-z0-9.-]*)/(\d{7})(?:v[1-9]\d*)?"
)
_OLD_ARXIV_CATEGORIES = frozenset(
    {
        "acc-phys",
        "adap-org",
        "alg-geom",
        "ao-sci",
        "atom-ph",
        "bayes-an",
        "chao-dyn",
        "chem-ph",
        "cmp-lg",
        "comp-gas",
        "cond-mat",
        "cs",
        "dg-ga",
        "econ",
        "funct-an",
        "gr-qc",
        "hep-ex",
        "hep-lat",
        "hep-ph",
        "hep-th",
        "math",
        "math-ph",
        "mtrl-th",
        "nlin",
        "nucl-ex",
        "nucl-th",
        "patt-sol",
        "physics",
        "plasm-ph",
        "q-alg",
        "q-bio",
        "q-fin",
        "quant-ph",
        "solv-int",
        "stat",
        "supr-con",
    }
)
_SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class PassageChunkMetadata:
    passage_index: int
    page: int
    chunk_index: int


@dataclass(frozen=True)
class ReaderWarning:
    code: str
    page: int
    message: str


@dataclass(frozen=True)
class ReaderResult:
    document: Document
    chunk_metadata: tuple[PassageChunkMetadata, ...]
    warnings: tuple[ReaderWarning, ...]


class PdfIngestError(Exception):
    """Base error for local PDF ingestion failures."""


class PdfEmptyError(PdfIngestError):
    """Raised when a PDF is empty or contains no extractable text."""


class PdfCorruptError(PdfIngestError):
    """Raised when the PDF parser cannot read a file."""


class PdfEncryptedError(PdfIngestError):
    """Raised when a PDF cannot be opened with an empty password."""


class PdfScannedError(PdfIngestError):
    """Raised when pages appear to contain scanned images without text."""

    def __init__(self, pages: list[int]):
        self.pages = list(pages)
        page_list = ", ".join(str(page) for page in self.pages)
        super().__init__(
            f"No extractable text found on image-only pages: {page_list}. "
            "OCR or manual review is required."
        )


class PdfLimitError(PdfIngestError):
    """Raised when a PDF exceeds an ingestion limit."""


class DownloadRejected(PdfIngestError):
    """Raised when a PDF download target fails validation."""


class DownloadFailed(PdfIngestError):
    """Raised when a validated PDF download cannot be completed."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


def read_demo(paper: Paper) -> Document:
    if not paper.is_demo:
        raise ValueError("Only synthetic papers can use the demo reader.")
    record = next((r for r in fixture_records() if r["paper"]["id"] == paper.id), None)
    if record is None:
        raise ValueError("Unknown demo paper.")
    passages = tuple(Passage(paper.id, p["page"], p["text"]) for p in record["passages"])
    return Document(paper, passages, "synthetic_full_text")


def read_pdf(
    path: Path,
    paper: Paper,
    *,
    max_file_size: int = MAX_FILE_SIZE,
) -> Document:
    """Read bounded local PDF text, preserving physical page numbers."""
    return read_pdf_with_report(path, paper, max_file_size=max_file_size).document


def read_pdf_with_report(
    path: Path,
    paper: Paper,
    *,
    max_file_size: int = MAX_FILE_SIZE,
) -> ReaderResult:
    """Read a PDF and return page-aware passages, metadata and warnings."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError, DependencyError

    file_size = path.stat().st_size
    if file_size == 0:
        raise PdfEmptyError(f"PDF file is empty: {path}")
    if file_size > max_file_size:
        raise PdfLimitError(
            f"PDF is {file_size} bytes; the limit is {max_file_size} bytes."
        )

    with path.open("rb") as pdf_file:
        pdf_bytes = pdf_file.read(max_file_size + 1)
    if not pdf_bytes:
        raise PdfEmptyError(f"PDF file is empty: {path}")
    if len(pdf_bytes) > max_file_size:
        raise PdfLimitError(
            f"PDF grew beyond the {max_file_size}-byte file size limit while reading."
        )

    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except DependencyError as error:
                raise PdfEncryptedError(
                    "Encrypted PDF needs optional decryption support. Provide an unlocked text-based PDF."
                ) from error
            except PdfReadError as error:
                raise PdfEncryptedError(
                    "PDF is encrypted and could not be opened with an empty password."
                ) from error
            if not decrypted:
                raise PdfEncryptedError(
                    "PDF is encrypted and requires a non-empty password."
                )

        pages = reader.pages
        if len(pages) > MAX_PAGE_COUNT:
            raise PdfLimitError(
                f"PDF has {len(pages)} pages; the limit is {MAX_PAGE_COUNT} pages."
            )

        passages = []
        chunk_metadata = []
        warnings = []
        scanned_pages = []
        for number, page in enumerate(pages, 1):
            text = page.extract_text()
            if text and text.strip():
                page_text = text.strip()
                if _has_numeric_table_likelihood(page_text):
                    warnings.append(
                        ReaderWarning(
                            "table_like_content",
                            number,
                            f"Possible table-like numeric content on PDF page "
                            f"{number}; verify manually.",
                        )
                    )
                for chunk_index, chunk in enumerate(_chunk_page_text(page_text)):
                    passage_index = len(passages)
                    passages.append(Passage(paper.id, number, chunk))
                    chunk_metadata.append(
                        PassageChunkMetadata(passage_index, number, chunk_index)
                    )
            elif page.images:
                scanned_pages.append(number)

        if scanned_pages:
            raise PdfScannedError(scanned_pages)
        if not passages:
            raise PdfEmptyError(
                "PDF contains no extractable text. Provide a text-based PDF "
                "or an OCR-processed version."
            )
    except PdfIngestError:
        raise
    except PdfReadError as error:
        raise PdfCorruptError(
            f"Could not read PDF file {path}; it may be damaged or malformed."
        ) from error

    document = Document(paper, tuple(passages), "full_text")
    return ReaderResult(document, tuple(chunk_metadata), tuple(warnings))


def download_open_pdf(
    paper: Paper,
    dest_dir: Path,
    *,
    opener: Callable | None = None,
    resolver: Callable = socket.getaddrinfo,
) -> Path:
    """Download a verified open PDF from arXiv metadata.

    DNS is checked before each request, but urllib resolves the hostname again
    when connecting. The resulting DNS time-of-check/time-of-use risk remains
    because this implementation does not pin the connection to a validated IP.
    urllib's timeout bounds socket operations, not the full transfer; the
    monotonic deadline is checked between operations. A blocking DNS resolver
    cannot be interrupted by that deadline, but is checked again after return.
    """
    if getattr(paper, "is_demo", False):
        raise DownloadRejected("Demo papers cannot be downloaded.")

    current_url = _resolve_pdf_url(paper)
    deadline = time.monotonic() + DOWNLOAD_DEADLINE
    _validate_download_url(current_url, resolver, deadline)
    request_opener = opener
    if request_opener is None:
        request_opener = urllib.request.build_opener(_NoRedirectHandler()).open

    redirects = 0
    response = None
    temporary_path = None
    try:
        while True:
            remaining = _remaining_time(deadline)
            request = urllib.request.Request(
                current_url,
                headers={
                    "Accept": "application/pdf",
                    "User-Agent": "ResearchPaperSummariser/1.0",
                },
            )
            try:
                response = request_opener(
                    request,
                    timeout=min(DOWNLOAD_SOCKET_TIMEOUT, remaining),
                )
            except urllib.error.HTTPError as error:
                if _is_redirect(error.code):
                    location = _header(error.headers, "Location")
                    error.close()
                    response = None
                    current_url, redirects = _redirect_target(
                        current_url, location, redirects
                    )
                    _validate_download_url(current_url, resolver, deadline)
                    continue
                error.close()
                raise DownloadFailed(
                    f"PDF server returned HTTP {error.code}."
                ) from error
            except (
                urllib.error.URLError,
                http.client.HTTPException,
                OSError,
            ) as error:
                raise DownloadFailed("Could not retrieve the PDF from arXiv.") from error

            status = _response_status(response)
            if _is_redirect(status):
                location = _header(getattr(response, "headers", None), "Location")
                response.close()
                response = None
                current_url, redirects = _redirect_target(
                    current_url, location, redirects
                )
                _validate_download_url(current_url, resolver, deadline)
                continue
            if status != 200:
                raise DownloadFailed(f"PDF server returned HTTP {status}.")
            break

        content_length = _header(getattr(response, "headers", None), "Content-Length")
        if content_length is not None:
            try:
                declared_size = int(content_length)
            except (TypeError, ValueError) as error:
                raise DownloadRejected("PDF response has an invalid Content-Length.") from error
            if declared_size < 0:
                raise DownloadRejected("PDF response has an invalid Content-Length.")
            if declared_size > MAX_FILE_SIZE:
                raise DownloadRejected(
                    f"PDF exceeds the {MAX_FILE_SIZE}-byte download size limit."
                )

        destination_dir = Path(dest_dir)
        destination_dir.mkdir(parents=True, exist_ok=True)
        filename = _safe_pdf_filename(getattr(paper, "id", ""))
        destination = destination_dir / filename
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{filename}.",
            suffix=".tmp",
            dir=destination_dir,
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            total_size = 0
            signature = b""
            while True:
                _remaining_time(deadline)
                read_size = min(
                    DOWNLOAD_CHUNK_SIZE,
                    MAX_FILE_SIZE - total_size + 1,
                )
                try:
                    chunk = response.read(read_size)
                except (
                    urllib.error.URLError,
                    http.client.HTTPException,
                    OSError,
                ) as error:
                    raise DownloadFailed("PDF response ended during download.") from error
                _remaining_time(deadline)
                if not chunk:
                    break
                if not isinstance(chunk, bytes):
                    raise DownloadFailed("PDF response returned invalid data.")
                total_size += len(chunk)
                if total_size > MAX_FILE_SIZE:
                    raise DownloadRejected(
                        f"PDF exceeds the {MAX_FILE_SIZE}-byte download size limit."
                    )
                if len(signature) < 5:
                    signature += chunk[: 5 - len(signature)]
                    if len(signature) == 5 and not signature.startswith(b"%PDF-"):
                        raise DownloadRejected(
                            "Response does not have a PDF file signature."
                        )
                temporary_file.write(chunk)

        if not signature.startswith(b"%PDF-"):
            raise DownloadRejected("Response does not have a PDF file signature.")
        _remaining_time(deadline)
        response.close()
        response = None
        _remaining_time(deadline)
        os.replace(temporary_path, destination)
        temporary_path = None
        return destination
    except (DownloadRejected, DownloadFailed):
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        raise DownloadFailed("Could not save the downloaded PDF.") from error
    finally:
        cleanup_error = None
        if response is not None:
            try:
                response.close()
            except OSError as error:
                cleanup_error = error
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
            except OSError as error:
                cleanup_error = error
        if cleanup_error is not None:
            raise DownloadFailed("Could not clean up the PDF download.") from cleanup_error


def _resolve_pdf_url(paper: Paper) -> str:
    explicit_url = getattr(paper, "pdf_url", None)
    if isinstance(explicit_url, str) and explicit_url.strip():
        return explicit_url

    source_url = getattr(paper, "source_url", None)
    if not isinstance(source_url, str) or not source_url.strip():
        raise DownloadRejected("Paper metadata has no supported PDF source URL.")
    try:
        parsed = urllib.parse.urlsplit(source_url)
        port = parsed.port
    except ValueError as error:
        raise DownloadRejected("Paper metadata has a malformed source URL.") from error

    if (
        source_url != source_url.strip()
        or parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_DOWNLOAD_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.query
        or parsed.fragment
        or "?" in source_url
        or "#" in source_url
    ):
        raise DownloadRejected("Only HTTPS arXiv abstract URLs are supported.")

    if not parsed.path.startswith("/abs/"):
        raise DownloadRejected("Paper source URL is not a valid arXiv abstract URL.")
    identifier = parsed.path[len("/abs/"):]
    if not _is_arxiv_identifier(identifier):
        raise DownloadRejected("Paper source URL is not a valid arXiv abstract URL.")
    return f"https://arxiv.org/pdf/{identifier}"


def _is_arxiv_identifier(identifier: str) -> bool:
    if _NEW_ARXIV_ID_PATTERN.fullmatch(identifier):
        month = int(identifier[2:4])
        return 1 <= month <= 12
    old_match = _OLD_ARXIV_ID_PATTERN.fullmatch(identifier)
    return old_match is not None and old_match.group(1).lower() in _OLD_ARXIV_CATEGORIES


def _validate_download_url(url: str, resolver: Callable, deadline: float) -> None:
    if not isinstance(url, str) or not url or url != url.strip():
        raise DownloadRejected("PDF URL is empty or malformed.")
    if any(ord(character) <= 0x20 or ord(character) == 0x7F for character in url):
        raise DownloadRejected("PDF URL contains invalid whitespace.")
    if "\\" in url:
        raise DownloadRejected("PDF URL contains an invalid path separator.")
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise DownloadRejected("PDF URL is malformed.") from error

    if parsed.scheme != "https":
        raise DownloadRejected("PDF URL must use HTTPS.")
    if parsed.username is not None or parsed.password is not None:
        raise DownloadRejected("PDF URL must not contain credentials.")
    if port not in (None, 443):
        raise DownloadRejected("PDF URL must use the default HTTPS port.")
    if parsed.hostname not in ALLOWED_DOWNLOAD_HOSTS:
        raise DownloadRejected("PDF URL host is not allowlisted.")
    if parsed.query or parsed.fragment or "?" in url or "#" in url:
        raise DownloadRejected("PDF URL must not contain a query or fragment.")

    _remaining_time(deadline)
    try:
        records = list(resolver(parsed.hostname, port or 443))
    except OSError as error:
        raise DownloadRejected("DNS resolution failed for the PDF host.") from error
    except TypeError as error:
        raise DownloadRejected("DNS resolver returned invalid address data.") from error
    if not records:
        raise DownloadRejected("DNS resolution returned no addresses for the PDF host.")

    addresses = []
    try:
        for record in records:
            if isinstance(record, str):
                addresses.append(record)
            elif isinstance(record, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
                addresses.append(str(record))
            else:
                addresses.append(record[4][0])
    except (IndexError, KeyError, TypeError) as error:
        raise DownloadRejected("DNS resolution returned invalid address data.") from error
    if not addresses:
        raise DownloadRejected("DNS resolution returned no addresses for the PDF host.")
    try:
        if any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise DownloadRejected(
                "PDF host resolved to a non-global network address."
            )
    except (OverflowError, TypeError, ValueError) as error:
        raise DownloadRejected("DNS resolution returned an invalid IP address.") from error
    _remaining_time(deadline)


def _redirect_target(current_url: str, location: str | None, redirects: int):
    if redirects >= MAX_REDIRECTS:
        raise DownloadRejected("PDF download exceeded the three-redirect limit.")
    if not isinstance(location, str) or not location:
        raise DownloadRejected("PDF server returned a redirect without a Location.")
    try:
        target = urllib.parse.urljoin(current_url, location)
    except ValueError as error:
        raise DownloadRejected("PDF server returned an invalid redirect target.") from error
    return target, redirects + 1


def _safe_pdf_filename(paper_id: str) -> str:
    if not isinstance(paper_id, str):
        raise DownloadRejected("Paper metadata has an invalid identifier.")
    safe_id = _SAFE_FILENAME_PATTERN.sub("_", paper_id).strip("._")
    if not safe_id:
        safe_id = "paper"
    if safe_id.split(".", 1)[0].upper() in {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }:
        safe_id = f"_{safe_id}"
    return f"{safe_id}.pdf"


def _remaining_time(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise DownloadFailed("PDF download exceeded the 30-second deadline.")
    return remaining


def _header(headers, name: str):
    if headers is None:
        return None
    getter = getattr(headers, "get", None)
    if getter is None:
        return None
    value = getter(name)
    if value is not None:
        return value
    items = getattr(headers, "items", None)
    if items is not None:
        normalized_name = name.lower()
        return next(
            (value for key, value in items() if key.lower() == normalized_name),
            None,
        )
    return None


def _response_status(response) -> int:
    status = getattr(response, "status", None)
    if status is not None:
        return status
    return response.getcode()


def _is_redirect(status: int) -> bool:
    return status in (301, 302, 303, 307, 308)


def _chunk_page_text(text: str) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        limit = min(start + MAX_CHUNK_SIZE, len(text))
        if limit == len(text):
            boundary = limit
        else:
            boundaries = [
                index
                for index in range(start + 1, limit + 1)
                if index < len(text)
                and text[index - 1].isspace()
                and not text[index].isspace()
            ]
            sentence_boundaries = [
                index for index in boundaries if _ends_sentence(text, index)
            ]
            if sentence_boundaries:
                boundary = sentence_boundaries[-1]
            elif boundaries:
                boundary = boundaries[-1]
            else:
                next_boundary = next(
                    (
                        index + 1
                        for index in range(limit, len(text))
                        if text[index].isspace()
                        and (index + 1 == len(text) or not text[index + 1].isspace())
                    ),
                    len(text),
                )
                boundary = next_boundary

        chunk = text[start:boundary]
        if chunk.strip():
            chunks.append(chunk)
        start = boundary
    return chunks


def _ends_sentence(text: str, boundary: int) -> bool:
    punctuation_index = boundary - 1
    while punctuation_index >= 0 and text[punctuation_index].isspace():
        punctuation_index -= 1
    while punctuation_index >= 0 and text[punctuation_index] in "\"'”’)]}":
        punctuation_index -= 1
    if punctuation_index < 0 or text[punctuation_index] not in ".!?":
        return False
    if (
        text[punctuation_index] == "."
        and punctuation_index > 0
        and text[punctuation_index - 1].isdigit()
        and punctuation_index + 1 < len(text)
        and text[punctuation_index + 1].isdigit()
    ):
        return False
    return True


def _has_numeric_table_likelihood(text: str) -> bool:
    """Require three consecutive non-sentence rows with at least two numeric cells."""
    previous_count = None
    consecutive_rows = 0
    for line in text.splitlines():
        numbers = list(_NUMBER_PATTERN.finditer(line))
        number_count = len(numbers)
        separated_cells = number_count >= 2 and all(
            line[left.end():right.start()].isspace()
            for left, right in zip(numbers, numbers[1:])
        )
        if (
            separated_cells
            and not line.rstrip().endswith((".", "!", "?"))
        ):
            if number_count == previous_count:
                consecutive_rows += 1
            else:
                previous_count = number_count
                consecutive_rows = 1
            if consecutive_rows >= 3:
                return True
        else:
            previous_count = None
            consecutive_rows = 0
    return False
