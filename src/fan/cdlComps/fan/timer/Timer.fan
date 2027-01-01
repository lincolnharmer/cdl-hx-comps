//
// Copyright (c) 2026, SkyFoundry LLC
// Licensed under the Academic Free License version 3.0
//
// History:
//   15 Oct 2026  Lincoln Harmer  Creation
//    1 Jan 2027  Lincoln Harmer  Carry in cdlComps, for stock Haxall 4.0.7
//                                and out follows every cycle, not once a second
//

using xeto
using haystack
using hxComps::HxComp
using hxComps::StatusBool
using hxComps::StatusNumber

**
** Measures how long `in` has been true.  `out` is the time in seconds
** since `in` turned true, or 0 while it is false.  `passed` turns true
** when that time reaches `threshold`, and false when `in` turns false.
** With a threshold of 0, `passed` stays false until `in` turns true.  A
** negative threshold acts as 0.  This is the CDL `Logical.Timer` block.
** While `in` is true the component executes every cycle, so `out` is the
** time at that cycle and `passed` turns true on the first cycle at or after
** the threshold.  A step of the clock
** backward counts as no time, but the time between the executes either side
** of it is lost too, up to the size of the step.  While the host clock is
** behind the latest time it has seen, the component executes every cycle.
** A null `in` sets both outputs to null and an invalid `in` holds them,
** both keeping the state.
**
@Gen
class Timer : HxComp
{
  ** Input that runs the timer while true
  @Gen virtual StatusBool? in() { get("in") }

  ** Time at which `passed` turns true
  @Gen virtual Duration threshold { get {get("threshold")} set {set("threshold", it)} }

  ** Time in seconds since `in` turned true, or 0 while `in` is false
  @Gen virtual StatusNumber? out() { get("out") }

  ** True once `out` has reached `threshold`
  @Gen virtual StatusBool? passed() { get("passed") }

  new make()
  {
  }

  private Bool initialized
  private Bool lastIn

  ** When in turned true, on the own clock
  private Int entryAt

  private Bool passedVal
  private OwnClock clock := OwnClock()
  private static const Duration idleFreq := 1min

  private static const Unit secUnit := Unit("s")

  override Duration? onExecuteFreq()
  {
    // timed comps are collected when mounted, so never return null.  While
    // in is true onExecute asks for every cycle
    idleFreq
  }

  override Void onExecute()
  {
    // while the host clock is behind, execute every cycle (see OwnClock)
    now := clock.tick(cx.now)
    if (clock.behind) execute

    // null in keeps the state
    inVal := this.in
    if (inVal == null)
    {
      NullOut.set(this, "out")
      NullOut.set(this, "passed")
      return
    }

    // invalid in holds both outputs, which stay null after a null in
    status := inVal.status
    if (!status.isValid)
    {
      o := out
      p := passed
      if (initialized && o != null && p != null)
      {
        set("out", StatusNumber(o.num, status))
        set("passed", StatusBool(p.val, status))
      }
      return
    }

    u := inVal.val
    if (!initialized)
    {
      this.initialized = true
      this.entryAt = now
      this.passedVal = u && threshold <= 0ns
    }
    else if (u && !lastIn)
    {
      this.entryAt = now
      this.passedVal = threshold <= 0ns
    }
    else if (u)
    {
      if (elapsed(now) >= threshold) this.passedVal = true
    }
    else if (lastIn)
    {
      this.passedVal = false
    }
    this.lastIn = u

    // CDL y is continuous while u is true
    if (u) execute

    y := u ? elapsed(now) : 0ns
    set("out", StatusNumber(Number.makeDuration(y, secUnit), status))
    set("passed", StatusBool(passedVal, status))
  }

  ** Time since in turned true, on the own clock
  private Duration elapsed(Int now) { Duration(now - entryAt) }
}
