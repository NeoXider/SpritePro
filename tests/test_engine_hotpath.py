"""Регрессии оптимизации кадра (3.13.1): поведение горячего пути не изменилось, найденные баги не вернулись."""

import asyncio
import time

import pygame
import pytest

import spritePro as s


class TestPositionFastPath:
    def test_tuple_and_vector_give_the_same_center(self, clean_game):
        a = s.Sprite("", size=(20, 20), pos=(0, 0))
        b = s.Sprite("", size=(20, 20), pos=(0, 0))
        a.position = (10.9, -3.7)
        b.position = pygame.math.Vector2(10.9, -3.7)
        assert a.position == b.position == (10, -3)

    def test_position_keeps_the_sprite_anchor(self, clean_game):
        sprite = s.Sprite("", size=(20, 10), pos=(0, 0), anchor=s.Anchor.TOP_LEFT)
        sprite.position = (40, 30)
        assert sprite.rect.topleft == (40, 30)

    def test_list_input_still_accepted(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(0, 0))
        sprite.position = [5, 6]
        assert sprite.position == (5, 6)

    def test_children_follow_after_position(self, clean_game):
        parent = s.Sprite("", size=(20, 20), pos=(100, 100))
        child = s.Sprite("", size=(10, 10), pos=(110, 100))
        child.set_parent(parent)
        parent.position = (200, 150)
        assert child.position == (210, 150)


class TestTextAcceptsNumbers:
    def test_number_assigned_to_text_is_shown(self, clean_game):
        label = s.TextSprite("0", font_size=20)
        width_before = label.image.get_width()
        label.text = 12345
        assert label.text == "12345"
        assert label.image.get_width() > width_before, "надпись обязана перерисоваться"

    def test_none_clears_text(self, clean_game):
        label = s.TextSprite("abc", font_size=20)
        label.text = None
        assert label.text == ""

    def test_constructor_and_set_text_accept_numbers(self, clean_game):
        label = s.TextSprite(7, font_size=20)
        assert label.text == "7"
        label.set_text(3.5)
        assert label.text == "3.5"


class TestZoomCacheIdentity:
    def test_new_image_is_not_served_from_the_old_cache(self, clean_game):
        game = clean_game
        sprite = s.Sprite("", size=(40, 40), pos=(160, 120))
        screen = s.screen
        game.set_camera_zoom(2.0)
        try:
            sprite.update(screen)
            first = sprite._zoom_cache_surface
            assert first is not None
            sprite.set_color((255, 0, 0))
            sprite.update(screen)
            assert sprite._zoom_cache_image is sprite.image
            assert sprite._zoom_cache_surface is not first
        finally:
            game.set_camera_zoom(1.0)


class TestWebPacing:
    def test_update_does_not_busy_wait_when_web_paced(self, game, monkeypatch):
        ticks = []

        class FakeClock:
            def tick(self, framerate=0):
                ticks.append(framerate)
                return 16

            def get_fps(self):
                return 60.0

        context = s.get_context()
        monkeypatch.setattr(context, "clock", FakeClock())
        monkeypatch.setattr(context, "_web_paced", True)
        s.update(fps=60)
        monkeypatch.setattr(context, "_web_paced", False)
        s.update(fps=60)
        assert ticks == [0, 60]

    @pytest.mark.parametrize("fps, low, high", [(50, 4, 9), (0, 30, None)])
    def test_web_frame_loop_keeps_fps_by_yielding(self, fps, low, high):
        frames = []

        async def drive():
            task = asyncio.ensure_future(s._web_frame_loop(lambda: frames.append(time.perf_counter()), fps))
            await asyncio.sleep(0.1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        asyncio.run(drive())
        assert len(frames) >= low
        if high is not None:
            assert len(frames) <= high


def test_web_build_main_paces_frames_without_busy_tick(tmp_path):
    """main.py веб-сборки держит кадр через _web_frame_loop и останавливается по quit_requested."""
    import ast

    from spritePro import web_build

    project = tmp_path / "game"
    project.mkdir()
    (project / "scene.py").write_text("import spritePro as s\nclass MainScene(s.Scene):\n    pass\n", encoding="utf-8")
    config = dict(web_build.DEFAULT_CONFIG)
    config.update(py_files=["scene.py"])
    out = web_build.build_web(project, tmp_path / "out", config)
    source = (out / "main.py").read_text(encoding="utf-8")
    ast.parse(source)
    assert "_web_frame_loop" in source and "should_stop=s.quit_requested" in source
    assert "asyncio.sleep(0)" not in source


@pytest.mark.parametrize("hz, fps", [(75.0, 30), (144.0, 60), (60.0, 60), (120.0, 30)])
def test_web_frame_loop_holds_fps_on_coarse_screen_refresh(monkeypatch, hz, fps):
    """Уступка возобновляется на следующем обновлении экрана: средний fps всё равно держится расписанием."""
    import math

    clock = {"now": 0.0}
    period = 1.0 / hz

    async def vsync_sleep(_seconds):
        clock["now"] = (math.floor(clock["now"] / period + 1e-9) + 1) * period

    monkeypatch.setattr(asyncio, "sleep", vsync_sleep)
    monkeypatch.setattr(s.time, "perf_counter", lambda: clock["now"])
    frames = []

    def frame():
        frames.append(clock["now"])
        clock["now"] += 0.004  # работа кадра

    coro = s._web_frame_loop(frame, fps, should_stop=lambda: clock["now"] >= 3.0)
    with pytest.raises(StopIteration):
        coro.send(None)  # фейковые уступки не приостанавливают корутину
    measured = [t for t in frames if t >= 1.0]
    got = len(measured) / (measured[-1] - measured[0])
    assert abs(got - fps) <= 2, f"{hz} Гц, fps={fps}: {got:.1f} кадров в секунду"
