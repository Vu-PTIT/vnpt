"""Time and step accounting. Harbor enforces a separate outer timeout."""
import json
from dataclasses import dataclass

SECONDS = 560
BASE_STEPS = 28
EXTRA_STEPS = 8


@dataclass
class Budget:
    limit: int = BASE_STEPS
    adaptive: bool = False
    extended: bool = False
    max_extensions: int = 1
    extensions: int = 0

    def estimate(self, elapsed, index, steps=()):
        left = max(0, int(SECONDS - elapsed))
        seconds_per_step = max(5, elapsed / max(1,index))
        if len(steps) >= 5:
            # Account for a recent burst of throttling even after a fast start.
            recent = (elapsed - steps[-5]["elapsed_s"]) / 4
            seconds_per_step = max(seconds_per_step, recent)
        return left, min(self.limit-index, max(1,int((left-18)/seconds_per_step)))

    def extend(self, elapsed, steps):
        """Extend when recent work is progressing and time permits."""
        cutoff = 475 if self.extensions == 0 else 505
        if (not self.adaptive or self.extensions >= self.max_extensions or len(steps) < self.limit - 6
                or elapsed > cutoff or not steps):
            return False
        if self.extensions >= 2:
            # A fast multi-order run can still need the separate mail/verification
            # phase. Never grant this window for a loop of listing or reading.
            if elapsed > 360 or not any(
                any(t.get("outcome") == "ok" and not t.get("stagnant") for t in step["tools"])
                and any("post_once(" in call["function"]["arguments"] or "reply_once(" in call["function"]["arguments"]
                        for call in step["message"].get("tool_calls", []))
                for step in steps[-8:]
            ):
                return False
        useful = 0
        actions = set()
        for item in steps[-6:]:
            tools = item.get("tools") or []
            if any(t["outcome"]=="error" or t.get("stagnant") for t in tools):
                continue
            for t in tools:
                if t["name"] in ("shell","gui_step","gui_act","web_forms","read_tables","view_image","view_pages","scan_pages") and t["outcome"] in ("image","ok"):
                    useful += 1
                    for call in item["message"].get("tool_calls",[]):
                        args = call["function"]["arguments"]
                        try:
                            params = json.loads(args)
                            if isinstance(params,dict):
                                params.pop("note",None)
                                args = json.dumps(params,sort_keys=True)
                        except (TypeError,ValueError):
                            pass
                        actions.add(args)
        if useful < 2 or len(actions)<2:
            return False
        self.limit += EXTRA_STEPS
        self.extensions += 1
        self.extended = self.extensions >= self.max_extensions
        return True
