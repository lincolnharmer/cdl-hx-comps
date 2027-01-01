# gen_inputs.py <model> <controller instance> <step s> <run name> [tEnd]
#
# Rebuilds the source network of one MBL G36 validation model from its .mo (mo.py), evaluates every open-loop
# source block on the step grid t_k = k*h exactly as the CDL block defines it, and writes for the replay driver:
#   runs/<run>/scenario.json  the controller qname, its parameters from the .mo, the step, the end time, the
#                             input CSV, the feedback blocks (closed loops through the validation model), and the
#                             reference grid
#   runs/<run>/inputs.csv     t plus one column per controller input driven open loop, written only on rows where
#                             a value changes (the driver holds the last value)
#   runs/<run>/input-check.txt every generated input that the reference records, checked on the reference grid
# A block the evaluator does not know is refused by name. A parameter a block instance does not set takes the
# default its own .mo declares. runs/ is under G36_WORK; the model files are under MBL_HOME (paths.py).
import sys, os, json, math, bisect, glob, re
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mo, refres, paths, network

LIBS = {"TerminalUnits": "kw.cdl.g36.terminal", "AHUs": "kw.cdl.g36.ahu", "FanCoilUnits": "kw.cdl.g36.ahu",
        "Plants": "kw.cdl.g36.plant"}

def qname_of(typ):
    p = "Buildings.Controls.OBC.ASHRAE.G36."
    assert typ.startswith(p), typ
    path = typ[len(p):].split(".")
    lib = LIBS.get(path[0], "kw.cdl.g36.common")
    want = "".join(x[0].upper() + x[1:] for x in path)
    # the generator recases acronyms (AHUs -> Ahus, VAV -> Vav), so match the library's own spec names ignoring case
    names = set()
    for f in glob.glob(os.path.join(paths.XETO_SRC, lib, "*.xeto")):
        names |= set(re.findall(r"^([A-Z]\w*)\s*:", open(f, encoding="utf-8").read(), re.M))
    hit = [n for n in names if n.lower() == want.lower()]
    if len(hit) != 1: raise ValueError("no unique spec for %s in %s: %s" % (want, lib, hit))
    return lib + "::" + hit[0]

# ---- block semantics on the grid ---------------------------------------------------------------------------------

def bool_pulse(kns, width, period, shift):
    """CDL Logical.Sources.Pulse on the grid (integer ns): true on [t0 + k*period, t0 + k*period + width*period)"""
    p = int(round(period * 1e9)); w = int(round(width * period * 1e9)); s = int(round(shift * 1e9))
    r = np.mod(kns - s, p)
    return (r < w).astype(float)

def occ_sched(t, occupancy, period, first):
    """Buildings.Controls.SetPoints.OccupancySchedule getOutput(t), evaluated at each grid time"""
    n = len(occupancy)
    occ = np.zeros(len(t)); tno = np.zeros(len(t)); tnn = np.zeros(len(t))
    for k, tk in enumerate(t):
        iSta = int(tk / period); iSto = iSta
        sta, sto = 1, 2
        for i in range(1, n, 2):
            if tk >= occupancy[i - 1] + iSta * period: sta = i + 2
        for i in range(2, n + 1, 2):
            if tk >= occupancy[i - 1] + iSto * period: sto = i + 2
        if sta > n: sta = 1; iSta += 1
        if sto > n: sto = 2; iSto += 1
        tOcc = occupancy[sta - 1] + iSta * period; tNon = occupancy[sto - 1] + iSto * period
        o = tNon < tOcc
        if not first: tOcc, tNon, o = tNon, tOcc, not o
        occ[k] = 1.0 if o else 0.0; tno[k] = tOcc - tk; tnn[k] = tNon - tk
    return {"occupied": occ, "tNexOcc": tno, "tNexNonOcc": tnn}

def table_points(m):
    """(time stamps in seconds, rows of values) of a time table's parameters"""
    tab = np.array(m["table"], dtype=float); sc = float(m.get("timeScale", 1))
    return tab[:, 0] * sc, tab[:, 1:]

def real_table(t, m, edge):
    """Reals.Sources.TimeTable, one series per column; edge(time) notes each time stamp as an event"""
    ts, v = table_points(m); off = np.array(m.get("offset", 0.0), dtype=float)
    rng = ts[-1] - ts[0]; ext = m["extrapolation"]
    if ext == "Periodic" and len(ts) > 1:
        t0 = math.floor(t[0] / rng + 1e-12) * rng
        x = np.round(np.mod(t - t0 - ts[0], rng), 9) + ts[0]; x = np.where(x >= ts[-1] - 1e-9, ts[0], x)
        reps = range(0, int((t[-1] - t0) / rng) + 2)
    elif ext == "HoldLastPoint" or len(ts) == 1:
        x = np.clip(t, ts[0], ts[-1]); reps = [0]; t0 = 0.0
    else: raise ValueError("TimeTable extrapolation %s is not modelled" % ext)
    for r in reps:
        for s in ts: edge(t0 + r * rng + s if ext == "Periodic" else s)
    k = np.clip(np.searchsorted(ts, x + 1e-9, side="right") - 1, 0, len(ts) - 1)
    if m["smoothness"] == "ConstantSegments": return (v[k] + off).T
    if m["smoothness"] != "LinearSegments": raise ValueError("TimeTable smoothness %s is not modelled" % m["smoothness"])
    k1 = np.minimum(k + 1, len(ts) - 1); dt = ts[k1] - ts[k]
    w = np.where(dt > 0, (x - ts[k]) / np.where(dt > 0, dt, 1.0), 0.0)
    return (v[k] + (v[k1] - v[k]) * w[:, None] + off).T

def step_table(t, m, edge):
    """Integers.Sources.TimeTable and Logical.Sources.TimeTable: the row whose time stamp was last passed"""
    ts, v = table_points(m); per = float(m["period"])
    x = np.round(np.mod(t, per), 9)
    for r in range(int(t[0] // per), int(t[-1] // per) + 1):
        for s in ts: edge(r * per + s)
    return v[np.searchsorted(ts, x + 1e-6, side="right") - 1].T

def true_delay(t, u, delay, on_init):
    y = np.zeros(len(t)); tn = None; st = False; prev = False
    for k in range(len(t)):
        uk = u[k] > 0.5
        if k == 0:
            tn = t[0] + delay if on_init else None
            st = uk if not (on_init and delay > 0) else False
        elif uk and not prev: tn = t[k] + delay; st = delay <= 0
        elif not uk and prev: tn = None; st = False
        elif tn is not None and t[k] >= tn - 1e-9: tn = None; st = uk
        prev = uk; y[k] = 1.0 if st else 0.0
    return y

def true_false_hold(t, u, hold_true, hold_false):
    """the output takes u once its last change is the hold time of its value ago"""
    y = np.zeros(len(t)); st = u[0] > 0.5; at = t[0]
    for k in range(len(t)):
        uk = u[k] > 0.5
        if uk != st and t[k] >= at + (hold_true if st else hold_false) - 1e-9: st = uk; at = t[k]
        y[k] = 1.0 if st else 0.0
    return y

def status_emulator(t, u, delay):
    """Templates.Components.Controls.StatusEmulator: the command, once it has held for the delay time"""
    y = np.zeros(len(t)); st = False; since = None
    for k in range(len(t)):
        if (u[k] > 0.5) == st: since = None
        else:
            if since is None: since = t[k]
            if t[k] >= since + delay - 1e-9: st = not st; since = None
        y[k] = 1.0 if st else 0.0
    return y

# the blocks the replay driver runs in a loop through the validation model (FbBlock in G36Replay.fan)
FEEDBACK_TYPES = {"CDL." + x for x in (
    "Logical.Not", "Logical.Timer", "Logical.Latch", "Logical.Pre", "Logical.Switch", "Logical.Or", "Logical.And",
    "Logical.MultiOr", "Logical.FallingEdge", "Logical.TrueDelay", "Logical.TrueFalseHold",
    "Routing.BooleanScalarReplicator", "Discrete.ZeroOrderHold",
    "Discrete.UnitDelay", "Discrete.TriggeredSampler", "Reals.Switch", "Reals.AddParameter",
    "Reals.MultiplyByParameter", "Conversions.RealToInteger", "Conversions.IntegerToReal", "Integers.Add",
    "Integers.Subtract", "Integers.Max")} | {"StatusEmulator"}

def main():
    model, inst, run = sys.argv[1], sys.argv[2], sys.argv[4]
    comps, mparams, conns = mo.parse(model)
    env = mo.eval_params(mparams)
    grid, ref = refres.load_ref(model)
    tEnd = float(sys.argv[5]) if len(sys.argv) > 5 else grid[-1]
    # auto: 0.1 s, or a tenth of Dymola's raw output interval where that is smaller (a model of a few seconds)
    h = min(0.1, round(raw_interval(model, grid[-1]) / 10, 9)) if sys.argv[3] == "auto" else float(sys.argv[3])
    tStart = grid[0]          # a validation model may start before 0 (TimeSuppressionNegativeStartTime)
    N = int(round((tEnd - tStart) / h))
    hns = int(round(h * 1e9))
    kns = int(round(tStart * 1e9)) + np.arange(N + 1, dtype=np.int64) * hns
    t = kns / 1e9
    ctl = comps[inst]
    qn = qname_of(ctl.typ)

    net = network.Net(comps, conns, env, inst)
    drv, closed = net.drv, net.closed
    cache = {}
    tev = set()     # the validation model's own time events (Dymola stores a raw output point at each)
    def pulse_edges(width, period, shift):
        t0 = math.fmod(shift, period)
        k0 = math.floor((t[0] - t0) / period) - 1
        while t0 + k0 * period <= t[-1]:
            for e in (t0 + k0 * period, t0 + k0 * period + width * period):
                if t[0] < e <= t[-1]: tev.add(round(e, 9))
            k0 += 1
    def edge(e):
        if t[0] < e <= t[-1]: tev.add(round(float(e), 9))
    def val(port):
        """the open-loop series of an output port 'blk.y'"""
        if port in cache: return cache[port]
        c, p = port.split(".", 1)
        ty, m = net.block(c)
        def inp(name):
            src = drv.get(c + "." + name)
            if src is None: raise ValueError("%s.%s is unconnected" % (c, name))
            return val(src)
        if c in closed: raise ValueError("%s is closed loop and has no open-loop series" % port)
        if ty == "CDL.Reals.Sources.Constant" or ty == "CDL.Integers.Sources.Constant":
            y = np.full(len(t), float(m["k"]))
        elif ty == "CDL.Logical.Sources.Constant":
            y = np.full(len(t), 1.0 if m["k"] else 0.0)
        elif ty == "CDL.Reals.Sources.Ramp":
            st = m["startTime"]; du = m["duration"]; hi = m["height"]; of = m["offset"]
            y = of + np.where(t < st, 0.0, np.where(t < st + du, (t - st) * hi / du, hi))
            tev.update(round(e, 9) for e in (st, st + du) if t[0] < e <= t[-1])
        elif ty == "CDL.Reals.Sources.Sin":
            st = m["startTime"]; am = m["amplitude"]; f = m["freqHz"]; ph = m["phase"]; of = m["offset"]
            y = of + np.where(t < st, 0.0, am * np.sin(2 * math.pi * f * (t - st) + ph))
            if t[0] < st <= t[-1]: tev.add(round(st, 9))
        elif ty == "CDL.Logical.Sources.Pulse":
            y = bool_pulse(kns, m["width"], m["period"], m["shift"])
            pulse_edges(m["width"], m["period"], m["shift"])
        elif ty in ("CDL.Reals.Sources.Pulse", "CDL.Integers.Sources.Pulse"):
            y = m["offset"] + m["amplitude"] * bool_pulse(kns, m["width"], m["period"], m["shift"])
            pulse_edges(m["width"], m["period"], m["shift"])
        elif ty == "CDL.Conversions.RealToInteger":
            u = inp("u"); y = np.where(u > 0, np.floor(u + 0.5), np.ceil(u - 0.5))
        elif ty == "CDL.Conversions.BooleanToReal":
            u = inp("u"); y = np.where(u > 0.5, m["realTrue"], m["realFalse"])
        elif ty == "CDL.Conversions.IntegerToReal":
            y = inp("u")
        elif ty == "CDL.Reals.Round":
            fac = 10.0 ** m["n"]; u = inp("u")
            y = np.where(u > 0, np.floor(u * fac + 0.5) / fac, np.ceil(u * fac - 0.5) / fac)
        elif ty == "CDL.Reals.Abs":
            y = np.abs(inp("u"))
        elif ty in ("CDL.Reals.Max", "CDL.Integers.Max"):
            y = np.maximum(inp("u1"), inp("u2"))
        elif ty in ("CDL.Reals.Min", "CDL.Integers.Min"):
            y = np.minimum(inp("u1"), inp("u2"))
        elif ty in ("CDL.Reals.Sources.TimeTable", "CDL.Integers.Sources.TimeTable", "CDL.Logical.Sources.TimeTable"):
            for i, col in enumerate((real_table if "Reals" in ty else step_table)(t, m, edge)): cache["%s.y[%d]" % (c, i + 1)] = col
            return cache[port]
        elif ty.startswith("CDL.Routing.") and ty.endswith("ScalarReplicator"):
            y = inp("u")
        elif ty == "CDL.Logical.Sources.SampleTrigger":
            # true at the instant of each sample alone: here, on its one step
            T = m["period"]; y = np.zeros(len(t))
            for e in np.arange(math.fmod(m["shift"], T) + math.floor(t[0] / T) * T, t[-1] + 1e-9, T):
                if e >= t[0] - 1e-9: y[int(round((e - tStart) / h))] = 1.0; edge(float(e))
        elif ty == "CDL.Integers.GreaterThreshold":
            y = (inp("u") > m["t"]).astype(float)
        elif ty == "CDL.Logical.TrueDelay":
            y = true_delay(t, inp("u"), float(m["delayTime"]), bool(m["delayOnInit"]))
        elif ty == "CDL.Logical.TrueFalseHold":
            y = true_false_hold(t, inp("u"), float(m["trueHoldDuration"]), float(m.get("falseHoldDuration", m["trueHoldDuration"])))
        elif ty == "StatusEmulator":
            y = status_emulator(t, inp("y1"), float(m["delayTime"]))
        elif ty == "CDL.Logical.Latch":
            u, clr = inp("u") > 0.5, inp("clr") > 0.5; y = np.zeros(len(t)); st = bool(u[0] and not clr[0])
            for k in range(len(t)):
                if k and ((u[k] and not u[k - 1]) or (clr[k] and not clr[k - 1])): st = bool(u[k] and not clr[k])
                y[k] = 1.0 if st else 0.0
        elif ty in ("CDL.Discrete.Sampler", "CDL.Discrete.ZeroOrderHold"):
            # the input at the last sample; a zero order hold puts the new sample out at the same time
            T = m["samplePeriod"]; kT = int(round(T / h)); assert abs(kT * h - T) < 1e-9, "samplePeriod %s is not a whole number of steps" % T
            for k in range(int(math.ceil(t[0] / T)), int(t[-1] // T) + 1): edge(round(k * T, 9))
            y = inp("u")[np.maximum(np.round((np.floor(t / T + 1e-9) * T - tStart) / h).astype(np.int64), 0)]
        elif ty in ("CDL.Integers.Add", "CDL.Integers.Subtract"):
            y = inp("u1") + inp("u2") * (1 if ty.endswith("Add") else -1)
        elif ty == "CDL.Reals.Add":
            y = inp("u1") + inp("u2")
        elif ty in ("CDL.Reals.Switch", "CDL.Integers.Switch", "CDL.Logical.Switch"):
            y = np.where(inp("u2") > 0.5, inp("u1"), inp("u3"))
        elif ty == "CDL.Reals.Subtract":
            y = inp("u1") - inp("u2")
        elif ty == "CDL.Reals.Multiply":
            y = inp("u1") * inp("u2")
        elif ty == "CDL.Reals.AddParameter":
            y = inp("u") + m["p"]
        elif ty == "CDL.Reals.MultiplyByParameter":
            y = inp("u") * m["k"]
        elif ty == "CDL.Conversions.BooleanToInteger":
            u = inp("u"); y = np.where(u > 0.5, m["integerTrue"], m["integerFalse"]).astype(float)
        elif ty == "CDL.Discrete.UnitDelay":
            # samples u at k*T and puts out the previous sample: y_start on [0, T), then u(floor(t/T)*T - T)
            T = m["samplePeriod"]; u = inp("u"); ys = m["y_start"]
            kT = int(round(T / h)); assert abs(kT * h - T) < 1e-9, "samplePeriod %s is not a whole number of steps" % T
            tev.update(round(k * T, 9) for k in range(int(math.ceil(t[0] / T)), int(t[-1] // T) + 1) if t[0] < k * T)
            inst_t = np.floor(t / T + 1e-9) * T - T          # the previous sample instant, in model time
            idx = np.round((inst_t - tStart) / h).astype(np.int64)
            y = np.where(inst_t < tStart - 1e-9, ys, u[np.clip(idx, 0, len(t) - 1)])
        elif ty in ("CDL.Reals.GreaterThreshold", "CDL.Reals.Greater", "CDL.Reals.LessThreshold", "CDL.Reals.Less"):
            # y = (not pre(y) and u > t) or (pre(y) and u > t - h); Less mirrors it; pre(y) starts at pre_y_start
            two = not ty.endswith("Threshold")
            u = inp("u1") if two else inp("u")
            thr = inp("u2") if two else np.full(len(t), float(m["t"]))
            hh = float(m["h"]); pre = bool(m["pre_y_start"]); y = np.zeros(len(t))
            gt = "Greater" in ty
            for k in range(len(t)):
                if gt: pre = (not pre and u[k] > thr[k]) or (pre and u[k] > thr[k] - hh)
                else: pre = (not pre and u[k] < thr[k]) or (pre and u[k] < thr[k] + hh)
                y[k] = 1.0 if pre else 0.0
        elif ty == "CDL.Reals.Sin":
            y = np.sin(inp("u"))
        elif ty in ("CDL.Logical.And", "CDL.Logical.Or"):
            a, b = inp("u1") > 0.5, inp("u2") > 0.5
            y = ((a & b) if ty.endswith("And") else (a | b)).astype(float)
        elif ty == "CDL.Logical.Timer":
            u = inp("u"); th = float(m["t"]); ent = t[0]; pas = th <= 0; prevU = None
            yy = np.zeros(len(t)); pp = np.zeros(len(t))
            for k in range(len(t)):
                uk = u[k] > 0.5
                if prevU is None: ent = t[k]
                elif uk and not prevU: ent = t[k]; pas = th <= 0
                elif uk and t[k] >= th + ent: pas = True
                elif not uk and prevU: pas = False
                prevU = uk; yy[k] = t[k] - ent if uk else 0.0; pp[k] = 1.0 if pas else 0.0
            cache[c + ".y"] = yy; cache[c + ".passed"] = pp
            return cache[port]
        elif ty == "CDL.Logical.Not":
            y = 1.0 - inp("u")
        elif ty == "OccupancySchedule":
            res = occ_sched(t, list(m["occupancy"]), m["period"], m["firstEntryOccupied"])
            for k, v in res.items(): cache[c + "." + k] = v
            return cache[port]
        else:
            raise ValueError("block type %s (%s) is not modelled" % (ty, c))
        cache[port] = y
        return y

    # controller inputs
    cols = {}; fb_inputs = {}
    for d, s in drv.items():
        dc, dp = d.split(".", 1)
        if dc != inst: continue
        if s.split(".")[0] == inst or s.split(".")[0] in closed: fb_inputs[dp] = s
        else: cols[dp] = val(s)
    # feedback blocks, in dependency order
    fb = []
    for c in sorted(closed):
        ty, m = net.block(c)
        if ty not in FEEDBACK_TYPES: raise ValueError("closed-loop block %s is a %s, which the driver does not model" % (c, ty))
        ins = {}
        for dp, s in net.inputs(c).items():
            sc = s.split(".")[0]
            if sc == inst: ins[dp] = "out:" + s.split(".", 1)[1]
            elif sc in closed: ins[dp] = "blk:" + s
            else:
                name = "src:" + s; cols[name] = val(s); ins[dp] = "in:" + name
        if "samplePeriod" in m:          # the samples of a hold in the loop are time events of the model too
            for k in range(int(math.ceil(t[0] / m["samplePeriod"])), int(t[-1] // m["samplePeriod"]) + 1): edge(round(k * m["samplePeriod"], 9))
        fb.append({"name": c, "type": ty.split(".")[-1], "params": {k: mo.plain(v) for k, v in m.items()}, "inputs": ins})
    # dependency order: a block after every block it reads
    order = []; left = list(fb); states = {b["name"] for b in fb if b["type"] in ("Pre", "UnitDelay")}
    while left:
        for b in left:
            # a block whose output only holds a state closes no loop, so nothing waits for it
            deps = {v[4:].split(".")[0] for v in b["inputs"].values() if v.startswith("blk:")} - states
            if deps <= {x["name"] for x in order}:
                order.append(b); left.remove(b); break
        else:
            raise ValueError("feedback blocks form a loop with no output between them: %s" % [b["name"] for b in left])
    fb = order
    fbin = {}
    for dp, s in fb_inputs.items():
        sc = s.split(".")[0]
        fbin[dp] = ("out:" + s.split(".", 1)[1]) if sc == inst else ("blk:" + s)
    # the initial value of a closed-loop input: MBL's own, from the reference, where recorded
    fbinit = {}
    for dp in fbin:
        rk = inst + "." + dp
        fbinit[dp] = ref[rk][0] if rk in ref else None

    # events: the explicit time events, plus every change of a Boolean or Integer signal of the source network
    for port, ser in list(cache.items()):
        if np.all(ser == np.round(ser)):
            ch = np.nonzero(np.diff(ser))[0] + 1
            tev.update(round(float(t[k]), 9) for k in ch)
    srcEvents = sorted(tev)
    params = {}
    for k, v in ctl.mods.items():
        params[k] = mo.plain(mo.ev(v, env))
    rd = os.path.join(paths.runs(), run); os.makedirs(rd, exist_ok=True)
    names = sorted(cols)
    with open(os.path.join(rd, "inputs.csv"), "w", newline="\n") as f:
        f.write(",".join(["t"] + names) + "\n")
        prev = None
        arr = np.array([cols[n] for n in names]) if names else np.zeros((0, len(t)))
        for k in range(len(t)):
            row = tuple(arr[:, k])
            if row != prev or k == len(t) - 1:
                f.write(",".join([repr(float(t[k]))] + [repr(float(x)) for x in row]) + "\n")
                prev = row
    outs = sorted(k[len(inst) + 1:] for k in ref if k.startswith(inst + "."))
    # Dymola's raw output interval, from the model's .mos (outputInterval, else stopTime/numberOfIntervals, default
    # 500). The reference is buildingspy's linear resample of that raw output onto its grid, so a grid point that
    # is not a raw point is an interpolation between the two raw points around it: record those too.
    import alias as aliasmod
    # a plant class's inner signals run through arrays, which alias.py does not read: the driver asks the resolver
    plant = qn.startswith("kw.cdl.g36.plant::")
    aliases = {} if plant else {o: aliasmod.resolve(ctl.typ, o) for o in outs if "." in o}
    rawDt = raw_interval(model, grid[-1])
    extra = []
    for ti in grid:
        q = ti / rawDt
        if abs(q - round(q)) < 1e-9: continue
        ta = math.floor(q) * rawDt; extra += [ta, ta + rawDt]
    sc = {"model": model, "instance": inst, "qname": qn, "params": params, "step": h, "tEnd": tEnd,
          "inputsCsv": os.path.join(rd, "inputs.csv").replace("\\", "/"),
          "trace": os.path.join(rd, "trace.csv").replace("\\", "/"),
          "changes": os.path.join(rd, "changes.csv").replace("\\", "/"),
          "grid": grid, "window": 10, "record": outs, "rawDt": rawDt, "tStart": tStart, "sourceEvents": srcEvents, "extraTimes": extra, "alias": aliases,
          "feedback": fb, "feedbackInputs": fbin, "feedbackInit": fbinit, "iterate": plant,
          "startIso": "2025-10-15T00:00:00Z"}
    json.dump(sc, open(os.path.join(rd, "scenario.json"), "w"), indent=1)

    # input check against the reference's recorded inputs. Each generated input is formed at each grid time as
    # compare.py forms a comp value, so the two agree: Dymola's raw output (every rawDt plus every event of the
    # validation model's sources, an event holding its left limit) resampled linearly onto the reference grid. The
    # tolerances and the event window are compare.py's. The controller's own events are not known before the
    # replay; compare.py checks the inputs again with them.
    import compare
    def at(y, tt):
        k = int(round((tt - tStart) / h))
        return float(y[k]) if 0 <= k < len(y) else None
    def point(y, p, isev, exact):
        if not isev: return at(y, p)
        a1 = at(y, p - h)
        if exact or a1 is None: return a1
        a2 = at(y, p - 2 * h)
        return a1 if a2 is None else 2 * a1 - a2
    def near_event(p):
        i = bisect.bisect_left(srcEvents, p - h - 1e-9)
        return i < len(srcEvents) and srcEvents[i] <= p + h + 1e-9
    def rng(y, p):
        w = [v for v in (at(y, p + j * h) for j in (-1, 0, 1)) if v is not None]
        return (min(w), max(w)) if w else None
    lines = []
    allok = True
    for n in names:
        rk = inst + "." + n
        if rk not in ref: lines.append("%-22s not recorded by the reference" % n); continue
        r = ref[rk]; y = cols[n]; bad = []; evb = []; mx = 0.0; mxat = None
        exact = bool(np.all(y == np.round(y)))
        for i, ti in enumerate(grid):
            if ti > tEnd + 1e-9: break
            rp = compare.raw_points(ti, rawDt, srcEvents)
            onraw = len(rp) == 1
            vals = [point(y, p, ev, exact) for p, w, ev in rp]
            rv = r[i]
            if exact and onraw: rv = float(round(rv))
            if any(v is None for v in vals): bad.append((ti, None, rv)); continue
            cv = sum(v * w for v, (p, w, ev) in zip(vals, rp))
            e = abs(cv - rv)
            if e > mx: mx, mxat = e, ti
            tol = (0.0 if onraw else 1e-6) if exact else compare.RTOL * max(1.0, abs(rv))
            if e <= tol + 1e-12: continue
            if any(near_event(p) for p, w, ev in rp):
                if not exact:
                    rs = [rng(y, p) for p, w, ev in rp]
                    if all(x is not None for x in rs):
                        lo = sum(x[0] * w for x, (p, w, ev) in zip(rs, rp)); hi = sum(x[1] * w for x, (p, w, ev) in zip(rs, rp))
                        if lo - tol <= rv <= hi + tol: evb.append(ti); continue
                    if onraw:
                        a1 = at(y, ti - h); a2 = at(y, ti - 2 * h)
                        if a1 is not None and a2 is not None and abs(2 * a1 - a2 - rv) <= tol: evb.append(ti); continue
                elif onraw and any(v is not None and abs(v - rv) < 1e-9 for v in (at(y, ti - h), at(y, ti), at(y, ti + h))):
                    evb.append(ti); continue
            bad.append((ti, cv, rv))
        ok = not bad; allok &= ok
        lines.append("%-22s %s  max|err| %.3g at %s  event-bound %s%s" % (n, "OK      " if ok else "MISMATCH", mx, mxat, evb,
                     "" if ok else "  bad " + str(bad[:6])))
    for dp, s in fbin.items():
        lines.append("%-22s closed loop via %s, initial %s" % (dp, s, fbinit[dp]))
    open(os.path.join(rd, "input-check.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("%s: %s inputs open loop, %d feedback blocks, %d recorded columns, %d rows on %d steps; inputs %s" %
          (run, len(names), len(fb), len(outs), N + 1, N + 1, "OK" if allok else "MISMATCH"))
    # a generated input that disagrees with the reference invalidates the replay
    if not allok: sys.exit(1)

def raw_interval(model, stop):
    p = os.path.join(paths.mbl(), "Resources/Scripts/Dymola/Controls/OBC/ASHRAE/G36", *model.split(".")) + ".mos"
    txt = open(p, encoding="utf-8").read()
    sim = re.search(r"simulateModel\((.*?)\);", txt, re.S).group(1)
    m = re.search(r"outputInterval\s*=\s*([0-9.eE+-]+)", sim)
    if m: return float(m.group(1))
    m = re.search(r"numberOfIntervals\s*=\s*([0-9]+)", sim)
    st = float(re.search(r"stopTime\s*=\s*([0-9.eE+-]+)", sim).group(1))
    assert abs(st - stop) < 1e-6, (st, stop)
    return st / (int(m.group(1)) if m else 500)

def ctl_ports(typ):
    """the controller's connectors {name: (Real|Boolean|Integer, Input|Output)} from its own .mo"""
    return {n: p[:2] for n, p in network.ctl_ports(typ).items()}

if __name__ == "__main__":
    main()
