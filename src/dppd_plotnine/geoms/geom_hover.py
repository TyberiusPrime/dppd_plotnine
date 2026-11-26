from __future__ import annotations

import itertools
import uuid
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from plotnine._utils import to_rgba
from plotnine.exceptions import PlotnineError
from plotnine.geoms.geom import geom

from ._svg import GID_PREFIX, hover_registry

if TYPE_CHECKING:
    from typing import Any

    from matplotlib.axes import Axes
    from matplotlib.offsetbox import DrawingArea
    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view
    from plotnine.layer import layer

_UNITS = ("pt", "mm", "data")
_MM_TO_PT = 72 / 25.4


class geom_hover(geom):
    """
    Circular hover targets that show a tooltip in exported SVGs

    Each row of the data becomes a circle centred on (`x`, `y`). When the
    plot is saved as SVG, the circle carries a `<title>` with the row's
    `text`, which browsers show as a tooltip when the pointer is over it.
    Raster formats (png, pdf, ...) just draw the circles, which are
    invisible by default.

    Layer it on top of the geoms it describes, e.g.

    ```python
    (
        ggplot(df, aes("x", "y"))
        + geom_point()
        + geom_hover(aes(text="name"), diameter=8)
    )
    ```

    Aesthetics
    ----------
    x, y : required
        Centre of the target.
    text : required
        Tooltip text. Non-string values are converted with `str`.
    diameter : default 6
        Diameter of the target, in `units`.
    color, fill, alpha, stroke
        Appearance of the circle. The defaults (no colour, no fill) give
        an invisible target. Pointer events are enabled over the
        whole circle regardless of fill.

    Parameters
    ----------
    units : {"pt", "mm", "data"}, default "pt"
        Unit of `diameter`. With "pt" and "mm" the targets are round and
        their size does not depend on the axis ranges. With "data" the
        diameter is measured along each axis in (transformed) data units,
        so targets are ellipses unless the aspect ratio is 1:1.

    Notes
    -----
    Tooltips only show when the SVG is rendered as a document (opened
    directly, inlined into HTML, embedded with `<object>`, or shown in a
    Jupyter notebook), not when it is used as an `<img>` source.

    Each hover-target group in the SVG gets the class `dppd-hover` and a
    `data-hover` attribute with the text, for custom CSS or JavaScript.
    """

    DEFAULT_AES = {
        "alpha": 1,
        "color": None,
        "fill": None,
        "diameter": 6,
        "stroke": 0.5,
    }
    REQUIRED_AES = {"x", "y", "text"}
    NON_MISSING_AES = {"diameter"}
    DEFAULT_PARAMS = {"units": "pt"}

    def setup_params(self, data: pd.DataFrame):
        if self.params["units"] not in _UNITS:
            raise PlotnineError(
                f"geom_hover: units must be one of {_UNITS}, "
                f"got {self.params['units']!r}"
            )

    def draw_panel(
        self,
        data: pd.DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
    ):
        # Groups make no difference to hover targets; draw all at once
        self.draw_group(data, panel_params, coord, ax, self.params)

    @staticmethod
    def draw_group(
        data: pd.DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
        params: dict[str, Any],
    ):
        from matplotlib.patches import Ellipse
        from matplotlib.transforms import Affine2D, ScaledTranslation

        data = coord.transform(data, panel_params)
        registry = hover_registry(ax.figure)
        # Unique per layer and panel, so several plots/layers can share a
        # figure and an SVG can be inlined next to others in one page.
        prefix = f"{GID_PREFIX}{uuid.uuid4().hex[:12]}-"
        counter = itertools.count()

        units = params["units"]
        if units == "data":
            scale = 1.0
        else:
            scale = _MM_TO_PT if units == "mm" else 1.0
            # pt -> inches -> display pixels
            pt_trans = Affine2D().scale(1 / 72) + ax.figure.dpi_scale_trans

        color = _rgba_or_none(data["color"], data["alpha"])
        fill = _rgba_or_none(data["fill"], data["alpha"])
        linewidth = data["stroke"].to_numpy(dtype=float) * _MM_TO_PT / 2

        for i, row in enumerate(data.itertuples(index=False)):
            d = float(row.diameter) * scale
            if units == "data":
                center = (row.x, row.y)
                transform = ax.transData
            else:
                center = (0, 0)
                transform = pt_trans + ScaledTranslation(
                    row.x, row.y, ax.transData
                )
            patch = Ellipse(
                center,
                d,
                d,
                transform=transform,
                facecolor=fill[i] if fill[i] is not None else "none",
                edgecolor=color[i] if color[i] is not None else "none",
                linewidth=linewidth[i] if color[i] is not None else 0,
                zorder=params["zorder"],
                rasterized=False,
            )
            gid = f"{prefix}{next(counter)}"
            patch.set_gid(gid)
            registry[gid] = _to_text(row.text)
            ax.add_patch(patch)

    @staticmethod
    def draw_legend(
        data: pd.Series[Any], da: DrawingArea, lyr: layer
    ) -> DrawingArea:
        # Hover targets have no meaningful legend key
        return da


def _rgba_or_none(colors: pd.Series, alpha: pd.Series) -> list:
    return [
        None if c is None or (isinstance(c, float) and np.isnan(c))
        else to_rgba(c, a)
        for c, a in zip(colors, alpha)
    ]


def _to_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    return str(value)
