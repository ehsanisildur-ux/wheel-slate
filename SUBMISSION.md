# WheelSlate

**Category** · Intelligent Contracts

WheelSlate computes the minimum number of published PyPI release versions needed to supply a build matrix. For each target it pins a compatible wheel filename, download URL, and SHA-256 digest. If a candidate set cannot cover the full matrix, the slate identifies the gaps and its artifact resolver stays closed.

The leader and validators independently fetch version-specific metadata from PyPI. They validate release and wheel identity, exclude yanked artifacts, and parse compatibility tags and Python requirements. Every validator recomputes the exact set cover and all consequential assignments before agreeing. Coverage ties use a deterministic version ordering, and validators reject artifact mismatches even when the coverage masks agree.

WheelSlate keeps content-addressed build decisions that downstream contracts can read without querying PyPI again. Direct tests cover a case where the greedy choice is suboptimal, tie-breaking, yanks, compatibility boundaries, invalid metadata, and divergent artifact hashes.

StudioNet validators finalized a two-release `orjson` slate that covers all six targets. A second transaction recorded a CPython 3.8 gap and blocked wheel resolution. The proof checks both finalized records, all target lookups, and the independently recomputed minima.

- [Repository](https://github.com/ehsanisildur-ux/wheel-slate) · [GenVM checks](https://github.com/ehsanisildur-ux/wheel-slate/actions/runs/46948424157)
- [StudioNet contract](https://explorer-studio.genlayer.com/address/0x9027Bc911259B6671426ac0D76e79a7ddA4e8372) · [Deployment](https://explorer-studio.genlayer.com/tx/0x27b8360f570af35a481be607f3f5abe8236a8f226af78c5b68c49c5dcdaea42c) · [Full matrix](https://explorer-studio.genlayer.com/tx/0xa2299f9412e941d254a1108646a6c1fc88dbb27a05a83447df71a9a3f441f8a4) · [Incomplete matrix](https://explorer-studio.genlayer.com/tx/0x733060fd2ff8a5f724be5d37c6f2978f5f2a97a25525b2564fbd1dbee5981011)
- [Proof journal](https://github.com/ehsanisildur-ux/wheel-slate/blob/main/proofs/studionet.json) · [Hosted verification](https://github.com/ehsanisildur-ux/wheel-slate/actions/runs/46949248230)
