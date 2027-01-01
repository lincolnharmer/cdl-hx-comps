#! /usr/bin/env fan
//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//
// Resolve one small Guideline 36 sequence, run it for 20 minutes of model time and print its output.
// GenericTimeSuppression holds a request back for a while after the zone setpoint changes.
//
//   $FAN_HOME/bin/fan examples/run_sequence.fan
//

using concurrent
using xeto
using haystack
using hxComps
using cdlResolve

** The clock the comps read
class Clock : CompContext
{
  override DateTime now := DateTime("2027-01-01T08:00:00Z UTC")
}

class RunSequence
{
  Void main()
  {
    // 1. resolve: one sequence and its parameter values, by CDL name and in SI units
    ns := XetoEnv.cur.resolveNamespace(["kw.cdl.g36.common"])
    graph := CdlResolver(ns).resolve("kw.cdl.g36.common::GenericTimeSuppression", Etc.dict1("maxTim", Number(900)))

    // 2. load the graph into a comp space
    clock := Clock()
    Actor.locals[ActorContext.actorLocalsKey] = clock
    cs := CompSpace(ns).install
    cs.loadXeto(CdlResolver.toXeto(ns, graph)).start

    // 3. run: set the inputs, move the clock one second, execute, read the output
    (0..1200).each |sec|
    {
      setpoint := sec < 300 ? 295.15f : 293.15f
      set(cs, "tSet", setpoint)
      set(cs, "tZon", 294.15f)
      cs.execute
      out := ((Comp)cs.root.get("yAftSup")).get("in") as StatusBool
      if (out.bool != last) echo("${sec} s  TSet ${setpoint} K  yAftSup $out.bool")
      last = out.bool
      clock.now += 1sec
    }
  }

  private Bool? last

  ** A number input takes a value with its unit and a status. Never set one to null: see the Comps chapter.
  private Void set(CompSpace cs, Str name, Float kelvin)
  {
    ((Comp)cs.root.get(name)).set("curVal", StatusNumber(Number(kelvin, Unit("K")), Status.ok))
  }
}
