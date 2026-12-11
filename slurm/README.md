# Running the scaled (v4) experiments on NJIT Wulver

Everything here runs under your own Wulver login. Nothing is submitted
anywhere except the Slurm queue.

## Quick start: one command

```bash
ssh <ucid>@wulver.njit.edu
git clone -b claude/research-paper-publication-6wnwmd https://github.com/sairam782/Invisible-Watermarking.git ~/invisible-watermarking
cd ~/invisible-watermarking
MAIL_USER=<your email> nohup bash slurm/run_everything.sh > slurm/run_everything.log 2>&1 &
tail -f slurm/run_everything.log      # Ctrl-C stops watching; the script keeps running
```

`run_everything.sh` picks a Python module and your Slurm account
automatically. If you have more than one account it stops and asks you to
set `WULVER_ACCOUNT`. It installs the environment, runs the tests and
downloads Kodak and DIV2K, then queues both corpora with RivaGAN included.
With `MAIL_USER` set, Slurm emails you if any array fails and when each
corpus's final job ends; the final job also mails a results summary if the
node has `mail`.

## 0. One-time setup, step by step (login node)

```bash
ssh <ucid>@wulver.njit.edu
git clone <this repository> ~/invisible-watermarking
cd ~/invisible-watermarking
nano slurm/config.sh          # set WULVER_ACCOUNT and PY_MODULE (see comments in the file)
bash slurm/setup_env.sh       # venv + dependencies + the test suite (about 15 s of tests)
bash slurm/fetch_data.sh kodak div2k        # ~3.7 GB; add bossbase for the 10k-image set
```

To find the values that `config.sh` asks for:

```bash
sacctmgr show assoc user=$USER format=account,partition,qos%40
sinfo -s
module spider Python
```

On Wulver, compute time is billed to an allocation that a faculty PI
normally holds. If `sacctmgr` shows no account for you, you need to be added
to one; see https://hpc.njit.edu or email the HPC team.

Optional RivaGAN baseline (CPU only, no torch needed):

```bash
source ~/venvs/dpqim/bin/activate
pip install --no-deps invisible-watermark onnxruntime
```

## 1. Submit

```bash
bash slurm/submit_all.sh kodak 1              # 24 photos, ~96 crops: minutes
MAX_SOURCES=200 bash slurm/submit_all.sh div2k 4   # quick first pass on 200 DIV2K photos
bash slurm/submit_all.sh div2k 8              # full DIV2K, 900 photos, ~3,600 crops
LEARNED=1 ABLATION=1 bash slurm/submit_all.sh div2k 8   # + RivaGAN + positions (2,2),(4,3)
```

`submit_all.sh` queues three array jobs and one dependent job:

| job | array | what it does | output |
|---|---|---|---|
| `curves.sbatch` | 5 folds x N shards | robustness sweeps of DP-QIM, DCT-QIM, RDM | `results/v4/<ds>/curves_uv33_p64/fold*_shard*.json` |
| `detect.sbatch` | 30 = 3 payloads x 2 margins x 5 folds | detector training and scoring | `results/v4/<ds>/detect_parts/` |
| `learned.sbatch` | 5 folds (optional) | RivaGAN robustness and detectability | `results/v4/<ds>/learned_parts/` |
| `finalize.sbatch` | after the arrays succeed | merge, bootstrap, paper tables and figures | `results/v4/<ds>/*.md`, `paper_icict/generated/<ds>/` |

Each array task skips work that is already on disk, and the Python code
refuses to overwrite a finished part. A failed or preempted task can be
re-queued by running the same `submit_all.sh` command again.

Rough cost for full DIV2K (one core per task): curves about 9 CPU-hours,
detection about 2 to 4 CPU-hours, RivaGAN about 10 CPU-hours.

## 2. Check progress and results

```bash
squeue -u $USER
sacct -j <jobid> --format=JobID,State,Elapsed,MaxRSS
tail slurm/logs/*.out
cat results/v4/div2k/curves_uv33_p64.md results/v4/div2k/detect.md results/v4/div2k/learned_wm.md
```

## 3. Bring results back and update the paper

```bash
# on your laptop
rsync -av <ucid>@wulver.njit.edu:invisible-watermarking/results/v4/ results/v4/
rsync -av <ucid>@wulver.njit.edu:invisible-watermarking/paper_icict/generated/ paper_icict/generated/
```

Then set `\def\restag{div2k}` in `paper_icict/main.tex`, rebuild, and go
through `paper_icict/CLAIMS.md`.

## Not verified from here

These scripts were exercised end to end with a stand-in for `sbatch`/`srun`
and synthetic images, but not on Wulver itself. Check the partition, QoS and
module names with the commands above; the download URLs in `fetch_data.sh`
(Kodak at r0k.us, DIV2K at data.vision.ee.ethz.ch, BOSSbase at
dde.binghamton.edu) could not be reached from the authoring environment.
