//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps

**
** The array forms the chiller plant uses: links to one element, children of
** two dimensions, vectorized composites and array classes, a vectorized
** Logical.Pre, a Sort, and an Extractor of more than ten inputs
**
class VectorsTest : ResolveTestBase
{
  static const Str src :=
    Str<|Gain: kw.cdl::CdlBlock {
           k: Number? <cdlParam, cdlName:"k", cdlType:"Real"> "1"
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"mul.out">
           mul: kw.cdl.comps::Multiply? <cdlInstance, cdlName:"mul", cdlOf:@kw.cdl::cdl-RealsMultiplyByParameter, cdlBind:{k:"k"}> { inA: <link:"u">, inB: <link:"mul_k.out"> }
           mul_k: hx.comps::NumberConst? <cdlFeed:"mul.k">
         }
         Total: kw.cdl::CdlBlock <cdlExpand> {
           n: Int? <cdlParam, cdlName:"n", cdlType:"Integer"> "2"
           k: List? <cdlParam, cdlName:"k", cdlType:"Real", cdlArraySize:"(n)", cdlDefault:"fill(1, n)">
           u: List? <cdlInput, cdlName:"u", cdlType:"Real", cdlArraySize:"(n)">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"ms.y">
           ms: kw.cdl::RealsMultiSum? <cdlInstance, cdlName:"ms", cdlOf:@kw.cdl::cdl-RealsMultiSum, cdlBind:{nin:"n", k:"k"}> { u: <link:"u"> }
         }
         V1: kw.cdl::CdlBlock <cdlExpand> {
           v: List? <cdlInput, cdlName:"v", cdlType:"Real", cdlArraySize:"(3)">
           w: hx.comps::StatusNumber? <cdlInput, cdlName:"w", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"ms.y">
           z: hx.comps::StatusNumber? <cdlOutput, cdlName:"z", cdlType:"Real", transient, readonly, link:"tot.y">
           ms: kw.cdl::RealsMultiMax? <cdlInstance, cdlName:"ms", cdlOf:@kw.cdl::cdl-RealsMultiMax, cdlBind:{nin:"2"}> { u_1: <link:"v[3]">, u_2: <link:"w"> }
           rep: kw.cdl::RoutingRealScalarReplicator? <cdlInstance, cdlName:"rep", cdlOf:@kw.cdl::cdl-RoutingRealScalarReplicator, cdlBind:{nout:"3"}> { u: <link:"w"> }
           tot: Total? <cdlInstance, cdlName:"tot"> { u_1: <link:"v[2]">, u_2: <link:"rep.y[3]"> }
         }
         V1a: kw.cdl::CdlBlock <cdlExpand> {
           v: List? <cdlInput, cdlName:"v", cdlType:"Real", cdlArraySize:"(3)">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"ms.y">
           ms: kw.cdl::RealsMultiMax? <cdlInstance, cdlName:"ms", cdlOf:@kw.cdl::cdl-RealsMultiMax, cdlBind:{nin:"3"}> { u_1: <link:"v[3]">, u_3: <link:"v[1]"> }
         }
         V1b: kw.cdl::CdlBlock <cdlExpand> {
           v: List? <cdlInput, cdlName:"v", cdlType:"Real", cdlArraySize:"(3)">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"v4.out">
           v4: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"v4", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"v[4]"> }
         }
         V2: kw.cdl::CdlBlock <cdlExpand> {
           n: Int? <cdlParam, cdlName:"n", cdlType:"Integer"> "2"
           ks: List? <cdlParam, cdlName:"ks", cdlType:"Real", cdlArraySize:"(n)", cdlDefault:"{10*i for i in 1:n}">
           u: List? <cdlInput, cdlName:"u", cdlType:"Real", cdlArraySize:"(n)">
           y: List? <cdlOutput, cdlName:"y", cdlType:"Real", cdlArraySize:"(n)", transient, readonly, link:"gai.y">
           gai: Gain? <cdlInstance, cdlName:"gai", cdlArraySize:"(n)", cdlBind:{k:"ks"}> { u: <link:"u"> }
         }
         V3: kw.cdl::CdlBlock <cdlExpand> {
           m: List? <cdlParam, cdlName:"m", cdlType:"Real", cdlArraySize:"(2,3)", cdlDefault:"{{1,2,3},{4,5,6}}">
           u: List? <cdlInput, cdlName:"u", cdlType:"Real", cdlArraySize:"(2)">
           y: List? <cdlOutput, cdlName:"y", cdlType:"Real", cdlArraySize:"(2)", transient, readonly, link:"mm.y">
           con: hx.comps::NumberConst? <cdlInstance, cdlName:"con", cdlOf:@kw.cdl::cdl-RealsSourcesConstant, cdlArraySize:"(2,3)", cdlBind:{k:"m"}>
           rep: kw.cdl::RoutingRealScalarReplicator? <cdlInstance, cdlName:"rep", cdlOf:@kw.cdl::cdl-RoutingRealScalarReplicator, cdlArraySize:"(2)", cdlBind:{nout:"fill(3,2)"}> { u: <link:"u"> }
           mul: kw.cdl.comps::Multiply? <cdlInstance, cdlName:"mul", cdlOf:@kw.cdl::cdl-RealsMultiply, cdlArraySize:"(2,3)"> { inA: <link:"con.out">, inB: <link:"rep.y"> }
           mm: kw.cdl::RealsMultiMax? <cdlInstance, cdlName:"mm", cdlOf:@kw.cdl::cdl-RealsMultiMax, cdlArraySize:"(2)", cdlBind:{nin:"fill(3,2)"}> { u: <link:"mul.out"> }
         }
         V4: kw.cdl::CdlBlock <cdlExpand> {
           u: List? <cdlInput, cdlName:"u", cdlType:"Boolean", cdlArraySize:"(2)">
           y: List? <cdlOutput, cdlName:"y", cdlType:"Boolean", cdlArraySize:"(2)", transient, readonly, link:"xo.out">
           xo: kw.cdl.comps::Xor? <cdlInstance, cdlName:"xo", cdlOf:@kw.cdl::cdl-LogicalXor, cdlArraySize:"(2)"> { inA: <link:"u">, inB: <link:"xo.out", cdlLoopCut, cdlLinkVia:"pr"> }
           pr: kw.cdl::CdlWire? <cdlInstance, cdlName:"pr", cdlOf:@kw.cdl::cdl-LogicalPre, cdlArraySize:"(2)", cdlBind:{pre_u_start:"{true,false}"}>
         }
         V5: kw.cdl::CdlBlock <cdlExpand> {
           n: Int? <cdlParam, cdlName:"n", cdlType:"Integer"> "23"
           u: List? <cdlInput, cdlName:"u", cdlType:"Real", cdlArraySize:"(n)">
           idx: hx.comps::StatusNumber? <cdlInput, cdlName:"idx", cdlType:"Integer">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"ext.y">
           ext: kw.cdl::RoutingRealExtractor? <cdlInstance, cdlName:"ext", cdlOf:@kw.cdl::cdl-RoutingRealExtractor, cdlBind:{nin:"n"}> { u: <link:"u">, index: <link:"idx"> }
         }
         V6: kw.cdl::CdlBlock <cdlExpand> {
           n: Int? <cdlParam, cdlName:"n", cdlType:"Integer"> "4"
           u: List? <cdlInput, cdlName:"u", cdlType:"Real", cdlArraySize:"(n)">
           y: List? <cdlOutput, cdlName:"y", cdlType:"Real", cdlArraySize:"(n)", transient, readonly, link:"srt.y">
           yIdx: List? <cdlOutput, cdlName:"yIdx", cdlType:"Integer", cdlArraySize:"(n)", transient, readonly, link:"srt.yIdx">
           srt: kw.cdl::RealsSort? <cdlInstance, cdlName:"srt", cdlOf:@kw.cdl::cdl-RealsSort, cdlBind:{nin:"n", ascending:"false"}> { u: <link:"u"> }
         }
         V7: kw.cdl::CdlBlock {
           have: Bool? <cdlParam, cdlName:"have", cdlType:"Boolean"> "true"
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real", cdlCondition:"have">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"ab.out">
           ab: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"ab", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
         }
         |>

  Lib lib() { if (libRef == null) libRef = temp(src); return libRef }
  private Lib? libRef

  private Void setNum(CompSpace cs, Str name, Float v) { (cs.root.get(name) as Comp).set("curVal", StatusNumber(Number(v), Status.ok)) }
  private Float getNum(CompSpace cs, Str name) { ((StatusNumber)(cs.root.get(name) as Comp).get("in")).num.toFloat }

  ** Wrong behaviour caught: an element link read as the whole array, the
  ** elements of a sink in another order than their indices, or one element
  ** of a replicator's output lost.
  Void testElementLinks()
  {
    g := resolve(lib, "V1")
    verifyEq(linkOf(g, "ms_L1_1", "inA"), "v_3.curVal")
    verifyEq(linkOf(g, "ms_L1_1", "inB"), "w.curVal")
    verifyEq(linkOf(g, "tot_ms_L1_1", "inA"), "v_2.curVal")
    verifyEq(linkOf(g, "tot_ms_L1_1", "inB"), "w.curVal")
  }

  ** Wrong behaviour caught: an element nothing drives left open, or an
  ** index past the end read as the last element.
  Void testElementRefusals()
  {
    verifyRefuses(["ms.u", "nothing drives element [2]"], |->Obj?| { return resolve(lib, "V1a") })
    verifyRefuses(["v4.inA", "v[4]", "shape [3]"], |->Obj?| { return resolve(lib, "V1b") })
  }

  ** Wrong behaviour caught: every element of a vectorized composite given
  ** the first one's binding or input.
  Void testVectorizedComposite()
  {
    g := resolve(lib, "V2", Etc.dict1("n", Number(3)))
    verifyEq(compNames(g), ["gai_1_mul", "gai_1_mul_k", "gai_2_mul", "gai_2_mul_k", "gai_3_mul", "gai_3_mul_k", "u_1", "u_2", "u_3", "y_1", "y_2", "y_3"])
    verifyEq(comp(g, "gai_2_mul")["cdlPath"], "gai[2].mul")
    verifyNum(valOf(g, "gai_3_mul", "inB"), 30f, null)
    verifyEq(linkOf(g, "gai_3_mul", "inA"), "u_3.curVal")
    verifyEq(linkOf(g, "y_2", "in"), "gai_2_mul.out")
    verifyRefuses(["parameter ks has shape [2]", "gives [3]"], |->Obj?| { return resolve(lib, "V2", Etc.dict2("n", Number(3), "ks", Obj?[Number(1), Number(2)])) })
  }

  ** Wrong behaviour caught: rows and columns of a two-dimensional child
  ** swapped, its binding given by row alone, or a vectorized array class
  ** reading the whole matrix in place of its row.
  Void testTwoDimensions()
  {
    g := resolve(lib, "V3")
    verifyEq(comp(g, "mul_2_1")["cdlPath"], "mul[2,1]")
    verifyEq(linkOf(g, "mul_2_1", "inA"), "con_2_1.out")
    verifyNum(comp(g, "con_2_1")["out"], 4f, null)
    verifyEq(linkOf(g, "mul_2_1", "inB"), "u_2.curVal")
    verifyEq(linkOf(g, "mm_2_L1_1", "inC"), "mul_2_3.out")
    cs := load(g)
    setNum(cs, "u_1", 10f); setNum(cs, "u_2", -1f)
    execute(cs)
    verifyEq(getNum(cs, "y_1"), 30f)
    verifyEq(getNum(cs, "y_2"), -4f)
  }

  ** Wrong behaviour caught: a vectorized Logical.Pre losing its start
  ** values, or one start value given to every element.
  Void testVectorizedPre()
  {
    g := resolve(lib, "V4")
    verifyEq(comp(g, "pr_1")["from"], "xo_1.out")
    verifyEq(comp(g, "pr_1")["initOut"], true)
    verifyEq(comp(g, "pr_2")["from"], "xo_2.out")
    verifyEq(comp(g, "pr_2")["initOut"], false)
    verifyEq(linkOf(g, "xo_2", "inB"), "pr_2.out")
  }

  ** Wrong behaviour caught: an index read in the wrong group of ten, off by
  ** one where the groups meet, or not clamped at either end.
  Void testLongExtractor()
  {
    cs := load(resolve(lib, "V5"))
    (1..23).each |i| { setNum(cs, "u_$i", i.toFloat * 100f) }
    [-3: 1, 0: 1, 1: 1, 10: 10, 11: 11, 20: 20, 21: 21, 23: 23, 40: 23].each |want, idx|
    {
      setNum(cs, "idx", idx.toFloat)
      execute(cs)
      verifyEq(getNum(cs, "y"), want.toFloat * 100f, "index $idx")
    }
  }

  ** Wrong behaviour caught: Sort ascending where descending was asked, or
  ** its indices not those of the values beside them.
  Void testSort()
  {
    cs := load(resolve(lib, "V6"))
    [5f, 9f, 5f, 7f].each |v, i| { setNum(cs, "u_${i+1}", v) }
    execute(cs)
    verifyEq((1..4).toList.map |i->Float| { getNum(cs, "y_$i") }, Float[9f, 7f, 5f, 5f])
    idx := (1..4).toList.map |i->Int| { getNum(cs, "yIdx_$i").toInt }
    verifyEq(idx[0..1], [2, 4])
    verifyEq(idx[2..3].sort, [1, 3])
    verifyRefuses(["srt", "over 11 inputs"], |->Obj?| { return resolve(lib, "V6", Etc.dict1("n", Number(11))) })
  }

  ** Wrong behaviour caught: a comp left with an open input where the
  ** configuration removes what drives it.
  Void testRemovedDriverRefuses()
  {
    verifyEq(linkOf(resolve(lib, "V7"), "ab", "inA"), "u.curVal")
    verifyRefuses(["ab.inA", "nothing drives it", "u"], |->Obj?| { return resolve(lib, "V7", Etc.dict1("have", false)) })
  }
}
