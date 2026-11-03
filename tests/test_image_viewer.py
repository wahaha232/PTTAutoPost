from PySide6.QtCore import QBuffer, QIODevice, QPoint, QSize, Qt, QThreadPool
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from conftest import wait_until
from src.errors import FetchError
from src.net.image import ImageData
from src.ui import image_viewer
from src.ui.image_viewer import ImageHoverPreview, ImageViewer, cache_clear, decode_image


def _png(width=32, height=24) -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#3366cc"))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def test_decode_png_and_junk(qapp):
    pixmap, error = decode_image(_png())
    assert pixmap is not None and error == ""
    assert (pixmap.width(), pixmap.height()) == (32, 24)
    pixmap, error = decode_image(b"not an image")
    assert pixmap is None and "無法顯示" in error


def test_viewer_displays_the_image_inside_the_dialog(qapp, monkeypatch):
    cache_clear()
    monkeypatch.setattr(image_viewer, "fetch_image",
                        lambda url, **kw: ImageData(url, "image/png", _png()))
    viewer = ImageViewer()
    viewer.show_url("https://i.imgur.com/a.jpg")
    assert wait_until(viewer.has_image)
    assert "32 x 24" in viewer.info.text() and "image/png" in viewer.info.text()
    assert viewer.image_label.pixmap() is not None
    viewer.close()
    cache_clear()


def test_gallery_navigation_and_article_mode(qapp, monkeypatch):
    cache_clear()
    calls = []

    def fake(url, **kw):
        calls.append((url, kw.get("strict_host")))
        return ImageData(url, "image/png", _png())

    monkeypatch.setattr(image_viewer, "fetch_image", fake)
    viewer = ImageViewer()
    viewer.show_images(["https://cdn.example.com/1.png", "https://cdn.example.com/2.png"], strict=False)
    assert wait_until(viewer.has_image)
    assert viewer.count_label.text() == "1 / 2" and viewer.next_button.isEnabled()
    assert calls == [("https://cdn.example.com/1.png", False)]
    viewer.show_next()
    assert wait_until(lambda: viewer.current_url().endswith("2.png") and viewer.has_image())
    assert viewer.count_label.text() == "2 / 2"
    viewer.show_previous()
    assert wait_until(lambda: viewer.current_url().endswith("1.png") and viewer.has_image())
    assert calls[-1] == ("https://cdn.example.com/2.png", False)      # 1.png is served from the in-memory cache
    assert len(calls) == 2
    viewer.close()
    cache_clear()


def test_hover_preview_shows_and_hides(qapp, monkeypatch):
    cache_clear()
    monkeypatch.setattr(image_viewer, "fetch_image",
                        lambda url, **kw: ImageData(url, "image/png", _png()))
    preview = ImageHoverPreview()
    preview.show_url("https://i.imgur.com/a.jpg", QPoint(120, 120))
    assert wait_until(lambda: preview._pixmap is not None)
    assert preview.isVisible() and preview.width() <= preview.MAX_WIDTH + 8
    preview.hide_preview()
    assert not preview.isVisible() and preview._url == ""
    cache_clear()


def test_viewer_reports_a_fetch_error(qapp, monkeypatch):
    cache_clear()

    def boom(url, **kw):
        raise FetchError("圖片連線逾時（15 秒）。", "timeout")

    monkeypatch.setattr(image_viewer, "fetch_image", boom)
    viewer = ImageViewer()
    viewer.show_url("https://i.imgur.com/a.jpg")
    assert wait_until(lambda: "圖片連線逾時" in viewer.image_label.text())
    viewer.close()
    cache_clear()


def test_closing_the_viewer_cancels_the_download(qapp, monkeypatch):
    tasks = []

    class SlowTask:
        def __init__(self, url):
            tasks.append(self)
            self.cancelled = False

        def cancel(self):
            self.cancelled = True

    viewer = ImageViewer()
    viewer._task = SlowTask("https://i.imgur.com/a.jpg")
    viewer.close()
    assert tasks[0].cancelled and viewer._task is None



def test_inline_strip_loads_thumbnails_without_opening_a_window(qapp, monkeypatch):
    from PySide6.QtCore import Signal

    from src.ui.background import BackgroundTask, TaskSignals

    class FakeSignals(TaskSignals):
        done = Signal(object)
        failed = Signal(str, str)

    class FakeTask(BackgroundTask):
        def __init__(self, url, strict_host=True, referer=None, fit=None):
            super().__init__()
            self.url = url
            self.signals = FakeSignals()
            fits.append(fit)

        def cancel(self):
            pass

        def work(self):
            image = QImage(32, 24, QImage.Format.Format_RGB32)
            image.fill(QColor("#3366cc"))
            self.signals.done.emit(image_viewer.LoadedImage(
                ImageData(self.url, "image/png", b""), image, ""))

    fits = []
    monkeypatch.setattr(image_viewer, "ImageFetchTask", FakeTask)
    strip = image_viewer.InlineImageStrip()
    strip.set_images(["https://example.com/a.png"], "https://example.com/article")
    assert strip.urls == ["https://example.com/a.png"] and strip.referer == "https://example.com/article"
    assert fits and fits[0] == strip._thumbs[0].size()        # decoded at thumbnail size off the GUI thread
    assert strip._pool is not QThreadPool.globalInstance() and strip._pool.maxThreadCount() == image_viewer.THUMB_THREADS
    assert wait_until(lambda: strip._thumbs and strip._thumbs[0].pixmap() is not None)
    assert not strip.isHidden()
    strip.clear()
    assert strip.urls == [] and strip.isHidden()
    strip.close()


def test_load_image_fit_scales_down_inside_the_box(qapp):
    image, error = image_viewer.load_image(_png(800, 400), QSize(200, 140))
    assert error == "" and (image.width(), image.height()) == (200, 100)
    image, _ = image_viewer.load_image(_png(32, 24), QSize(200, 140))
    assert (image.width(), image.height()) == (32, 24)                 # small images are never enlarged


def test_thumbnail_opens_only_on_left_release_inside(qapp):
    thumb = image_viewer._Thumb("https://example.com/a.png")
    thumb.show()
    clicked = []
    thumb.clicked.connect(clicked.append)
    QTest.mousePress(thumb, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert clicked == []                                              # pressing alone opens nothing
    QTest.mouseRelease(thumb, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert clicked == ["https://example.com/a.png"]
    QTest.mousePress(thumb, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    QTest.mouseRelease(thumb, Qt.MouseButton.LeftButton, pos=QPoint(500, 500))   # dragged off: no open
    QTest.mouseClick(thumb, Qt.MouseButton.RightButton, pos=QPoint(10, 10))
    assert clicked == ["https://example.com/a.png"]
    thumb.close()


def test_viewer_gallery_starts_at_the_requested_image(qapp, monkeypatch):
    monkeypatch.setattr(ImageViewer, "_load_current", lambda self: None)
    viewer = ImageViewer()
    viewer.show_images(["https://e.com/a.png", "https://e.com/b.png", "https://e.com/c.png"], strict=False, start=1)
    assert viewer.current_url() == "https://e.com/b.png" and viewer.count_label.text() == "2 / 3"
    viewer.show_next()
    assert viewer.current_url() == "https://e.com/c.png"
    viewer.close()
