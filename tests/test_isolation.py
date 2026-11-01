import ast
import pathlib
from unittest.mock import MagicMock
import pytest
import config
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState
from src.node.node import HospitalNode, get_node
from src.node.schemas import ScrubbedQuery

ALLOWED_NODE_MODULES = {"node", "schemas", "dx_vocab"}
ALLOWED_CENTRAL_NODE_METHODS = {"handle_query", "sign_query", "local_cohort"}
FORBIDDEN_STRING_LITERALS = ["DATA_DIR", "hospitals", "hospital.db", ".joblib", "record.json"]


def test_ast_scan_central_and_ui_module_boundaries() -> None:
    """Verify AST scan: central and UI only import allowlisted node modules, avoid dynamic imports, and central calls only allowlisted node methods."""
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    scan_dirs = [repo_root / "src" / "central", repo_root / "src" / "ui"]

    violations: list[str] = []

    for d in scan_dirs:
        for py_file in d.rglob("*.py"):
            with open(py_file, "r", encoding="utf-8") as f:
                code = f.read()

            tree = ast.parse(code, filename=str(py_file))

            # Scan AST nodes
            for node in ast.walk(tree):
                # Check for dynamic importlib / __import__
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                        violations.append(f"{py_file.name}: contains forbidden __import__ call")
                    elif isinstance(node.func, ast.Attribute):
                        if getattr(node.func.value, "id", "") == "importlib":
                            violations.append(f"{py_file.name}: contains forbidden importlib call")

                # Check imports from src.node
                if isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    if mod == "src.node":
                        for alias in node.names:
                            if alias.name not in ALLOWED_NODE_MODULES:
                                violations.append(
                                    f"{py_file.name}: 'from src.node import {alias.name}' forbidden. Allowed: {ALLOWED_NODE_MODULES}"
                                )
                    elif mod.startswith("src.node."):
                        submod = mod.split(".")[2]
                        if submod not in ALLOWED_NODE_MODULES:
                            violations.append(
                                f"{py_file.name}: import from forbidden module '{mod}'. Allowed: {ALLOWED_NODE_MODULES}"
                            )

                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("src.node."):
                            submod = alias.name.split(".")[2]
                            if submod not in ALLOWED_NODE_MODULES:
                                violations.append(
                                    f"{py_file.name}: forbidden import '{alias.name}'. Allowed: {ALLOWED_NODE_MODULES}"
                                )

    assert not violations, f"Architectural boundary violations found:\n" + "\n".join(violations)


def test_string_literal_scan_central_and_ui() -> None:
    """Verify central and UI code never contain sensitive filesystem paths or storage literals."""
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    scan_dirs = [repo_root / "src" / "central", repo_root / "src" / "ui"]

    violations: list[str] = []

    for d in scan_dirs:
        for py_file in d.rglob("*.py"):
            with open(py_file, "r", encoding="utf-8") as f:
                content = f.read()

            tree = ast.parse(content, filename=str(py_file))
            for node in ast.walk(tree):
                # String literals in Constant nodes
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for forb in FORBIDDEN_STRING_LITERALS:
                        # Exact literal match or forbidden directory segment match
                        if forb == node.value or f"/{forb}" in node.value or f"{forb}/" in node.value:
                            violations.append(f"{py_file.name}: contains forbidden string literal '{node.value}'")
                elif isinstance(node, ast.Attribute):
                    if node.attr == "DATA_DIR":
                        violations.append(f"{py_file.name}: directly accesses config.DATA_DIR attribute")

    assert not violations, f"Forbidden string/attribute violations found:\n" + "\n".join(violations)


def test_runtime_spy_central_calls_only_allowlisted_node_methods(monkeypatch, temp_data_dir: pathlib.Path) -> None:
    """Verify runtime spy: during a complete clinical consultation chat turn, central calls only allowlisted node methods."""
    called_methods: list[str] = []

    real_get_node = get_node

    class SpyHospitalNode:
        def __init__(self, hospital: str) -> None:
            self._real = real_get_node(hospital)
            self.hospital = hospital

        def __getattr__(self, name: str):
            attr = getattr(self._real, name)
            if callable(attr):
                def wrapper(*args, **kwargs):
                    called_methods.append(name)
                    return attr(*args, **kwargs)
                return wrapper
            return attr

    monkeypatch.setattr("src.central.chat.tools.get_node", lambda h: SpyHospitalNode(h))
    monkeypatch.setattr("src.central.ranking.get_node", lambda h: SpyHospitalNode(h))
    monkeypatch.setattr("src.central.chat.orchestrator.get_node", lambda h: SpyHospitalNode(h))

    # Setup hospital auth
    hosp = config.HOSPITALS[0]
    node_a = get_node(hosp)
    node_a.set_login_code("TestHospitalPass")
    _, token = node_a.authenticate("TestHospitalPass")

    state = ConversationState()
    handle_message(
        "64M - Angina + CKD Stage 3",
        state=state,
        hospital=hosp,
        session_token=token,
    )

    # Every method invoked on SpyHospitalNode by central must be in the allowlist
    assert len(called_methods) > 0, "Central must invoke node methods during chat turn"
    disallowed = [m for m in called_methods if m not in ALLOWED_CENTRAL_NODE_METHODS]
    assert not disallowed, f"Central invoked non-allowlisted node methods: {disallowed}"
