"""Prompt templates and domain guidance for the agent."""
from . import d1, d2, d3, d4, d5, d6
from .criteria import CRITERIA
from .system import CHECKPOINT, SYSTEM, checkpoint_prompt, system_prompt

FOCUS = {
    "d1": d1.FOCUS,
    "d2": d2.FOCUS,
    "d3": d3.FOCUS,
    "d4": d4.FOCUS,
    "d5": d5.FOCUS,
    "d6": d6.FOCUS,
}


def guidance(domain, family):
    return CRITERIA.get(domain, "") + " " + FOCUS.get(domain, {}).get(family, "")


__all__ = [
    "CHECKPOINT",
    "CRITERIA",
    "FOCUS",
    "SYSTEM",
    "checkpoint_prompt",
    "guidance",
    "system_prompt",
]
