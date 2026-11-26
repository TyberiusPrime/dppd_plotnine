"""
SVG post-processing that turns hover-target artists into real SVG tooltips.

Matplotlib's SVG backend can tag an artist with an ``id`` (its *gid*) but it
has no way to emit a ``<title>`` element, which is what browsers show as a
tooltip. Hover-target artists therefore get a unique gid, and the tooltip
text is kept in a registry on their figure. When the figure is written as
SVG, :class:`FigureCanvasSVGHover` renders it as usual and then inserts a
``<title>`` into every group whose id is in that registry.

The canvas is registered as matplotlib's handler for the ``svg`` and
``svgz`` formats when :mod:`dppd_plotnine` is imported, so ``ggplot.save``,
``Figure.savefig`` and Jupyter's inline SVG output all pick it up. Figures
without hover targets come out byte-for-byte as before.
"""

from __future__ import annotations

import io
import os
import re
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape, quoteattr

from matplotlib.backend_bases import register_backend
from matplotlib.backends.backend_svg import FigureCanvasSVG

if TYPE_CHECKING:
    from typing import Any

    from matplotlib.figure import Figure

GID_PREFIX = "dppd-hover-"
HOVER_CLASS = "dppd-hover"
_REGISTRY_ATTR = "_dppd_hover_targets"

_GROUP_RE = re.compile(r'<g id="(' + re.escape(GID_PREFIX) + r'[^"]+)"')


def hover_registry(figure: Figure) -> dict[str, str]:
    """
    Return the ``{gid: tooltip text}`` mapping attached to a figure

    The mapping is created on first access.
    """
    root = figure.get_figure(root=True) if hasattr(figure, "get_figure") else figure
    registry = getattr(root, _REGISTRY_ATTR, None)
    if registry is None:
        registry = {}
        setattr(root, _REGISTRY_ATTR, registry)
    return registry


def add_hover_titles(svg: str, registry: dict[str, str]) -> str:
    """
    Insert a ``<title>`` (and a css class) into each hover-target group

    Parameters
    ----------
    svg :
        The SVG document as written by matplotlib.
    registry :
        Mapping from group id to tooltip text.
    """
    if not registry:
        return svg

    # The <title> must be the first child of the element it describes, so
    # it goes straight after the group's opening tag.
    out = []
    pos = 0
    for m in _GROUP_RE.finditer(svg):
        text = registry.get(m.group(1))
        if text is None:
            continue
        tag_end = svg.index(">", m.end()) + 1
        out.append(svg[pos : m.end()])
        out.append(
            f" class={quoteattr(HOVER_CLASS)} data-hover={quoteattr(text)}"
            # Targets are usually unfilled, and SVG shapes without a fill
            # only react to the pointer on their outline. "all" makes the
            # whole area react, whatever the fill.
            ' pointer-events="all"'
        )
        out.append(svg[m.end() : tag_end])
        out.append(f"\n   <title>{escape(text)}</title>")
        pos = tag_end
    out.append(svg[pos:])
    return "".join(out)


class FigureCanvasSVGHover(FigureCanvasSVG):
    """
    SVG canvas that adds tooltips for hover targets after rendering
    """

    def print_svg(
        self, filename, *, bbox_inches_restore=None, metadata=None, **_ignored
    ):
        # Matplotlib passes every savefig option (dpi, orientation, ...) to
        # canvases that live outside matplotlib; the SVG writer takes only
        # these two.
        kwargs = {
            "bbox_inches_restore": bbox_inches_restore,
            "metadata": metadata,
        }
        registry = getattr(self.figure, _REGISTRY_ATTR, None)
        if not registry:
            return super().print_svg(filename, **kwargs)

        buf = io.StringIO()
        super().print_svg(buf, **kwargs)
        svg = add_hover_titles(buf.getvalue(), registry)
        _write(filename, svg)


def _write(filename: Any, svg: str):
    if isinstance(filename, (str, os.PathLike)):
        with open(filename, "w", encoding="utf-8") as fh:
            fh.write(svg)
        return
    try:
        filename.write(svg)
    except TypeError:
        filename.write(svg.encode("utf-8"))


FigureCanvas = FigureCanvasSVGHover


def install():
    """
    Make matplotlib use the hover-aware canvas for svg/svgz output
    """
    register_backend("svg", __name__, "Scalable Vector Graphics")
    register_backend("svgz", __name__, "Scalable Vector Graphics")
