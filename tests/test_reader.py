import socket
from dataclasses import FrozenInstanceError
from io import BytesIO
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest
from pypdf import PdfWriter

from research_agent.discovery import search_papers
from research_agent.models import Document, Passage
from research_agent.reader import (
    DownloadFailed,
    DownloadRejected,
    MAX_FILE_SIZE,
    PdfCorruptError,
    PdfEmptyError,
    PdfEncryptedError,
    PdfIngestError,
    PdfLimitError,
    PdfScannedError,
    PassageChunkMetadata,
    ReaderResult,
    download_open_pdf,
    read_demo,
    read_pdf,
    read_pdf_with_report,
)


def _stream_object(dictionary: bytes, data: bytes) -> bytes:
    return (
        b"<< "
        + dictionary
        + b" /Length "
        + str(len(data)).encode()
        + b" >>\nstream\n"
        + data
        + b"\nendstream"
    )


def _make_pdf(pages: list[dict[str, str | bool]]) -> bytes:
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
    }
    next_object = 3
    font_ref = None
    if any(page.get("text") for page in pages):
        font_ref = next_object
        objects[font_ref] = (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        )
        next_object += 1

    page_refs = []
    for spec in pages:
        page_ref = next_object
        next_object += 1
        page_refs.append(page_ref)
        resources = []

        if spec.get("text"):
            content_ref = next_object
            next_object += 1
            text = str(spec["text"]).encode("ascii")
            content = b"BT /F1 12 Tf 72 720 Td (" + text + b") Tj ET"
            objects[content_ref] = _stream_object(b"", content)
            resources.append(
                b"/Font << /F1 " + str(font_ref).encode() + b" 0 R >>"
            )
            contents_ref = content_ref
        elif spec.get("image"):
            image_ref = next_object
            next_object += 1
            objects[image_ref] = _stream_object(
                b"/Type /XObject /Subtype /Image /Width 1 /Height 1 "
                b"/ColorSpace /DeviceRGB /BitsPerComponent 8",
                b"\xff\x00\x00",
            )
            content_ref = next_object
            next_object += 1
            objects[content_ref] = _stream_object(
                b"", b"q 1 0 0 1 0 0 cm /Im0 Do Q"
            )
            resources.append(
                b"/XObject << /Im0 " + str(image_ref).encode() + b" 0 R >>"
            )
            contents_ref = content_ref
        else:
            contents_ref = None

        resource_dict = b"<< " + b" ".join(resources) + b" >>"
        page_object = (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources "
            + resource_dict
        )
        if contents_ref is not None:
            page_object += b" /Contents " + str(contents_ref).encode() + b" 0 R"
        objects[page_ref] = page_object + b" >>"

    kids = b" ".join(str(ref).encode() + b" 0 R" for ref in page_refs)
    objects[2] = (
        b"<< /Type /Pages /Kids ["
        + kids
        + b"] /Count "
        + str(len(page_refs)).encode()
        + b" >>"
    )

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number in range(1, len(objects) + 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode())
        pdf.extend(objects[number])
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def _write_pdf(tmp_path, contents: bytes):
    path = tmp_path / "paper.pdf"
    path.write_bytes(contents)
    return path


def _encrypted_pdf(user_password: str) -> bytes:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(_make_pdf([{"text": "encrypted evidence"}])))
    writer = PdfWriter()
    writer.append(reader)
    writer.encrypt(user_password=user_password, owner_password="owner")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _real_paper(source_url="https://arxiv.org/abs/2401.12345", paper_id="paper-1"):
    return SimpleNamespace(
        id=paper_id,
        title="A paper",
        authors=("Author",),
        year=2024,
        source_url=source_url,
        abstract="",
        is_demo=False,
    )


def _response(body=b"", status=200, headers=None):
    class Response:
        def __init__(self):
            self.status = status
            self.headers = headers or {}
            self.body = body
            self.read_calls = 0
            self.closed = False

        def getcode(self):
            return self.status

        def read(self, size=-1):
            self.read_calls += 1
            if size < 0:
                size = len(self.body)
            data, self.body = self.body[:size], self.body[size:]
            return data

        def close(self):
            self.closed = True

    return Response()


class _GeneratedResponse:
    def __init__(self, total_size):
        self.status = 200
        self.headers = {}
        self.remaining = total_size
        self.first_read = True
        self.closed = False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        if self.remaining <= 0:
            return b""
        count = min(size, self.remaining)
        if self.first_read:
            data = b"%PDF-" + b"x" * (count - 5)
            self.first_read = False
        else:
            data = b"x" * count
        self.remaining -= count
        return data

    def close(self):
        self.closed = True


def _global_resolver(calls=None, addresses=("93.184.216.34",)):
    def resolver(host, port):
        if calls is not None:
            calls.append((host, port))
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, port))
            for address in addresses
        ]

    return resolver


def _fake_opener(responses, calls=None):
    pending = list(responses)

    def opener(request, timeout):
        if calls is not None:
            calls.append((request.full_url, timeout))
        response = pending.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response

    return opener


def _redirect(location):
    return _response(status=302, headers={"Location": location})


def _download(paper, dest_dir, responses, resolver=None, calls=None):
    return download_open_pdf(
        paper,
        dest_dir,
        opener=_fake_opener(responses, calls),
        resolver=resolver or _global_resolver(),
    )


def test_short_pdf_preserves_legacy_document_api_and_reports_one_chunk(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{"text": "first page evidence"}]))

    document = read_pdf(path, paper)
    result = read_pdf_with_report(path, paper)

    assert isinstance(document, Document)
    assert document.paper == paper
    assert document.source_kind == "full_text"
    assert document.passages == (Passage(paper.id, 1, "first page evidence"),)
    assert result.document == document
    assert result.chunk_metadata == (PassageChunkMetadata(0, 1, 0),)


def test_multichunk_pages_keep_physical_numbers_and_restart_indexes(tmp_path):
    paper = search_papers("topic")[0]
    first_page = ("first page " * 150).rstrip()
    third_page = ("third page " * 150).rstrip()
    path = _write_pdf(
        tmp_path,
        _make_pdf([
            {"text": first_page},
            {},
            {"text": third_page},
        ]),
    )

    document = read_pdf(path, paper)
    result = read_pdf_with_report(path, paper)

    assert document == result.document
    assert {passage.page for passage in document.passages} == {1, 3}
    for page, source_text in ((1, first_page), (3, third_page)):
        page_passages = [
            passage for passage in document.passages if passage.page == page
        ]
        page_metadata = [
            metadata
            for metadata in result.chunk_metadata
            if metadata.page == page
        ]
        assert len(page_passages) > 1
        assert "".join(passage.text for passage in page_passages) == source_text
        assert [metadata.chunk_index for metadata in page_metadata] == list(
            range(len(page_passages))
        )
        assert all(
            document.passages[metadata.passage_index].page == metadata.page
            for metadata in page_metadata
        )


def test_rejects_zero_byte_pdf(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, b"")

    with pytest.raises(PdfEmptyError, match="empty"):
        read_pdf(path, paper)


def test_rejects_valid_pdf_with_only_blank_pages(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{}, {}]))

    with pytest.raises(PdfEmptyError, match="(?i)no extractable text") as error:
        read_pdf(path, paper)

    assert "text-based PDF" in str(error.value)
    assert "OCR-processed version" in str(error.value)


def test_rejects_zero_page_pdf(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([]))

    with pytest.raises(PdfEmptyError, match="(?i)no extractable text") as error:
        read_pdf(path, paper)

    assert "text-based PDF" in str(error.value)
    assert "OCR-processed version" in str(error.value)


def test_maps_corrupt_pdf_to_ingest_error(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, b"not a PDF")

    with pytest.raises(PdfCorruptError, match="(?i)could not read"):
        read_pdf(path, paper)


def test_decrypts_pdf_with_empty_user_password(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _encrypted_pdf(""))

    document = read_pdf(path, paper)

    assert document.source_kind == "full_text"
    assert document.passages == (
        Passage(paper.id, 1, "encrypted evidence"),
    )


def test_rejects_pdf_with_non_empty_user_password(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _encrypted_pdf("secret"))

    with pytest.raises(PdfEncryptedError, match="password"):
        read_pdf(path, paper)


def test_rejects_pdf_above_overridden_file_size_limit(tmp_path):
    paper = search_papers("topic")[0]
    pdf_bytes = _make_pdf([{"text": "some evidence"}])
    path = _write_pdf(tmp_path, pdf_bytes)

    with pytest.raises(PdfLimitError, match="byte"):
        read_pdf(path, paper, max_file_size=len(pdf_bytes) - 1)


def test_rejects_pdf_above_default_50_mib_limit(tmp_path):
    paper = search_papers("topic")[0]
    path = tmp_path / "oversized.pdf"
    with path.open("wb") as pdf_file:
        pdf_file.seek(50 * 1024 * 1024)
        pdf_file.write(b"x")

    with pytest.raises(PdfLimitError, match="52428800 bytes"):
        read_pdf(path, paper)


def test_rejects_more_than_200_pages_before_text_extraction(tmp_path, monkeypatch):
    from pypdf._page import PageObject

    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{}] * 201))

    def fail_if_extracted(*args, **kwargs):
        pytest.fail("Page text extraction should not run over the page limit")

    monkeypatch.setattr(PageObject, "extract_text", fail_if_extracted)
    with pytest.raises(PdfLimitError, match="200 pages"):
        read_pdf(path, paper)


def test_skips_blank_pages(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{}, {"text": "visible evidence"}, {}]))

    document = read_pdf(path, paper)

    assert document.passages == (Passage(paper.id, 2, "visible evidence"),)


def test_rejects_image_only_scanned_pages(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{"image": True}]))

    with pytest.raises(PdfScannedError) as error:
        read_pdf(path, paper)

    assert error.value.pages == [1]


def test_fails_closed_and_lists_all_scanned_pages(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(
        tmp_path,
        _make_pdf([
            {"text": "readable evidence"},
            {"image": True},
            {},
            {"image": True},
        ]),
    )

    with pytest.raises(PdfScannedError, match="2, 4") as error:
        read_pdf(path, paper)

    assert error.value.pages == [2, 4]


def test_demo_reader_remains_synthetic():
    paper = search_papers("topic")[0]

    assert read_demo(paper).source_kind == "synthetic_full_text"


def test_reader_exception_hierarchy_includes_later_download_errors():
    assert issubclass(PdfEmptyError, PdfIngestError)
    assert issubclass(PdfCorruptError, PdfIngestError)
    assert issubclass(PdfEncryptedError, PdfIngestError)
    assert issubclass(PdfScannedError, PdfIngestError)
    assert issubclass(PdfLimitError, PdfIngestError)
    assert issubclass(DownloadRejected, PdfIngestError)
    assert issubclass(DownloadFailed, PdfIngestError)


def test_detailed_reader_chunks_pages_and_preserves_source_text(tmp_path):
    paper = search_papers("topic")[0]
    text = ("word " * 1000).rstrip()
    path = _write_pdf(tmp_path, _make_pdf([{"text": text}]))

    result = read_pdf_with_report(path, paper)

    assert len(text) == 4999
    assert len(result.document.passages) > 1
    assert [len(passage.text) for passage in result.document.passages] == [
        1200,
        1200,
        1200,
        1200,
        199,
    ]
    assert "".join(passage.text for passage in result.document.passages) == text
    assert all(passage.text.strip() for passage in result.document.passages)
    assert all(len(passage.text) <= 1200 for passage in result.document.passages)
    assert all(passage.text.endswith(" ") for passage in result.document.passages[:-1])
    assert [metadata.passage_index for metadata in result.chunk_metadata] == list(
        range(len(result.document.passages))
    )
    assert [metadata.chunk_index for metadata in result.chunk_metadata] == list(
        range(len(result.document.passages))
    )
    assert all(metadata.page == 1 for metadata in result.chunk_metadata)
    assert all(
        result.document.passages[metadata.passage_index].page == metadata.page
        for metadata in result.chunk_metadata
    )
    assert result.chunk_metadata == tuple(
        PassageChunkMetadata(index, 1, index) for index in range(5)
    )


def test_chunks_prefer_sentence_boundaries(tmp_path):
    paper = search_papers("topic")[0]
    first_sentence = "A" * 700 + "."
    second_sentence = "B" * 700 + "."
    path = _write_pdf(
        tmp_path,
        _make_pdf([{"text": first_sentence + " " + second_sentence}]),
    )

    result = read_pdf_with_report(path, paper)

    assert result.document.passages[0].text == first_sentence + " "
    assert result.document.passages[1].text == second_sentence


def test_chunk_boundaries_never_split_numeric_tokens(tmp_path):
    paper = search_papers("topic")[0]
    text = "x" * 1190 + " 12,500 0.82 final"
    path = _write_pdf(tmp_path, _make_pdf([{"text": text}]))

    result = read_pdf_with_report(path, paper)

    assert "".join(passage.text for passage in result.document.passages) == text
    tokens = [
        token
        for passage in result.document.passages
        for token in passage.text.split()
    ]
    assert "12,500" in tokens
    assert "0.82" in tokens


def test_repeated_chunks_on_one_page_have_distinct_passage_indexes(tmp_path):
    paper = search_papers("topic")[0]
    text = "same " * 720
    path = _write_pdf(tmp_path, _make_pdf([{"text": text}]))

    result = read_pdf_with_report(path, paper)

    assert result.document.passages[0] == result.document.passages[1]
    assert [
        (item.passage_index, item.page, item.chunk_index)
        for item in result.chunk_metadata[:2]
    ] == [(0, 1, 0), (1, 1, 1)]


def test_reports_likely_numeric_table_for_manual_verification(tmp_path):
    paper = search_papers("topic")[0]
    table_text = (
        "Model A 0.91 0.88\n"
        "Model B 0.92 0.89\n"
        "Model C 0.90 0.87"
    )
    path = _write_pdf(tmp_path, _make_pdf([{}, {"text": table_text}]))

    result = read_pdf_with_report(path, paper)

    assert len(result.warnings) == 1
    warning = result.warnings[0]
    assert warning.code == "table_like_content"
    assert warning.page == 2
    assert "possible" in warning.message.lower()
    assert "pdf page 2" in warning.message.lower()
    assert "verify manually" in warning.message.lower()
    assert "detected" not in warning.message.lower()


@pytest.mark.parametrize(
    "prose",
    [
        "The result was 0.82 on 12,500 samples.",
        (
            "In 2021 accuracy reached 0.82.\n"
            "In 2022 accuracy reached 0.84.\n"
            "In 2023 accuracy reached 0.86."
        ),
    ],
)
def test_numeric_prose_does_not_trigger_table_warning(tmp_path, prose):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{"text": prose}]))

    result = read_pdf_with_report(path, paper)

    assert result.warnings == ()


def test_reader_report_records_are_immutable(tmp_path):
    paper = search_papers("topic")[0]
    path = _write_pdf(tmp_path, _make_pdf([{"text": "immutable report"}]))

    result = read_pdf_with_report(path, paper)

    assert isinstance(result, ReaderResult)
    with pytest.raises(FrozenInstanceError):
        result.chunk_metadata[0].page = 2


@pytest.mark.parametrize(
    "source_url",
    [
        "",
        "   ",
        "https://example.org/abs/2401.12345",
        "https://arxiv.org/pdf/2401.12345",
        "https://arxiv.org/abs/not-an-id",
        "https://arxiv.org/abs/2400.12345",
        "https://arxiv.org/abs/not-a-category/9901001",
        "https://arxiv.org/abs/2401.12345?download=1",
        "https://arxiv.org/abs/2401.12345#fragment",
    ],
)
def test_rejects_unsupported_source_url_before_network(tmp_path, source_url):
    paper = _real_paper(source_url=source_url)
    resolver_calls = []
    opener_calls = []

    with pytest.raises(DownloadRejected):
        download_open_pdf(
            paper,
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=_global_resolver(resolver_calls),
        )

    assert resolver_calls == []
    assert opener_calls == []


def test_demo_download_is_rejected_before_network(tmp_path):
    paper = _real_paper()
    paper.is_demo = True
    resolver_calls = []
    opener_calls = []

    with pytest.raises(DownloadRejected, match="(?i)demo"):
        download_open_pdf(
            paper,
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=_global_resolver(resolver_calls),
        )

    assert resolver_calls == []
    assert opener_calls == []


@pytest.mark.parametrize(
    ("source_url", "expected_pdf_url"),
    [
        (
            "https://arxiv.org/abs/2401.12345v2",
            "https://arxiv.org/pdf/2401.12345v2",
        ),
        (
            "https://arxiv.org/abs/hep-th/9901001",
            "https://arxiv.org/pdf/hep-th/9901001",
        ),
    ],
)
def test_derives_pdf_url_from_supported_arxiv_abstract_url(
    tmp_path, source_url, expected_pdf_url
):
    paper = _real_paper(source_url=source_url)
    opener_calls = []
    pdf_bytes = _make_pdf([{"text": "open paper"}])

    result = download_open_pdf(
        paper,
        tmp_path,
        opener=_fake_opener([_response(pdf_bytes)], opener_calls),
        resolver=_global_resolver(),
    )

    assert opener_calls[0][0] == expected_pdf_url
    assert result.read_bytes() == pdf_bytes


def test_prefers_optional_paper_pdf_url(tmp_path):
    paper = _real_paper(source_url="https://example.org/unsupported")
    paper.pdf_url = "https://arxiv.org/pdf/2402.54321"
    opener_calls = []

    result = download_open_pdf(
        paper,
        tmp_path,
        opener=_fake_opener([_response(_make_pdf([{"text": "pdf"}]))], opener_calls),
        resolver=_global_resolver(),
    )

    assert opener_calls[0][0] == paper.pdf_url
    assert result.is_file()


@pytest.mark.parametrize(
    "pdf_url",
    [
        "http://arxiv.org/pdf/2401.12345",
        "https://user:password@arxiv.org/pdf/2401.12345",
        "https://arxiv.org:8443/pdf/2401.12345",
        "https://notarxiv.org/pdf/2401.12345",
        "https://arxiv.org.evil.example/pdf/2401.12345",
    ],
)
def test_rejects_unsafe_explicit_pdf_url_before_request(tmp_path, pdf_url):
    paper = _real_paper()
    paper.pdf_url = pdf_url
    resolver_calls = []
    opener_calls = []

    with pytest.raises(DownloadRejected):
        download_open_pdf(
            paper,
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=_global_resolver(resolver_calls),
        )

    assert resolver_calls == []
    assert opener_calls == []


def test_rejects_non_global_dns_results(tmp_path):
    paper = _real_paper()
    for address in ("127.0.0.1", "10.0.0.1", "169.254.169.254"):
        resolver_calls = []
        opener_calls = []
        with pytest.raises(DownloadRejected, match="global"):
            download_open_pdf(
                paper,
                tmp_path,
                opener=_fake_opener([], opener_calls),
                resolver=_global_resolver(resolver_calls, (address,)),
            )
        assert resolver_calls == [("arxiv.org", 443)]
        assert opener_calls == []


def test_rejects_dns_result_if_any_address_is_non_global(tmp_path):
    opener_calls = []
    resolver_calls = []

    with pytest.raises(DownloadRejected, match="global"):
        download_open_pdf(
            _real_paper(),
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=_global_resolver(
                resolver_calls,
                ("93.184.216.34", "10.0.0.1"),
            ),
        )

    assert resolver_calls == [("arxiv.org", 443)]
    assert opener_calls == []


@pytest.mark.parametrize("resolver_result", [[], "raise"])
def test_rejects_failed_or_empty_dns_resolution(
    tmp_path, resolver_result
):
    paper = _real_paper()
    opener_calls = []

    def resolver(host, port):
        if resolver_result == "raise":
            raise OSError("test DNS failure")
        return []

    with pytest.raises(DownloadRejected, match="DNS"):
        download_open_pdf(
            paper,
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=resolver,
        )

    assert opener_calls == []


@pytest.mark.parametrize(
    "location",
    [
        "http://arxiv.org/pdf/2401.12345",
        "https://arxiv.org.evil.example/pdf/2401.12345",
        "https://arxiv.org:8443/pdf/2401.12345",
    ],
)
def test_revalidates_redirect_target_before_following(tmp_path, location):
    opener_calls = []
    resolver_calls = []

    with pytest.raises(DownloadRejected):
        download_open_pdf(
            _real_paper(),
            tmp_path,
            opener=_fake_opener([_redirect(location)], opener_calls),
            resolver=_global_resolver(resolver_calls),
        )

    assert len(opener_calls) == 1
    assert resolver_calls == [("arxiv.org", 443)]


def test_follows_valid_relative_redirect_and_revalidates_dns(tmp_path):
    opener_calls = []
    resolver_calls = []
    pdf_bytes = _make_pdf([{"text": "redirected"}])

    result = download_open_pdf(
        _real_paper(),
        tmp_path,
        opener=_fake_opener(
            [_redirect("/pdf/2401.12345v1"), _response(pdf_bytes)],
            opener_calls,
        ),
        resolver=_global_resolver(resolver_calls),
    )

    assert [call[0] for call in opener_calls] == [
        "https://arxiv.org/pdf/2401.12345",
        "https://arxiv.org/pdf/2401.12345v1",
    ]
    assert resolver_calls == [("arxiv.org", 443), ("arxiv.org", 443)]
    assert result.read_bytes() == pdf_bytes


def test_rejects_redirect_when_dns_changes_to_non_global(tmp_path):
    opener_calls = []
    resolver_calls = []

    def resolver(host, port):
        resolver_calls.append((host, port))
        address = "93.184.216.34" if len(resolver_calls) == 1 else "127.0.0.1"
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, port))
        ]

    with pytest.raises(DownloadRejected, match="global"):
        download_open_pdf(
            _real_paper(),
            tmp_path,
            opener=_fake_opener([_redirect("/pdf/another"), _response(b"")], opener_calls),
            resolver=resolver,
        )

    assert len(opener_calls) == 1
    assert resolver_calls == [("arxiv.org", 443), ("arxiv.org", 443)]


def test_rejects_more_than_three_redirects(tmp_path):
    opener_calls = []
    responses = [_redirect("/pdf/redirected") for _ in range(4)]

    with pytest.raises(DownloadRejected, match="redirect"):
        download_open_pdf(
            _real_paper(),
            tmp_path,
            opener=_fake_opener(responses, opener_calls),
            resolver=_global_resolver(),
        )

    assert len(opener_calls) == 4
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "error",
    [
        socket.timeout("request timed out"),
        URLError("connection failed"),
        HTTPError("https://arxiv.org/pdf/2401.12345", 404, "Not Found", {}, None),
        HTTPError("https://arxiv.org/pdf/2401.12345", 500, "Server Error", {}, None),
    ],
)
def test_maps_transport_timeout_and_http_failures_to_download_failed(tmp_path, error):
    with pytest.raises(DownloadFailed):
        _download(_real_paper(), tmp_path, [error])
    assert not list(tmp_path.iterdir())


def test_rejects_oversized_content_length_before_reading_body(tmp_path):
    response = _response(
        b"%PDF-ignored",
        headers={"Content-Length": str(MAX_FILE_SIZE + 1)},
    )

    with pytest.raises(DownloadRejected, match="size"):
        _download(_real_paper(), tmp_path, [response])

    assert response.read_calls == 0
    assert response.closed
    assert not list(tmp_path.iterdir())


def test_aborts_stream_over_50_mib_and_removes_temporary_file(tmp_path):
    response = _GeneratedResponse(MAX_FILE_SIZE + 1)

    with pytest.raises(DownloadRejected, match="size"):
        _download(_real_paper(), tmp_path, [response])

    assert response.closed
    assert not list(tmp_path.iterdir())


def test_read_timeout_removes_temporary_file(tmp_path):
    response = _response(b"%PDF-")

    def fail_read(size):
        raise socket.timeout("read timed out")

    response.read = fail_read
    with pytest.raises(DownloadFailed, match="response ended"):
        _download(_real_paper(), tmp_path, [response])

    assert response.closed
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("body", [b"<html>not a PDF</html>", b'{"error":"no PDF"}'])
def test_rejects_non_pdf_signature_and_removes_temporary_file(tmp_path, body):
    response = _response(body, headers={"Content-Type": "application/pdf"})

    with pytest.raises(DownloadRejected, match="signature"):
        _download(_real_paper(), tmp_path, [response])

    assert response.closed
    assert not list(tmp_path.iterdir())


def test_download_saves_pdf_atomically_under_safe_paper_filename(tmp_path):
    paper = _real_paper(paper_id="../paper:123")
    pdf_bytes = _make_pdf([{"text": "downloaded"}])
    response = _response(
        pdf_bytes,
        headers={"Content-Disposition": 'attachment; filename="server-name.pdf"'},
    )
    opener_calls = []

    result = download_open_pdf(
        paper,
        tmp_path,
        opener=_fake_opener([response], opener_calls),
        resolver=_global_resolver(),
    )

    assert result.parent == tmp_path
    assert result.name == "paper_123.pdf"
    assert result.read_bytes() == pdf_bytes
    assert response.closed
    assert list(tmp_path.iterdir()) == [result]
    assert opener_calls[0][1] == 10


def test_atomic_replace_failure_removes_temporary_file(monkeypatch, tmp_path):
    import research_agent.reader as reader_module

    response = _response(_make_pdf([{"text": "replacement failure"}]))

    def fail_replace(source, destination):
        raise OSError("test replace failure")

    monkeypatch.setattr(reader_module.os, "replace", fail_replace)
    with pytest.raises(DownloadFailed, match="save"):
        _download(_real_paper(), tmp_path, [response])

    assert response.closed
    assert not list(tmp_path.iterdir())


def test_enforces_overall_deadline(monkeypatch, tmp_path):
    import research_agent.reader as reader_module

    times = iter((0, 31))
    monkeypatch.setattr(reader_module.time, "monotonic", lambda: next(times))
    resolver_calls = []
    opener_calls = []

    with pytest.raises(DownloadFailed, match="30-second"):
        download_open_pdf(
            _real_paper(),
            tmp_path,
            opener=_fake_opener([], opener_calls),
            resolver=_global_resolver(resolver_calls),
        )

    assert resolver_calls == []
    assert opener_calls == []


def test_encrypted_pdf_without_optional_crypto_has_actionable_error(tmp_path, monkeypatch):
    import pypdf
    from pypdf.errors import DependencyError
    class EncryptedReader:
        is_encrypted = True
        def decrypt(self, password):
            raise DependencyError("optional encryption backend unavailable")
    monkeypatch.setattr(pypdf, "PdfReader", lambda stream: EncryptedReader())
    path = _write_pdf(tmp_path, b"%PDF-test fixture")
    with pytest.raises(PdfEncryptedError, match="unlocked text-based PDF"):
        read_pdf(path, _real_paper())
