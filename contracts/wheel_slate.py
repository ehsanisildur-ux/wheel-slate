# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import hashlib
import json
import re

from genlayer import *


TARGETS = (
    ("cp38-linux-x64", (3, 8, 20), "linux", "x86_64", (2, 28)),
    ("cp39-windows-x64", (3, 9, 20), "windows", "amd64", ()),
    ("cp311-macos-arm64", (3, 11, 11), "macos", "arm64", (14, 0)),
    ("cp312-linux-arm64", (3, 12, 8), "linux", "aarch64", (2, 28)),
    ("cp313-windows-x64", (3, 13, 4), "windows", "amd64", ()),
    ("cp314-linux-x64", (3, 14, 0), "linux", "x86_64", (2, 28)),
)
NUM = r"(?:0|[1-9][0-9]{0,5})"
RELEASE = rf"{NUM}\.{NUM}\.{NUM}"
SPEC = rf"(~=|==|!=|<=|>=|<|>)\s*({NUM}(?:\.{NUM}){{0,2}})(\.\*)?"
SOURCE = "https://pypi.org/pypi/{}/{}/json"
FILES = "https://files.pythonhosted.org/"


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest(value) -> str:
    return hashlib.sha256(_json(value).encode("ascii")).hexdigest()


def _name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _version(value: str) -> tuple:
    return tuple(int(part) for part in value.split("."))


def _allows(requirement, python: tuple) -> bool:
    if requirement is None or requirement == "":
        return True
    if not isinstance(requirement, str) or len(requirement) > 160:
        return False
    for clause in requirement.split(","):
        parsed = re.fullmatch(SPEC, clause.strip())
        if parsed is None:
            return False
        operator, text, wildcard = parsed.groups()
        prefix = _version(text)
        expected = prefix + (0,) * (3 - len(prefix))
        if wildcard:
            if operator not in ("==", "!=") or (python[:len(prefix)] == prefix) != (operator == "=="):
                return False
        elif operator == "~=":
            if len(prefix) == 1 or python < expected or python[:len(prefix) - 1] != prefix[:-1]:
                return False
        else:
            compare = (python > expected) - (python < expected)
            if compare not in {"==": (0,), "!=": (-1, 1), "<": (-1,), "<=": (-1, 0), ">": (1,), ">=": (0, 1)}[operator]:
                return False
    return True


def _platforms(tags: list[str], os: str, arch: str, ceiling: tuple) -> bool:
    if os == "windows":
        return "win_amd64" in tags
    for tag in tags:
        if os == "linux" and tag.endswith("_" + arch):
            prefix = tag[:-(len(arch) + 1)]
            if prefix == "manylinux2014" or (arch == "x86_64" and prefix in ("manylinux1", "manylinux2010")):
                return True
            version = re.fullmatch(r"manylinux_2_([0-9]{1,3})", prefix)
            minimum = 17 if arch == "aarch64" else 5
            if version and minimum <= int(version[1]) <= ceiling[1]:
                return True
        if os == "macos":
            version = re.fullmatch(r"macosx_([0-9]{1,2})_([0-9]{1,2})_(arm64|universal2)", tag)
            if version and (int(version[1]), int(version[2])) <= ceiling:
                return True
    return False


def _compatible(tags: list[str], requirement, target: tuple) -> bool:
    _, python, os, arch, ceiling = target
    if not _allows(requirement, python):
        return False
    interpreters, abis, platforms = (tag.split(".") for tag in tags)
    cp = f"cp{python[0]}{python[1]}"
    if "none" in abis and "any" in platforms and ("py3" in interpreters or cp in interpreters):
        return True
    if not _platforms(platforms, os, arch, ceiling):
        return False
    if cp in interpreters and (cp in abis or "none" in abis):
        return True
    if "abi3" in abis:
        for interpreter in interpreters:
            base = re.fullmatch(r"cp3(0|[1-9][0-9]?)", interpreter)
            if base and 2 <= int(base[1]) <= python[1]:
                return True
    return False


def _read_release(project: str, release: str) -> list:
    response = gl.nondet.web.get(SOURCE.format(project, release))
    if response.status != 200 or len(response.body) > 1_048_576:
        raise gl.vm.UserError("PyPI release metadata unavailable")
    wheels = [None] * len(TARGETS)
    seen = set()
    try:
        data = json.loads(response.body.decode("utf-8"))
        info, files = data["info"], data["urls"]
        if _name(info["name"]) != project or info["version"] != release or not isinstance(files, list) or len(files) > 256:
            raise ValueError("Release mismatch or file limit")
        for item in files:
            if item["packagetype"] != "bdist_wheel":
                continue
            if type(item["yanked"]) is not bool:
                raise ValueError("Missing wheel availability status")
            if item["yanked"]:
                continue
            filename = item["filename"]
            if not isinstance(filename, str) or len(filename) > 240 or not re.fullmatch(r"[A-Za-z0-9_.-]+\.whl", filename):
                raise ValueError("Invalid wheel filename")
            identity, *tags = filename[:-4].rsplit("-", 3)
            parts = identity.split("-")
            if (len(tags) != 3 or len(parts) not in (2, 3) or _name(parts[0]) != project or parts[1] != release
                    or (len(parts) == 3 and re.fullmatch(r"[0-9][A-Za-z0-9_]*", parts[2]) is None) or filename in seen):
                raise ValueError("Wheel identity mismatch")
            seen.add(filename)
            sha256, url = item["digests"]["sha256"], item["url"]
            if not re.fullmatch(r"[0-9a-f]{64}", sha256) or not url.startswith(FILES) or not url.endswith("/" + filename):
                raise ValueError("Invalid wheel provenance")
            requirement = item.get("requires_python")
            if requirement is None:
                requirement = info.get("requires_python")
            for index, target in enumerate(TARGETS):
                if _compatible(tags, requirement, target) and (wheels[index] is None or filename < wheels[index]["filename"]):
                    wheels[index] = {"filename": filename, "sha256": sha256, "url": url}
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise gl.vm.UserError("Invalid PyPI release metadata")
    return wheels


def _slate(project: str, versions: list[str], rows: list) -> dict:
    # Keep the best release set for every reachable target mask.
    best = {0: (0, 0)}
    union = 0
    masks = []
    for index, row in enumerate(rows):
        mask = sum(1 << target for target, wheel in enumerate(row) if wheel is not None)
        masks.append(mask)
        union |= mask
        for covered, (size, negative_choice) in list(best.items()):
            candidate = (size + 1, negative_choice - (1 << index))
            combined = covered | mask
            if combined not in best or candidate < best[combined]:
                best[combined] = candidate
    count, negative_choice = best[union]
    chosen = [index for index in range(len(rows)) if -negative_choice & (1 << index)]
    missing, assignments = [], {}
    for target, (label, *_) in enumerate(TARGETS):
        for index in reversed(chosen):
            wheel = rows[index][target]
            if wheel is not None:
                assignments[label] = {"version": versions[index], **wheel}
                break
        else:
            missing.append(label)
    return {"project": project, "candidates": versions, "coverage_masks": masks, "evidence_sha256": _digest(rows),
            "complete": not missing, "missing": missing, "minimum_versions": count,
            "selected": [versions[index] for index in chosen], "assignments": assignments}


class WheelSlate(gl.Contract):
    slates: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def build_slate(self, project: str, versions: list[str]) -> dict:
        if len(project) > 80 or re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", project) is None:
            raise gl.vm.UserError("Expected a normalized PyPI project name")
        if not 1 <= len(versions) <= 6 or any(len(v) > 20 or re.fullmatch(RELEASE, v) is None for v in versions):
            raise gl.vm.UserError("Expected one to six stable X.Y.Z releases")
        if len(set(versions)) != len(versions):
            raise gl.vm.UserError("Duplicate release")
        ordered = sorted(versions, key=_version)

        def observe():
            return _json(_slate(project, ordered, [_read_release(project, version) for version in ordered]))

        def validate(leader):
            if not isinstance(leader, gl.vm.Return):
                return False
            try:
                return observe() == leader.calldata
            except gl.vm.UserError:
                return False

        result = json.loads(gl.vm.run_nondet_unsafe(observe, validate))
        key = _digest(result)
        result["id"] = key
        self.slates[key] = _json(result)
        return result

    @gl.public.view
    def get_slate(self, key: str) -> dict | None:
        return json.loads(self.slates[key]) if len(key) == 64 and key in self.slates else None

    @gl.public.view
    def resolve_wheel(self, key: str, target: str) -> dict | None:
        slate = self.get_slate(key)
        if slate is None or not slate["complete"]:
            return None
        return slate["assignments"].get(target)
