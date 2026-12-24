"""Регрессия строковых якорей (3.13.2): 'TOP_LEFT', 'top_left', 'topleft' распознаются."""

import pytest

import spritePro as s
from spritePro.constants import resolve_anchor


class TestResolveAnchor:
    def test_accepts_enum_member(self):
        assert resolve_anchor(s.Anchor.TOP_LEFT) is s.Anchor.TOP_LEFT

    def test_accepts_value_string(self):
        assert resolve_anchor("topleft") is s.Anchor.TOP_LEFT

    def test_accepts_name_string_upper(self):
        assert resolve_anchor("TOP_LEFT") is s.Anchor.TOP_LEFT

    def test_accepts_name_string_lower(self):
        assert resolve_anchor("top_left") is s.Anchor.TOP_LEFT

    def test_unknown_raises(self):
        with pytest.raises(ValueError):
            resolve_anchor("bogus")


class TestStringAnchorOnSprite:
    def test_constructor_with_name_string_sets_topleft(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(7, 9), anchor="TOP_LEFT")
        assert sprite.rect.topleft == (7, 9)
        assert sprite.anchor == s.Anchor.TOP_LEFT

    def test_constructor_with_value_string_sets_topleft(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(7, 9), anchor="topleft")
        assert sprite.rect.topleft == (7, 9)

    def test_set_position_with_bottomleft(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(0, 0))
        sprite.set_position((7, 9), anchor="BOTTOM_LEFT")
        assert sprite.rect.bottomleft == (7, 9)

    def test_anchor_setter_accepts_name_string(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(0, 0))
        sprite.anchor = "TOP_RIGHT"
        assert sprite.anchor == s.Anchor.TOP_RIGHT

    def test_unknown_anchor_in_set_position_raises(self, clean_game):
        sprite = s.Sprite("", size=(20, 20), pos=(0, 0))
        with pytest.raises(ValueError):
            sprite.set_position((0, 0), anchor="bogus")
