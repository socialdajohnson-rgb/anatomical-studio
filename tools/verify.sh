#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
sha256sum -c --quiet evidence/baseline.sha256
sha256sum -c --quiet evidence/first-run.sha256
for d in references/upstream references/upstream/pydicom; do (cd "$d" && sha256sum -c --quiet SHA256SUMS); done
python3 checks/control_test.py
python3 checks/dashboard_events.py
python3 checks/dashboard_publish.py
python3 checks/return_test.py
python3 checks/opus_recovery_test.py
python3 checks/review_queue_test.py
python3 tools/series_gate_test.py
python3 tools/transfer_guard_test.py
python3 checks/intake.py
python3 checks/meter_compat.py
python3 checks/selection_preflight.py
(cd tools && python3 -m unittest voxel_frame mask_overlap restart_evidence geometry_compare freeze_state)
python3 -I checks/geometry_release.py
python3 -I checks/reviewed_suites.py
(cd tools && python3 -m unittest install_plan)
python3 -I checks/setup_accounting.py
sha256sum -c --quiet evidence/AS-237.sha256
python3 -I checks/seg_release.py
sha256sum -c --quiet evidence/AS-274.sha256
python3 -I checks/cpu_plan_test.py
sha256sum -c --quiet evidence/AS-276.sha256
python3 -I checks/cpu_closure.py
python3 -I checks/wheel_audit_test.py
(cd tools && python3 -m unittest synthetic_case slice_order rescale_bounds plane_samples)
python3 -I checks/slice_handoff.py
(cd tools && python3 -m unittest review_eligibility coverage_flags case_stage review_binding)
python3 -I checks/review_handoff_test.py
python3 checks/storage_test.py
python3 tools/candidates_test.py
sha256sum -c --quiet evidence/AS-125.sha256
sha256sum -c --quiet evidence/AS-126.sha256
.venv/meta/bin/python -I checks/public_readers.py
sha256sum -c --quiet evidence/AS-127.sha256
.venv/meta/bin/python -I checks/pilot_preflight_test.py
.venv/meta/bin/python -I checks/first_series_test.py
sha256sum -c --quiet evidence/AS-231.sha256
.venv/meta/bin/python -I checks/local_planes_test.py
node checks/plane_coordinates.js
.venv/meta/bin/python -I checks/synthetic_study_test.py
python3 checks/palette.py runs/AS-003/*/response.txt | cmp - evidence/palette.json
python3 checks/run.py runs/AS-002/integrated | cmp - evidence/AS-002-integrated.json
cmp evidence/AS-002-review.json evidence/AS-002-integrated.json
echo 'PASS | Kickoff files, guarded dispatch and dashboard tests, palette, reopened synthetic Blender scene and three negative controls. No model requests.'
