"""Background QRunnables used by the main window.

Kept out of main_window.py so the window only wires UI events to plain-data signals;
none of these tasks touches widgets directly.
"""
from __future__ import annotations

import tempfile
import threading
from datetime import date
from pathlib import Path

from PySide6.QtCore import Signal

from .. import feeds, sites, update
from ..errors import ToolError
from ..logging_setup import get_logger
from ..net.image import download_images_zip
from ..net.image_meta import strip_metadata
from ..net.shortener import shorten_url
from ..net.upload import upload_images
from ..parsers.extract import parse
from ..parsers.fetch import fetch
from .background import BackgroundTask, TaskSignals

log = get_logger("ui.tasks")


class _Signals(TaskSignals):
    done = Signal(object, object)    # Fetched, ParseResult
    failed = Signal(str, str)        # message, detail


class FetchTask(BackgroundTask):
    """Network + parsing off the GUI thread. Only plain data crosses back through signals."""

    def __init__(self, url: str, ignore_robots: bool):
        super().__init__()
        self.url, self.ignore_robots = url, ignore_robots
        self.signals = _Signals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Ask a running fetch to stop at the next safe point (sleep / chunk boundary)."""
        self._cancel.set()

    def work(self) -> None:
        try:
            f = fetch(self.url, ignore_robots=self.ignore_robots, cancel=self._cancel)
            if self._cancel.is_set():                         # the window is closing: do not touch anything
                return
            res = parse(f.html, f.final_url, f.warnings)
            self.signals.done.emit(f, res)
        except ToolError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(e.message, e.detail)
        except Exception as e:  # noqa: BLE001  (a parser bug must never kill the app)
            log.exception("unexpected error while fetching/parsing")
            if not self._cancel.is_set():
                self.signals.failed.emit("擷取時發生未預期的錯誤。", f"{type(e).__name__}: {e}")


class _FeedSignals(TaskSignals):
    progress = Signal(object, str, object)   # feeds.Item, board, ParseResult
    done = Signal(object, object)            # source errors (messages), links that failed


class FeedTask(BackgroundTask):
    """Read every RSS source and fetch its new matching articles, one at a time (fetch() spaces the requests)."""

    def __init__(self, sources: list[dict], skip: set[str], limit: int):
        super().__init__()
        self.sources, self.skip, self.limit = sources, set(skip), limit
        self.signals = _FeedSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        errors: list[str] = []
        failed: list[str] = []
        for src in self.sources:
            try:
                self._one_source(src, failed)
            except ToolError as e:
                errors.append(f"{src['url']}：{e.message}")
            except Exception as e:  # noqa: BLE001  (one bad source must not stop the others)
                log.exception("unexpected error in news source")
                errors.append(f"{src['url']}：發生未預期的錯誤（{type(e).__name__}）。")
            if self._cancel.is_set():
                return
        self.signals.done.emit(errors, failed)

    def _one_source(self, src: dict, failed: list[str]) -> None:
        page = fetch(src["url"], cancel=self._cancel, feed=True)
        items = feeds.parse_feed(page.html, page.final_url)
        today = date.today()
        new = [i for i in items if i.link not in self.skip and feeds.recent(i, today) and feeds.matches(i, src["keywords"])]
        for item in new[:self.limit]:
            if item.link in self.skip:                       # listed twice in the same feed
                continue
            self.skip.add(item.link)
            try:
                f = fetch(item.link, cancel=self._cancel)
                res = parse(f.html, f.final_url, f.warnings)
            except Exception as e:  # noqa: BLE001  (a bad article must not stop the rest)
                log.info("feed article failed: %s | %s", item.link, e)
                failed.append(item.link)
                res = None
            if self._cancel.is_set():
                return
            if res is not None:
                self.signals.progress.emit(item, src["board"], res)


class _UpdateSignals(TaskSignals):
    done = Signal(object)             # update.Release
    failed = Signal(str)


class UpdateCheckTask(BackgroundTask):
    """GitHub API call off the GUI thread; never downloads in this task."""

    def __init__(self, token: str | None):
        super().__init__()
        self.token = token
        self.signals = _UpdateSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        try:
            release = update.fetch_latest_release(self.token)
            if not self._cancel.is_set():
                self.signals.done.emit(release)
        except update.UpdateError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(str(e))
        except Exception:  # noqa: BLE001
            log.exception("unexpected error while checking updates")
            if not self._cancel.is_set():
                self.signals.failed.emit("檢查更新時發生未預期的錯誤。")


class _DownloadSignals(TaskSignals):
    progress = Signal(int, int)
    done = Signal(object, object)     # update.DownloadResult, update.StagedUpdate | None
    failed = Signal(str)


class UpdateDownloadTask(BackgroundTask):
    """Download, verify (digest + signature) and unpack one update asset off the GUI thread.

    Unzipping a full portable build takes seconds, so staging happens here too; the UI never
    executes the result automatically.
    """

    def __init__(self, asset: update.Asset, token: str | None, signature: update.Asset | None = None,
                 version: str = ""):
        super().__init__()
        self.asset, self.token, self.signature, self.version = asset, token, signature, version
        self.signals = _DownloadSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        try:
            result = update.download_verified(
                self.asset, self.signature, self.version, token=self.token, cancel=self._cancel,
                progress=lambda done, total: self.signals.progress.emit(done, total))
            if self._cancel.is_set():
                return
            staged = update.stage_for(self.asset, result, self.version)
            if not self._cancel.is_set():
                self.signals.done.emit(result, staged)
        except update.UpdateError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(str(e))
        except Exception:  # noqa: BLE001
            log.exception("unexpected error while downloading an update")
            if not self._cancel.is_set():
                self.signals.failed.emit("下載更新檔時發生未預期的錯誤。")


class _SiteCheckSignals(TaskSignals):
    done = Signal(bool, str)


class SiteCheckTask(BackgroundTask):
    """Read-only TCP reachability check; no login bytes are sent."""

    def __init__(self, site: dict):
        super().__init__()
        self.site = site
        self.signals = _SiteCheckSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        try:
            result = sites.check_site_detailed(self.site)
            ok, msg = result.ok, result.message
        except Exception as e:  # noqa: BLE001  (the UI waits for exactly one answer)
            log.exception("unexpected error while checking a site")
            ok, msg = False, f"未測試：測試連線時發生未預期的錯誤（{type(e).__name__}）。"
        if not self._cancel.is_set():
            self.signals.done.emit(ok, msg)


class _ZipSignals(TaskSignals):
    progress = Signal(int, int)
    done = Signal(object)                  # image.ZipResult
    failed = Signal(str)


class ArticleImagesZipTask(BackgroundTask):
    """Download the article's original images into one ZIP off the GUI thread."""

    def __init__(self, urls: list[str], target: Path, referer: str):
        super().__init__()
        self.urls, self.target, self.referer = urls, target, referer
        self.signals = _ZipSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        try:
            result = download_images_zip(
                self.urls, self.target, referer=self.referer, cancel=self._cancel,
                progress=lambda done, total: self.signals.progress.emit(done, total))
            if not self._cancel.is_set():
                self.signals.done.emit(result)
        except ToolError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(e.message)
        except Exception as e:  # noqa: BLE001
            log.exception("unexpected error while zipping article images")
            if not self._cancel.is_set():
                self.signals.failed.emit(f"打包圖片時發生未預期的錯誤（{type(e).__name__}）。")


class _UploadSignals(TaskSignals):
    progress = Signal(int, int, str)
    done = Signal(object)                  # UploadBatch
    failed = Signal(str)


class ImageUploadTask(BackgroundTask):
    """Upload selected local images to an anonymous public host, one at a time."""

    def __init__(self, paths: list[str], host_key: str, strip_exif: bool = False):
        super().__init__()
        self.paths, self.host_key, self.strip_exif = paths, host_key, strip_exif
        self.signals = _UploadSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        temp = None
        try:
            paths, errors = self.paths, []
            if self.strip_exif:
                temp = tempfile.TemporaryDirectory(prefix="pttpost-upload-")
                paths = []
                for i, path in enumerate(self.paths):
                    try:
                        dest = Path(temp.name) / str(i) / Path(path).name
                        paths.append(str(strip_metadata(path, dest)))
                    except Exception:  # noqa: BLE001
                        log.exception("could not strip image metadata: %s", path)
                        errors.append((Path(path).name, "無法移除 EXIF／中繼資料，已跳過上傳。"))
            batch = upload_images(
                paths, self.host_key, cancel=self._cancel,
                progress=lambda i, n, name: self.signals.progress.emit(i, n, name))
            batch.errors[:0] = errors
            if not self._cancel.is_set():
                self.signals.done.emit(batch)
        except ToolError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(e.message)
        except Exception as e:  # noqa: BLE001
            log.exception("unexpected error while uploading images")
            if not self._cancel.is_set():
                self.signals.failed.emit(f"上傳圖片時發生未預期的錯誤（{type(e).__name__}）。")
        finally:
            if temp is not None:
                temp.cleanup()


class _ShortenSignals(TaskSignals):
    done = Signal(str)
    failed = Signal(str)


class ShortenTask(BackgroundTask):
    """Shorten one URL off the UI thread; the caller updates fields only on success."""

    def __init__(self, service_key: str, url: str):
        super().__init__()
        self.service_key, self.url = service_key, url
        self.signals = _ShortenSignals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def work(self) -> None:
        try:
            short = shorten_url(self.service_key, self.url, cancel=self._cancel)
            if not self._cancel.is_set():
                self.signals.done.emit(short)
        except ToolError as e:
            if not self._cancel.is_set():
                self.signals.failed.emit(e.message)
        except Exception as e:  # noqa: BLE001
            log.exception("unexpected error while shortening a URL")
            if not self._cancel.is_set():
                self.signals.failed.emit(f"縮網址時發生未預期的錯誤（{type(e).__name__}）。")
