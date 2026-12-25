"""Detect stationary actions and short cycles, independent of free-form notes."""
import json
from collections import deque


def signature(name, args):
    if not isinstance(args, dict):
        return None
    clean = {k:v for k,v in args.items() if k!="note"}
    if name == "gui_act":
        from .tools.gui import validate_actions
        try:
            actions, _ = validate_actions(clean.get("actions"))
            effective = [a for a in actions if a["type"] != "wait"]
            clean = {"actions": effective or actions}
        except (ValueError, TypeError, KeyError):
            pass
    if name in ("shell","gui_step"):
        name="command"
        if isinstance(clean.get("command"), str):
            clean["command"] = clean["command"].strip()
    return name, json.dumps(clean,sort_keys=True,ensure_ascii=False)


def frame(parts):
    if isinstance(parts,list):
        for p in parts:
            if p.get("type")=="image_url":
                return p.pop("_frame",None)
    return None


class Progress:
    def __init__(self, first):
        self.state = frame(first)
        self.recent = deque(maxlen=8)
        self.stalls = 0
        self.readings = deque(maxlen=8)
        self.sources = deque(maxlen=8)

    def blocked(self, key):
        if not key:
            return False
        name=key[0]
        old=list(self.recent)
        if name=="gui_act":
            # Same coordinate may be Next on multiple different pages.
            repeated = sum(k == key and before == self.state and ok for k,before,_,ok in old)
            return (self.state is not None and repeated >= 2) or any(k==key and (not ok or before==self.state==after and before is not None)
                       for k,before,after,ok in old[-3:] if after==self.state)
        if name=="command" and old and old[-1][0]==key:
            return True
        if name == "command":
            # An intervening write may change the result of a read.
            results = [output for action, output in self.readings if action == key]
            return len(results) >= 2 and results[-1] == results[-2] and self.stalls >= 2
        if name in ("read_tables","web_forms","screen","x11_fill","gui_zoom","scan_pages"):
            return sum(k==key and after==self.state for k,_,after,_ in old[-5:])>=2
        return False

    def observe(self, key, output, ok):
        before=self.state
        after=frame(output)
        if after:
            self.state=after
        elif key and key[0]=="command":
            self.state=None
        stationary=bool(after and before==after and key and key[0] in ("gui_act","screen","command"))
        cycle=bool(key and after and any(k==key and a==after for k,_,a,_ in self.recent))
        if key and isinstance(output, str) and ok:
            observation = (key, output)
            cycle = observation in self.readings
            self.readings.append(observation)
            if key[0] == "command" and len(output) > 600:
                # Equivalent dumps often differ only by headers or shell syntax.
                lines = {line.strip() for line in output.splitlines() if len(line.strip()) >= 30}
                if len(lines) >= 4:
                    cycle |= any(len(lines & old) >= .85 * max(len(lines), len(old))
                                 for old in self.sources)
                    self.sources.append(lines)
        self.recent.append((key,before,self.state,ok))
        self.stalls=self.stalls+1 if stationary or cycle or not ok else 0
        return stationary or cycle
