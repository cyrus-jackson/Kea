"""Play radio and local soundscapes through mpv's JSON socket."""

import json
import math
import socket
import subprocess
import tempfile
import time
from pathlib import Path


_CONNECT_TIMEOUT = 15.0
_STOP_TIMEOUT = 0.5
_MAX_MESSAGE = 16384
_METER_LABEL = "kea_meter"
_METER_FILTER = (f"@{_METER_LABEL}:lavfi=[astats=metadata=1:reset=1:"
                 "measure_perchannel=none:measure_overall=RMS_level]")
_METER_PROPERTY = f"af-metadata/{_METER_LABEL}"
_INSTALL_METER = 3
_READ_METER = 4
_METER_INTERVAL = 0.05
_METER_TIMEOUT = 0.25


def track_info(metadata):
    """Return (title, artist) from ICY or ordinary media tags."""
    if not isinstance(metadata, dict):
        return "", ""
    tags = {key.casefold(): " ".join(value.split())
            for key, value in metadata.items() if isinstance(value, str)}
    stream_title = tags.get("icy-title") or tags.get("streamtitle")
    if stream_title:
        for separator in (" - ", " — ", " – "):
            artist, found, title = stream_title.partition(separator)
            if found:
                return title.strip(), artist.strip()
        return stream_title, tags.get("artist", "")
    title = tags.get("title", "")
    if title == tags.get("icy-name"):
        title = ""
    return title, tags.get("artist", "")


def _command(*args, request_id=None):
    message = {"command": args}
    if request_id is not None:
        message["request_id"] = request_id
    return json.dumps(message).encode() + b"\n"


class RadioPlayer:
    def __init__(self):
        self.url = None
        self.status = "idle"
        self.message = ""
        self.title = ""
        self.artist = ""
        self.volume = 100
        self.meter_enabled = False
        self._loop = False
        self._process = None
        self._stop_at = None
        self._started_at = 0.0
        self._ipc_dir = None
        self._ipc = None
        self._incoming = b""
        self._outgoing = b""
        self._sent_volume = self.volume
        self._meter_requested = False
        self._meter_available = False
        self._meter_pending = False
        self._next_meter_poll = 0.0
        self._audio_level = 0.0
        self._audio_sample_at = float("-inf")
        self._core_idle = True

    @property
    def audio_level(self):
        if (self.meter_enabled and self.status == "playing" and self.volume
                and not self._core_idle
                and time.monotonic() - self._audio_sample_at < _METER_TIMEOUT):
            return self._audio_level
        return 0.0

    def set_volume(self, value):
        self.volume = max(0, min(100, round(value)))

    def play(self, url, *, loop=False):
        if self.url != url or self._loop != loop:
            self.url = url
            self._loop = loop
            self.status = "connecting"
            self.message = "Opening soundscape" if loop else "Connecting to station"
            self.title = self.artist = ""
            self._terminate()

    def stop(self):
        self.url = None
        self._loop = False
        self.status = "idle"
        self.message = ""
        self.title = self.artist = ""
        self._terminate()

    def _terminate(self):
        if self._process is not None and self._stop_at is None:
            self._stop_at = time.monotonic() + _STOP_TIMEOUT
            self._process.terminate()

    def _fail(self, message):
        self.stop()
        self.status = "error"
        self.message = message

    def _release(self):
        if self._ipc is not None:
            self._ipc.close()
            self._ipc = None
        if self._ipc_dir is not None:
            self._ipc_dir.cleanup()
            self._ipc_dir = None
        self._process = None
        self._stop_at = None
        self._incoming = self._outgoing = b""
        self._meter_requested = False
        self._meter_available = False
        self._meter_pending = False
        self._next_meter_poll = 0.0
        self._audio_sample_at = float("-inf")
        self._core_idle = True

    def _start(self, now):
        try:
            # Keep the Unix socket path short on macOS and private on both platforms.
            self._ipc_dir = tempfile.TemporaryDirectory(prefix="kea-radio-", dir="/tmp")
            options = ["--loop-file=inf"] if self._loop else ["--network-timeout=12"]
            self._process = subprocess.Popen(
                ["mpv", "--no-config", "--no-video", "--no-ytdl", "--no-terminal",
                 *options, f"--volume={self.volume}",
                 f"--input-ipc-server={self._ipc_dir.name}/mpv", "--", self.url],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            self._release()
            self._fail("Install mpv to play radio")
            return
        except OSError:
            self._release()
            self._fail("Could not start mpv")
            return
        self._started_at = now
        self._sent_volume = self.volume

    def _connect_ipc(self):
        path = Path(self._ipc_dir.name) / "mpv"
        if not path.exists():
            return
        connection = socket.socket(socket.AF_UNIX)
        connection.setblocking(False)
        try:
            connection.connect(str(path))
        except (BlockingIOError, ConnectionRefusedError, FileNotFoundError):
            connection.close()
            return
        except OSError:
            connection.close()
            raise
        self._ipc = connection
        self._outgoing = (_command("observe_property", 1, "metadata")
                          + _command("observe_property", 2, "core-idle"))

    def _handle_event(self, event):
        if event.get("event") == "property-change":
            if event.get("name") == "metadata":
                self.title, self.artist = track_info(event.get("data"))
            elif event.get("name") == "core-idle":
                self._core_idle = event.get("data") is not False
                if self._core_idle:
                    self._audio_sample_at = float("-inf")
                else:
                    self.status = "playing"
                    self.message = ""
        elif event.get("event") == "playback-restart":
            self._core_idle = False
            self.status = "playing"
            self.message = ""
        elif event.get("request_id") == _INSTALL_METER:
            self._meter_available = event.get("error") == "success"
        elif event.get("request_id") == _READ_METER:
            self._meter_pending = False
            data = event.get("data")
            try:
                db = float(data["lavfi.astats.Overall.RMS_level"])
            except (KeyError, TypeError, ValueError):
                return
            self._audio_level = (
                min(1.0, 1.9 * 10 ** (min(0.0, db) / 20)) if math.isfinite(db) else 0.0
            )
            self._audio_sample_at = time.monotonic()

    def _queue_meter_request(self, now):
        if not self.meter_enabled or self.status != "playing" or self._core_idle or not self.volume:
            return
        if not self._meter_requested:
            # An optional filter, installed through IPC so an unsupported
            # libavfilter build can still play the station.
            self._outgoing = _command("af", "add", _METER_FILTER, request_id=_INSTALL_METER)
            self._meter_requested = True
        elif self._meter_available and not self._meter_pending and now >= self._next_meter_poll:
            self._outgoing = _command("get_property", _METER_PROPERTY, request_id=_READ_METER)
            self._meter_pending = True
            self._next_meter_poll = now + _METER_INTERVAL

    def _poll_ipc(self):
        if self._ipc is None:
            self._connect_ipc()
        if self._ipc is None:
            return

        if not self._outgoing:
            if self._sent_volume != self.volume:
                self._outgoing = _command("set_property", "volume", self.volume)
                self._sent_volume = self.volume
            else:
                self._queue_meter_request(time.monotonic())
        if self._outgoing:
            try:
                sent = self._ipc.send(self._outgoing)
                self._outgoing = self._outgoing[sent:]
            except BlockingIOError:
                pass

        try:
            chunk = self._ipc.recv(4096)
        except BlockingIOError:
            return
        if not chunk:
            raise ConnectionError("mpv IPC closed")
        lines = (self._incoming + chunk).split(b"\n")
        self._incoming = lines.pop()
        if len(self._incoming) > _MAX_MESSAGE:
            self._incoming = b""
        for line in lines:
            try:
                event = json.loads(line)
            except (UnicodeError, ValueError):
                continue
            if isinstance(event, dict):
                self._handle_event(event)

    def update(self):
        # A stopped player must exit before its replacement can open audio.
        # Socket reads and writes never wait on playback or the network.
        now = time.monotonic()
        process = self._process
        if process is not None:
            if process.poll() is not None:
                stopping = self._stop_at is not None
                self._release()
                if not stopping:
                    if self._loop:
                        message = "Soundscape unavailable"
                    else:
                        message = ("Stream ended" if self.status == "playing"
                                   else "Stream unavailable")
                    self._fail(message)
            elif self._stop_at is not None:
                if now >= self._stop_at:
                    process.kill()
                return
            else:
                try:
                    self._poll_ipc()
                except OSError:
                    self._fail("Radio player disconnected")
                if self.status == "connecting" and now - self._started_at >= _CONNECT_TIMEOUT:
                    self._fail("Connection timed out")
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
                self._release()
