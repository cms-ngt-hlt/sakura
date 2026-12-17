# dump HCAL pedestals and widths to text:
#   cmsRun dumpPeds_cfg.py <prefix> [pedestals.db tag [widths.db tag]]
# Without sqlite files, the plain and effective ones of the global tag are dumped
import sys
import FWCore.ParameterSet.Config as cms
args = [a for a in sys.argv[1:] if not a.endswith('.py')]
from Configuration.Eras.Era_Run3_2026_cff import Run3_2026
process = cms.Process("DUMP", Run3_2026)
process.load("Configuration.StandardSequences.GeometryRecoDB_cff")
process.load("Configuration.StandardSequences.FrontierConditions_GlobalTag_cff")
process.GlobalTag.globaltag = '160X_dataRun3_HLT_v1'
dump = []
if len(args) > 1:
    for what, db, tag in zip(('Pedestals', 'PedestalWidths'), args[1::2], args[2::2]):
        dump.append(what)
        process.GlobalTag.toGet.append(cms.PSet(record=cms.string('Hcal%sRcd' % what),
                                                tag=cms.string(tag),
                                                connect=cms.string('sqlite_file:' + db)))
else:
    dump = ['Pedestals', 'PedestalWidths', 'EffectivePedestals', 'EffectivePedestalWidths']
process.source = cms.Source("EmptySource", firstRun=cms.untracked.uint32(403244), numberEventsInRun=cms.untracked.uint32(1))
process.maxEvents.input = 1
process.dump = cms.EDAnalyzer("HcalDumpConditions", dump=cms.untracked.vstring(dump), outFilePrefix=cms.untracked.string(args[0]))
process.p = cms.Path(process.dump)
