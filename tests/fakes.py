"""Pengganti (fake) untuk tes: model wake word dan jam."""


class FakeModel:
    def __init__(self, scores):
        self._scores = list(scores)
        self.reset_called = False

    def predict(self, samples):
        return {"hey_jarvis": self._scores.pop(0)}

    def reset(self):
        self.reset_called = True


class FakeClock:
    def __init__(self, start: float = 100.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class FakeOutStream:
    def __init__(self):
        self.written = []
        self.started = False

    def start(self):
        self.started = True

    def write(self, data):
        self.written.append(bytes(data))

    def stop(self):
        pass

    def close(self):
        pass


class FakeMic:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.started = False

    def start(self):
        from jarvis.audio_io import MicUnavailable

        if self.fail:
            raise MicUnavailable("Mikrofon tidak ditemukan")
        self.started = True

    def stop(self):
        self.started = False


async def fake_sleep(_seconds):
    return None


class FakeSpeaker:
    def __init__(self, playing: bool = False):
        self.played = []
        self.playing = playing
        self.flushed = False

    def play(self, pcm):
        self.played.append(pcm)

    def is_playing(self):
        return self.playing

    def flush(self):
        self.flushed = True
        self.playing = False


class FakeLiveSession:
    """Sesi Live palsu. script = daftar giliran; tiap giliran = daftar pesan server.
    Giliran berisi string "WAIT" menunggu fake.release diset sebelum lanjut."""

    def __init__(self, script):
        import asyncio

        self.script = list(script)
        self.sent_audio = []
        self.sent_text = []
        self.tool_responses = []
        self.release = asyncio.Event()

    async def send_realtime_input(self, *, audio=None, text=None, **_):
        if audio is not None:
            self.sent_audio.append(audio.data)
        if text is not None:
            self.sent_text.append(text)

    async def send_tool_response(self, *, function_responses):
        self.tool_responses.extend(function_responses)

    async def receive(self):
        import asyncio

        if not self.script:
            await asyncio.Event().wait()  # diam selamanya
        turn = self.script.pop(0)
        for msg in turn:
            if msg == "WAIT":
                await self.release.wait()
                continue
            yield msg


def fake_connect(session, error: Exception | None = None):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def connect(*, model, config):
        if error is not None:
            raise error
        yield session

    return connect


class FailingOutStream(FakeOutStream):
    def write(self, data):
        raise OSError("Device unavailable")


class ScriptedMicQueue:
    """Antrean mic palsu: get() mengeluarkan potongan dari skrip; drain (get_nowait) tidak membuang skrip."""

    def __init__(self, chunks):
        self.chunks = list(chunks)

    async def get(self):
        import asyncio

        if not self.chunks:
            await asyncio.Event().wait()
        return self.chunks.pop(0)

    def get_nowait(self):
        import asyncio

        raise asyncio.QueueEmpty

    def empty(self):
        return True

    def qsize(self):
        return 0


class FakeTTS:
    sample_rate = 22050

    def __init__(self):
        self.spoken = []

    def synthesize(self, text):
        self.spoken.append(text)
        return text.encode(), 22050


class FakeGenerate:
    """Pengganti client.aio.models.generate_content. replies: daftar respons atau Exception."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def __call__(self, contents, config):
        self.calls.append((list(contents), config))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(text=None, calls=None):
    """calls: daftar nama fungsi, atau pasangan (nama, args)."""
    from types import SimpleNamespace

    from google.genai import types

    fcs = []
    for c in calls or []:
        name, args = (c, {}) if isinstance(c, str) else c
        fcs.append(types.FunctionCall(name=name, args=args))
    parts = [types.Part(function_call=fc) for fc in fcs]
    if text:
        parts.insert(0, types.Part.from_text(text=text))
    return SimpleNamespace(
        text=text,
        function_calls=fcs or None,
        candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))],
    )


class FakeToolBox:
    def __init__(self):
        self.calls = []

    @staticmethod
    def declarations():
        from jarvis.tools import ToolBox

        return ToolBox.declarations()

    def execute(self, name, args):
        self.calls.append((name, dict(args)))
        return f"Did {name}."
