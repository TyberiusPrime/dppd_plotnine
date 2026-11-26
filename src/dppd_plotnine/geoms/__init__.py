from .annotation_stripes_dppd import annotation_stripes_dppd  # noqa:F401
"""
plotnine extensions for dppd
"""

from ._svg import install as _install_svg
from .geom_hover import geom_hover

_install_svg()

__all__ = ("geom_hover",)
