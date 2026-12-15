"""Which compute devices Cycles should use.

Pure logic. render.py feeds it what Cycles reports for each backend.
"""

from __future__ import annotations

# In preference order. Metal is the only one that exists on Apple silicon; the
# rest are here so the same code does something sensible on NVIDIA/AMD machines.
BACKENDS = ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI")


def choose(listings: dict, preferred=BACKENDS) -> tuple[str, list[str]]:
    """Pick a GPU backend.

    `listings` maps a backend name to the (name, type) pairs Cycles reports
    when that backend is selected. Returns (backend, device names to enable),
    or ("NONE", []) when there is no GPU and Cycles should stay on the CPU.
    """
    for backend in preferred:
        names = [name for name, kind in listings.get(backend, ()) if kind == backend]
        if names:
            return backend, names
    return "NONE", []
