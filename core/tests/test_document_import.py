import io
import unittest
import zipfile
import zlib

from citizen.document_import import document_summary_hu, extract_docx_text
from citizen.pdf_import import extract_pdf_text


def make_pdf(text):
    stream = zlib.compress(f"BT ({text}) Tj ET".encode("latin-1"))
    return (b"%PDF-1.4\n1 0 obj<</Length " + str(len(stream)).encode() +
            b">>stream\n" + stream + b"\nendstream endobj\n%%EOF")


def make_docx(text):
    xml = ('<?xml version="1.0"?><w:document xmlns:w='
           '"http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
           "</w:body></w:document>")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()


class TestDocumentImport(unittest.TestCase):
    def test_pdf_amounts_and_mentions(self):
        extracted = extract_pdf_text(make_pdf(
            "Sarkany Wellness tamogatas 19.000.000 Ft es 60.563.774 Ft"))
        summary = document_summary_hu("teszt.pdf", extracted)
        self.assertEqual(summary["amounts_found"], 2)
        self.assertIn("60 563 774 Ft", summary["summary_hu"])

    def test_docx_text(self):
        extracted = extract_docx_text(make_docx(
            "Művelődési Központ költségvetése 12 500 000 Ft"))
        summary = document_summary_hu("teszt.docx", extracted)
        self.assertEqual(summary["amounts_found"], 1)
        self.assertIn("Művelődési Központ", summary["mentions"])


if __name__ == "__main__":
    unittest.main()
