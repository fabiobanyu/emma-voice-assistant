import numpy as np

from jarvis.overlay.render import Animator, render_orb

S = 200


def frame(state="idle", level=0.0, t=1.0, caption=""):
    anim = Animator()
    for _ in range(120):  # biarkan transisi selesai
        anim.step({"state": state, "level": level, "caption": caption}, dt=1 / 30)
    return render_orb(anim, t=t, size=S)


def opaque(img):
    return int((img[..., 3] > 200).sum())


def test_shape_and_dtype():
    img = frame()
    assert img.shape == (S, S, 4) and img.dtype == np.uint8


def test_corners_fully_transparent_center_opaque():
    img = frame("listening")
    assert img[0, 0, 3] == 0 and img[-1, -1, 3] == 0
    assert img[S // 2, S // 2, 3] == 255


def test_premultiplied_alpha():
    img = frame("speaking").astype(int)
    assert (img[..., :3] <= img[..., 3:4]).all()


def test_listening_bigger_than_idle_and_level_grows_orb():
    assert opaque(frame("listening")) > opaque(frame("idle"))
    assert opaque(frame("listening", level=1.0)) > opaque(frame("listening", level=0.0))


def test_states_have_different_colours():
    c_listen = frame("listening")[S // 2, S // 2, :3]
    c_think = frame("thinking")[S // 2, S // 2, :3]
    c_speak = frame("speaking")[S // 2, S // 2, :3]
    assert not np.array_equal(c_listen, c_think)
    assert not np.array_equal(c_think, c_speak)


def test_caption_draws_pixels_near_bottom():
    without = frame("speaking")[-40:, :, 3].sum()
    with_cap = frame("speaking", caption="Opening Discord")[-40:, :, 3].sum()
    assert with_cap > without


def test_animator_eases_between_states():
    anim = Animator()
    anim.step({"state": "idle", "level": 0, "caption": ""}, dt=1 / 30)
    size_idle = anim.size
    anim.step({"state": "listening", "level": 0, "caption": ""}, dt=1 / 30)
    assert size_idle < anim.size < 0.30  # bergerak, tapi belum sampai


def test_sleeping_orb_is_dim_and_small():
    sleeping, idle = frame("sleeping"), frame("idle")
    assert opaque(sleeping) <= opaque(idle)
    assert sleeping[..., 3].max() < idle[..., 3].max()
