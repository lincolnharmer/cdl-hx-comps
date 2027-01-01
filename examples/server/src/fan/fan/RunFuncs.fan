//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using concurrent
using xeto
using haystack
using axon
using hx
using hxComps
using hxTask
using cdlResolve

**
** The Axon function of the example.cdl.run lib
**
const class RunFuncs
{
  **
  ** Run one cycle of a sequence in the current task and return its outputs.
  ** The first call in a task resolves the sequence and keeps its graph. Each
  ** later call steps that graph. One task runs one sequence.
  **
  ** `inputs` and the result are keyed by point comp name, such as `tSet`. Give
  ** every input on every call. A null input keeps its last value, with the
  ** status `fault`. An output with no valid value is left out.
  **
  @Api @Axon { admin = true }
  static Dict cdlRunStep(Str qname, Dict params, Dict inputs, Dict? opts := null)
  {
    TaskFuncs.taskCur
    graph := Actor.locals["cdlRunExample"] as RunGraph
    if (graph == null)
      Actor.locals["cdlRunExample"] = graph = RunGraph(Context.cur.ns, qname, params, opts)
    if (graph.qname != qname) throw Err("This task runs $graph.qname, not $qname")
    return graph.step(DateTime.now(null), inputs)
  }
}

**
** One resolved sequence, loaded and running in the current actor
**
class RunGraph
{
  new make(Namespace ns, Str qname, Dict params, Dict? opts)
  {
    this.qname = qname
    dict := CdlResolver(ns).resolve(qname, params, opts)
    this.cs = CompSpace(ns).install
    cs.loadXeto(CdlResolver.toXeto(ns, dict)).start
    cs.root.eachChild |c|
    {
      if (c.spec.qname.endsWith("PointInput"))  ins.add(c)
      if (c.spec.qname.endsWith("PointOutput")) outs.add(c)
    }
  }

  const Str qname

  Dict step(DateTime now, Dict inputs)
  {
    names := ins.map |c->Str| { c.name }
    inputs.each |v, n| { if (!names.contains(n)) throw Err("No input ${n}. The inputs are $names") }

    // work out every value before any is set, so a refused call changes nothing
    vals := ins.map |c->Obj| { toStatus(c, inputs[c.name]) }
    ins.each |c, i| { c.set("curVal", vals[i]) }

    // the comps read the clock from the actor's context
    cx := Actor.locals[ActorContext.actorLocalsKey]
    Actor.locals[ActorContext.actorLocalsKey] = RunClock(now)
    try
      cs.execute
    finally
      Actor.locals[ActorContext.actorLocalsKey] = cx

    acc := Str:Obj[:]
    outs.each |c|
    {
      in := c.get("in")
      if (in is StatusBool   && ((StatusBool)in).status.isValid)   acc[c.name] = ((StatusBool)in).bool
      if (in is StatusNumber && ((StatusNumber)in).status.isValid) acc[c.name] = ((StatusNumber)in).num
    }
    return Etc.makeDict(acc)
  }

  private Obj toStatus(Comp c, Obj? v)
  {
    status := Status.ok
    if (v == null)
    {
      // never set a point input to null: that drops its links
      last := c.get("curVal") ?: throw Err("Input $c.name has no value yet. Give every input on the first call")
      v = last is StatusBool ? ((StatusBool)last).bool : ((StatusNumber)last).num
      status = Status.fault
    }
    if (c.spec.qname.endsWith("::BoolPointInput"))
      return StatusBool(v as Bool ?: throw Err("Input $c.name takes a Bool, not $v"), status)

    num := v as Number ?: throw Err("Input $c.name takes a Number, not $v")
    // a connector with unit 1 takes a fraction with no unit: 0.5, never 50%
    cdl  := c.get("cdlUnit")?.toStr ?: "1"
    unit := cdl == "1" ? null : Unit((c.get("pointUnit") ?: cdl).toStr)
    if (num.unit != unit) throw Err("Input $c.name takes " + (unit ?: "a number with no unit") + ", not $num")
    return StatusNumber(num, status)
  }

  private CompSpace cs
  private Comp[] ins := [,]
  private Comp[] outs := [,]
}

** The clock the comps read
internal class RunClock : CompContext
{
  new make(DateTime now) { this.now = now }
  override DateTime now
}
