# Evidence

The runs and checks that `docs/findings.md` cites. The API key is redacted
from all files.

| Folder | What | Files |
|---|---|---|
| `clean/` | One run of all 8 scenarios on the final harness | `summary.md`, one JSON and one server log for each scenario |
| `ab-released/` | `load_during_traffic` ×3 on the released image | `summary.md`, one JSON and one server log for each run |
| `ab-patched/` | `load_during_traffic` ×3 with option A mounted read-only | `summary.md`, one JSON and one server log for each run |
| `released-earlier/` | 3 more `load_during_traffic` runs on the released image | one JSON for each run, and a server log for 2 of them |
| `allocator/` | `churn_allocator`, first run (defaults and `MALLOC_ARENA_MAX=2`) | `summary.md`, JSON, server log |
| `model_churn-earlier/` | Two earlier `model_churn` runs | one JSON for each run |
| `exploration/` | A 12-minute churn run with each allocator setting | the RSS samples and the script that made them (an early version of the harness API) |
| `upstream-checks/` | SHA-256 of `model_manager.py` in the image and at `e81e9ea`; the image environment; the output of the repro script; the upstream unit test runs with and without the patch | text files |
