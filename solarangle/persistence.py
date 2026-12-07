import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import Bounds, Orientation, Panel, Project, Site

VERSION = 1
MAX_PROJECT_BYTES = 256 * 1024


def save_project(path, project):
    path = Path(path)
    data = asdict(project)
    data["version"] = VERSION
    data["start"], data["end"] = project.start.isoformat(), project.end.isoformat()
    if project.weather_path is not None:
        resolved = project.weather_path.resolve()
        try:
            data["weather_path"] = os.path.relpath(resolved, path.resolve().parent)
        except ValueError:
            data["weather_path"] = str(resolved)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, indent=2, allow_nan=False)
            handle.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def open_project(path):
    path = Path(path)
    with path.open("rb") as handle:
        encoded = handle.read(MAX_PROJECT_BYTES + 1)
    if len(encoded) > MAX_PROJECT_BYTES:
        raise ValueError("Project JSON exceeds 256 KiB.")
    try:
        data = json.loads(encoded.decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("Project JSON must contain an object.")
        version = data.pop("version", None)
        if type(version) is not int or version != VERSION:
            raise ValueError(f"Unsupported project version. Expected version {VERSION}.")
        data["site"] = Site(**data["site"])
        data["panel"] = Panel(**data["panel"])
        data["bounds"] = Bounds(**data["bounds"])
        data["custom"] = tuple(Orientation(**item) for item in data["custom"])
        data["start"] = date.fromisoformat(data["start"])
        data["end"] = date.fromisoformat(data["end"])
        if data.get("weather_path") is not None:
            data["weather_path"] = (path.resolve().parent / data["weather_path"]).resolve()
        return Project(**data)
    except (TypeError, KeyError, RecursionError) as error:
        raise ValueError("Project JSON has missing or invalid fields.") from error
