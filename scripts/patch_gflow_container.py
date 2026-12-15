"""Adapt the reviewed gflow-cli release for unprivileged Docker Chrome.

VisualFlow Studio runs as a non-root user with Docker's
``no-new-privileges`` option. gflow intentionally removes Playwright's
default ``--no-sandbox`` argument, but Chrome cannot create its namespace
sandbox in that environment. Keep the compatibility patch deliberately
small and version/source guarded; all Flow transport fixes now come from the
maintained upstream package.
"""

from __future__ import annotations

from importlib import metadata, util
from pathlib import Path


EXPECTED_VERSION = "0.118.0"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    """Replace exactly one reviewed source fragment or fail the image build."""
    if source.count(old) != 1:
        raise RuntimeError(
            f"gflow-cli source no longer matches the reviewed {EXPECTED_VERSION} "
            f"layout: {label}"
        )
    return source.replace(old, new)


def main() -> None:
    installed_version = metadata.version("gflow-cli")
    if installed_version != EXPECTED_VERSION:
        raise RuntimeError(
            f"Unsupported gflow-cli version {installed_version}; "
            f"expected {EXPECTED_VERSION}"
        )

    package = util.find_spec("gflow_cli")
    if package is None or not package.submodule_search_locations:
        raise RuntimeError("Installed gflow_cli package was not found")

    target = Path(next(iter(package.submodule_search_locations))) / "api" / "client.py"
    source = target.read_text(encoding="utf-8")
    patched = replace_once(
        source,
        '''            "ignore_default_args": [
                "--enable-automation",
                "--no-sandbox",
            ],''',
        '''            "ignore_default_args": [
                "--enable-automation",
            ],''',
        "Chrome default args",
    )
    patched = replace_once(
        patched,
        '''            "args": [
                "--password-store=basic",''',
        '''            "args": [
                "--no-sandbox",
                "--password-store=basic",''',
        "Chrome launch args",
    )
    target.write_text(patched, encoding="utf-8")
    print(f"Patched {target} for unprivileged Docker Chrome")

    # Some Flow cohorts accept an image submit but never expose its ogiZ0b / iFxMud
    # response to Chrome. Upstream already has a strict grid recovery routine for a
    # lost response body: it accepts only exactly the requested number of new tiles,
    # stable across a second read. Use the same proof after a reply timeout. VisualFlow
    # serializes work on one profile, so another in-process generation cannot be
    # mistaken for this one.
    observer = target.parent / "transports" / "_mc_submit_observe.py"
    observer_source = observer.read_text(encoding="utf-8")
    observer_source = replace_once(
        observer_source,
        '''                if not result.done():
                    raise _outcome_unknown(
                        f"migrated host: no {IMAGE_SUBMIT_RPC} or {IMAGE_STATUS_RPC} image "
                        f"result within {IMAGE_REPLY_BUDGET_S:.0f}s of clicking submit"
                    )
                return result.result()''',
        '''                if not result.done():
                    try:
                        images = await _recover_images(page, request, baseline)
                    except Exception:
                        raise _outcome_unknown(
                            f"migrated host: no {IMAGE_SUBMIT_RPC} or {IMAGE_STATUS_RPC} image "
                            f"result within {IMAGE_REPLY_BUDGET_S:.0f}s of clicking submit, "
                            "and no exact result set appeared in the project grid"
                        ) from None
                    await _raise_if_refused(
                        route_error, verdicts, submit_left, accepted=_image_ids(images)
                    )
                    return images
                return result.result()''',
        "image timeout grid recovery",
    )
    observer.write_text(observer_source, encoding="utf-8")
    print("Patched gflow image timeout recovery from the project grid")


if __name__ == "__main__":
    main()
