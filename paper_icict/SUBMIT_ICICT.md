# ICICT 2027 submission plan (deadline: Dec 30, 2026)

Submitting is done by hand by the author. Nothing in this repository submits
anything.

## Timeline

| Date | Step | Fallback if late |
|---|---|---|
| Dec 21-22 | Run `bash slurm/status.sh` on Wulver and send the output. Restart if needed (below). | Run Kodak locally: `bash tools/run_local.sh` |
| Dec 22 | Kodak results come back (about 1 h of Slurm time; or 30-60 min on a laptop) | |
| Dec 22-25 | DIV2K runs (3-4 h of Slurm time once jobs start) | Submit with Kodak only |
| **Dec 26** | **Freeze: pick `div2k` if it finished, else `kodak`.** Push results. | |
| Dec 27 | Rebuild the PDF, work through `CLAIMS.md`, fix any sentence that changed direction | |
| Dec 28 | Anonymous code mirror, final PDF checks, EasyChair account | |
| Dec 29 | Submit (one day of buffer; confirm the deadline's time zone) | |

## 1. Check Wulver and restart if needed

```bash
ssh <ucid>@wulver.njit.edu
cd ~/invisible-watermarking && git pull && bash slurm/status.sh
```

Restart (safe to repeat: finished setup, downloads and result parts are
reused, and a corpus whose jobs are still queued is not submitted twice):

```bash
cd ~/invisible-watermarking
MAIL_USER=<email> nohup bash slurm/run_everything.sh > slurm/run_everything.log 2>&1 &
# Kodak only, when time is short:
MAIL_USER=<email> ONLY=kodak nohup bash slurm/run_everything.sh > slurm/run_everything.log 2>&1 &
```

Bring the results back to GitHub (from Wulver):

```bash
cd ~/invisible-watermarking
git add results/v4/kodak paper_icict/generated/kodak     # and/or div2k
git commit -m "Wulver results" && git push
```

## 2. Kodak-only version

Kodak (24 photographs, about 96 crops) is the fallback corpus. The
manuscript text adapts automatically: the Data paragraph, crop and source
counts, tables and figures all come from `generated/kodak/`. With only 24
sources the bootstrap intervals will be wide, so expect some "significant"
differences from the 43-crop run to become ties. `CLAIMS.md` lists every
sentence to re-check. Mention in the Limitations paragraph that DIV2K is
left to future work if it did not finish.

## 3. Build the final PDF

```bash
cd paper_icict
sed -i 's/\\def\\restag{builtin}/\\def\\restag{kodak}/' main.tex    # or div2k
pdflatex main && bibtex main && pdflatex main && pdflatex main
pdfinfo main.pdf | grep -E "Pages|Author"     # Pages <= 6, Author empty
```

`\def\restag{placeholder}` builds the same layout with yellow `??` marks
(see `ICICT2027_final_placeholders.pdf`).

## 4. Before uploading

- [ ] Confirm on the ICICT 2027 call for papers: template (this draft uses
      IEEE conference), 6-page limit including references, deadline time zone,
      double-blind rules, preprint policy. Also check that the conference is
      the IEEE-sponsored ICICT you intend (several conferences share the name).
- [ ] Every box in `CLAIMS.md` ticked.
- [ ] Anonymous code link: `bash tools/make_anonymous_copy.sh ~/anon-dpqim`,
      push that folder to a new GitHub repository, mirror it at
      anonymous.4open.science (add your name, user name and university as
      terms to hide), and put the link in `\codeurl` in `main.tex`.
- [ ] PDF has no name, email, university, GitHub user name or funding/HPC
      acknowledgment; `pdfinfo` shows no author.
- [ ] Do not cite or link the TechRxiv preprint.
- [ ] Fonts embedded: `pdffonts main.pdf` shows "yes" in the emb column.

## 5. EasyChair

1. Create or log in to an EasyChair account; open the ICICT 2027 submission page.
2. Enter the authors (EasyChair hides them from reviewers), title, abstract
   (plain text: copy from the PDF, replacing macros with numbers), keywords.
3. Upload `main.pdf`. Check the preview shows the anonymized version.
4. Save the confirmation email.

After acceptance: restore the name and affiliation, add the HPC/funding
acknowledgment, release the real repository, and follow the camera-ready
instructions (IEEE PDF eXpress if required).
