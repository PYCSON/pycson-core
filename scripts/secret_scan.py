from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
SELF = pathlib.Path(__file__).resolve()


BLOCKED_FILENAMES = {
    ".env",
    "cookie.txt",
    "buff_cookie.txt",
    "credentials.json",
}


CONTENT_RULES = [
    (
        "private_key",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
            re.IGNORECASE,
        ),
    ),
    (
        "authorization_bearer",
        re.compile(
            r"Authorization\s*:\s*Bearer\s+\S+",
            re.IGNORECASE,
        ),
    ),
    (
        "cookie_header",
        re.compile(
            r"Cookie\s*:\s*[^\r\n]+",
            re.IGNORECASE,
        ),
    ),
    (
        "steam_login_secure",
        re.compile(
            r"steamLoginSecure\s*=\s*[^;\s]+",
            re.IGNORECASE,
        ),
    ),
    (
        "session_id",
        re.compile(
            r"""\bsessionid\s*[=:]\s*['"]?[^'"\s;]{8,}""",
            re.IGNORECASE,
        ),
    ),
]


def git_paths(staged: bool) -> list[pathlib.Path]:
    if staged:
        command = [
            "git",
            "diff",
            "--cached",
            "--name-only",
            "--diff-filter=ACMR",
            "-z",
        ]
    else:
        command = [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ]

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        check=True,
    )

    names = result.stdout.decode("utf-8", errors="replace").split("\0")

    return [
        ROOT / name
        for name in names
        if name
    ]


def blocked_filename(path: pathlib.Path) -> bool:
    name = path.name.lower()

    if name in BLOCKED_FILENAMES:
        return True

    if name.startswith(".env."):
        return True

    if (
        name.endswith(".txt")
        and ("_cookie" in name or name.startswith("cookie_"))
    ):
        return True

    if "cookie" in name and name.endswith(".json"):
        return True

    if (
        name.endswith(".json")
        and (
            name.startswith("credentials_")
            or name.startswith("session_")
        )
    ):
        return True

    return False


def read_text(path: pathlib.Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None

    if b"\x00" in raw:
        return None

    if len(raw) > 2_000_000:
        return None

    return raw.decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--staged",
        action="store_true",
        help="scan staged files only",
    )
    args = parser.parse_args()

    findings: list[tuple[str, int, str]] = []

    try:
        paths = git_paths(staged=args.staged)
    except Exception as exc:
        print(
            f"SECRET SCAN ERROR: cannot obtain Git file list: {exc}",
            file=sys.stderr,
        )
        return 2

    for path in paths:
        if not path.exists() or not path.is_file():
            continue

        if path.resolve() == SELF:
            # Avoid the scanner matching its own detection patterns.
            continue

        relative = path.relative_to(ROOT)

        if blocked_filename(path):
            findings.append(
                (str(relative), 0, "blocked_filename")
            )
            continue

        text = read_text(path)

        if text is None:
            continue

        for line_number, line in enumerate(
            text.splitlines(),
            start=1,
        ):
            for rule_name, rule in CONTENT_RULES:
                if rule.search(line):
                    findings.append(
                        (
                            str(relative),
                            line_number,
                            rule_name,
                        )
                    )

    if findings:
        print("SECRET SCAN: BLOCKED")
        for filename, line, rule in findings:
            location = (
                f"{filename}:{line}"
                if line
                else filename
            )
            print(f"  {location}  [{rule}]")

        print(
            "Secret values are intentionally not printed."
        )
        return 1

    print("SECRET SCAN: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
