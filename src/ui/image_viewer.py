"""In-app image viewer for auto-opened / hovered / article images.

The image is downloaded and decoded in a QRunnable; only a QImage crosses back
to the GUI thread, so a large photo cannot freeze the window or the mouse.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QPoint, QSize, QStandardPaths, Qt, QThreadPool, Signal
from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QMovie, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from ..errors import ToolError
from ..logging_setup import get_logger
from ..net.image import MAX_IMAGE_BYTES, ImageData, _zip_name, fetch_image
from ..version import APP_NAME
from .background import BackgroundTask, TaskSignals

log = get_logger("image_viewer")
MAX_PIXELS = 40_000_000                    # refuse decompression bombs
MAX_SIDE = 16_384
MAX_CACHE_BYTES = 64 * 1024 * 1024
MAX_CACHE_ITEMS = 16
THUMB_THREADS = 2                          # article thumbnails download two at a time
_cache: OrderedDict[str, ImageData] = OrderedDict()
_cache_lock = threading.Lock()
_cache_bytes = 0
_thumb_pool: QThreadPool | None = None


def thumbnail_pool() -> QThreadPool:
    """Process-wide pool for article thumbnails (not owned by a widget, like QThreadPool.globalInstance())."""
    global _thumb_pool
    if _thumb_pool is None:
        _thumb_pool = QThreadPool()
        _thumb_pool.setMaxThreadCount(THUMB_THREADS)
    return _thumb_pool


def cache_get(url: str) -> ImageData | None:
    with _cache_lock:
        data = _cache.get(url)
        if data is not None:
            _cache.move_to_end(url)
        return data


def cache_put(url: str, data: ImageData) -> None:
    global _cache_bytes
    with _cache_lock:
        old = _cache.pop(url, None)
        if old is not None:
            _cache_bytes -= len(old.data)
        _cache[url] = data
        _cache_bytes += len(data.data)
        while _cache and (_cache_bytes > MAX_CACHE_BYTES or len(_cache) > MAX_CACHE_ITEMS):
            _url, dropped = _cache.popitem(last=False)
            _cache_bytes -= len(dropped.data)


def cache_clear() -> None:
    global _cache_bytes
    with _cache_lock:
        _cache.clear()
        _cache_bytes = 0


class _Signals(TaskSignals):
    done = Signal(object)                  # LoadedImage
    failed = Signal(str, str)              # message, detail


@dataclass(frozen=True)
class LoadedImage:
    """Decoded image plus its metadata; created off the GUI thread."""
    data: ImageData
    image: QImage | None
    error: str


class ImageFetchTask(BackgroundTask):
    """Download and decode one image off the GUI thread."""

    def __init__(self, url: str, strict_host: bool = True, referer: str | None = None, fit: QSize | None = None):
        super().__init__()
        self.url = url
        self.strict_host = strict_host
        self.referer = referer
        self.fit = fit                     # decode straight to this box (thumbnails) instead of full size
        self.signals = _Signals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def _emit(self, data: ImageData) -> None:
        if self._cancel.is_set():
            return
        image, error = load_image(data.data, self.fit)
        if not self._cancel.is_set():
            self.signals.done.emit(LoadedImage(data, image, error))

    def work(self) -> None:
        if self._cancel.is_set():
            return                                         # cancelled while still queued: never connect
        try:
            key = f"{self.url}\n{self.referer or ''}"
            cached = cache_get(key)
            if cached is not None:
                self._emit(cached)
                return
            data = fetch_image(self.url, max_bytes=MAX_IMAGE_BYTES, cancel=self._cancel,
                               strict_host=self.strict_host, referer=self.referer)
            cache_put(key, data)
            self._emit(data)
        except ToolError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(e.message, e.detail)
        except Exception as e:  # noqa: BLE001  (a viewer bug must never kill the app)
            log.exception("unexpected error while fetching an image")
            if not self._cancel.is_set():
                self.signals.failed.emit("讀取圖片時發生未預期的錯誤。", f"{type(e).__name__}: {e}")


def load_image(data: bytes, fit: QSize | None = None) -> tuple[QImage | None, str]:
    """Decode bytes with Qt's image plugins (safe off the GUI thread).

    With fit, the image is decoded/scaled down to fit inside that box here, so a thumbnail never
    hands a full-size photo to the GUI thread.
    """
    buf = QBuffer()
    buf.setData(QByteArray(data))
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    try:
        reader = QImageReader(buf)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and (size.width() > MAX_SIDE or size.height() > MAX_SIDE
                               or size.width() * size.height() > MAX_PIXELS):
            return None, "圖片尺寸過大，已停止顯示。"
        if fit is not None and size.isValid() and (size.width() > fit.width() or size.height() > fit.height()):
            reader.setScaledSize(size.scaled(fit, Qt.AspectRatioMode.KeepAspectRatio))   # JPEG decodes at the small size
        img = reader.read()
        if img.isNull():
            return None, f"無法顯示此圖片（{reader.errorString() or '不支援的格式'}）。"
        if img.width() > MAX_SIDE or img.height() > MAX_SIDE or img.width() * img.height() > MAX_PIXELS:
            return None, "圖片尺寸過大，已停止顯示。"
        if fit is not None and (img.width() > fit.width() or img.height() > fit.height()):
            img = img.scaled(fit, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return img, ""
    finally:
        buf.close()


def decode_image(data: bytes) -> tuple[QPixmap | None, str]:
    """GUI-thread convenience wrapper used by tests."""
    image, error = load_image(data)
    return (QPixmap.fromImage(image) if image is not None else None), error


class _Thumb(QLabel):
    """One clickable thumbnail in the inline article image strip."""

    clicked = Signal(str)

    def __init__(self, url: str, size: QSize | None = None, checkable: bool = False):
        super().__init__("載入中…")
        self.url = url
        self.setFixedSize(size or QSize(200, 140))
        self.check: QCheckBox | None = None
        if checkable:                                   # small box in the top-left corner: include in the ZIP
            self.check = QCheckBox(self)
            self.check.setChecked(True)
            self.check.setToolTip("勾選的圖片會包含在「打包下載」裡")
            self.check.setStyleSheet("QCheckBox{background:rgba(0,0,0,150);padding:2px;}")
            self.check.move(4, 4)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background:#202020;color:#dddddd;border:1px solid #444;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(url)
        self._pressed = False

    # same rule as terminal links: a left press released inside the thumbnail opens it; a drag-off does not
    def mousePressEvent(self, event):  # noqa: N802 (Qt API)
        self._pressed = event.button() == Qt.MouseButton.LeftButton
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 (Qt API)
        pressed, self._pressed = self._pressed, False
        if (pressed and event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit(self.url)
        super().mouseReleaseEvent(event)


class _ThumbnailJobs:
    """Shared background thumbnail pool with a generation guard for cancelled downloads."""

    def __init__(self):
        self.pool = thumbnail_pool()
        self.tasks: list[ImageFetchTask] = []
        self.generation = 0

    def cancel(self) -> None:
        self.generation += 1
        for task in self.tasks:                   # queued tasks see the flag and return without connecting
            task.cancel()
        self.tasks.clear()

    def start(self, url: str, fit: QSize, referer: str | None, done, failed) -> None:
        generation = self.generation
        task = ImageFetchTask(url, strict_host=False, referer=referer or None, fit=fit)
        task.signals.done.connect(lambda loaded, gen=generation, cb=done: cb(gen, loaded))
        task.signals.failed.connect(lambda _m, _d, gen=generation, cb=failed: cb(gen))
        self.tasks.append(task)
        self.pool.start(task)


class InlineImageStrip(QScrollArea):
    """Article images shown inside the article tab (thumbnails, not a browser window)."""

    clicked = Signal(str)

    checkedChanged = Signal()

    def __init__(self, parent=None, thumb_size: QSize | None = None, strip_height: int = 178,
                 checkable: bool = False):
        super().__init__(parent)
        self._checkable = checkable
        self._thumb_size = (QSize(thumb_size.width(), thumb_size.height())
                            if thumb_size is not None else QSize(200, 140))
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedHeight(strip_height)
        self._host = QWidget()
        self._lay = QHBoxLayout(self._host)
        self._lay.setContentsMargins(4, 4, 4, 4)
        self._lay.setSpacing(8)
        self._lay.addStretch(1)
        self.setWidget(self._host)
        self._jobs = _ThumbnailJobs()              # small shared pool: thumbnails must not starve article fetches / updates
        self._pool = self._jobs.pool
        self._thumbs: list[_Thumb] = []
        self._urls: list[str] = []
        self._referer = ""
        self.setVisible(False)

    @property
    def urls(self) -> list[str]:
        return list(self._urls)

    @property
    def referer(self) -> str:
        return self._referer

    def checked_urls(self) -> list[str]:
        """Ticked thumbnails in strip order (all images when the strip has no check boxes)."""
        if not self._checkable:
            return list(self._urls)
        return [t.url for t in self._thumbs if t.check is not None and t.check.isChecked()]

    def set_all_checked(self, on: bool) -> None:
        for t in self._thumbs:
            if t.check is not None:
                t.check.setChecked(on)

    def configure(self, thumb_size: QSize, strip_height: int) -> None:
        """Change the thumbnail box without reloading; call clear()/set_images() to re-fit existing images."""
        self._thumb_size = QSize(thumb_size.width(), thumb_size.height())
        self.setFixedHeight(strip_height)
        for thumb in self._thumbs:
            thumb.setFixedSize(self._thumb_size)

    def set_images(self, urls: list[str], referer: str = "", fetch: bool = True,
                   show: bool = True) -> None:
        """Replace the strip contents and start loading the thumbnails off the GUI thread.

        fetch=False keeps only the checkable thumbnail entries (used as the selection model
        while the thumbnails themselves are painted inline under the terminal links);
        show=False keeps the widget hidden.
        """
        self.clear()
        self._urls = [u for u in urls if u]
        self._referer = referer
        if not self._urls:
            return
        for url in self._urls:
            thumb = _Thumb(url, self._thumb_size, self._checkable)
            thumb.clicked.connect(self.clicked.emit)
            if thumb.check is not None:
                thumb.check.toggled.connect(lambda _on: self.checkedChanged.emit())
            self._lay.insertWidget(self._lay.count() - 1, thumb)
            self._thumbs.append(thumb)
            if fetch:
                self._jobs.start(url, thumb.size(), referer,
                                 lambda gen, loaded, t=thumb: self._show(gen, t, loaded),
                                 lambda gen, t=thumb: self._fail(gen, t))
        if show:
            self.setVisible(True)

    def clear(self) -> None:
        self._jobs.cancel()
        for thumb in self._thumbs:
            self._lay.removeWidget(thumb)
            thumb.deleteLater()
        self._thumbs.clear()
        self._urls.clear()
        self.setVisible(False)

    def _show(self, generation: int, thumb: _Thumb, loaded: LoadedImage) -> None:
        if generation != self._jobs.generation or thumb not in self._thumbs:
            return
        if loaded.image is None:
            thumb.setText(loaded.error or "無法顯示")
            return
        thumb.setPixmap(QPixmap.fromImage(loaded.image))  # already scaled to the thumbnail box off the GUI thread

    def _fail(self, generation: int, thumb: _Thumb) -> None:
        if generation == self._jobs.generation and thumb in self._thumbs:
            thumb.setText("無法載入")


def save_image_data(parent, data: ImageData) -> Path | None:
    """Ask where to save and write the original downloaded bytes (no re-encoding, no resizing)."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home())
    name = _zip_name(data.url, data.content_type, set())
    ext = Path(name).suffix
    target, _ = QFileDialog.getSaveFileName(parent, "另存圖片", str(Path(folder) / name),
                                            f"圖片 (*{ext});;所有檔案 (*.*)")
    if not target:
        return None
    path = Path(target)
    if not path.suffix:
        path = path.with_name(path.name + ext)
    try:
        path.write_bytes(data.data)
    except OSError as e:
        QMessageBox.warning(parent, "另存圖片", f"無法儲存圖片：\n{path}\n\n{e}")
        return None
    return path


MAX_ANIMATION_PIXELS = 400_000_000          # frames x width x height; larger animations stay a still image


def animation_format(data: bytes) -> bytes | None:
    """b"gif" / b"webp" when the bytes are an animation QMovie can play, else None (cheap header check)."""
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return b"gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and b"ANIM" in data[12:64]:
        return b"webp"
    return None


class InlineTerminalImages(QObject):
    """Loads thumbnails for image links painted inline inside the terminal grid."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._images: list[tuple[str, int, int, int]] = []   # (url, row, start_col, end_col)
        self._pixmaps: dict[str, QPixmap] = {}
        self._failed: set[str] = set()
        self._thumb_size = QSize(160, 120)
        self._jobs = _ThumbnailJobs()
        self._pool = self._jobs.pool

    @property
    def images(self) -> list[tuple[str, int, int, int]]:
        return list(self._images)

    @property
    def thumb_size(self) -> QSize:
        return QSize(self._thumb_size)

    def set_images(self, images: list[tuple[str, int, int, int]], thumb_size: QSize) -> None:
        """Replace the inline images and start loading their thumbnails off the GUI thread."""
        self._jobs.cancel()
        self._images = [(str(url), int(row), int(start), int(end))
                        for url, row, start, end in images if url]
        self._pixmaps.clear()
        self._failed.clear()
        self._thumb_size = QSize(thumb_size)
        for url, _row, _start, _end in self._images:
            self._jobs.start(url, self._thumb_size, None,
                             lambda gen, loaded: self._done(gen, loaded),
                             lambda gen, u=url: self._failed_load(gen, u))
        self.changed.emit()

    def clear(self) -> None:
        self._jobs.cancel()
        self._images.clear()
        self._pixmaps.clear()
        self._failed.clear()
        self.changed.emit()

    def pixmap(self, url: str) -> QPixmap | None:
        return self._pixmaps.get(url)

    def failed(self, url: str) -> bool:
        return url in self._failed

    def _done(self, generation: int, loaded: LoadedImage) -> None:
        if generation != self._jobs.generation:
            return
        url = loaded.data.url
        if loaded.image is None:
            self._failed.add(url)
        else:
            self._pixmaps[url] = QPixmap.fromImage(loaded.image)
        self.changed.emit()

    def _failed_load(self, generation: int, url: str) -> None:
        if generation == self._jobs.generation:
            self._failed.add(url)
            self.changed.emit()


class ImageViewer(QDialog):
    """Modeless, non-activating preview window owned by the main window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"圖片預覽 - {APP_NAME}")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)   # never steal terminal keystrokes
        self.setModal(False)
        self.resize(880, 660)
        self._pixmap: QPixmap | None = None
        self._task: ImageFetchTask | None = None
        self._urls: list[str] = []
        self._index = 0
        self._strict = True
        self._referer: str | None = None
        self._data: ImageData | None = None            # original bytes of the image on screen (for saving)
        self._movie: QMovie | None = None              # animated GIF / WebP being played
        self._movie_buf: QBuffer | None = None
        self._movie_bytes: QByteArray | None = None

        self.image_label = QLabel("載入中…")
        self.image_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.image_label.customContextMenuRequested.connect(self._image_menu)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(320, 240)
        self.image_label.setStyleSheet("background: #202020; color: #dddddd;")
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.prev_button = QPushButton("上一張")
        self.next_button = QPushButton("下一張")
        self.count_label = QLabel("")
        self.close_button = QPushButton("關閉")
        self.save_button = QPushButton("下載圖片")
        self.save_button.setToolTip("把目前這張圖片以原始檔案存到電腦（會先詢問儲存位置）。")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_current)
        self.prev_button.clicked.connect(self.show_previous)
        self.next_button.clicked.connect(self.show_next)
        self.close_button.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.prev_button)
        buttons.addWidget(self.next_button)
        buttons.addWidget(self.count_label)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.close_button)
        lay = QVBoxLayout(self)
        lay.addWidget(self.image_label, 1)
        lay.addWidget(self.info)
        lay.addLayout(buttons)
        self._update_nav()

    # ------------------------------------------------------------------ public
    def show_url(self, url: str) -> None:
        self.show_images([url])

    def show_images(self, urls: list[str], strict: bool = True, referer: str | None = None, start: int = 0) -> None:
        """Show one image or a gallery; duplicates are removed and urls[start] is loaded first."""
        wanted = urls[start] if 0 <= start < len(urls) else ""
        unique = list(dict.fromkeys(u for u in urls if u))
        if not unique:
            return
        index = unique.index(wanted) if wanted in unique else 0
        self._urls, self._index, self._strict, self._referer = unique, index, strict, referer
        self._update_nav()
        self.show()
        self.raise_()
        self._load_current()

    def current_url(self) -> str:
        return self._urls[self._index] if self._urls else ""

    def has_image(self) -> bool:
        return self._pixmap is not None

    def show_previous(self) -> None:
        if len(self._urls) > 1:
            self._index = (self._index - 1) % len(self._urls)
            self._load_current()

    def show_next(self) -> None:
        if len(self._urls) > 1:
            self._index = (self._index + 1) % len(self._urls)
            self._load_current()

    # ------------------------------------------------------------------ internals
    def _update_nav(self) -> None:
        many = len(self._urls) > 1
        self.prev_button.setEnabled(many)
        self.next_button.setEnabled(many)
        self.count_label.setText(f"{self._index + 1} / {len(self._urls)}" if many else "")

    def _load_current(self) -> None:
        self._cancel_task()
        url = self.current_url()
        self._pixmap = None
        self._data = None
        self._stop_movie()
        self.save_button.setEnabled(False)
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText("載入中…")
        self.info.setText(url)
        self._update_nav()
        task = ImageFetchTask(url, self._strict, self._referer)
        task.signals.done.connect(lambda data, t=task: self._on_done(t, data))
        task.signals.failed.connect(lambda msg, detail, t=task: self._on_failed(t, msg, detail))
        self._task = task
        QThreadPool.globalInstance().start(task)

    def _on_done(self, task: ImageFetchTask, loaded: LoadedImage) -> None:
        if self._task is not task:
            return                                         # a newer image replaced this download
        self._task = None
        data = loaded.data
        if loaded.image is None:
            self.image_label.setText(loaded.error)
            self.info.setText(f"{loaded.error}\n{data.url}")
            return
        pixmap = QPixmap.fromImage(loaded.image)
        self._stop_movie()                                 # never leave a previous animation running
        self._pixmap = pixmap
        self._data = data
        self.save_button.setEnabled(True)
        if not self._start_movie(data.data, pixmap.width(), pixmap.height()):
            self._update_pixmap()
        self.info.setText(f"{pixmap.width()} x {pixmap.height()} · {len(data.data) / 1024:.0f} KB · "
                          f"{data.content_type}\n{data.url}")

    def save_current(self) -> Path | None:
        if self._data is None:
            return None
        path = save_image_data(self, self._data)
        if path is not None:
            self.info.setText(f"已儲存到：{path}\n{self._data.url}")
        return path

    def _build_image_menu(self) -> QMenu:
        menu = QMenu(self)
        act_save = menu.addAction("另存圖片…")
        act_save.setEnabled(self._data is not None)
        act_save.triggered.connect(self.save_current)
        url = self.current_url()
        act_url = menu.addAction("複製圖片網址")
        act_url.setEnabled(bool(url))
        act_url.triggered.connect(lambda: QGuiApplication.clipboard().setText(url))
        return menu

    def _image_menu(self, pos: QPoint) -> None:
        self._build_image_menu().exec(self.image_label.mapToGlobal(pos))

    def _on_failed(self, task: ImageFetchTask, message: str, detail: str) -> None:
        if self._task is not task:
            return
        self._task = None
        self.image_label.setText(message)
        self.info.setText(f"{message}\n{self.current_url()}" + (f"\n{detail}" if detail else ""))

    # ------------------------------------------------------------------ geometry
    # ------------------------------------------------------------------ animation
    def _start_movie(self, raw: bytes, width: int, height: int) -> bool:
        """Play an animated GIF/WebP in the label; False keeps the still first frame."""
        fmt = animation_format(raw)
        if fmt is None:
            return False
        buf_bytes = QByteArray(raw)
        buf = QBuffer()
        buf.setData(buf_bytes)
        if not buf.open(QIODevice.OpenModeFlag.ReadOnly):
            return False
        movie = QMovie(buf, QByteArray(fmt), self)
        frames = movie.frameCount()
        if not movie.isValid() or frames == 1 or (frames > 1 and frames * width * height > MAX_ANIMATION_PIXELS):
            movie.deleteLater()
            buf.close()
            return False
        movie.setCacheMode(QMovie.CacheMode.CacheNone)   # decode frame by frame, never hold every frame
        self._movie, self._movie_buf, self._movie_bytes = movie, buf, buf_bytes
        self._fit_movie()
        self.image_label.setMovie(movie)
        movie.start()
        return True

    def _fit_movie(self) -> None:
        if self._movie is None or self._pixmap is None:
            return
        area = self.image_label.size()
        size = self._pixmap.size()
        if area.width() >= 2 and area.height() >= 2 and (size.width() > area.width() or size.height() > area.height()):
            size = size.scaled(area, Qt.AspectRatioMode.KeepAspectRatio)
        self._movie.setScaledSize(size)

    def toggle_movie(self) -> None:
        if self._movie is not None:
            self._movie.setPaused(self._movie.state() == QMovie.MovieState.Running)

    def is_animating(self) -> bool:
        return self._movie is not None and self._movie.state() == QMovie.MovieState.Running

    def _stop_movie(self) -> None:
        movie, buf = self._movie, self._movie_buf
        self._movie = self._movie_buf = self._movie_bytes = None
        if movie is not None:
            movie.stop()
            self.image_label.setMovie(None)
            movie.deleteLater()
        if buf is not None:
            buf.close()

    def mousePressEvent(self, e):
        if self._movie is not None and e.button() == Qt.MouseButton.LeftButton \
                and self.image_label.geometry().contains(e.position().toPoint()):
            self.toggle_movie()                         # click the animation to pause / resume
            e.accept()
            return
        super().mousePressEvent(e)

    def _update_pixmap(self) -> None:
        if self._movie is not None:
            self._fit_movie()
            return
        if self._pixmap is None:
            return
        area = self.image_label.size()
        if area.width() < 2 or area.height() < 2:
            return
        if self._pixmap.width() <= area.width() and self._pixmap.height() <= area.height():
            self.image_label.setPixmap(self._pixmap)
            return
        self.image_label.setPixmap(self._pixmap.scaled(
            area, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_pixmap()

    def _cancel_task(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            self._disconnect(task)

    @staticmethod
    def _disconnect(task) -> None:
        signals = getattr(task, "signals", None)
        if signals is not None:
            try:
                signals.done.disconnect()
                signals.failed.disconnect()
            except (RuntimeError, TypeError):
                pass

    def closeEvent(self, e):
        self._cancel_task()
        self._stop_movie()
        self._pixmap = None
        self.image_label.clear()
        super().closeEvent(e)


class ImageHoverPreview(QWidget):
    """Small frameless preview that follows the pointer over an image link."""

    MAX_WIDTH = 360
    MAX_HEIGHT = 280

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: #111111; color: #eeeeee; border: 1px solid #666666;")
        self.label = QLabel("載入中…", self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("border: none;")
        self.resize(self.MAX_WIDTH, 200)
        self._task: ImageFetchTask | None = None
        self._url = ""
        self._pixmap: QPixmap | None = None

    def show_url(self, url: str, pos: QPoint | None = None) -> None:
        if url == self._url and self.isVisible():
            if pos is not None:
                self._move_to(pos)
            return
        self._cancel_task()
        self._url = url
        self._pixmap = None
        self.label.setPixmap(QPixmap())
        self.label.setText("載入中…")
        self.resize(self.MAX_WIDTH, 120)
        if pos is not None:
            self._move_to(pos)
        self.show()
        self.raise_()
        task = ImageFetchTask(url, strict_host=True)
        task.signals.done.connect(lambda data, t=task: self._on_done(t, data))
        task.signals.failed.connect(lambda msg, detail, t=task: self._on_failed(t, msg, detail))
        self._task = task
        QThreadPool.globalInstance().start(task)

    def hide_preview(self) -> None:
        self._cancel_task()
        self._url = ""
        self._pixmap = None
        self.label.clear()
        self.hide()

    def _on_done(self, task: ImageFetchTask, loaded: LoadedImage) -> None:
        if self._task is not task:
            return
        self._task = None
        if loaded.image is None:
            self._show_error(loaded.error)
            return
        pixmap = QPixmap.fromImage(loaded.image)
        self._pixmap = pixmap
        scaled = pixmap.scaled(self.MAX_WIDTH - 8, self.MAX_HEIGHT - 8,
                               Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.label.setText("")
        self.label.setPixmap(scaled)
        self.resize(scaled.width() + 8, scaled.height() + 8)
        self._move_to(self.pos() - QPoint(16, 16))

    def _on_failed(self, task: ImageFetchTask, message: str, detail: str) -> None:
        if self._task is not task:
            return
        self._task = None
        self._show_error(message)

    def _show_error(self, message: str) -> None:
        self.label.setPixmap(QPixmap())
        self.label.setText(message)
        self.resize(260, 60)

    def _move_to(self, pos: QPoint) -> None:
        scr = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry() if scr is not None else None
        x, y = pos.x() + 16, pos.y() + 16
        if area is not None:
            x = min(max(x, area.left()), area.right() - self.width() + 1)
            y = min(max(y, area.top()), area.bottom() - self.height() + 1)
        self.move(x, y)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.label.setGeometry(self.rect().adjusted(4, 4, -4, -4))

    def _cancel_task(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            ImageViewer._disconnect(task)

    def closeEvent(self, e):
        self._cancel_task()
        super().closeEvent(e)
