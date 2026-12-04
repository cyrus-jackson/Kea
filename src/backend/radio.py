"""Play live radio through the Pi's default audio output using mpv."""

import os
import subprocess
import time


_STARTED = b"KEA_RADIO_PLAYING"
_CONNECT_TIMEOUT = 15.0
_STOP_TIMEOUT = 0.5


class RadioPlayer:
    def __init__(self):
        self.url = None
        self.status = "idle"
        self.message = "Ready to tune"
        self._process = None
        self._stop_at = None
        self._started_at = 0.0
        self._output_tail = b""

    def play(self, url):
        if self.url != url:
            self.url = url
            self.status = "connecting"
            self.message = "Connecting..."
            self._terminate()

    def stop(self):
        self.url = None
        self.status = "idle"
        self.message = "Ready to tune"
        self._terminate()

    def _terminate(self):
        if self._process is not None and self._stop_at is None:
            self._stop_at = time.monotonic() + _STOP_TIMEOUT
            self._process.terminate()

    def _fail(self, message):
        self.url = None
        self.status = "error"
        self.message = message
        self._terminate()

    def _start(self, now):
        try:
            self._process = subprocess.Popen(
                ["mpv", "--no-config", "--no-video", "--no-ytdl",
                 "--no-input-terminal", "--terminal=yes", "--quiet",
                 "--term-osd=no", "--network-timeout=12",
                 f"--term-playing-msg={_STARTED.decode()}", "--", self.url],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
        except FileNotFoundError:
            self._fail("Install mpv to play radio")
            return
        except OSError:
            self._fail("Could not start mpv")
            return
        os.set_blocking(self._process.stdout.fileno(), False)
        self._started_at = now
        self._output_tail = b""

    def update(self):
        # A stopped player must exit before its replacement can open audio.
        # Read only available bytes so buffering never stalls Kea's UI.
        now = time.monotonic()
        process = self._process
        if process is not None:
            if process.poll() is not None:
                process.stdout.close()
                self._process = None
                if self._stop_at is None:
                    message = ("Stream ended. Press play to retry" if self.status == "playing"
                               else "Stream unavailable. Try another station")
                    self._fail(message)
                self._stop_at = None
            elif self._stop_at is not None:
                if now >= self._stop_at:
                    process.kill()
                return
            else:
                try:
                    output = os.read(process.stdout.fileno(), 4096)
                except BlockingIOError:
                    output = b""
                if self.status == "connecting":
                    output = self._output_tail + output
                    if _STARTED in output:
                        self.status = "playing"
                        self.message = "Playing live"
                    elif now - self._started_at >= _CONNECT_TIMEOUT:
                        self._fail("Connection timed out. Try again")
                    self._output_tail = output[-len(_STARTED):]
                return
        if self.url is not None:
            self._start(now)

    def close(self):
        self.stop()
        process = self._process
        if process is not None:
            try:
                process.wait(timeout=_STOP_TIMEOUT)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            finally:
                process.stdout.close()
                self._process = None
                self._stop_at = None
