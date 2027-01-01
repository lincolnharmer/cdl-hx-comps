//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack

**
** What one CDL instance resolved to
**
internal enum class InstKind
{
  composite,   // a G36 composite or a composed kw.cdl class: holds children
  comp,        // an elementary class run by one comp
  array,       // an array class, expanded when its outputs are read
  wire,        // a link class (IntegerToReal, Pre): data, never a comp
  feed         // a comp the generator added beside a child
}

**
** One resolved instance of the tree
**
internal class Inst
{
  new make(InstKind kind, Str path, Str cdlPath, Spec slot, Spec type, Inst? parent)
  {
    this.kind = kind
    this.path = path
    this.cdlPath = cdlPath
    this.slot = slot
    this.type = type
    this.parent = parent
  }

  const InstKind kind
  ** The instance path in Xeto slot names: `conLoo.conCoo`, `booToInt[2]`
  const Str path
  ** The instance path in CDL names
  const Str cdlPath
  ** The child slot in the parent's spec (the type itself for the root)
  Spec slot
  ** The type: a composite spec, a comp, an array class
  Spec type
  Inst? parent
  ** The element of a vectorized child this is, each index from 1: [2], or
  ** [1, 2] of a two-dimensional one; null for any other child
  Int[]? at
  ** A composite's or array's parameters (CDL names), or an elementary
  ** child's bound parameter values (CdlClass keys)
  Str:Obj? env := [:]
  ** The CdlClass of an elementary, array or wire child
  Dict? cls
  ** An array's input signals that break a loop
  Sig[] cutIns := [,]
  ** A composite's present children by name (`booToInt[2]` for elements)
  Str:Inst kids := [:]
  ** A composite's vectorized children: base name to shape
  Str:Int[] vec := [:]
  ** A composite's children and connectors that a condition removed
  Str:Bool gone := [:]
  ** The temperature kind of parameters: true for a difference, false for
  ** an absolute temperature, keyed as `env` is
  Str:Bool deltaFacts := [:]
  ** The SI unit of parameters, declared or passed on by a binding, keyed as
  ** `env` is
  Str:Str unitFacts := [:]
  ** The parameter each unit fact was declared on, keyed as `unitFacts`
  Str:Str unitFrom := [:]
  ** The SI unit P carries, for a parameter bound to 1/P, keyed as `env` is
  Str:Str perFacts := [:]
  ** A composite's parameters left out because their enable condition is
  ** false, each to the reason
  Str:Str exempt := [:]
  ** Parameters that hold a default the configuration switches off, or are
  ** bound to one, keyed as `env` is
  Str:Bool idle := [:]
  ** Every element of a shape in row-major order, each index from 1
  static Int[][] elements(Int[] sh)
  {
    acc := Int[][Int[,]]
    sh.each |n|
    {
      next := Int[][,]
      acc.each |at| { for (k := 1; k <= n; ++k) next.add(at.dup.add(k)) }
      acc = next
    }
    return acc
  }

  ** `[2]`, `[1,2]`, or nothing for null
  static Str subscript(Int[]? at) { at == null ? "" : "[" + at.join(",") + "]" }

  ** The indices of `u[1,2]`, or null for a name with none
  static Int[]? indices(Str name)
  {
    i := name.index("[")
    return i == null ? null : name[i+1..-2].split(',').map |s->Int| { s.toInt }
  }

  ** `u` of `u[1]`
  static Str baseName(Str name) { i := name.index("["); return i == null ? name : name[0..<i] }

  ** True for the root
  Bool isRoot() { parent == null }
  ** The flat comp name: dots and brackets become underscores
  Str flatName() { FlatGraph.flatName(path) }

  override Str toStr() { "$kind $path" }
}

**
** A scalar endpoint of the flat graph: one slot of one flat comp
**
internal const class Ep
{
  new make(Str comp, Str slot) { this.comp = comp; this.slot = slot }
  const Str comp
  const Str slot
  override Str toStr() { "${comp}.${slot}" }
  override Bool equals(Obj? that) { x := that as Ep; return x != null && x.comp == comp && x.slot == slot }
  override Int hash() { toStr.hash }
}

**
** A resolved driver: one endpoint for a scalar, or the elements of an
** array in row-major order with its shape. An element is cut when a link on
** its way carries `cdlLoopCut`; `pres` holds the Logical.Pre on the way of
** each, if any.
**
internal class Sig
{
  new make(Ep[] eps, Int[] shape)
  {
    this.eps = eps
    this.shape = shape
    eps.each { cuts.add(false); pres.add(null) }
  }
  Ep[] eps
  Int[] shape
  Bool[] cuts := [,]
  Inst?[] pres := [,]
  ** The SI unit and temperature kind facts of the connectors on the way
  Str[] units := [,]
  Bool[] deltas := [,]

  Bool isScalar() { shape.isEmpty }

  ** True when two shapes are equal, whatever the element type of the lists
  static Bool same(Int[] a, Int[] b)
  {
    if (a.size != b.size) return false
    for (i := 0; i < a.size; ++i) if (a[i] != b[i]) return false
    return true
  }

  ** Element k (from 1) of a one-dimensional signal, or row k of a
  ** two-dimensional one
  Sig elem(Int k)
  {
    if (shape.isEmpty) throw Err("elem of a scalar")
    m := shape.size == 1 ? 1 : shape[1]
    r := (k-1)*m..<k*m
    res := copyFacts(Sig(eps[r], shape[1..-1]))
    res.cuts = cuts[r]
    res.pres = pres[r]
    return res
  }

  ** The signals in order, each of one shape, as one array of shape `outer`
  static Sig join(Sig[] parts, Int[] outer)
  {
    res := Sig(Ep[,], outer.dup.addAll(parts.first?.shape ?: Int[,]))
    parts.each |x|
    {
      res.eps.addAll(x.eps); res.cuts.addAll(x.cuts); res.pres.addAll(x.pres)
      res.units.addAll(x.units); res.deltas.addAll(x.deltas)
    }
    res.units = res.units.unique
    res.deltas = res.deltas.unique
    return res
  }

  ** Every element is cut
  Void cutAll() { cuts = cuts.map |->Bool| { true } }

  Bool isCut() { cuts.any { it } }

  ** The link from element i, counted from 0
  FlatLink link(Int i := 0) { FlatLink(eps[i], cuts[i], pres[i]) }

  Sig dup()
  {
    res := copyFacts(Sig(eps, shape))
    res.cuts = cuts.dup
    res.pres = pres.dup
    return res
  }

  ** Give `to` the units and kinds the connectors on the way state
  Sig copyFacts(Sig to)
  {
    to.units = units.dup
    to.deltas = deltas.dup
    return to
  }

  override Str toStr() { shape.isEmpty ? eps.first.toStr : "$shape $eps" }
}
