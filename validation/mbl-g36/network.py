# network.py: one MBL validation model as a network of scalar signals. Every array is split into its elements, so
# con[2].y drives ctl.uChi as con[1].y -> ctl.uChi[1] and con[2].y -> ctl.uChi[2]. A connector an instance's
# condition removes is dropped with its connection, as Modelica drops it. What it does not understand it refuses.
import re, os, sys, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mo

G36 = "Buildings.Controls.OBC.ASHRAE.G36."

def norm_type(typ):
    i = typ.find("CDL.")
    if i >= 0: return typ[i:]
    for ext in ("Controls.SetPoints.OccupancySchedule", "Templates.Components.Controls.StatusEmulator"):
        if typ.endswith(ext): return ext.rpartition(".")[2]
    return typ

# the output connectors of the blocks that do not have the one output y
OUTPUTS = {"OccupancySchedule": ("occupied", "tNexOcc", "tNexNonOcc"), "CDL.Logical.Timer": ("y", "passed"),
           "StatusEmulator": ("y1_actual",)}

def port_shape(ty, port, m):
    """the shape of an array connector of an elementary block, from the block's parameters"""
    if port == "y" and ty.startswith("CDL.Routing.") and ty.endswith("ScalarReplicator"): return (int(m["nout"]),)
    if port == "y" and ty.endswith("Sources.TimeTable"): return (len(m["table"][0]) - 1,)
    if port == "u" and ty in ("CDL.Logical.MultiOr", "CDL.Logical.MultiAnd"): return (int(m["nin"]),)
    return ()

_ports = {}
def ctl_ports(typ):
    """a G36 class's connectors from its own .mo: {name: (Real|Boolean|Integer, Input|Output, is array, condition)}"""
    if typ in _ports: return _ports[typ]
    src = mo.drop_strings(mo.drop_annotations(mo.strip_comments(open(mo.mo_path(typ[len(G36):]), encoding="utf-8").read())))
    out = {}
    for st in mo.split_top(src[:re.search(r"\bequation\b", src).start()], ";"):
        m = re.search(r"CDL\.Interfaces\.(Real|Boolean|Integer)(Input|Output)\s+(\w+)\s*(\[[^\]]*\])?\s*", st)
        if not m: continue
        rest = st[m.end():]
        if rest.startswith("("):
            d = 0
            for j, ch in enumerate(rest):
                d += {"(": 1, ")": -1}.get(ch, 0)
                if d == 0: break
            rest = rest[j + 1:]
        cm = re.match(r"\s*if\s+(.*\S)\s*$", rest, re.S)
        out[m.group(3)] = (m.group(1), m.group(2), bool(m.group(4)), " ".join(cm.group(1).split()) if cm else None)
    _ports[typ] = out
    return out

def ctl_env(comp, env):
    """the value of every parameter of a G36 instance that evaluates: the model's bindings, then the defaults"""
    src = mo.drop_annotations(mo.strip_comments(open(mo.mo_path(comp.typ[len(G36):]), encoding="utf-8").read()))
    e = {k: mo.ev(v, env) for k, v in comp.mods.items()}
    left = {k: v for k, v in mo.defaults_text(src).items() if k not in e}
    while True:
        n = len(left)
        for k, v in list(left.items()):
            try: e[k] = mo.ev(v, e); del left[k]
            except Exception: pass
        if len(left) == n: return e

def subscript(ix): return "[" + ",".join(str(i) for i in ix) + "]" if ix else ""

class Net:
    def __init__(self, comps, conns, env, inst):
        self.comps, self.env, self.inst = comps, env, inst
        self.ports = ctl_ports(comps[inst].typ)
        self.cenv = ctl_env(comps[inst], env)
        self._mods = {}
        self.drv = {}                                   # "b[2].u" -> "a.y[2]"
        for a, b in conns:
            if any(self._other(x) for x in (a, b)): self._sibling(a, b); continue
            if self.removed(a) or self.removed(b): continue
            (ea, sa), (eb, sb) = self.ends(a), self.ends(b)
            if ea is None and eb is None: raise ValueError("connect(%s, %s): neither side gives its size" % (a, b))
            if ea is None: ea = [a + subscript(ix) for ix in indices(sb)]
            if eb is None: eb = [b + subscript(ix) for ix in indices(sa)]
            if len(ea) != len(eb): raise ValueError("connect(%s, %s) joins %d signals to %d" % (a, b, len(ea), len(eb)))
            for x, y in zip(ea, eb):
                if self.is_output(x) and not self.is_output(y): self.drive(y, x)
                elif self.is_output(y) and not self.is_output(x): self.drive(x, y)
                else: raise ValueError("cannot orient connect(%s, %s)" % (a, b))
        # which elements sit between an output of the controller and one of its inputs
        down = {inst}
        while True:
            more = {d.split(".")[0] for d, s in self.drv.items() if s.split(".")[0] in down} - down
            if not more: break
            down |= more
        up = {inst}
        while True:
            more = {s.split(".")[0] for d, s in self.drv.items() if d.split(".")[0] in up} - up
            if not more: break
            up |= more
        self.closed = (down & up) - {inst}
        self.reads = up - {inst}
        bad = [x for x in self.reads if self._siblings & {x}]
        if bad: raise ValueError("%s reads another controller instance: %s" % (inst, ", ".join(bad)))

    _siblings = frozenset()
    def _other(self, end):
        c = re.match(r"\w+", end).group(0)
        if c not in self.comps: raise ValueError("unknown component %s" % c)
        return c != self.inst and self.comps[c].typ.startswith(G36)

    def _sibling(self, a, b):
        """a connection of another controller instance: remembered, so a loop through it is refused, not lost"""
        for x, y in ((a, b), (b, a)):
            c = re.match(r"\w+", x).group(0)
            p = ctl_ports(self.comps[c].typ).get(re.sub(r"\[.*", "", x.split(".")[1])) if self._other(x) else None
            if p and p[1] == "Output":
                self._siblings = self._siblings | {c}
                self.drv.setdefault(y, x)

    def drive(self, sink, source):
        if self.drv.get(sink, source) != source: raise ValueError("%s is driven twice" % sink)
        self.drv[sink] = source

    def removed(self, end):
        c, p = end.split(".", 1)
        if c != self.inst: return False
        p = re.sub(r"\[.*", "", p)
        if p not in self.ports: raise ValueError("%s has no connector %s" % (c, p))
        cond = self.ports[p][3]
        return cond is not None and not mo.ev(cond, self.cenv)

    def block(self, elem):
        """(type, parameters) of one element of a block of the model; a parameter given per element is its own"""
        if elem in self._mods: return self._mods[elem]
        m = re.match(r"(\w+)(?:\[([\d,]+)\])?$", elem)
        b = self.comps[m.group(1)]; ty = norm_type(b.typ)
        ps = dict(mo.block_defaults(ty))
        for k, v in b.mods.items():
            x = mo.ev(v, self.env)
            if m.group(2) and k not in b.mods.each:
                for i in m.group(2).split(","): x = x[int(i) - 1]
            ps[k] = x
        self._mods[elem] = (ty, ps)
        return ty, ps

    def ends(self, end):
        """([element names], shape) of one side of a connect; (None, None) for a whole array connector of the
        controller, whose size the other side gives"""
        m = re.match(r"(\w+)(\[[^\]]*\])?\.(\w+)(\[[^\]]*\])?$", end)
        if not m: raise ValueError("endpoint not understood: %s" % end)
        c, ci, p, pi = m.groups(); b = self.comps[c]
        dims = tuple(int(mo.ev(x, self.env)) for x in mo.split_top(b.dims, ",")) if b.dims else ()
        cix = self.pick(ci, dims, end)
        if c == self.inst:
            if pi is None: return (None, None) if self.ports[p][2] else ([end], ())
            return [c + "." + p + subscript(ix) for ix in self.pick(pi, None, end)], None
        ty, ps = self.block(c + subscript(cix[0]))
        sh = port_shape(ty, p, ps); pix = self.pick(pi, sh, end)
        names = [c + subscript(i) + "." + p + subscript(j) for i in cix for j in pix]
        return names, (() if ci else dims) + (() if pi else sh)

    def pick(self, sub, dims, end):
        """the indices a subscript picks of an array of shape dims; dims None where only numbers can be read"""
        if sub is None: return list(indices(dims))
        parts = mo.split_top(sub[1:-1], ","); out = []
        if dims is not None and len(parts) != len(dims): raise ValueError("%s: %d subscripts on shape %s" % (end, len(parts), dims))
        for k, s in enumerate(parts):
            s = s.strip()
            if s == ":":
                if dims is None: raise ValueError("%s: ':' on a connector whose size is not read" % end)
                out.append(range(1, dims[k] + 1))
            elif ":" in s:
                lo, hi = s.split(":"); out.append(range(int(mo.ev(lo, self.env)), int(mo.ev(hi, self.env)) + 1))
            else: out.append([int(mo.ev(s, self.env))])
        return list(itertools.product(*out))

    def is_output(self, name):
        c, p = name.split(".", 1); p = re.sub(r"\[.*", "", p); c = re.sub(r"\[.*", "", c)
        if self.comps[c].typ.startswith(G36):
            ports = ctl_ports(self.comps[c].typ)
            if p not in ports: raise ValueError("%s has no connector %s" % (c, p))
            return ports[p][1] == "Output"
        return p in OUTPUTS.get(norm_type(self.comps[c].typ), ("y",))

    def inputs(self, elem):
        """{port: source} of one block element, array ports by element"""
        return {d.split(".", 1)[1]: s for d, s in self.drv.items() if d.split(".", 1)[0] == elem}

def indices(shape): return itertools.product(*[range(1, n + 1) for n in shape])
