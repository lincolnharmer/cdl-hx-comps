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
** A linked output survives a null input on the stock engine
**
class NullOutTest : HxCompTest
{
  ** A linked output keeps its value and its link, so the next value arrives.
  ** An hx.comps comp loses the link, which is why NullOut exists.
  Void testLinkSurvivesNull()
  {
    verifyEq(passNull("kw.cdl.comps::Add"), StatusNumber?[sn(1), sn(1), sn(3)])
    verifyEq(passNull("hx.comps::Add"), StatusNumber?[sn(1), sn(1), sn(1)])
  }

  ** What a reader of the comp's out holds as its inA goes 1, null, 3
  private StatusNumber?[] passNull(Str qname)
  {
    acc := StatusNumber?[,]
    TestHxCompContext().asCur |cx|
    {
      a := createComp(qname)
      b := createComp("Add")
      cs.root.add(a)
      cs.root.add(b)
      b.set("links", b.links.add("inA", Etc.link(a.id, "out")))
      [sn(1), null, sn(3)].each |v|
      {
        a.set("inA", v)
        cs.execute
        acc.add(b.get("out"))
      }
      cs.root.remove(a.name)
      cs.root.remove(b.name)
    }
    return acc
  }

  ** The held output keeps its status too, and an unlinked one goes null
  Void testStatusAndUnlinked()
  {
    TestHxCompContext().asCur |cx|
    {
      a := createAndExec("Not")
      b := createAndExec("Not")
      b.set("links", b.links.add("in", Etc.link(a.id, "out")))
      setAndExec(a, "in", sb(false, Status.alarm))
      verifyEq(b.get("out"), sb(false, Status.alarm))
      setAndExec(a, "in", null)
      verifyEq(a.get("out"), sb(true, Status.alarm))
      b.set("links", b.links.remove("in", b.links.listOn("in").first))
      setAndExec(b, "in", null)
      verifyNull(b.get("out"))
      a.execute
      cs.execute
      verifyNull(a.get("out"))
    }
  }

  ** A linked output that never had a value takes 0 or false, status ok
  Void testNoValueYet()
  {
    TestHxCompContext().asCur |cx|
    {
      a := createComp("Add")
      n := createComp("Not")
      b := createComp("NumberSwitch")
      [a, n, b].each |c| { cs.root.add(c) }
      b.set("links", b.links.add("inTrue", Etc.link(a.id, "out")).add("inSwitch", Etc.link(n.id, "out")))
      cs.execute
      verifyEq(a.get("out"), sn(0))
      verifyEq(n.get("out"), sb(false))
      verifyNull(b.get("out"))
    }
  }

  ** A switch or select whose chosen input is null holds its linked out
  Void testSwitchAndSelect()
  {
    TestHxCompContext().asCur |cx|
    {
      s := createComp("NumberSwitch")
      x := createComp("NumberSelect")
      b := createComp("Add")
      [s, x, b].each |c| { cs.root.add(c) }
      b.set("links", b.links.add("inA", Etc.link(s.id, "out")).add("inB", Etc.link(x.id, "out")))
      s.set("inSwitch", sb(true)); s.set("inTrue", sn(2)); x.set("select", sn(1)); x.set("inA", sn(5))
      cs.execute
      verifyEq(b.get("out"), sn(7))
      s.set("inTrue", null); x.set("inA", null)
      cs.execute
      verifyEq(s.get("out"), sn(2))
      verifyEq(x.get("out"), sn(5))
      s.set("inTrue", sn(3)); x.set("inA", sn(6))
      cs.execute
      verifyEq(b.get("out"), sn(9))
    }
  }
}
