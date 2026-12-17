#!/bin/bash
# Compare the payloads of runPeds.sh and runPedsPCL.sh, channel by channel:
#   comparePeds.sh <Pedestals.db> <promptCalibConditions.db> [PedestalWidths.db]
# runPeds.sh does not write the widths to sqlite: they are only compared if the third file is given.
set -e
if [ $# -lt 2 ]; then sed -n '2,4s/^# *//p' $0; exit 1; fi
HERE=$(dirname $(readlink -f $0))

rm -f Reference*_Run*.txt PCL*_Run*.txt
cmsRun ${HERE}/dumpPeds_cfg.py Reference $1 Tag ${3:+$3 Tag}
cmsRun ${HERE}/dumpPeds_cfg.py PCL $2 HcalPedestals_pcl $2 HcalPedestalWidths_pcl
python3 ${HERE}/comparePeds.py Reference PCL
