# WheelSlate

**Find the smallest set of published PyPI releases that supplies a wheel to every target in a build matrix.**

[![GenVM checks](https://github.com/ehsanisildur-ux/wheel-slate/actions/workflows/checks.yml/badge.svg)](https://github.com/ehsanisildur-ux/wheel-slate/actions/workflows/checks.yml)
[Contract](contracts/wheel_slate.py) · [Direct tests](tests/direct) · [Submission](SUBMISSION.md)

[StudioNet contract](https://explorer-studio.genlayer.com/address/0x9027Bc911259B6671426ac0D76e79a7ddA4e8372) · [Proof journal](proofs/studionet.json) · [Hosted verification](https://github.com/ehsanisildur-ux/wheel-slate/actions/runs/46949248230)

A release can drop an older Python version before a replacement has wheels on every platform. WheelSlate lets a build coordinator ask which candidate releases can support its matrix and pin the resulting artifact filenames, URLs, and SHA-256 digests. Consumers can read the same allocation from GenLayer.

```mermaid
flowchart LR
    C[Project and candidate versions] --> L[Leader fetches PyPI files]
    C --> V[Validators independently fetch PyPI files]
    L --> P[Build coverage rows and solve minimum cover]
    V --> Q[Rebuild coverage rows and solve minimum cover]
    P --> A{Exact agreement}
    Q --> A
    A --> S[Store content-addressed slate]
    S --> R[Resolve pinned wheel per target]
```

## Coverage policy

| Target | Python | Platform |
| --- | --- | --- |
| `cp38-linux-x64` | CPython 3.8.20 | glibc 2.28, x86-64 |
| `cp39-windows-x64` | CPython 3.9.20 | Windows x86-64 |
| `cp311-macos-arm64` | CPython 3.11.11 | macOS 14.0, arm64 |
| `cp312-linux-arm64` | CPython 3.12.8 | glibc 2.28, aarch64 |
| `cp313-windows-x64` | CPython 3.13.4 | Windows x86-64 |
| `cp314-linux-x64` | CPython 3.14.0 | glibc 2.28, x86-64 |

Each of up to six stable `X.Y.Z` releases contributes a six-bit mask. Bit zero is the first target in the table. A bit is set when an unyanked wheel supplies compatible Python, ABI, platform, and `Requires-Python` metadata. The policy covers conventional CPython, `abi3`, common manylinux and macOS tags, and platform-independent `py3-none-any` wheels. Source archives, musllinux, free-threaded ABIs, and unsupported specifier syntax yield no coverage. Among matching files for the same version and target, the contract chooses the lexicographically first filename. [PyPI JSON API](https://docs.pypi.org/api/json/) · [PyPA wheel compatibility tags](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/)

The solver maintains the smallest release set for each of the 64 possible coverage masks. It prefers the newest differing release when minimum-size sets tie and assigns each target the newest compatible member of the selected set. When full coverage is impossible, the slate shows the exact uncovered targets and the minimum number of versions that covers the reachable targets. Artifact resolution stays closed for the entire incomplete slate.

## Consensus and state

Each validator reads PyPI's version-specific JSON endpoint for every candidate in the nondeterministic block. It checks release identity and wheel provenance, independently computes coverage and the optimum, and compares the canonical slate byte for byte with the leader. The comparison binds the wheel hashes and URLs even if both nodes calculate the same coverage mask. Network errors and malformed records cannot store a slate. PyPI remains the source of truth for published metadata. [GenLayer equivalence](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)

| Method | Result |
| --- | --- |
| `build_slate(project, versions)` | Publish a slate and return its ID, evidence digest, coverage, decisions, and assignments. |
| `get_slate(id)` | Read a stored slate, including its gaps. |
| `resolve_wheel(id, target)` | Return a pinned artifact for a complete slate, or `None`. |

An ID is SHA-256 of the canonical result encoded as compact, key-sorted JSON. Independent observations of identical normalized evidence use the same ID. If PyPI later yanks or removes a wheel, a fresh call reflects that change. A stored result records metadata observed during its own transaction. Download verification, dependency resolution, wheel installation, and publisher identity are outside this contract's coverage policy.

## StudioNet proof

The finalized `orjson` run produced masks `15`, `31`, and `62` for releases `3.9.15`, `3.10.15`, and `3.11.4`. The union covers all six targets, and every individual release misses at least one. The contract selected `3.10.15` and `3.11.4`. With only `3.11.4`, it reported the CPython 3.8 gap and blocked every artifact lookup.

| Transaction | Outcome | Agree votes |
| --- | --- | ---: |
| [Deployment](https://explorer-studio.genlayer.com/tx/0x27b8360f570af35a481be607f3f5abe8236a8f226af78c5b68c49c5dcdaea42c) | Finalized | 3/5 |
| [Full matrix](https://explorer-studio.genlayer.com/tx/0xa2299f9412e941d254a1108646a6c1fc88dbb27a05a83447df71a9a3f441f8a4) | Six wheels resolved | 3/5 |
| [Incomplete matrix](https://explorer-studio.genlayer.com/tx/0x733060fd2ff8a5f724be5d37c6f2978f5f2a97a25525b2564fbd1dbee5981011) | CPython 3.8 gap recorded | 3/5 |

Replay checks the deployed code, finalized receipts, and live contract views. An independent verifier refetches PyPI and uses PyPA's `packaging` library and exhaustive subset enumeration to check the recorded decisions. If the catalog changes, the comparison detects the difference.

```sh
python -m pip install -r requirements-proof.txt
npm ci
npm run verify
```

## Checks

```sh
python -m pip install -r requirements-dev.txt
genvm-lint download --version v0.2.16
genvm-lint check contracts/wheel_slate.py
python -m pytest tests/direct -q
```
