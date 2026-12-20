"""Render Markdown into Rich ``Text`` for the Chat pane.

The TUI keeps the conversation in a single ``Static`` widget so scroll
position and the plain-text testing seam stay stable.  Rich's Markdown
renderable produces a renderable tree, not a ``Text``, so this module walks
the markdown-it token stream and emits styled ``Text`` spans directly.
"""

from __future__ import annotations

from typing import Iterable

from markdown_it import MarkdownIt
from markdown_it.token import Token
from rich.text import Text

_MARKDOWN = (
    MarkdownIt(
        "commonmark",
        {"breaks": False, "html": False, "linkify": False, "typographer": False},
    )
    .enable("table")
    .enable("strikethrough")
)

_HEADING_STYLES = {
    "h1": "bold bright_cyan",
    "h2": "bold cyan",
    "h3": "bold",
    "h4": "bold",
    "h5": "bold",
    "h6": "bold",
}
_CODE_STYLE = "bold bright_cyan"
_LINK_STYLE = "underline blue"


def _combine_style(*styles: str) -> str:
    return " ".join(style for style in styles if style)


def _prefix_lines(text: Text, first: Text, rest: Text) -> Text:
    """Prefix every line of *text* preserving its existing style spans."""
    lines = text.split("\n")
    if not lines:
        return first.copy()
    out = Text()
    for index, line in enumerate(lines):
        if index:
            out.append("\n")
        out.append_text(first if index == 0 else rest)
        out.append_text(line)
    return out


def _join_blocks(blocks: Iterable[Text], separator: str) -> Text:
    out = Text()
    for index, block in enumerate(blocks):
        if index:
            out.append(separator)
        out.append_text(block)
    return out


def _render_inline(children: list[Token] | None, *, base_style: str = "") -> Text:
    out = Text()
    styles: list[str] = [base_style]
    links: list[tuple[str, int]] = []

    def current() -> str:
        return _combine_style(*styles)

    for token in children or []:
        kind = token.type
        if kind == "text":
            out.append(token.content, style=current())
        elif kind == "code_inline":
            out.append(token.content, style=_combine_style(current(), _CODE_STYLE))
        elif kind == "strong_open":
            styles.append("bold")
        elif kind == "strong_close":
            if len(styles) > 1:
                styles.pop()
        elif kind == "em_open":
            styles.append("italic")
        elif kind == "em_close":
            if len(styles) > 1:
                styles.pop()
        elif kind == "s_open":
            styles.append("strike")
        elif kind == "s_close":
            if len(styles) > 1:
                styles.pop()
        elif kind == "link_open":
            href = token.attrs.get("href", "") if isinstance(token.attrs, dict) else ""
            links.append((str(href or ""), len(out)))
            styles.append(_LINK_STYLE)
        elif kind == "link_close":
            if len(styles) > 1:
                styles.pop()
            if links:
                href, start = links.pop()
                label = out.plain[start:]
                if href and label != href:
                    out.append(f" ({href})", style="dim")
        elif kind in {"softbreak", "hardbreak"}:
            out.append("\n", style=current())
        elif kind == "image":
            src = token.attrs.get("src", "") if isinstance(token.attrs, dict) else ""
            alt = "".join(child.content for child in (token.children or []))
            out.append(alt or "image", style=_combine_style(current(), _LINK_STYLE))
            if src:
                out.append(f" ({src})", style="dim")
        elif kind == "html_inline":
            out.append(token.content, style=_combine_style(current(), "dim"))
        # Unknown inline tokens carry no display value in a terminal.
    return out


class _MarkdownTextRenderer:
    """Walk block tokens and emit one Rich ``Text`` document."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def render(self) -> Text:
        return self._sequence(stop=None, style="")

    def _sequence(self, *, stop: set[str] | None, style: str, list_item: bool = False) -> Text:
        blocks: list[Text] = []
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            if stop and token.type in stop:
                break
            block = self._block(style=style)
            if block is not None:
                blocks.append(block)
        separator = "\n" if list_item else "\n\n"
        return _join_blocks(blocks, separator)

    def _block(self, *, style: str) -> Text | None:
        token = self.tokens[self.pos]
        kind = token.type

        if kind == "heading_open":
            tag = token.tag
            self.pos += 1
            inline = self._take_until("heading_close")
            heading_style = _combine_style(style, _HEADING_STYLES.get(tag, "bold"))
            if inline is None:
                return Text()
            return _render_inline(inline.children, base_style=heading_style)

        if kind == "paragraph_open":
            self.pos += 1
            inline = self._take_until("paragraph_close")
            if inline is None:
                return None
            return _render_inline(inline.children, base_style=style)

        if kind in {"fence", "code_block"}:
            self.pos += 1
            content = token.content.rstrip("\n")
            lines = content.split("\n") if content else [""]
            out = Text()
            for index, line in enumerate(lines):
                if index:
                    out.append("\n")
                out.append("│ ", style="dim")
                out.append(line, style=_combine_style(style, "bright_cyan"))
            return out

        if kind in {"bullet_list_open", "ordered_list_open"}:
            return self._render_list(ordered=kind == "ordered_list_open", style=style)

        if kind == "blockquote_open":
            self.pos += 1
            inner = self._sequence(stop={"blockquote_close"}, style=_combine_style(style, "italic"))
            if self.pos < len(self.tokens) and self.tokens[self.pos].type == "blockquote_close":
                self.pos += 1
            quote = Text("│ ", style="dim")
            return _prefix_lines(inner, quote, quote) if inner.plain else Text()

        if kind == "table_open":
            return self._render_table(style=style)

        if kind == "hr":
            self.pos += 1
            return Text("─" * 24, style=_combine_style(style, "dim"))

        if kind == "html_block":
            self.pos += 1
            content = token.content.strip()
            return Text(content, style=_combine_style(style, "dim")) if content else None

        if kind == "inline":
            self.pos += 1
            return _render_inline(token.children, base_style=style)

        # Opening/closing structural tokens that are not handled by a specific
        # block (for example stray list_close) should not stall the walker.
        self.pos += 1
        return None

    def _take_until(self, closing: str) -> Token | None:
        inline: Token | None = None
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            if token.type == closing:
                self.pos += 1
                break
            if token.type == "inline" and inline is None:
                inline = token
            self.pos += 1
        return inline

    def _render_list(self, *, ordered: bool, style: str) -> Text:
        open_token = self.tokens[self.pos]
        self.pos += 1
        try:
            number = int((open_token.attrs or {}).get("start", 1))
        except (TypeError, ValueError):
            number = 1
        closing = "ordered_list_close" if ordered else "bullet_list_close"
        items: list[Text] = []
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            if token.type == closing:
                self.pos += 1
                break
            if token.type != "list_item_open":
                self.pos += 1
                continue
            self.pos += 1
            body = self._sequence(stop={"list_item_close"}, style=style, list_item=True)
            if self.pos < len(self.tokens) and self.tokens[self.pos].type == "list_item_close":
                self.pos += 1
            marker = f"{number}. " if ordered else "• "
            number += 1
            first = Text(marker, style="bold cyan")
            rest = Text(" " * len(marker))
            items.append(_prefix_lines(body, first, rest))
        return _join_blocks(items, "\n")

    def _render_table(self, *, style: str) -> Text:
        self.pos += 1
        rows: list[tuple[bool, list[Text]]] = []
        in_head = False
        current: list[Text] | None = None
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            kind = token.type
            if kind == "table_close":
                self.pos += 1
                break
            if kind == "thead_open":
                in_head = True
                self.pos += 1
                continue
            if kind == "thead_close":
                in_head = False
                self.pos += 1
                continue
            if kind == "tr_open":
                current = []
                self.pos += 1
                continue
            if kind == "tr_close":
                if current is not None:
                    rows.append((in_head, current))
                current = None
                self.pos += 1
                continue
            if kind in {"th_open", "td_open"}:
                header = kind == "th_open"
                cell_style = _combine_style(style, "bold") if header else style
                self.pos += 1
                cell = Text()
                while self.pos < len(self.tokens) and self.tokens[self.pos].type not in {"th_close", "td_close"}:
                    inner = self.tokens[self.pos]
                    if inner.type == "inline":
                        rendered = _render_inline(inner.children, base_style=cell_style)
                        if cell.plain:
                            cell.append(" ")
                        cell.append_text(rendered)
                    self.pos += 1
                if self.pos < len(self.tokens):
                    self.pos += 1
                if current is None:
                    current = []
                current.append(cell)
                continue
            self.pos += 1

        if not rows:
            return Text()
        columns = max(len(cells) for _, cells in rows)
        widths = [
            max(
                (len(cells[index].plain) if index < len(cells) else 0)
                for _, cells in rows
            )
            for index in range(columns)
        ]
        out = Text()
        for row_index, (is_header, cells) in enumerate(rows):
            if out.plain:
                out.append("\n")
            for index in range(columns):
                if index:
                    out.append(" │ ", style="dim")
                cell = cells[index] if index < len(cells) else Text()
                out.append_text(cell)
                if index < columns - 1:
                    out.append(" " * max(0, widths[index] - len(cell.plain)), style=style)
            if is_header and row_index < len(rows) - 1:
                out.append("\n")
                for index, width in enumerate(widths):
                    if index:
                        out.append("─┼─", style="dim")
                    out.append("─" * width, style="dim")
        return out


def render_markdown_text(source: str) -> Text:
    """Render one Markdown string to styled Rich ``Text``."""
    if not source:
        return Text()
    tokens = _MARKDOWN.parse(source)
    return _MarkdownTextRenderer(tokens).render()


__all__ = ["render_markdown_text"]
