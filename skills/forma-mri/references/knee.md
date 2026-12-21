# Local knee review without a supplied report

Use `python scripts/forma.py INPUT --lang ru --out NEW_FOLDER`. The default `--review-knee auto` uses positive knee metadata and skips analysis with `--notes`. Use `--review-knee on` on a known single knee missing that tag, or for a separate, image-only pass alongside supplied notes. Use `--review-knee off` to skip this step. Reports and previous outputs are never inputs to the filter. To compare with a later report, keep the first output unchanged and use a new directory. Distinguish the doctor's findings from previously selected locations. Do not silently relabel a missed feature as detected.

## Check coverage

- See `review.json` for the status, series available to the filter and per-point evidence. `review.html` shows native frames, adjacent views and mapped T1 images when available. Numbers are **Forma** series and frame indices, starting at one. Slice order follows DICOM geometry and can run opposite to InstanceNumber. Pixel coordinates start at the upper left. Never transfer coordinates, frame numbers, thresholds inferred from a report, or measurements between studies.
- The filter assumes a centred single knee, regular, near-orthogonal, classic MONOCHROME2 grayscale MR stacks, recognized fat-suppressed PD/T2 or STIR, optionally plain T1. It skips unrecognized sequences and unreliable geometry. Different or absent frame-of-reference IDs prevent pairing. Motion can still misalign anatomy. No anterior-medial search is attempted without confirmed laterality. Reject bilateral, mixed or conflicting sides. Never deduce side from screen left/right.
- Verify with `python scripts/verify.py NEW_FOLDER`. Report when no FS series worked, side is missing, no T1 comparison was selected, or automatic review was unavailable. Never call skipped or unselected anatomy normal. The entire original study still needs a radiologist.
- No diagnostic performance has been established. This local heuristic ranks signal patterns using approximate joint geometry, neighbouring-slice support and spatial agreement across planes. It can miss true abnormalities or mark vessels, growth plates, cartilage, normal curvature, fluid or artifacts. A short list does not cover every slice. Pixel patch area, circle radius, contour offset, signal and ordering are not lesion measurements, probabilities or severity grades.

## Questions to raise for qualified review

Use the relevant questions when explaining the evidence. Treat them as questions even when more than one pattern overlaps.

- With paired FS-bright and T1-dark signal near a joint, ask for a subchondral surface check in both planes. A nearby bend or dark band makes this especially important. After trauma explicitly ask whether an impaction fracture, cortical depression, internal fracture lines or osteochondral injury must be excluded. Do not stop at “bruise”, diagnose a fracture, assume a natural notch is a defect or estimate depth from these cues.
- In the anterior medial axial window, ask to follow the medial patellar retinaculum separately from the medial collateral ligament and the patellar tendon. The filter cannot evaluate fiber continuity or grade a tear. Do not infer prior dislocation.
- For posterior fluid-like signal, ask to trace the interval between semimembranosus tendon and medial gastrocnemius, check the neck of a possible Baker cyst, and distinguish bursae and vessels. The filter cannot establish communication or cyst size.
- In the suprapatellar area consider ordinary fluid, distension and artifacts. Bright pixels alone establish neither synovitis nor bursitis. Superficial signal alone cannot identify a ligament tear.
- For a supplied clinical report, retain the clinician's exact side, structure, uncertainty and measurements with attribution. Never infer weight-bearing permission from this tool. When serious injury is suspected, prioritize timely clinical assessment over waiting for an export.

Background reading for the reviewing clinician includes [knee MRI anatomy](https://pmc.ncbi.nlm.nih.gov/articles/PMC7571514/), [femoral impaction](https://pmc.ncbi.nlm.nih.gov/articles/PMC10551676/) and [cystic lesions](https://pmc.ncbi.nlm.nih.gov/articles/PMC3675245/). These references do not validate the filter.
