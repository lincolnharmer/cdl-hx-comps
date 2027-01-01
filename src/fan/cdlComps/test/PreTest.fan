//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps::Status
using hxComps::StatusBool
using hxComps::StatusNumber

**
** BoolPre and NumberPre
**
class PreTest : HxCompTest
{
  ** out is initOut, then the source one cycle late, whatever the order
  ** the two are created in
  Void testOneCycleLate()
  {
    [true, false].each |preFirst|
    {
      SimulatedCompContext(cs).asCur |cx|
      {
        BoolPre? pre
        if (preFirst) pre = createComp("BoolPre")
        src := createComp("Not")
        rd := createComp("Not")
        if (pre == null) pre = createComp("BoolPre")
        cs.root.add(src, "src")
        cs.root.add(pre, "pre")
        cs.root.add(rd, "rd")
        pre.from = "src.out"
        pre.initOut = true
        rd.set("links", rd.links.add("in", Etc.link(pre.id, "out")))
        acc := Str[,]
        [false, true, true, false, false].each |v, i|
        {
          src.set("in", sb(v))
          cx.step(cx.now + 1sec)
          acc.add("" + ((StatusBool)src.get("out")).val + "/" + ((StatusBool)rd.get("in")).val)
        }
        verifyEq(acc, ["true/true", "false/true", "false/false", "true/false", "true/true"])
        [src, pre, rd].each |Comp c| { cs.root.remove(c.name) }
      }
    }
  }

  ** A latch cleared through a BoolPre from its own output pulses for two
  ** cycles: set, clear read one cycle later
  Void testSelfLoop()
  {
    SimulatedCompContext(cs).asCur |cx|
    {
      lat := createComp("SetResetLatch")
      pre := (BoolPre)createComp("BoolPre")
      cs.root.add(lat, "lat")
      cs.root.add(pre, "pre")
      pre.from = "lat.out"
      lat.set("links", lat.links.add("inClear", Etc.link(pre.id, "out")))
      acc := Bool[,]
      [false, true, true, true, false, true].each |v|
      {
        lat.set("in", sb(v))
        cx.step(cx.now + 1sec)
        acc.add(((StatusBool)lat.get("out")).val)
      }
      verifyEq(acc, [false, true, false, false, false, true])
    }
  }

  ** A null source keeps the last value, a source with none yet gives initOut
  Void testNullSource()
  {
    SimulatedCompContext(cs).asCur |cx|
    {
      src := createComp("Add")
      pre := (NumberPre)createComp("NumberPre")
      cs.root.add(src, "src")
      cs.root.add(pre, "pre")
      pre.from = "src.out"
      cx.step(cx.now + 1sec)
      cx.step(cx.now + 1sec)
      verifyNull(pre.out)
      src.set("inA", sn(4, Status.alarm))
      cx.step(cx.now + 1sec)
      cx.step(cx.now + 1sec)
      verifyEq(pre.out, sn(4))
      src.set("inA", null)
      cx.step(cx.now + 1sec)
      cx.step(cx.now + 1sec)
      verifyNull(src.get("out"))
      verifyEq(pre.out, sn(4))
    }
  }

  ** A bad status does not stay in a loop once its cause is gone: out keeps
  ** the last good value and is ok.  Passed on, a fault would come back to its
  ** own source each cycle and never leave.
  Void testBadStatusLeavesLoop()
  {
    SimulatedCompContext(cs).asCur |cx|
    {
      or  := createComp("Or")
      pre := (BoolPre)createComp("BoolPre")
      add := createComp("Add")
      num := (NumberPre)createComp("NumberPre")
      cs.root.add(or, "or")
      cs.root.add(pre, "pre")
      cs.root.add(add, "add")
      cs.root.add(num, "num")
      pre.from = "or.out"
      num.from = "add.out"
      num.initOut = Number(1)
      or.set("links", or.links.add("inB", Etc.link(pre.id, "out")))
      add.set("links", add.links.add("inB", Etc.link(num.id, "out")))
      step := |Obj b, Obj n| { or.set("inA", b); add.set("inA", n); cx.step(cx.now + 1sec) }

      step(sb(true, Status.fault), sn(5, Status.down))
      step(sb(true, Status.fault), sn(5, Status.down))
      verifyEq(pre.out, sb(false))
      verifyEq(num.out, sn(1))

      step(sb(true), sn(5))
      step(sb(true, Status.fault), sn(5, Status.down))
      verifyEq(pre.out, sb(true))
      verifyEq(num.out, sn(6))
      verifyEq(or.get("out"), sb(true, Status.fault))

      step(sb(true), StatusNumber(Number.nan))
      step(sb(true), sn(0, Status.alarm))
      verifyEq(num.out, sn(6))
      step(sb(true), sn(0))
      step(sb(true), sn(0))
      verifyEq(or.get("out"), sb(true))
      verifyEq(add.get("out"), sn(6))
    }
  }

  ** A from that names nothing, or an output of another type, is a fault
  Void testBadFrom()
  {
    SimulatedCompContext(cs).asCur |cx|
    {
      src := createComp("Not")
      pre := (NumberPre)createComp("NumberPre")
      pre.initOut = Number(7)
      cs.root.add(src, "src")
      cs.root.add(pre, "pre")
      src.set("in", sb(true))
      ["", "src", "src.nope", "gone.out", "a.b.c", "src.out"].each |from|
      {
        pre.from = from
        cx.step(cx.now + 1sec)
        cx.step(cx.now + 1sec)
        verifyEq(pre.out, sn(7, Status.fault), from)
      }
    }
  }
}
