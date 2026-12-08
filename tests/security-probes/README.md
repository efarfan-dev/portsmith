# Security probes

Scripts that try to make Portsmith do something it must not. Run them after changing the upload checks, the local compiler inspection (`llvm_clang/`), or the server's request checks. They use a harmless bait file, never a real private file.

```sh
printf 'PORTSMITH_BAIT_SECRET_LINE_ONE = 12345;\nsecond bait line\n' > /tmp/bait-secret.txt
printf '#define BAIT_NUMBER 424242\n' > /tmp/clean.h
PYTHONPATH=src python3 tests/security-probes/attack_clang.py /tmp/bait-secret.txt     # every target should say "0 problems"
PYTHONPATH=src python3 tests/security-probes/attack_clang_macros.py /tmp/bait-secret.txt
PYTHONPATH=src python3 tests/security-probes/attack_bom.py /tmp/bait-secret.txt
```

`probe_read.py` and `attack_upload.py` take the address of a running copy (`http://127.0.0.1:8766`). `attack_upload.py` leaves a few test drafts behind, so point it at a throwaway workspace. None of these scripts starts a run or contacts a model.
