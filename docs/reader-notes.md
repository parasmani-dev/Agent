# PDF Reader Notes

## Supported inputs

- Local PDF files with extractable text, no larger than 50 MiB and no more than 200 physical pages.
- Encrypted PDFs are accepted only when the empty user password opens them.
- Blank pages are skipped. Pages with images but no extractable text are treated as suspected scans and cause the whole read to fail; OCR is not supported.
- The reader can also download PDFs from validated arXiv metadata. See the download policy below.

## Error table

| Error class | Meaning and message |
| --- | --- |
| `PdfIngestError` | Base class for PDF ingestion and download errors; it has no standalone message. |
| `PdfEmptyError` | The file is zero bytes or yields no bytes, or a valid PDF produces no extractable passages. The no-text message recommends a text-based PDF or an OCR-processed version. |
| `PdfCorruptError` | The parser's documented read error indicates malformed or unreadable PDF data. Message: `Could not read PDF file <path>; it may be damaged or malformed.` |
| `PdfEncryptedError` | The PDF cannot be opened with an empty user password. The message says either that it could not be opened with an empty password or that a non-empty password is required. |
| `PdfScannedError` | One or more image-only pages have no extractable text. The message lists their physical page numbers and says OCR or manual review is required. No partial document is returned. |
| `PdfLimitError` | The file exceeds its configured byte limit or the 200-page limit. The message includes the observed size/page count and applicable limit. |
| `DownloadRejected` | Metadata, URL, network address, redirect, response size, or PDF signature violates download policy. The message identifies the rejected policy condition. |
| `DownloadFailed` | A validated download fails due to HTTP status, transport, timeout, or file operation. The message gives the available operational context without including credentials. |

## Page-number mapping

Passages and chunk metadata use the PDF's physical, 1-based page index. Printed page labels are not used to assign page numbers. Chunk indexes start at zero on each physical page. A printed page label may differ from the physical PDF page.

## Download policy and residual risk

`download_open_pdf(paper, dest_dir, ...)` accepts paper metadata, not a raw URL. A non-empty optional `paper.pdf_url` is preferred; otherwise, the reader derives a URL only from a valid HTTPS arXiv abstract URL at the exact host `arxiv.org`. HTTPS, credentials, port, exact hostname, and DNS results are checked. Every resolved address must be global. Redirects are followed manually, are limited to three, and are revalidated. Downloads are limited to 50 MiB, must begin with the `%PDF-` signature, and are written to a temporary file before an atomic replacement. Server-provided filenames are not used.

DNS time-of-check/time-of-use risk remains: DNS may change after validation and before urllib connects, because urllib resolves the hostname again for the connection. Connecting directly to the validated address while retaining the hostname for TLS validation would close that gap; IP-pinned transport is not implemented and remains out of scope.

## Extraction limitations

- Scanned/image-only pages fail closed according to D1; there is no OCR.
- Text extraction may not preserve reading order, table columns, or equation/layout structure. The reader's numeric table-like warning is a prompt to verify manually, not proof that a table was identified or parsed correctly.
- The manual sample below showed flattened table headers/cells and imperfect extraction of diagram/math symbols. One sample does not establish broader parsing reliability.

## Manual check record

- **Paper title:** Rank consistent ordinal regression for neural networks with application to age estimation
- **Source URL:** https://arxiv.org/abs/1901.07884
- **Retrieval date:** 2026-12-03, confirmed by the user. The local file timestamp is also on this date.
- **Licence:** The arXiv source page links to https://arxiv.org/licenses/nonexclusive-distrib/1.0/. That page states that the submitter grants arXiv.org a perpetual, non-exclusive licence to distribute the article. This evidence does not establish a Creative Commons or broader reuse licence; no additional licence is inferred.
- **Checked numeric result:** Table 2 reports `0.80` as the average number of inconsistencies for OR-CNN (Niu et al., 2016), all predictions, CACD, Seed 2.
- **Printed location:** Page label 7, Table 2.
- **Physical PDF page:** 7 (1-based).
- **Observed extraction notes:** `read_pdf` returned a `Document` with 35 passages and the exact string `0.80` in the passage for physical page 7. On physical page 6, Table 1's header and numeric cells were flattened together, leaving column associations difficult to read from the extracted text. Physical page 2's diagram labels were extracted as symbol strings, and mathematical symbols showed extraction artifacts. The detailed reader emitted `table_like_content` warnings for physical pages 6 and 7. These observations are limited to this PDF.
