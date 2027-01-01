#!/usr/bin/env python3
#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Work out what CXF sequences give, from the CDL definitions of their blocks, and write it as cases for ImportRun.fan.

  python -X utf8 evaluate.py [--lines] <cases.json to write> <lib> <file.jsonld>...

It shares no code with the importer, the generator or the resolver: it reads the JSON-LD, the values, the conditions and
the wires by itself, and each block below is the equations of its CDL class written again in Python. So a value both this
and the engine give was reached by two separate roads. It knows the blocks in BLOCKS and the JSON-LD shape these files
have (flat nodes, dotted ids), and stops at anything else.

Inputs hold between steps of 60 s. They are drawn around the numbers a sequence compares with, from the seed, of a few
tried, at which the most of its Boolean signals take both values. A value a division by zero leaves undefined is not
written as a case; the count is printed.

--lines takes a moving average of the straight lines between the steps, as Haxall's comp does, and not of a signal that
holds between them.
"""
import json
import math
import pathlib
import random
import re
import sys

STEP, STEPS, SEEDS = 60.0, 600, 42                      # a sequence with a longer delay gets more steps, and fewer seeds
NAN = float("nan")
TOKEN = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)|([A-Za-z_][\w.]*)|(==|<>|<=|>=|[-+*/^(),<>!{}]))")
# Named constants of Guideline 36 the files use, by their last two names
NAMED = {"OperationModes": {"occupied": 1, "coolDown": 2, "setUp": 3, "warmUp": 4, "setBack": 5, "freezeProtection": 6, "unoccupied": 7},
         "ZoneStates": {"heating": 1, "deadband": 2, "cooling": 3}, "FreezeProtectionStages": {"stage0": 0, "stage1": 1, "stage2": 2, "stage3": 3}}


def expression(text, env):
    """The value of a CDL expression over numbers, truth values and names."""
    toks = [next(g for g in m.groups() if g) for m in TOKEN.finditer(text)]
    if "".join(toks).replace(" ", "") != re.sub(r"\s", "", text):
        raise ValueError("expression %r" % text)
    at = [0]

    def peek():
        return toks[at[0]] if at[0] < len(toks) else None

    def take(want=None):
        t = peek()
        if want and t != want:
            raise ValueError("%r: %s where %s is due" % (text, t, want))
        at[0] += 1
        return t

    def chain(below, ops):
        v = below()
        while peek() in ops:
            op = take()
            v = ops[op](v, below())
        return v

    def whole():
        if peek() == "if":
            take()
            c = whole()
            take("then")
            a = whole()
            take("else")
            b = whole()
            return a if c else b
        return chain(lambda: chain(negated, {"and": lambda a, b: a and b}), {"or": lambda a, b: a or b})

    def negated():
        if peek() in ("not", "!"):
            take()
            return not negated()
        return chain(total, {"==": lambda a, b: a == b, "<>": lambda a, b: a != b, "<": lambda a, b: a < b, ">": lambda a, b: a > b,
                             "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b})

    def total():
        sign = -1 if peek() == "-" else 1
        if peek() in ("-", "+"):
            take()
        v = product()
        return chain_from(v if sign == 1 else -v)

    def chain_from(v):
        while peek() in ("+", "-"):
            v = v + product() if take() == "+" else v - product()
        return v

    def product():
        return chain(power, {"*": lambda a, b: a * b, "/": lambda a, b: a / b})

    def power():
        v = atom()
        if peek() == "^":
            take()
            v = v ** atom()
        return v

    def atom():
        t = take()
        if t == "(":
            v = whole()
            take(")")
            return v
        if t in ("true", "false"):
            return t == "true"
        if t and (t[0].isdigit() or t[0] == "."):
            return float(t)
        if t in ("max", "min", "abs") and peek() == "(":
            take()
            args = [whole()]
            while peek() == ",":
                take()
                args.append(whole())
            take(")")
            return {"max": max, "min": min, "abs": abs}[t](*args)
        if t and "." in t:
            pack, item = t.split(".")[-2:]
            return float(NAMED[pack][item]) if pack in NAMED else item
        return env[t]
    v = whole()
    if peek() is not None:
        raise ValueError("expression %r" % text)
    return v


# ---- the blocks: each takes its parameters, its state (a dict, empty at the start), its inputs and the time ----

def over(u, t, p, s):
    """u > t, and with a hysteresis h still true down to t - h."""
    h = p.get("h", 0)
    s["y"] = u > t or h >= 1e-10 and s.get("y", p.get("pre_y_start", False)) and u > t - h
    return s["y"]


def rounded(x):
    return math.floor(x + 0.5) if x > 0 else math.ceil(x - 0.5)


def rose(s, name, now, before=False):
    was = s.get(name, before)
    s[name] = now
    return now and not was


def sampled(p, t):
    n = t / p["samplePeriod"]
    return abs(n - round(n)) < 1e-9


def true_delay(p, s, i, t):
    u, d = i["u"], p["delayTime"]
    if not s:
        s.update(u=u, due=None, y=u)
        if p.get("delayOnInit", False) and d > 0:
            s.update(y=False, due=t + d if u else None)
    elif u and not s["u"]:
        s.update(due=t + d, y=d <= 0)
    elif not u:
        s.update(due=None, y=False)
    elif s["due"] is not None and t >= s["due"] - 1e-9:
        s.update(due=None, y=True)
    s["u"] = u
    return s["y"]


def unit_delay(p, s, i, t):
    if not s:
        s.update(held=p.get("y_start", 0), y=p.get("y_start", 0))
    if sampled(p, t):
        s.update(y=s["held"], held=i["u"])
    return s["y"]


def sampler(p, s, i, t):
    if not s or sampled(p, t):
        s["y"] = i["u"]
    return s["y"]


def triggered(p, s, i, t):
    if rose(s, "was", i["trigger"]):
        s["y"] = i["u"]
    return s.get("y", p.get("y_start", 0))


def counter(p, s, i, t):
    up, down = rose(s, "t", i["trigger"]), rose(s, "r", i["reset"])
    if up or down:
        s["y"] = p.get("y_start", 0) if i["reset"] else s.get("y", p.get("y_start", 0)) + 1
    return s.get("y", p.get("y_start", 0))


def average(p, s, i, t):
    """The mean of the input over the last delta, of a signal that holds between steps."""
    past = s.setdefault("past", [])                     # (time, integral up to it, value from it)
    past.append((t, past[-1][1] + past[-1][2] * (t - past[-1][0]) if past else 0.0, i["u"]))
    back = t - p["delta"]
    before = [x for x in past if x[0] <= back + 1e-9]
    then = before[-1][1] + before[-1][2] * (back - before[-1][0]) if before else 0.0
    return (past[-1][1] - then) / (p["delta"] if back >= -1e-9 else t - past[0][0] + 1e-3)


def average_of_lines(p, s, i, t):
    past, u = s.setdefault("past", []), i["u"]          # (time, integral up to it, value at it)
    past.append((t, past[-1][1] + (past[-1][2] + u) / 2 * (t - past[-1][0]) if past else 0.0, u))
    back, then = t - p["delta"], 0.0
    k = sum(x[0] <= back + 1e-9 for x in past)
    if k:
        t0, sum0, u0 = past[k - 1]
        slope = (past[k][2] - u0) / (past[k][0] - t0) if k < len(past) else 0.0
        then = sum0 + (u0 + slope * (back - t0) / 2) * (back - t0)
    return (past[-1][1] - then) / (p["delta"] if back >= -1e-9 else t - past[0][0] + 1e-10)


def latch(p, s, i, t):
    up, off = rose(s, "u", i["u"]), rose(s, "c", i["clr"])
    if up or off or "y" not in s:
        s["y"] = i["u"] and not i["clr"]
    return s["y"]


def hysteresis(p, s, i, t):
    s["y"] = i["u"] >= p["uLow"] if s.get("y", p.get("pre_y_start", False)) else i["u"] > p["uHigh"]
    return s["y"]


def hold(p, s, i, t):
    u, on = i["u"], p["trueHoldDuration"]
    off = p.get("falseHoldDuration", on)
    if not s:
        s.update(y=u, since=t)
    elif u != s["y"] and t >= s["since"] + (on if s["y"] else off) - 1e-9:
        s.update(y=u, since=t)
    return s["y"]


def line(p, s, i, t):
    b = (i["f2"] - i["f1"]) / (i["x2"] - i["x1"])
    x = i["u"]
    if p.get("limitBelow", True):
        x = max(i["x1"], x)
    if p.get("limitAbove", True):
        x = min(i["x2"], x)
    return i["f2"] - b * i["x2"] + b * x


def timer(p, s, i, t):
    if rose(s, "u", i["u"]):
        s["from"] = t
    y = t - s["from"] if i["u"] else 0.0
    limit = p.get("t", 0)
    s["passed"] = i["u"] and y >= limit - 1e-9
    return {"y": y, "passed": s["passed"]}


def changed(p, s, i, t):
    was = s.get("u", p.get("pre_u_start", 0))
    s["u"] = i["u"]
    return {"y": i["u"] != was, "up": i["u"] > was, "down": i["u"] < was}


def two(f):
    return lambda p, s, i, t: f(i["u1"], i["u2"])


def one(f):
    return lambda p, s, i, t: f(i["u"], p)


BLOCKS = {
    "Logical.TrueDelay": true_delay, "Discrete.UnitDelay": unit_delay, "Discrete.Sampler": sampler, "Discrete.TriggeredSampler": triggered,
    "Integers.OnCounter": counter, "Reals.MovingAverage": average, "Logical.Latch": latch, "Reals.Hysteresis": hysteresis,
    "Logical.TrueFalseHold": hold, "Reals.Line": line, "Logical.Timer": timer, "Logical.Change": changed, "Integers.Change": changed,
    "Logical.Edge": lambda p, s, i, t: rose(s, "u", i["u"], p.get("pre_u_start", False)),
    "Logical.FallingEdge": lambda p, s, i, t: rose(s, "u", not i["u"], not p.get("pre_u_start", False)),
    "Logical.And": two(lambda a, b: a and b), "Logical.Or": two(lambda a, b: a or b), "Logical.Nor": two(lambda a, b: not (a or b)),
    "Logical.Not": one(lambda u, p: not u),
    "Logical.Switch": lambda p, s, i, t: i["u1"] if i["u2"] else i["u3"],
    "Reals.Switch": lambda p, s, i, t: i["u1"] if i["u2"] else i["u3"],
    "Integers.Switch": lambda p, s, i, t: i["u1"] if i["u2"] else i["u3"],
    "Reals.GreaterThreshold": lambda p, s, i, t: over(i["u"], p.get("t", 0), p, s),
    "Reals.LessThreshold": lambda p, s, i, t: over(-i["u"], -p.get("t", 0), p, s),
    "Reals.Greater": lambda p, s, i, t: over(i["u1"] - i["u2"], 0, p, s), "Reals.Less": lambda p, s, i, t: over(i["u2"] - i["u1"], 0, p, s),
    "Integers.GreaterThreshold": one(lambda u, p: u > p.get("t", 0)), "Integers.LessThreshold": one(lambda u, p: u < p.get("t", 0)),
    "Integers.GreaterEqualThreshold": one(lambda u, p: u >= p.get("t", 0)), "Integers.LessEqualThreshold": one(lambda u, p: u <= p.get("t", 0)),
    "Integers.Equal": two(lambda a, b: a == b), "Integers.Greater": two(lambda a, b: a > b), "Integers.Less": two(lambda a, b: a < b),
    "Reals.Subtract": two(lambda a, b: a - b), "Reals.Add": two(lambda a, b: a + b), "Reals.Multiply": two(lambda a, b: a * b),
    "Integers.Add": two(lambda a, b: a + b), "Integers.Multiply": two(lambda a, b: a * b), "Integers.Subtract": two(lambda a, b: a - b),
    "Reals.Divide": two(lambda a, b: a / b if b else NAN), "Reals.Max": two(max), "Reals.Min": two(min),
    "Integers.Max": two(max), "Integers.Min": two(min),
    "Reals.Abs": one(lambda u, p: abs(u)), "Reals.MultiplyByParameter": one(lambda u, p: u * p["k"]),
    "Reals.AddParameter": one(lambda u, p: u + p["p"]), "Integers.AddParameter": one(lambda u, p: u + p["p"]),
    "Reals.Limiter": one(lambda u, p: min(p["uMax"], max(p["uMin"], u))),
    "Reals.Round": one(lambda u, p: rounded(u * 10 ** p["n"]) / 10 ** p["n"]), "Conversions.RealToInteger": one(lambda u, p: rounded(u)),
    "Conversions.IntegerToReal": one(lambda u, p: float(u)),
    "Conversions.BooleanToInteger": one(lambda u, p: p.get("integerTrue", 1) if u else p.get("integerFalse", 0)),
    "Conversions.BooleanToReal": one(lambda u, p: p.get("realTrue", 1) if u else p.get("realFalse", 0)),
    "Utilities.Assert": lambda p, s, i, t: None,
}
for _k in ("Reals", "Integers", "Logical"):
    BLOCKS[_k + ".Sources.Constant"] = lambda p, s, i, t: p["k"]
DELAYS = {"Discrete.UnitDelay"}


# ---- reading a file ----

def many(v):
    return [] if v is None else v if isinstance(v, list) else [v]


class Sequence:
    """One file, flat: its blocks with their values, the source of each input, and its own connectors."""

    def __init__(self, path):
        graph = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))["@graph"]
        self.node = {n["@id"]: n for n in graph}
        held = {k["@id"] for n in graph for k in many(n.get("S231:containsBlock"))}
        self.top = next(n["@id"] for n in graph if "S231:containsBlock" in n and n["@id"] not in held)
        self.blocks, self.off, self.numbers, self.longest = {}, set(), [0.0], 0.0
        self.walk(self.top, {})
        self.ins = {self.short(r["@id"]): r["@id"] for r in many(self.node[self.top].get("S231:hasInput")) if r["@id"] not in self.off}
        self.outs = {self.short(r["@id"]): r["@id"] for r in many(self.node[self.top].get("S231:hasOutput")) if r["@id"] not in self.off}
        wires = {}
        for n in graph:
            for r in many(n.get("S231:isConnectedTo")):
                if not any(x == o or x.startswith(o + ".") for x in (n["@id"], r["@id"]) for o in self.off):
                    wires.setdefault(r["@id"], []).append(n["@id"])
        for k, v in wires.items():
            if len(v) != 1:
                raise ValueError("%s has the sources %s" % (k, v))
        self.source = {k: v[0] for k, v in wires.items()}
        self.order = self.sort()

    def short(self, nid):
        return nid[len(self.top) + 1:]

    def value(self, nid, env):
        v = self.node[nid].get("S231:value")
        typ = v.get("@type", "") if isinstance(v, dict) else ""
        v = v["@value"] if isinstance(v, dict) else v
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, (int, float)):
            return float(v)
        return v in ("true", "1") if typ.endswith("boolean") else expression(v, env)

    def walk(self, nid, outer):
        """A composite's values, then its blocks: a name is the composite's own parameter, else the one around it."""
        n, env = self.node[nid], {}
        todo = [r["@id"] for p in ("hasParameter", "hasConstant") for r in many(n.get("S231:" + p))]
        for _ in range(len(todo) + 1):
            for p in list(todo):
                try:
                    env[p[len(nid) + 1:]] = self.value(p, dict(outer, **env))
                    todo.remove(p)
                except KeyError:
                    pass
        if todo:
            raise ValueError("no value for %s" % todo)
        for p in ("hasInput", "hasOutput"):
            for r in many(n.get("S231:" + p)):
                c = self.node.get(r["@id"], {}).get("S231:conditionalExpression")
                if c is not None and not (c if isinstance(c, bool) else expression(c, env)):
                    self.off.add(r["@id"])
        for r in many(n.get("S231:containsBlock")):
            k, b = r["@id"], self.node[r["@id"]]
            c = b.get("S231:conditionalExpression")
            if c is not None and not (c if isinstance(c, bool) else expression(c, env)):
                self.off.add(k)
                continue
            if "S231:containsBlock" in b:
                self.walk(k, env)
                continue
            cls = b["@type"].split("CDL.")[-1]
            if cls not in BLOCKS:
                raise ValueError("no equations for " + cls)
            binds = {}
            for q in [q["@id"] for p in ("hasParameter", "hasInstance") for q in many(b.get("S231:" + p))]:
                if "S231:value" in self.node.get(q, {}) and q.startswith(k + ".") and cls != "Utilities.Assert":
                    binds[q[len(k) + 1:]] = self.value(q, env)
            self.blocks[k] = (cls, binds)
            self.longest = max([self.longest] + [v for a, v in binds.items() if re.search("[dD]uration|Time$|Period|delta", a)])
            self.numbers += [v for a, v in binds.items() if isinstance(v, float) and not re.search("[dD]uration|Time|Period|delta", a)]

    def origin(self, nid):
        """What drives a port: a block's output or an input of the sequence, through the walls of nested blocks."""
        while nid in self.source:
            nid = self.source[nid]
        return nid

    def sort(self):
        """The blocks with each after those it reads, but for a unit delay, which gives what it read before."""
        reads = {b: [] for b in self.blocks}
        self.feeds = {b: {} for b in self.blocks}
        for port in self.source:
            b, _, name = port.rpartition(".")
            if b in self.blocks:
                src = self.origin(port)
                self.feeds[b][name] = src
                if src.rpartition(".")[0] in self.blocks:
                    reads[b].append(src.rpartition(".")[0])
        out, state = [], {}

        def visit(b):
            if state.get(b) == 1:
                raise ValueError("a loop through " + b)
            if b not in state:
                state[b] = 1
                for a in reads[b] if self.blocks[b][0] not in DELAYS else ():
                    visit(a)
                state[b] = 2
                out.append(b)
        for b in self.blocks:
            visit(b)
        return out

    def run(self, inputs):
        """Each signal at each step: [{node id: value}]."""
        state, out = {b: {} for b in self.blocks}, []
        late = [b for b in self.order if self.blocks[b][0] in DELAYS]
        for k, given in enumerate(inputs):
            t, now = k * STEP, {self.ins[n]: v for n, v in given.items()}
            for b in late:                              # what each gives now it read at an earlier sample
                s, p = state[b], self.blocks[b][1]
                now[b + ".y"] = s["held"] if s and sampled(p, t) else s.get("y", p.get("y_start", 0))
            for b in [b for b in self.order if b not in late] + late:
                cls, p = self.blocks[b]
                i = {n: now.get(src, NAN) for n, src in self.feeds[b].items()}
                y = BLOCKS[cls](p, state[b], i, t)
                for n, v in y.items() if isinstance(y, dict) else {"y": y}.items():
                    now["%s.%s" % (b, n)] = v
            out.append(now)
        return out

    def steps(self):
        return max(STEPS, int(2.5 * self.longest / STEP))

    def draw(self, rnd):
        """Inputs for a run: levels around the numbers the sequence compares with, each held for a while."""
        levels = sorted({x for v in self.numbers for x in (v, v * 1.3 + 1, v * 0.7 - 1)} | {20.0, 23.5, 55.0, 0.4})
        kinds = {n: json.dumps(self.node[i].get("@type")) for n, i in self.ins.items()}
        out, now, rate = [], {}, {n: rnd.choice([0.003, 0.02, 0.02, 0.4]) * STEPS / self.steps() for n in kinds}
        true, few = rnd.choice([0.5, 0.7, 0.95]), {n: rnd.sample(levels, min(2, len(levels))) for n in kinds}
        levels = {n: rnd.choice([levels, few[n]]) for n in kinds}
        for k in range(self.steps()):
            for n, kind in kinds.items():
                if k == 0 or rnd.random() < rate[n]:
                    now[n] = (rnd.random() < true if "Boolean" in kind else rnd.randint(0, 7) if "Integer" in kind else
                              round(rnd.choice(levels[n]) + rnd.uniform(-1, 1), 3))
            out.append(dict(now))
        return out


def best(seq, name):
    """The seeded run that moves the most Boolean signals."""
    found = None
    for seed in range(max(4, SEEDS * STEPS // seq.steps())):
        inputs = seq.draw(random.Random("%s %d" % (name, seed)))
        trace = seq.run(inputs)
        seen = {}
        for now in trace:
            for k, v in now.items():
                if isinstance(v, bool) and k not in seq.ins.values():
                    seen.setdefault(k, set()).add(v)
        moved = sum(len(v) == 2 for v in seen.values()), sum(len(seen.get(seq.origin(o), ())) == 2 for o in seq.outs.values())
        if found is None or moved[::-1] > found[0][::-1]:
            found = moved, len(seen), inputs, trace
    return found


def main():
    args = sys.argv[1:]
    if args[:1] == ["--lines"]:
        BLOCKS["Reals.MovingAverage"] = average_of_lines
        args = args[1:]
    out, lib, files = args[0], args[1], args[2:]
    cases, skipped, signals, still, undefined = [], [], [0, 0], [], 0
    for f in files:
        try:
            seq = Sequence(f)
        except (ValueError, KeyError) as e:
            skipped.append("%s: %s" % (f, e))
            continue
        spec = re.split(r"[#:./]", seq.top)[-1]
        spec = spec[:1].upper() + spec[1:]
        (moved, outs), total, inputs, trace = best(seq, spec)
        signals = [signals[0] + moved, signals[1] + total]
        flags = [o for o in seq.outs.values() if isinstance(trace[0].get(seq.origin(o)), bool)]
        still += ["%s.%s" % (spec, seq.short(o)) for o in flags if len({now[seq.origin(o)] for now in trace}) == 1]
        ins, want, last = {}, {}, {}
        for k, now in enumerate(trace):
            new = {n: v for n, v in inputs[k].items() if last.get(n) != v}
            last.update(new)
            if new:
                ins[str(int(k * STEP))] = new
            got = {seq.short(o): now[seq.origin(o)] for o in seq.outs.values()}
            undefined += sum(v != v for v in got.values())
            want[str(int(k * STEP))] = {n: v for n, v in got.items() if v == v}
        cases.append({"spec": "%s::%s" % (lib, spec), "params": {}, "step": int(STEP), "in": ins, "expect": want})
    pathlib.Path(out).write_text(json.dumps({"cases": cases}), encoding="utf-8")
    print("%d sequences, %d values; %d undefined; %d of %d Boolean signals took both values" % (
        len(cases), sum(len(v) for c in cases for v in c["expect"].values()), undefined, signals[0], signals[1]))
    for x in skipped:
        print("not worked out: " + x)
    if still:
        print("outputs that never moved: " + ", ".join(still))


if __name__ == "__main__":
    main()
