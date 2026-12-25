"""Every message Pazira sends names a template of its manifest (``deploy/resana/product.yaml``
``notifications:``) and gives it every value it prints: Core renders the copy, so a value the code
forgets would show as a blank in someone's SMS."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import yaml

from pazira_api.services.notify import SAFE_KEYS

ROOT = Path(__file__).resolve().parents[4]
SOURCES = ROOT / "apps" / "api" / "src" / "pazira_api"
TEMPLATES: dict[str, dict[str, dict[str, str]]] = yaml.safe_load(
    (ROOT / "deploy" / "resana" / "product.yaml").read_text(encoding="utf-8")
)["notifications"]
PRINTED = re.compile(r"{{\s*(\w+)")
GUARDED = re.compile(r"{%-?\s*(?:if|elif)\s+(\w+)")
# a message that is re-sent as it was (Core reported a failed channel): its data comes from Core
PASSED_THROUGH = {
    ("handlers.py", "on_message_failed"),
    ("handlers.py", "_tell_people_ops"),  # its callers are checked instead
}
FORWARDS = {"_tell_people_ops"}  # sends the template and data it is given


def variables(name: str) -> tuple[set[str], set[str]]:
    """(values the template always prints, values it prints only when given)."""
    text = " ".join(
        str(copy) for part in ("title", "body") for copy in TEMPLATES[name][part].values()
    )
    guarded = set(GUARDED.findall(text))
    return set(PRINTED.findall(text)) - guarded, guarded


def _names(node: ast.expr, module: ast.Module, function: ast.AST | None) -> set[str] | None:
    """The template names an argument can take, or None when they come from elsewhere."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        body, orelse = _names(node.body, module, function), _names(node.orelse, module, function)
        return None if body is None or orelse is None else body | orelse
    if isinstance(node, ast.JoinedStr):
        prefix = "".join(str(v.value) for v in node.values if isinstance(v, ast.Constant)).split(
            "{"
        )[0]
        return {t for t in TEMPLATES if t.startswith(prefix)}
    if isinstance(node, ast.Name) and isinstance(function, ast.AsyncFunctionDef | ast.FunctionDef):
        params = [a.arg for a in function.args.args]
        if node.id not in params:
            return None
        position, found = params.index(node.id), set()
        for call in ast.walk(module):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == function.name
            ):
                continue
            value = next((k.value for k in call.keywords if k.arg == node.id), None)
            if value is None and position < len(call.args):
                value = call.args[position]
            names = _names(value, module, None) if value is not None else None
            if names is None:
                return None
            found |= names
        return found
    return None


def sends() -> Iterator[tuple[str, str, set[str] | None, ast.Call]]:
    """(file, function, template names, call) of every ``notify.send``."""
    for path in sorted(SOURCES.rglob("*.py")):
        module = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(module):
            if not isinstance(function, ast.AsyncFunctionDef | ast.FunctionDef):
                continue
            for call in ast.walk(function):
                if not isinstance(call, ast.Call):
                    continue
                sent = (
                    isinstance(call.func, ast.Attribute)
                    and call.func.attr == "send"
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "notify"
                )
                if sent or (isinstance(call.func, ast.Name) and call.func.id in FORWARDS):
                    template = next(k.value for k in call.keywords if k.arg == "template")
                    yield path.name, function.name, _names(template, module, function), call


def test_every_message_has_its_template_and_values() -> None:
    used: set[str] = set()
    checked = 0
    for file, function, names, call in sends():
        if (file, function) in PASSED_THROUGH:
            continue
        where = f"{file}:{call.lineno} ({function})"
        assert names, f"{where}: the template name cannot be read from the code"
        data = next((k.value for k in call.keywords if k.arg == "data"), None)
        assert isinstance(data, ast.Dict), f"{where}: data must be a literal dict"
        given = {k.value for k in data.keys if isinstance(k, ast.Constant)}
        assert given <= SAFE_KEYS | {"link"}, f"{where}: {given - SAFE_KEYS - {'link'}} unsafe"
        for name in names:
            assert name in TEMPLATES, f"{where}: no template {name!r} in the manifest"
            always, _ = variables(name)
            missing = always - given
            assert not missing, f"{where}: {name} prints {sorted(missing)} the code does not send"
            used.add(name)
            checked += 1
    assert checked > 40
    assert set(TEMPLATES) == used, f"templates nothing sends: {sorted(set(TEMPLATES) - used)}"


def test_templates_print_only_safe_values() -> None:
    for name in TEMPLATES:
        always, guarded = variables(name)
        assert always | guarded <= SAFE_KEYS, (name, (always | guarded) - SAFE_KEYS)
        for part in ("title", "body"):
            assert set(TEMPLATES[name][part]) == {"fa", "en"}, (name, part)
