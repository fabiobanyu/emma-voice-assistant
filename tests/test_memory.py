import sys
import types


def test_openblas_limited_to_one_thread_when_package_imported(monkeypatch):
    import importlib
    import os

    import jarvis

    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    importlib.reload(jarvis)
    assert os.environ.get("OPENBLAS_NUM_THREADS") == "1"


def test_vosk_model_loaded_once_and_shared(monkeypatch):
    loads = []

    class FakeModel:
        def __init__(self, path):
            loads.append(path)

    fake = types.SimpleNamespace(Model=FakeModel, SetLogLevel=lambda level: None)
    monkeypatch.setitem(sys.modules, "vosk", fake)
    from jarvis import vosk_model

    vosk_model.get_model.cache_clear()
    a = vosk_model.get_model("models/x")
    b = vosk_model.get_model("models/x")
    assert a is b and loads == ["models/x"]
