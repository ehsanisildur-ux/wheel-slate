import hashlib
import itertools
import json
import sys
import urllib.request

from packaging.specifiers import SpecifierSet
from packaging.tags import Tag, cpython_tags, mac_platforms
from packaging.utils import parse_wheel_filename


def linux(arch, minimum, legacy):
    return [f"manylinux_2_{minor}_{arch}" for minor in range(minimum, 29)] + [f"{tag}_{arch}" for tag in legacy]


LINUX_X64 = linux("x86_64", 5, ["manylinux1", "manylinux2010", "manylinux2014"])
LINUX_ARM64 = linux("aarch64", 17, ["manylinux2014"])
WINDOWS = ["win_amd64"]
TARGETS = [
    ("cp38-linux-x64", (3, 8, 20), LINUX_X64),
    ("cp39-windows-x64", (3, 9, 20), WINDOWS),
    ("cp311-macos-arm64", (3, 11, 11), list(mac_platforms((14, 0), "arm64"))),
    ("cp312-linux-arm64", (3, 12, 8), LINUX_ARM64),
    ("cp313-windows-x64", (3, 13, 4), WINDOWS),
    ("cp314-linux-x64", (3, 14, 0), LINUX_X64),
]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def release_row(project, version):
    url = f"https://pypi.org/pypi/{project}/{version}/json"
    with urllib.request.urlopen(url, timeout=20) as response:
        data = json.load(response)
    assert data["info"]["version"] == version
    accepted = [file for file in data["urls"] if file["packagetype"] == "bdist_wheel" and not file["yanked"]]
    row = []
    for _, python, platforms in TARGETS:
        cp = f"cp{python[0]}{python[1]}"
        supported = set(cpython_tags(python[:2], [cp], platforms)) | {Tag("py3", "none", "any"), Tag(cp, "none", "any")}
        compatible = []
        for file in accepted:
            name, release, _, tags = parse_wheel_filename(file["filename"])
            assert name == project and str(release) == version
            requirement = file["requires_python"]
            if requirement is None:
                requirement = data["info"]["requires_python"]
            if supported.intersection(tags) and ".".join(map(str, python)) in SpecifierSet(requirement or ""):
                compatible.append(file)
        match = min(compatible, key=lambda file: file["filename"], default=None)
        row.append(None if match is None else {"filename": match["filename"], "sha256": match["digests"]["sha256"], "url": match["url"]})
    return row


def check(project, candidates):
    rows = [release_row(project, version) for version in candidates]
    available = [{index for index, artifact in enumerate(row) if artifact is not None} for row in rows]
    union = set().union(*available)
    for size in range(len(candidates) + 1):
        covers = [choice for choice in itertools.combinations(range(len(candidates)), size)
                  if set().union(*(available[index] for index in choice)) == union]
        if covers:
            selected = max(covers, key=lambda choice: tuple(reversed(choice)))
            break
    assignments = {}
    for target in sorted(union):
        index = max(index for index in selected if target in available[index])
        assignments[TARGETS[target][0]] = {"version": candidates[index], **rows[index][target]}
    result = {"project": project, "candidates": candidates, "coverage_masks": [sum(1 << index for index in covered) for covered in available],
              "evidence_sha256": digest(rows), "complete": len(union) == len(TARGETS),
              "missing": [target[0] for index, target in enumerate(TARGETS) if index not in union],
              "minimum_versions": len(selected), "selected": [candidates[index] for index in selected], "assignments": assignments}
    return {**result, "id": digest(result)}


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[1], sys.argv[2:])))
