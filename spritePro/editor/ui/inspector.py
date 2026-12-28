"""Панель свойств (инспектор) справа."""

from __future__ import annotations

import os

import pygame

from .. import sprite_types
from . import theme


def _format_numeric_for_input(prop: str, value: float) -> str:
    if prop == "z_index":
        return str(int(round(value)))
    if prop in ("color_r", "color_g", "color_b"):
        return str(max(0, min(255, int(round(value)))))
    if prop in ("scale_x_percent", "scale_y_percent"):
        return str(max(0, min(999, int(round(value)))))
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text if text else "0"


def _draw_small_button(editor, rect: pygame.Rect, caption: str) -> None:
    mouse_pos = pygame.mouse.get_pos()
    hovered = rect.collidepoint(mouse_pos)
    pygame.draw.rect(
        editor.screen,
        (58, 58, 64) if hovered else (44, 44, 50),
        rect,
        border_radius=3,
    )
    cap = editor.font.render(caption, True, editor.colors["ui_text"])
    editor.screen.blit(cap, (rect.centerx - cap.get_width() // 2, rect.y + 1))


def _draw_property_input_box(
    editor,
    name: str,
    rect: pygame.Rect,
    value_display: str,
    *,
    placeholder: str = "",
) -> None:
    def _single_line_preview(value: str) -> str:
        return value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " \\n ")

    active = editor._active_text_input == name
    hovered = rect.collidepoint(pygame.mouse.get_pos())
    bg = (
        theme.COLORS["ui_input_bg_active"]
        if active
        else theme.COLORS["ui_input_bg_hover"]
        if hovered
        else theme.COLORS["ui_input_bg"]
    )
    border = editor.colors["ui_accent"] if active else theme.COLORS["ui_input_border"]
    pygame.draw.rect(editor.screen, bg, rect, border_radius=3)
    pygame.draw.rect(editor.screen, border, rect, 1, border_radius=3)
    text_color = (235, 235, 240)
    if active:
        display = f"{_single_line_preview(editor._text_input_buffers.get(name, ''))}|"
    else:
        display = _single_line_preview(value_display)
        if not display and placeholder:
            display = placeholder
            text_color = (145, 145, 155)
    text_surface = editor.font.render(display, True, text_color)
    editor.screen.blit(text_surface, (rect.x + 3, rect.y + 2))


def _draw_multiline_property_input_box(
    editor,
    name: str,
    rect: pygame.Rect,
    value_display: str,
    *,
    placeholder: str = "",
) -> None:
    active = editor._active_text_input == name
    hovered = rect.collidepoint(pygame.mouse.get_pos())
    bg = (
        theme.COLORS["ui_input_bg_active"]
        if active
        else theme.COLORS["ui_input_bg_hover"]
        if hovered
        else theme.COLORS["ui_input_bg"]
    )
    border = editor.colors["ui_accent"] if active else theme.COLORS["ui_input_border"]
    pygame.draw.rect(editor.screen, bg, rect, border_radius=4)
    pygame.draw.rect(editor.screen, border, rect, 1, border_radius=4)

    text_color = (235, 235, 240)
    raw_value = editor._text_input_buffers.get(name, "") if active else value_display
    normalized = raw_value.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines:
        lines = [""]
    if len(lines) == 1 and not lines[0] and placeholder:
        lines = [placeholder]
        text_color = (145, 145, 155)
    elif active:
        lines[-1] = f"{lines[-1]}|"

    line_height = editor.font.get_linesize()
    y = rect.y + 4
    for line in lines:
        text_surface = editor.font.render(line if line else " ", True, text_color)
        editor.screen.blit(text_surface, (rect.x + 5, y))
        y += line_height


def _render_property_row(editor, x: int, y: int, label: str, value: str) -> int:
    label_text = editor.font.render(label, True, editor.colors["ui_text"])
    value_text = editor.font.render(value, True, (150, 150, 150))
    right_w = theme.UI_RIGHT_WIDTH
    editor.screen.blit(label_text, (x + 10, y))
    editor.screen.blit(value_text, (x + right_w - value_text.get_width() - 10, y))
    return y + theme.INSPECTOR_ROW_HEIGHT


def _render_name_row(editor, x: int, y: int, name_value: str) -> int:
    right_w = theme.UI_RIGHT_WIDTH
    editor.screen.blit(
        editor.font.render("Name", True, editor.colors["ui_text"]),
        (x + 10, y),
    )
    input_name = "prop_input_name"
    input_rect = pygame.Rect(x + 70, y + 1, right_w - 80, 18)
    value_display = name_value or "New Object"
    if len(value_display) > 32:
        value_display = value_display[:29] + "..."
    editor._property_input_rects[input_name] = input_rect
    _draw_property_input_box(editor, input_name, input_rect, value_display)
    editor._inspector_actions.append(
        (
            input_rect,
            lambda n=input_name, v=name_value or "": editor._activate_text_input(n, v, "text"),
        ),
    )
    return y + theme.INSPECTOR_ROW_HEIGHT


def _render_text_row(editor, x: int, y: int, text_value: str) -> int:
    right_w = theme.UI_RIGHT_WIDTH
    normalized = text_value.replace("\r\n", "\n").replace("\r", "\n")
    active = editor._active_text_input == "prop_input_text"
    raw_value = editor._text_input_buffers.get("prop_input_text", normalized) if active else normalized
    line_count = max(1, len(raw_value.split("\n")))
    line_height = editor.font.get_linesize()
    visible_lines = max(1, min(6, line_count))
    input_height = max(22, visible_lines * line_height + 8)
    editor.screen.blit(
        editor.font.render("Text", True, editor.colors["ui_text"]),
        (x + 10, y),
    )
    input_name = "prop_input_text"
    input_rect = pygame.Rect(x + 70, y + 1, right_w - 80, input_height)
    editor._property_input_rects[input_name] = input_rect
    _draw_multiline_property_input_box(
        editor,
        input_name,
        input_rect,
        normalized,
        placeholder="New Text",
    )
    editor._inspector_actions.append(
        (
            input_rect,
            lambda n=input_name, v=text_value: editor._activate_text_input(n, v, "text"),
        ),
    )
    return y + input_rect.height + 4


def _render_section_header(editor, x: int, y: int, title: str) -> int:
    if y > theme.UI_TOP_HEIGHT + 40:
        y += 4
    line_y = y + 8
    pygame.draw.line(
        editor.screen,
        editor.colors["ui_border"],
        (x + 10, line_y),
        (x + theme.UI_RIGHT_WIDTH - 10, line_y),
        1,
    )
    title_surface = editor.font_bold.render(title, True, (180, 180, 188))
    title_bg = pygame.Rect(x + 8, y, title_surface.get_width() + 10, 16)
    pygame.draw.rect(editor.screen, editor.colors["ui_bg"], title_bg)
    editor.screen.blit(title_surface, (x + 13, y - 1))
    return y + 18


def _render_numeric_property_row(
    editor,
    x: int,
    y: int,
    label: str,
    value: float,
    dec_step: float,
    inc_step: float,
    prop: str,
    *,
    target_camera: bool = False,
    value_type: str = "float",
) -> int:
    right_w = theme.UI_RIGHT_WIDTH
    editor.screen.blit(
        editor.font.render(label, True, editor.colors["ui_text"]),
        (x + 10, y),
    )
    minus_rect = pygame.Rect(x + right_w - theme.INSPECTOR_INPUT_OFFSET_RIGHT, y + 1, 18, 18)
    input_rect = pygame.Rect(x + right_w - 90, y + 1, 60, 18)
    plus_rect = pygame.Rect(x + right_w - 24, y + 1, 18, 18)
    input_name = f"prop_input_{prop}"
    if target_camera:
        value_str = _format_camera_for_input(prop, value)
    else:
        value_str = _format_numeric_for_input(prop, value)
    editor._property_input_rects[input_name] = input_rect
    _draw_property_input_box(editor, input_name, input_rect, value_str)
    _draw_small_button(editor, minus_rect, "-")
    _draw_small_button(editor, plus_rect, "+")
    editor._inspector_actions.append(
        (
            input_rect,
            lambda n=input_name, v=value_str, t=value_type: editor._activate_text_input(n, v, t),
        ),
    )
    editor._inspector_actions.append(
        (minus_rect, lambda p=prop, d=dec_step: editor._adjust_selected_property(p, d))
    )
    editor._inspector_actions.append(
        (plus_rect, lambda p=prop, d=inc_step: editor._adjust_selected_property(p, d))
    )
    return y + theme.INSPECTOR_ROW_HEIGHT


def _render_toggle_property_row(
    editor,
    x: int,
    y: int,
    label: str,
    value: bool,
    prop: str,
) -> int:
    right_w = theme.UI_RIGHT_WIDTH
    editor.screen.blit(
        editor.font.render(label, True, editor.colors["ui_text"]),
        (x + 10, y),
    )
    btn_rect = pygame.Rect(
        x + right_w - theme.INSPECTOR_TOGGLE_BTN_OFFSET, y + 1, theme.INSPECTOR_TOGGLE_BTN_WIDTH, 18
    )
    color = editor.colors["ui_accent"] if value else (55, 55, 62)
    fg = theme.COLORS["ui_selected_bg"] if value else editor.colors["ui_text"]
    pygame.draw.rect(editor.screen, color, btn_rect, border_radius=3)
    text = editor.font.render("ON" if value else "OFF", True, fg)
    editor.screen.blit(text, (btn_rect.centerx - text.get_width() // 2, y + 2))
    editor._inspector_actions.append((btn_rect, lambda p=prop: editor._toggle_selected_property(p)))
    return y + theme.INSPECTOR_ROW_HEIGHT


def _render_dropdown_row(
    editor, x: int, y: int, label: str, current_key: str, prop: str, labels: dict | None = None
) -> int:
    if labels is None:
        labels = sprite_types.SHAPE_LABELS
    right_w = theme.UI_RIGHT_WIDTH
    editor.screen.blit(
        editor.font.render(label, True, editor.colors["ui_text"]),
        (x + 10, y),
    )
    display = labels.get(current_key, current_key)
    btn_rect = pygame.Rect(x + right_w - 120, y + 1, 110, 18)
    pygame.draw.rect(editor.screen, (50, 50, 56), btn_rect, border_radius=3)
    pygame.draw.rect(editor.screen, theme.COLORS["ui_input_border"], btn_rect, 1, border_radius=3)
    txt = editor.font.render(display + "  \u25bc", True, editor.colors["ui_text"])
    editor.screen.blit(txt, (btn_rect.x + 4, btn_rect.y + 1))
    editor._inspector_actions.append((btn_rect, lambda p=prop: editor._cycle_inspector_dropdown(p)))
    return y + theme.INSPECTOR_ROW_HEIGHT


def _format_camera_for_input(prop: str, value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") or "0"


def _render_camera_inspector(editor, x: int) -> None:
    """Камера на сцене: редактируется только игровая камера (прямоугольник). Вид редактора — только отображение."""
    editor._sync_scene_camera()
    cam = editor.scene.camera
    y = theme.UI_TOP_HEIGHT + 40
    # Игровая камера (прямоугольник в игре) — редактируемые поля
    y = _render_numeric_property_row(
        editor,
        x,
        y,
        "Game X",
        cam.game_x,
        -50.0,
        50.0,
        "game_x",
        target_camera=True,
    )
    y = _render_numeric_property_row(
        editor,
        x,
        y,
        "Game Y",
        cam.game_y,
        -50.0,
        50.0,
        "game_y",
        target_camera=True,
    )
    y = _render_numeric_property_row(
        editor,
        x,
        y,
        "Game Zoom",
        cam.game_zoom * 100,
        -10.0,
        10.0,
        "game_zoom_pct",
        target_camera=True,
    )
    y += 8
    copy_btn = editor.font.render("Copy scene → game", True, theme.COLORS["camera_frame"])
    copy_w = copy_btn.get_width() + 12
    copy_h = copy_btn.get_height() + 6
    editor._camera_preview_copy_rect = pygame.Rect(x + 10, y, copy_w, copy_h)
    pygame.draw.rect(editor.screen, (40, 45, 50), editor._camera_preview_copy_rect, border_radius=3)
    pygame.draw.rect(
        editor.screen,
        theme.COLORS["camera_info_border"],
        editor._camera_preview_copy_rect,
        1,
        border_radius=3,
    )
    editor.screen.blit(
        copy_btn, (editor._camera_preview_copy_rect.x + 6, editor._camera_preview_copy_rect.y + 3)
    )
    editor._inspector_actions.append(
        (editor._camera_preview_copy_rect, editor._copy_scene_camera_to_game)
    )
    y = editor._camera_preview_copy_rect.bottom + 10
    # Вид редактора (только отображение, не меняет камеру редактора при правке объекта Camera)
    y = _render_property_row(
        editor,
        x,
        y,
        "Scene (view)",
        f"({cam.scene_x:.0f}, {cam.scene_y:.0f}) {cam.scene_zoom * 100:.0f}%",
    )


def render(editor) -> None:
    x = editor.width - theme.UI_RIGHT_WIDTH
    right_w = theme.UI_RIGHT_WIDTH
    top = theme.UI_TOP_HEIGHT
    bottom = theme.UI_BOTTOM_HEIGHT
    height = editor.height

    rect = pygame.Rect(x, top, right_w, height - top - bottom)
    pygame.draw.rect(editor.screen, editor.colors["ui_bg"], rect)
    pygame.draw.line(
        editor.screen,
        editor.colors["ui_border"],
        (x, top),
        (x, height - bottom),
        1,
    )
    editor.screen.blit(
        editor.font_bold.render("Properties", True, editor.colors["ui_text"]),
        (x + 10, top + 10),
    )
    editor._inspector_actions = []
    editor._property_input_rects = {}

    if editor.camera_selected:
        _render_camera_inspector(editor, x)
        return
    if not editor.selected_objects:
        hint = editor.font.render("No selection", True, (100, 100, 100))
        editor.screen.blit(hint, (x + 10, top + 40))
        return

    obj = editor.selected_objects[0]
    shape = getattr(obj, "sprite_shape", "image")
    is_image = shape == sprite_types.SHAPE_IMAGE
    is_text = shape == sprite_types.SHAPE_TEXT
    is_button = shape == sprite_types.SHAPE_BUTTON
    y = top + 40
    y = _render_name_row(editor, x, y, obj.name)
    if is_text:
        y = _render_section_header(editor, x, y + 2, "Text")
        y = _render_text_row(editor, x, y, str((obj.custom_data or {}).get("text", "New Text")))
    elif is_button:
        y = _render_section_header(editor, x, y + 2, "Button")
        if "text" in (obj.custom_data or {}):
            # Legacy-кнопка: надпись в custom_data; новые хранят её в дочернем Text
            y = _render_text_row(editor, x, y, str(obj.custom_data.get("text", "")))
        else:
            y = _render_property_row(editor, x, y, "Text", "child Text object")
    y = _render_section_header(editor, x, y + 2, "Transform")
    y = _render_numeric_property_row(
        editor, x, y, "Position X", obj.transform.x, -10.0, 10.0, "x"
    )
    y = _render_numeric_property_row(
        editor, x, y, "Position Y", obj.transform.y, -10.0, 10.0, "y"
    )
    y = _render_numeric_property_row(
        editor, x, y, "Rotation", obj.transform.rotation, -5.0, 5.0, "rotation"
    )
    if is_image or is_text:
        y = _render_numeric_property_row(
            editor,
            x,
            y,
            "Scale X %",
            obj.transform.scale_x * 100,
            -10.0,
            10.0,
            "scale_x_percent",
            value_type="int",
        )
        y = _render_numeric_property_row(
            editor,
            x,
            y,
            "Scale Y %",
            obj.transform.scale_y * 100,
            -10.0,
            10.0,
            "scale_y_percent",
            value_type="int",
        )
    else:
        y = _render_numeric_property_row(
            editor, x, y, "Scale X", obj.transform.scale_x, -0.1, 0.1, "scale_x"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Scale Y", obj.transform.scale_y, -0.1, 0.1, "scale_y"
        )
    native_w, native_h = editor._get_object_native_size(obj)
    size_x, size_y = editor._get_object_display_size(obj)
    y = _render_section_header(editor, x, y + 2, "Layout")
    if is_image:
        y = _render_property_row(editor, x, y, "Image Size (px)", f"{native_w} x {native_h}")
    elif is_text:
        y = _render_property_row(editor, x, y, "Text Size (px)", f"{native_w} x {native_h}")
    y = _render_numeric_property_row(editor, x, y, "Size X", size_x, -8.0, 8.0, "width")
    y = _render_numeric_property_row(editor, x, y, "Size Y", size_y, -8.0, 8.0, "height")
    y = _render_section_header(editor, x, y + 2, "Appearance")
    y = _render_dropdown_row(editor, x, y, "Sprite Type", shape, "sprite_shape")
    if shape == "image":
        sprite_text = os.path.basename(obj.sprite_path) if obj.sprite_path else "None"
        if len(sprite_text) > 16:
            sprite_text = sprite_text[:13] + "..."
        editor.screen.blit(
            editor.font.render("Sprite", True, editor.colors["ui_text"]),
            (x + 10, y),
        )
        browse_rect = pygame.Rect(x + right_w - 62, y + 1, 52, 18)
        _draw_small_button(editor, browse_rect, "Browse...")
        editor._inspector_actions.append((browse_rect, editor._browse_sprite_path_for_selected))
        label_short = editor.font.render(sprite_text, True, (150, 150, 150))
        editor.screen.blit(label_short, (x + right_w - 72 - label_short.get_width(), y))
        y += theme.INSPECTOR_ROW_HEIGHT
    elif is_text:
        y = _render_section_header(editor, x, y + 2, "Font")
        font_size = int((obj.custom_data or {}).get("font_size", 28))
        y = _render_numeric_property_row(
            editor,
            x,
            y,
            "Font Size",
            float(font_size),
            -1.0,
            1.0,
            "font_size",
            value_type="int",
        )
        y = _render_property_row(editor, x, y, "Font Family", "Default")
        y = _render_property_row(editor, x, y, "Alignment", "Left (planned)")
        y = _render_section_header(editor, x, y + 2, "Text Color")
        color = getattr(obj, "sprite_color", (255, 255, 255))
        y = _render_numeric_property_row(
            editor, x, y, "Color R", float(color[0]), -10, 10, "color_r", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color G", float(color[1]), -10, 10, "color_g", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color B", float(color[2]), -10, 10, "color_b", value_type="int"
        )
    elif is_button:
        if "text" in (obj.custom_data or {}):
            y = _render_section_header(editor, x, y + 2, "Font")
            font_size = int(
                (obj.custom_data or {}).get("font_size", sprite_types.BUTTON_DEFAULT_FONT_SIZE)
            )
            y = _render_numeric_property_row(
                editor,
                x,
                y,
                "Font Size",
                float(font_size),
                -1.0,
                1.0,
                "font_size",
                value_type="int",
            )
            y = _render_section_header(editor, x, y + 2, "Text Color")
            text_color = (
                (obj.custom_data or {}).get("text_color") or sprite_types.BUTTON_DEFAULT_TEXT_COLOR
            )
            y = _render_numeric_property_row(
                editor, x, y, "Color R", float(text_color[0]), -10, 10, "text_color_r", value_type="int"
            )
            y = _render_numeric_property_row(
                editor, x, y, "Color G", float(text_color[1]), -10, 10, "text_color_g", value_type="int"
            )
            y = _render_numeric_property_row(
                editor, x, y, "Color B", float(text_color[2]), -10, 10, "text_color_b", value_type="int"
            )
        y = _render_section_header(editor, x, y + 2, "Background")
        color = getattr(obj, "sprite_color", sprite_types.BUTTON_DEFAULT_BG_COLOR)
        y = _render_numeric_property_row(
            editor, x, y, "Color R", float(color[0]), -10, 10, "color_r", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color G", float(color[1]), -10, 10, "color_g", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color B", float(color[2]), -10, 10, "color_b", value_type="int"
        )
    else:
        y = _render_section_header(editor, x, y + 2, "Color")
        color = getattr(obj, "sprite_color", (255, 255, 255))
        y = _render_numeric_property_row(
            editor, x, y, "Color R", float(color[0]), -10, 10, "color_r", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color G", float(color[1]), -10, 10, "color_g", value_type="int"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Color B", float(color[2]), -10, 10, "color_b", value_type="int"
        )
    y = _render_section_header(editor, x, y + 2, "Scene")
    y = _render_numeric_property_row(
        editor,
        x,
        y,
        "Sorting Order",
        float(obj.z_index),
        -1.0,
        1.0,
        "z_index",
        value_type="int",
    )
    y = _render_toggle_property_row(editor, x, y, "Screen Space", obj.screen_space, "screen_space")
    y = _render_section_header(editor, x, y + 2, "Physics")
    physics_type = getattr(obj, "physics_type", "none")
    y = _render_dropdown_row(
        editor, x, y, "Physics", physics_type, "physics_type", labels=sprite_types.PHYSICS_LABELS
    )
    if physics_type != "none":
        mass = getattr(obj, "physics_mass", 1.0)
        friction = getattr(obj, "physics_friction", 0.98)
        bounce = getattr(obj, "physics_bounce", 0.5)
        y = _render_numeric_property_row(
            editor, x, y, "Mass", float(mass), -0.5, 0.5, "physics_mass"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Friction", float(friction), -0.05, 0.05, "physics_friction"
        )
        y = _render_numeric_property_row(
            editor, x, y, "Bounce", float(bounce), -0.1, 0.1, "physics_bounce"
        )
    y = _render_section_header(editor, x, y + 2, "State")
    y = _render_toggle_property_row(editor, x, y, "Active", obj.active, "active")
    y = _render_toggle_property_row(editor, x, y, "Locked", obj.locked, "locked")


def handle_click(editor, pos) -> bool:
    for rect, action in editor._inspector_actions:
        if rect.collidepoint(pos.x, pos.y):
            action()
            return True
    return True
