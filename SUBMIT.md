# Submitting the preprint

Only the author can submit: the submitting author creates the account and
personally accepts the license and the authorship/originality declarations.
Everything to upload is in [`submission/`](submission/).

| File | Use |
|---|---|
| `submission/Gaduputi_DP-QIM_preprint.pdf` | The paper (5 pages). Main file for TechRxiv. |
| `submission/arxiv_source.zip` | LaTeX source; compiles on its own. Upload this to arXiv. |
| `submission/ABSTRACT_PLAINTEXT.txt` | Title, abstract and comments line to paste. |

Website menus change; if a field is named differently, use the closest match.

## Form values

- **Title:** Distribution-Preserving QIM: Histogram Detectability and
  Robustness Trade-offs in Invisible Watermarking
- **Author:** Abhishek Sairam Gaduputi (sole and corresponding author)
- **Affiliation:** Department of Data Science, New Jersey Institute of
  Technology, Newark, NJ, USA
- **Email:** ag2936@njit.edu
- **Abstract:** the paragraph in `submission/ABSTRACT_PLAINTEXT.txt` (plain text)
- **Keywords:** invisible watermarking; quantization index modulation; DCT;
  steganalysis; valumetric scaling; content provenance
- **Comments (arXiv):** 5 pages, 2 figures, 3 tables. Code:
  https://github.com/sairam782/Invisible-Watermarking
- **Funding:** none. **Conflicts of interest:** none.
- **AI use:** yes. Claude (Anthropic) was used for code development,
  experiment automation and manuscript drafting; the author reviewed all
  code, results and text and takes full responsibility. (This matches the
  paper's Acknowledgment.)
- **Data:** public images distributed with scikit-image and Matplotlib.

## Option 1: TechRxiv (no endorsement needed)

1. Go to https://www.techrxiv.org and sign up or log in with your NJIT email.
   Link an ORCID iD if asked (free at https://orcid.org).
2. Start a new preprint submission and upload the PDF as the main file.
3. Fill in the form values above. Category: signal/image processing and/or
   security, whichever options are closest.
4. License: CC BY 4.0 is the common choice and leaves you free to submit to a
   conference later.
5. Optionally attach `arxiv_source.zip` as supplementary material.
6. Submit. TechRxiv screens papers before posting, usually within a few
   business days. You then receive a DOI.

## Option 2: arXiv (endorsement may be required)

1. Register at https://arxiv.org/user/register with your NJIT email.
2. Start at https://arxiv.org/submit. If arXiv asks for an endorsement, send the
   code it shows with `ENDORSEMENT_EMAIL.txt` to an existing cs.CR or cs.CV
   author (endorsing does not make them a co-author).
3. Primary category cs.CR; cross-list cs.CV and eess.IV.
4. Upload `arxiv_source.zip` and let arXiv compile it; check the preview
   matches the PDF.
5. Fill in the form values above and submit. Papers appear at the next
   announcement after moderation.

Posting on both servers is generally allowed; check each server's current
policy.

## After posting

Add the DOI or arXiv ID to the "Preprint link" line in `README.md` and to
`CITATION.cff`. A preprint is not peer reviewed; for a venue (for example
IEEE WIFS or ACM IH&MMSec), reviewers are likely to ask for an independent
benchmark (Kodak or DIV2K), a gain-invariant QIM baseline such as rational
dither modulation, and a stronger steganalysis detector.

## Rebuild after changing the manuscript

```bash
cd paper
pdflatex main && bibtex main && pdflatex main && pdflatex main
pdflatex handout
cd ..
python -m experiments.build_arxiv_package --out /path/to/new/arxiv_package_v3
cp paper/main.pdf submission/Gaduputi_DP-QIM_preprint.pdf
cp /path/to/new/arxiv_package_v3.zip submission/arxiv_source.zip
cp paper/ABSTRACT_PLAINTEXT.txt submission/ABSTRACT_PLAINTEXT.txt
```
