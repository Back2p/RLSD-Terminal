"""N20-only SkyRL environment registration wrapper.

The project TermiGen implementation is imported from the already verified
runtime overlay.  This wrapper only pins the frozen N20 output cap at 20,000
characters; it does not change parsing, task prompts, SIF/source identity, or
verification behavior.
"""

from __future__ import annotations

from typing import Any

from terminal_rlsd.termigen_env import TermiGenSifEnv
from terminal_rlsd.termigen_skyrl_env import TermiGenSkyRLEnv


def _n20_adapter_factory(**kwargs: Any) -> TermiGenSifEnv:
    kwargs["max_output_chars"] = 20_000
    return TermiGenSifEnv(**kwargs)


class N20TermiGenSkyRLEnv(TermiGenSkyRLEnv):
    def __init__(self, env_config: dict[str, Any] | None = None, extras: dict[str, Any] | None = None):
        super().__init__(env_config=env_config, extras=extras, adapter_factory=_n20_adapter_factory)
