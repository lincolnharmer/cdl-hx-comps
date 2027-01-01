//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps::HxComp
using hxComps::Status
using hxComps::StatusNumber

**
** One element of a list of numbers in sorted order, and where it stood.
**
@Gen
class SortRank : HxComp
{
  ** Input A
  @Gen virtual StatusNumber? inA() { get("inA") }

  ** Input B
  @Gen virtual StatusNumber? inB() { get("inB") }

  ** Input C
  @Gen virtual StatusNumber? inC() { get("inC") }

  ** Input D
  @Gen virtual StatusNumber? inD() { get("inD") }

  ** Input E
  @Gen virtual StatusNumber? inE() { get("inE") }

  ** Input F
  @Gen virtual StatusNumber? inF() { get("inF") }

  ** Input G
  @Gen virtual StatusNumber? inG() { get("inG") }

  ** Input H
  @Gen virtual StatusNumber? inH() { get("inH") }

  ** Input I
  @Gen virtual StatusNumber? inI() { get("inI") }

  ** Input J
  @Gen virtual StatusNumber? inJ() { get("inJ") }

  ** The number that stands at `rank` once the inputs are sorted
  @Gen virtual StatusNumber? out() { get("out") }

  ** The input it came from, 1 for `inA`
  @Gen virtual StatusNumber? index() { get("index") }

  ** The number of inputs that are read
  @Gen virtual Int numInputs { get {get("numInputs")} set {set("numInputs", it)} }

  ** The place in the sorted order, from 1
  @Gen virtual Int rank { get {get("rank")} set {set("rank", it)} }

  ** Smallest first, or largest first
  @Gen virtual Bool ascending { get {get("ascending")} set {set("ascending", it)} }

  override Void onExecute()
  {
    ins := [inA, inB, inC, inD, inE, inF, inG, inH, inI, inJ][0..<numInputs.max(1).min(10)]
    if (ins.any { it == null })
    {
      NullOut.set(this, "out")
      NullOut.set(this, "index")
      return
    }
    at := order(ins.map |x->Float| { x.num.toFloat }, ascending)[rank.max(1).min(ins.size) - 1]
    status := ins.reduce(Status.ok) |Status acc, x->Status| { acc.merge(x.status) }
    set("out", StatusNumber(ins[at].num, status))
    set("index", StatusNumber(Number(at + 1), status))
  }

  ** The index, from 0, of each value in sorted order. Modelica's
  ** `Vectors.sort` is a shell sort with gaps n/2, n/4, ... 1, and equal
  ** values end where its swaps leave them, so this takes the same steps.
  static Int[] order(Float[] v, Bool ascending)
  {
    Int[] idx := v.map |x, i->Int| { i }
    swap := |Int j, Int gap->Bool|
    {
      if (j < 0) return false
      a := v[idx[j]]; b := v[idx[j+gap]]
      return ascending ? a > b : a < b
    }
    for (gap := v.size / 2; gap > 0; gap /= 2)
      for (i := gap; i < v.size; ++i)
        for (j := i - gap; swap(j, gap); j -= gap)
          idx.swap(j, j + gap)
    return idx
  }
}
