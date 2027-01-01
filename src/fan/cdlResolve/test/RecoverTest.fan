//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps

**
** A resolved sequence on inputs that go bad and come back
**
class RecoverTest : ResolveTestBase
{
  ** Wrong behaviour caught: a bad status that stays in a loop of the sequence
  ** after the reading is good again, so an output is bad until a restart.
  Void testBadReadingLeavesNoTrace()
  {
    cs := load(CdlResolver(ns).resolve("kw.cdl.g36.common::GenericTimeSuppression", Etc.dict0))
    set := |Str n, Float v, Status s| { ((Comp)cs.root.get(n)).set("curVal", StatusNumber(Number(v, Unit("K")), s)) }
    out := |->StatusBool| { ((Comp)cs.root.get("yAftSup")).get("in") }

    // the sequence holds its output false for a while after it starts
    set("tSet", 295f, Status.ok)
    set("tZon", 294f, Status.ok)
    execute(cs, 300)
    verifyEq(out(), StatusBool(false))

    set("tZon", 294f, Status.fault)
    execute(cs, 60)
    verifyEq(out().status, Status.fault)

    set("tZon", 294f, Status.ok)
    execute(cs, 1)
    verifyEq(out(), StatusBool(false))
    execute(cs, 900)
    verifyEq(out(), StatusBool(true))
  }
}
