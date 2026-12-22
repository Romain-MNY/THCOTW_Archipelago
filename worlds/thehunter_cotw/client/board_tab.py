"""Draws the Tracker tab: a second row with Reserves and Equipment, over the selected page. board.py decides what to show.

Only imported when there is a window, after kvui.
"""
import asyncio
import os
import time
from typing import Callable, Dict, List, Optional, Tuple

from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics.opengl_utils import gl_has_texture_format
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivymd import fonts_path
from Utils import async_start

from . import pictures
from .board import Board, Feed, Mark, Row, Section, Tile, rows
from .client import logger, online
from ..data.gamedata import load_pictures

NO_PICTURES = "Game pictures not found. Names only."
RETRY = 60         # seconds before looking again for pictures that were not found: Steam may be updating the game
GAP = 6            # between tiles, in dp like every size here
BAND, TITLE, EMPTY, NAME, MARK = 76, 34, 28, 24, 22
TICK = "[font=CotwIcons]\U000F012C[/font]"  # the client's own font has no tick
LabelBase.register("CotwIcons", os.path.join(fonts_path, "materialdesignicons-webfont.ttf"))

Builder.load_string("""
#:set COTW_GREEN (.31, .68, .41, 1)
<FlatButton>:
    color: app.theme_cls.primaryColor if self.active else (1, 1, 1, 1)
    canvas.before:
        Color:
            rgba: app.theme_cls.secondaryContainerColor if self.active else app.theme_cls.surfaceContainerColor
        Rectangle:
            pos: self.pos
            size: self.size
<HintButton>:
    text: "Ask hint"
    active: True
    color: 1, 1, 1, 1
    size_hint: None, None
    size: dp(96), dp(34)
    canvas.after:
        Color:
            rgba: 1, 1, 1, .8
        Line:
            rectangle: self.x + 1, self.y + 1, self.width - 2, self.height - 2
            width: dp(1)
<Bar>:
    canvas:
        Color:
            rgba: app.theme_cls.surfaceContainerHighestColor
        Rectangle:
            pos: self.x, self.center_y - dp(3)
            size: self.width, dp(6)
        Color:
            rgba: COTW_GREEN
        Rectangle:
            pos: self.x, self.center_y - dp(3)
            size: self.width * self.part, dp(6)
<Text@Label>:
    font_size: dp(13)
    text_size: self.size
    halign: "left"
    valign: "middle"
    shorten: True
    shorten_from: "right"
<MarkLabel>:
    font_size: dp(12)
    markup: True
    text_size: self.width - dp(12), self.height
    halign: "left"
    valign: "middle"
    shorten: True
    shorten_from: "right"
    color: (.66, .94, .73, 1) if self.on else (1, .82, .63, 1) if self.warn else (.6, .61, .66, 1)
    canvas.before:
        Color:
            rgba: (.12, .29, .17, 1) if self.on else (.3, .18, .08, 1) if self.warn else (0, 0, 0, 0)
        Rectangle:
            pos: self.pos
            size: self.size
<TileView>:
    size_hint: None, None
    canvas.before:
        Color:
            rgba: app.theme_cls.surfaceContainerHighColor
        Rectangle:
            pos: self.pos
            size: self.size
        Color:
            rgba: (1, 1, 1, 1 if self.bright else .28) if self.texture else (0, 0, 0, 0)
        Rectangle:
            texture: self.texture
            pos: self.x, self.top - self.width / 2
            size: self.width, self.width / 2
    canvas.after:
        Color:
            rgba: COTW_GREEN if self.done else (0, 0, 0, 0)
        Line:
            rectangle: self.x + 1, self.y + 1, self.width - 2, self.height - 2
            width: dp(1)
    Label:
        text: root.name
        font_size: dp(12.5)
        color: (1, 1, 1, 1) if root.bright else (.66, .67, .72, 1)
        size: root.width - dp(12), root.name_height
        text_size: self.size
        pos: root.x + dp(6), root.top - root.width / 2 - root.name_height
        halign: "left"
        valign: "middle"
        line_height: .95
        shorten: root.name_lines == 1
        shorten_from: "right"
        max_lines: root.name_lines
    Label:
        text: root.tick
        markup: True
        font_size: dp(14)
        size: dp(22), dp(20)
        pos: root.right - self.width, root.top - self.height
        color: .02, .13, .05, 1
        canvas.before:
            Color:
                rgba: COTW_GREEN if root.tick else (0, 0, 0, 0)
            Rectangle:
                pos: self.pos
                size: self.size
<BandRow>:
    orientation: "horizontal"
    spacing: dp(12)
    padding: 0, dp(8), 0, dp(2)
    canvas.before:
        Color:
            rgba: app.theme_cls.surfaceContainerHighColor
        Rectangle:
            pos: self.x, self.y + dp(2)
            size: self.width, self.height - dp(10)
        Color:
            rgba: COTW_GREEN if self.bright else (.35, .36, .42, 1)
        Rectangle:
            pos: self.x, self.y + dp(2)
            size: dp(4), self.height - dp(10)
        Color:
            rgba: (1, 1, 1, 1 if self.bright else .28) if self.texture else (0, 0, 0, 0)
        Rectangle:
            texture: self.texture
            pos: self.x + dp(4), self.y + dp(2)
            size: (self.height - dp(10)) * 25 / 16, self.height - dp(10)
    Widget:
        size_hint_x: None
        width: (root.height - dp(10)) * 25 / 16 + dp(4)
    BoxLayout:
        orientation: "vertical"
        padding: 0, dp(10)
        Text:
            text: root.title
            bold: True
            font_size: dp(15)
        Text:
            text: root.note
            color: .75, .76, .81, 1
<TitleRow>:
    text: "[b]%s[/b]   [color=bfc2cf]%s[/color]" % (self.title, self.note)
    markup: True
    font_size: dp(14)
    text_size: self.size
    halign: "left"
    valign: "middle"
<EmptyRow>:
    text: "Nothing here with this filter."
    color: .66, .67, .72, 1
    font_size: dp(13)
    text_size: self.size
    halign: "left"
    valign: "middle"
<Page>:
    orientation: "vertical"
    view: view
    grid: grid
    BoxLayout:
        size_hint_y: None
        height: dp(42)
        padding: dp(10), dp(7)
        spacing: dp(10)
        Text:
            text: root.goal
            bold: True
            size_hint_x: None
            width: self.texture_size[0] if root.goal else 0
            text_size: None, self.height
            shorten: False
        Bar:
            part: root.goal_part
            opacity: 1 if root.goal else 0
            size_hint_max_x: dp(130)
        Widget:
        FlatButton:
            text: "All"
            active: root.show == self.text
            on_release: root.show = self.text
            size_hint_x: None
            width: dp(64)
        FlatButton:
            text: "Missing"
            active: root.show == self.text
            on_release: root.show = self.text
            size_hint_x: None
            width: dp(72)
        FlatButton:
            text: "Done"
            active: root.show == self.text
            on_release: root.show = self.text
            size_hint_x: None
            width: dp(64)
    Text:
        text: root.message
        color: 1, .82, .63, 1
        size_hint_y: None
        height: dp(24) if root.message else 0
        opacity: 1 if root.message else 0
        padding: dp(10), 0
    RecycleView:
        id: view
        bar_width: dp(10)
        scroll_type: ["bars", "content"]
        RecycleBoxLayout:
            id: grid
            orientation: "vertical"
            padding: dp(10), 0, dp(16), dp(10)
            spacing: dp(6)
            default_size: None, dp(30)
            default_size_hint: 1, None
            size_hint_y: None
            height: self.minimum_height
            key_viewclass: "viewclass"
            key_size: "row_size"
<Tracker>:
    orientation: "vertical"
""")


class Pictures:
    """The textures of this run's pictures, loaded once from the player's game. None: this PC cannot show it."""

    def __init__(self):
        self.textures: Dict[Tuple[str, str], Optional[Texture]] = {}
        self.version, self.missing = 0, False
        self._table, self._asked, self._task = load_pictures(), set(), None
        self._retry, self._failed = 0., False

    def get(self, pic: Tuple[str, str]) -> Optional[Texture]:
        return self.textures.get(pic)

    def want(self, pics: set) -> None:
        absent = pics - self.textures.keys()
        if absent and (self._task is None or self._task.done()) \
                and (absent - self._asked or time.monotonic() >= self._retry):
            self._asked |= absent
            self._task = asyncio.create_task(self._load(absent))

    async def _load(self, pics: set) -> None:
        try:
            hashes = {p: self._table[p[0]][p[1]] for p in pics}
            folder = await asyncio.to_thread(pictures.archives_folder)
            found = await asyncio.to_thread(pictures.read_pictures, folder, set(hashes.values()))
            made = {h: _texture(p) for h, p in found.items()}  # textures belong to the window's thread
            self.textures.update({p: made[h] for p, h in hashes.items() if h in made})
            self.version += bool(made)
        except Exception:
            if not self._failed:
                self._failed = True
                logger.exception("The tracker's pictures could not be loaded")
        self.missing = not any(self.textures.values())
        self._retry = time.monotonic() + RETRY


def _texture(p: pictures.Picture) -> Optional[Texture]:
    if not gl_has_texture_format(p.fmt):
        return None
    try:
        size = p.width, p.height
        t = Texture.create(size=size, colorfmt=p.fmt, mipmap=False)
        t.blit_buffer(p.data, size=size, colorfmt=p.fmt)
        t.flip_vertical()
        return t
    except Exception:  # this tile keeps its name only
        return None


class FlatButton(ButtonBehavior, Label):
    active = BooleanProperty(False)


class HintButton(FlatButton):
    """Opens at the mouse, over everything. Any click or scroll closes it; a click on it also asks."""

    def __init__(self, mouse: Tuple[float, float], **kwargs):
        super().__init__(**kwargs)
        self.pos = min(mouse[0], Window.width - self.width), max(0, mouse[1] - self.height)
        Window.bind(on_resize=self.close)
        Window.add_widget(self)

    def close(self, *_):
        Window.unbind(on_resize=self.close)
        Window.remove_widget(self)

    def on_touch_down(self, touch):
        if super().on_touch_down(touch):
            return True
        self.close()
        return False  # the click still does what it was for


class Bar(Widget):
    part = NumericProperty(0)


class MarkLabel(Label):
    on = BooleanProperty(False)
    warn = BooleanProperty(False)

    def show(self, mark: Mark) -> None:
        self.on, self.warn = mark.on, mark.warn
        self.text = f"{TICK if mark.on else '–'} {mark.text}"


class TileView(Widget):
    texture = ObjectProperty(None, allownone=True)
    name = StringProperty()
    tick = StringProperty()
    bright = BooleanProperty(False)
    done = BooleanProperty(False)
    hint = StringProperty()
    name_height = NumericProperty(0)
    name_lines = NumericProperty(1)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.marks: List[MarkLabel] = []

    def show(self, tile: Tile, texture: Optional[Texture]) -> None:
        self.texture, self.name, self.bright, self.done = texture, tile.name, tile.bright, tile.done
        self.hint = tile.hint
        self.tick = TICK if tile.done and not tile.marks else ""
        self.name_lines, self.name_height = (2, dp(NAME) * 1.5) if tile.marks else (1, dp(NAME))
        while len(self.marks) < len(tile.marks):
            self.marks.append(MarkLabel(size_hint=(None, None)))
            self.add_widget(self.marks[-1])
        while len(self.marks) > len(tile.marks):
            self.remove_widget(self.marks.pop())
        first = min(2, len(self.marks))  # Obtained and Hunted share a line
        y = self.top - self.width / 2 - self.name_height - dp(MARK)
        for i, (label, mark) in enumerate(zip(self.marks, tile.marks)):
            label.show(mark)
            label.size = (self.width / first if i < 2 else self.width), dp(MARK)
            label.pos = self.x + (i * self.width / first if i < 2 else 0), y - (0 if i < 2 else dp(MARK))


def tile_height(width: float, tile: Tile) -> float:
    lines = (len(tile.marks) + 1) // 2
    return width / 2 + (dp(NAME) * 1.5 if tile.marks else dp(NAME)) + lines * dp(MARK)


class TilesRow(Widget):
    """One line of tiles. Its TileViews are reused: making new ones while scrolling is seven times slower."""
    row = ObjectProperty(None, allownone=True)
    columns = NumericProperty(1)
    version = NumericProperty(0)
    art = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.pool: List[TileView] = []
        place = Clock.create_trigger(self.place, -1)
        self.bind(pos=place, size=place, row=place, columns=place, version=place)

    def place(self, *_):
        tiles = self.row.tiles if self.row else ()
        while len(self.pool) < len(tiles):
            self.pool.append(TileView())
        for view in self.pool[len(tiles):]:
            if view.parent:
                self.remove_widget(view)
        width = (self.width - dp(GAP) * (self.columns - 1)) / self.columns
        for i, (view, tile) in enumerate(zip(self.pool, tiles)):
            view.size = width, self.height
            view.pos = self.x + i * (width + dp(GAP)), self.y
            view.show(tile, self.art.get(tile.pic))
            if not view.parent:
                self.add_widget(view)


class BandRow(BoxLayout):
    title = StringProperty()
    note = StringProperty()
    bright = BooleanProperty(True)
    hint = StringProperty()
    texture = ObjectProperty(None, allownone=True)


class TitleRow(Label):
    title = StringProperty()
    note = StringProperty()


class EmptyRow(Label):
    pass


class Page(BoxLayout):
    goal = StringProperty()
    goal_part = NumericProperty(0)
    message = StringProperty()
    show = StringProperty("All")
    view = ObjectProperty()
    grid = ObjectProperty()

    def __init__(self, art: Pictures, tile_width: int, **kwargs):
        super().__init__(**kwargs)
        self.art, self.tile_width = art, tile_width
        self.sections: Tuple[Section, ...] = ()
        self._drawn, self._height = None, 0
        redraw = Clock.create_trigger(self.redraw)
        self.view.bind(width=redraw)
        self.bind(show=self.filtered)

    def filtered(self, *_):
        self.redraw()
        self.view.scroll_y = 1

    def redraw(self, *_):
        left, _, right, bottom = self.grid.padding
        inner = self.view.width - left - right
        columns = max(1, int(inner // dp(self.tile_width)))
        state = self.sections, self.show, columns, inner, self.art.version
        if state == self._drawn or inner <= 0:
            return
        self._drawn = state
        width = (inner - dp(GAP) * (columns - 1)) / columns
        data = [self._item(r, columns, width) for r in rows(self.sections, self.show, columns)]
        height = sum(d["row_size"][1] for d in data) + dp(GAP) * max(0, len(data) - 1) + bottom
        above = (1 - self.view.scroll_y) * max(0, self._height - self.view.height)  # keep the same rows on screen
        self.view.data, self._height = data, height
        if above and height > self.view.height:
            self.view.scroll_y = max(0., 1 - above / (height - self.view.height))

    def _item(self, r: Row, columns: int, width: float) -> dict:
        if r.kind == "tiles":
            return {"viewclass": "TilesRow", "row_size": (None, tile_height(width, r.tiles[0])), "row": r, "columns": columns,
                    "art": self.art, "version": self.art.version}
        if r.kind == "empty":
            return {"viewclass": "EmptyRow", "row_size": (None, dp(EMPTY))}
        item = {"title": r.section.title, "note": r.section.note}
        if r.kind == "title":
            return {"viewclass": "TitleRow", "row_size": (None, dp(TITLE)), **item}
        return {"viewclass": "BandRow", "row_size": (None, dp(BAND)), "bright": r.section.bright, "hint": r.section.hint,
                "texture": self.art.get(r.section.pic), **item}


class Tracker(BoxLayout):
    def __init__(self, ctx, leave: Callable[[], None], **kwargs):
        super().__init__(**kwargs)
        self.leave = leave
        self.ctx, self.feed, self.art, self._failed = ctx, Feed(), Pictures(), False
        self.pages = {"Reserves": Page(self.art, 150), "Equipment": Page(self.art, 185)}
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(1), padding=(0, dp(1), 0, 0))
        self.tabs = [FlatButton(text=name, font_size=dp(14)) for name in self.pages]
        for tab in self.tabs:
            tab.bind(on_release=lambda t: self.open(t.text))
            row.add_widget(tab)
        self.add_widget(row)
        self.page: Optional[Page] = None
        self.open("Reserves")

    def open(self, name: str) -> None:
        for tab in self.tabs:
            tab.active = tab.text == name
        if self.page:
            self.remove_widget(self.page)
        self.page = self.pages[name]
        self.add_widget(self.page)

    def on_touch_down(self, touch):
        if getattr(touch, "button", "") != "right" or not self.page.view.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        mouse = self.to_window(*touch.pos)
        for row in self.page.grid.children:
            for w in (row, *row.children):
                if getattr(w, "hint", "") and w.collide_point(*w.to_widget(*mouse)) and online(self.ctx):
                    HintButton(mouse).bind(on_release=lambda b, text=w.hint: self.ask(b, text))
        return True

    def ask(self, button: HintButton, text: str) -> None:
        button.close()
        if online(self.ctx):
            async_start(self.ctx.send_msgs([{"cmd": "Say", "text": text}]), name="ask hint")
        self.leave()  # the answer shows in the first tab

    def tick(self, _dt) -> None:
        try:
            board, message = self.feed.poll(self.ctx)
            if board:
                self.art.want(_pics(board))
            if board and self.art.missing:
                message = message or NO_PICTURES
            reserves, equipment = self.pages["Reserves"], self.pages["Equipment"]
            reserves.goal, reserves.goal_part = ("Goal  " + board.goal, board.goal_part) if board else ("", 0)
            reserves.sections = board.reserves if board else ()
            equipment.sections = board.equipment if board else ()
            for page in (reserves, equipment):
                page.message = message
                page.redraw()
        except Exception:
            if not self._failed:
                self._failed = True
                logger.exception("The Tracker tab could not be drawn")


def _pics(board: Board) -> set:
    sections = board.reserves + board.equipment
    return {s.pic for s in sections if s.pic} | {t.pic for s in sections for t in s.tiles}


def with_board(base: type) -> type:
    class TrackerManager(base):
        def build(self):
            root = super().build()
            try:
                first = self.screens.current_tab  # Archipelago
                self.tracker = Tracker(self.ctx, lambda: first.dispatch("on_release"))
                self.add_client_tab("Tracker", self.tracker)
                Clock.schedule_interval(self.tracker.tick, 1)
            except Exception:
                logger.exception("The Tracker tab could not be opened")
            return root

    return TrackerManager
