from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app import openclaw_client


def _make_image_bytes(fmt: str = "PNG", size: tuple[int, int] = (32, 32), color=(40, 120, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


class OpenClawInputPayloadTests(unittest.TestCase):
    def test_text_only_returns_plain_string(self) -> None:
        self.assertEqual(openclaw_client.build_input_payload("你好", []), "你好")

    def test_mixed_image_and_pdf_uses_strict_openresponses_source_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "receipt.png"
            raw = _make_image_bytes("PNG")
            img_path.write_bytes(raw)

            prompt = (
                "请帮我核对这张图片和这份 PDF\n\n"
                "[本次上传附件在用户隔离仓中的本地路径：\n"
                f"- {img_path}\n"
                f"- {Path(td) / 'report.pdf'}]"
            )
            payload = openclaw_client.build_input_payload(prompt, [img_path])

            self.assertIsInstance(payload, list)
            self.assertEqual(len(payload), 1)
            msg = payload[0]
            self.assertEqual(set(msg.keys()), {"type", "role", "content"})
            self.assertEqual(msg["type"], "message")
            self.assertEqual(msg["role"], "user")
            self.assertEqual(len(msg["content"]), 2)

            text_part, img_part = msg["content"]
            self.assertEqual(text_part, {"type": "input_text", "text": prompt})
            self.assertEqual(set(img_part.keys()), {"type", "source"})
            self.assertEqual(img_part["type"], "input_image")
            self.assertNotIn("image_url", img_part)

            src = img_part["source"]
            self.assertEqual(set(src.keys()), {"type", "media_type", "data"})
            self.assertEqual(src["type"], "base64")
            self.assertEqual(src["media_type"], "image/png")
            self.assertFalse(src["data"].startswith("data:"))
            self.assertEqual(base64.b64decode(src["data"]), raw)

    def test_magic_bytes_override_mismatched_extension(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # Saved as .jpg on disk, but bytes are actually PNG
            fake_jpg = Path(td) / "screenshot.jpg"
            fake_jpg.write_bytes(_make_image_bytes("PNG"))

            payload = openclaw_client.build_input_payload("看图", [fake_jpg])
            img_part = payload[0]["content"][1]
            self.assertEqual(img_part["source"]["media_type"], "image/png")

    def test_corrupt_or_missing_images_fall_back_to_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "missing.png"
            corrupt = Path(td) / "bad.bmp"
            corrupt.write_bytes(b"not-a-valid-image")

            payload = openclaw_client.build_input_payload("纯兜底", [missing, corrupt])
            self.assertEqual(payload, "纯兜底")

    def test_oversized_image_is_compressed_to_jpeg(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            big_bmp = Path(td) / "photo.bmp"
            big_bmp.write_bytes(_make_image_bytes("BMP", size=(2400, 1600)))

            payload = openclaw_client.build_input_payload("大图", [big_bmp])
            img_part = payload[0]["content"][1]
            self.assertEqual(img_part["source"]["media_type"], "image/jpeg")
            decoded = base64.b64decode(img_part["source"]["data"])
            self.assertTrue(decoded.startswith(b"\xff\xd8\xff"))
            with Image.open(io.BytesIO(decoded)) as out_im:
                self.assertLessEqual(max(out_im.size), openclaw_client._MAX_NORMALIZED_IMAGE_EDGE)


if __name__ == "__main__":
    unittest.main()
