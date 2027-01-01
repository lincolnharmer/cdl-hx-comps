//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack

class RunTest : Test
{
  override Void teardown() { CompSpace.uninstall }

  Void testSteps()
  {
    // Wrong behavior caught: a graph that does not step on the clock it is given, an input with the wrong unit
    // read as if it were right, and a null input that drops its links and freezes the sequence.
    ns := XetoEnv.cur.resolveNamespace(["kw.cdl.g36.common"])
    g  := RunGraph(ns, "kw.cdl.g36.common::GenericTimeSuppression", Etc.dict1("maxTim", Number(900)), null)
    t0 := DateTime("2027-01-01T08:00:00Z UTC")
    verifyErrMsg(Err#, "Input tSet has no value yet. Give every input on the first call") { g.step(t0, Etc.dict0) }
    verifyErrMsg(Err#, "Input tSet takes K, not 72°F") { g.step(t0, temps(Number(72, Unit("°F")))) }
    verifyErrMsg(Err#, "No input TSet. The inputs are [tSet, tZon]") { g.step(t0, Etc.dict1("TSet", Number(1))) }

    changes := Str[,]
    Obj? last
    (0..1200).each |sec|
    {
      set := Number(sec < 300 ? 295.15f : 293.15f, Unit("K"))
      // the zone reading is lost for a minute: the output is left out, and is back with the reading
      out := g.step(t0 + 1sec * sec, sec > 500 && sec < 560 ? Etc.dict1("tSet", set) : temps(set))
      if (out["yAftSup"] != last) changes.add("$sec " + out["yAftSup"])
      last = out["yAftSup"]
    }
    verifyEq(changes, ["0 true", "360 false", "501 null", "560 false", "901 true"])
  }

  private Dict temps(Number set) { Etc.dict2("tSet", set, "tZon", Number(294.15f, Unit("K"))) }
}
