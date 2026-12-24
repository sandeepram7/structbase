"""Draws a book page as a JPEG image, once, and keeps it on disk for the next request.

The books are scanned, so each page is a picture inside the PDF. Drawing a page takes about a
quarter of a second; drawing all 2,800 pages in advance would mean about 750 MB of images for
pages nobody may open."""

import threading
from pathlib import Path

import pypdfium2


class PageRenderer:
    def __init__(self, pdf_paths: dict[str, Path], cache_dir: Path, width_px: int, jpeg_quality: int):
        self.documents = {book: pypdfium2.PdfDocument(path) for book, path in pdf_paths.items()}
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.width_px = width_px
        self.jpeg_quality = jpeg_quality
        self.lock = threading.Lock()  # pdfium is not thread-safe

    def get_page_image(self, book: str, page: int) -> Path | None:
        """Path of the page image, or None if the book or page does not exist. Only known book
        names and real page numbers are accepted, so this cannot be used to read other files."""
        if book not in self.documents or not 1 <= page <= len(self.documents[book]):
            return None
        image = self.cache_dir / f"{book}-{page}.jpg"
        if not image.exists():
            with self.lock:
                if not image.exists():  # another request may have drawn it while this one waited
                    self._draw(book, page, image)
        return image

    def _draw(self, book: str, page: int, image: Path) -> None:
        pdf_page = self.documents[book][page - 1]
        bitmap = pdf_page.render(scale=self.width_px / pdf_page.get_width())
        # write then rename, so a half-written file is never served
        temporary = image.with_suffix(".tmp")
        bitmap.to_pil().convert("RGB").save(temporary, "JPEG", quality=self.jpeg_quality)
        temporary.replace(image)
