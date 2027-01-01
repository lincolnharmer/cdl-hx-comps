# Guideline 36 validation against MBL

This harness replays the Guideline 36 controller validation models of the Modelica Buildings Library (MBL) 14.0.0 through `cdlResolve` and `cdlComps` on a stock Haxall 4.0.7, and compares every recorded output with MBL's own Dymola reference results. It does the same for the chiller plant from a later MBL commit: see [The chiller plant](#the-chiller-plant).

The repository holds no MBL data. The harness downloads the MBL 14.0.0 release, checks its SHA-256, and derives everything from it at run time: the validation models' input signals, the controller parameters, the block defaults, Dymola's output interval and the reference results.

# Result

We replayed all 17 controller instances in MBL 14.0.0's 14 air-side Guideline 36 controller validation models (AHU, fan-coil and terminal-unit) at a 0.1 s step on a stock Haxall 4.0.7, as released. Of the 158 outputs MBL's reference records (101 samples each), 131 agree with the Dymola reference within 1e-5 x max(1, |ref|) at every sample. All 158 agree within 1e-3 x max(1, |ref|) at every sample, which is the default tolerance of the BuildingsPy regression tester that MBL's CI runs, applied pointwise (see [Limits](#limits)). Of the 27 that differ, 5 are explained by step-size discretization or a documented departure of a comp, and 22, up to 6.5e-4, are not yet explained. A one-step timing lag would show against these references in only 24 of the 158 outputs, and all 24 are among the 27 that differ.

`run.sh` reproduces the counts 158, 131, 27, 24 and the 1e-3 result, and prints the largest difference of each output that differs. The split of the 27 into 5 explained and 22 unexplained comes from separate analysis (step halving and exact solutions of the CDL equations) that this harness does not include. The documented departures are the `departures` of each `CdlClass` in `kw.cdl` ([Blocks](../../src/xeto/kw.cdl.doc/Blocks.md)).

# Prerequisites

- **Haxall 4.0.7 or SkySpark 4.0.7**, as released. The repo's [readme](../../readme.md#building) says how to get it. The published counts were made on Haxall 4.0.7. Until January 2027 they were made on a fork of Haxall, with the same counts. Against that fork every traced value of 156 of the 158 outputs is the same. The other two are `ySupFan` of `mzAhu` and `mzAhuUnspec`, which are closer to MBL here ([Comps](../../src/xeto/kw.cdl.doc/Comps.md#cycles)).
- **Java.** Whatever your Haxall runs on. The published counts were made on Java 21, with the default JVM options.
- **Python 3 with numpy.** The published counts were made with Python 3.13 and numpy 2.5.
- **bash.** On Windows, Git Bash.
- **Network access** to github.com for the MBL download (a 180 MB zip).
- **Time.** About one hour for all 17 instances at 0.1 s on one core. The two multi-zone AHU instances take under a minute each; most others take two to five minutes. Each instance is its own process, so you can run several `run.sh` side by side, each with other names.

# Running

The commands below use `python3`. Where only `python` is installed (Windows often), use `python`, and set `PYTHON=python` for `run.sh`, which otherwise tries `python3` first.

1. Fetch MBL 14.0.0 into a directory of your choice:

   ```
   python3 fetch_mbl.py <mbl dir>
   ```

   It downloads `Buildings-v14.0.0.zip` from the MBL release on GitHub, refuses it unless its SHA-256 is `e088afbb9582df183d978bd94615e209c714123130b84c20dd7d3593a6da31ad`, extracts the parts the harness reads, and prints the directory to use as `MBL_HOME`.

   On Windows without long paths enabled, `<mbl dir>` may be at most 79 characters long, because the deepest file it extracts lies 180 characters below it and Windows refuses paths over 259. The script checks this before it downloads. A zip you have already downloaded can be reused from a shorter directory with `python3 fetch_mbl.py <short dir> <path to Buildings-v14.0.0.zip>`; it is checked against the same SHA-256.

2. Build the libraries and the resolver into a Haxall path environment under a work directory:

   ```
   export FAN_HOME=<your Haxall 4.0.7 or SkySpark 4.0.7 directory>
   bash build.sh <work dir>
   ```

   `build.sh` copies the libraries and the sources of the two pods into `<work dir>/env`, writes an `env/fan.props` that puts `FAN_HOME` behind it, and compiles them there. It only reads `FAN_HOME`.

3. Replay and compare:

   ```
   export MBL_HOME='<the directory fetch_mbl.py printed>'
   bash run.sh <work dir> all
   ```

   or name instances from `instances.txt`, such as `bash run.sh <work dir> coolingOnly`. Each instance runs in its own JVM, one after another. `STEP` sets another replay step; the published counts are for the default, 0.1 s.

`summarize.py <run>...` prints the totals again for runs already made, for example `python3 summarize.py coolingOnly-0.1s` with `MBL_HOME` and `G36_WORK=<work dir>` set.

# What it does

For each instance, `gen_inputs.py` reads the validation model's `.mo` (`mo.py`, a small Modelica reader that refuses what it does not understand, and `network.py`, which splits its arrays into single signals) and rebuilds its source network:

- Every open-loop source block (constants, ramps, sines, pulses, unit delays, comparisons, timers, conversions, the occupancy schedule) is evaluated on the step grid t = k h as the CDL block defines it. A parameter the instance does not set takes the default from the block's own `.mo`. The controller inputs it drives go to `inputs.csv`.
- Blocks downstream of a controller output (the validation model's own `Not`, `Timer` and `Latch`) close loops back into the controller. The driver runs them in MBL's semantics on each step's outputs, so a loop through the validation model carries one step of delay. A closed-loop input starts from the reference's first sample where the reference records it, else from false or 0.
- The controller's parameters are the modifiers the validation model sets, evaluated from the model's own parameters.
- Dymola's raw output interval comes from the model's `.mos`. The validation model's own time events (pulse edges, ramp and sine start and end, sample instants, changes of its Boolean and Integer sources) go into the scenario.
- Every generated input the reference records is checked against it before the replay, formed at each sample the way `compare.py` forms an output (below), with the same tolerances. An input that disagrees fails the instance: `run.sh` does not replay it and exits with status 1. So does an input column the resolved graph has no point input for, or a point input nothing drives.

`G36Replay.fan` resolves the controller with `CdlResolver` into one flat graph of comps, loads it into a `CompSpace`, and steps it: apply the inputs for this step, move the clock to t, execute the comp space once, read the outputs, update the feedback blocks. It writes the outputs on every step near a reference sample, a raw Dymola output point or an event (`trace.csv`), every change of a Boolean or Integer output or Boolean input (`changes.csv`), and every change of every Boolean comp in the graph but a `BoolPre` (`events.csv`). It also writes the resolved graph (`graph.xeto`).

`compare.py` forms the comp's value at each reference sample the way BuildingsPy formed the reference: Dymola's raw output (the regular points plus every event, holding the event's left limit), resampled linearly onto the 101-point reference grid. Each sample of each output is then:

- **strict**: |comp - ref| <= 1e-5 x max(1, |ref|) for a Real; exact for a Boolean or Integer (within 1e-6 where the reference interpolates between raw points).
- **window**: not strict, but a logged event lies within one step of a raw point the value is formed from, and one of these holds. For a Real, the reference lies within the range the comp value takes when those raw points move by one step, or, on a raw point, the reference equals the comp's left limit carried forward by its own slope, 2 c(t - h) - c(t - 2h): Dymola prints the value just before an event, and for a value that jumps while it slopes that is the sloping line before the jump, extended to the event time. For a Boolean or Integer, the comp changed to the reference value within one step of the sample, or, where the reference interpolates a change, within one step of the event time the fraction implies.
- **mismatch**: anything else.

Independently, each sample passes the **funnel** check when |comp - ref| <= 1e-3 x max(1, |ref|). An output agrees within 1e-5 when every sample is strict, and within 1e-3 when every sample passes the funnel check.

`lagpower.py` asks how small a timing lag each output's reference could reveal: for a Real, the smallest tolerance over slope at any sample away from an event; for a Boolean or Integer, the shortest time from one of its changes to the next raw output point. `summarize.py` counts the outputs where a lag of one step would show and checks whether each is among the outputs that are not strict. A lag can only explain a difference where the reference can see one.

# Output

`run.sh` writes `<work dir>/runs/<name>-<step>s/` per instance:

| File | Content |
|-|-|
| `scenario.json` | the controller, its parameters, the step, the feedback blocks, the reference grid and the events |
| `inputs.csv`, `input-check.txt` | the open-loop inputs, and the check of each one the reference records |
| `trace.csv`, `changes.csv`, `events.csv` | the replay, as above |
| `graph.xeto`, `driver.txt`, `run.log` | the resolved graph, the harness revision, the replay log |
| `compare.txt` | per recorded column: largest difference and where, counts of strict, window and mismatch samples, the funnel count, then every mismatch with its time, comp value and reference value |

These files hold values derived from MBL. Do not commit them here.

Then it prints, per instance, its outputs and how many are strict, window, mismatch and funnel-ok, with each differing output as `name(samples, max |comp - ref|)`; then the totals; then:

```
outputs                                                      158
within 1e-5 x max(1, |ref|) at every sample (strict)         131
within 1e-3 x max(1, |ref|) at every sample (funnel)         158
outputs whose reference would reveal a one-step lag          24, of which 24 are among the 27 not strict
```

# The chiller plant

The harness also replays MBL's chiller plant, `Plants.Chillers`, from the commit `kw.cdl.g36.plant` is generated from: `a81f60acc3fbf98909a3437970e68d2475cb419c` of MBL's master branch, 23 December 2026. That package has 77 validation models, which hold 175 controller instances: the whole plant controller once, and its subsequences. All 175 replay. The rules and tolerances are those of the air side.

| | Signals recorded | Within 1e-5 at every sample | Within 1e-3 at every sample |
|-|-|-|-|
| Outputs of the instances | 603 | 560 | 589 |
| Signals inside them | 104 | 85 | 96 |

305 of the 603 outputs are constant in the reference, so those prove little. MBL's reference for the whole controller records 30 signals inside it and no output of its own. 27 of the 30 agree within 1e-5, one differs by 5.9e-4, and two have no value in the first step. The reference for `Towers.Staging.Validation.Controller` records no output that the class has today, only inputs.

These 22 signals are outside 1e-3 at one sample or more:

| Signals | Samples outside 1e-3 | Largest difference | Cause |
|-|-|-|-|
| `ySta` of the three instances of `Staging.SetPoints.Subsequences.Validation.Change` | 16, 16, 33 | 1 or 2 stages | One cycle of delay in each `Logical.Pre`. Two 15 minute timers end together in MBL and one cycle apart here, so a stage changes 15 minutes sooner. |
| `y` of three instances of `Generic.Validation.TimerWithReset` | 21, 21, 14 | 0.001 s | One cycle of 0.001 s, on a timer that is reset |
| `y` and `yConWatIsoVal` of `wseSta1`, `yTow` of `disTow` and `disTow1`, `yNumCel`, and `staSetCon.yUp` and `wseSta.uIni` in the whole controller | 1 each | first sample | The first cycle, before each `Logical.Pre` has passed its value on |
| `capReq.y` of the four instances of `SetpointController` | 10, 11, 10, 11 | 468 W of up to 2e6 W | The moving average. The reference works it out from a delayed integral, which is interpolated. The exact average of these sine waves is known, and the replay is within 0.001 W of it. |
| `tim.y` and `tim1.y` of `EnableLag_primary_dP`, `ySpeSet` of `WSEOperation`, `EnabledWSE.Validation.Controller` and `Towers.Validation.WithWSE` | 1 to 4 | 0.06 s, and 0.004 of full speed | The step. At a tenth of the step all five are within 1e-3. |

Each cause was tested. For the first three rows the replay was run again with `G36_SETTLE` set, which lets each `Logical.Pre` settle within one instant, as MBL does. Every one of those signals then agrees. That setting is a diagnostic. It is not how the engine runs, and no count here uses it. The 40 signals that agree within 1e-3 but not 1e-5 were not traced one by one.

The closed loops differ from the air side in one way. They run through the validation model's own `Logical.Pre` and hold blocks, which take no time in MBL. So at each step the driver repeats the cycle until no closed loop input changes. Each repeat is a cycle for the sequence too, so a `Logical.Pre` inside it also moves on. 40 of the 175 instances have such a loop.

To run it, clone modelica-buildings at that commit, and point `MBL_HOME` at its `Buildings` directory:

```
export MBL_HOME=<clone>/Buildings
bash run.sh <work dir> plant
```

`instances-plant.txt` lists the 175 names, and `run.sh` takes any of them. The step is 0.1 s, or a tenth of Dymola's output interval for a model of a few seconds. Allow an hour and a half on one core.

This is a replay. None of it was run on a real plant. MBL validates the whole controller in one arrangement only: two parallel chillers, headered pumps, variable speed condenser water pumps, a waterside economizer and modulating isolation valves. For every other arrangement the whole plant was resolved here but not checked against MBL.

# Limits

- The air-side subsequence validation models are not part of this result. `ThermalZones.Validation.ControlLoops` is not one of the 17.
- Only outputs count. A reference also records inputs and internal signals. `compare.txt` lists them, and `summarize.py` totals the internal signals apart, as `INNER`.
- The 1e-3 check takes BuildingsPy's default comparison tolerance, `tol = 1E-3`, which its regression tester assigns to the absolute tolerances in time and value and to the relative tolerance in value. That default was read in the source of BuildingsPy 5.2.1, the version MBL 14.0.0's CI configuration (`.travis.yml`, `.github/workflows/formatting.yml`) installs. The harness applies it pointwise on the reference grid, in value only. BuildingsPy's own funnel also widens the tube by the time tolerance; this harness does not, so its check is the stricter one.
- At 0.1 s the comparison is between a discrete-time replay and a variable-step Dymola solution. The event window exists for that: Dymola stores an event's left limit at the event time, and a replay step can land on either side of it.

# License

The harness is kW Engineering's work under the Academic Free License version 3.0 ([LICENSE](../../LICENSE)), except the code ported from MBL, which [NOTICE](NOTICE) names and which stays under MBL's license, reproduced there.
