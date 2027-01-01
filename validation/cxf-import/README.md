# Imported CXF, run on the engine

This harness takes CXF files that other tools wrote, imports them with [cxf_import.py](../../src/gen/cxf_import.py), resolves each sequence with `cdlResolve`, and runs it on Haxall's component engine. It compares the outputs with values worked out by hand from the equations of the CDL blocks. [Import](../../src/xeto/kw.cdl.doc/Import.md) describes the importer.

# Result

On a stock Haxall 4.0.7 and on a stock SkySpark 4.0.7, with nothing in either patched or replaced:

| Script | Sequences | Values | Differ |
|-|-|-|-|
| `run.sh`, against values worked out by hand | 5 | 60 | 0 |
| `sweep.sh`, against [evaluate.py](evaluate.py) | 165 | 323,400 | 111 |

To see that the harness can fail, one expected value, one threshold of ERV-0001 and one of SYS-0010 were changed in turn. Each was reported.

# Running

```
export FAN_HOME=<your Haxall 4.0.7 or SkySpark 4.0.7>
bash validation/cxf-import/run.sh <work dir>
```

The repo's [readme](../../readme.md#building) says how to get Haxall. The script builds this repo's pods and libraries under `<work dir>`, with [validation/mbl-g36/build.sh](../mbl-g36/build.sh), and changes nothing in `FAN_HOME`. It needs Python 3.12 or later, as `python3` or `python`, or named by `PYTHON`. It downloads two public projects once, at pinned commits, through [cxf_corpora.py](../../src/gen/cxf_corpora.py). None of their files are kept in this repo.

`export.sh <work dir>` writes this repo's 189 Guideline 36 sequences as CXF, the chiller plant's 73 under `plant/`. The round trip tests read them:

```
bash validation/cxf-import/export.sh <work dir>
CDL_EXPORTS=<work dir>/exports python3 -X utf8 -m pytest src/gen/test_cxf_corpora.py
```

# The sweep

`run.sh` holds five sequences to values a person worked out. `sweep.sh` holds many more to a program. Run it after `run.sh`, on the same work directory:

```
bash validation/cxf-import/sweep.sh <work dir>
```

[evaluate.py](evaluate.py) reads the same CXF files and works out every output at every minute. It shares no code with the importer, the generator or the resolver, and its blocks are the equations of the CDL definitions written again in Python. So a fault in the importer and the same fault in the evaluation would have to be made twice.

- 133 fault rules of open-control-library. The other eight use `CivilTime`, which the importer refuses.
- 32 sequences of open-control-engine: 28 from Guideline 36 and its utilities, and 4 with blocks written in place.

Each runs for 10 hours, or for two and a half times its longest delay, up to 17 days. The inputs are random levels around the numbers the sequence compares with. Of 42 tries or fewer, the one that moves the most signals is used. 804 of the 839 Boolean signals take both values. The script lists the 11 outputs that never move, so for those only one value was seen.

**What differs.** 111 values, in AHU-0022, HW-0011, SYS-0006, VAV-0005 and VFD-0004. All five take a moving average. CDL integrates the input as it is, and here it holds between steps. Haxall's `MovingAverage` draws a straight line from one sample to the next, so a threshold is crossed a minute or so earlier or later. Worked out with straight lines (`evaluate.py --lines`), none of the five differs.

**What time 0 is.** CDL samples at the multiples of a period in absolute time, and the comps count them from 1 January 1970. So a weekly sampler does not start its week when the sequence starts. The harness starts each case on a day that is a multiple of 21 from then, which makes time 0 a sample of every period in these files.

# How the values were worked out

Time is in seconds from the start, and each case steps every 60 s. `TrueDelay` gives true once its input has been true for its delay, and false at once when the input turns false. A threshold with no hysteresis compares strictly.

**example.jsonld.** The fault needs supply air more than 3 K over its setpoint, with a 0.5 K hysteresis, for 600 s with the fan on.

| From | Error | Fan | Fault |
|-|-|-|-|
| 0 | 2 K | on | false |
| 300 | 4 K | on | true from 300 + 600 = 900 |
| 960 | 2.8 K | on | still true, since it is over 3 - 0.5 |
| 1020 | 2.4 K | on | false |
| 1200 | 5 K | on | would be true from 1800 |
| 1500 | 5 K | off | the delay starts over |
| 1560 | 5 K | on | true from 2160 |

**ERV-0001**, low effectiveness of an energy recovery unit. Effectiveness is (leaving - outside) / (exhaust - outside). The fault needs 0.75 less the effectiveness to be over 0.15, and the exhaust to differ from the outside by more than 5, for 1800 s while enabled.

| From | Leaving, outside, exhaust | Effectiveness | Fault |
|-|-|-|-|
| 0 | 10, 0, 20 | 0.5, short by 0.25 | true from 1800 |
| 1860 | 15, 0, 20 | 0.75, short by 0 | false |
| 1920 | 15, 0, 4 | the difference is only 4, so it cannot be judged | false |
| 1980 | 11, 0, 20 | 0.55, short by 0.2 | true from 3780 |
| 3840 | disabled | | false |

**SYS-0010**, a sensor that jumps. The fault is a step of more than 10 from the sample 60 s before, once 120 s have passed.

| At | Reading | Step | Fault |
|-|-|-|-|
| 0 and 60 | 22 | the sample before is not there yet | false, and the history is not ready |
| 120 | 22 | 0 | false, and the history is ready |
| 300 | 40 | 18 | true |
| 360 | 40 | 0 | false |
| 600 | 25 | -15 | true |
| 660 | 40 | 15 | true |
| 720 | 40 | 0 | false |
| 900 | 50 | 10, which is not more than 10 | false |

**HW-0012**, too many boilers staged at low load. The fault needs a load fraction from 0 to 1 and under 0.35, with more than one stage on, for 900 s.

| From | Load, stages | Load is valid, low, stages in excess | Fault |
|-|-|-|-|
| 0 | 0.2, 2 | yes, yes, yes | true from 900 |
| 960 | 1.2, 2 | no, no, yes | false |
| 1020 | 0.2, 1 | yes, yes, no | false |
| 1080 | -0.1, 3 | no, yes, yes | false, also after another 1020 s |

**TimeSuppression**, from Guideline 36's generic sequences. A setpoint change holds the output false for 540 s per kelvin between the new setpoint and the zone, at most 1800 s. The output turns true when the timer is over that time, not when it reaches it. The zone is at 294.15 K, and the setpoint is sampled every 120 s.

| At | Setpoint | Held for | Output |
|-|-|-|-|
| 0 | 295.15 K | | true |
| 600 | 296.15 K, 2 K from the zone | 1080 s | false to 1680, true at 1740 |
| 3000 | 300.15 K, 6 K from the zone | 3240 s, cut to 1800 s | false to 4800, true at 4860 |

# License

The harness and example.jsonld are kW Engineering's work under the Academic Free License version 3.0 ([LICENSE](../../LICENSE)).
