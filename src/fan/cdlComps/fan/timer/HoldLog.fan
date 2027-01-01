//
// Copyright (c) 2026, SkyFoundry LLC
// Licensed under the Academic Free License version 3.0
//
// History:
//   16 Oct 2026  Lincoln Harmer  Creation
//    1 Jan 2027  Lincoln Harmer  Carry in cdlComps, for stock Haxall 4.0.7
//

using xeto
using haystack
using hxComps::StatusVal

**
** Logs a run of captures that a hold keeps through a null, invalid or
** NaN in, which its ok out does not show: a warning at the onset, a line
** at the end, and a count of the repeats between.
**
internal class HoldLog
{
  ** The slot the value is read by, which the lines name
  new make(Str slot := "in") { this.slot = slot }

  private const Str slot

  ** Is a run of held captures in progress
  Bool isHolding { private set }

  ** Held captures since the logged onset, while holding
  Int numSuppressed { private set }

  ** A capture of u was held at the register value reg
  Void held(Comp c, StatusVal? u, Obj? reg)
  {
    if (isHolding) { numSuppressed++; return }
    isHolding = true
    log.warn("${name(c)}: ${reason(u)}, holding $reg (repeats not logged until it recovers)")
  }

  ** A good capture: logs the end of a run
  Void ok(Comp c)
  {
    if (!isHolding) return
    isHolding = false
    log.info("${name(c)}: hold recovered (repeats not logged: $numSuppressed)")
    numSuppressed = 0
  }

  private Str name(Comp c) { "${c.spec.name} @${c.id}.$slot" }

  private static Str reason(StatusVal? u)
  {
    if (u == null) return "null captured"
    if (!u.status.isValid) return "status $u.status captured"
    return "NaN captured"
  }

  private static const Log log := Log.get("cdlComps")
}
