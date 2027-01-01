//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using util
using xeto
using haystack

**
** Writes one CDL composite as CXF, the JSON-LD form of ASHRAE Standard 231,
** from its spec alone. Each comp goes back to the CDL class its
** `cdlOf` names. What has no CDL form refuses by name.
**
class CdlExport
{
  new make(Namespace ns) { this.ns = ns; this.lib = CdlLib(ns) }

  ** The CXF text of a composite
  Str export(Spec type)
  {
    buf := StrBuf()
    js := JsonOutStream(buf.out)
    js.prettyPrint = true
    js.writeJson(graph(type))
    return buf.toStr
  }

  ** The CXF of a composite as a JSON-LD map
  Str:Obj? graph(Spec type)
  {
    if (type.lib.name == "kw.cdl" || !type.slots.list.any { it.meta.has("cdlInstance") })
      throw CdlResolveErr("${type.qname} is not a CDL composite")
    this.type = type
    this.me = "ex:" + classPath(type)
    top := writeClass
    type.slots.each |s|
    {
      if (s.meta.has("cdlInstance")) kids[s.name] = ExportKid(this, s, "${me}." + iri(ParamEnv.cdlName(s)))
      else if (s.meta.has("cdlFeed")) feeds[s.name] = s
    }
    base := ns.spec("kw.cdl::CdlBlock")
    type.slots.each |s|
    {
      m := s.meta
      if (m.has("cdlParam")) writeParam(top, s)
      else if (m.has("cdlInput") || m.has("cdlOutput")) writeConn(top, s)
      else if (!m.has("cdlInstance") && !m.has("cdlFeed") && base.slot(s.name, false) == null)
        throw err("slot ${s.name} (${s.type.qname}) has no CDL class")
    }
    kids.each |k| { if (!isElement(k)) writeKid(top, k) }
    writeElements(top)
    feeds.each |f, n| { if (!used.containsKey(n)) throw err("feed $n supplies no child") }
    sinks.each |id| { if (!drivers.containsKey(id)) throw err("nothing drives $id") }

    // the LBL prefix is there only when a term of it is
    cx := map
    cx["S231"] = "http://data.ashrae.org/S231#"
    cx["ex"]   = "http://example.org#"
    cx["qudt"] = "http://qudt.org/schema/qudt/"
    cx["unit"] = "http://qudt.org/vocab/unit/"
    cx["q"]    = "http://qudt.org/vocab/quantitykind/"
    if (nodes.any { it.containsKey("LBL:unit") }) cx["LBL"] = "urn:lbl#"
    res := map
    res["@context"] = cx
    res["@graph"] = nodes.vals
    return res
  }

  ** A composite's class path: MBL's for a class of the generated libs, else
  ** its own lib and name, so a changed sequence never carries MBL's name
  static Str classPath(Spec t)
  {
    mbl := t.metaOwn["cdlClass"] as Str
    return mbl != null && mblLibs.contains(t.lib.name) ? mbl : "${t.lib.name}.${t.name}"
  }

  private static const Str[] mblLibs := ["kw.cdl", "kw.cdl.g36.common", "kw.cdl.g36.ahu", "kw.cdl.g36.terminal", "kw.cdl.g36.plant"]

//////////////////////////////////////////////////////////////////////////
// Declarations
//////////////////////////////////////////////////////////////////////////

  private Str:Obj? writeClass()
  {
    n := node(me)
    n["@type"] = "S231:Block"
    n["S231:label"] = me.split('.').last
    doc := (own(type, "doc") as Str)?.splitLines?.findAll { !it.startsWith("GENERATED from ") }?.join(" ")?.trimToNull
    if (doc != null) n["S231:description"] = doc
    from := "Exported from the Xeto spec ${type.qname} ${type.lib.version}."
    if (type.meta.has("cdlClass"))
    {
      license := typeof.pod.file(`/res/mbl-license.txt`).readAllStr
      from += "\nIt holds class names, descriptions and defaults of the Modelica Buildings Library, under this license:\n\n$license"
    }
    n["S231:documentation"] = "info=<html>\n<pre>\n" + from.toXml + "\n</pre>\n</html>"
    return n
  }

  private Void writeParam(Str:Obj? top, Spec s)
  {
    n := member(top, "hasParameter", s)
    n["@type"] = "S231:Parameter"
    t := s.meta["cdlType"].toStr
    e := t.contains("::") ? ns.spec(t) : null
    if (e != null && !e.metaOwn.has("cdlClass")) throw err("parameter ${s.name}: ${e.qname} is no CDL enumeration")
    n["S231:isOfDataType"] = ref(e == null ? "S231:$t" : "ex:" + e.metaOwn["cdlClass"])
    v := paramVal(s, e)
    if (v != null) n["S231:value"] = v
    if (s.meta.has("cdlFinal")) n["S231:isFinal"] = true
  }

  ** A parameter's default: its slot value, or its `cdlDefault` expression
  private Obj? paramVal(Spec s, Spec? enum)
  {
    for (Spec? x := s; x != null && x.isMember; x = x.base)
    {
      expr := x.metaOwn["cdlDefault"]
      if (expr != null) return exprVal(expr.toStr)
      v := x.metaOwn["val"]
      if (v == null) continue
      if (enum == null) return bareVal(v, "parameter ${s.name}")
      if (!lib.enumKeys(enum).contains(v.toStr)) throw err("parameter ${s.name}: $v is no key of ${enum.qname}")
      return enum.meta["cdlClass"].toStr + "." + v
    }
    return null
  }

  private Void writeConn(Str:Obj? top, Spec s)
  {
    isIn := s.meta.has("cdlInput")
    n := member(top, isIn ? "hasInput" : "hasOutput", s)
    n["@type"] = "S231:" + s.meta["cdlType"] + (isIn ? "Input" : "Output")
    condition(n, s)
    if (!isIn) sinks.add(n["@id"])
    wire(n["@id"], s.meta, null)
  }

  ** One declared member of the class, with what its slot says of it
  private Str:Obj? member(Str:Obj? top, Str prop, Spec s)
  {
    n := node("${me}." + iri(ParamEnv.cdlName(s)))
    n["S231:label"] = ParamEnv.cdlName(s)
    n["S231:accessSpecifier"] = s.meta.has("cdlProtected") ? "protected" : "public"
    add(top, prop, n["@id"])
    doc := own(s, "doc") as Str
    if (doc != null) n["S231:description"] = doc.splitLines.join(" ")
    unit(n, (own(s, "cdlUnitOverride") ?: own(s, "cdlUnit")) as Str)
    q := own(s, "cdlQuantityKind")
    if (q != null) n["qudt:hasQuantityKind"] = ref("q:$q")
    if (own(s, "cdlQuantity") == "PressureDifference") n["qudt:isDeltaQuantity"] = true
    size := own(s, "cdlArraySize") as Str
    if (size != null)
    {
      if (size.isEmpty) throw err("${s.name} is an array with no size")
      dims := ParamEnv.splitTop(ParamEnv.stripParens(size))
      n["S231:isArray"] = true
      n["S231:numberDimensions"] = dims.size
      if (dims.any { it.trim != ":" }) n["S231:sizeOfDimensions"] = size
    }
    bound(n, s, "min")
    bound(n, s, "max")
    return n
  }

  ** A bound as MBL's own declaration writes it, never one taken from a child
  private Void bound(Str:Obj? n, Spec s, Str side)
  {
    cap := side.capitalize
    Obj? v := own(s, "cdl${cap}Own")
    if (v == null) v = own(s, "cdl${cap}Expr")
    if (v == null)
    {
      if (own(s, "cdl${cap}Via") != null) return
      v = own(s, "cdl${cap}Const") ?: (own(s, "cdlSi$cap") ?: (own(s, "${side}Val") ?: own(s, "cdl$cap")))
    }
    if (v != null) n["S231:$side"] = v is Str ? exprVal(v) : bareVal(v, "$side of " + n["@id"], own(s, "cdlUnitOverride") ?: own(s, "cdlUnit"))
  }

  private Void condition(Str:Obj? n, Spec s)
  {
    cond := own(s, "cdlCondition")
    if (cond == null) return
    n["S231:isConditionalComponent"] = true
    n["S231:conditionalExpression"] = cond.toStr
  }

  private static const Str:Str qudtUnits := ["K":"K", "s":"SEC", "1":"UNITLESS", "°C":"DEG_C", "Pa":"PA", "%":"PERCENT",
    "m³/s":"M3-PER-SEC", "W":"W", "h":"HR", "min":"MIN", "Hz":"HZ", "rad":"RAD", "J/kg":"J-PER-KiloGM",
    "1/s":"PER-SEC", "1/K":"PER-K", "J/kg°K":"J-PER-KiloGM-K", "m":"M", "kg/m³":"KiloGM-PER-M3"]

  private Void unit(Str:Obj? n, Str? u)
  {
    if (u == null) return
    if (u == "s/K") { n["S231:hasUnit"] = u; n["LBL:unit"] = u; return }  // QUDT has no such unit
    n["qudt:hasUnit"] = ref("unit:" + (qudtUnits[u] ?: throw err("unit $u of " + n["@id"] + " has no QUDT term here")))
  }

//////////////////////////////////////////////////////////////////////////
// Children
//////////////////////////////////////////////////////////////////////////

  ** One element of an array instance a link runs into by element, which the
  ** generator writes as a child of its own, `mul1_2` for mul1[2]
  private static Bool isElement(ExportKid k) { ParamEnv.cdlName(k.slot).contains("[") }

  ** Each array instance whose elements are children of their own, as the one
  ** array instance CDL declares. A value the elements do not share is
  ** written as an array, and anything else they differ in refuses.
  private Void writeElements(Str:Obj? top)
  {
    groups := Str:ExportKid[][:] { ordered = true }
    kids.each |k| { if (isElement(k)) groups.getOrAdd(Inst.baseName(ParamEnv.cdlName(k.slot))) { ExportKid[,] }.add(k) }
    groups.each |elems, name|
    {
      size := Inst.indices(ParamEnv.cdlName(elems.last.slot))
      if (elems.map |k->Str| { ParamEnv.cdlName(k.slot) } != Inst.elements(size).map |at->Str| { name + Inst.subscript(at) })
        throw err("the elements of $name are not every one of its size $size, in order")
      // each element as a child alone, then what they agree on as the array's
      parts := [Str:Obj?][,]
      elems.each |k| { writeKid(map, k); parts.add(node(k.id)) }
      n := node("${me}.$name")
      add(top, "containsBlock", n["@id"])
      parts.first.each |v, key|
      {
        if (key == "@id" || key == "S231:label" || key == "S231:hasInstance") return
        if (parts.any { it[key] != v }) throw err("the elements of $name differ in $key")
        n[key] = v
      }
      if (parts.any { it.size != parts.first.size }) throw err("the elements of $name differ in what they declare")
      n["S231:label"] = name
      n["S231:isArray"] = true
      n["S231:numberDimensions"] = size.size
      n["S231:sizeOfDimensions"] = "(" + size.join(",") + ")"
      // values onto the array, and only connectors left on the elements
      ports := elems.first.conns.vals
      elems.first.names.vals.unique.each |p|
      {
        vals := elems.map |k->Obj?| { nodes["${k.id}.$p"]?.get("S231:value") }
        finals := elems.map |k->Bool| { nodes["${k.id}.$p"]?.get("S231:isFinal") == true }
        if (ports.contains(p)) { add(n, "hasInstance", node("${me}.${name}.$p")["@id"]); return }
        if (vals.all { it == null }) return
        if (vals.any { it == null } || finals.unique.size > 1) throw err("the elements of $name differ in whether $p is given")
        if (size.size > 1 && vals.unique.size > 1) throw err("the elements of $name differ in $p, and have ${size.size} dimensions")
        x := node("${me}.${name}.$p")
        add(n, "hasInstance", x["@id"])
        x["S231:value"] = vals.unique.size == 1 ? "fill(${vals.first}, " + size.join(", ") + ")" : "{" + vals.join(",") + "}"
        if (finals.first) x["S231:isFinal"] = true
        elems.each |k| { nodes.remove("${k.id}.$p") }
      }
      elems.each |k| { e := node(k.id); type := e["@type"]; e.clear; e["@id"] = k.id; e["@type"] = type; ports.each |p| { add(e, "hasInstance", "${k.id}.$p") } }
    }
  }

  private Void writeKid(Str:Obj? top, ExportKid k)
  {
    s := k.slot
    n := member(top, "containsBlock", s)
    n["@type"] = "ex:${k.path}"
    condition(n, s)
    binds := Str:Obj[:]
    s.slotsOwn.each |ss| { readSlot(k, ss, binds) }
    (s.meta["cdlBind"] as Dict)?.each |v, key| { binds[key] = exprVal(v.toStr) }
    k.fixed.each |v, slot|
    {
      if (s.slotOwn(slot, false) == null && !same(value(s.type.slot(slot)), k.fixedVal(slot))) throw err("${s.name}.$slot is not written, and ${k.path} fixes it at $v")
    }
    // a parameter left to a comp default that is not CDL's would export as CDL's
    k.params.each |key, slot|
    {
      if (binds.containsKey(key) || (k.cls["cdlDefaults"] as Dict)?.has(key) != true) return
      Obj? v := k.compDefault(key)
      if (v == null || !isDefault(k, key, binds.dup.set(key, v))) throw err("${s.name}.$slot is not written, and its default $v is not CDL's")
    }
    // a CDL default the generator wrote out is no binding, unless it was changed since
    skip := csv(s.meta, "cdlDefaulted").findAll { isDefault(k, it, binds) }
    skip.each { binds.remove(it) }
    k.required.each |key| { if (!binds.containsKey(key)) throw err("${s.name}: $key of ${k.path} has no value and no CDL default") }
    binds.each |v, key| { sub(n, k, key)["S231:value"] = v }
    csv(s.meta, "cdlFinalBind").each |key|
    {
      if (!binds.containsKey(key)) throw err("${s.name}: cdlFinalBind names $key, which has no value")
      sub(n, k, key)["S231:isFinal"] = true
    }
    k.conns.each |cdl| { add(n, "hasInstance", node("${k.id}.$cdl")["@id"]) }
    k.inputs.each |cdl| { sinks.add("${k.id}.$cdl") }
    (s.meta["cdlConnUnits"] as Dict)?.each |u, key| { unit(sub(n, k, key), u.toStr) }
  }

  ** The node of a child's parameter or connector
  private Str:Obj? sub(Str:Obj? n, ExportKid k, Str key)
  {
    x := node("${k.id}." + (k.names[key] ?: throw err("${k.slot.name}: $key is no parameter or connector of ${k.path}")))
    add(n, "hasInstance", x["@id"])
    return x
  }

  ** One slot written on a child: a link, a feed's value or link, or a literal
  private Void readSlot(ExportKid k, Spec ss, Str:Obj binds)
  {
    n := ss.name
    m := ss.metaOwn
    what := "${k.slot.name}.$n"
    if (m.has("link") && (m.has("val") || !ss.slotsOwn.isEmpty)) throw err("$what has both a link and a value")
    feedName := (m["link"] as Str)?.split('.')?.first
    feed := feedName == null ? null : feeds[feedName]
    if (feed == null)
    {
      if (m.has("link") || m.has("cdlAltLink"))
      {
        one := k.conns[n] == null ? k.element(n) : null
        if (one != null) drivers["${k.id}." + Inst.baseName(one)] = "its elements"
        wire("${k.id}." + iri(k.conns[n] ?: (one ?: throw err("$what is linked, and ${k.path} has no such input"))), m, k)
      }
      else if (k.fixed.has(n)) { if (!same(value(ss), k.fixedVal(n))) throw err("$what is ${value(ss)}, and ${k.path} fixes it at " + k.fixed[n]) }
      else binds[k.params[n] ?: throw err("$what maps to nothing of ${k.path}")] = literal(k.slot, ss, k)
      return
    }
    used[feedName] = true
    odd := feed.slotsOwn.list.find { it.name != "in" && it.name != "out" && it.name != "whenNull" }
    if (odd != null) throw err("feed $feedName: slot ${odd.name} has no CDL form")
    if (m.has("cdlLoopCut") || m.has("cdlLinkVia") || m.has("cdlAltLink")) throw err("$what: the link of feed $feedName has tags with no CDL form")
    if (feed.meta["cdlCondition"] != k.slot.meta["cdlCondition"] || feed.meta["cdlArraySize"] != k.slot.meta["cdlArraySize"])
      throw err("feed $feedName: its condition or size is not that of ${k.slot.name}")
    whenNull := feed.slotOwn("whenNull", false)
    if (!same(whenNull == null ? null : value(whenNull), k.classVal("whenNull", n))) throw err("feed $feedName: its whenNull is not that of ${k.path}")
    in  := feed.slotOwn("in", false)
    out := feed.slotOwn("out", false)
    key := k.params[n]
    line := k.gainLine[n]
    if (line != null)
    {
      if (out == null || !same(value(out), line)) throw err("$what: a compound gain needs $line here")
      return
    }
    if (in != null && k.conns[n] != null) wire("${k.id}." + k.conns[n], in.metaOwn, k)
    else if (key != null && out != null) binds[key] = literal(feed, out, null)
    else if (key != null && (k.slot.meta["cdlBind"] as Dict)?.has(key) == true) return
    else if (out == null || !same(value(out), k.classVal("linkAlways", n))) throw err("$what: feed $feedName has no CDL form")
  }

  ** A literal of a child or feed as CXF writes it: the expression it was
  ** evaluated from where the generator kept one, else the value in SI
  private Obj literal(Spec holder, Spec ss, ExportKid? k)
  {
    what := "${holder.name}.${ss.name}"
    v := value(ss)
    u := (v as Number)?.unit?.symbol
    if (u != null && u != (holder.meta["cdlLiteralUnits"] as Dict)?.get(ss.name)) throw err("$what is $v, not in its cdlLiteralUnits")
    expr := (holder.meta["cdlLiteralExprs"] as Dict)?.get(ss.name)?.toStr
    if (expr != null)
    {
      if (!same(v, Expression.eval(expr, Str:Obj?[:], lib.dottedFunc))) throw err("$what is $v, and its cdlLiteralExprs is $expr")
      return exprVal(expr)
    }
    return k?.enumVal(ss.name, v) ?: literalVal(v, what)
  }

  ** True when a value the generator wrote is still the CDL default
  private Bool isDefault(ExportKid k, Str key, Str:Obj binds)
  {
    expr := (k.cls["cdlDefaults"] as Dict)?.get(key)?.toStr
    if (expr == null) return same(binds[key], k.compDefault(key))
    if (binds[expr] != null) return ParamEnv.stripParens(binds[expr].toStr) == ParamEnv.stripParens(binds[key]?.toStr ?: "")
    env := Str:Obj?[:]
    Expression.names(expr).each |n| { env[n] = Values.toEnv(plain(binds[n] ?: k.compDefault(n))) }
    try return same(binds[key], Expression.eval(expr, env, lib.dottedFunc))
    catch (CdlResolveErr e) return false
  }

//////////////////////////////////////////////////////////////////////////
// Links
//////////////////////////////////////////////////////////////////////////

  ** The links into one connector, back through any wire records
  private Void wire(Str to, Dict m, ExportKid? k)
  {
    end := to
    vias := csv(m, "cdlLinkVia").map |n->ExportKid|
    {
      w := kids[n]
      return w?.cls?.get("linkTo") != null ? w : throw err("$to: cdlLinkVia names $n, which is no wire record")
    }
    if (m.has("cdlLoopCut") && !vias.any |ExportKid w->Bool| { w.cls.has("loopCut") } && k?.cuts(to) != true)
      throw err("$to: its cdlLoopCut link has no Logical.Pre")
    vias.each |ExportKid w|
    {
      connect("${w.id}." + w.cls["linkTo"], end)
      end = "${w.id}." + w.cls["linkFrom"]
    }
    if (m.has("link"))
    {
      from := endpoint(m["link"], to)
      if (drivers.get(end, from) != from) throw err("$end is driven by both ${drivers[end]} and $from")
      connect(from, end)
    }
    else if (!vias.isEmpty) throw err("$to: cdlLinkVia with no link")
    csv(m, "cdlAltLink").each |a| { if (a != m["link"]) connect(endpoint(a, to), to) }
  }

  private Str endpoint(Str path, Str to)
  {
    toks := path.split('.')
    // an element of an array: uChi[1], minLif[1].out, booRep4.y[1]
    at := toks.map |t->Str| { iri(Inst.subscript(Inst.indices(t))) }
    toks = toks.map |t->Str| { Inst.baseName(t) }
    if (toks.size == 1)
    {
      s := type.slot(toks[0], false)
      if (s != null && (s.meta.has("cdlInput") || s.meta.has("cdlOutput"))) return "${me}." + ParamEnv.cdlName(s) + at[0]
    }
    else if (toks.size == 2)
    {
      k := kids[toks[0]]
      if (k?.conns?.get(toks[1]) != null) return "${k.id}${at[0]}." + k.conns[toks[1]] + at[1]
    }
    throw err("$to: its link $path names no connector")
  }

  private Void connect(Str from, Str to)
  {
    drivers[to] = from
    add(node(from), "isConnectedTo", to)
  }

//////////////////////////////////////////////////////////////////////////
// Utils
//////////////////////////////////////////////////////////////////////////

  ** A slot's own meta tag, or that of the slot it overrides
  internal static Obj? own(Spec s, Str tag)
  {
    for (Spec? x := s; x != null; x = x.base)
    {
      v := x.metaOwn[tag]
      if (v != null || !x.isMember || x.base?.isMember != true) return v
    }
    return null
  }

  ** The value written on a slot, out of its status value
  internal Obj? value(Spec s) { plain(ns.instantiate(s)) }

  ** A value with a time, a scalar and a status value made plain
  internal static Obj? plain(Obj? v)
  {
    v = PVal.unwrap(v)
    if (v is Duration) return ((Duration)v).ticks.toFloat / 1e9f
    return v is Int ? ((Int)v).toFloat : v
  }

  private static Bool same(Obj? a, Obj? b)
  {
    a = Values.toEnv(plain(a)); b = Values.toEnv(plain(b))
    return a is Float && b is Float ? ((Float)a).approx(b, 1e-9f * ((Float)a).abs.max(1e-9f)) : a == b
  }

  ** A Modelica expression as CXF writes it: a Bool or number, else its text
  internal static Obj exprVal(Str s)
  {
    if (s == "true") return true
    if (s == "false") return false
    f := s.isEmpty || s[0].isAlpha ? null : Float.fromStr(s, false)
    return f == null ? s : num(f)
  }

  ** A declared value: CXF writes it as a bare number in the slot's CDL unit,
  ** which a generated SI bound (cdlSiMin, cdlSiMax) may carry
  private Obj bareVal(Obj? v, Str what, Obj? cdlUnit := null)
  {
    u := (plain(v) as Number)?.unit
    if (u != null && u.symbol != cdlUnit) throw err("$what is $v, and CXF takes a number with no unit")
    return literalVal(v, what)
  }

  ** A slot value as CXF writes it, a string as a Modelica literal
  private Obj literalVal(Obj? v, Str what)
  {
    v = plain(v)
    if (v is Bool) return v
    if (v is Float) return num(v)
    if (v is Number) return num(((Number)v).toFloat)
    if (v is Str) return "\"" + v.toStr.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\""
    throw err("$what: ${v?.typeof} has no CXF form")
  }

  private static Num num(Float f) { f == f.floor && f.abs < 1e15f ? f.toInt : f }

  private static Str[] csv(Dict m, Str tag) { (m[tag] as Str ?: "").split(',').findAll { !it.isEmpty } }

  private static Str:Obj? map() { Str:Obj?[:] { ordered = true } }

  ** A name with subscripts as an IRI takes it, as modelica-json writes it
  internal static Str iri(Str name) { name.replace("[", "%5B").replace("]", "%5D") }

  private static Str:Obj? ref(Str id) { ["@id": id] }

  private Str:Obj? node(Str id)
  {
    n := nodes[id]
    if (n == null) { nodes[id] = n = map; n["@id"] = id }
    return n
  }

  ** Add a reference to a node's property once
  private Void add(Str:Obj? n, Str prop, Str id)
  {
    list := n["S231:$prop"] as Obj[]
    if (list == null) n["S231:$prop"] = list = Obj[,]
    if (!list.any |x| { ((Map)x)["@id"] == id }) list.add(ref(id))
  }

  internal CdlResolveErr err(Str msg) { CdlResolveErr("${type.qname}: $msg") }

  internal Namespace ns
  internal CdlLib lib
  private Spec? type
  private Str me := ""
  private [Str:[Str:Obj?]] nodes := [Str:[Str:Obj?]][:] { ordered = true }
  private Str:ExportKid kids := Str:ExportKid[:] { ordered = true }
  private Str:Spec feeds := [:]
  private Str:Bool used := [:]
  ** Node ids of the connectors CDL wants driven, and what drives each
  private Str[] sinks := [,]
  private Str:Str drivers := [:]
}

**
** One child instance, with its slots named as its CDL class names them
**
internal class ExportKid
{
  new make(CdlExport ex, Spec slot, Str id)
  {
    this.ex = ex
    this.slot = slot
    this.id = id
    this.cls = ex.lib.classOf(slot)
    if (slot.base?.isMember == true) throw ex.err("child ${slot.name} overrides an inherited child")
    grade := cls?.get("grade")?.toStr
    gain := slot.meta.has("cdlCompoundGain") ? dict("compoundGain") : null
    want := gain?.get("comp")?.toStr ?: ((cls?.get("comp") as Ref)?.id ?: "kw.cdl::CdlWire")
    if (cls != null && slot.type.qname != want) throw ex.err("child ${slot.name} is a ${slot.type.qname}, and " + cls["cdlClass"] + " runs on $want")
    if (cls == null || grade == "array" || grade == "composite") bySpec
    else if (grade == "link") byLink
    else byComp(grade, gain)
  }

  ** A composite or array class: its own spec names its slots
  private Void bySpec()
  {
    t := slot.type
    if (t.slots.list.all { !it.meta.has("cdlInput") && !it.meta.has("cdlOutput") }) throw ex.err("child ${slot.name} (${t.qname}) has no CDL class")
    path = cls?.get("cdlClass") ?: CdlExport.classPath(t)
    t.slots.each |s|
    {
      isConn := s.meta.has("cdlInput") || s.meta.has("cdlOutput")
      if (isConn || s.meta.has("cdlParam")) names[s.name] = ParamEnv.cdlName(s)
      if (isConn) conns[s.name] = ParamEnv.cdlName(s)
      if (s.meta.has("cdlInput") && !s.meta.has("cdlCondition")) inputs.add(ParamEnv.cdlName(s))
      if (s.meta.has("cdlParam") && CdlExport.own(s, "val") == null && !s.meta.has("cdlDefault") && !s.meta.has("cdlEnable")) required.add(s.name)
    }
  }

  ** A class that is only a link: its CdlClass names its ends and parameters
  private Void byLink()
  {
    path = cls["cdlClass"]
    ends := [cls["linkFrom"].toStr, cls["linkTo"].toStr]
    ends.each |n| { names[n] = exact(n); conns[n] = names[n] }
    inputs.add(names[ends.first])
    dict("paramTypes").each |v, key| { names[key] = exact(key) }
  }

  ** A class run by one comp: its CdlClass maps the comp's slots
  private Void byComp(Str? grade, Dict? gain)
  {
    path = cls["cdlClass"]
    required = (cls["required"] as Str ?: "").split(',').findAll { !it.isEmpty }
    fixed = gain?.get("fixed") as Dict ?: dict("fixed")
    comp := ex.ns.spec((cls["comp"] as Ref).id)  // not slot.type: a compound gain runs on another comp
    dict("connectors").each |s, key|
    {
      names[key] = exact(key)
      conns[s.toStr] = names[key]
      if (grade != "const" && !comp.slot(s.toStr).isOutput && !dict("linkAlways").has(key)) inputs.add(names[key])
    }
    dict("params").each |s, key| { params[s.toStr] = key; names[key] = exact(key) }
    dict("feeds").each |f, key|
    {
      s := ((Dict)f)["slot"].toStr
      names[key] = exact(key)
      via := (((Dict)f)["via"] as Ref)?.id
      if (via == "hx.comps::NumberConst" || via == "hx.comps::BoolConst") params[s] = key
      else
      {
        conns[s] = exact(key)
        if (!dict("linkAlways").has(key)) inputs.add(exact(key))
      }
    }
    if (gain == null) return
    // the class runs on a line through zero: its input and output are the line's, its gain the second point
    line := ex.lib.lineClass["connectors"] as Dict
    conns = [line["u"].toStr: exact(gain["perGroup"].toStr), line["y"].toStr: "y"]
    params = [gain["gain"].toStr: params.vals.first]
    gain["zero"].toStr.split(',').each |s| { gainLine[s] = 0f }
    gainLine[gain["per"].toStr] = 1f
  }

  ** The array connector element a slot links: `u_1` is u[1], `k_1_2` k[1,2]
  Str? element(Str n)
  {
    i := n.index("_")
    while (i != null)
    {
      idx := n[i+1..-1].split('_').map |x->Int?| { Int.fromStr(x, 10, false) }
      if (conns[n[0..<i]] != null && idx.all { it != null }) return conns[n[0..<i]] + "[" + idx.join(",") + "]"
      i = n.index("_", i + 1)
    }
    return null
  }

  private Dict dict(Str tag) { cls?.get(tag) as Dict ?: Etc.dict0 }

  private Str exact(Str key) { dict("cdlNames")[key]?.toStr ?: key }

  ** A fixed slot's value: the class records it as text of the slot's type
  Obj? fixedVal(Str n)
  {
    v := fixed[n]
    t := slot.type.slot(n).type
    return v is Str && t.qname != "sys::Str" ? t.binding.decodeScalar(v) : v
  }

  ** What a CdlClass dict gives the connector a comp slot carries, or null
  Obj? classVal(Str tag, Str n)
  {
    v := dict(tag).eachWhile |x, key| { exact(key) == conns[n] ? x : null }
    return v is Str ? CdlExport.exprVal(v) : v
  }

  ** True when the class itself cuts the loop at this input
  Bool cuts(Str to) { (cls?.get("loopCut") as Str ?: "").split(',').any { "${id}." + exact(it) == to } }

  ** The CDL literal of a comp's enumeration key, or null for another slot
  Str? enumVal(Str n, Obj? v)
  {
    key := params[n]
    conv := dict("convert")[key ?: ""] as Str
    if (conv == null || !conv.startsWith("enum ")) return null
    hit := conv[5..-1].split(' ').find { it.split('=').last == v?.toStr } ?: throw ex.err("${slot.name}.$n: $v is no key of $conv")
    return dict("paramTypes")[key].toStr + "." + hit.split('=').first
  }

  ** The comp's own default for a parameter
  Obj? compDefault(Str key)
  {
    n := params.eachWhile |k, s| { k == key ? s : null }
    return n == null ? null : ex.value(slot.type.slot(n))
  }

  CdlExport ex
  Spec slot
  ** The node id of the instance
  Str id
  ** Its CDL class path
  Str path := ""
  Dict? cls
  ** Slot to exact CDL connector name
  Str:Str conns := [:]
  ** Comp slot to CDL parameter key
  Str:Str params := [:]
  ** CDL key, first letter lowered, to exact CDL name
  Str:Str names := [:]
  ** CDL names of the inputs CDL wants driven
  Str[] inputs := [,]
  ** CDL keys of the parameters with no CDL default
  Str[] required := [,]
  ** Comp slots the class fixes
  Dict fixed := Etc.dict0
  ** Comp slots of a compound gain's line, and the constant each must hold
  Str:Float gainLine := [:]
}
