from __future__ import annotations

import nex_scalpel_components.cfg_emitters_components as _comp
from nex_init.router import install_parent_proxy

__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)
