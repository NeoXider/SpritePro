import logging
from typing import Tuple, Optional, Union, Sequence, List, TYPE_CHECKING
import pygame
from pygame.math import Vector2

import spritePro
from .resources import resource_cache
from .angle_utils import angle_to_point
from .constants import Anchor
from .components.tween import TweenHandle, Ease
from .tween_presets import (
    tween_position,
    tween_move_by,
    tween_scale,
    tween_scale_by,
    tween_rotate,
    tween_rotate_by,
    tween_color,
    tween_alpha,
    tween_fade_in,
    tween_fade_out,
    tween_size,
    tween_punch_scale,
    tween_shake_position,
    tween_shake_rotation,
    tween_bezier,
)

if TYPE_CHECKING:
    from .scenes import Scene

_log = logging.getLogger("spritePro.sprite")

SpriteSceneInput = Union["Scene", str, None]


VectorInput = Union[Vector2, Sequence[Union[int, float]]]


def _coerce_vector2(value: Optional[VectorInput], default: Tuple[float, float]) -> Vector2:
    """Приводит входное значение к Vector2 с запасным значением."""
    if value is None:
        value = default
    if isinstance(value, Vector2):
        return Vector2(value.x, value.y)
    if isinstance(value, (str, bytes)):
        raise TypeError(f"Expected 2D coordinate, got {type(value)!r}")
    try:
        x, y = value[:2]  # type: ignore[index]
    except (TypeError, ValueError, IndexError):
        raise TypeError(f"Expected 2D coordinate, got {type(value)!r}") from None
    return Vector2(float(x), float(y))


def _vector2_to_int_tuple(vec: Vector2) -> Tuple[int, int]:
    """Преобразует Vector2 в кортеж целых чисел."""
    return int(vec.x), int(vec.y)


class Sprite(pygame.sprite.Sprite):
    """Базовый класс спрайта с поддержкой движения, анимации и визуальных эффектов.

    Расширяет pygame.sprite.Sprite дополнительным функционалом для:
    - Управления движением и скоростью
    - Вращения и масштабирования
    - Прозрачности и цветовой тонировки
    - Управления состоянием
    - Обнаружения коллизий
    - Ограничений движения
    - Иерархии спрайтов (родитель-потомок)
    - Работы с камерой и экранным пространством

    Attributes:
        auto_flip (bool): Автоматически переворачивать спрайт горизонтально при движении влево/вправо.
        stop_threshold (float): Порог расстояния для остановки движения.
        color (Tuple[int, int, int]): Текущий цветовой оттенок спрайта.
        active (bool): Активен ли спрайт и должен ли отрисовываться.
        velocity (Vector2): Вектор скорости спрайта.
        speed (float): Базовая скорость движения спрайта.
        state (str): Текущее состояние спрайта.
        states (set): Множество доступных состояний.
        angle (float): Угол поворота спрайта в градусах.
        scale (float): Масштаб спрайта.
        alpha (int): Прозрачность спрайта (0-255).
        sorting_order (int | None): Порядок отрисовки (слой).
        parent (Sprite | None): Родительский спрайт.
        children (List[Sprite]): Список дочерних спрайтов.
    """

    auto_flip: bool = True
    stop_threshold: float = 1.0

    def __init__(
        self,
        sprite: str = "",
        size: VectorInput = (50, 50),
        pos: VectorInput = (0, 0),
        speed: float = 0,
        sorting_order: int | None = None,
        anchor: str | Anchor = Anchor.CENTER,
        scene: "SpriteSceneInput" = None,
        auto_register: bool = True,
    ):
        """Инициализирует новый экземпляр спрайта.

        Args:
            sprite (str): Путь к изображению спрайта или имя ресурса.
            size (VectorInput, optional): Размеры спрайта (ширина, высота). По умолчанию (50, 50).
            pos (VectorInput, optional): Начальная позиция (x, y). По умолчанию (0, 0).
            speed (float, optional): Скорость движения. По умолчанию 0.
            sorting_order (int | None, optional): Порядок отрисовки (слой). По умолчанию None.
            anchor (str | Anchor, optional): Якорь для позиционирования. По умолчанию Anchor.CENTER.
            auto_register (bool, optional): Регистрировать ли спрайт в игровом контексте. По умолчанию True.
                При False спрайт нужно отрисовывать вручную.
        """
        super().__init__()
        self.size_vector = _coerce_vector2(size, (50, 50))
        self.size = _vector2_to_int_tuple(self.size_vector)
        self.start_pos_vector = _coerce_vector2(pos, (0, 0))
        self.start_pos = _vector2_to_int_tuple(self.start_pos_vector)
        self.velocity = pygame.math.Vector2(0, 0)
        # Дробный остаток перемещения по velocity (rect целочисленный,
        # без аккумулятора скорость < 1 px/кадр терялась бы полностью)
        self._vel_carry = pygame.math.Vector2(0, 0)
        self.speed = speed
        self._active = True
        self._active_self = True
        self._game_registered = False
        self.screen_space = False
        self.parent: Optional["Sprite"] = None
        self.children: List["Sprite"] = []
        self.local_offset = Vector2()
        self.flipped_h = False
        self.flipped_v = False
        self.update_mask = False
        self._mask_dirty = True
        self._transform_dirty = True
        self._color_dirty = True
        self._color = (255, 255, 255)
        self._shape_fill_color = None
        self._angle = 0
        self._scale = 1.0
        self._alpha = 255
        self.state = "idle"
        self.states = {"idle", "moving", "hit", "attacking", "dead"}
        self.anchor_key = Anchor.CENTER
        self.scene = scene
        # Drawing order (layer) similar to Unity's sortingOrder
        self.sorting_order: Optional[int] = (
            int(sorting_order) if sorting_order is not None else None
        )
        self.collision_targets = None
        self._transformed_image = None
        self.mask = None
        self._active_tweens: List[object] = []
        self._zoom_cache_zoom: float | None = None
        self._zoom_cache_image: pygame.Surface | None = None
        self._zoom_cache_size: Tuple[int, int] | None = None
        self._zoom_cache_surface: pygame.Surface | None = None

        self.set_image(sprite, self.size_vector)
        self.set_position(self.start_pos, anchor=anchor)
        if auto_register:
            spritePro.register_sprite(self)
            if self.sorting_order is not None:
                try:
                    spritePro.get_game().set_sprite_layer(self, int(self.sorting_order))
                except Exception:
                    _log.warning("set_sprite_layer failed in Sprite.__init__", exc_info=True)
            self._game_registered = True

    @property
    def scale(self) -> float:
        """Масштаб спрайта.

        Returns:
            float: Текущий масштаб спрайта (1.0 = оригинальный размер).
        """
        return self._scale

    @scale.setter
    def scale(self, value: float):
        """Устанавливает масштаб спрайта.

        Args:
            value (float): Новый масштаб (1.0 = оригинальный размер).
        """
        if self._scale != value:
            self._scale = value
            self._transform_dirty = True

    def get_scale(self) -> float:
        """Получает текущий масштаб спрайта.

        Returns:
            float: Текущий масштаб спрайта.
        """
        return self.scale

    def set_scale(self, value: float) -> "Sprite":
        """Устанавливает масштаб спрайта.

        Args:
            value (float): Новый масштаб спрайта.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.scale = value
        return self

    @property
    def angle(self) -> float:
        """Угол поворота спрайта в градусах.

        Returns:
            float: Текущий угол поворота в градусах.
        """
        return self._angle

    @angle.setter
    def angle(self, value: float):
        """Устанавливает угол поворота спрайта.

        Args:
            value (float): Новый угол поворота в градусах.
        """
        if self._angle != value:
            self._angle = value
            self._transform_dirty = True

    def get_angle(self) -> float:
        """Получает текущий угол поворота спрайта.

        Returns:
            float: Текущий угол поворота в градусах.
        """
        return self.angle

    def set_angle(self, value: float) -> "Sprite":
        """Устанавливает угол поворота спрайта.

        Args:
            value (float): Новый угол поворота в градусах.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.angle = value
        return self

    def rotate_to(self, value: float) -> "Sprite":
        """Поворачивает спрайт к указанному углу.

        Args:
            value (float): Целевой угол поворота в градусах.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.set_angle(value)
        return self

    def look_at(self, target: "SpriteSceneInput", offset: float = 0.0) -> "Sprite":
        """Поворачивает спрайт в сторону цели.

        Args:
            target (SpriteSceneInput): Целевой спрайт или позиция (x, y).
            offset (float, optional): Дополнительный угол в градусах.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        origin = self.get_world_position()
        if hasattr(target, "get_world_position"):
            target_pos = target.get_world_position()
        elif hasattr(target, "rect"):
            target_pos = Vector2(target.rect.center)
        else:
            target_pos = _coerce_vector2(target, origin)
        angle = angle_to_point(origin, target_pos, offset=offset)
        self.rotate_to(angle)
        return self

    @property
    def alpha(self) -> int:
        """Прозрачность спрайта.

        Returns:
            int: Текущая прозрачность (0-255, где 255 = непрозрачный).
        """
        return self._alpha

    @alpha.setter
    def alpha(self, value: int):
        """Устанавливает прозрачность спрайта.

        Args:
            value (int): Новая прозрачность (0-255, где 255 = непрозрачный).
        """
        value = max(0, min(255, value))
        if self._alpha != value:
            self._alpha = value
            self._color_dirty = True

    def get_alpha(self) -> int:
        """Получает текущую прозрачность спрайта.

        Returns:
            int: Текущая прозрачность (0-255).
        """
        return self.alpha

    def set_alpha(self, value: int) -> "Sprite":
        """Устанавливает прозрачность спрайта.

        Args:
            value (int): Новая прозрачность (0-255).

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.alpha = value
        return self

    @property
    def color(self) -> Optional[Tuple[int, int, int]]:
        """Цветовой оттенок спрайта.

        Returns:
            Optional[Tuple[int, int, int]]: Текущий цветовой оттенок в RGB или None.
        """
        return self._color

    @color.setter
    def color(self, value: Optional[Tuple[int, int, int]]):
        """Устанавливает цветовой оттенок спрайта.

        Args:
            value (Optional[Tuple[int, int, int]]): Новый цветовой оттенок в RGB или None.
        """
        if self._color != value:
            self._color = value
            self._color_dirty = True
            self._shape_fill_color = None

    def set_color(self, value: Tuple[int, int, int]) -> "Sprite":
        """Устанавливает цвет спрайта (для обратной совместимости).

        Args:
            value (Tuple[int, int, int]): Новый цвет в формате RGB.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.color = value
        return self

    def set_sorting_order(self, order: int) -> "Sprite":
        """Устанавливает порядок отрисовки (слой), аналогично Unity's sortingOrder.

        Меньшие значения отрисовываются сзади, большие - спереди.

        Args:
            order (int): Новый порядок отрисовки.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.sorting_order = int(order)
        try:
            spritePro.get_game().set_sprite_layer(self, self.sorting_order)
        except Exception:
            _log.warning("set_sprite_layer failed in set_sorting_order", exc_info=True)
        return self

    def set_screen_space(self, locked: bool = True) -> "Sprite":
        """Фиксирует спрайт к экрану (без смещения камерой).

        Args:
            locked (bool, optional): Если True, спрайт не будет смещаться камерой. По умолчанию True.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.screen_space = locked
        for child in self.children:
            child.set_screen_space(locked)
        return self

    @property
    def anchor(self) -> Anchor:
        """Текущий якорь позиционирования."""
        if isinstance(self.anchor_key, Anchor):
            return self.anchor_key
        try:
            return Anchor(str(self.anchor_key))
        except ValueError:
            return Anchor.CENTER

    @anchor.setter
    def anchor(self, value: str | Anchor) -> None:
        """Изменяет якорь без изменения координат."""
        current_center = self.rect.center if hasattr(self, "rect") else self.start_pos
        if isinstance(value, Anchor):
            self.anchor_key = value
        elif isinstance(value, str):
            try:
                self.anchor_key = Anchor(value.lower())
            except ValueError:
                self.anchor_key = Anchor.CENTER
        else:
            self.anchor_key = Anchor.CENTER
        if hasattr(self, "rect"):
            self.rect.center = current_center
            self._set_world_center(Vector2(self.rect.center))
            self._sync_local_offset()

    def set_parent(self, parent: Optional["Sprite"], keep_world_position: bool = True) -> "Sprite":
        """Устанавливает родительский спрайт для создания иерархии.

        Args:
            parent (Optional[Sprite]): Родительский спрайт или None для удаления родителя.
            keep_world_position (bool, optional): Сохранять ли мировую позицию при установке родителя. По умолчанию True.

        Returns:
            Sprite: self для цепочек вызовов.

        Raises:
            ValueError: Если спрайт пытается стать родителем самому себе.
        """
        if parent is self:
            raise ValueError("Sprite cannot be its own parent")
        if parent is self.parent:
            return self
        world_pos = self.get_world_position()
        if self.parent:
            try:
                self.parent.children.remove(self)
            except ValueError:
                pass
        self.parent = parent
        if parent:
            if self not in parent.children:
                parent.children.append(self)
            if parent.screen_space:
                self.set_screen_space(True)
            if keep_world_position:
                self.local_offset = world_pos - parent.get_world_position()
            else:
                self.local_offset = Vector2()
            self._apply_parent_transform()
        else:
            if keep_world_position:
                self._set_world_center(world_pos)
            else:
                self._set_world_center(self.get_world_position())
            self.local_offset = Vector2()
        self._apply_effective_active()
        return self

    def set_position(self, position: VectorInput, anchor: str | Anchor = Anchor.CENTER) -> "Sprite":
        """Устанавливает позицию спрайта с заданным якорем и обновляет стартовые координаты.

        Args:
            position (VectorInput): Новая позиция спрайта (x, y).
            anchor (str | Anchor, optional): Якорь для установки позиции. По умолчанию Anchor.CENTER.

        Returns:
            Sprite: self для цепочек вызовов.

        Raises:
            ValueError: Если указан неподдерживаемый якорь.
        """
        if isinstance(anchor, Anchor):
            anchor_key = anchor
        elif isinstance(anchor, str):
            try:
                anchor_key = Anchor(anchor.lower())
            except ValueError:
                anchor_key = Anchor.CENTER
        else:
            anchor_key = Anchor.CENTER
        self.anchor_key = anchor_key
        # Горячий путь (`sprite.position = ...` каждый кадр): член Anchor — это str со своим значением,
        # поэтому ищется в MAP без str(); rect читается один раз.
        attr = Anchor.MAP.get(anchor_key)
        if attr is None:
            raise ValueError(f"Unsupported anchor {anchor!r}")
        if isinstance(position, tuple) and len(position) == 2:
            x, y = position
            target = (int(float(x)), int(float(y)))
        else:
            vec = _coerce_vector2(position, (0, 0))
            target = (int(vec.x), int(vec.y))
        rect = self.rect.copy()
        setattr(rect, attr, target)
        self.rect = rect
        center = rect.center
        self._set_world_center(Vector2(center))
        self.start_pos_vector = Vector2(center)
        self.start_pos = center
        if self.parent:
            self.local_offset = self.get_world_position() - self.parent.get_world_position()
        if self.children:
            self._update_children_world_positions()
        return self

    def get_position(self) -> Tuple[int, int]:
        """Получает текущую позицию спрайта (координаты центра).

        Returns:
            Tuple[int, int]: Координаты центра спрайта (x, y).
        """
        return self.rect.center

    @property
    def position(self) -> Tuple[int, int]:
        """Центральная позиция спрайта.

        Returns:
            Tuple[int, int]: Координаты центра спрайта (x, y).
        """
        return self.rect.center

    @position.setter
    def position(self, value: VectorInput):
        """Устанавливает позицию спрайта, сохраняя текущий anchor.

        Args:
            value (VectorInput): Новые координаты для текущего anchor.
        """
        # set_position сам приводит значение к целым координатам; лишний Vector2 здесь не нужен.
        anchor_key = self.anchor_key
        self.set_position(value, anchor=anchor_key if isinstance(anchor_key, Anchor) else self.anchor)

    @property
    def local_position(self) -> Tuple[int, int]:
        """Локальная позиция спрайта относительно родителя.

        Returns:
            Tuple[int, int]: Локальная позиция (x, y).
        """
        if self.parent:
            return int(self.local_offset.x), int(self.local_offset.y)
        return self.rect.center

    @local_position.setter
    def local_position(self, value: VectorInput) -> None:
        """Устанавливает локальную позицию спрайта относительно родителя.

        Args:
            value (VectorInput): Новая локальная позиция (x, y).
        """
        vec = _coerce_vector2(value, (0, 0))
        if self.parent:
            self.local_offset = Vector2(vec.x, vec.y)
            self._apply_parent_transform()
            self._update_children_world_positions()
        else:
            self.set_position((int(vec.x), int(vec.y)), anchor=Anchor.CENTER)

    @property
    def x(self) -> int:
        """X координата центра спрайта.

        Returns:
            int: X координата центра спрайта.
        """
        return self.rect.centerx

    @x.setter
    def x(self, value: float):
        """Устанавливает X координату центра спрайта.

        Args:
            value (float): Новая X координата центра.
        """
        self.rect.centerx = int(value)
        self._set_world_center(Vector2(self.rect.center))
        if self.parent:
            self.local_offset = self.get_world_position() - self.parent.get_world_position()

    @property
    def y(self) -> int:
        """Y координата центра спрайта.

        Returns:
            int: Y координата центра спрайта.
        """
        return self.rect.centery

    @y.setter
    def y(self, value: float):
        """Устанавливает Y координату центра спрайта.

        Args:
            value (float): Новая Y координата центра.
        """
        self.rect.centery = int(value)
        self._set_world_center(Vector2(self.rect.center))
        if self.parent:
            self.local_offset = self.get_world_position() - self.parent.get_world_position()

    @property
    def width(self) -> int:
        """Ширина спрайта.

        Returns:
            int: Текущая ширина спрайта в пикселях.
        """
        return self.size[0]

    @width.setter
    def width(self, value: float):
        """Устанавливает ширину спрайта.

        Args:
            value (float): Новая ширина спрайта в пикселях.
        """
        new_size = (int(value), self.size[1])
        self.set_image(self._image_source, size=new_size)

    @property
    def height(self) -> int:
        """Высота спрайта.

        Returns:
            int: Текущая высота спрайта в пикселях.
        """
        return self.size[1]

    @height.setter
    def height(self, value: float):
        """Устанавливает высоту спрайта.

        Args:
            value (float): Новая высота спрайта в пикселях.
        """
        new_size = (self.size[0], int(value))
        self.set_image(self._image_source, size=new_size)

    def get_size(self) -> Tuple[int, int]:
        """Получает текущий размер спрайта.

        Returns:
            Tuple[int, int]: Размер спрайта (ширина, высота).
        """
        return self.size

    def set_size(self, size: VectorInput) -> "Sprite":
        """Устанавливает ширину и высоту спрайта (в пикселях, не scale).

        Args:
            size: (ширина, высота) или Vector2.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        new_size = _coerce_vector2(size, tuple(self.size))
        self.set_image(self._image_source, size=new_size)
        return self

    def _add_tween(self, tween: object) -> None:
        if tween not in self._active_tweens:
            self._active_tweens.append(tween)

    def _remove_tween(self, tween: object) -> None:
        if tween in self._active_tweens:
            self._active_tweens.remove(tween)

    def _register_tween(self, tween: object) -> TweenHandle:
        tween.target_sprite = self  # type: ignore[attr-defined]
        self._add_tween(tween)
        return TweenHandle(tween)

    def DoKill(self, complete: bool = False) -> "Sprite":
        """Останавливает все твины этого спрайта (DoMove, DoScale и т.д.).

        Args:
            complete: Если True — применить конечное значение и вызвать on_complete.
                Для твинов с SetYoyo(True) применяется «логический конец» (исходная
                стартовая позиция), так что спрайт возвращается в точку старта анимации.

        Returns:
            Sprite: self для цепочек.
        """
        for t in list(self._active_tweens):
            try:
                t.stop(apply_end=complete, call_on_complete=complete)
            except Exception:
                pass
            try:
                spritePro.unregister_update_object(t)
            except (ImportError, AttributeError):
                pass
        self._active_tweens.clear()
        return self

    def DoMove(
        self,
        to: VectorInput,
        duration: float = 1.0,
        anchor: str | Anchor | None = None,
    ) -> TweenHandle:
        """Fluent-твин: движение к позиции. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_position(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
            anchor=anchor,
        )
        return self._register_tween(t)

    def DoMoveBy(
        self,
        delta: VectorInput,
        duration: float = 1.0,
        anchor: str | Anchor | None = None,
    ) -> TweenHandle:
        """Fluent-твин: смещение на delta. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_move_by(
            self,
            delta=delta,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
            anchor=anchor,
        )
        return self._register_tween(t)

    def DoScale(self, to: float, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: масштаб к значению. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_scale(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoScaleBy(self, delta: float, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: изменение масштаба на delta. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_scale_by(
            self,
            delta=delta,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoRotate(self, to: float, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: поворот к углу. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_rotate(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoRotateBy(self, delta: float, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: поворот на delta градусов. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_rotate_by(
            self,
            delta=delta,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoColor(
        self,
        to: Tuple[int, int, int],
        duration: float = 1.0,
    ) -> TweenHandle:
        """Fluent-твин: цвет к RGB. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_color(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoAlpha(self, to: int, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: прозрачность к значению. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_alpha(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoFadeIn(self, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: появление. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_fade_in(
            self,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoFadeOut(self, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: исчезновение. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_fade_out(
            self,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoSize(self, to: VectorInput, duration: float = 1.0) -> TweenHandle:
        """Fluent-твин: размер к (width, height). По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_size(
            self,
            to=to,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoPunchScale(
        self,
        strength: float = 0.2,
        duration: float = 0.35,
    ) -> TweenHandle:
        """Fluent-твин: удар масштаба с возвратом. Автоудаление по завершении."""
        t = tween_punch_scale(
            self,
            strength=strength,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoShakePosition(
        self,
        strength: VectorInput = (8, 8),
        duration: float = 0.4,
        anchor: str | Anchor | None = None,
    ) -> TweenHandle:
        """Fluent-твин: дрожание позиции. Автоудаление по завершении."""
        t = tween_shake_position(
            self,
            strength=strength,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
            anchor=anchor,
        )
        return self._register_tween(t)

    def DoShakeRotation(
        self,
        strength: float = 10.0,
        duration: float = 0.4,
    ) -> TweenHandle:
        """Fluent-твин: дрожание поворота. Автоудаление по завершении."""
        t = tween_shake_rotation(
            self,
            strength=strength,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
        )
        return self._register_tween(t)

    def DoBezier(
        self,
        end: VectorInput,
        control1: VectorInput,
        control2: VectorInput | None = None,
        duration: float = 1.0,
        anchor: str | Anchor | None = None,
    ) -> TweenHandle:
        """Fluent-твин: движение по кривой Безье. По умолчанию Ease.OutQuad, автоудаление по завершении."""
        t = tween_bezier(
            self,
            end=end,
            control1=control1,
            control2=control2,
            duration=duration,
            easing=Ease.OutQuad,
            auto_remove_on_complete=True,
            anchor=anchor,
        )
        return self._register_tween(t)


    def get_world_position(self) -> Vector2:
        """Получает мировую позицию спрайта (с учетом камеры).

        Returns:
            Vector2: Мировая позиция центра спрайта.
        """
        return Vector2(self.rect.center)

    def set_world_position(
        self, position: VectorInput, anchor: str | Anchor = Anchor.CENTER
    ) -> "Sprite":
        """Устанавливает мировую позицию спрайта с учетом якоря.

        Args:
            position (VectorInput): Мировая позиция (x, y).
            anchor (str | Anchor, optional): Якорь позиционирования. По умолчанию Anchor.CENTER.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        world_pos = _coerce_vector2(position, self.rect.center)
        current_anchor = self.anchor
        if anchor != current_anchor:
            self.anchor = anchor
        self._set_world_center(world_pos)
        if anchor != current_anchor:
            self.anchor = current_anchor
        self._sync_local_offset()
        self._update_children_world_positions()
        return self

    def _set_world_center(self, position: Vector2) -> None:
        """Устанавливает центр спрайта в мировых координатах.

        Не трогает start_pos: стартовая позиция обновляется только в
        __init__ и set_position, иначе reset_sprite() превращается в no-op.
        """
        self.rect.center = (int(position.x), int(position.y))
        self._sync_physics_position()

    def _sync_physics_position(self) -> None:
        """Синхронизирует позицию привязанных физических тел (телепорт при перемещении спрайта)."""
        bodies = getattr(self, "_physics_bodies", None)
        if bodies:
            for body in bodies:
                if hasattr(body, "sync_position_from_sprite"):
                    body.sync_position_from_sprite(self)

    def _apply_parent_transform(self) -> None:
        """Применяет трансформацию родителя к дочернему спрайту."""
        if getattr(self, "follow_parent", True) is False:
            return
        if not self.parent:
            return
        desired = self.parent.get_world_position() + self.local_offset
        self._set_world_center(desired)

    def _sync_local_offset(self) -> None:
        """Синхронизирует локальное смещение относительно родителя."""
        if self.parent:
            self.local_offset = self.get_world_position() - self.parent.get_world_position()

    def _update_children_world_positions(self) -> None:
        """Обновляет мировые позиции всех дочерних спрайтов."""
        for child in self.children:
            child._apply_parent_transform()
            child._update_children_world_positions()

    def set_image(
        self,
        image_source="",
        size: Optional[VectorInput] = None,
    ) -> "Sprite":
        """Устанавливает новое изображение для спрайта.

        Args:
            image_source (str | Path | pygame.Surface): Путь к файлу изображения или объект Surface.
            size (Optional[VectorInput]): Новые размеры (ширина, высота) или None для сохранения оригинального размера.

        Returns:
            Sprite: self для цепочек вызовов.

        Note:
            Если файл не найден, создается прозрачная поверхность.
            Заглушка окрашивается только если у спрайта уже установлен цвет.
        """
        self._image_source = image_source

        if isinstance(image_source, pygame.Surface):
            img = image_source.copy()
        else:
            img = None
            if image_source:
                img = resource_cache.load_texture(str(image_source))
            if img is None:
                if image_source:
                    spritePro.debug_log_warning(
                        f"[Sprite] не удалось загрузить изображение для объекта {type(self).__name__} из '{image_source}'"
                    )
                fallback_size = _vector2_to_int_tuple(_coerce_vector2(size, tuple(self.size)))
                img = pygame.Surface(fallback_size, pygame.SRCALPHA)
                if self.color is not None:
                    img.fill(self.color)

        if size is not None:
            requested_size = _coerce_vector2(size, tuple(self.size))
            img = pygame.transform.scale(img, _vector2_to_int_tuple(requested_size))
            self.size_vector = requested_size
            self.size = _vector2_to_int_tuple(requested_size)
        else:
            self.size_vector = Vector2(img.get_width(), img.get_height())
            self.size = _vector2_to_int_tuple(self.size_vector)

        self.original_image = img
        self._transformed_image = self.original_image.copy()
        self.image = self.original_image.copy()

        existing_rect = getattr(self, "rect", None)
        if existing_rect is not None:
            # Получаем имя атрибута для текущего якоря (например, 'topleft')
            anchor_attr = Anchor.MAP.get(str(self.anchor_key), "center")
            # Сохраняем текущую позицию якоря
            anchor_pos = getattr(existing_rect, anchor_attr)
        else:
            anchor_attr = "center"
            anchor_pos = getattr(self, "start_pos", (0, 0))

        self.rect = self.image.get_rect()

        # Устанавливаем позицию нового rect по сохраненному якорю
        setattr(self.rect, anchor_attr, anchor_pos)

        self._set_world_center(Vector2(self.rect.center))
        self._transform_dirty = True
        self._color_dirty = True
        self._mask_dirty = True
        self._shape_fill_color = None
        return self

    def _shape_color(self, color: Optional[Tuple[int, int, int]]) -> Tuple[int, int, int]:
        """Цвет для примитивов: color или текущий tint спрайта, иначе белый."""
        if color is not None:
            return color
        return self.color if self.color is not None else (255, 255, 255)

    def set_rect_shape(
        self,
        size: Optional[VectorInput] = None,
        color: Optional[Tuple[int, int, int]] = None,
        width: int = 0,
        border_radius: int = 0,
    ) -> "Sprite":
        """Создает прямоугольник через pygame.draw и назначает его как изображение.

        Args:
            size: (ширина, высота) или None — текущий размер спрайта.
            color: RGB или None — текущий цвет спрайта (или белый).
        Returns:
            Sprite: self для цепочек вызовов.
        """
        target_size = _coerce_vector2(size, tuple(self.size))
        fill = self._shape_color(color)
        surface = pygame.Surface(_vector2_to_int_tuple(target_size), pygame.SRCALPHA)
        pygame.draw.rect(
            surface, fill, surface.get_rect(), width=width, border_radius=border_radius
        )
        self.set_image(surface)
        self.color = fill
        self._shape_fill_color = fill
        self.sprite_shape = "rectangle"
        return self

    def set_circle_shape(
        self,
        radius: Optional[int] = None,
        color: Optional[Tuple[int, int, int]] = None,
        width: int = 0,
    ) -> "Sprite":
        """Создает круг через pygame.draw и назначает его как изображение.

        Args:
            radius: Радиус или None — половина меньшей стороны текущего размера.
            color: RGB или None — текущий цвет спрайта (или белый).
        Returns:
            Sprite: self для цепочек вызовов.
        """
        if radius is None:
            radius = int(min(self.size) * 0.5)
        radius = max(1, int(radius))
        diameter = radius * 2
        fill = self._shape_color(color)
        surface = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
        pygame.draw.circle(surface, fill, (radius, radius), radius, width=width)
        self.set_image(surface)
        self.color = fill
        self._shape_fill_color = fill
        self.sprite_shape = "circle"
        return self

    def set_ellipse_shape(
        self,
        size: Optional[VectorInput] = None,
        color: Optional[Tuple[int, int, int]] = None,
        width: int = 0,
    ) -> "Sprite":
        """Создает эллипс через pygame.draw и назначает его как изображение.

        Args:
            size: (ширина, высота) или None — текущий размер спрайта.
            color: RGB или None — текущий цвет спрайта (или белый).
        Returns:
            Sprite: self для цепочек вызовов.
        """
        target_size = _coerce_vector2(size, tuple(self.size))
        fill = self._shape_color(color)
        surface = pygame.Surface(_vector2_to_int_tuple(target_size), pygame.SRCALPHA)
        pygame.draw.ellipse(surface, fill, surface.get_rect(), width=width)
        self.set_image(surface)
        self.color = fill
        self._shape_fill_color = fill
        self.sprite_shape = "ellipse"
        return self

    def set_polygon_shape(
        self,
        points: Sequence[Tuple[float, float]],
        color: Optional[Tuple[int, int, int]] = None,
        width: int = 0,
        padding: int = 2,
    ) -> "Sprite":
        """Создает многоугольник по списку точек и назначает его как изображение.

        Args:
            points: Список вершин (x, y).
            color: RGB или None — текущий цвет спрайта (или белый).
        Returns:
            Sprite: self для цепочек вызовов.
        """
        if not points:
            return self
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        width_px = int(max_x - min_x) + padding * 2
        height_px = int(max_y - min_y) + padding * 2
        fill = self._shape_color(color)
        surface = pygame.Surface((max(1, width_px), max(1, height_px)), pygame.SRCALPHA)
        shifted = [(p[0] - min_x + padding, p[1] - min_y + padding) for p in points]
        pygame.draw.polygon(surface, fill, shifted, width=width)
        self.set_image(surface)
        return self

    def set_polyline(
        self,
        points: Sequence[Tuple[float, float]],
        color: Optional[Tuple[int, int, int]] = None,
        width: int = 2,
        closed: bool = False,
        padding: int = 2,
        world_points: bool = False,
    ) -> "Sprite":
        """Создает линию/полилинию по списку точек и назначает её как изображение.

        Args:
            points: Список точек (x, y).
            color: RGB или None — текущий цвет спрайта (или белый).
        Returns:
            Sprite: self для цепочек вызовов.
        """
        if len(points) < 2:
            return self
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        width_px = int(max_x - min_x) + padding * 2
        height_px = int(max_y - min_y) + padding * 2
        fill = self._shape_color(color)
        surface = pygame.Surface((max(1, width_px), max(1, height_px)), pygame.SRCALPHA)
        shifted = [(p[0] - min_x + padding, p[1] - min_y + padding) for p in points]
        pygame.draw.lines(surface, fill, closed, shifted, width=width)
        self.set_image(surface)
        self.sprite_shape = "line"
        if world_points:
            self.position = ((min_x + max_x) * 0.5, (min_y + max_y) * 0.5)
        return self

    def kill(self) -> None:
        """Удаляет спрайт из игры и освобождает все связанные ресурсы.

        Отменяет регистрацию спрайта, останавливает все его твины, удаляет
        физические тела из мира физики, отвязывает дочерние спрайты и
        вызывает родительский метод kill().
        """
        # Останавливаем твины, иначе бесконечные/yoyo-твины навсегда
        # остаются в update_objects и держат ссылку на мёртвый спрайт
        self.DoKill(complete=False)
        # Удаляем физические тела из мира физики
        bodies = getattr(self, "_physics_bodies", None)
        if bodies:
            try:
                world = spritePro.get_physics_world()
                for body in list(bodies):
                    try:
                        world.remove(body)
                    except Exception:
                        _log.warning("failed to remove physics body in kill()", exc_info=True)
            except Exception:
                _log.warning("failed to access physics world in kill()", exc_info=True)
            bodies.clear()

        if self._game_registered:
            spritePro.unregister_sprite(self)
            self._game_registered = False
        for child in self.children[:]:
            child.set_parent(None, keep_world_position=True)
        super().kill()

    def set_native_size(self) -> "Sprite":
        """Сбрасывает спрайт к оригинальным размерам изображения.

        Перезагружает изображение с оригинальной шириной и высотой.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.set_image(self._image_source, size=None)
        return self

    def update(self, screen: pygame.Surface = None):
        """Обновляет состояние спрайта и отрисовывает его на экране.

        Args:
            screen (pygame.Surface, optional): Поверхность для отрисовки. Если None, используется глобальный экран.
        """
        # Если спрайт привязан к сцене и она не активна, пропускаем update без выключения
        if self.scene is not None:
            try:
                manager = spritePro.get_context().scene_manager
            except Exception:
                manager = None
            is_active = manager.is_scene_active(self.scene) if manager is not None else False
            if not is_active:
                return
        # Apply velocity (с накоплением дробного остатка, чтобы медленные
        # спрайты со скоростью < 1 px/кадр не «замерзали» из-за int-усечения).
        # Горячий путь: метод зовётся для каждого спрайта каждый кадр, а rect/image у
        # pygame-ce — свойства, поэтому они читаются в локальные переменные один раз.
        velocity = self.velocity
        if velocity.x != 0 or velocity.y != 0:
            self._vel_carry += velocity
            carry = self._vel_carry
            dx = int(carry.x)
            dy = int(carry.y)
            if dx or dy:
                carry.x -= dx
                carry.y -= dy
                moved = self.rect
                cx, cy = moved.center
                moved.center = (cx + dx, cy + dy)

        # Resolve collisions automatically if targets are set
        if self.collision_targets is not None:
            self._resolve_collisions()

        if self._transform_dirty or self._color_dirty:
            self._update_image()

        # Update collision mask if necessary
        if self._mask_dirty:
            # Only update the mask if it's enabled or if it has never been created.
            if self.update_mask or self.mask is None:
                self.mask = pygame.mask.from_surface(self.image)
            self._mask_dirty = False
        if self.active:
            screen = screen or spritePro.screen
            if screen is not None:
                screen_w, screen_h = screen.get_size()
                rect = self.rect
                image = self.image
                if self.screen_space:
                    # Режим screen space: привязаны к экрану, не к камере — без зума и смещения, размер 1:1
                    if not (
                        rect.right <= 0
                        or rect.bottom <= 0
                        or rect.left >= screen_w
                        or rect.top >= screen_h
                    ):
                        screen.blit(image, rect)
                else:
                    game = spritePro.get_game()
                    camera = game.camera
                    zoom = game.camera_zoom
                    if zoom == 1.0:
                        draw_x = rect.x - int(camera.x)
                        draw_y = rect.y - int(camera.y)
                        if not (
                            draw_x + rect.width <= 0
                            or draw_y + rect.height <= 0
                            or draw_x >= screen_w
                            or draw_y >= screen_h
                        ):
                            screen.blit(image, (draw_x, draw_y))
                    else:
                        cx = screen_w / 2
                        cy = screen_h / 2
                        screen_x = (rect.x - camera.x) * zoom + cx * (1 - zoom)
                        screen_y = (rect.y - camera.y) * zoom + cy * (1 - zoom)
                        w, h = image.get_size()
                        if w < 1 or h < 1:
                            draw_x = int(screen_x)
                            draw_y = int(screen_y)
                            if not (
                                draw_x + rect.width <= 0
                                or draw_y + rect.height <= 0
                                or draw_x >= screen_w
                                or draw_y >= screen_h
                            ):
                                screen.blit(image, (draw_x, draw_y))
                        else:
                            scaled_w = max(1, int(w * zoom))
                            scaled_h = max(1, int(h * zoom))
                            draw_x = int(screen_x)
                            draw_y = int(screen_y)
                            if (
                                draw_x + scaled_w <= 0
                                or draw_y + scaled_h <= 0
                                or draw_x >= screen_w
                                or draw_y >= screen_h
                            ):
                                pass
                            else:
                                # Кэш сверяется по самой поверхности, а не по id(): id освобождённой
                                # картинки достаётся новой, и кэш отдал бы чужое уменьшенное изображение.
                                cache_hit = (
                                    self._zoom_cache_surface is not None
                                    and self._zoom_cache_zoom == zoom
                                    and self._zoom_cache_image is image
                                    and self._zoom_cache_size == (scaled_w, scaled_h)
                                )
                                if cache_hit:
                                    scaled = self._zoom_cache_surface
                                else:
                                    scaled = pygame.transform.smoothscale(image, (scaled_w, scaled_h))
                                    self._zoom_cache_zoom = zoom
                                    self._zoom_cache_image = image
                                    self._zoom_cache_size = (scaled_w, scaled_h)
                                    self._zoom_cache_surface = scaled
                                screen.blit(scaled, (draw_x, draw_y))
        if self.parent:
            self._sync_local_offset()
        if self.children:
            self._update_children_world_positions()

    def _update_image(self):
        """Updates the sprite image with all visual effects applied."""
        if self._transform_dirty:
            # Create a transformed surface and cache it.
            # Каждый pygame.transform.* возвращает новую поверхность, поэтому
            # копируем исходник только если ни одна трансформация не применилась.
            img = self.original_image
            if self.flipped_h or self.flipped_v:
                img = pygame.transform.flip(img, self.flipped_h, self.flipped_v)
            if self._scale != 1.0:
                new_size = (
                    int(self.original_image.get_width() * self._scale),
                    int(self.original_image.get_height() * self._scale),
                )
                img = pygame.transform.scale(img, new_size)
            if self._angle != 0:
                img = pygame.transform.rotate(img, self._angle)
            if img is self.original_image:
                img = self.original_image.copy()

            self._transformed_image = img  # cache the transformed image

            old_center = self.rect.center
            self.rect = self._transformed_image.get_rect()
            self.rect.center = old_center

            self._transform_dirty = False
            self._color_dirty = True  # Force color update after transform
            self._mask_dirty = True

        if self._color_dirty:
            self.image = self._transformed_image.copy()
            if self._alpha != 255:
                self.image.set_alpha(self._alpha)
            shape_fill = self._shape_fill_color
            if shape_fill is not None and self._color == shape_fill:
                pass
            elif self._color is not None and self._color != (255, 255, 255):
                self.image.fill(self._color, special_flags=pygame.BLEND_RGBA_MULT)

            self._zoom_cache_zoom = None
            self._zoom_cache_image = None
            self._zoom_cache_size = None
            self._zoom_cache_surface = None
            self._color_dirty = False

    def set_flip(self, flip_h: bool, flip_v: bool) -> "Sprite":
        """Устанавливает состояние горизонтального и вертикального отражения спрайта.

        Args:
            flip_h (bool): Отразить спрайт по горизонтали.
            flip_v (bool): Отразить спрайт по вертикали.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self.flipped_h != flip_h or self.flipped_v != flip_v:
            self.flipped_h = flip_h
            self.flipped_v = flip_v
            self._transform_dirty = True
        return self

    @property
    def active(self) -> bool:
        """Эффективная активность спрайта (аналог activeInHierarchy в Unity).

        Returns:
            bool: True, если активен сам спрайт и вся цепочка его родителей.
        """
        return self._active

    @property
    def active_self(self) -> bool:
        """Собственная активность спрайта (аналог activeSelf в Unity).

        Не зависит от родителей: выключенный ребёнок остаётся выключенным
        после цикла выключения/включения родителя.

        Returns:
            bool: Собственное состояние активности.
        """
        return self._active_self

    @active.setter
    def active(self, value: bool):
        """Устанавливает собственную активность и пересчитывает эффективную.

        Args:
            value (bool): Новое собственное состояние активности.
        """
        self._active_self = bool(value)
        self._apply_effective_active()

    def _parent_chain_active(self) -> bool:
        """Активна ли вся цепочка родителей спрайта."""
        node = self.parent
        while node is not None:
            if not getattr(node, "_active", True):
                return False
            node = getattr(node, "parent", None)
        return True

    def _apply_effective_active(self) -> None:
        """Пересчитывает эффективную активность (свою × родителей) и детей."""
        effective = self._active_self and self._parent_chain_active()
        if self._active != effective:
            self._active = effective
            # Регистрация через контекст напрямую: топ-левел хелперы
            # enable_sprite/disable_sprite сами пишут sprite.active и
            # затёрли бы _active_self при каскаде от родителя
            try:
                context = spritePro.get_context()
            except Exception:
                context = None
            if effective:
                if context is not None:
                    context.enable_sprite(self)
                self._game_registered = True
            else:
                if context is not None:
                    context.disable_sprite(self)
                self._game_registered = False
        for child in list(self.children):
            if hasattr(child, "_apply_effective_active"):
                child._apply_effective_active()
            elif hasattr(child, "set_active"):
                child.set_active(effective)

    def get_active(self) -> bool:
        """Получает текущее состояние активности спрайта.

        Returns:
            bool: True, если спрайт активен.
        """
        return self.active

    def is_visible_on_screen(
        self,
        screen: Optional[pygame.Surface] = None,
        margin: int = 0,
    ) -> bool:
        """Проверяет, виден ли спрайт на экране (culling).

        Учитывает позицию камеры и зум для точного определения видимости.

        Args:
            screen (Optional[pygame.Surface], optional): Поверхность экрана. Если None, используется текущий экран.
            margin (int, optional): Дополнительный отступ в пикселях. По умолчанию 0.

        Returns:
            bool: True, если спрайт виден на экране (полностью или частично).
        """
        if not self.active:
            return False

        screen = screen or spritePro.screen
        if screen is None:
            return True

        camera = Vector2()
        zoom = 1.0

        try:
            game = spritePro.get_game()
            camera = getattr(game, "camera", Vector2())
            zoom = getattr(game, "camera_zoom", 1.0)
        except Exception:
            pass

        screen_rect = screen.get_rect()
        expanded_screen = screen_rect.inflate(margin * 2, margin * 2)

        if self.screen_space:
            sprite_rect = self.rect
        else:
            if zoom == 1.0:
                draw_x = self.rect.x - int(camera.x)
                draw_y = self.rect.y - int(camera.y)
            else:
                cx, cy = screen.get_width() / 2, screen.get_height() / 2
                offset_x = cx * (1 - zoom)
                offset_y = cy * (1 - zoom)
                draw_x = (self.rect.x - camera.x) * zoom + offset_x
                draw_y = (self.rect.y - camera.y) * zoom + offset_y

            w = max(1, int(self.rect.width * zoom))
            h = max(1, int(self.rect.height * zoom))
            sprite_rect = pygame.Rect(int(draw_x), int(draw_y), w, h)

        return expanded_screen.colliderect(sprite_rect)

    def set_active(self, value: bool) -> "Sprite":
        """Устанавливает состояние активности спрайта.

        Args:
            value (bool): Новое состояние активности.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.active = value
        return self

    def set_scene(
        self,
        scene: "SpriteSceneInput",
        unregister_when_none: bool = True,
    ) -> "Sprite":
        """Назначает сцену спрайту (Scene или имя сцены).

        При scene=None по умолчанию спрайт снимается с регистрации (перестаёт
        обновляться и рисоваться). Если unregister_when_none=False — только
        присваивается scene=None, регистрация не трогается (спрайт остаётся в игре).
        При передаче сцены спрайт при необходимости регистрируется снова.

        Args:
            scene: Сцена или None (убрать привязку к сцене).
            unregister_when_none: При scene=None: True — снять с регистрации,
                False — оставить зарегистрированным, только обнулить scene.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.scene = scene
        if scene is None:
            if unregister_when_none and self._game_registered:
                spritePro.unregister_sprite(self)
                self._game_registered = False
        else:
            if not self._game_registered:
                spritePro.register_sprite(self)
                self._game_registered = True
        return self

    def reset_sprite(self) -> "Sprite":
        """Сбрасывает спрайт в начальную позицию и состояние.

        Восстанавливает начальную позицию, обнуляет скорость и устанавливает
        состояние в "idle".

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self._set_world_center(Vector2(self.start_pos))
        self.velocity = pygame.math.Vector2(0, 0)
        self._vel_carry = pygame.math.Vector2(0, 0)
        self.state = "idle"
        return self

    def move(self, dx: float, dy: float) -> "Sprite":
        """Перемещает спрайт на dx/dy, умноженные на self.speed.

        Если speed не задан (равен 0), перемещение выполняется в пикселях
        без умножения, чтобы move() работал «из коробки».

        Args:
            dx (float): Смещение по оси X (пиксели или доли speed).
            dy (float): Смещение по оси Y (пиксели или доли speed).

        Returns:
            Sprite: self для цепочек вызовов.
        """
        step = self.speed if self.speed else 1.0
        cx, cy = self.rect.center
        self.rect.center = (int(cx + dx * step), int(cy + dy * step))
        return self

    def move_towards(
        self,
        target_pos: Tuple[float, float],
        speed: Optional[float] = None,
        use_dt: bool = False,
    ) -> "Sprite":
        """Перемещает спрайт к указанной целевой позиции.

        Args:
            target_pos (Tuple[float, float]): Целевая позиция (x, y).
            speed (Optional[float]): Скорость движения. Если None, используется self.speed.
            use_dt (bool, optional): Использовать delta time для независимого от частоты кадров движения. По умолчанию False.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if speed is None:
            speed = self.speed
        if speed <= 0:
            return self
        current_pos = pygame.math.Vector2(self.rect.center)
        target_vector = pygame.math.Vector2(target_pos)
        direction = target_vector - current_pos
        distance = direction.length()

        if use_dt:
            dt = getattr(spritePro, "dt", 0.0) or 0.0
            if dt <= 0:
                dt = 1.0 / 60.0
            step_distance = speed * dt
        else:
            step_distance = speed

        if distance <= self.stop_threshold or distance <= step_distance:
            self.rect.center = (int(target_vector.x), int(target_vector.y))
            self.velocity = pygame.math.Vector2(0, 0)
            self.state = "idle"
            return self

        direction.normalize_ip()
        self.velocity = direction * step_distance
        self.state = "moving"

        if self.auto_flip and abs(direction.x) > 0.1:
            if direction.x < 0:
                self.set_flip(True, self.flipped_v)
            else:
                self.set_flip(False, self.flipped_v)
        return self

    def set_velocity(self, vx: float, vy: float) -> "Sprite":
        """Устанавливает скорость спрайта напрямую.

        Args:
            vx (float): Скорость по оси X.
            vy (float): Скорость по оси Y.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.x = vx
        self.velocity.y = vy
        return self

    def get_velocity(self) -> Tuple[float, float]:
        """Получает текущую скорость спрайта.

        Returns:
            Tuple[float, float]: Скорость спрайта (vx, vy).
        """
        return (self.velocity.x, self.velocity.y)

    def move_up(self, speed: Optional[float] = None) -> "Sprite":
        """Перемещает спрайт вверх.

        Args:
            speed (Optional[float]): Скорость движения. Если None, используется self.speed.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.y = -(speed if speed is not None else self.speed)
        self.state = "moving"
        return self

    def move_down(self, speed: Optional[float] = None) -> "Sprite":
        """Перемещает спрайт вниз.

        Args:
            speed (Optional[float]): Скорость движения. Если None, используется self.speed.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.y = speed if speed is not None else self.speed
        self.state = "moving"
        return self

    def move_left(self, speed: Optional[float] = None) -> "Sprite":
        """Перемещает спрайт влево.

        Args:
            speed (Optional[float]): Скорость движения. Если None, используется self.speed.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.x = -(speed or self.speed)
        if self.auto_flip:
            self.set_flip(True, self.flipped_v)
        self.state = "moving"
        return self

    def move_right(self, speed: Optional[float] = None) -> "Sprite":
        """Перемещает спрайт вправо.

        Args:
            speed (Optional[float]): Скорость движения. Если None, используется self.speed.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.x = speed or self.speed
        if self.auto_flip:
            self.set_flip(False, self.flipped_v)
        self.state = "moving"
        return self

    def handle_keyboard_input(
        self,
        up_key=pygame.K_UP,
        down_key=pygame.K_DOWN,
        left_key=pygame.K_LEFT,
        right_key=pygame.K_RIGHT,
    ) -> "Sprite":
        """Обрабатывает ввод с клавиатуры для движения спрайта.

        Args:
            up_key (int, optional): Код клавиши для движения вверх. По умолчанию pygame.K_UP.
            down_key (int, optional): Код клавиши для движения вниз. По умолчанию pygame.K_DOWN.
            left_key (int, optional): Код клавиши для движения влево. По умолчанию pygame.K_LEFT.
            right_key (int, optional): Код клавиши для движения вправо. По умолчанию pygame.K_RIGHT.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        keys = pygame.key.get_pressed()

        # Сбрасываем скорость
        self.velocity.x = 0
        self.velocity.y = 0
        was_moving = False

        # Проверяем нажатые клавиши и устанавливаем скорость
        if up_key is not None:
            if keys[up_key]:
                self.velocity.y = -self.speed
                was_moving = True
        if down_key is not None:
            if keys[down_key]:
                self.velocity.y = self.speed
                was_moving = True
        if left_key is not None:
            if keys[left_key]:
                self.velocity.x = -self.speed
                if self.auto_flip:
                    self.set_flip(True, self.flipped_v)
                was_moving = True
        if right_key is not None:
            if keys[right_key]:
                self.velocity.x = self.speed
                if self.auto_flip:
                    self.set_flip(False, self.flipped_v)
                was_moving = True

        # Обновляем состояние в зависимости от движения
        if was_moving:
            self.state = "moving"
        else:
            if self.state == "moving":
                self.state = "idle"

        # Если двигаемся по диагонали, нормализуем скорость
        if self.velocity.x != 0 and self.velocity.y != 0:
            self.velocity = self.velocity.normalize() * self.speed
        return self

    def stop(self) -> "Sprite":
        """Останавливает движение спрайта и обнуляет скорость.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.velocity.x = 0
        self.velocity.y = 0
        return self

    def rotate_by(self, angle_change: float) -> "Sprite":
        """Поворачивает спрайт на относительный угол.

        Args:
            angle_change (float): Изменение угла в градусах.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if angle_change != 0:
            self.angle += angle_change
            self._transform_dirty = True
        return self

    def fade_by(self, amount: int, min_alpha: int = 0, max_alpha: int = 255) -> "Sprite":
        """Изменяет прозрачность спрайта на относительное значение.

        Args:
            amount (int): Величина изменения прозрачности.
            min_alpha (int, optional): Минимальное значение прозрачности. По умолчанию 0.
            max_alpha (int, optional): Максимальное значение прозрачности. По умолчанию 255.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        new_alpha = max(min_alpha, min(max_alpha, self.alpha + amount))
        if self.alpha != new_alpha:
            self.alpha = new_alpha
            self._color_dirty = True
        return self

    def scale_by(self, amount: float, min_scale: float = 0.0, max_scale: float = 2.0) -> "Sprite":
        """Изменяет масштаб спрайта на относительное значение.

        Args:
            amount (float): Величина изменения масштаба.
            min_scale (float, optional): Минимальное значение масштаба. По умолчанию 0.0.
            max_scale (float, optional): Максимальное значение масштаба. По умолчанию 2.0.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        new_scale = max(min_scale, min(max_scale, self.scale + amount))
        if self.scale != new_scale:
            self.scale = new_scale
            self._transform_dirty = True
        return self

    def distance_to(self, target: Union["Sprite", VectorInput]) -> float:
        """Вычисляет расстояние до цели.

        Целью может быть другой спрайт, Vector2 или кортеж координат.

        Args:
            target (Union[Sprite, VectorInput]): Цель для измерения расстояния.

        Returns:
            float: Расстояние между центром спрайта и целью.

        Raises:
            TypeError: Если цель имеет неподдерживаемый тип.
        """
        target_pos: Vector2
        if isinstance(target, Sprite):
            target_pos = target.get_world_position()
        elif isinstance(target, Vector2):
            target_pos = target
        elif isinstance(target, (list, tuple)):
            target_pos = Vector2(target)
        else:
            raise TypeError(f"Unsupported target type for distance calculation: {type(target)}")

        return self.get_world_position().distance_to(target_pos)

    def set_state(self, state: str) -> "Sprite":
        """Устанавливает текущее состояние спрайта.

        Args:
            state (str): Имя нового состояния.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if state in self.states:
            self.state = state
        return self

    def is_in_state(self, state: str) -> bool:
        """Проверяет, находится ли спрайт в указанном состоянии.

        Args:
            state (str): Имя состояния для проверки.

        Returns:
            bool: True, если спрайт находится в указанном состоянии.
        """
        return self.state == state

    def limit_movement(
        self,
        bounds: pygame.Rect,
        check_left: bool = True,
        check_right: bool = True,
        check_top: bool = True,
        check_bottom: bool = True,
        padding_left: int = 0,
        padding_right: int = 0,
        padding_top: int = 0,
        padding_bottom: int = 0,
    ) -> "Sprite":
        """Ограничивает движение спрайта в пределах указанных границ.

        Args:
            bounds (pygame.Rect): Прямоугольник границ.
            check_left (bool, optional): Проверять ли левую границу. По умолчанию True.
            check_right (bool, optional): Проверять ли правую границу. По умолчанию True.
            check_top (bool, optional): Проверять ли верхнюю границу. По умолчанию True.
            check_bottom (bool, optional): Проверять ли нижнюю границу. По умолчанию True.
            padding_left (int, optional): Отступ слева. По умолчанию 0.
            padding_right (int, optional): Отступ справа. По умолчанию 0.
            padding_top (int, optional): Отступ сверху. По умолчанию 0.
            padding_bottom (int, optional): Отступ снизу. По умолчанию 0.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if check_left and self.rect.left < bounds.left + padding_left:
            self.rect.left = bounds.left + padding_left
        if check_right and self.rect.right > bounds.right - padding_right:
            self.rect.right = bounds.right - padding_right
        if check_top and self.rect.top < bounds.top + padding_top:
            self.rect.top = bounds.top + padding_top
        if check_bottom and self.rect.bottom > bounds.bottom - padding_bottom:
            self.rect.bottom = bounds.bottom - padding_bottom
        return self

    def _resolve_collisions(self):
        """Internal method to resolve penetrations with `self.collision_targets`."""
        if not self.collision_targets:
            return

        alive_targets = self.collision_targets
        write_index = 0
        for read_index in range(len(alive_targets)):
            target = alive_targets[read_index]
            if target.alive():
                alive_targets[write_index] = target
                write_index += 1
        if write_index != len(alive_targets):
            del alive_targets[write_index:]

        collider_rect = getattr(self, "collide", self).rect

        for obstacle in self.collision_targets:
            if not hasattr(obstacle, "rect"):
                continue

            if collider_rect.colliderect(obstacle.rect):
                # Calculate overlap vector
                overlap_x = min(collider_rect.right, obstacle.rect.right) - max(
                    collider_rect.left, obstacle.rect.left
                )
                overlap_y = min(collider_rect.bottom, obstacle.rect.bottom) - max(
                    collider_rect.top, obstacle.rect.top
                )

                # Resolve collision by pushing out on the axis of smaller overlap
                if overlap_x < overlap_y:
                    # Push horizontally
                    if collider_rect.centerx < obstacle.rect.centerx:
                        self.rect.x -= overlap_x
                    else:
                        self.rect.x += overlap_x
                else:
                    # Push vertically
                    if collider_rect.centery < obstacle.rect.centery:
                        self.rect.y -= overlap_y
                    else:
                        self.rect.y += overlap_y

                # Sync collider after resolution
                if hasattr(self, "collide"):
                    collider_rect.center = self.rect.center

    def ensure_mask(self) -> "Sprite":
        """Строит маску из текущего изображения, если включено update_mask и маска устарела.

        Вызывать перед проверкой столкновений по маске, если спрайт не обновлялся через update().

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self._mask_dirty and (self.update_mask or self.mask is None):
            self.mask = pygame.mask.from_surface(self.image)
            self._mask_dirty = False
        return self

    def collide_mask(self, other: pygame.sprite.Sprite) -> Optional[Tuple[int, int]]:
        """Проверяет столкновение по пиксельным маскам с другим спрайтом.

        Оба спрайта должны иметь атрибуты rect и mask (маска строится из image
        при update_mask=True и после update() или после ensure_mask()).

        Args:
            other: Другой спрайт с rect и опционально mask.

        Returns:
            Optional[Tuple[int, int]]: Координаты (x, y) первого пересечения в локальных
            координатах маски self, либо None при отсутствии пересечения или отсутствии масок.
        """
        self.ensure_mask()
        if self.mask is None:
            return None
        other_mask = getattr(other, "mask", None)
        if other_mask is None:
            if hasattr(other, "image"):
                other_mask = pygame.mask.from_surface(other.image)
            else:
                return None
        offset = (other.rect.left - self.rect.left, other.rect.top - self.rect.top)
        return self.mask.overlap(other_mask, offset)

    def collides_with(self, other: pygame.sprite.Sprite, use_mask: bool = True) -> bool:
        """Проверяет столкновение с другим спрайтом (rect; при use_mask — по маскам).

        Сначала проверяется пересечение rect. Если use_mask=True и у обоих спрайтов
        есть маски, дополнительно проверяется пересечение масок.

        Args:
            other: Другой спрайт (должен иметь rect).
            use_mask: Учитывать маски при наличии у обоих спрайтов.

        Returns:
            bool: True при столкновении.
        """
        if not hasattr(other, "rect") or not self.rect.colliderect(other.rect):
            return False
        if not use_mask:
            return True
        return self.collide_mask(other) is not None

    def set_collision_targets(self, obstacles: list) -> "Sprite":
        """Устанавливает или перезаписывает список спрайтов для коллизий.

        Args:
            obstacles (list): Список спрайтов или pygame.sprite.Group.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.collision_targets = list(obstacles)
        return self

    def add_collision_target(self, obstacle) -> "Sprite":
        """Добавляет один спрайт в список коллизий.

        Args:
            obstacle: Спрайт для добавления в список коллизий.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self.collision_targets is None:
            self.collision_targets = []
        if obstacle not in self.collision_targets:
            self.collision_targets.append(obstacle)
        return self

    def add_collision_targets(self, obstacles: list) -> "Sprite":
        """Добавляет список или группу спрайтов в список коллизий.

        Args:
            obstacles (list): Список или группа спрайтов для добавления.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self.collision_targets is None:
            self.collision_targets = []
        for obstacle in obstacles:
            if obstacle not in self.collision_targets:
                self.collision_targets.append(obstacle)
        return self

    def remove_collision_target(self, obstacle) -> "Sprite":
        """Удаляет один спрайт из списка коллизий.

        Args:
            obstacle: Спрайт для удаления из списка коллизий.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self.collision_targets:
            try:
                self.collision_targets.remove(obstacle)
            except ValueError:
                pass
        return self

    def remove_collision_targets(self, obstacles: list) -> "Sprite":
        """Удаляет список или группу спрайтов из списка коллизий.

        Args:
            obstacles (list): Список или группа спрайтов для удаления.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        if self.collision_targets:
            for obstacle in obstacles:
                try:
                    self.collision_targets.remove(obstacle)
                except ValueError:
                    pass
        return self

    def clear_collision_targets(self) -> "Sprite":
        """Отключает все коллизии для этого спрайта.

        Returns:
            Sprite: self для цепочек вызовов.
        """
        self.collision_targets = None
        return self
