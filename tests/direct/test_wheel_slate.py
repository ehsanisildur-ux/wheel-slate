import json
import re

import pytest


PROJECT = "example"
VERSIONS = ["1.0.0", "2.0.0", "3.0.0", "4.0.0"]
TAGS = [
    "cp38-cp38-manylinux_2_17_x86_64.manylinux2014_x86_64",
    "cp39-cp39-win_amd64",
    "cp311-cp311-macosx_11_0_arm64",
    "cp312-cp312-manylinux_2_28_aarch64",
    "cp313-cp313-win_amd64",
    "cp314-cp314-manylinux_2_28_x86_64",
]


@pytest.fixture
def contract(direct_deploy):
    return direct_deploy("contracts/wheel_slate.py", sdk_version="v0.2.16")


def file(version, tag, *, yanked=False, requirement=None, digest="a"):
    filename = f"{PROJECT}-{version}-{tag}.whl"
    return {"packagetype": "bdist_wheel", "filename": filename, "yanked": yanked,
            "requires_python": requirement, "digests": {"sha256": digest * 64},
            "url": f"https://files.pythonhosted.org/packages/a/{filename}"}


def provide(vm, releases):
    vm.clear_mocks()
    for version, files in releases.items():
        url = f"https://pypi.org/pypi/{PROJECT}/{version}/json"
        body = {"info": {"name": "Example", "version": version}, "urls": files}
        vm.mock_web(re.escape(url), {"status": 200, "body": json.dumps(body).encode()})


def test_minimum_cover_avoids_greedy_choice_and_prefers_newest(direct_vm, contract):
    groups = [[0, 1, 2, 3], [0, 1, 4], [2, 3, 5], [0, 1, 4]]
    records = {version: [file(version, TAGS[index]) for index in group] for version, group in zip(VERSIONS, groups)}
    provide(direct_vm, records)
    slate = contract.build_slate(PROJECT, VERSIONS[::-1])
    assert direct_vm.run_validator() is True
    assert slate["coverage_masks"] == [15, 19, 44, 19]
    assert slate["complete"] and slate["minimum_versions"] == 2
    assert slate["selected"] == ["3.0.0", "4.0.0"]
    assert contract.get_slate(slate["id"]) == slate
    assert contract.resolve_wheel(slate["id"], "cp314-linux-x64")["version"] == "3.0.0"
    assert contract.resolve_wheel(slate["id"], "cp38-linux-x64")["version"] == "4.0.0"


def test_same_coverage_with_different_artifact_disagrees(direct_vm, contract):
    version = VERSIONS[0]
    original = [file(version, tag) for tag in TAGS]
    provide(direct_vm, {version: original})
    first = contract.build_slate(PROJECT, [version])
    provide(direct_vm, {version: list(reversed(original))})
    assert direct_vm.run_validator() is True
    provide(direct_vm, {version: original[:-1] + [file(version, TAGS[-1], digest="b")]})
    assert direct_vm.run_validator() is False
    second = contract.build_slate(PROJECT, [version])
    assert second["coverage_masks"] == first["coverage_masks"] and second["id"] != first["id"]


def test_incomplete_result_exposes_gaps_but_cannot_resolve(direct_vm, contract):
    version = VERSIONS[0]
    files = [file(version, "py2.py3-none-any", yanked=True),
             file(version, "cp39-abi3-win_amd64", requirement=">=3.9,!=3.13.*"),
             file(version, "cp313-cp313t-win_amd64"),
             file(version, "cp314-cp314-manylinux_2_31_x86_64"),
             file(version, "cp311-cp311-macosx_15_0_arm64"),
             file(version, "cp312-cp312-musllinux_1_2_aarch64"),
             file(version, TAGS[0], requirement=">=3.8.21")]
    provide(direct_vm, {version: files})
    slate = contract.build_slate(PROJECT, [version])
    assert direct_vm.run_validator() is True
    assert slate["coverage_masks"] == [2]
    assert slate["minimum_versions"] == 1 and not slate["complete"] and len(slate["missing"]) == 5
    assert contract.resolve_wheel(slate["id"], "cp39-windows-x64") is None
    assert contract.get_slate("0" * 64) is None


def test_requires_python_and_compatible_release_boundary(direct_vm, contract):
    version = VERSIONS[0]
    provide(direct_vm, {version: [file(version, "py3-none-any", requirement="~=3.11,!=3.12.*")]})
    slate = contract.build_slate(PROJECT, [version])
    assert slate["coverage_masks"] == [52]
    provide(direct_vm, {version: [file(version, "py3-none-any", requirement=">=3.14rc1")]})
    assert contract.build_slate(PROJECT, [version])["coverage_masks"] == [0]


def test_yank_changes_the_outcome(direct_vm, contract):
    version = VERSIONS[0]
    provide(direct_vm, {version: [file(version, "py3-none-any")]})
    complete = contract.build_slate(PROJECT, [version])
    assert complete["complete"] and complete["minimum_versions"] == 1
    provide(direct_vm, {version: [file(version, "py3-none-any", yanked=True)]})
    assert direct_vm.run_validator() is False
    gap = contract.build_slate(PROJECT, [version])
    assert not gap["complete"] and gap["minimum_versions"] == 0
    assert contract.get_slate(complete["id"])["complete"]


def test_metadata_must_bind_file_to_release(direct_vm, contract):
    provide(direct_vm, {VERSIONS[0]: [file(VERSIONS[1], "py3-none-any")]})
    with direct_vm.expect_revert("Invalid PyPI release metadata"):
        contract.build_slate(PROJECT, [VERSIONS[0]])


@pytest.mark.parametrize("project,versions,error", [
    ("../sample", ["1.0.0"], "Expected a normalized PyPI project name"),
    (PROJECT, ["1.0.0.dev1"], "Expected one to six stable X.Y.Z releases"),
    (PROJECT, ["1.0.0", "1.0.0"], "Duplicate release"),
])
def test_rejects_input_before_fetching(direct_vm, contract, project, versions, error):
    with direct_vm.expect_revert(error):
        contract.build_slate(project, versions)
