#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Read JSON-LD from a stranger into a plain graph of nodes, or refuse it by name.

Any form reads the same: expanded or compacted, with or without @graph, nodes nested in each other or listed flat,
and the same node written in several places. What the reader does not know it refuses, so nothing in a file is passed
over. It opens the files it is given and nothing else: a remote @context is refused, never fetched.

A node is {IRI of a property: [value, ...]}, with its types under "@type". A value is a Ref, a List (a JSON-LD @list,
which has an order), or a literal: a bool, an int, a float, a str or a Typed.
"""
import decimal
import hashlib
import json
import pathlib
import re
import urllib.parse

MAX_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 64
MAX_DIGITS = 400
UNNAMED = "unnamed-"           # the id of a node that gives none
KEYWORDS = {"@context", "@id", "@type", "@graph", "@value", "@language", "@list", "@set", "@included", "@reverse", "@base",
            "@vocab", "@version", "@protected", "@index", "@nest", "@none", "@json", "@import", "@propagate", "@direction",
            "@container", "@prefix"}


class JsonLdError(Exception):
    pass


class Ref(str):
    """The IRI or blank node id of another node."""


class List(list):
    """An ordered @list."""


class LongFloat(float):
    """A number written with more digits than a double holds, with its text."""


class Typed:
    """A literal with a data type: the value as written, and the IRI of its type."""

    def __init__(self, value, type_):
        self.value, self.type = value, type_

    def __eq__(self, o):
        return isinstance(o, Typed) and same(self.value, o.value) and self.type == o.type

    def __repr__(self):
        return "%r^^%s" % (self.value, self.type)

    __hash__ = None


def same(a, b):
    """Equal and of one type: 1, 1.0 and true are three values."""
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


class Graph:
    def __init__(self):
        self.nodes = {}         # id -> {property IRI: [values]}
        self.files = {}         # id -> the files that describe the node
        self.notes = []         # what the files say about themselves, outside any node
        self.blanks = 0

    def node(self, nid, file):
        self.files.setdefault(nid, [])
        if file not in self.files[nid]:
            self.files[nid].append(file)
        return self.nodes.setdefault(nid, {})

    def add(self, nid, prop, values, file):
        """Add one occurrence of a property. References add up, as in any graph. A literal said twice must agree: two
        answers to one question have no order, so neither is taken."""
        node = self.node(nid, file)
        have = node.get(prop)
        refs = all(isinstance(v, Ref) for v in values)
        if have is None:
            node[prop] = have = []
            if not refs:
                have += values
                return
        elif not refs or not all(isinstance(v, Ref) for v in have):
            if not same(have, values):
                raise JsonLdError("%s: %s is given twice, as %s and as %s" % (nid, prop, show(have), show(values)))
            return
        have += [v for v in dict.fromkeys(values) if v not in have]


def show(values):
    return ", ".join(str(v) if isinstance(v, str) else repr(v) for v in (values if isinstance(values, list) else [values]))


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise JsonLdError("the key %r appears twice in one object" % k)
        out[k] = v
    return out


def _constant(text):
    raise JsonLdError("%s is not a JSON number" % text)


def _int(text):
    if len(text) > MAX_DIGITS:
        raise JsonLdError("a number of %d digits" % len(text))
    return int(text)


def read_json(path):
    """(document, sha256 of the file). Refuses what strict JSON refuses, and a key an object holds twice, which the
    json module would take the last of."""
    path = pathlib.Path(path)
    try:
        if not path.is_file():
            raise JsonLdError("no such file" if not path.exists() else "not a regular file")
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise JsonLdError("cannot be read: %s" % e.strerror)
    if len(data) > MAX_BYTES:
        raise JsonLdError("larger than %d MB" % (MAX_BYTES // 1024 // 1024))
    try:
        doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs, parse_constant=_constant, parse_int=_int,
                         parse_float=_float)
        json.dumps(doc, ensure_ascii=False).encode("utf-8")
    except UnicodeDecodeError as e:
        raise JsonLdError("not UTF-8 text: byte %d" % e.start)
    except UnicodeEncodeError:
        raise JsonLdError("a string holds half of a surrogate pair")
    except RecursionError:
        raise JsonLdError("nested too deep")
    except ValueError as e:
        raise JsonLdError("not JSON: %s" % e)
    return doc, hashlib.sha256(data).hexdigest()


def _float(text):
    v = float(text)
    if v == 0 and re.search("[1-9]", re.split("[eE]", text)[0]):
        raise JsonLdError("the number %s is too small" % text)
    if abs(v) != float("inf") and decimal.Decimal(text) != decimal.Decimal(repr(v)):
        v = LongFloat(v)
        v.text = text
    return v


class Context:
    """An active @context: terms to (IRI or keyword, type, container), and the base and vocabulary."""

    def __init__(self, terms=None, vocab=None, base=None):
        self.terms, self.vocab, self.base = terms or {}, vocab, base

    def extend(self, raw):
        """This context with another @context applied on top."""
        out = self
        for one in raw if isinstance(raw, list) else [raw]:
            if one is None:
                out = Context()
            elif isinstance(one, str):
                raise JsonLdError("the @context %r is a remote document, and nothing is fetched; write its terms into "
                                  "the file" % one)
            elif isinstance(one, dict):
                out = out._with(one)
            else:
                raise JsonLdError("a @context that is %s" % json.dumps(one))
        return out

    def _with(self, raw):
        new = Context(dict(self.terms), self.vocab, self.base)
        for k, v in raw.items():
            if k in ("@vocab", "@base"):
                if v is not None and not isinstance(v, str):
                    raise JsonLdError("%s is %s, not text" % (k, json.dumps(v)))
                if k == "@vocab":
                    new.vocab = None if v is None else new.iri(v, False, raw)
                else:
                    new.base = None if v is None else new.iri(v, True)
            elif k == "@version" and v == 1.1 or k == "@protected" and isinstance(v, bool):
                pass
            elif k.startswith("@"):
                raise JsonLdError("%s in a @context is not read" % k)
        for k in raw:
            if not k:
                raise JsonLdError("the @context defines a term with no name")
            if not k.startswith("@"):
                new._define(k, raw, ())
        return new

    def _define(self, term, raw, busy):
        if term in busy:
            raise JsonLdError("the @context defines %s by itself" % " by ".join(busy + (term,)))
        v, typ, box = raw[term], None, None
        if isinstance(v, dict):
            odd = sorted(set(v) - {"@id", "@type", "@container", "@protected", "@prefix"})
            if odd:
                raise JsonLdError("%s in the @context's term %s is not read" % (", ".join(odd), term))
            typ, box = v.get("@type"), v.get("@container")
            box = box[0] if isinstance(box, list) and len(box) == 1 else box
            if box not in (None, "@set", "@list"):
                raise JsonLdError("the @container %s of the @context's term %s is not read" % (json.dumps(box), term))
            if typ is not None and not isinstance(typ, str):
                raise JsonLdError("the @type of the @context's term %s is not text" % term)
            v = v.get("@id", term)
        if v is None:
            self.terms[term] = (None, None, None)
            return
        if not isinstance(v, str):
            raise JsonLdError("the @context's term %s is %s, not text" % (term, json.dumps(v)))
        if v.startswith("@"):
            if v not in KEYWORDS or v == "@context":
                raise JsonLdError("the @context's term %s stands for %s, which no term may stand for" % (term, v))
            self.terms[term] = (v, None, None)
            return
        need = v.split(":", 1)[0]               # the prefix of a compact IRI, or another term
        if need != term:
            if need in raw:
                self._define(need, raw, busy + (term,))
            v = self.iri(v, False)
        elif ":" not in v:
            v = self.vocab + v if self.vocab is not None else None
        if v is None:
            raise JsonLdError("the @context's term %s stands for no IRI" % term)
        if typ is not None and typ not in ("@id", "@vocab", "@json", "@none"):
            typ = self.iri(typ, False)
        if typ in ("@json", "@none"):
            raise JsonLdError("the @type %s of the @context's term %s is not read" % (typ, term))
        self.terms[term] = (v, typ, box)

    def iri(self, s, document, raw=None):
        """The IRI a term, a compact IRI or a relative one stands for. `document` says it names a node, resolved against
        @base, and not a property or type, resolved against @vocab."""
        if s in KEYWORDS:
            return s
        if not document and s in self.terms:
            return self.terms[s][0]
        if ":" in s:
            prefix, rest = s.split(":", 1)
            hit = self.terms.get(prefix)
            if hit is not None and hit[0] and prefix != "_" and not rest.startswith("//"):
                return hit[0] + rest
            return s
        if document:
            try:
                return urllib.parse.urljoin(self.base, s) if self.base else s
            except ValueError:
                raise JsonLdError("%r and the base %r make no IRI" % (s, self.base))
        return self.vocab + s if self.vocab is not None else None


class _Walk:
    def __init__(self, graph, file, nth):
        self.graph, self.file, self.nth = graph, file, nth

    def id(self, raw, ctx):
        if not isinstance(raw, str) or not raw:
            raise JsonLdError("an @id that is %s" % json.dumps(raw))
        full = ctx.iri(raw, True)
        if re.match(r"_:(%s|file[0-9]+\.)" % UNNAMED, full):
            raise JsonLdError("the id %s is of a form the reader gives: one the reader gives to a node of another file or with no id" % full)
        if full.startswith("_:"):               # a blank id names a node of its own file only
            return "_:" + ("" if self.nth == 0 else "file%d." % (self.nth + 1)) + full[2:]
        return full

    def top(self, doc):
        for one in doc if isinstance(doc, list) else [doc]:
            if not isinstance(one, dict):
                raise JsonLdError("not a JSON-LD document: it holds %s" % json.dumps(one)[:60])
            ctx = Context()
            if "@context" in one:
                ctx = ctx.extend(one["@context"])
            keys = {k: self.key(k, ctx) for k in one}
            if "@graph" in keys.values() and "@id" not in keys.values():
                self.wrapper(one, keys, ctx)
            else:
                self.node(one, Context(), 0)

    def key(self, k, ctx):
        return ctx.iri(k, False)

    def wrapper(self, doc, keys, ctx):
        """The object around @graph. A key with no meaning in JSON-LD is a remark about the file, and is noted."""
        for k, v in doc.items():
            full = keys[k]
            if full == "@graph":
                for x in v if isinstance(v, list) else [v]:
                    self.child(x, ctx, 1)
            elif full in ("@context", "@included"):
                if full == "@included":
                    for x in v if isinstance(v, list) else [v]:
                        self.child(x, ctx, 1)
            elif full is not None and full.startswith("@"):
                raise JsonLdError("the keyword %s beside @graph is not read" % full)
            else:
                self.graph.notes.append((self.file, k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)))

    def child(self, x, ctx, depth):
        if not isinstance(x, dict):
            raise JsonLdError("a node that is %s" % json.dumps(x)[:60])
        return self.node(x, ctx, depth)

    def node(self, obj, ctx, depth):
        """Read one node object, and the nodes nested in it; answers its id."""
        if depth > MAX_DEPTH:
            raise JsonLdError("nested more than %d deep" % MAX_DEPTH)
        if "@context" in obj:
            ctx = ctx.extend(obj["@context"])
        keys = {}
        for k in obj:
            full = self.key(k, ctx)
            if full is not None and full.startswith("@") and full in keys.values():
                raise JsonLdError("one node gives %s twice" % full)
            keys[k] = full
        raw = next((obj[k] for k, f in keys.items() if f == "@id"), None)
        if raw is None and "@id" in keys.values():
            raise JsonLdError("an @id that is null")
        if raw is None:
            self.graph.blanks += 1
            nid = "_:%s%d" % (UNNAMED, self.graph.blanks)
        else:
            nid = self.id(raw, ctx)
        self.graph.node(nid, self.file)
        for k, v in obj.items():
            full = keys[k]
            if full in ("@context", "@id"):
                continue
            if full is None:
                raise JsonLdError("%s: the key %r has no meaning under the file's @context" % (nid, k))
            if full == "@type":
                types = v if isinstance(v, list) else [v]
                if not all(isinstance(t, str) for t in types):
                    raise JsonLdError("%s: a @type that is %s" % (nid, json.dumps(v)))
                iris = [ctx.iri(t, False) or ctx.iri(t, True) for t in types]
                self.graph.add(nid, "@type", [Ref(i) for i in iris], self.file)
            elif full in ("@graph", "@included"):
                for x in v if isinstance(v, list) else [v]:
                    self.child(x, ctx, depth + 1)
            elif full == "@reverse":
                if not isinstance(v, dict):
                    raise JsonLdError("%s: a @reverse that is not an object" % nid)
                for p, xs in v.items():
                    prop = self.key(p, ctx)
                    if prop is None or prop.startswith("@"):
                        raise JsonLdError("%s: the key %r in @reverse is no property" % (nid, p))
                    for x in xs if isinstance(xs, list) else [xs]:
                        self.graph.add(self.child(x, ctx, depth + 1), prop, [Ref(nid)], self.file)
            elif full.startswith("@"):
                raise JsonLdError("%s: the keyword %s is not read" % (nid, full))
            else:
                typ, box = ctx.terms.get(k, (None, None, None))[1:]
                vals = self.values(v, ctx, typ, nid, k, depth)
                if box == "@list" and not (len(vals) == 1 and isinstance(vals[0], List)):
                    vals = [List(vals)]
                # an empty set says nothing but that the property is there
                self.graph.add(nid, full, vals, self.file)
        return nid

    def values(self, v, ctx, typ, nid, k, depth):
        out = []
        for x in v if isinstance(v, list) else [v]:
            if isinstance(x, list):
                raise JsonLdError("%s: %s holds a list in a list, which has an order only as a @list" % (nid, k))
            if isinstance(x, dict):
                names = {self.key(n, ctx) if n != "@context" else n for n in x}
                if "@set" in names:
                    if len(x) != 1:
                        raise JsonLdError("%s: %s holds a @set with other keys" % (nid, k))
                    out += self.values(next(iter(x.values())), ctx, typ, nid, k, depth + 1)
                    continue
            out.append(self.value(x, ctx, typ, nid, k, depth))
        return out

    def value(self, x, ctx, typ, nid, k, depth):
        if depth > MAX_DEPTH:
            raise JsonLdError("nested more than %d deep" % MAX_DEPTH)
        if x is None:
            raise JsonLdError("%s: %s is null, which JSON-LD drops" % (nid, k))
        if isinstance(x, dict):
            names = {n: self.key(n, ctx) for n in x}
            if "@value" in names.values():
                by = {f: x[n] for n, f in names.items()}
                odd = sorted(str(n) for n in set(by) - {"@value", "@type", "@language"})
                v, t = by["@value"], by.get("@type")
                if odd or v is None or isinstance(v, (dict, list)) or t is not None and not isinstance(t, str):
                    raise JsonLdError("%s: %s holds a value that is not read: %s" % (nid, k, json.dumps(x)[:80]))
                if "@language" in by:
                    self.graph.notes.append((self.file, "@language of %s %s" % (nid, k), str(by["@language"])))
                return v if t is None else Typed(v, ctx.iri(t, False) or t)
            if "@list" in names.values():
                if len(x) != 1:
                    raise JsonLdError("%s: %s holds a @list with other keys" % (nid, k))
                v = next(iter(x.values()))
                return List(self.item(y, ctx, typ, nid, k, depth + 1) for y in (v if isinstance(v, list) else [v]))
            if set(names.values()) == {"@id"}:
                return Ref(self.id(next(iter(x.values())), ctx))    # a reference, which says nothing of the node
            return Ref(self.node(x, ctx, depth + 1))
        if typ == "@id" and isinstance(x, str):
            return Ref(self.id(x, ctx))
        if typ == "@vocab" and isinstance(x, str):
            return Ref(ctx.iri(x, False) or self.id(x, ctx))
        return x if typ in (None, "@id", "@vocab") else Typed(x, typ)

    def item(self, y, ctx, typ, nid, k, depth):
        if isinstance(y, list):
            if depth > MAX_DEPTH:
                raise JsonLdError("nested more than %d deep" % MAX_DEPTH)
            return List(self.item(z, ctx, typ, nid, k, depth + 1) for z in y)
        return self.value(y, ctx, typ, nid, k, depth)


def read(paths):
    """(Graph, [(file name, sha256)]) of several files read as one graph. A refusal names its file."""
    graph, files = Graph(), []
    for path in paths:
        name = pathlib.Path(path).name
        try:
            doc, sha = read_json(path)
            _Walk(graph, name, len(files)).top(doc)
        except RecursionError:
            raise JsonLdError("%s: nested too deep" % name)
        except JsonLdError as e:
            raise JsonLdError("%s: %s" % (name, e))
        files.append((name, sha))
    return graph, files
