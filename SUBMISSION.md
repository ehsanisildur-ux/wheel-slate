# WheelSlate

**Category** · Intelligent Contracts

WheelSlate computes the minimum number of published PyPI release versions needed to supply a build matrix. For each target it pins a compatible wheel filename, download URL, and SHA-256 digest. If a candidate set cannot cover the full matrix, the slate identifies the gaps and its artifact resolver stays closed.

The leader and validators independently fetch version-specific metadata from PyPI. They validate release and wheel identity, exclude yanked artifacts, and parse compatibility tags and Python requirements. Every validator recomputes the exact set cover and all consequential assignments before agreeing. Coverage ties use a deterministic version ordering, and validators reject artifact mismatches even when the coverage masks agree.

WheelSlate keeps content-addressed build decisions that downstream contracts can read without querying PyPI again. Direct tests cover a case where the greedy choice is suboptimal, tie-breaking, yanks, compatibility boundaries, invalid metadata, and divergent artifact hashes.
