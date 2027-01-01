//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using xetom
using haystack
using hxComps::Status
using hxComps::StatusBool
using hxComps::StatusNumber

**
** Nulls an output without losing its links.  The engine of Haxall 4.0.7
** removes a slot set to null, and with it the links that read the slot, so
** every later value stops there.  A linked output therefore keeps its value
** and status instead, or takes 0 or false with status ok when it has none.
** An output no link reads goes null.
**
internal const class NullOut
{
  static Comp set(Comp c, Str name)
  {
    if (!isLinked(c, name)) return c.set(name, null)
    if (c.get(name) != null) return c
    if (c.spec.slot(name).type.name == "StatusBool") return c.set(name, StatusBool(false, Status.ok))
    return c.set(name, StatusNumber(Number.zero, Status.ok))
  }

  ** Does a link read the slot.  The engine gives a slot a fat slot with one
  ** push target per link before it executes any component.
  static Bool isLinked(Comp c, Str name)
  {
    spi := (MCompSpi)c.spi
    if (!spi.isFat(name)) return false
    linked := false
    spi.fatten(name).eachPushTo { linked = true }
    return linked
  }
}
