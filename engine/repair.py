from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import tempfile
from typing import Callable


@dataclass(frozen=True)
class DiagnosticItem:
    component: str
    status: str
    message: str
    repair_action: str | None = None


@dataclass(frozen=True)
class DiagnosticReport:
    items: list[DiagnosticItem]

    @property
    def healthy(self) -> bool:
        return all(item.status == "ok" or item.status == "optional_missing" for item in self.items)

    def to_dict(self) -> dict:
        return {"healthy": self.healthy, "items": [asdict(item) for item in self.items]}


@dataclass(frozen=True)
class RepairReport:
    component: str
    status: str
    message: str
    changed_paths: list[str]


class RepairManager:
    """Non-destructive diagnostics with explicitly injected repair actions."""

    def __init__(self, *, actions: dict[str, Callable[[], RepairReport]] | None = None):
        self.actions = actions or {}

    def diagnose(self) -> DiagnosticReport:
        from engine.first_run import has_whisper_weights, whisper_model_path
        from engine.local_models import OllamaLocalClient

        items: list[DiagnosticItem] = []
        whisper_dir = whisper_model_path()
        items.append(DiagnosticItem(
            component="whisper",
            status="ok" if has_whisper_weights(whisper_dir) else "missing",
            message=f"Local Whisper weights {'verified' if has_whisper_weights(whisper_dir) else 'missing or incomplete'}: {whisper_dir}",
            repair_action="repair_whisper",
        ))
        client = OllamaLocalClient(timeout=2.0)
        try:
            available = client.is_available()
        except Exception:
            available = False
        items.append(DiagnosticItem(
            component="ollama",
            status="ok" if available else "missing",
            message="Local Ollama API is reachable" if available else "Local Ollama API did not respond",
            repair_action="repair_runtime",
        ))
        return DiagnosticReport(items)

    def repair(self, component: str) -> RepairReport:
        action = self.actions.get(component)
        if action is None:
            raise ValueError(f"No safe repair action is configured for {component!r}; diagnose first and preserve existing files")
        report = action()
        if report.component != component:
            raise ValueError("Repair action returned a report for a different component")
        return report

    def repair_whisper(self, mode: str = "resume") -> RepairReport:
        if mode not in {"resume", "verify"}:
            raise ValueError("Whisper repair mode must be 'resume' or 'verify'")
        if mode == "verify":
            item = next(item for item in self.diagnose().items if item.component == "whisper")
            return RepairReport("whisper", item.status, item.message, [])
        action = self.actions.get("whisper")
        if action is None:
            raise ValueError("Whisper repair requires an explicitly configured setup action")
        return action()

    def repair_model(self, model_name: str) -> RepairReport:
        action = self.actions.get(f"model:{model_name}")
        if action is None:
            raise ValueError(f"No repair action is configured for model {model_name!r}")
        return action()

    def repair_runtime(self) -> RepairReport:
        action = self.actions.get("runtime")
        if action is None:
            raise ValueError("No runtime repair action is configured; no files or processes were changed")
        return action()

    def verify_all(self) -> DiagnosticReport:
        return self.diagnose()


def repair_whisper_only(
    progress: Callable[[str, int | None, int | None], None] | None = None,
    *,
    force: bool = False,
) -> RepairReport:
    """Repair only the local Whisper model, staging and validating before replacement.

    Existing model files are left untouched until the staged snapshot has the expected
    files/sizes and faster-whisper can load it. The previous model directory is kept as
    a rollback copy; Ollama models and user projects are never changed.
    """
    from engine.first_run import (
        DiskRequirement,
        _sha256_file,
        _snapshot_download,
        check_disk_space,
        has_whisper_weights,
        load_whisper_from_local,
        whisper_model_path,
        whisper_repository_file_sizes,
    )

    def report(status: str, completed: int | None = None, total: int | None = None) -> None:
        if progress is not None:
            progress(status, completed, total)

    target = whisper_model_path().expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    sizes = whisper_repository_file_sizes()
    total_bytes = sum(int(value) for value in sizes.values())
    if not force and has_whisper_weights(target, expected_sizes=sizes):
        try:
            model = load_whisper_from_local(target)
            del model
            report("Whisper model is already valid; no files changed", total_bytes, total_bytes)
            return RepairReport("whisper", "healthy", f"Verified existing model at {target}", [])
        except Exception:
            # A size-complete but unloadable model is repaired using an isolated stage.
            pass

    check_disk_space([DiskRequirement(target.parent, total_bytes, "staged Whisper model repair")])
    stage = Path(tempfile.mkdtemp(prefix=f".{target.name}.repair-", dir=target.parent))
    backup: Path | None = None
    swapped = False
    try:
        report("Downloading Whisper into a temporary folder", 0, total_bytes)
        _snapshot_download(stage, report=lambda _stage, message, done, size: report(message, done, size), file_sizes=sizes, force_download=force)
        if not has_whisper_weights(stage, expected_sizes=sizes):
            raise RuntimeError("The staged Whisper model is incomplete or has unexpected file sizes")
        model = load_whisper_from_local(stage)
        del model
        hashes = {name: _sha256_file(stage / name) for name in sizes}

        if target.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup = target.with_name(f"{target.name}.backup-{stamp}")
            if backup.exists():
                raise FileExistsError(f"Refusing to overwrite a previous rollback copy: {backup}")
            os.replace(target, backup)
        os.replace(stage, target)
        swapped = True
        # Verify after the atomic switch; restore the prior model if the installed tree
        # differs from the validated stage for any reason.
        if not has_whisper_weights(target, expected_sizes=sizes):
            raise RuntimeError("Whisper files failed post-install verification")
        model = load_whisper_from_local(target)
        del model
        report("Whisper model repaired and loaded successfully", total_bytes, total_bytes)
        changed = [str(target)]
        if backup is not None:
            changed.append(str(backup))
        return RepairReport("whisper", "repaired", f"Whisper verified; rollback copy: {backup or 'not needed'}; SHA-256: {hashes}", changed)
    except Exception as exc:
        if swapped:
            shutil.rmtree(target, ignore_errors=True)
        if backup is not None and backup.exists() and not target.exists():
            os.replace(backup, target)
        raise RuntimeError(f"Whisper-only repair failed; existing model was preserved/restored: {exc}") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
