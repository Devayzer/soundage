"""SoundDL — Soundage music module.

Only the foundation is implemented in this release: configuration, lifecycle,
provider capability contracts, the provider registry, errors and logging.
No network clients, database models, REST API or download engine exist yet.
"""

from .bootstrap import create_runtime, register
from .runtime import RuntimeState, SoundDLRuntime

__version__ = "0.1.0"

__all__ = [
    "RuntimeState",
    "SoundDLRuntime",
    "__version__",
    "create_runtime",
    "register",
]
