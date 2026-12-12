import unittest
import zlib

from citizen.pdf_import import extract_pdf_text


def make_pdf(text: str) -> bytes:
    stream = zlib.compress(f"BT ({text}) Tj ET".encode("latin-1"))
    return (b"%PDF-1.4\n1 0 obj<</Length " + str(len(stream)).encode() +
            b"/Filter/FlateDecode>>stream\n" + stream + b"\nendstream endobj")


class TestPdf(unittest.TestCase):
    def test_text_extracted_with_hash(self):
        result = extract_pdf_text(make_pdf("Szamla 2026-11 energia"))
        self.assertIn("Szamla 2026-11", result["text"])
        self.assertIsNone(result["issue_hu"])
        self.assertEqual(len(result["sha256"]), 64)

    def test_scanned_pdf_quarantined_not_invented(self):
        result = extract_pdf_text(b"%PDF-1.4\n%%EOF")
        self.assertEqual(result["text"], "")
        self.assertIn("OCR", result["issue_hu"])

    def test_not_pdf_rejected(self):
        self.assertIn("nem PDF", extract_pdf_text(b"hello")["issue_hu"])


if __name__ == "__main__":
    unittest.main()
