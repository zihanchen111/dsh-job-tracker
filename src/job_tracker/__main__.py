"""程序入口：命令行、单实例、托盘常驻、心跳。"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from typing import Optional
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from . import config
from .app import Controller
from .ui import icons, theme
from .ui.main_window import MainWindow
from .ui.onboarding import OnboardingDialog

SERVER_PREFIX = "JobTracker-single-instance-v1"


def server_name() -> str:
    seed = str(config.app_data_dir()) + ("|demo" if config.is_demo() else "")
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]
    return "%s-%s" % (SERVER_PREFIX, digest)


def setup_logging() -> None:
    from .security.log_redaction import RedactingFormatter

    config.ensure_runtime_dirs()
    formatter = RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(handler, RotatingFileHandler) for handler in root.handlers):
        file_handler = RotatingFileHandler(
            config.log_dir() / "app.log", maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    if not any(isinstance(handler, logging.StreamHandler) and not isinstance(handler, RotatingFileHandler)
               for handler in root.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        root.addHandler(stream)
    logging.getLogger(__name__).info("数据目录：%s", config.app_data_dir())
    if config.data_dir_note():
        logging.getLogger(__name__).warning(config.data_dir_note())


def _write_crash_log(detail: str) -> Optional[Path]:
    """崩溃日志写到数据目录或 exe 目录；绝不再依赖 tempfile。"""
    candidates = []
    try:
        candidates.append(config.app_data_dir() / "logs")
    except Exception:  # noqa: BLE001
        pass
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "logs")
    candidates.append(Path.cwd())
    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            target = base / "startup-crash.log"
            target.write_text(detail, encoding="utf-8")
            return target
        except OSError:
            continue
    return None


def report_fatal(exc: BaseException) -> None:
    """启动失败时给出人话提示，而不是把 traceback 甩给用户。"""
    import traceback

    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    detail += "\n\n环境：\nTEMP=%r\nTMP=%r\ncwd=%r\nexe=%r\n" % (
        os.environ.get("TEMP"),
        os.environ.get("TMP"),
        os.getcwd(),
        sys.executable,
    )
    log_path = _write_crash_log(detail)

    message = (
        "程序启动时遇到问题：\n\n%s\n\n%s"
        % (
            exc,
            ("详细信息已写入：\n%s" % log_path) if log_path else "",
        )
    )
    try:
        app = QApplication.instance() or QApplication(sys.argv[:1])
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.critical(None, "%s · 启动失败" % config.APP_NAME, message)
    except Exception:  # noqa: BLE001
        pass


def _install_dpi_attributes() -> None:
    try:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    except Exception:  # noqa: BLE001
        pass
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:  # noqa: BLE001
        pass


def _send_command(command: bytes) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(server_name())
    if not socket.waitForConnected(400):
        return False
    socket.write(command)
    socket.flush()
    socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


def _parse_args(argv):
    parser = argparse.ArgumentParser(prog="JobTracker", add_help=False)
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--quit", action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--onboarding", action="store_true")
    parser.add_argument("--import", dest="import_path", default="")
    args, _unknown = parser.parse_known_args(argv[1:])
    return args


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = _parse_args(argv)
    if args.data_dir:
        os.environ["IT_DATA_DIR"] = os.path.abspath(args.data_dir)
    if args.demo:
        os.environ["IT_DEMO"] = "1"
    if args.version:
        print("%s %s" % (config.APP_NAME, config.VERSION))
        return 0
    if args.quit:
        from PySide6.QtCore import QCoreApplication

        QCoreApplication.instance() or QCoreApplication([argv[0]])
        return 0 if _send_command(b"quit") else 1

    try:
        return _run(argv, args)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).exception("启动失败")
        report_fatal(exc)
        return 1


def _install_tooltip_theme() -> None:
    """系统深色模式下 tooltip 默认是黑底，这里强制成浅色。"""
    try:
        from PySide6.QtWidgets import QToolTip

        QToolTip.setPalette(theme.light_palette())
        QToolTip.setFont(theme.tooltip_font())
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).debug("设置 tooltip 主题失败", exc_info=True)


def _write_status(started_at: datetime, demo: bool) -> None:
    data = {
        "pid": os.getpid(),
        "version": config.VERSION,
        "startedAt": started_at.strftime("%Y-%m-%d %H:%M:%S"),
        "heartbeatAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "demo": demo,
        "dataDir": str(config.app_data_dir()),
    }
    try:
        config.status_path().write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        logging.getLogger(__name__).debug("写运行状态失败", exc_info=True)


def _clear_status() -> None:
    try:
        config.status_path().unlink()
    except OSError:
        pass


def _launch_demo(parent) -> None:
    """用独立 demo 数据库再启动一个示例实例。"""
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--demo"]
    else:
        command = [sys.executable, "-m", "job_tracker", "--demo"]
    try:
        subprocess.Popen(command, close_fds=True)
    except OSError:
        logging.getLogger(__name__).exception("启动示例模式失败")


def _maybe_onboarding(window, controller) -> None:
    settings = controller.settings
    if config.is_demo():
        return
    dialog = OnboardingDialog(window)
    dialog.exec()
    action = dialog.action
    if action == "demo":
        _launch_demo(window)
    elif action == "import":
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        path, _ = QFileDialog.getOpenFileName(
            window, "选择投递记录 Excel", str(Path.home()), "Excel 文件 (*.xlsx *.xlsm)"
        )
        if path:
            result = controller.import_excel(Path(path))
            if result.ok:
                QMessageBox.information(
                    window, "导入完成", "已导入 %d 条记录。" % result.rows_total
                )
            else:
                QMessageBox.warning(window, "导入失败", result.message)
    if action in {"blank", "demo", "import", "skip"}:
        settings.set("onboarded_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def _run(argv=None, args=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = args or _parse_args(argv)
    _install_dpi_attributes()
    config.ensure_runtime_dirs()
    config.migrate_legacy_data_dir()
    setup_logging()
    demo = config.is_demo()

    app = QApplication([argv[0]])
    app.setStyle("Fusion")
    app.setPalette(theme.light_palette())
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.APP_ORG)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(icons.app_icon())
    _install_tooltip_theme()

    if not QSystemTrayIcon.isSystemTrayAvailable():
        logging.getLogger(__name__).warning("系统托盘不可用，关闭窗口将最小化到任务栏")

    if _send_command(b"show"):
        return 0

    server = QLocalServer()
    QLocalServer.removeServer(server_name())
    server.listen(server_name())

    controller = Controller(app)
    if demo:
        from .demo import ensure_demo_data

        ensure_demo_data(controller.db)
        controller.reload_views()
    window = MainWindow(controller)
    controller.attach_window(window)
    controller.notice.connect(lambda message: window.tray.notify(config.APP_NAME, message))
    window.show()
    controller.start()
    window.apply_title(str(controller.settings.get("app_title") or config.APP_NAME), demo=demo)

    skip_onboarding = os.environ.get("IT_NO_ONBOARDING") == "1"
    if args.onboarding and not skip_onboarding:
        QTimer.singleShot(200, lambda: _maybe_onboarding(window, controller))
    elif not skip_onboarding and not str(controller.settings.get("onboarded_at") or "") and not demo:
        QTimer.singleShot(400, lambda: _maybe_onboarding(window, controller))

    if config.data_dir_note():
        QTimer.singleShot(800, lambda: window.tray.notify(config.APP_NAME, config.data_dir_note()))

    auto_quit_ms = os.environ.get("IT_AUTO_QUIT_MS", "").strip()
    if auto_quit_ms.isdigit():
        def _auto_quit() -> None:
            try:
                controller.shutdown()
            finally:
                app.exit(0)

        QTimer.singleShot(int(auto_quit_ms), _auto_quit)

    started_at = datetime.now()
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: _write_status(started_at, demo))
    heartbeat.start(10000)
    _write_status(started_at, demo)
    app.aboutToQuit.connect(_clear_status)

    def on_new_connection() -> None:
        connection = server.nextPendingConnection()
        if connection is None:
            return
        connection.readyRead.connect(lambda: _handle_command(connection))
        QTimer.singleShot(0, lambda: _handle_command(connection))

    def _handle_command(connection) -> None:
        if connection.bytesAvailable() == 0:
            connection.waitForReadyRead(250)
        command = bytes(connection.readAll()).strip()
        if command == b"quit":
            controller.shutdown()
            app.quit()
            return
        show_window()

    def show_window() -> None:
        window.show()
        window.raise_()
        window.activateWindow()

    server.newConnection.connect(on_new_connection)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
