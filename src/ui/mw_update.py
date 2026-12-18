"""Update check, signed download, staged apply and the related status UI.

Mixed into MainWindow; methods use the window's widgets and state through self.
"""
from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import update
from ..logging_setup import get_logger
from ..version import __version__
from .tasks import UpdateCheckTask, UpdateDownloadTask

log = get_logger("ui")


class UpdateMixin:
    def _set_update_busy(self, on: bool) -> None:
        self._update_busy = bool(on)
        for widget in (getattr(self, "btn_update_check", None), getattr(self, "act_check_update", None),
                       getattr(self, "btn_update_force", None), getattr(self, "act_force_update", None)):
            if widget is not None:
                widget.setEnabled(not on)

    def check_updates(self, auto: bool = False, force: bool = False) -> None:
        if self._update_busy:
            if not auto:
                self._notice("已有更新檢查或下載進行中。")
            return
        self._update_auto, self._update_force, self._update_phase = auto, force, "check"
        self._set_update_busy(True)
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText("正在向 GitHub 檢查更新…")
        if not auto:
            self._notice("正在向 GitHub 檢查更新…")
        self._update_token = update.github_token()
        self._start_task("_update_check_task", UpdateCheckTask(self._update_token),
                         done=self._on_update_release, failed=self._on_update_error)

    def _on_update_release(self, release: update.Release) -> None:
        self._set_update_busy(False)
        auto, force = self._update_auto, self._update_force
        self._update_auto = self._update_force = False
        self._update_phase = ""
        newer = update.is_newer(release.version, __version__)
        forced_same = (force and update.parse_version(release.version) == update.parse_version(__version__))
        if not newer and not forced_same:
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"已是最新版本（{__version__}）。")
            self._notice(f"已是最新版本（{__version__}）。")
            if not auto:
                QMessageBox.information(self, "檢查更新", f"目前版本 {__version__}，已是最新版本。")
            return
        if auto and not force and getattr(self, "_failed_update_version", "") == release.version:
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"上次更新至 {release.version} 失敗，已暫停自動更新。")
            self._notice(f"上次更新至 {release.version} 失敗，已暫停自動更新；請手動檢查更新重試。")
            return
        installed = update.is_installed()
        asset = update.choose_asset(release.assets, installed)
        if asset is None:
            need = "setup.exe" if installed else "portable ZIP（或 7z）"
            msg = (f"發現新版本 {release.version}，但 Release 沒有適合"
                   f"{'安裝版' if installed else '攜帶版'}的更新檔（需要 {need}）。\n\n"
                   f"請到 Release 頁面手動下載：\n{release.html_url or '(沒有頁面網址)'}")
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"發現 {release.version}，但找不到適合的更新檔。")
            self._notice("找到新版本，但 Release 缺少適合此版本的更新檔。")
            if not auto:
                QMessageBox.information(self, "缺少更新檔", msg)
            return
        signature = update.signature_asset(release.assets, asset)
        if signature is None or update.asset_version(asset.name) != release.version:
            msg = (f"發現新版本 {release.version}，但更新檔 {asset.name} 沒有附上發布者簽章（.sig）"
                   "或版本不符，程式不會自動下載。\n\n"
                   f"請到 Release 頁面確認後手動下載：\n{release.html_url or '(沒有頁面網址)'}")
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"發現 {release.version}，但更新檔沒有簽章。")
            self._notice("找到新版本，但更新檔沒有發布者簽章，已停止自動更新。")
            if not auto:
                QMessageBox.information(self, "更新檔沒有簽章", msg)
            return
        self._update_signature = signature
        notes = release.notes.strip()
        if len(notes) > 1200:
            notes = notes[:1200] + "…"
        size = f"{asset.size / 1024 / 1024:.1f} MB" if asset.size else "大小未知"
        delta = update.is_delta_asset(asset)
        auto_apply = delta or (not installed and asset.name.lower().endswith("-portable.zip")
                               and update.can_apply_delta())
        if installed:
            target = "安裝版 setup.exe"
        elif delta:
            target = "增量更新檔（只含變更檔案）"
        else:
            target = "攜帶版完整壓縮檔"
        if auto_apply:
            how = ("下載並驗證後會自動關閉程式、備份舊檔、覆蓋程式檔案並重新啟動；"
                   "config／logs／data 不會被覆蓋。Windows 無法覆蓋正在執行的程式，所以會自動重新啟動。")
        else:
            how = "下載後不會自動安裝或執行；完成後請關閉本程式，再依指示更新。"
        msg = (f"目前版本 {__version__}，最新版本 {release.version}。\n\n"
               f"更新檔（{target}）：{asset.name}（{size}）\n\n{notes}\n\n{how}\n\n要下載嗎？")
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText(f"發現新版本 {release.version}，等待下載確認。")
        self._notice(f"發現新版本 {release.version}。")
        self._update_version = release.version
        if QMessageBox.question(self, "發現更新", msg,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"已取消下載 {release.version}。")
            return
        self._start_update_download(asset)

    def _start_update_download(self, asset: update.Asset) -> None:
        self._update_asset = asset
        self._update_phase = "download"
        self._set_update_busy(True)
        if hasattr(self, "update_progress"):
            self.update_progress.setRange(0, 0)
            self.update_progress.setValue(0)
            self.update_progress.setVisible(True)
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText(f"下載更新檔中… {asset.name}")
        self._notice(f"下載更新檔中… {asset.name}")
        self._start_task("_update_download_task",
                         UpdateDownloadTask(asset, self._update_token, self._update_signature, self._update_version),
                         progress=self._on_update_progress, done=self._on_update_downloaded, failed=self._on_update_error)

    def _on_update_progress(self, done: int, total: int) -> None:
        if hasattr(self, "update_progress"):
            if total:
                self.update_progress.setRange(0, total)
                self.update_progress.setValue(min(done, total))
            else:
                self.update_progress.setRange(0, 0)
        if not hasattr(self, "lbl_update_status"):
            return
        mb = done / 1024 / 1024
        text = f"{mb:.1f} / {total / 1024 / 1024:.1f} MB" if total else f"{mb:.1f} MB"
        self.lbl_update_status.setText(f"下載更新檔中… {text}")

    def _on_update_downloaded(self, result: update.DownloadResult,
                              staged: update.StagedUpdate | None = None) -> None:
        """Download, signature check and unpacking already happened in UpdateDownloadTask."""
        self._set_update_busy(False)
        self._update_phase = ""
        if hasattr(self, "update_progress"):
            self.update_progress.setVisible(False)
        verified = ("已核對 GitHub 提供的 SHA-256 與發布者簽章"
                    if result.verified else "GitHub 未提供 digest，未完成雜湊核對（僅完成下載）")
        asset = self._update_asset
        if staged is not None:
            kind = "增量" if update.is_delta_asset(asset) else "完整"
            if hasattr(self, "lbl_update_status"):
                self.lbl_update_status.setText(f"{kind}更新已下載並驗證（{len(staged.files)} 個檔案）。")
            if self._input_busy():
                self._pending_update = staged
                self._notice(f"{kind}更新已驗證；自動輸入或貼上結束後會詢問是否套用（不會中斷目前的輸入）。")
                return
            self._notice(f"{kind}更新已驗證，正在關閉程式、覆蓋舊版並自動重新啟動…")
            self._apply_staged_update(staged)
            return
        if asset is not None and asset.name.lower().endswith("-setup.exe"):
            how = "請關閉本程式，執行下載的 setup.exe。安裝程式會保留 config／logs／data。"
        else:
            how = ("請關閉本程式，將壓縮檔解壓縮覆蓋目前資料夾（保留 config／logs／data），"
                   "或解壓到新的資料夾。")
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText(f"更新檔已下載：{result.path.name}（{verified}）")
        self._notice(f"更新檔已下載：{result.path}")
        QMessageBox.information(self, "更新檔已下載",
                                f"更新檔已下載：\n{result.path}\n\n{verified}。\n\n{how}\n\n"
                                "程式不會自動執行下載檔。")

    def _input_busy(self) -> bool:
        """Typing or pasting into PTT: quitting now would leave the article half typed."""
        panes = getattr(self, "_connection_panes", [])
        if not panes:
            return bool(self.typer.running or getattr(self.term, "pasting", False))
        return any(p.typer.running or getattr(p.term, "pasting", False) for p in panes)

    def _apply_staged_update(self, staged: update.StagedUpdate) -> None:
        if not self._confirm_unsaved("套用更新並重新啟動"):
            self._notice("已取消套用更新；暫存檔保留在 updates 資料夾。")
            return
        try:
            update.apply_staged_update(staged)
        except update.UpdateError as e:
            QMessageBox.warning(self, "套用更新失敗", str(e))
            return
        self._dirty = False
        self._quitting = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()                                # exit even if a tray/hidden window remains

    def _maybe_apply_pending_update(self) -> None:
        staged = self._pending_update
        if staged is None or self._input_busy():
            return
        self._pending_update = None
        if QMessageBox.question(self, "套用更新", f"{staged.version} 更新已下載並驗證，現在關閉程式套用並重新啟動嗎？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            self._notice("已延後套用更新；下次檢查更新時會重新下載。")
            return
        self._apply_staged_update(staged)

    def _maybe_auto_check_updates(self) -> None:
        """Skip the startup auto-check right after a rolled-back update to prevent restart loops."""
        if getattr(self, "_failed_update_version", ""):
            return
        if hasattr(self, "chk_auto_update") and self.chk_auto_update.isChecked():
            self.check_updates(auto=True)

    def _report_failed_update(self) -> None:
        msg = update.take_apply_error()
        if msg:
            self._failed_update_version = update.parse_failed_update_version(msg) or "unknown"
            log.warning("previous update failed: %s", msg)
            hint = ("\n\n建議：請確認系統匣或工作管理員中沒有其他正在執行的 PTTAutoPost，"
                    "完全關閉後再手動按「檢查更新」，或改用「手動下載」覆蓋更新。")
            QMessageBox.warning(self, "上次更新失敗",
                                "上次的更新沒有完成，已還原為原本的版本。\n\n" + msg[-800:] + hint)
            return
        removed = update.prune_old_updates()                  # keep only the current version's backup
        if removed:
            self._notice(f"已刪除 {len(removed)} 個舊版更新檔，只保留目前版本的備份。")

    def _on_update_error(self, msg: str) -> None:
        phase, auto = self._update_phase, self._update_auto
        self._update_phase = ""
        self._update_auto = self._update_force = False
        self._set_update_busy(False)
        if hasattr(self, "update_progress"):
            self.update_progress.setVisible(False)
        if hasattr(self, "lbl_update_status"):
            self.lbl_update_status.setText("更新檢查或下載失敗。")
        self._notice(msg)
        if phase != "check" or not auto:
            QMessageBox.warning(self, "更新失敗", msg)

    def open_update_folder(self) -> None:
        if getattr(self, "_disguise", False):
            return
        try:
            folder = update.updates_dir()
        except update.UpdateError as e:
            QMessageBox.warning(self, "更新資料夾", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        self._notice(f"已開啟更新資料夾：{folder}")

    def open_manual_download(self) -> None:
        if getattr(self, "_disguise", False):
            return
        QDesktopServices.openUrl(QUrl(update.RELEASES_PAGE))
        self._notice(f"已在瀏覽器開啟 GitHub Releases：{update.RELEASES_PAGE}")
