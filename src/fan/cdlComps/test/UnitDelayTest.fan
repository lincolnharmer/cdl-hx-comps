//
// Copyright (c) 2026, SkyFoundry LLC
// Licensed under the Academic Free License version 3.0
//
// History:
//   15 Oct 2026  Lincoln Harmer  Creation
//    1 Jan 2027  Lincoln Harmer  Carry in cdlComps, for stock Haxall 4.0.7
//                                with the loops broken by a NumberPre
//

using concurrent
using xeto
using haystack
using hxComps::Status
using hxComps::StatusNumber

class UnitDelayTest : HxCompTest
{
  ** 2025-10-15T00:00:00Z, on the grid of any whole second period
  static const DateTime T := DateTime.fromJava(1_760_486_400_000, TimeZone.utc)

  ** out is yStart, then in as of the instant before.  Through a NumberPre
  ** it captures in as it was on the instant's cycle, in any creation order,
  ** and linked directly a cycle later.
  Void testOpenChain()
  {
    [[0, 1, 2, 3], [3, 2, 1, 0]].each |order|
    {
      r := createComp("Add")
      pre := (NumberPre)createComp("NumberPre")
      delayed := newDelay
      direct := newDelay
      comps := [r, pre, delayed, direct]
      SimulatedCompContext(cs, T).asCur |cx|
      {
        order.each |i| { cs.root.add(comps[i], "c$i") }
        pre.from = "c0.out"
        link(pre, "out", delayed, "in")
        link(r, "out", direct, "in")
        r.set("inA", sn(1))
        cx.step(at(0))
        r.set("inA", sn(2))
        cx.step(at(1))
        verifyN(delayed, 0f)
        verifyN(direct, 0f)
        r.set("inA", sn(3))
        cx.step(at(10))
        verifyN(delayed, 1f)
        verifyN(direct, 2f)
        r.set("inA", sn(4))
        cx.step(at(11))
        cx.step(at(20))
        verifyN(delayed, 3f)
        verifyN(direct, 4f)
        comps.each |Comp c| { cs.root.remove(c.name) }
      }
    }
  }

  ** y[k+1] = 3*y[k] + 1, by two branches that may execute in either order,
  ** gives one trace in every creation order when a NumberPre breaks the loop
  Void testLoopEveryOrder()
  {
    verifyEq(loopTraces(true).unique, ["1,4,13,40"])
  }

  ** The same loop closed by a link: the engine leaves it in creation order
  Void testLinkedLoopDependsOnOrder()
  {
    verify(loopTraces(false).unique.size > 1)
  }

  private Str[] loopTraces(Bool broken)
  {
    traces := Str[,]
    (0..23).each |n|
    {
      left := [0, 1, 2, 3]
      p := [left.removeAt(n / 6), left.removeAt(n % 6 / 2), left.removeAt(n % 2), left.first]
      // ids are given in creation order, so create in the order p
      Comp?[] x := [null, null, null, null]
      p.each |i| { x[i] = i == 0 ? newDelay(10sec, 1f) : createComp(i == 1 ? "Multiply" : "Add") }
      x[1].set("inB", sn(2))
      x[2].set("inB", sn(1))
      pre := (NumberPre)createComp("NumberPre")
      SimulatedCompContext(cs, T).asCur |cx|
      {
        p.each |i| { cs.root.add(x[i], "c$i") }
        link(x[0], "out", x[1], "inA")
        link(x[0], "out", x[2], "inA")
        link(x[1], "out", x[3], "inA")
        link(x[2], "out", x[3], "inB")
        if (broken)
        {
          cs.root.add(pre, "pre")
          pre.from = "c3.out"
          link(pre, "out", x[0], "in")
        }
        else link(x[3], "out", x[0], "in")
        trace := Str[,]
        (0..30).each |s|
        {
          cx.step(at(s))
          if (s % 10 == 0) trace.add(((StatusNumber)x[0].get("out")).num.toStr)
        }
        traces.add(trace.join(","))
        x.each |y| { cs.root.remove(y.name) }
        if (broken) cs.root.remove("pre")
      }
    }
    return traces
  }

  ** A null, invalid or NaN capture keeps the register and out stays ok.  A run of
  ** held captures logs a warning, and a line at its end.
  Void testNullInvalidNaN()
  {
    u := newDelay
    SimulatedCompContext(cs, T).asCur |cx|
    {
      cs.root.add(u)
      acc := Float[,]
      recs := capture |->|
      {
        [sn(4), null, sn(5, Status.down), sn(Number.nan), sn(6, Status.alarm), sn(7)].each |v, i|
        {
          u.set("in", v)
          cx.step(at(10 * i))
          acc.add(u.out.num.toFloat)
          verifyEq(u.out.status, Status.ok)
          cx.step(at(10 * i + 1))
        }
      }
      verifyEq(acc, [0f, 4f, 4f, 4f, 4f, 6f])
      tag := "UnitDelay @${u.id}.in: "
      verifyEq(recs.findAll |x| { x.msg.startsWith(tag) }.map |x->Str| { "$x.level " + x.msg[tag.size..-1] }, [
        "warn null captured, holding 4 (repeats not logged until it recovers)",
        "info hold recovered (repeats not logged: 2)"])
    }
  }

  ** A period below 1ms is a fault on the held value and loses the
  ** capture due; 1ms is not a fault
  Void testPeriodFault()
  {
    u := newDelay(0ms, 2f)
    SimulatedCompContext(cs, T).asCur |cx|
    {
      cs.root.add(u)
      u.set("in", sn(9))
      cx.step(at(0))
      verifyN(u, 2f, Status.fault)
      u.period = 10sec
      cx.step(at(10))
      cx.step(at(11))
      cx.step(at(20))
      verifyN(u, 9f)
      u.set("in", sn(3))
      u.period = 999_999ns
      cx.step(at(21))
      verifyN(u, 9f, Status.fault)
      u.period = 1ms
      cx.step(at(30))
      verifyN(u, 9f)
    }
  }

  ** Run f and return the records the cdlComps log took meanwhile
  private LogRec[] capture(|->| f)
  {
    acc := LogRec[,]
    Actor.locals[key] = acc
    handler := |LogRec r| { if (r.logName == "cdlComps") (Actor.locals[key] as LogRec[])?.add(r) }
    Log.addHandler(handler)
    try f()
    finally
    {
      Log.removeHandler(handler)
      Actor.locals.remove(key)
    }
    return acc
  }

  private static const Str key := "cdlComps.unitDelayTest"

  private UnitDelay newDelay(Duration period := 10sec, Float yStart := 0f)
  {
    c := (UnitDelay)createComp("UnitDelay")
    c.period = period
    c.yStart = Number(yStart)
    return c
  }

  private static DateTime at(Int s) { T + Duration(s * 1sec.ticks) }

  private Void link(Comp from, Str fromSlot, Comp to, Str toSlot)
  {
    to.set("links", to.links.add(toSlot, Etc.link(from.id, fromSlot)))
  }

  private Void verifyN(UnitDelay c, Float v, Status status := Status.ok)
  {
    verifyEq(c.out?.num?.toFloat, v)
    verifyEq(c.out.status, status)
  }
}
