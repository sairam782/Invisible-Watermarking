# Claims to re-check after the Wulver runs

Every number in `main.tex` is a macro from `generated/<tag>/numbers.tex`, so
numbers update automatically when `\restag` changes. The sentences below,
though, make qualitative statements (direction, "tied", "lower") that were
written against the 43-crop development results (`generated/builtin`). After
switching `\restag` to the large corpus, re-read each one against
`results/v4/<tag>/curves_uv33_p64.md` and `results/v4/<tag>/detect.md`, and
edit any that no longer hold. Do not submit until every box is ticked.

Development values shown as "dev:".

## Abstract and conclusion
- [ ] "Most of DP-QIM's advantage over QIM is therefore shared by a gain-invariant
      lattice code." Requires RDM within or above DP-QIM under blur/downscale at
      pooled PSNR (dev: -3.7 [-8.9, +1.1], -4.7 [-10.7, +1.2]).
- [ ] "a more uniform per-image distortion": `\dpPSNRmin` > `\rdmPSNRminAtMean`
      (dev: 46.6 vs 37.8 dB).
- [ ] "a co-occurrence AUC that is lower in point estimate": `\aucDPcoocA` <
      `\aucRDMcoocA` and `\aucDPcoocB` < `\aucRDMcoocB` (dev: 0.65 < 0.72, 0.86 < 0.92).
- [ ] Conclusion: "DP-QIM's robustness advantage largely disappears and its
      marginal footprint is comparable" (histogram-LR AUCs of DP and RDM close).

## Detectability (Sec. V-A)
- [ ] QIM detected "almost perfectly" by the histogram detector (dev: 0.95).
- [ ] DP-QIM and RDM "not distinguishable by the marginal" at 64 bits: CIs overlap.
- [ ] At 256 bits, histogram LR scores RDM lower than DP-QIM AND co-occurrence
      scores RDM higher (dev: 0.65 vs 0.84; 0.92 vs 0.86). Both directions must hold.
- [ ] "peak statistic is near chance for both smeared schemes" (dev: 0.47, 0.56).

## Robustness (Sec. V-B)
- [ ] vs QIM: gains under blur, downscale, half contrast; losses under JPEG and noise.
- [ ] vs RDM (mean PSNR): RDM better under blur, downscale, both JPEG; contrast x0.5 tied.
- [ ] vs RDM (pooled PSNR): blur/downscale/noise intervals include zero; JPEG 70 RDM better.
- [ ] "DP-QIM's one consistent advantage is in the no-attack case" (dev: +1.9 [+0.1, +4.4]).
      If the interval includes zero, delete the sentence.

## Removal and learned baseline
- [ ] Jitter: "did not translate into better survival" (DP <= QIM under jitter).
- [ ] RivaGAN: "far more robust to JPEG 70 and blur" and histogram/co-occurrence AUC
      near chance (dev: 0.60, 0.57). If its AUCs are high, rewrite that paragraph.

## Fixed text that mentions the corpus
- [ ] Sec. IV "Data": lists Kodak, DIV2K, BOSSbase. Delete any corpus not run.
- [ ] The red DRAFT box disappears automatically once `\restag` is not `builtin`.
