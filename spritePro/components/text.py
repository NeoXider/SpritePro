# text_sprite.py

from __future__ import annotations

import pygame
from pathlib import Path
from typing import Tuple, Optional, Union, TYPE_CHECKING

import spritePro
from ..sprite import Sprite, SpriteSceneInput

if TYPE_CHECKING:
    from ..constants import Anchor


_FONT_CACHE: dict[tuple[str | None, int], pygame.font.Font] = {}


def _as_text(value) -> str:
    """Текст для отрисовки: строка как есть, None — пусто, остальное (числа и т.п.) — через str()."""
    if isinstance(value, str):
        return value
    return "" if value is None else str(value)


class TextSprite(Sprite):
    """Спрайт, отображающий текст со всеми базовыми механиками Sprite.

    Расширяет функциональность базового Sprite для обработки отрисовки текста, сохраняя
    все основные функции спрайта, такие как движение, вращение, масштабирование, прозрачность и обнаружение коллизий.
    Автоматически перерисовывает изображение спрайта при обновлении текста, цвета или шрифта.

    Attributes:
        text (str): Отображаемый текст.
        color (Tuple[int, int, int]): Цвет текста в формате RGB.
        font_size (int): Размер шрифта в пунктах.
        font_path (Optional[Union[str, Path]]): Путь к файлу шрифта .ttf или None для системного шрифта.
        font (pygame.font.Font): Объект шрифта pygame.
    """

    def __init__(
        self,
        text: str = "",
        font_size: int = 24,
        color: Tuple[int, int, int] = (255, 255, 255),
        pos: Tuple[int, int] = (0, 0),
        font_name: Optional[Union[str, Path]] = None,
        speed: float = 0,
        sorting_order: int = 1000,
        anchor: Union[str, "Anchor", None] = None,
        scene: SpriteSceneInput = None,
        **sprite_kwargs,
    ):
        """Инициализирует текстовый спрайт.

        Args:
            text (str): Текст для отображения.
            font_size (int, optional): Размер шрифта в пунктах. По умолчанию 24.
            color (Tuple[int, int, int], optional): Цвет текста в формате RGB. По умолчанию (255, 255, 255).
            pos (Tuple[int, int], optional): Начальная позиция спрайта (x, y). По умолчанию (0, 0).
            font_name (Optional[Union[str, Path]], optional): Путь к файлу шрифта .ttf или None для системного шрифта. По умолчанию None.
            speed (float, optional): Базовая скорость движения спрайта. По умолчанию 0.
            sorting_order (int, optional): Порядок отрисовки (слой). По умолчанию 1000.
            anchor (str | Anchor, optional): Якорь для позиционирования. По умолчанию None (используется Anchor.CENTER).
            scene (Scene | str, optional): Сцена, в которой находится текстовый спрайт. По умолчанию None.
            **sprite_kwargs: Дополнительные аргументы, передаваемые в Sprite (например, auto_flip, stop_threshold).
        """
        # инициализируем Pygame Font-модуль
        pygame.font.init()
        self.auto_flip = False

        # Определяем якорь (если не передан, используем CENTER для обратной совместимости)
        if anchor is None:
            anchor = spritePro.Anchor.CENTER

        # сначала создаём базовый Sprite с временным изображением
        dummy = pygame.Surface((1, 1), pygame.SRCALPHA)
        super().__init__(
            sprite=dummy,
            pos=pos,
            speed=speed,
            sorting_order=sorting_order,
            anchor=anchor,
            scene=scene,
            **sprite_kwargs,
        )

        # сохраняем параметры текста
        self._text = _as_text(text)
        self._input_active = False
        self.color = color
        self.font_path = font_name
        self.font_size = font_size
        self.font: pygame.font.Font | None = None
        self._font_cache_key: tuple[str | None, int] | None = None
        self._render_cache_key: tuple[tuple[str | None, int], str, tuple[int, int, int]] | None = None

        # создаём и рендерим шрифт через set_font
        self.set_font(font_name, font_size)

    @property
    def input_active(self) -> bool:
        """Режим ввода: при True и пустом тексте отображается курсор «|»."""
        return self._input_active

    @input_active.setter
    def input_active(self, value: bool) -> None:
        self._input_active = bool(value)
        self.set_font(self.font_path, self.font_size)

    @property
    def text(self) -> str:
        """Текст спрайта.

        Returns:
            str: Текущий текст спрайта.
        """
        return self._text

    @text.setter
    def text(self, new_text: str) -> None:  # noqa: F811
        """Устанавливает новый текст спрайта.

        Args:
            new_text (str): Новый текст для отображения. Не строка (число, например счёт)
                показывается через str(); None — пустая строка.
        """
        # Раньше не-строка молча игнорировалась: `label.text = score` не менял надпись.
        self._text = _as_text(new_text)
        self.set_text()

    def input(self, k_delete: pygame.key = pygame.K_ESCAPE) -> str:
        """Обрабатывает ввод текста с клавиатуры.

        Обрабатывает ввод с клавиатуры для изменения содержимого текста, поддерживая
        backspace и пользовательскую клавишу удаления.

        Args:
            k_delete (pygame.key, optional): Клавиша для очистки текста. По умолчанию pygame.K_ESCAPE.

        Returns:
            str: Текущее содержимое текста после обработки ввода.
        """
        for e in spritePro.pygame_events:
            if e.type == pygame.KEYDOWN:
                if k_delete is not None and e.key == k_delete:
                    self.text = ""
                elif e.key == pygame.K_BACKSPACE:
                    self.text = self.text[:-1]
                else:
                    self.text += e.unicode
        return self.text

    def set_text(self, new_text: str = None) -> "TextSprite":
        """Обновляет текст спрайта и перерисовывает изображение.

        Args:
            new_text (str, optional): Новый текст для отображения. Если None, используется существующий текст. По умолчанию None.

        Returns:
            TextSprite: self для цепочек вызовов.
        """
        if new_text is not None:
            self._text = _as_text(new_text)
        self.set_font(self.font_path, self.font_size)
        return self

    def set_color(self, new_color: Tuple[int, int, int]) -> "TextSprite":
        """Обновляет цвет текста и перерисовывает изображение.

        Args:
            new_color (Tuple[int, int, int]): Новый цвет текста в формате RGB.

        Returns:
            TextSprite: self для цепочек вызовов.
        """
        self.color = new_color
        self.set_font(self.font_path, self.font_size)
        return self

    def set_font(self, font_name: Optional[Union[str, Path]], font_size: int) -> "TextSprite":
        """Устанавливает шрифт и размер, затем отрисовывает текст на новой поверхности.

        Поддерживает переносы строк (\\n): каждая строка рендерится отдельно и собирается в одно изображение.

        Args:
            font_name (Optional[Union[str, Path]]): Путь к файлу .ttf или None для системного шрифта.
            font_size (int): Размер шрифта в пунктах.

        Returns:
            TextSprite: self для цепочек вызовов.
        """
        self.font_size = font_size
        font_path = str(font_name) if font_name else None
        font_key = (font_path, font_size)
        if self._font_cache_key != font_key or self.font is None:
            cached_font = _FONT_CACHE.get(font_key)
            if cached_font is None:
                try:
                    if font_path:
                        cached_font = pygame.font.Font(font_path, font_size)
                    else:
                        cached_font = pygame.font.SysFont(None, font_size)
                except FileNotFoundError:
                    cached_font = pygame.font.SysFont("arial", font_size)
                _FONT_CACHE[font_key] = cached_font
            self.font = cached_font
            self._font_cache_key = font_key

        display_str = self._text if self._text else ("|" if self._input_active else "")
        render_key = (font_key, display_str, self.color)
        if self._render_cache_key == render_key:
            return self
        surf = self._render_text_multiline(display_str)
        self.set_image(surf)
        self._render_cache_key = render_key
        return self

    def _render_text_multiline(self, text: str, line_spacing: int = 2) -> pygame.Surface:
        """Рендерит текст с поддержкой \\n: несколько строк в одном изображении."""
        lines = text.split("\n") if text else (["|"] if self._input_active else [""])
        if not lines:
            lines = [""]
        line_surfs = [self.font.render(line or " ", True, self.color) for line in lines]
        max_w = max(s.get_width() for s in line_surfs)
        total_h = (
            sum(s.get_height() for s in line_surfs) + max(0, len(line_surfs) - 1) * line_spacing
        )
        surf = pygame.Surface((max_w, total_h), pygame.SRCALPHA)
        y = 0
        for srf in line_surfs:
            surf.blit(srf, (0, y))
            y += srf.get_height() + line_spacing
        return surf


if __name__ == "__main__":
    spritePro.init()
    screen = spritePro.get_screen(title="Text Demo")
    text_sprite = TextSprite(
        text="write text (escape: clear)",
        color=(0, 0, 0),
        font_size=32,
        pos=(spritePro.WH_C),
    )

    while True:
        spritePro.update(fill_color=(200, 200, 255))

        text_sprite.input()
