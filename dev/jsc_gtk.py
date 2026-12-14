#!/usr/bin/env python3
"""Run Sidequest's JS test harnesses with JavaScriptCoreGTK when jsc is absent."""

import json
import sys
from pathlib import Path

import gi

gi.require_version("JavaScriptCore", "4.1")
from gi.repository import JavaScriptCore  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    harness, _, project, *fixtures = sys.argv[1:]
    context = JavaScriptCore.Context.new()
    # Expose the same inputs as jsc, with no arbitrary filesystem access from JS.
    modules = JavaScriptCore.Value.new_object(context, None, None)
    for module in (ROOT / "game").glob("*.js"):
        source = module.read_text(encoding="utf-8")
        function = context.evaluate_with_source_uri(
            "(function () {\n" + source + "\n})", -1, str(module), 1
        )
        if error := context.get_exception():
            sys.exit(error.report())
        modules.object_set_property(str(module), function)
    context.set_value("modules", modules)
    files: dict[str, str | list[int]] = {
        str(path): path.read_text(encoding="utf-8")
        for pattern in ("game/*.js", "game/balance.json", "dev/scenarios/*.jsonl")
        for path in ROOT.glob(pattern)
    }
    for fixture in fixtures:
        files[fixture] = list(Path(fixture).read_bytes())

    context.set_value(
        "arguments", JavaScriptCore.Value.new_from_json(context, json.dumps([project, *fixtures]))
    )
    context.set_value("inputs", JavaScriptCore.Value.new_from_json(context, json.dumps(files)))
    for script in (Path(__file__).with_suffix(".js"), Path(harness)):
        context.evaluate_with_source_uri(script.read_text(encoding="utf-8"), -1, str(script), 1)
        error = context.get_exception()
        if error:
            sys.exit(error.report())
    print(context.get_value("harnessOutput").to_string(), end="")


if __name__ == "__main__":
    main()
