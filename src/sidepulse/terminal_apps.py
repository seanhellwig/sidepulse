"""Which terminal emulator SidePulse opens sessions in.

Each supported app is driven through AppleScript so the command lands in a
normal login shell that outlives the command, matching what a user would get
by typing it themselves.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

TERMINAL_APPLE = "terminal"
TERMINAL_GHOSTTY = "ghostty"
TERMINAL_APP_CHOICES = (TERMINAL_APPLE, TERMINAL_GHOSTTY)
DEFAULT_TERMINAL_APP = TERMINAL_APPLE
TERMINAL_APP_ENV_VAR = "SIDEPULSE_TERMINAL_APP"

TERMINAL_APP_ALIASES = {
    "apple terminal": TERMINAL_APPLE,
    "macos terminal": TERMINAL_APPLE,
    "terminal": TERMINAL_APPLE,
    "terminal.app": TERMINAL_APPLE,
    "ghostty": TERMINAL_GHOSTTY,
    "ghostty.app": TERMINAL_GHOSTTY,
}


def applescript_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _terminal_script(command: str) -> str:
    return "\n".join(
        [
            'tell application "Terminal"',
            "  activate",
            f"  do script {applescript_quote(command)}",
            "end tell",
        ]
    )


def _ghostty_script(command: str) -> str:
    # `initial input` is typed into the new window's shell, so the shell stays
    # alive after the command exits. Ghostty's `command` property would replace
    # the shell instead and close the window on exit.
    return "\n".join(
        [
            'tell application "Ghostty"',
            "  activate",
            "  new window with configuration "
            f"{{initial input:{applescript_quote(command)} & return}}",
            "end tell",
        ]
    )


@dataclass(frozen=True)
class TerminalApp:
    key: str
    label: str
    bundle_paths: tuple[str, ...]
    script_for_command: Callable[[str], str]
    # Terminal runs a `.command` file when it is opened as a document; Ghostty
    # only opens a shell in that directory, so those scripts have to be run as
    # a command instead.
    runs_command_files: bool


TERMINAL_APPS: dict[str, TerminalApp] = {
    TERMINAL_APPLE: TerminalApp(
        key=TERMINAL_APPLE,
        label="Terminal",
        bundle_paths=(
            "/System/Applications/Utilities/Terminal.app",
            "/Applications/Utilities/Terminal.app",
        ),
        script_for_command=_terminal_script,
        runs_command_files=True,
    ),
    TERMINAL_GHOSTTY: TerminalApp(
        key=TERMINAL_GHOSTTY,
        label="Ghostty",
        bundle_paths=(
            "/Applications/Ghostty.app",
            "~/Applications/Ghostty.app",
        ),
        script_for_command=_ghostty_script,
        runs_command_files=False,
    ),
}


def normalize_terminal_app(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    key = " ".join(value.strip().lower().split())
    if not key:
        return None
    return TERMINAL_APP_ALIASES.get(key)


def terminal_app(key: str | None) -> TerminalApp:
    return TERMINAL_APPS[normalize_terminal_app(key) or DEFAULT_TERMINAL_APP]


def terminal_app_label(key: str | None) -> str:
    return terminal_app(key).label


def terminal_app_bundle_path(key: str | None) -> Path | None:
    for candidate in terminal_app(key).bundle_paths:
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return None


def terminal_app_installed(key: str | None) -> bool:
    return terminal_app_bundle_path(key) is not None


def installed_terminal_apps() -> tuple[str, ...]:
    installed = tuple(key for key in TERMINAL_APP_CHOICES if terminal_app_installed(key))
    return installed or (DEFAULT_TERMINAL_APP,)


def resolve_terminal_app(
    preferred: str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    """Pick the terminal to use: env override, then setting, then default.

    An app that is not installed falls back to the default so a stale setting
    cannot leave sessions with nowhere to open.
    """
    environment = os.environ if env is None else env
    chosen = normalize_terminal_app(environment.get(TERMINAL_APP_ENV_VAR))
    if chosen is None:
        chosen = normalize_terminal_app(preferred)
    if chosen is None or not terminal_app_installed(chosen):
        return DEFAULT_TERMINAL_APP
    return chosen


def terminal_applescript(command: str, app: str | None = None) -> str:
    return terminal_app(resolve_terminal_app(app)).script_for_command(command)


def open_command_in_terminal(command: str, app: str | None = None) -> None:
    subprocess.Popen(
        ["/usr/bin/osascript", "-e", terminal_applescript(command, app)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def open_script_in_terminal(script_path: Path, app: str | None = None) -> None:
    """Run an executable script in the chosen terminal."""
    resolved = resolve_terminal_app(app)
    if terminal_app(resolved).runs_command_files:
        # Pin the app rather than letting LaunchServices pick the `.command`
        # handler: a handler that opens the file without running it (Ghostty
        # does exactly that) would leave setup silently unfinished.
        bundle = terminal_app_bundle_path(resolved)
        argv = ["/usr/bin/open"]
        if bundle is not None:
            argv += ["-a", str(bundle)]
        argv.append(str(script_path))
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    open_command_in_terminal(shlex.quote(str(script_path)), resolved)
