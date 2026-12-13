"""Hygiene and syntax checker for Python examples and repo scripts.

Scans all tracked ``examples/python/**/*.py`` and ``scripts/*.py`` files offline
(no network calls) and exits non-zero if any file fails:

1. Strict UTF-8 decoding
2. ``ast.parse`` and ``compile`` syntax check
3. AST secret literal scan (hardcoded credentials, keys, tokens)
4. Regex scan for JWTs, private IPs, non-allowlisted URLs, and optional
   ``P21_SCRUB_TERMS`` (comma-separated, case-insensitive)
5. Module docstring and ``if __name__ == "__main__":`` guard presence
   (excluding ``__init__.py``, ``common/*.py``, and ``recipes/runbook_common.py``)

Usage:
    python scripts/check_examples.py
    python scripts/check_examples.py --self-test
"""

from __future__ import annotations

import argparse
import ast
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWLISTED_EXACT_HOSTS = frozenset(
    {
        "example.com",
        "example.org",
        "example.net",
        "schemas.datacontract.org",
        "schemas.microsoft.com",
    }
)
ALLOWLISTED_HOST_SUFFIXES = (".example.com", ".example.org", ".example.net")
ALLOWLISTED_HOST_PATH_PREFIXES = (
    ("github.com", "/mrwuss/p21-api-documentation"),
    ("mrwuss.github.io", "/p21-api-documentation"),
)

JWT_RE = re.compile(
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"
)
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
URL_RE = re.compile(r"https?://[^\s'\"<>`)\]},;]+")

KNOWN_SECRET_VALUE_PATTERNS = (
    ("PEM private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "GitHub token",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    ),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("API secret key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    (
        "hardcoded Bearer token",
        re.compile(r"\bBearer\s+[A-Za-z0-9._-]{20,}\b"),
    ),
)

SECRET_EXACT_NAMES = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "secret",
        "client_secret",
        "api_key",
        "apikey",
        "consumer_key",
        "access_token",
        "auth_token",
        "refresh_token",
        "bearer_token",
        "private_key",
        "signing_key",
        "encryption_key",
        "jwt_secret",
        "token",
    }
)
SECRET_SUFFIXES = (
    "_password",
    "_passwd",
    "_pwd",
    "_secret",
    "_api_key",
    "_apikey",
    "_consumer_key",
    "_private_key",
    "_access_token",
    "_auth_token",
    "_refresh_token",
    "_bearer_token",
)
PLACEHOLDER_PREFIXES = (
    "your-",
    "your_",
    "example",
    "placeholder",
    "changeme",
    "replace",
    "dummy",
    "sample",
)


@dataclass(frozen=True)
class Finding:
    """Single validation failure on a checked file."""

    path: str
    line: int
    message: str

    def format(self) -> str:
        """Render the finding as a single diagnostic line."""
        return f"ERROR  {self.path}:{self.line}: {self.message}"


def _is_secret_name(name: str) -> bool:
    """Return True if an identifier/key name looks like a credential."""
    lower = name.lower()
    return lower in SECRET_EXACT_NAMES or lower.endswith(SECRET_SUFFIXES)


def _is_placeholder_literal(value: str) -> bool:
    """Return True if a string literal is empty or an obvious placeholder."""
    stripped = value.strip()
    if not stripped:
        return True
    if (stripped.startswith("<") and stripped.endswith(">")) or (
        stripped.startswith("${") and stripped.endswith("}")
    ):
        return True
    lower = stripped.lower()
    if lower.startswith(PLACEHOLDER_PREFIXES):
        return True
    return len(set(stripped)) == 1 and stripped[0] in {"x", "X", "*"}


def _is_allowlisted_url(url: str) -> bool:
    """Return True if URL targets an allowlisted example, schema, or repo host."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host in ALLOWLISTED_EXACT_HOSTS or host.endswith(ALLOWLISTED_HOST_SUFFIXES):
        return True
    path_lower = (parsed.path or "").lower()
    return any(
        host == allowed_host
        and (path_lower == prefix.lower() or path_lower.startswith(prefix.lower() + "/"))
        for allowed_host, prefix in ALLOWLISTED_HOST_PATH_PREFIXES
    )


def _is_private_or_reserved_ip(candidate: str) -> bool:
    """Return True if candidate is a valid private, loopback, or link-local IPv4."""
    try:
        ip = ipaddress.IPv4Address(candidate)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def _is_main_guard_exempt(rel_posix: str) -> bool:
    """Return True for library files exempt from the __main__ guard requirement."""
    parts = Path(rel_posix).parts
    name = parts[-1] if parts else ""
    if name == "__init__.py":
        return True
    if "common" in parts[:-1]:
        return True
    return rel_posix.endswith("recipes/runbook_common.py")


def _has_main_guard(tree: ast.Module) -> bool:
    """Return True if tree contains a top-level `if __name__ == '__main__':`."""
    for node in tree.body:
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        test = node.test
        if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            continue
        if len(test.comparators) != 1:
            continue
        left, right = test.left, test.comparators[0]
        if (
            isinstance(left, ast.Name)
            and left.id == "__name__"
            and isinstance(right, ast.Constant)
            and right.value == "__main__"
        ) or (
            isinstance(right, ast.Name)
            and right.id == "__name__"
            and isinstance(left, ast.Constant)
            and left.value == "__main__"
        ):
            return True
    return False


def _target_names(target: ast.AST) -> list[str]:
    """Extract identifier names from an assignment target."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Attribute):
        return [target.attr]
    if isinstance(target, (ast.Tuple, ast.List)):
        names: list[str] = []
        for elt in target.elts:
            names.extend(_target_names(elt))
        return names
    return []


def _scan_ast_secrets(tree: ast.Module, rel_posix: str) -> list[Finding]:
    """Scan an AST for hardcoded secret literals and secret-named assignments."""
    findings: list[Finding] = []

    def check_named_value(name: str, value_node: ast.AST | None, lineno: int) -> None:
        if (
            isinstance(value_node, ast.Constant)
            and isinstance(value_node.value, str)
            and _is_secret_name(name)
            and not _is_placeholder_literal(value_node.value)
        ):
            findings.append(
                Finding(
                    rel_posix,
                    lineno,
                    f"hardcoded string literal assigned to secret identifier {name!r}",
                )
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for label, pattern in KNOWN_SECRET_VALUE_PATTERNS:
                if pattern.search(node.value):
                    findings.append(
                        Finding(
                            rel_posix,
                            getattr(node, "lineno", 1),
                            f"hardcoded {label} literal",
                        )
                    )
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                for name in _target_names(target):
                    check_named_value(name, node.value, node.lineno)
        elif isinstance(node, ast.AnnAssign):
            for name in _target_names(node.target):
                check_named_value(name, node.value, node.lineno)
        elif isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg:
                    check_named_value(kw.arg, kw.value, kw.lineno)
        elif isinstance(node, ast.Dict):
            for key_node, val_node in zip(node.keys, node.values):
                if isinstance(key_node, ast.Constant) and isinstance(
                    key_node.value, str
                ):
                    check_named_value(key_node.value, val_node, key_node.lineno)

    return findings


def _scan_regex_and_scrub(
    source: str, rel_posix: str, scrub_terms: list[str]
) -> list[Finding]:
    """Scan source lines for JWTs, private IPs, disallowed URLs, and scrub terms."""
    findings: list[Finding] = []
    lower_terms = [(term, term.lower()) for term in scrub_terms if term]

    for lineno, line in enumerate(source.splitlines(), start=1):
        if JWT_RE.search(line):
            findings.append(Finding(rel_posix, lineno, "JWT-like token detected"))

        for ip_match in IPV4_RE.finditer(line):
            candidate = ip_match.group(0)
            if _is_private_or_reserved_ip(candidate):
                findings.append(
                    Finding(
                        rel_posix,
                        lineno,
                        f"private or loopback IPv4 address: {candidate}",
                    )
                )

        for url_match in URL_RE.finditer(line):
            url = url_match.group(0).rstrip(".,;:!?)")
            if not _is_allowlisted_url(url):
                findings.append(
                    Finding(rel_posix, lineno, f"non-allowlisted URL: {url}")
                )

        if lower_terms:
            lower_line = line.lower()
            for idx, (_original, lowered) in enumerate(lower_terms):
                if lowered in lower_line:
                    findings.append(
                        Finding(
                            rel_posix,
                            lineno,
                            f"scrub term #{idx + 1} from P21_SCRUB_TERMS found",
                        )
                    )

    return findings


def check_file(
    path: Path, root: Path, scrub_terms: list[str]
) -> list[Finding]:
    """Run all hygiene and syntax checks on a single Python file."""
    try:
        rel_posix = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        rel_posix = path.as_posix()

    try:
        raw = path.read_bytes()
    except OSError as exc:
        return [Finding(rel_posix, 1, f"unable to read file: {exc}")]

    try:
        source = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return [
            Finding(
                rel_posix,
                1,
                f"invalid UTF-8 at byte {exc.start}: {exc.reason}",
            )
        ]

    parse_source = source.removeprefix("\ufeff")
    try:
        tree = ast.parse(parse_source, filename=rel_posix)
        compile(tree, filename=rel_posix, mode="exec")
    except (SyntaxError, ValueError, RecursionError) as exc:
        lineno = getattr(exc, "lineno", None) or 1
        msg = getattr(exc, "msg", None) or str(exc)
        return [
            Finding(
                rel_posix,
                lineno,
                f"syntax error: {msg}",
            )
        ]

    findings: list[Finding] = []
    findings.extend(_scan_ast_secrets(tree, rel_posix))
    findings.extend(_scan_regex_and_scrub(source, rel_posix, scrub_terms))

    if path.name != "__init__.py" and not ast.get_docstring(tree):
        findings.append(Finding(rel_posix, 1, "missing module docstring"))

    if not _is_main_guard_exempt(rel_posix) and not _has_main_guard(tree):
        findings.append(
            Finding(rel_posix, 1, 'missing `if __name__ == "__main__":` guard')
        )

    return findings


def discover_tracked_files(repo_root: Path) -> list[Path]:
    """Return all tracked Python files under examples/python/ and scripts/."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--", "examples/python", "scripts"],
            check=True,
            capture_output=True,
            text=True,
        )
        rel_paths = [
            line.strip()
            for line in proc.stdout.splitlines()
            if line.strip().endswith(".py")
            and (
                line.strip().startswith("examples/python/")
                or (
                    line.strip().startswith("scripts/")
                    and "/" not in line.strip()[len("scripts/") :]
                )
            )
        ]
        return [repo_root / p for p in sorted(rel_paths) if (repo_root / p).is_file()]
    except (OSError, subprocess.CalledProcessError):
        found: list[Path] = []
        examples_dir = repo_root / "examples" / "python"
        scripts_dir = repo_root / "scripts"
        if examples_dir.is_dir():
            found.extend(sorted(examples_dir.rglob("*.py")))
        if scripts_dir.is_dir():
            found.extend(sorted(scripts_dir.glob("*.py")))
        return found


def load_scrub_terms() -> list[str]:
    """Parse comma-separated scrub terms from P21_SCRUB_TERMS."""
    raw = os.environ.get("P21_SCRUB_TERMS", "")
    return [term.strip() for term in raw.split(",") if term.strip()]


def run_scan(repo_root: Path, scrub_terms: list[str]) -> tuple[int, list[Finding]]:
    """Check all tracked Python example and script files under repo_root."""
    files = discover_tracked_files(repo_root)
    findings: list[Finding] = []
    for path in files:
        findings.extend(check_file(path, repo_root, scrub_terms))
    return len(files), findings


def self_test() -> int:
    """Run built-in positive and negative fixture checks in a temporary dir."""
    # Construct negative test literals dynamically so this script's own scan
    # does not trigger on its self-test fixtures.
    jwt_sample = (
        "eyJhbGciOiJIUzI1NiJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0."
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    private_ip_url = "https" + "://10.20." + "30.40/api"
    bad_url = "https" + "://internal.corp.invalid/v1"
    bad_password = "Super" + "Secret99!"
    pem_header = "-----BEGIN " + "RSA PRIVATE KEY-----"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "examples" / "python" / "common").mkdir(parents=True)
        (root / "examples" / "python" / "recipes").mkdir(parents=True)
        (root / "scripts").mkdir(parents=True)

        good_example = root / "examples" / "python" / "good_example.py"
        good_example.write_text(
            '"""Valid example script."""\n\n'
            'BASE = "https://play.example.com"\n'
            'PASSWORD = ""\n\n'
            'def main() -> None:\n'
            '    """Entry point."""\n'
            '    print(BASE)\n\n\n'
            'if __name__ == "__main__":\n'
            "    main()\n",
            encoding="utf-8",
        )

        common_lib = root / "examples" / "python" / "common" / "helper.py"
        common_lib.write_text(
            '"""Shared helper."""\n\n'
            "def ping() -> str:\n"
            '    return "ok"\n',
            encoding="utf-8",
        )

        runbook_lib = root / "examples" / "python" / "recipes" / "runbook_common.py"
        runbook_lib.write_text(
            '"""Runbook helper."""\n\n'
            "def step() -> None:\n"
            "    pass\n",
            encoding="utf-8",
        )

        init_file = root / "examples" / "python" / "recipes" / "__init__.py"
        init_file.write_bytes(b"")

        positive_files = [good_example, common_lib, runbook_lib, init_file]
        positive_findings: list[Finding] = []
        for p in positive_files:
            positive_findings.extend(check_file(p, root, scrub_terms=[]))

        bad_utf8 = root / "scripts" / "bad_utf8.py"
        bad_utf8.write_bytes(b"\xff\xfe\x00")

        bad_syntax = root / "scripts" / "bad_syntax.py"
        bad_syntax.write_text('"""Broken."""\ndef broken(:\n    pass\n', encoding="utf-8")

        bad_secret = root / "scripts" / "bad_secret.py"
        bad_secret.write_text(
            '"""Secret."""\n'
            f'password = "{bad_password}"\n'
            f'KEY = "{pem_header}"\n'
            'if __name__ == "__main__":\n'
            "    pass\n",
            encoding="utf-8",
        )

        bad_net = root / "scripts" / "bad_net.py"
        bad_net.write_text(
            '"""Net."""\n'
            f'JWT = "{jwt_sample}"\n'
            f'IP_URL = "{private_ip_url}"\n'
            f'EXT = "{bad_url}"\n'
            'SCRUB = "AcmeCorpTenant"\n'
            'if __name__ == "__main__":\n'
            "    pass\n",
            encoding="utf-8",
        )

        no_meta = root / "scripts" / "no_meta.py"
        no_meta.write_text("x = 1\n", encoding="utf-8")

        cases: list[tuple[Path, list[str], str]] = [
            (bad_utf8, [], "invalid UTF-8"),
            (bad_syntax, [], "syntax error"),
            (bad_secret, [], "hardcoded"),
            (bad_net, ["AcmeCorp"], "JWT-like"),
            (bad_net, ["AcmeCorp"], "private or loopback IPv4"),
            (bad_net, ["AcmeCorp"], "non-allowlisted URL"),
            (bad_net, ["AcmeCorp"], "P21_SCRUB_TERMS"),
            (no_meta, [], "missing module docstring"),
            (no_meta, [], "__main__"),
        ]

        negative_ok = True
        for path, terms, expected_substr in cases:
            found = check_file(path, root, scrub_terms=terms)
            if not any(expected_substr in f.message for f in found):
                print(
                    f"SELF-TEST FAIL: expected {expected_substr!r} in {path.name}, "
                    f"got {[f.message for f in found]}"
                )
                negative_ok = False

    if positive_findings:
        print("SELF-TEST FAIL: unexpected findings on clean fixtures:")
        for f in positive_findings:
            print(" ", f.format())

    ok = not positive_findings and negative_ok
    print(f"self-test {'PASSED' if ok else 'FAILED'} ({len(cases)} negative cases, {len(positive_files)} positive fixtures)")
    return 0 if ok else 1


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in positive/negative checks and exit",
    )
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    scrub_terms = load_scrub_terms()
    file_count, findings = run_scan(REPO_ROOT, scrub_terms)
    for finding in findings:
        print(finding.format())

    if findings:
        print(f"\nFAILED: {len(findings)} finding(s) across {file_count} file(s)")
        return 1

    print(f"OK -- {file_count} Python file(s) passed all checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
