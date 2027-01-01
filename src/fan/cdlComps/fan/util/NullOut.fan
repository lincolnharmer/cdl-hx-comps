//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using xetom

**
** Nulls an output without losing its links.  The engine of Haxall 4.0.7
** removes a slot set to null, and with it the links that read the slot, so
** every later value stops there.  A linked output therefore keeps its value
** and status instead.  An output that never had a value stays null: the
** engine leaves such a slot, and its links, alone.  An output no link reads
** goes null.
**
internal const class NullOut
{
  static Comp set(Comp c, Str name)
  {
    c.get(name) == null || isLinked(c, name) ? c : c.set(name, null)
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
