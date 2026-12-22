[![Forma MRI — Explore MRI slice by slice. Convert DICOM to offline HTML and PDF.](docs/assets/social.jpg)](https://kosavan.github.io/forma-mri/)

# Forma MRI · Offline DICOM viewer and PDF generator

[**Open the knee demo**](https://kosavan.github.io/forma-mri/demo.html) · [**Sample PDF**](https://kosavan.github.io/forma-mri/Forma-MRI.pdf) · [**Website**](https://kosavan.github.io/forma-mri/) · [**По-русски**](README.ru.md)

Forma MRI is a **Codex skill and a Python command-line tool**. It turns one local MRI DICOM folder or ZIP into an interactive, self-contained HTML viewer and an illustrated PDF. Open either file offline. The HTML includes a copy of the exact PDF, all selected slices, controls and fonts. Choose English or Russian.

> [!WARNING]
> **Always discuss your MRI results with a doctor.** Forma's 3D models, markers and PDFs are for illustration only. **Do not use them as medical records**, to make a diagnosis or to choose treatment. The illustrations can contain errors and miss important findings.
>
> Forma is most useful alongside the radiologist's written MRI report. It can help you locate the areas the radiologist describes. A radiologist still needs to review the full original study, even if the automatic filter marks nothing.

## Try it in your browser

[![Interactive 3D knee model with labeled structures and a slice linked to a note](docs/assets/viewer.webp)](https://kosavan.github.io/forma-mri/demo.html)

The [knee example](https://kosavan.github.io/forma-mri/demo.html) includes 27 resized images across three planes, three navigation notes and 11 model layers. Rotate the model, hide the patella in **Layers**, then choose **Notes → The joint in profile → Open slice**. Use the arrow keys to follow the same structure through adjacent images.

| [Browse the MRI slices](https://kosavan.github.io/forma-mri/demo.html) | [Read the three-page sample PDF](https://kosavan.github.io/forma-mri/Forma-MRI.pdf) |
| --- | --- |
| [![Sagittal knee slice with a reference circle and brightness controls](docs/assets/slices.webp)](https://kosavan.github.io/forma-mri/demo.html) | [![PDF pages with the model, linked notes and nine representative images](docs/assets/report.webp)](https://kosavan.github.io/forma-mri/Forma-MRI.pdf) |

**What will my own study look like?** By default, you get a rotatable stack of slices with illustrative spacing, a full slice browser with zoom, brightness and contrast, and a PDF with selected frames. The demo adds manually prepared bone surfaces and schematic soft tissues. To make anatomical layers for a different study, supply [reviewed contours or prepared meshes](skills/forma-mri/references/study.md). Forma does not automatically segment anatomy or detect injuries.

## Practical guides

- [How to open an MRI DICOM ZIP](https://kosavan.github.io/forma-mri/open-dicom-zip/)
- [How to convert MRI DICOM to PDF](https://kosavan.github.io/forma-mri/dicom-to-pdf/)
- [How to use the Forma MRI skill in Codex](https://kosavan.github.io/forma-mri/codex-mri-skill/)

[Download the synthetic DICOM ZIP](https://kosavan.github.io/forma-mri/assets/forma-sample.zip). It contains two series of nine geometric test images without patient data. To check a marker, open series 1, slice 5 and compare the center circle with the [annotation example](https://kosavan.github.io/forma-mri/dicom-to-pdf/#step-2).

## Review knee MRI without a report

For a recognized single-knee exam without supplied notes, Forma also creates `review.html` and `review.json`. Open the review page to compare marked areas on adjacent slices and matched T1 images when available. The filter uses the images and acquisition metadata. Its markers stay separate from the PDF and any clinician's notes.

Use `--review-knee on` for a confirmed single knee if the scanner omitted the region, or `--review-knee off` to skip this step. The experimental filter can highlight normal anatomy and miss injuries. An empty list cannot rule out injury. Keep all four files private. See [supported sequences and limits](skills/forma-mri/references/knee.md).

## Install the Codex skill

Paste this into Codex.

```text
$skill-installer Install Forma MRI from https://github.com/kosavan/forma-mri/tree/main/skills/forma-mri
```

Restart Codex so it can discover the skill, then point it to a local study.

```text
$forma-mri Convert study.zip into an offline HTML viewer and an illustrated PDF
in ./private-study. Keep all images and identifiers local. Use English.
```

The [skill](skills/forma-mri/SKILL.md) contains the entire converter. You can also copy the `skills/forma-mri` folder into your personal Codex skills directory.

## Run with Python alone

Use Python 3.10+ in a fresh virtual environment. From a private working directory containing `study.zip`, run the following commands. No Node.js, web server, model API or GPU is required for conversion.

```bash
git clone https://github.com/kosavan/forma-mri.git
python -m pip install -r forma-mri/skills/forma-mri/requirements.txt
python forma-mri/skills/forma-mri/scripts/forma.py study.zip --list
python forma-mri/skills/forma-mri/scripts/forma.py study.zip --out ./private-study
python forma-mri/skills/forma-mri/scripts/verify.py ./private-study
```

Open `private-study/index.html` in a recent browser or `private-study/Forma-MRI.pdf` in a PDF reader. The 3D view requires WebGL 2. Slices and the summary remain available without it. Use a new folder for each run.

| Option | Example | Purpose |
| --- | --- | --- |
| Language | `--lang ru` | Russian interface and PDF |
| Title | `--title "Knee MRI"` | Short label without personal identifiers |
| Series | `--series 1 3` | Include only the indicated Forma IDs from `--list` |
| Notes | `--notes notes.json` | Link supplied text and optional circles to frames |
| Anatomy | `--contours contours.json` | Reconstruct surfaces from reviewed polygons in one regular stack. Requires SciPy and scikit-image |
| Meshes | `--surfaces surfaces.json` | Use separately prepared surfaces instead of polygons |

See the [input formats and worked examples](skills/forma-mri/references/study.md). Frame numbers follow the viewer's ordering and can differ from scanner numbers.

## Compatibility and privacy

- Use classic single-frame grayscale **MR Image Storage** DICOM Part 10 files with 8- or 16-bit pixels. Uncompressed transfers work out of the box. If decoding fails, export uncompressed DICOM. Enhanced multi-frame MR, CT, secondary captures and scans from multiple studies are unsupported.
- Forma orders slices by geometry where available and otherwise uses instance order. Sequence labels use a limited vocabulary. The 3D stack separates representative slices for readability. The PDF samples frames and the HTML contains all selected frames. Display intensities and colors are illustrative.
- The input limit is 2 GiB uncompressed with 64 MiB per file and 160 million selected pixels. For large studies use a smaller directory or select fewer series. Keep originals for clinical use.
- **Treat both outputs as private medical data.** The renderer omits patient fields, dates, filenames, original UIDs and raw DICOM headers. It rejects images flagged for burned-in annotations. This is not an anonymizer. Text in pixels, recognizable anatomy, custom labels and notes can still identify people.
- Conversion runs locally. An AI client may transmit prompts and tool output to its provider. For sensitive data use the Python command directly. Keep source studies and outputs outside Git and public web folders. Never attach clinical files to issues.

## Development

The UI uses Three.js, Lucide, Onest and Unbounded. The prebuilt viewer is included. To rebuild after changing JavaScript, run `npm ci` and `npm run build` from the repository root. After installing the Python requirements, run `python -m unittest discover -s tests -v` for synthetic import, ordering and privacy checks. [Third-party notices](skills/forma-mri/assets/third-party.txt), [Onest](skills/forma-mri/assets/fonts/Onest-OFL.txt) and [Unbounded](skills/forma-mri/assets/fonts/Unbounded-OFL.txt) licenses are bundled.

The public sample is a limited educational illustration. Its images and anatomy are not a template for another patient. Please use synthetic examples when reporting issues.
