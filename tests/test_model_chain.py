import asyncio

import pytest

from jarvis.conversation import ModelChain


class QuotaError(Exception):
    pass


def _quota():
    return QuotaError("429 RESOURCE_EXHAUSTED quota exceeded")


def test_model_chain_uses_first_model_when_ok():
    used = []

    async def call(model, contents, config):
        used.append(model)
        return model

    chain = ModelChain(["cepat", "cadangan"], call)
    assert asyncio.run(chain("x", None)) == "cepat"
    assert used == ["cepat"]


def test_model_chain_falls_back_on_quota_and_rests_model():
    used = []
    now = [0.0]

    async def call(model, contents, config):
        used.append(model)
        if model == "cepat":
            raise _quota()
        return model

    chain = ModelChain(["cepat", "cadangan"], call, clock=lambda: now[0], cooldown_s=60)
    assert asyncio.run(chain("x", None)) == "cadangan"
    assert asyncio.run(chain("x", None)) == "cadangan"
    assert used == ["cepat", "cadangan", "cadangan"]  # model cepat diistirahatkan
    now[0] = 61
    asyncio.run(chain("x", None))
    assert used[-2:] == ["cepat", "cadangan"]  # setelah jeda dicoba lagi


def test_model_chain_other_errors_are_not_swallowed():
    async def call(model, contents, config):
        raise ValueError("400 bad request")

    with pytest.raises(ValueError):
        asyncio.run(ModelChain(["a", "b"], call)("x", None))


def test_model_chain_all_exhausted_raises_quota():
    async def call(model, contents, config):
        raise _quota()

    with pytest.raises(QuotaError):
        asyncio.run(ModelChain(["a", "b"], call)("x", None))


def test_model_chain_moves_to_next_model_when_server_busy_503():
    used = []

    async def call(model, contents, config):
        used.append(model)
        if model == "cepat":
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return model

    chain = ModelChain(["cepat", "cadangan"], call)
    assert asyncio.run(chain("x", None)) == "cadangan"
    assert asyncio.run(chain("x", None)) == "cadangan"  # model penuh diistirahatkan sebentar
    assert used == ["cepat", "cadangan", "cadangan"]


def test_model_chain_raises_other_errors_immediately():
    async def call(model, contents, config):
        raise RuntimeError("400 INVALID_ARGUMENT")

    with pytest.raises(RuntimeError):
        asyncio.run(ModelChain(["cepat", "cadangan"], call)("x", None))
