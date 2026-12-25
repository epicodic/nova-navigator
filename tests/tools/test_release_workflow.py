import re
from pathlib import Path
from typing import Any

import pytest
import yaml

_WORKFLOWS = Path(__file__).parent.parent.parent / ".github" / "workflows"
_PINNED = re.compile(r"[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+")
_PUBLISH_JOBS = ("publish-testpypi", "publish-pypi")
# Words that would hide a failure or skip a check.
_FORBIDDEN = ("always()", "cancelled()", "failure()", "continue-on-error", "skip-existing", "secrets", "password", "||")


def _text(name: str) -> str:
    return (_WORKFLOWS / name).read_text(encoding="utf-8")


def _load(name: str) -> dict[Any, Any]:
    return yaml.safe_load(_text(name))


def _jobs() -> dict[str, Any]:
    return _load("release.yml")["jobs"]


def _needs(job: str) -> set[str]:
    needs = _jobs()[job].get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def _steps(job: str) -> list[dict[str, Any]]:
    return _jobs()[job]["steps"]


def _runs(job: str) -> str:
    return "\n".join(step.get("run", "") for step in _steps(job))


def _only_step(steps: list[dict[str, Any]], fragment: str) -> int:
    matches = [index for index, step in enumerate(steps) if fragment in step.get("run", "")]
    assert len(matches) == 1, fragment
    return matches[0]


def test_triggers_are_version_tags_and_manual_start_only() -> None:
    # YAML 1.1 reads the key "on" as the boolean True.
    assert _load("release.yml")[True] == {"push": {"tags": ["v*"]}, "workflow_dispatch": None}


def test_publishing_to_pypi_needs_a_pushed_version_tag() -> None:
    assert _jobs()["publish-pypi"]["if"] == "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    assert _jobs()["publish-testpypi"]["if"] == "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"


def test_each_publish_job_has_its_own_environment_and_index() -> None:
    assert _jobs()["publish-testpypi"]["environment"] == "testpypi"
    assert _jobs()["publish-pypi"]["environment"] == "pypi"
    assert _steps("publish-testpypi")[-1]["with"] == {"repository-url": "https://test.pypi.org/legacy/"}
    assert "with" not in _steps("publish-pypi")[-1]
    assert _text("release.yml").count("repository-url") == 1


@pytest.mark.parametrize("job", _PUBLISH_JOBS)
def test_publish_jobs_only_download_and_publish(job: str) -> None:
    assert [step["uses"].split("@")[0] for step in _steps(job)] == ["actions/download-artifact", "pypa/gh-action-pypi-publish"]
    assert _steps(job)[0]["with"] == {"name": "dist", "path": "dist"}


def test_permissions_are_least_privilege() -> None:
    assert _load("release.yml")["permissions"] == {}
    expected = {name: {"contents": "read"} for name in _jobs()}
    expected.update({name: {"id-token": "write"} for name in _PUBLISH_JOBS})
    expected["github-release"] = {"contents": "write"}
    assert {name: job["permissions"] for name, job in _jobs().items()} == expected


def test_nothing_is_published_without_preflight_qa_and_install_check() -> None:
    assert _needs("qa") == {"preflight"}
    assert _needs("build") == {"preflight", "qa"}
    assert _needs("publish-testpypi") == {"build"}
    assert _needs("publish-pypi") == {"build"}
    assert _needs("verify-testpypi") == {"preflight", "publish-testpypi"}
    assert _needs("github-release") == {"publish-pypi", "preflight"}
    assert _jobs()["qa"]["uses"] == "./.github/workflows/ci.yml"
    assert "install_check --dist dist" in _runs("build")


@pytest.mark.parametrize("name", ["release.yml", "ci.yml"])
def test_nothing_hides_a_failure_or_skips_a_check(name: str) -> None:
    for word in _FORBIDDEN:
        assert word not in _text(name), word


def test_ci_can_be_called_and_keeps_its_jobs() -> None:
    workflow = _load("ci.yml")
    assert "workflow_call" in workflow[True]
    assert workflow["permissions"] == {"contents": "read"}
    assert set(workflow["jobs"]) == {"qa", "real-servers"}
    for name, job in workflow["jobs"].items():
        assert job["name"] == name + " (${{ matrix.os }}, python ${{ matrix.python }})"
        assert job["strategy"] == {"fail-fast": False, "matrix": {"os": ["ubuntu-24.04", "ubuntu-26.04"], "python": ["3.12", "3.13", "3.14"]}}


def test_ci_jobs_run_side_by_side_and_each_one_can_stop_a_release() -> None:
    # Without "needs" both jobs start at once, and without "if" none is left out; either failing fails the called workflow.
    for job in _load("ci.yml")["jobs"].values():
        assert "needs" not in job
        assert "if" not in job
        assert all("if" not in step for step in job["steps"])


def test_ci_splits_the_checks_between_its_jobs() -> None:
    runs = {name: [step["run"] for step in job["steps"] if "run" in step] for name, job in _load("ci.yml")["jobs"].items()}
    assert runs["qa"][-1] == "uv run qa --no-real-server-tests"
    assert runs["real-servers"][-3:] == [
        "uv run python -m tests.real_servers.docker prepare",
        "uv run qa --only-real-server-tests",
        "uv run install_check",
    ]


@pytest.mark.parametrize("job", ["preflight", "qa", "build", "verify-testpypi", "github-release"])
def test_jobs_that_are_not_publishing_have_no_condition(job: str) -> None:
    assert "if" not in _jobs()[job]


def test_preflight_outputs_the_version_and_the_pre_release_flag() -> None:
    assert _jobs()["preflight"]["outputs"] == {
        "version": "${{ steps.version.outputs.version }}",
        "prerelease": "${{ steps.version.outputs.prerelease }}",
    }
    step = next(step for step in _steps("preflight") if step.get("id") == "version")
    assert '>> "$GITHUB_OUTPUT"' in step["run"]


def test_the_rehearsal_version_is_stamped_and_verified_on_both_ubuntu_versions() -> None:
    stamp = next(step for step in _steps("build") if "uv version" in step.get("run", ""))
    assert stamp["if"] == "github.event_name == 'workflow_dispatch'"
    include = _jobs()["verify-testpypi"]["strategy"]["matrix"]["include"]
    assert include == [{"os": "ubuntu-24.04", "python": "3.12"}, {"os": "ubuntu-26.04", "python": "3.14"}]
    runs = _runs("verify-testpypi")
    assert "release_tool fetch" in runs
    assert "install_check --tool --dist fetched" in runs


def test_verify_stamps_the_version_before_it_fetches_and_installs() -> None:
    steps = _steps("verify-testpypi")
    stamp = _only_step(steps, 'uv version "$VERSION" --frozen')
    fetch_step = _only_step(steps, "release_tool fetch")
    install = _only_step(steps, "install_check --tool --dist fetched")
    assert stamp < fetch_step < install
    assert steps[stamp]["env"] == {"VERSION": "${{ needs.preflight.outputs.version }}"}


def test_the_release_carries_the_extracted_notes_and_the_pre_release_flag() -> None:
    step = _steps("github-release")[-1]
    assert 'gh release create "$TAG" --verify-tag --title "$TAG" --notes-file notes.md' in step["run"]
    assert "--prerelease" in step["run"]
    assert '"${prerelease[@]}"' in step["run"]
    assert step["env"]["PRERELEASE"] == "${{ needs.preflight.outputs.prerelease }}"
    assert "release_tool preflight" in _runs("preflight")


def test_ref_names_reach_scripts_through_the_environment_only() -> None:
    for name in _jobs():
        if "steps" in _jobs()[name]:
            assert "${{" not in _runs(name), name


def test_concurrency_does_not_collide_with_ci() -> None:
    assert _load("release.yml")["concurrency"] == {"group": "publish-${{ github.ref }}", "cancel-in-progress": False}


def test_every_job_is_time_limited_and_the_build_uses_no_cache() -> None:
    # A job that calls a reusable workflow cannot set a limit; the called jobs have their own.
    for name, job in _jobs().items():
        assert ("timeout-minutes" in job) != ("uses" in job), name
    assert {name: job["timeout-minutes"] for name, job in _load("ci.yml")["jobs"].items()} == {"qa": 20, "real-servers": 10}
    setup = next(step for step in _steps("build") if "setup-uv" in step.get("uses", ""))
    assert setup["with"] == {"enable-cache": False}


def test_checkouts_do_not_keep_credentials() -> None:
    checkouts = [step for job in _jobs().values() for step in job.get("steps", []) if step.get("uses", "").startswith("actions/checkout")]
    assert len(checkouts) == 3
    for step in checkouts:
        assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize("name", ["release.yml", "ci.yml"])
def test_actions_are_pinned_by_commit(name: str) -> None:
    references = re.findall(r"uses: (.+)", _text(name))
    assert references
    for reference in references:
        assert reference == "./.github/workflows/ci.yml" or _PINNED.fullmatch(reference), reference
