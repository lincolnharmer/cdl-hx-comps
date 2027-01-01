//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//
// Resolves sequences that cxf_import.py imported, runs each on Haxall's component engine, and compares its outputs with
// values worked out by hand from the CDL block equations (cases.json).
//
//   fan ImportRun.fan <cases.json>
//
// A case names a spec, its parameters, a step in seconds, the inputs at some times, which hold until the next, and the
// outputs expected at some times. Prints one line per case, and exits 1 when any value differs.
//
using concurrent
using util
using xeto
using haystack
using hxComps
using cdlResolve

class RunCx : CompContext
{
  new make(DateTime t) { now = t }
  override DateTime now
}

class ImportRun
{
  Int main(Str[] args)
  {
    bad := 0
    cases := (Obj?[])((Str:Obj?)JsonInStream(File.os(args[0]).in).readJson)["cases"]
    cases.each |Str:Obj? c|
    {
      errs := Str[,]
      n := 0
      try n = run(c, errs)
      catch (Err e) { errs.add(e.toStr); e.trace }
      echo((errs.isEmpty ? "PASS " : "FAIL ") + c["spec"] + ": $n values" + (errs.isEmpty ? "" : "\n  " + errs.join("\n  ")))
      if (!errs.isEmpty || n == 0) bad++
    }
    echo(bad == 0 ? "ALL PASS (${cases.size} cases)" : "$bad OF ${cases.size} FAIL")
    return bad == 0 ? 0 : 1
  }

  ** Run one case; answers how many values it compared
  Int run(Str:Obj? c, Str[] errs)
  {
    qname := c["spec"].toStr
    ns := XetoEnv.cur.resolveNamespace([qname[0..<qname.index("::")]])
    params := Str:Obj[:]
    ((Str:Obj?)c["params"]).each |v, k| { params[k] = v is Num ? Number(((Num)v).toFloat) : v }
    g := CdlResolver(ns).resolve(qname, Etc.makeDict(params))
    try CompSpace.uninstall; catch (Err e) {}
    cs := CompSpace(ns).install
    // CDL samples at the multiples of a period in absolute time, which the comps count from 1 Jan 1970. This start is a
    // multiple of 21 days after it, so time 0 of a case is a sample of every period used: to a day, 3 days and 7 days
    start := DateTime.fromIso("2026-10-22T00:00:00Z")
    cx := RunCx(start)
    Actor.locals[ActorContext.actorLocalsKey] = cx
    cs.loadXeto(CdlResolver.toXeto(ns, g)).start
    ins  := Str:Comp[:]
    outs := Str:Comp[:]
    cs.root.each |v, name|
    {
      comp := v as Comp
      if (comp == null) return
      cdl := comp.get("cdlName")?.toStr ?: name
      if (comp.spec.name.endsWith("PointInput")) ins[cdl] = comp
      else if (comp.spec.name.endsWith("PointOutput")) outs[cdl] = comp
    }
    in := (Str:Obj?)c["in"]
    want := (Str:Obj?)c["expect"]
    n := 0
    step := ((Num)c["step"]).toInt
    last := (Int)want.keys.map |k->Int| { k.toInt }.max
    given := Str:Bool[:]
    for (t := 0; t <= last; t += step)
    {
      cx.now = start + 1sec * t
      (in[t.toStr] as Str:Obj?)?.each |v, name|
      {
        set(ins[name] ?: throw Err("$name is no input; the inputs are $ins.keys"), v)
        given[name] = true
      }
      if (t == 0) ins.each |x, name| { if (!given.containsKey(name)) throw Err("the case gives no value of $name") }
      cs.execute
      (want[t.toStr] as Str:Obj?)?.each |v, name|
      {
        n++
        x := (outs[name] ?: throw Err("$name is no output; the outputs are $outs.keys")).get("in") as StatusVal
        Obj? got := x is StatusBool ? ((StatusBool)x).val : (x as StatusNumber)?.num?.toFloat
        same := v is Num && got is Float ? ((Num)v).toFloat.approx(got, 1e-9f * ((Num)v).toFloat.abs.max(1f)) : v == got
        if (!same || x?.status?.isOk != true) errs.add("at $t s $name is $x, and $v was worked out")
      }
    }
    return n
  }

  private Void set(Comp c, Obj v)
  {
    u := c.get("cdlUnit")?.toStr
    unit := u == null || u == "1" ? null : Unit.fromStr(u)
    c.set("curVal", v is Num ? StatusNumber(Number(((Num)v).toFloat, unit)) : StatusBool(v))
  }
}
