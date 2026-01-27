"""Embedded Terminal panel — QProcess-based terminal emulator."""

import fcntl
import os
import pty
import signal
import termios

from PyQt6.QtCore import (
    QSocketNotifier,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QFont,
    QKeyEvent,
    QPainter,
    QTextCursor,
)
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)


class TerminalWidget(QPlainTextEdit):
    """A minimal terminal emulator using a PTY master/slave pair.

    Provides a dark monospace text area connected to a real shell process
    via pseudo-terminal for proper line editing and signal handling.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("terminalWidget")
        self.setReadOnly(False)
        self.setUndoRedoEnabled(False)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setMaximumBlockCount(5000)

        # Monospace font
        font = QFont("Fira Code, Source Code Pro, DejaVu Sans Mono, monospace")
        font.setPointSize(10)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)

        # Styling is minimal here; theme-specific colors are applied via
        # QSS object name #terminalWidget. Fallback for when no QSS loaded:
        self.setStyleSheet("""
            QPlainTextEdit#terminalWidget {
                border: none;
                padding: 4px;
            }
        """)

        self._master_fd = None
        self._slave_fd = None
        self._pid = None
        self._notifier = None
        self._cwd = os.path.expanduser("~")

    def start_shell(self, cwd: str | None = None):
        """Start a bash shell connected via PTY."""
        if self._pid is not None:
            return  # Already running

        if cwd:
            self._cwd = cwd

        # Create pseudo-terminal pair
        self._master_fd, self._slave_fd = pty.openpty()

        # Fork
        pid = os.fork()
        if pid == 0:
            # Child process — become the shell
            os.close(self._master_fd)
            os.setsid()

            # Set slave as controlling terminal
            fcntl.ioctl(self._slave_fd, termios.TIOCSCTTY, 0)

            # Redirect stdin/stdout/stderr to slave
            os.dup2(self._slave_fd, 0)
            os.dup2(self._slave_fd, 1)
            os.dup2(self._slave_fd, 2)
            if self._slave_fd > 2:
                os.close(self._slave_fd)

            os.chdir(self._cwd)

            # Set TERM for proper terminal behavior
            os.environ["TERM"] = "xterm-256color"
            os.environ["COLUMNS"] = "120"
            os.environ["LINES"] = "24"

            shell = os.environ.get("SHELL", "/bin/bash")
            os.execvp(shell, [shell, "--norc", "-i"])
        else:
            # Parent process
            os.close(self._slave_fd)
            self._slave_fd = None
            self._pid = pid

            # Make master non-blocking
            import fcntl as _fcntl

            flags = _fcntl.fcntl(self._master_fd, _fcntl.F_GETFL)
            _fcntl.fcntl(self._master_fd, _fcntl.F_SETFL, flags | os.O_NONBLOCK)

            # Watch master fd for output
            self._notifier = QSocketNotifier(self._master_fd, QSocketNotifier.Type.Read, self)
            self._notifier.activated.connect(self._read_output)

    def _read_output(self):
        """Read available data from PTY master and display it."""
        if self._master_fd is None:
            return
        try:
            data = os.read(self._master_fd, 65536)
            if data:
                text = data.decode("utf-8", errors="replace")
                # Strip common ANSI escape sequences for cleaner display
                import re

                text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
                text = re.sub(r"\x1b\][^\x07]*\x07", "", text)  # OSC sequences
                text = re.sub(r"\x1b\[[\?]?[0-9;]*[hl]", "", text)  # mode set/reset

                self.moveCursor(QTextCursor.MoveOperation.End)
                self.insertPlainText(text)
                self.moveCursor(QTextCursor.MoveOperation.End)
                self.ensureCursorVisible()
        except (OSError, BlockingIOError):
            pass

    def keyPressEvent(self, event: QKeyEvent):
        """Send keystrokes to the shell via PTY."""
        if self._master_fd is None:
            return

        text = event.text()
        key = event.key()
        mods = event.modifiers()

        # Handle special keys
        if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
            self._write_to_shell(b"\n")
        elif key == Qt.Key.Key_Backspace:
            self._write_to_shell(b"\x7f")
        elif key == Qt.Key.Key_Tab:
            self._write_to_shell(b"\t")
        elif key == Qt.Key.Key_Up:
            self._write_to_shell(b"\x1b[A")
        elif key == Qt.Key.Key_Down:
            self._write_to_shell(b"\x1b[B")
        elif key == Qt.Key.Key_Left:
            self._write_to_shell(b"\x1b[D")
        elif key == Qt.Key.Key_Right:
            self._write_to_shell(b"\x1b[C")
        elif key == Qt.Key.Key_Home:
            self._write_to_shell(b"\x1b[H")
        elif key == Qt.Key.Key_End:
            self._write_to_shell(b"\x1b[F")
        elif key == Qt.Key.Key_Escape:
            self._write_to_shell(b"\x1b")
        elif mods & Qt.KeyboardModifier.ControlModifier:
            # Ctrl+C, Ctrl+D, Ctrl+Z, etc.
            if key == Qt.Key.Key_C:
                self._write_to_shell(b"\x03")
            elif key == Qt.Key.Key_D:
                self._write_to_shell(b"\x04")
            elif key == Qt.Key.Key_Z:
                self._write_to_shell(b"\x1a")
            elif key == Qt.Key.Key_L:
                self._write_to_shell(b"\x0c")
            elif key == Qt.Key.Key_A:
                self._write_to_shell(b"\x01")
            elif key == Qt.Key.Key_E:
                self._write_to_shell(b"\x05")
            elif key == Qt.Key.Key_K:
                self._write_to_shell(b"\x0b")
            elif key == Qt.Key.Key_U:
                self._write_to_shell(b"\x15")
            elif key == Qt.Key.Key_W:
                self._write_to_shell(b"\x17")
            else:
                # Generic ctrl+key
                if text:
                    self._write_to_shell(text.encode("utf-8"))
        elif text:
            self._write_to_shell(text.encode("utf-8"))

    def _write_to_shell(self, data: bytes):
        """Write data to the shell process via PTY master."""
        if self._master_fd is not None:
            try:
                os.write(self._master_fd, data)
            except OSError:
                pass

    def change_directory(self, path: str):
        """Send cd command to the shell."""
        if self._master_fd is not None and os.path.isdir(path):
            # Escape path for shell
            escaped = path.replace("'", "'\\''")
            self._write_to_shell(f"cd '{escaped}'\n".encode("utf-8"))
            self._cwd = path

    def stop_shell(self):
        """Terminate the shell process."""
        if self._notifier:
            self._notifier.setEnabled(False)
            self._notifier = None

        if self._pid is not None:
            try:
                os.kill(self._pid, signal.SIGTERM)
                os.waitpid(self._pid, os.WNOHANG)
            except (OSError, ChildProcessError):
                pass
            self._pid = None

        if self._master_fd is not None:
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            self._master_fd = None


class TerminalPanel(QWidget):
    """Container panel with terminal + header bar."""

    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("terminalPanel")
        self._setup_ui()

    def paintEvent(self, event):
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header bar
        header = QWidget()
        header.setObjectName("terminalHeader")
        header.setFixedHeight(28)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(8, 0, 4, 0)
        hl.setSpacing(4)
        lbl = QLabel("Terminal")
        lbl.setObjectName("terminalHeaderLabel")
        hl.addWidget(lbl)
        hl.addStretch()
        btn_close = QPushButton("×")
        btn_close.setFixedSize(20, 20)
        btn_close.setFlat(True)
        btn_close.setObjectName("terminalCloseBtn")
        btn_close.clicked.connect(self._on_close)
        hl.addWidget(btn_close)
        layout.addWidget(header)

        # Terminal
        self._terminal = TerminalWidget()
        layout.addWidget(self._terminal, stretch=1)

    def start(self, cwd: str = None):
        """Start the embedded shell."""
        self._terminal.start_shell(cwd)

    def change_directory(self, path: str):
        """Sync terminal cwd with file panel."""
        self._terminal.change_directory(path)

    def stop(self):
        """Stop the shell process."""
        self._terminal.stop_shell()

    def _on_close(self):
        self.stop()
        self.hide()
        self.closed.emit()

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
