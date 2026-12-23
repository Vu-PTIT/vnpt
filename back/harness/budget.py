"""Time and step accounting. Harbor enforces a separate outer timeout."""
from dataclasses import dataclass

SECONDS = 560
BASE_STEPS = 28
EXTRA_STEPS = 8


@dataclass
class Budget:
    limit: int = BASE_STEPS
    adaptive: bool = False
    extended: bool = False

    def estimate(self, elapsed, index):
        left = max(0, int(SECONDS - elapsed))
        seconds_per_step = max(5, elapsed / max(1,index))
        return left, min(self.limit-index, max(1,int((left-15)/seconds_per_step)))

    def extend(self, elapsed, steps):
        """Once, only when recent GUI work is progressing and time permits."""
        if (not self.adaptive or self.extended or len(steps) != self.limit - 4
                or elapsed > 365 or not steps):
            return False
        useful = 0
        actions = set()
        for item in steps[-6:]:
            tools = item.get("tools") or []
            if any(t["outcome"]=="error" for t in tools):
                continue
            for t in tools:
                if t["name"] in ("shell","gui_step","gui_act","web_forms","read_tables") and t["outcome"] in ("image","ok"):
                    useful += 1
                    for call in item["message"].get("tool_calls",[]):
                        actions.add(call["function"]["arguments"])
        if useful < 2 or len(actions)<2:
            return False
        self.limit += EXTRA_STEPS
        self.extended = True
        return True
