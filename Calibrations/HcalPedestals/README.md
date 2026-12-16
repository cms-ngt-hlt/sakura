# HCAL pedestals

| File | Purpose |
|---|---|
| `runPeds.sh` | reference procedure: HcalNano + standalone macro, writes `Pedestals.db` |
| `runPedsPCL.sh` | same input with the ALCARECO / ALCAPROMPT / ALCAHARVEST workflow, writes `promptCalibConditions.db` |
| `comparePeds.sh` | compares the two payloads channel by channel (uses `dumpPeds_cfg.py` and `comparePeds.py`) |

`runPedsPCL.sh` needs the CMSSW branch
[`hcalPedestalsInPCL_workflow`](https://github.com/sakura-ngt/cmssw/tree/hcalPedestalsInPCL_workflow), tested in
`CMSSW_20_1_X_2026-12-15-2300`. `NEVENTS`, `NTHREADS`, `GT` and `ERA` can be overridden from the environment.

```bash
NTHREADS=8 ./runPedsPCL.sh
./comparePeds.sh Pedestals.db promptCalibConditions.db
```

To compare the widths too, convert also the second table written by the macro, as `runPeds.sh` does for the first, and
pass it as third argument:

```bash
./writetoSQL.csh 2026 PedestalWidths PedestalTableWidth.txt Tag 403244 403244 PedestalWidths.db
./comparePeds.sh Pedestals.db promptCalibConditions.db PedestalWidths.db
```

The text tables are read through a `FileInPath`: run the conversion from `$CMSSW_BASE/src`.
