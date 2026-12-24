"""
SpritePro — высокоуровневый мультиплатформенный фреймворк для 2D-игр на Python.

Основной runtime работает поверх Pygame, а библиотека даёт единый flow
для desktop, web и mobile-сценариев.

Основные подсистемы:
- Спрайты и UI: Sprite, Button, ToggleButton, Slider, TextInput, TextSprite, Bar, Layout, ClipMask.
- Анимация: Animation (покадровая), Tween и TweenManager (плавные переходы), Fluent API (DoMove, DoScale, ...).
- Физика: PhysicsWorld, PhysicsBody, PhysicsConfig, PhysicsShape, add_physics, add_static_physics, add_kinematic_physics.
- Частицы: ParticleEmitter, ParticleConfig, шаблоны (template_sparks, template_fire, ...).
- Builder: sp.sprite(path).position(...).scale(...).crop(...).border_radius(...).mask(...).build(), sp.particles().
- Игровой цикл: get_screen(), update(), сцены (Scene, SceneManager), таймеры (Timer).
- Ввод и события: InputState, EventBus, GlobalEvents, pygame_events.
- Камера: set_camera_position, set_camera_follow, zoom_camera, shake_camera.
- Звук: AudioManager, Sound.
- Сеть: NetServer, NetClient, networking.run(), multiplayer context.
- Сохранение: PlayerPrefs, save_load.
- Отладка: enable_debug(), debug_log_info(), сетка и логи.
- Редактор сцен: editor (запуск: python -m spritePro.cli --editor).

Документация: см. docs/ в корне репозитория и DOCUMENTATION_INDEX.md.
"""

from __future__ import annotations

__version__ = "3.13.2"

import inspect
import logging
import os
import sys
import time
from typing import Callable, List

import pygame
from pygame.math import Vector2

from .spriteProGame import SpriteProGame
from .game_context import GameContext
from .input import InputState
from .event_bus import EventBus, LocalEvent, GlobalEvents
from .resources import ResourceCache, resource_cache
from .scenes import Scene, SceneManager

from .sprite import Sprite
from .button import Button
from .toggle_button import ToggleButton
from .slider import Slider
from .text_input import TextInput
from . import editor

from .components.timer import Timer
from .components.text import TextSprite
from .components.draggable_sprite import DraggableSprite
from .components.mouse_interactor import MouseInteractor
from .components.animation import Animation
from .components.tween import Tween, TweenManager, TweenHandle, EasingType, Ease
from .tween_presets import (
    tween_position,
    tween_move_by,
    tween_scale,
    tween_scale_by,
    tween_rotate,
    tween_rotate_by,
    tween_color,
    tween_alpha,
    tween_size,
    tween_punch_scale,
    tween_shake_position,
    tween_shake_rotation,
    tween_fade_in,
    tween_fade_out,
    tween_color_flash,
    tween_bezier,
)
from .components.pages import Page, PageManager
from .utils.save_load import PlayerPrefs
from .particles import (
    ParticleEmitter,
    ParticleConfig,
    template_sparks,
    template_smoke,
    template_fire,
    template_snowfall,
    template_circular_burst,
    template_trail,
)
from .constants import Anchor
from .layout import (
    Layout,
    LayoutDirection,
    LayoutAlignMain,
    LayoutAlignCross,
    GridFlow,
    layout_flex_row,
    layout_flex_column,
    layout_horizontal,
    layout_vertical,
    layout_grid,
    layout_circle,
    layout_line,
)
from .scroll import ScrollView
from .clip_mask import ClipMask
from .audio import AudioManager, Sound
from .networking import NetServer, NetClient
from . import networking
from . import multiplayer

from . import utils
from . import readySprites
from . import readyScenes
from .utils import save_load
from .exceptions import (
    SpriteProError,
    ResourceError,
    SceneError,
    TweenError,
    ConfigurationError,
    PhysicsError,
    NetworkError,
    AudioError,
    ValidationError,
    PoolError,
)

# Import validation and plugins modules
from .utils.validation import (
    validate_color,
    validate_vector2,
    validate_float,
    validate_string,
    validate_enum,
    validate_list,
    validate_dict,
)
from .plugins import (
    PluginManager,
    PluginInfo,
    get_plugin_manager,
    register_plugin,
    hook,
    HOOKS_LIFECYCLE,
    HOOKS_SPRITE,
    HOOKS_SCENE,
    HOOKS_INPUT,
)
from .builder import SpriteBuilder, ParticleBuilder, particles
from .asset_watcher import AssetWatcher, HotReloadManager, get_hot_reload_manager
from .physics import (
    PhysicsBody,
    PhysicsWorld,
    PhysicsConfig,
    PhysicsShape,
    add_physics as _add_physics,
    add_static_physics as _add_static_physics,
    add_kinematic_physics as _add_kinematic_physics,
    get_physics,
)

from .net_decorators import (
    Command,
    ClientRpc,
    NetEvent,
)


def add_physics(
    sprite,
    config=None,
    *,
    shape: PhysicsShape | str = PhysicsShape.AUTO,
    auto_add: bool = True,
):
    """Добавляет физическое тело к спрайту.

    Args:
        sprite: Спрайт для физики.
        config: Конфигурация тела (PhysicsConfig, optional).
        shape: Форма коллайдера: PhysicsShape.AUTO, BOX, CIRCLE, LINE (или строка).
        auto_add: Если True, тело автоматически добавляется в глобальный мир физики.

    Returns:
        PhysicsBody: Созданное физическое тело.
    """
    body = _add_physics(sprite, config, shape=shape, auto_add=False)
    if auto_add:
        get_physics_world().add(body)
    return body


def add_static_physics(
    sprite,
    config: PhysicsConfig | None = None,
    *,
    shape: PhysicsShape | str = PhysicsShape.AUTO,
    auto_add: bool = True,
):
    """Добавляет статическое физическое тело.

    Args:
        sprite: Спрайт стены/пола.
        config: Конфигурация тела (PhysicsConfig, optional).
        shape: Форма коллайдера: PhysicsShape.AUTO, BOX, CIRCLE, LINE (или строка).
        auto_add: Если True, тело автоматически добавляется в глобальный мир физики.

    Returns:
        PhysicsBody: Созданное статическое тело.
    """
    body = _add_static_physics(sprite, config=config, shape=shape, auto_add=False)
    if auto_add:
        get_physics_world().add_static(body)
    return body


def add_kinematic_physics(
    sprite,
    config: PhysicsConfig | None = None,
    *,
    shape: PhysicsShape | str = PhysicsShape.AUTO,
    auto_add: bool = True,
):
    """Добавляет кинематическое физическое тело.

    Args:
        sprite: Спрайт движущейся платформы.
        config: Конфигурация тела (PhysicsConfig, optional).
        shape: Форма коллайдера: PhysicsShape.AUTO, BOX, CIRCLE, LINE (или строка).
        auto_add: Если True, тело автоматически добавляется в глобальный мир физики.

    Returns:
        PhysicsBody: Созданное кинематическое тело.
    """
    body = _add_kinematic_physics(sprite, config=config, shape=shape, auto_add=False)
    if auto_add:
        get_physics_world().add_kinematic(body)
    return body


def sprite(path: str = "") -> SpriteBuilder:
    """Создаёт строитель спрайта. Цепочка: s.sprite(path).position(...).build() возвращает Sprite.

    Args:
        path: Путь к изображению. По умолчанию "" (str).

    Returns:
        SpriteBuilder: Новый строитель спрайта.
    """
    return SpriteBuilder(path)


def spawn_scene(
    scene_path,
    *,
    scene=None,
    apply_camera: bool = True,
    enable_static_cache: bool = False,
):
    """Спавнит сцену редактора в игру: s.spawn_scene("level.json").

    Ленивая обёртка над spritePro.editor.runtime.spawn_scene (без циклического импорта).

    Args:
        scene_path (str | Path): Путь к JSON-файлу сцены редактора.
        scene (Scene, optional): Игровая сцена для спавна. По умолчанию текущая.
        apply_camera (bool, optional): Применить камеру из сцены. По умолчанию True.
        enable_static_cache (bool, optional): Включить static cache. По умолчанию False.

    Returns:
        RuntimeScene: Заспавненная runtime-сцена.
    """
    from .editor.runtime import spawn_scene as _spawn_scene

    return _spawn_scene(
        scene_path,
        scene=scene,
        apply_camera=apply_camera,
        enable_static_cache=enable_static_cache,
    )


__all__ = [
    # Core sprites / UI
    "Sprite",
    "Button",
    "ToggleButton",
    "Slider",
    "TextInput",
    "editor",
    "spawn_scene",
    "Timer",
    "TextSprite",
    "DraggableSprite",
    "MouseInteractor",
    "Animation",
    # Tweening
    "Tween",
    "TweenManager",
    "TweenHandle",
    "EasingType",
    "Ease",
    "tween_position",
    "tween_move_by",
    "tween_scale",
    "tween_scale_by",
    "tween_rotate",
    "tween_rotate_by",
    "tween_color",
    "tween_alpha",
    "tween_size",
    "tween_punch_scale",
    "tween_shake_position",
    "tween_shake_rotation",
    "tween_fade_in",
    "tween_fade_out",
    "tween_color_flash",
    "tween_bezier",
    # Save/load
    "PlayerPrefs",
    # Game core
    "SpriteProGame",
    # Particles
    "ParticleEmitter",
    "ParticleConfig",
    "template_sparks",
    "template_smoke",
    "template_fire",
    "template_snowfall",
    "template_circular_burst",
    "template_trail",
    # Pages (UI screens)
    "Page",
    "PageManager",
    # Constants / audio
    "Anchor",
    # Layout
    "Layout",
    "LayoutDirection",
    "LayoutAlignMain",
    "LayoutAlignCross",
    "GridFlow",
    "layout_flex_row",
    "layout_flex_column",
    "layout_horizontal",
    "layout_vertical",
    "layout_grid",
    "layout_circle",
    "layout_line",
    "ScrollView",
    "ClipMask",
    "AudioManager",
    "Sound",
    # Networking
    "NetServer",
    "NetClient",
    "networking",
    "multiplayer",
    "multiplayer_ctx",
    "Command",
    "ClientRpc",
    "NetEvent",
    # Utils
    "save_load",
    "validation",
    "plugins",
    "validate_color",
    "validate_vector2",
    "validate_float",
    "validate_string",
    "validate_enum",
    "validate_list",
    "validate_dict",
    "PluginManager",
    "PluginInfo",
    "get_plugin_manager",
    "register_plugin",
    "hook",
    "HOOKS_LIFECYCLE",
    "HOOKS_SPRITE",
    "HOOKS_SCENE",
    "HOOKS_INPUT",
    # Scenes
    "Scene",
    "SceneManager",
    # Input / events / resources
    "InputState",
    "EventBus",
    "LocalEvent",
    "GlobalEvents",
    "ResourceCache",
    "resource_cache",
    # Exceptions
    "SpriteProError",
    "ResourceError",
    "SceneError",
    "TweenError",
    "ConfigurationError",
    "PhysicsError",
    "PhysicsShape",
    "NetworkError",
    "AudioError",
    "ValidationError",
    "PoolError",
    # Builder
    "SpriteBuilder",
    "ParticleBuilder",
    "sprite",
    "particles",
    "AssetWatcher",
    "HotReloadManager",
    "get_hot_reload_manager",
    # Global facade
    "get_context",
    "get_game",
    "get_physics",
    "get_physics_world",
    "physics",
    "register_sprite",
    "unregister_sprite",
    "enable_sprite",
    "disable_sprite",
    "move_camera",
    "set_camera_position",
    "get_camera_position",
    "get_camera_zoom",
    "set_camera_zoom",
    "zoom_camera",
    "set_camera_follow",
    "clear_camera_follow",
    "process_camera_input",
    "shake_camera",
    "register_update_object",
    "unregister_update_object",
    "get_sprites_by_class",
    "set_scene",
    "set_scene_by_name",
    "restart_scene",
    "register_scene_factory",
    "get_current_scene",
    "audio_manager",
    "input",
    "events",
    "globalEvents",
    "pygame_events",
    "clock",
    "scene",
    "FPS",
    "frame_count",
    "time_since_start",
    "load_texture",
    "load_sound",
    # Debug / logging
    "enable_debug",
    "disable_debug",
    "toggle_debug",
    "debug_log",
    "debug_log_info",
    "debug_log_warning",
    "debug_log_error",
    "debug_log_custom",
    "net_log_to_overlay",
    "set_debug_logs_enabled",
    "set_debug_grid_enabled",
    "set_debug_log_anchor",
    "set_debug_grid",
    "set_debug_log_style",
    "set_debug_camera_style",
    "set_debug_log_file",
    "set_debug_log_palette",
    "set_debug_log_prefixes",
    "set_debug_log_stack_enabled",
    "set_debug_hud_style",
    "set_debug_hud_enabled",
    "set_debug_perf_enabled",
    "set_debug_perf_style",
    "get_perf_snapshot",
    "set_debug_camera_input",
    "set_debug_wheel_zoom",
    "set_console_log_enabled",
    "set_console_log_color_enabled",
    # Modules
    "utils",
    "readySprites",
    "readyScenes",
    # methods
    "init",
    "get_screen",
    "attach_surface",
    "run",
    "run_kivy",
    "run_kivy_hybrid",
    "create_kivy_widget",
    "update",
    "update_embedded",
    "quit_requested",
]

FPS: int = 60
WH: Vector2 = Vector2()
WH_C: Vector2 = Vector2()
screen: pygame.Surface | None = None
screen_rect: pygame.Rect | None = None
dt: float = 0.0
time_since_start: float = 0.0
pygame_events: List[pygame.event.Event] = []
clock: pygame.time.Clock | None = None
frame_count: int = 0

_context = GameContext.get()
clock = _context.clock
input: InputState = _context.input
events: EventBus = _context.event_bus
globalEvents = GlobalEvents()
scene = _context.scene_manager
audio_manager = AudioManager()
multiplayer_ctx: multiplayer.MultiplayerContext = None  # type: ignore[assignment]


def _sync_globals() -> None:
    """Синхронизирует глобальные переменные с текущим контекстом игры."""
    global WH, WH_C, VISIBLE_RECT, VISIBLE_WH, VISIBLE_WH_C
    global SAFE_RECT, SAFE_WH, SAFE_WH_C
    global screen, screen_rect, dt, pygame_events, clock, frame_count, FPS
    global time_since_start
    WH = _context.WH
    WH_C = _context.WH_C
    VISIBLE_RECT = _context.visible_rect.copy()
    VISIBLE_WH = Vector2(_context.visible_rect.size)
    VISIBLE_WH_C = Vector2(_context.visible_rect.center)
    SAFE_RECT = _context.safe_rect.copy()
    SAFE_WH = Vector2(_context.safe_rect.size)
    SAFE_WH_C = Vector2(_context.safe_rect.center)
    screen = _context.screen
    screen_rect = _context.screen_rect
    dt = _context.dt
    FPS = _context.fps
    time_since_start = _context.time_since_start
    pygame_events = _context.events
    clock = _context.clock
    frame_count = _context.frame_count


def get_context() -> GameContext:
    """Возвращает глобальный контекст игры.

    Returns:
        GameContext: Глобальный контекст игры.
    """
    return _context


def get_game() -> SpriteProGame:
    """Возвращает единственный экземпляр игрового контекста.

    Returns:
        SpriteProGame: Единственный экземпляр SpriteProGame.
    """
    return _context.game


def get_physics_world() -> PhysicsWorld:
    """Возвращает глобальный мир физики (создаётся с игрой, уже зарегистрирован в update).

    Returns:
        PhysicsWorld: Глобальный мир физики.
    """
    return get_game().physics_world


class _PhysicsProxy:
    """Прокси к глобальному PhysicsWorld. Использование: s.physics.add(body), s.physics.set_gravity(980)."""

    def _world(self) -> PhysicsWorld:
        return get_physics_world()

    def add(self, body: PhysicsBody) -> PhysicsWorld:
        """Добавляет динамическое тело в мир (гравитация, коллизии).

        Args:
            body: Тело для добавления (PhysicsBody).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().add(body)

    def add_static(self, body: PhysicsBody) -> PhysicsWorld:
        """Добавляет статическое тело (стена, пол).

        Args:
            body: Статическое тело (PhysicsBody).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().add_static(body)

    def add_kinematic(self, body: PhysicsBody) -> PhysicsWorld:
        """Добавляет кинематическое тело (движущаяся платформа).

        Args:
            body: Кинематическое тело (PhysicsBody).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().add_kinematic(body)

    def remove(self, body: PhysicsBody) -> PhysicsWorld:
        """Удаляет тело из мира.

        Args:
            body: Тело для удаления (PhysicsBody).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().remove(body)

    def set_gravity(self, gravity: float) -> PhysicsWorld:
        """Устанавливает гравитацию мира (пиксели/с²).

        Args:
            gravity: Ускорение по оси Y (float).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().set_gravity(gravity)

    def set_bounds(self, rect: pygame.Rect) -> PhysicsWorld:
        """Устанавливает границы мира для коллизий.

        Args:
            rect: Границы мира (pygame.Rect).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().set_bounds(rect)

    def add_constraint(self, constraint: object) -> PhysicsWorld:
        """Добавляет ограничение (объект с методом update(dt)), вызывается после шага физики.

        Args:
            constraint: Объект с методом update(dt).

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().add_constraint(constraint)

    def remove_constraint(self, constraint: object) -> PhysicsWorld:
        """Удаляет ограничение из мира.

        Args:
            constraint: Ограничение для удаления.

        Returns:
            PhysicsWorld: Глобальный мир физики (для цепочки вызовов).
        """
        return self._world().remove_constraint(constraint)

    def __getattr__(self, name: str):
        return getattr(get_physics_world(), name)


physics = _PhysicsProxy()


def register_sprite(sprite: pygame.sprite.Sprite) -> None:
    """Регистрирует спрайт в игровом контексте.

    Args:
        sprite: Спрайт для регистрации (pygame.sprite.Sprite).
    """
    _context.register_sprite(sprite)


def unregister_sprite(sprite: pygame.sprite.Sprite) -> None:
    """Отменяет регистрацию спрайта в игровом контексте.

    Args:
        sprite: Спрайт для отмены регистрации (pygame.sprite.Sprite).
    """
    _context.unregister_sprite(sprite)


def enable_sprite(sprite: pygame.sprite.Sprite) -> None:
    """Включает спрайт (устанавливает active=True и регистрирует).

    Args:
        sprite: Спрайт для включения (pygame.sprite.Sprite).
    """
    if hasattr(sprite, "active"):
        sprite.active = True
    _context.enable_sprite(sprite)


def disable_sprite(sprite: pygame.sprite.Sprite) -> None:
    """Отключает спрайт (устанавливает active=False и отменяет регистрацию).

    Args:
        sprite: Спрайт для отключения (pygame.sprite.Sprite).
    """
    if hasattr(sprite, "active"):
        sprite.active = False
    _context.disable_sprite(sprite)


def set_camera_position(x: float, y: float) -> None:
    """Устанавливает позицию камеры.

    Args:
        x: Позиция по оси X (float).
        y: Позиция по оси Y (float).
    """
    _context.camera.set_position(x, y)


def move_camera(dx: float, dy: float) -> None:
    """Перемещает камеру на указанное смещение.

    Args:
        dx: Смещение по оси X (float).
        dy: Смещение по оси Y (float).
    """
    _context.camera.move(dx, dy)


def get_camera_position() -> Vector2:
    """Получает текущую позицию камеры.

    Returns:
        Vector2: Копия позиции камеры.
    """
    return _context.camera.get_position()


def get_camera_zoom() -> float:
    """Получает текущий зум камеры.

    Returns:
        float: Значение зума (1.0 = без зума).
    """
    return _context.game.get_camera_zoom()


def set_camera_zoom(zoom: float) -> None:
    """Устанавливает зум камеры.

    Args:
        zoom: Значение зума от 0.1 до 5.0 (float).
    """
    _context.game.set_camera_zoom(zoom)


def zoom_camera(factor: float) -> None:
    """Увеличивает/уменьшает зум камеры.

    Args:
        factor: Множитель зума, например 1.1 для увеличения, 0.9 для уменьшения (float).
    """
    _context.game.zoom_camera(factor)


def set_camera_follow(
    target: pygame.sprite.Sprite | None,
    offset: Vector2 | tuple[float, float] = (0.0, 0.0),
) -> None:
    """Устанавливает цель для следования камеры.

    Args:
        target: Целевой спрайт для следования или None для отмены (pygame.sprite.Sprite | None).
        offset: Смещение камеры относительно цели. По умолчанию (0.0, 0.0) (Vector2 | tuple[float, float]).
    """
    _context.camera.follow(target, offset)


def clear_camera_follow() -> None:
    """Отменяет следование камеры за целью."""
    _context.camera.clear_follow()


def register_update_object(obj) -> None:
    """Регистрирует объект для автоматического обновления в spritePro.update().

    Объект должен иметь метод update(), который будет вызываться каждый кадр с dt.

    Args:
        obj: Объект с методом update() для обновления каждый кадр (TweenManager, Animation, Timer и т.д.).
    """
    _context.register_update_object(obj)


def unregister_update_object(obj) -> None:
    """Отменяет регистрацию объекта для автоматического обновления.

    Args:
        obj: Объект, ранее переданный в register_update_object.
    """
    _context.unregister_update_object(obj)


def get_sprites_by_class(sprite_class: type, active_only: bool = True) -> List:
    """Получает список всех спрайтов указанного класса.

    Args:
        sprite_class: Класс спрайтов для поиска (type).
        active_only: Если True, возвращает только активные спрайты. По умолчанию True (bool).

    Returns:
        List: Список спрайтов указанного класса.

    Example:
        >>> import spritePro as s
        >>> fountain_particles = s.get_sprites_by_class(FountainParticle)
        >>> all_sprites = s.get_sprites_by_class(s.Sprite, active_only=False)
    """
    return _context.get_sprites_by_class(sprite_class, active_only)


def process_camera_input(
    speed: float = 250.0,
    keys: dict | None = None,
    mouse_drag: bool = True,
    mouse_button: int = 1,
) -> Vector2:
    """Обрабатывает ввод с клавиатуры/мыши и смещает камеру.

    Поддерживает управление камерой с клавиатуры (стрелки или настраиваемые клавиши)
    и перетаскивание мышью.

    Args:
        speed: Скорость перемещения камеры в пикселях в секунду. По умолчанию 250.0 (float).
        keys: Словарь с настройками клавиш ("left", "right", "up", "down"). По умолчанию None (dict | None).
        mouse_drag: Включить управление камерой перетаскиванием мыши (bool).
        mouse_button: Номер кнопки мыши для перетаскивания (1=левая, 2=средняя, 3=правая) (int).

    Returns:
        Vector2: Новая позиция камеры после обработки ввода.
    """
    return _context.camera.process_input(
        _context.input,
        _context.dt,
        speed=speed,
        keys=keys,
        mouse_drag=mouse_drag,
        mouse_button=mouse_button,
    )


def shake_camera(strength: tuple[float, float] = (12, 12), duration: float = 0.35) -> None:
    """Запускает дрожание камеры с перезапуском.

    Args:
        strength: Амплитуда дрожания (dx, dy). По умолчанию (12, 12) (tuple[float, float]).
        duration: Длительность в секундах. По умолчанию 0.35 (float).
    """
    _context.game.shake_camera(strength=strength, duration=duration)


def enable_debug(enabled: bool = True) -> None:
    """Включает или выключает debug overlay.

    Args:
        enabled: Включить overlay. По умолчанию True (bool).
    """
    _context.game.enable_debug(enabled)


def disable_debug() -> None:
    """Выключает debug overlay."""
    _context.game.disable_debug()


def toggle_debug() -> None:
    """Переключает debug overlay."""
    _context.game.toggle_debug()


def set_debug_logs_enabled(enabled: bool = True) -> None:
    """Включает/выключает вывод debug логов."""
    _context.game.set_debug_logs_enabled(enabled)


def set_debug_grid_enabled(enabled: bool = True) -> None:
    """Включает/выключает debug сетку."""
    _context.game.set_debug_grid_enabled(enabled)


def set_debug_log_anchor(anchor: str) -> None:
    """Задает угол вывода логов: top_left, top_right, bottom_left, bottom_right."""
    _context.game.set_debug_log_anchor(anchor)


def set_debug_grid(
    size: int | None = None,
    color: tuple[int, int, int] | None = None,
    alpha: int | None = None,
    label_every: int | None = None,
    label_color: tuple[int, int, int] | None = None,
    labels_enabled: bool | None = None,
    label_limit: int | None = None,
    label_font_size: int | None = None,
    on_top: bool | None = None,
) -> None:
    """Настраивает параметры debug-сетки."""
    _context.game.set_debug_grid(
        size=size,
        color=color,
        alpha=alpha,
        label_every=label_every,
        label_color=label_color,
        labels_enabled=labels_enabled,
        label_limit=label_limit,
        label_font_size=label_font_size,
        on_top=on_top,
    )


def set_debug_log_style(
    font_size: int | None = None,
    line_height: int | None = None,
    padding: int | None = None,
    max_lines: int | None = None,
    anchor: str | None = None,
) -> None:
    """Настраивает стиль логов debug overlay."""
    _context.game.set_debug_log_style(
        font_size=font_size,
        line_height=line_height,
        padding=padding,
        max_lines=max_lines,
        anchor=anchor,
    )


def set_debug_camera_style(
    color: tuple[int, int, int] | None = None,
    font_size: int | None = None,
) -> None:
    """Настраивает стиль отображения камеры."""
    _context.game.set_debug_camera_style(color=color, font_size=font_size)


def set_debug_log_file(
    enabled: bool | None = None,
    path: str | None = None,
) -> None:
    """Настраивает запись debug логов в файл."""
    _context.game.set_debug_log_file(enabled=enabled, path=path)


def set_debug_log_stack_enabled(enabled: bool = True) -> None:
    """Включает или выключает добавление стека вызова в лог."""
    _context.game.set_debug_log_stack_enabled(enabled)


def set_console_log_enabled(enabled: bool = True) -> None:
    """Включает или выключает вывод логов в консоль."""
    _context.game.set_console_log_enabled(enabled)


def set_console_log_color_enabled(enabled: bool = True) -> None:
    """Включает или выключает цветной вывод логов в консоль."""
    _context.game.set_console_log_color_enabled(enabled)


def set_debug_hud_style(
    font_size: int | None = None,
    color: tuple[int, int, int] | None = None,
    padding: int | None = None,
    anchor: str | None = None,
    on_top: bool | None = None,
) -> None:
    """Настраивает стиль HUD с FPS и координатами камеры."""
    _context.game.set_debug_hud_style(
        font_size=font_size,
        color=color,
        padding=padding,
        anchor=anchor,
        on_top=on_top,
    )


def set_debug_hud_enabled(
    show_fps: bool | None = None,
    show_camera: bool | None = None,
) -> None:
    """Включает/выключает элементы HUD."""
    _context.game.set_debug_hud_enabled(show_fps=show_fps, show_camera=show_camera)


def set_debug_perf_enabled(enabled: bool = True) -> None:
    """Включает или выключает встроенный профайлер стадий кадра."""
    _context.game.set_debug_perf_enabled(enabled)


def set_debug_perf_style(
    *,
    update_interval: float | None = None,
    show_breakdown: bool | None = None,
    show_counts: bool | None = None,
    warn_ms: float | None = None,
    hot_ms: float | None = None,
) -> None:
    """Настраивает отображение встроенного профайлера."""
    _context.game.set_debug_perf_style(
        update_interval=update_interval,
        show_breakdown=show_breakdown,
        show_counts=show_counts,
        warn_ms=warn_ms,
        hot_ms=hot_ms,
    )


def get_perf_snapshot():
    """Возвращает последнее агрегированное окно метрик производительности."""
    return _context.game.get_perf_snapshot()


def set_debug_camera_input(mouse_button: int | None = 3) -> None:
    """Задает кнопку мыши для управления камерой в debug."""
    _context.game.set_debug_camera_input(mouse_button)


def set_debug_wheel_zoom(enabled: bool = True) -> None:
    """Включает или отключает зум колёсиком мыши в debug-режиме. По умолчанию True."""
    _context.game.set_debug_wheel_zoom(enabled)


def set_debug_log_palette(
    info: tuple[int, int, int] | None = None,
    warning: tuple[int, int, int] | None = None,
    error: tuple[int, int, int] | None = None,
) -> None:
    """Задает цвета для типов логов."""
    _context.game.set_debug_log_palette(info=info, warning=warning, error=error)


def set_debug_log_prefixes(
    info: str | None = None,
    warning: str | None = None,
    error: str | None = None,
) -> None:
    """Задает префиксы для типов логов."""
    _context.game.set_debug_log_prefixes(info=info, warning=warning, error=error)


def debug_log(
    text: str,
    color: tuple[int, int, int] | None = None,
    ttl: float | None = None,
) -> None:
    """Добавляет строку в debug логи."""
    _context.game.add_debug_log(text, color=color, ttl=ttl, level="info")


def debug_log_info(
    text: str,
    ttl: float | None = None,
    color: tuple[int, int, int] | None = None,
) -> None:
    """Добавляет информационный лог.

    Если color не задан, используется цвет из палитры.
    """
    if color is None:
        _context.game.debug_log_info(text, ttl=ttl)
        return
    _context.game.add_debug_log(text, color=color, ttl=ttl, level="info")


def debug_log_warning(
    text: str,
    ttl: float | None = None,
    color: tuple[int, int, int] | None = None,
) -> None:
    """Добавляет предупреждение.

    Если color не задан, используется цвет из палитры.
    """
    if color is None:
        _context.game.debug_log_warning(text, ttl=ttl)
        return
    _context.game.add_debug_log(text, color=color, ttl=ttl, level="warning")


def debug_log_error(
    text: str,
    ttl: float | None = None,
    color: tuple[int, int, int] | None = None,
) -> None:
    """Добавляет лог об ошибке.

    Если color не задан, используется цвет из палитры.
    """
    if color is None:
        _context.game.debug_log_error(text, ttl=ttl)
        return
    _context.game.add_debug_log(text, color=color, ttl=ttl, level="error")


def debug_log_custom(
    prefix: str,
    text: str,
    color: tuple[int, int, int],
    ttl: float | None = None,
) -> None:
    """Добавляет пользовательский лог с префиксом и цветом."""
    _context.game.debug_log_custom(prefix, text, color=color, ttl=ttl)


def net_log_to_overlay(text: str, level: str = "info") -> None:
    """Добавляет сетевой лог в debug overlay, если игра уже создана.

    Вызывается из networking при _net_log(); до создания окна не делает ничего.
    """
    if getattr(_context, "game", None) is None:
        return
    _context.game.add_debug_log(text, level=level, ttl=6.0)


def init():
    """Инициализирует pygame и его модули.

    Инициализирует основной модуль pygame, модуль шрифтов и модуль звука.
    Вызывается автоматически при импорте модуля.
    """
    _context.init_pygame()


def _parse_size_override(raw_value: str | None) -> tuple[int, int] | None:
    if not raw_value:
        return None
    normalized = raw_value.lower().replace(" ", "")
    separator = "x" if "x" in normalized else ","
    if separator not in normalized:
        return None
    try:
        width_str, height_str = normalized.split(separator, 1)
        width = max(1, int(width_str))
        height = max(1, int(height_str))
    except ValueError:
        return None
    return width, height


def _resolve_screen_options(
    size: tuple[int, int],
    title: str,
) -> tuple[tuple[int, int], str]:
    size_override = _parse_size_override(os.environ.get("SPRITEPRO_WINDOW_SIZE"))
    if size_override is not None:
        size = size_override
    title_suffix = os.environ.get("SPRITEPRO_TITLE_SUFFIX", "").strip()
    if title_suffix:
        title = f"{title} {title_suffix}"
    return size, title


def _resolve_run_options(
    size: tuple[int, int],
    title: str,
    platform: str,
) -> tuple[tuple[int, int], str, str]:
    size, title = _resolve_screen_options(size, title)
    platform_override = os.environ.get("SPRITEPRO_PLATFORM")
    if platform_override:
        platform = platform_override
    return size, title, platform


def _extract_platform_args(
    argv: list[str],
    default_platform: str,
) -> tuple[str, list[str]]:
    platform = default_platform.strip().lower() or "pygame"
    filtered: list[str] = []
    for arg in argv:
        if arg == "--kivy":
            platform = "kivy"
            continue
        if arg == "--pygame":
            platform = "pygame"
            continue
        filtered.append(arg)
    return platform, filtered


def get_screen(
    size: tuple[int, int] = (800, 600),
    title: str = "Игра",
    icon: str = None,
    reference_size: tuple[int, int] | None = None,
    resizable: bool = False,
) -> pygame.Surface:
    """Инициализирует экран игры.

    Создает окно игры с указанными параметрами и инициализирует глобальные переменные.

    Args:
        size (tuple[int, int], optional): Размер экрана (ширина, высота). По умолчанию (800, 600).
        title (str, optional): Заголовок окна. По умолчанию "Игра".
        icon (str, optional): Путь к файлу иконки окна. По умолчанию None.
        reference_size (tuple[int, int] | None, optional): Виртуальное разрешение,
            в котором живут `s.WH`, `s.WH_C`, камера и координаты ввода.
        resizable (bool, optional): Разрешить ли пользователю менять размер desktop-окна.

    Returns:
        pygame.Surface: Поверхность экрана игры.
    """
    size, title = _resolve_screen_options(size, title)
    result = _context.get_screen(
        size=size,
        title=title,
        icon=icon,
        reference_size=reference_size,
        resizable=resizable,
    )
    _sync_globals()
    return result


def attach_surface(
    surface: pygame.Surface,
    reference_size: tuple[int, int] | None = None,
) -> pygame.Surface:
    """Подключает внешнюю поверхность рендера вместо окна pygame."""
    result = _context.attach_surface(surface, reference_size=reference_size)
    _sync_globals()
    return result


_RUN_MULTIPLAYER_ENTRY = "__spritepro_run_multiplayer_entry__"


def _call_with_supported_args(func: Callable[..., object], *args: object) -> object:
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return func(*args)

    parameters = list(signature.parameters.values())
    if any(parameter.kind == inspect.Parameter.VAR_POSITIONAL for parameter in parameters):
        return func(*args)

    positional_parameters = [
        parameter
        for parameter in parameters
        if parameter.kind
        in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    call_count = min(len(positional_parameters), len(args))
    required_count = sum(
        1 for parameter in positional_parameters if parameter.default is inspect.Parameter.empty
    )
    if required_count > call_count:
        raise TypeError(
            f"{getattr(func, '__name__', repr(func))} requires {required_count} positional args, "
            f"but only {call_count} are supported by SpritePro."
        )
    return func(*args[:call_count])


def _resolve_scene_value(scene, *scene_args: object):
    if scene is None:
        return None
    if isinstance(scene, Scene):
        return scene
    if isinstance(scene, type) and issubclass(scene, Scene):
        return _call_with_supported_args(scene, *scene_args)
    if callable(scene):
        resolved = _call_with_supported_args(scene, *scene_args)
        if resolved is None or isinstance(resolved, Scene):
            return resolved
        raise TypeError("scene factory must return Scene or None")
    raise TypeError("scene must be Scene instance, Scene class, or callable returning Scene")


def _run_bootstrap(
    setup: Callable[[], object] | None = None,
    scene: Scene | type[Scene] | Callable[[], Scene | None] | None = None,
    *bootstrap_args: object,
) -> None:
    # Auto-register scene class as a factory so restart_scene() works
    if isinstance(scene, type) and issubclass(scene, Scene):
        scene_name = scene.__name__
        _context.scene_manager.register_scene_factory(scene_name, lambda: scene())
        resolved_scene = _resolve_scene_value(scene, *bootstrap_args)
        if resolved_scene is not None:
            resolved_scene.name = scene_name
            set_scene(resolved_scene)
    else:
        resolved_scene = _resolve_scene_value(scene, *bootstrap_args)
        if resolved_scene is not None:
            set_scene(resolved_scene)
    if setup is None:
        return
    setup_result = _call_with_supported_args(setup, *bootstrap_args)
    if isinstance(setup_result, Scene):
        set_scene(setup_result)


def _emit_resize_event(force: bool = True) -> None:
    _sync_globals()
    _context.dispatch_resize_event(force=force)


async def _web_frame_loop(
    frame: Callable[[], object], fps: int, should_stop: Callable[[], bool] | None = None
) -> None:
    """Веб-цикл (s.run() и main.py из web_build): кадр, затем уступки браузеру до слота следующего кадра.

    Одна уступка (asyncio.sleep(0)) — один кадр экрана, поэтому кадр fps дожидается уступками. Слоты идут
    расписанием (`next_due += 1/fps`), а не «кадр от начала»: обновления экрана грубые, и отсчёт от начала
    кадра с допуском давал, например, 38 кадров вместо 30 на 75 Гц. Расписание держит средний fps и при
    частоте экрана, не кратной fps; отставание больше кадра — расписание заново. Пока цикл идёт, update()
    не передаёт fps в clock.tick: в pygbag тот ждёт кадр вхолостую (поток занят на 100 %, кадров меньше).
    fps <= 0 — без ограничения, по кадру браузера."""
    import asyncio

    budget = 1.0 / fps if fps and fps > 0 else 0.0
    next_due = 0.0
    _context._web_paced = True
    try:
        while should_stop is None or not should_stop():
            frame()
            await asyncio.sleep(0)
            if not budget:
                continue
            now = time.perf_counter()
            if next_due and now - next_due <= budget:
                while now < next_due - _WEB_FRAME_EARLY:
                    await asyncio.sleep(0)
                    now = time.perf_counter()
                next_due += budget
            else:
                next_due = now + budget
    finally:
        _context._web_paced = False


_WEB_FRAME_EARLY = 0.002  # кадр может начаться чуть раньше своего слота: обновления экрана грубые


def run(
    setup: Callable[[], object] | None = None,
    *,
    scene: Scene | type[Scene] | Callable[[], Scene | None] | None = None,
    size: tuple[int, int] = (800, 600),
    reference_size: tuple[int, int] | None = None,
    resizable: bool = False,
    title: str = "Игра",
    icon: str | None = None,
    fps: int = 60,
    fill_color: tuple[int, int, int] | None = None,
    platform: str = "pygame",
    multiplayer: bool = False,
    multiplayer_argv: list[str] | None = None,
    multiplayer_entry: Callable[..., object] | str | None = None,
    multiplayer_host: str = "127.0.0.1",
    multiplayer_port: int = 5050,
    multiplayer_clients: int = 2,
    multiplayer_server_tick_rate: int = 30,
    multiplayer_net_debug: bool = False,
    multiplayer_client_spawn_delay: float = 0.0,
    multiplayer_use_lobby: bool = False,
) -> object | None:
    """Запускает SpritePro-игру в pygame или Kivy без ручного цикла.

    В браузере (pygbag/wasm, sys.platform == "emscripten") возвращает awaitable
    (Task или корутину) вместо блокирующего цикла — рекомендуется `await s.run(...)`;
    без await игра всё равно запустится, если event loop уже работает.
    Multiplayer в браузере не поддерживается (нет TCP-сокетов) и даёт RuntimeError.

    Args:
        setup: Функция инициализации игры. Можно создавать спрайты, регистрировать сцены
            или вернуть Scene для автоматического set_scene().
        scene: Scene, класс Scene или фабрика сцены. Удобно для типового запуска.
        size: Размер окна desktop-превью.
        reference_size: Виртуальное разрешение рендера. Например `(1920, 1080)`,
            если вы хотите маленькое окно превью, но игровую логику и layout как
            для full HD.
        resizable: Разрешить ли пользователю менять размер desktop-окна в pygame-режиме.
        title: Заголовок окна.
        icon: Иконка desktop-окна.
        fps: Целевой FPS.
        fill_color: Цвет очистки кадра.
        platform: "pygame" или "kivy".
        multiplayer: Если True, `s.run(...)` становится точкой входа и для сетевого режима.
            Тогда можно использовать те же terminal-аргументы `--quick`, `--server`,
            `--host_mode`, `--host`, `--port`, `--clients`.
        multiplayer_argv: Явный список argv для multiplayer runner. Если None,
            берётся `sys.argv[1:]`.
        multiplayer_entry: Своя entry-функция для `s.networking.run(...)`.
            Если не задана, SpritePro автоматически создаёт внутреннюю entry-функцию
            и передаёт в `scene`/`setup` объекты `net` и `role`, если их сигнатура это поддерживает.
        multiplayer_host: IP сервера.
        multiplayer_port: Порт сервера.
        multiplayer_clients: Общее число окон для `--quick` (host + clients).
        multiplayer_server_tick_rate: Тикрейт сервера в режиме `--server`.
        multiplayer_net_debug: Включить сетевой debug.
        multiplayer_client_spawn_delay: Задержка запуска клиентов в `--quick`.
        multiplayer_use_lobby: Запуск через готовое лобби вместо quick/server/client flow.
    """
    argv = list(multiplayer_argv) if multiplayer_argv is not None else list(sys.argv[1:])
    platform, filtered_multiplayer_argv = _extract_platform_args(argv, platform)
    size, title, platform = _resolve_run_options(size, title, platform)

    if multiplayer and sys.platform == "emscripten":
        raise RuntimeError(
            "s.run(multiplayer=True) не работает в браузере: WebAssembly не поддерживает "
            "TCP-сокеты. Соберите desktop-версию или уберите multiplayer для web-сборки."
        )

    if multiplayer:
        from . import networking as _networking

        if multiplayer_entry is None:

            def _generated_multiplayer_entry(net, role) -> None:
                def _wrapped_setup():
                    if setup is None:
                        return None
                    return _call_with_supported_args(setup, net, role)

                def _wrapped_scene():
                    return _resolve_scene_value(scene, net, role)

                run(
                    _wrapped_setup if setup is not None else None,
                    scene=_wrapped_scene if scene is not None else None,
                    size=size,
                    reference_size=reference_size,
                    resizable=resizable,
                    title=title,
                    icon=icon,
                    fps=fps,
                    fill_color=fill_color,
                    platform=platform,
                )

            entry_callable: Callable[..., object] = _generated_multiplayer_entry
            entry_name = _RUN_MULTIPLAYER_ENTRY
        elif isinstance(multiplayer_entry, str):
            entry_callable = None  # type: ignore[assignment]
            entry_name = multiplayer_entry
        else:
            entry_callable = multiplayer_entry
            entry_name = _RUN_MULTIPLAYER_ENTRY

        if entry_callable is not None:
            main_module = sys.modules.get("__main__")
            if main_module is None:
                raise RuntimeError(
                    "Не удалось определить __main__ для регистрации multiplayer entry."
                )
            setattr(main_module, _RUN_MULTIPLAYER_ENTRY, entry_callable)

        os.environ["SPRITEPRO_PLATFORM"] = platform
        # Передаём размер окна в лобби через env, чтобы Kivy/pygame-лобби
        # могли совпадать по size с основной игрой.
        try:
            os.environ["SPRITEPRO_LOBBY_SIZE"] = f"{int(size[0])},{int(size[1])}"
        except Exception:
            pass
        _networking.run(
            argv=filtered_multiplayer_argv,
            entry=entry_name,
            host=multiplayer_host,
            port=multiplayer_port,
            clients=multiplayer_clients,
            server_tick_rate=multiplayer_server_tick_rate,
            net_debug=multiplayer_net_debug,
            client_spawn_delay=multiplayer_client_spawn_delay,
            use_lobby=multiplayer_use_lobby,
        )
        return

    platform_normalized = platform.lower().strip()
    if platform_normalized in {"pygame", "desktop"}:
        get_screen(
            size=size,
            title=title,
            icon=icon,
            reference_size=reference_size,
            resizable=resizable,
        )
        _run_bootstrap(setup, scene)
        _emit_resize_event(force=True)
        if sys.platform == "emscripten":
            # Web (pygbag/wasm): блокирующий while True заморозил бы вкладку браузера —
            # цикл обязан кооперативно уступать через await asyncio.sleep(0) каждый кадр.
            # Возвращаем awaitable; если event loop уже запущен (стандартный случай под
            # pygbag), игра дополнительно планируется как task — заработает даже если
            # вызывающий код забыл сделать `await s.run(...)`.
            import asyncio

            async def _run_web() -> None:
                # Темп fps держим уступками браузеру, а не tick(fps): см. _web_frame_loop.
                await _web_frame_loop(lambda: update(fps=fps, fill_color=fill_color), fps)

            coro = _run_web()
            try:
                return asyncio.get_running_loop().create_task(coro)
            except RuntimeError:
                return coro
        # Avoid blocking inside nested run calls if we already have an event loop going
        # In pygame, this is fine because we'll just process nested events.
        while True:
            update(fps=fps, fill_color=fill_color)
    elif platform_normalized == "kivy":
        if os.environ.get("SPRITEPRO_IN_KIVY_APP") == "1":
            _run_bootstrap(setup, scene)
            _emit_resize_event(force=True)
            return

        kivy_error: str | None = None
        try:
            from .mobile import run_kivy_app
            from kivy.core.window import Window as _kivy_window

            if _kivy_window is None:
                kivy_error = "kivy Window недоступен (headless-окружение или нет дисплея)"
        except Exception as exc:
            kivy_error = str(exc)

        if kivy_error is not None:
            logging.getLogger("spritePro").warning(
                "platform='kivy' недоступна (%s) — запускаю на pygame", kivy_error
            )
            return run(
                setup,
                scene=scene,
                size=size,
                reference_size=reference_size,
                title=title,
                icon=icon,
                fps=fps,
                fill_color=fill_color,
                resizable=resizable,
                platform="pygame",
            )

        def bootstrap() -> None:
            _run_bootstrap(setup, scene)
            _emit_resize_event(force=True)

        run_kivy_app(
            bootstrap,
            title=title,
            fps=fps,
            fill_color=fill_color if fill_color is not None else (0, 0, 0),
            window_size=size,
            reference_size=reference_size,
        )
    else:
        raise ValueError("platform must be 'pygame' or 'kivy'")


def run_kivy(
    setup: Callable[[], object] | None = None,
    *,
    scene: Scene | type[Scene] | Callable[[], Scene | None] | None = None,
    size: tuple[int, int] = (800, 600),
    reference_size: tuple[int, int] | None = None,
    title: str = "Игра",
    fps: int = 60,
    fill_color: tuple[int, int, int] | None = None,
) -> None:
    """Короткий алиас для run(..., platform="kivy")."""
    run(
        setup,
        scene=scene,
        size=size,
        reference_size=reference_size,
        title=title,
        fps=fps,
        fill_color=fill_color,
        platform="kivy",
    )


def create_kivy_widget(
    setup: Callable[[], object] | None = None,
    *,
    scene: Scene | type[Scene] | Callable[[], Scene | None] | None = None,
    reference_size: tuple[int, int] | None = None,
    fps: int = 60,
    fill_color: tuple[int, int, int] | None = None,
    **widget_kwargs,
):
    """Создаёт SpritePro как обычный Kivy Widget для hybrid-интерфейсов.

    Подходит для сценария "Kivy UI вокруг игры": меню, верхняя панель,
    кнопка назад и отдельная игровая область в layout.
    """
    from .mobile import create_kivy_widget as _create_kivy_widget_impl

    def bootstrap() -> None:
        _run_bootstrap(setup, scene)
        _emit_resize_event(force=True)

    return _create_kivy_widget_impl(
        bootstrap,
        reference_size=reference_size,
        fps=fps,
        fill_color=fill_color if fill_color is not None else (0, 0, 0),
        **widget_kwargs,
    )


def run_kivy_hybrid(
    setup: Callable[[], object] | None = None,
    *,
    scene: Scene | type[Scene] | Callable[[], Scene | None] | None = None,
    root_builder: Callable[[object], object],
    size: tuple[int, int] = (800, 600),
    reference_size: tuple[int, int] | None = None,
    title: str = "Игра",
    fps: int = 60,
    fill_color: tuple[int, int, int] | None = None,
    **widget_kwargs,
) -> None:
    """Запускает Kivy-приложение с внешним UI и встроенной игрой SpritePro."""
    from .mobile import run_kivy_app

    def bootstrap() -> None:
        _run_bootstrap(setup, scene)
        _emit_resize_event(force=True)

    run_kivy_app(
        bootstrap,
        title=title,
        fps=fps,
        fill_color=fill_color if fill_color is not None else (0, 0, 0),
        window_size=size,
        reference_size=reference_size,
        root_builder=root_builder,
        widget_kwargs=widget_kwargs,
    )


def update(
    fps: int = -1,
    fill_color: tuple[int, int, int] = None,
    update_display: bool = True,
    *update_objects,
) -> None:
    """Обновляет экран и события игры.

    Обновляет отображение, обрабатывает события, вычисляет delta time и обновляет игровой контекст.
    Должна вызываться каждый кадр в игровом цикле.

    Args:
        fps (int, optional): Целевое количество кадров в секунду. Если -1,
            используется текущее значение из контекста. По умолчанию 60.
        fill_color (tuple[int, int, int], optional): Цвет заливки экрана (R, G, B). Если None, экран не заливается. По умолчанию None.
        update_display (bool, optional): Обновлять ли экран. По умолчанию True. Оставлено для обратной совместимости.
        *update_objects: Объекты для автоматического обновления (TweenManager, Animation, Timer и т.д.).
    """
    _context.update(fps, fill_color, update_display, *update_objects)
    _sync_globals()


def update_embedded(
    fps: int = -1,
    fill_color: tuple[int, int, int] = None,
    events: List[pygame.event.Event] | None = None,
    *update_objects,
) -> None:
    """Обновляет игру на внешней поверхности без вызова pygame.display.update()."""
    _context.update_embedded(fps, fill_color, events, *update_objects)
    _sync_globals()


def quit_requested() -> bool:
    """True, если было запрошено закрытие окна (событие QUIT). В цикле выходите: if s.quit_requested(): break."""
    return _context.quit_requested()


def set_scene(scene: Scene | None) -> None:
    """Устанавливает текущую сцену."""
    _context.scene_manager.set_scene(scene, _context)


def set_scene_by_name(name: str, recreate: bool = False) -> None:
    """Устанавливает сцену по имени (можно пересоздать)."""
    _context.scene_manager.set_scene_by_name(name, _context, recreate=recreate)


def restart_scene(name: str | None = None) -> None:
    """Перезапускает сцену по имени или текущую сцену."""
    if name is None:
        _context.scene_manager.restart_current(_context)
    else:
        _context.scene_manager.restart_by_name(name, _context)


def register_scene_factory(name: str, factory) -> None:
    """Регистрирует фабрику для пересоздания сцены."""
    _context.scene_manager.register_scene_factory(name, factory)


def get_current_scene() -> Scene | None:
    """Возвращает текущую активную сцену."""
    return _context.scene_manager.current_scene


def load_texture(path: str):
    """Загрузить текстуру через кэш ресурсов."""
    return resource_cache.load_texture(path)


def load_sound(name: str, path: str):
    """Загрузить звук через кэш ресурсов и зарегистрировать в AudioManager."""
    sound = resource_cache.load_sound(path)
    if sound is None:
        return audio_manager.load_sound(name, path)
    audio_manager.sounds[name] = sound
    return Sound(audio_manager, name)


init()
