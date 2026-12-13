"""Dynamic facade lookup proxy for split router sub-modules.

Allows modular sub-routers under `operator_modules/` and `admin_modules/` to
resolve `db`, `log_audit`, and helper dependencies through the parent facade
module (`routers.operator` / `routers.admin`) so monkeypatching attributes on
the parent module affects all sub-module endpoints seamlessly.
"""
import sys


class ModuleFacadeProxy:
    """Delegate attribute reads to a loaded facade module in `sys.modules`."""

    def __init__(self, facade_module_name: str):
        object.__setattr__(self, "_facade_module_name", facade_module_name)

    def __getattr__(self, name: str):
        mod = sys.modules[object.__getattribute__(self, "_facade_module_name")]
        return getattr(mod, name)
