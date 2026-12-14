# Public CT selection | Pilot 0.1

**0 of 3 selected.** Collection documentation reviewed on 13 December 2026. No individual records, scans or manifests retrieved. Adult eligibility, full coverage, transfer size, identifiers, rights for each chosen series and checksums remain unverified.

## Recommended sources

| Slots | Collection and evidence | Screening rule |
|---|---|---|
| A and B | [TCIA Pancreas-CT v2](https://www.cancerimagingarchive.net/collection/pancreas-ct/) · [IDC pancreas_ct](https://portal.imaging.datacommons.cancer.gov/collections/pancreas_ct/) · [dataset DOI](https://doi.org/10.7937/K9/TCIA.2016.tNB1kqBU) · CC BY 3.0 | Two different adult subjects with complete abdominal coverage. Prefer different slice spacing. Use the current 80-subject release, which removed two duplicate crops. These DICOMs were converted from volume files. They cannot alone establish support for scanner exports. |
| C, reserved | [TCIA FDG-PET-CT-Lesions v2](https://www.cancerimagingarchive.net/collection/fdg-pet-ct-lesions/) · [IDC fdg_pet_ct_lesions](https://portal.imaging.datacommons.cancer.gov/collections/fdg_pet_ct_lesions/) · [dataset DOI](https://doi.org/10.7937/gkr0-xv29) · CC BY 4.0 for **defaced images only** | One adult's defaced diagnostic CT series spanning the entire chest, abdomen and pelvis. Typical coverage extends from skull base to mid-thigh. Verify that defacing has spared the chest. Exclude the controlled originals, PET and segmentation objects. The collection includes repeat visits. |

The [study description](https://pubmed.ncbi.nlm.nih.gov/36195599/) documents age metadata. Confirm adulthood from available evidence before admitting C. Skip unknown ages. If abdominal coverage is inadequate in the first source, consider additional distinct subjects from the defaced source **before** freezing the list. No anatomy or accuracy claim follows from either collection's annotations.

## Targeted acquisition for the next session

1. Use the [IDC series selection tools](https://github.com/ImagingDataCommons/idc-index) to inspect metadata only. Filter by collection and CT modality. Exclude scouts, duplicate reconstructions, mixed series and previously used subjects. Record collection release, license, subject alias, study and series UID, instance count and estimated `series_size_MB` locally. Predeclare the candidate order by series UID within each slot.
2. Suggested initial limit for review is **2 GiB total network transfer** including failed attempts. Confirm the project budget first. Track actual bytes. Stop if size is unknown or the remaining allowance would be exceeded. Request one verified SeriesInstanceUID at a time via `idc download <SeriesInstanceUID> --download-dir <private-case-dir>` with a pinned, checked IDC client. Never use the collection-level download buttons. Keep scans outside Git and agent prompts. See the [IDC download guide](https://learn.canceridc.dev/data/downloading-data).
3. Check unique instances, ordered positions, orientation, spacing, gaps and expected count. Inspect three-plane views locally for full coverage of **both kidneys and spleen** on every case and complete chest through pelvis on C. Record exclusion reasons. Save source checksums plus a local SHA-256 manifest. Freeze A, B and C before development. Keep C separate after intake, with no processing or tuning until the workflow is locked. Retain failures after freeze.
4. Follow [TCIA use restrictions](https://www.cancerimagingarchive.net/data-usage-policies-and-restrictions/). Retain the complete collection citations with DOI, license, repository credit and modification notes in the case record and any resulting presentation. No identification, contact, identifiable reconstructions or redistribution from this pilot.
