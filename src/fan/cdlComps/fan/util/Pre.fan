//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps::HxComp
using hxComps::Status
using hxComps::StatusBool
using hxComps::StatusNumber
using hxComps::StatusVal

**
** The base spec for components that give the value another component's
** output had at the end of the previous cycle.  This is how a loop runs on
** the engine of Haxall 4.0.7, which orders components by their links: it
** cannot order a loop of links, and then runs the loop, and all that reads
** it, in the order of the component ids.  A `Pre` has no link in.  It names
** its source in `from`, so the links around it have no loop, and it reads
** the source at the start of each cycle, before any component executes.
**
** `out` is `initOut` until the source first has a good value.  A null, NaN or
** invalid source keeps the last `out`, and `out` is ok: a bad status passed on
** would come back round the loop each cycle, and stay after its cause is gone.
** The log says so once.  A `from` that names no output of a component beside
** this one, or one of another type, gives `out` status fault.
**
** A source slot set from outside the space between two cycles is read on the
** next cycle, with no delay, so `from` names a component that executes.
**
@Gen
abstract class Pre : HxComp
{
  ** The source: `name.slot` of a component beside this one
  @Gen virtual Str from { get {get("from")} set {set("from", it)} }

  ** The value to give: the source's last good one, as the last cycle left it
  private StatusVal? val

  private HoldLog holdLog := HoldLog("from")

  ** The engine asks every timed component for its frequency at the start of
  ** each cycle, before it executes any.  So this is where the source is read.
  override Duration? onExecuteFreq()
  {
    v := source
    if (v != null && v != val) { val = v; execute }
    return 1min
  }

  override Void onExecute()
  {
    v := val ?: initVal
    if (v != null && v != get("out")) set("out", v)
  }

  ** The source's value with status ok, or null to keep the last one
  private StatusVal? source()
  {
    path := from.split('.')
    comp := path.size == 2 ? parent?.child(path[0], false) : null
    if (comp?.spec?.slot(path.last, false) == null) return fault
    v := comp.get(path[1])
    if (v == null) return null
    if (!isVal(v)) return fault
    s := (StatusVal)v
    if (!s.status.isValid || (s.val as Number)?.isNaN == true)
    {
      holdLog.held(this, s, get("out"))
      return null
    }
    holdLog.ok(this)
    return good(s)
  }

  ** `out` before the source has a value, null for none
  protected abstract StatusVal? initVal()

  ** The last value, or `initOut`, with status fault
  protected abstract StatusVal fault()

  ** Is this a value `out` takes
  protected abstract Bool isVal(Obj v)

  ** The value with status ok
  protected abstract StatusVal good(StatusVal v)
}

**
** Gives a bool as it was at the end of the previous cycle.  See `Pre`.
** This is the CDL `Logical.Pre` block, with `pre_u_start` on `initOut`.
**
@Gen
class BoolPre : Pre
{
  ** Value of out until the source has one
  @Gen virtual Bool initOut { get {get("initOut")} set {set("initOut", it)} }

  ** The source's value at the end of the previous cycle
  @Gen virtual StatusBool? out() { get("out") }

  protected override StatusVal? initVal() { StatusBool(initOut) }
  protected override StatusVal fault() { StatusBool(out?.val ?: initOut, Status.fault) }
  protected override Bool isVal(Obj v) { v is StatusBool }
  protected override StatusVal good(StatusVal v) { v.status.isOk ? v : StatusBool(((StatusBool)v).val) }
}

**
** Gives a number as it was at the end of the previous cycle.  See `Pre`.
** With no `initOut`, `out` is null until the source has a value.
**
@Gen
class NumberPre : Pre
{
  ** Value of out until the source has one
  @Gen virtual Number? initOut { get {get("initOut")} set {set("initOut", it)} }

  ** The source's value at the end of the previous cycle
  @Gen virtual StatusNumber? out() { get("out") }

  protected override StatusVal? initVal() { initOut == null ? null : StatusNumber(initOut) }
  protected override StatusVal fault() { StatusNumber(out?.num ?: (initOut ?: Number.nan), Status.fault) }
  protected override Bool isVal(Obj v) { v is StatusNumber }
  protected override StatusVal good(StatusVal v) { v.status.isOk ? v : StatusNumber(((StatusNumber)v).num) }
}
