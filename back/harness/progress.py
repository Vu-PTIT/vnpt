"""Detect stationary actions and short cycles, independent of free-form notes."""
import json
from collections import deque


def signature(name, args):
    if not isinstance(args, dict):
        return None
    clean = {k:v for k,v in args.items() if k!="note"}
    if name in ("shell","gui_step"):
        name="command"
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

    def blocked(self, key):
        if not key:
            return False
        name=key[0]
        old=list(self.recent)
        if name=="gui_act":
            # Same coordinate may be Next on multiple different pages.
            return any(k==key and (not ok or before==self.state==after and before is not None)
                       for k,before,after,ok in old[-3:] if after==self.state)
        if name=="command" and old and old[-1][0]==key:
            return True
        if name in ("command","read_tables","web_forms","screen","x11_fill"):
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
        self.recent.append((key,before,self.state,ok))
        self.stalls=self.stalls+1 if stationary or cycle or not ok else 0
        return stationary or cycle
