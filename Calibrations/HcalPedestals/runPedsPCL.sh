#!/bin/bash
# HCAL pedestals with the ALCARECO / ALCAPROMPT / ALCAHARVEST workflow: counterpart of runPeds.sh.
# Needs a CMSSW environment with https://github.com/sakura-ngt/cmssw/tree/hcalPedestalsInPCL_workflow
set -e -o pipefail

# same input, conditions and number of events as runPeds.sh
RUN=403244
DIR=/store/group/tsg-phase2/user/tomei/TestEnablesEcalHcal/run${RUN}
FILES=$(for f in 007548c4-f2bb-4afe-a13f-7f6736cb8f19 3e318b5f-44cb-4330-b8a1-8397fecbd359 453f33a9-757f-47a6-95c7-02452711cd29 \
                 5cff7890-1174-4bd4-91ba-f95bac106076 8a4089df-4c9d-45a9-be82-c72fb38b3053 bb023468-ae78-4fed-9963-c56b1a083d5f \
                 d27af202-36f9-42e4-aad2-244e4afc4848 d9ffdd68-7762-43c7-a931-50cae6a617b6 e39ee31d-ed04-4c25-b454-9463e2efd069 \
                 e5d55849-90f9-478e-88fd-7b36b2d4048f; do echo -n "${DIR}/${f}.root,"; done | sed 's/,$//')
GT=${GT:-160X_dataRun3_HLT_v1}
ERA=${ERA:-Run3_2026}
NEVENTS=${NEVENTS:-6000}
NTHREADS=${NTHREADS:-16}

COMMON="--conditions ${GT} --era ${ERA} --scenario pp --data"

# the input files were already processed by a process called RECO, the name used in production: take another one
PROC=ALCASKIM

# select the RAW data of the pedestal events
cmsDriver.py step1 -s ALCAPRODUCER:HcalCalPedestalRaw --process ${PROC} ${COMMON} \
             --datatier ALCARECO --eventcontent ALCARECO \
             --nThreads ${NTHREADS} -n ${NEVENTS} --filein ${FILES} --fileout file:step1.root \
             --python_filename step1_alcareco_cfg.py --no_exec
cmsRun -j step1.xml step1_alcareco_cfg.py

# fill the per-channel pedestal profiles
cmsDriver.py step2 -s ALCA:PromptCalibProdHcalPedestals --triggerResultsProcess ${PROC} ${COMMON} \
             --datatier ALCARECO --eventcontent ALCARECO \
             --nThreads ${NTHREADS} -n -1 --filein file:step1.root --fileout file:step2.root \
             --customise_commands "process.ALCARECOHcalPedestalsFilter.TriggerResultsTag = cms.InputTag('TriggerResults', '', '${PROC}')" \
             --python_filename step2_alcaprompt_cfg.py --no_exec
cmsRun -j step2.xml step2_alcaprompt_cfg.py

# compute the pedestals and write promptCalibConditions.db
rm -f promptCalibConditions.db  # the HLT global tag has no DropBoxMetadataRcd: take it from the express one
cmsDriver.py step3 -s ALCAHARVEST:HcalPedestals ${COMMON} \
             --filein file:PromptCalibProdHcalPedestals.root \
             --custom_conditions "${METADATA:-DropBoxMetadata_v8.6_express},DropBoxMetadataRcd,frontier://FrontierProd/CMS_CONDITIONS" \
             --python_filename step3_harvest_cfg.py --no_exec
cmsRun -j step3.xml step3_harvest_cfg.py

conddb --db promptCalibConditions.db listTags
