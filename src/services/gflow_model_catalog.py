"""Runtime model catalog sourced from the installed gflow CLI."""

from __future__ import annotations

import asyncio
import json
import os
import time
from copy import deepcopy
from typing import Any

from ..core.config import config
from ..core.logger import logger


_FALLBACK: dict[str, Any] = {
    "image_models": [
        {"id": "nano2", "label": "Nano Banana 2.1", "ref_cap": 10, "default": True},
        {"id": "nano2-lite", "label": "Nano Banana 2 Lite", "ref_cap": 3},
        {"id": "nano3", "label": "Nano Banana 3", "ref_cap": 14},
        {
            "id": "nano-pro",
            "label": "Nano Banana Pro",
            "ref_cap": 10,
            "retires_on": "2026-12-22",
        },
        {"id": "image4", "label": "Imagen 4", "ref_cap": 3},
    ],
    "image_aspects": ["9:16", "16:9", "1:1", "4:3", "3:4"],
    "video_models": ["veo-lite", "omni-1.2-flash"],
    "source": "fallback",
}
_PREFERRED_ALIASES = {
    "NARWHAL": "nano2",
    "HARBOR_SEAL": "nano2-lite",
    "BELUGA_THINKING_MED": "nano3",
    "GEM_PIX_2": "nano-pro",
    "IMAGEN_3_5": "image4",
}
_AUTOMATION_CAPABILITIES: dict[str, dict[str, Any]] = {
    "nano2": {
        "automation_aspects": ["9:16", "16:9", "1:1", "4:3", "3:4"],
        "automation_max_count": 4,
        "automation_ref_cap": 4,
    },
    "nano2-lite": {
        "automation_aspects": ["9:16"],
        "automation_max_count": 1,
        "automation_ref_cap": 1,
    },
    "nano3": {
        "automation_aspects": ["9:16"],
        "automation_max_count": 1,
        "automation_ref_cap": 1,
    },
    "nano-pro": {
        "automation_aspects": ["9:16"],
        "automation_max_count": 1,
        "automation_ref_cap": 1,
    },
}
_cache: dict[str, Any] | None = None
_cache_until = 0.0
_cache_lock = asyncio.Lock()


def _apply_automation_capabilities(model: dict[str, Any]) -> dict[str, Any]:
    capabilities = _AUTOMATION_CAPABILITIES.get(str(model.get("id") or ""))
    model["automation_supported"] = capabilities is not None
    if capabilities:
        model.update(deepcopy(capabilities))
    return model


def _friendly_id(entry: dict[str, Any]) -> str:
    name = str(entry.get("name") or "")
    preferred = _PREFERRED_ALIASES.get(name)
    aliases = [str(value) for value in entry.get("aliases", []) if value]
    if preferred in aliases:
        return preferred
    if aliases:
        return aliases[0]
    return name.lower().replace("_", "-")


def _normalize(payload: dict[str, Any]) -> dict[str, Any]:
    image = payload.get("image") if isinstance(payload.get("image"), dict) else {}
    video = payload.get("video") if isinstance(payload.get("video"), dict) else {}
    models: list[dict[str, Any]] = []
    for raw in image.get("models", []):
        if not isinstance(raw, dict):
            continue
        model_id = _friendly_id(raw)
        if not model_id:
            continue
        model = {
                "id": model_id,
                "label": str(raw.get("label") or model_id),
                "aliases": [str(value) for value in raw.get("aliases", []) if value],
                "ref_cap": int(raw.get("ref_cap") or 0),
                "default": bool(raw.get("default")),
                "retires_on": raw.get("retires_on"),
            }
        models.append(_apply_automation_capabilities(model))
    aspects = [
        str(item.get("ratio"))
        for item in image.get("aspects", [])
        if isinstance(item, dict) and item.get("ratio")
    ]
    video_models = []
    for raw in video.get("models", []):
        if not isinstance(raw, dict):
            continue
        aliases = [str(value) for value in raw.get("aliases", []) if value]
        video_models.append(aliases[0] if aliases else str(raw.get("name") or ""))
    if not models or not aspects:
        raise ValueError("gflow returned an incomplete model catalog")
    return {
        "image_models": models,
        "image_aspects": aspects,
        "video_models": [value for value in video_models if value],
        "source": "gflow",
        "provenance": payload.get("provenance"),
    }


async def get_gflow_model_catalog(*, force: bool = False) -> dict[str, Any]:
    """Return a cached catalog; fall back safely when discovery is unavailable."""
    global _cache, _cache_until
    now = time.monotonic()
    if not force and _cache is not None and now < _cache_until:
        return deepcopy(_cache)
    async with _cache_lock:
        now = time.monotonic()
        if not force and _cache is not None and now < _cache_until:
            return deepcopy(_cache)
        env = os.environ.copy()
        env.update(
            {
                "GFLOW_CLI_HOME": config.gflow_home,
                "GFLOW_CLI_PROFILE": config.gflow_profile,
                "GFLOW_CLI_UPDATE_CHECK": "0",
                "NO_COLOR": "1",
            }
        )
        command = [
            config.gflow_executable,
            "models",
            "list",
            "--json",
            "--profile",
            config.gflow_profile,
        ]
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
            if process.returncode != 0:
                raise RuntimeError(stderr.decode("utf-8", errors="replace")[-2000:])
            catalog = _normalize(json.loads(stdout.decode("utf-8")))
            _cache = catalog
            _cache_until = time.monotonic() + 3600
            logger.info(
                "Loaded %d image models from gflow catalog",
                len(catalog["image_models"]),
            )
        except Exception as exc:  # noqa: BLE001 - availability fallback
            logger.warning("Could not load gflow model catalog; using fallback: %s", exc)
            _cache = deepcopy(_FALLBACK)
            _cache["image_models"] = [
                _apply_automation_capabilities(model)
                for model in _cache["image_models"]
            ]
            _cache_until = time.monotonic() + 300
        return deepcopy(_cache)


def find_image_model(catalog: dict[str, Any], value: str) -> dict[str, Any] | None:
    """Resolve a dashboard id or any CLI-advertised alias."""
    candidate = value.strip().lower()
    for model in catalog.get("image_models", []):
        aliases = {str(alias).lower() for alias in model.get("aliases", [])}
        if candidate == str(model.get("id", "")).lower() or candidate in aliases:
            return model
    return None
