//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps::Status
using hxComps::StatusNumber

**
** SortRank against Modelica's Vectors.sort
**
class SortRankTest : HxCompTest
{
  ** Wrong behaviour caught: equal values left in the order they came in,
  ** where Modelica's shell sort moves one past the other ({2,2,1,3}), or a
  ** descending order that is the ascending one reversed.
  Void testOrder()
  {
    // the example in Modelica's own documentation, counted from 0
    verifyEq(SortRank.order([-1f, 8f, 3f, 6f, 2f], true), [0, 4, 2, 3, 1])
    // worked by hand from the algorithm's steps
    verifyEq(SortRank.order([2f, 2f, 1f, 3f], true), [2, 1, 0, 3])
    verifyEq(SortRank.order([2f, 1f, 2f, 1f], true), [1, 3, 0, 2])
    verifyEq(SortRank.order([1f, 0f, 1f], false), [0, 2, 1])
    verifyEq(SortRank.order([5f], true), [0])
    verifyEq(SortRank.order(Float[,], true), Int[,])
  }

  ** Wrong behaviour caught: the index counted from 0, an input past
  ** numInputs sorted, or a value taken from another rank than its index.
  Void testComp()
  {
    TestHxCompContext().asCur |cx|
    {
      c := createComp("SortRank")
      c.set("numInputs", 3)
      c.set("rank", 2)
      c.set("inA", sn(30)); c.set("inB", sn(10)); c.set("inC", sn(20)); c.set("inD", sn(15))
      cs.root.add(c)
      cs.execute
      verifyEq(c.get("out"), sn(20))
      verifyEq(c.get("index"), sn(3))
      c.set("rank", 1)
      setAndExec(c, "ascending", false)
      verifyEq(c.get("out"), sn(30))
      verifyEq(c.get("index"), sn(1))
    }
  }

  ** Wrong behaviour caught: a rank computed with an input missing, or an
  ** input's status lost when another input takes the rank.
  Void testNullAndStatus()
  {
    TestHxCompContext().asCur |cx|
    {
      c := createComp("SortRank")
      c.set("numInputs", 2)
      c.set("inA", sn(3))
      cs.root.add(c)
      cs.execute
      verifyNull(c.get("out"))
      verifyNull(c.get("index"))
      setAndExec(c, "inB", sn(4, Status.stale))
      verifyEq(c.get("out"), sn(3, Status.stale))
      verifyEq(c.get("index"), sn(1, Status.stale))
    }
  }
}
