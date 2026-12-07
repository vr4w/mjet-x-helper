from __future__ import annotations

import ast
import base64
import copy
import csv
import ctypes
import difflib
import datetime as dt
import argparse
import fnmatch
import hashlib
import html
import json
import operator
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import unicodedata
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import parse_qs

from color_mixer import ColorMixerWindow
from window_layout import WindowLayout
from update_service import (
    RELEASE_API_URL,
    download_verified_installer,
    is_installable_release,
    load_update_info as load_release_update_info,
)


APP_NAME = "MJET-X Helper"
APP_VERSION = "1.51"
APP_AUTHOR = "AE / Marvin Schöffel"
APP_CONTACT = "ms@graphic-druck.de"
CONFIG_NAME = "helper_config.json"
COLOR_NS = "urn:schemas-colorgate-com:colortable"
PREFERRED_OUTPUT_SUFFIXES = {".info", ".tif", ".tiff", ".bmp", ".tmp", ".log"}

THEME = {
    "window": "#e7e9ec",
    "panel": "#f6f7f8",
    "panel_alt": "#eef1f4",
    "border": "#c8cdd3",
    "text": "#20242a",
    "muted": "#626b75",
    "button": "#d8e1ec",
    "button_active": "#c7d5e5",
    "button_text": "#1d3348",
    "danger": "#d8b7b7",
    "danger_active": "#cca3a3",
    "green": "#2f8f4e",
    "yellow": "#c9901a",
    "red": "#bd3f3f",
    "gray": "#8c939b",
    "entry": "#ffffff",
}


DEFAULT_CONFIG = {
    "nas_root": "Z:\\",
    "color_root": r"Z:\Maschinenfarben",
    "single_color_dir": r"Z:\Maschinenfarben\Einzelfarben",
    "backup_dir": r"Z:\Maschinenfarben\Backup",
    "master_cct": r"Z:\Maschinenfarben\mprint4c-master.cct",
    "colorgate_root": r"C:\ProgramData\ColorGATE Software\Productionserver25",
    "colorgate_ini": r"C:\ProgramData\ColorGATE Software\Productionserver25\Productionserver25.INI",
    "colorgate_cos": r"C:\ProgramData\ColorGATE Software\Productionserver25\Settings\mprint mlabel.cos",
    "colorgate_jobdir": r"C:\ProgramData\ColorGATE Software\Productionserver25\JobDir\mprint mlabel",
    "output_printdata_dir": r"C:\Users\user\Desktop\OUTPUT_PRINTDATA",
    "expected_profiles": [
        "600DPI_S3200-U1",
        "775X600 DPI MJET-X",
        "900X600 DPI MJET-X",
        "1200X600 DPI MJET-X",
    ],
    "expected_master_path": r"Z:\Maschinenfarben\mprint4c-master.cct",
    "color_overview_csv": r"work\MPRINT_Farbuebersicht_daten.csv",
    "legacy_color_overview_csv": r"Z:\MPRINT_Farbuebersicht.csv",
    "color_overview_html": r"Z:\MPRINT_Farbuebersicht.html",
    "color_export_json": r"export\mprint_colors.json",
    "hidden_colors_json": r"config\hidden_colors.json",
    "prepress_notes_json": r"work\prepress_notes.json",
    "color_request_server_enabled": True,
    "color_request_server_host": "0.0.0.0",
    "color_request_server_port": 8765,
    "color_request_submit_url": "",
    "auto_clean_output_printdata": True,
    "output_clean_delay_seconds": 120,
    "output_clean_interval_seconds": 60,
    "always_on_top": True,
    "window_width": 260,
    "update_check_enabled": True,
    "update_check_url": RELEASE_API_URL,
    "known_processes": [
        "Productionserver25.exe",
        "lp2000i.exe",
    ],
    "pdf_reduce_dpi": 3600,
    "pdf_reduce_detect_dpi": 300,
    "pdf_reduce_variants_pt": [0.05, 0.07, 0.1, 0.15],
    "pdf_reduce_code_protect_margin_mm": 3.0,
    "pdf_reduce_abort_if_no_codes_found": True,
    "pdf_reduce_foreground_threshold": 8,
    "pdf_reduce_edge_threshold": 24,
    "pdf_reduce_tile_size": 8,
    "pdf_reduce_tile_density": 0.08,
    "pdf_reduce_component_density": 0.08,
    "pdf_reduce_min_code_size_mm": 5.0,
    "pdf_reduce_max_code_size_mm": 120.0,
    "pdf_reduce_max_code_ratio": 12.0,
    "pdf_reduce_vector_detection": True,
    "pdf_reduce_vector_module_max_pt": 4.0,
    "pdf_reduce_vector_module_cluster_gap_pt": 2.0,
    "pdf_reduce_vector_module_min_count": 20,
    "pdf_reduce_vector_barcode_min_items": 40,
}


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = app_dir()
CONFIG_PATH = APP_DIR / CONFIG_NAME


def user_data_dir() -> Path:
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_NAME / "Data"
        return Path.home() / "AppData" / "Local" / APP_NAME / "Data"
    return APP_DIR / "user_data"


def merge_defaults(config: dict, defaults: dict) -> dict:
    merged = dict(defaults)
    merged.update(config)
    return merged


def load_config() -> dict:
    load_config.created_default = False  # type: ignore[attr-defined]
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        load_config.created_default = True  # type: ignore[attr-defined]
        return dict(DEFAULT_CONFIG)

    try:
        loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        backup_path = CONFIG_PATH.with_suffix(f".broken-{int(time.time())}.json")
        shutil.copy2(CONFIG_PATH, backup_path)
        raise RuntimeError(
            f"Config konnte nicht gelesen werden. Kopie liegt hier: {backup_path}"
        ) from exc

    with_defaults = merge_defaults(loaded, DEFAULT_CONFIG)
    merged = migrate_legacy_mprint_paths(with_defaults)
    if merged != loaded:
        if merged != with_defaults:
            backup_path = CONFIG_PATH.with_name(
                f"{CONFIG_PATH.stem}.before-path-migration-{int(time.time())}{CONFIG_PATH.suffix}"
            )
            shutil.copy2(CONFIG_PATH, backup_path)
        save_config(merged)
    return merged


def migrate_legacy_mprint_paths(config: dict) -> dict:
    legacy_paths = {
        "nas_root": (r"Z:\_MPRINT_4c", "Z:\\"),
        "color_root": (r"Z:\_MPRINT_4c\Maschinenfarben", r"Z:\Maschinenfarben"),
        "single_color_dir": (r"Z:\_MPRINT_4c\Maschinenfarben\Einzelfarben", r"Z:\Maschinenfarben\Einzelfarben"),
        "backup_dir": (r"Z:\_MPRINT_4c\Maschinenfarben\Backup", r"Z:\Maschinenfarben\Backup"),
        "master_cct": (r"Z:\_MPRINT_4c\Maschinenfarben\mprint4c-master.cct", r"Z:\Maschinenfarben\mprint4c-master.cct"),
        "expected_master_path": (r"Z:\_MPRINT_4c\Maschinenfarben\mprint4c-master.cct", r"Z:\Maschinenfarben\mprint4c-master.cct"),
        "legacy_color_overview_csv": (r"Z:\_MPRINT_4c\MPRINT_Farbuebersicht.csv", r"Z:\MPRINT_Farbuebersicht.csv"),
        "color_overview_html": (r"Z:\_MPRINT_4c\MPRINT_Farbuebersicht.html", r"Z:\MPRINT_Farbuebersicht.html"),
    }
    migrated = dict(config)
    for key, (old_path, new_path) in legacy_paths.items():
        current = str(migrated.get(key, "")).strip().replace("/", "\\").rstrip("\\").casefold()
        legacy = old_path.replace("/", "\\").rstrip("\\").casefold()
        if current == legacy:
            migrated[key] = new_path
    return migrated


def save_config(config: dict) -> None:
    CONFIG_PATH.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def default_config_created() -> bool:
    return bool(load_config.created_default)  # type: ignore[attr-defined]


load_config.created_default = False  # type: ignore[attr-defined]


def as_path(value: str | os.PathLike[str]) -> Path:
    return Path(str(value)).expanduser()


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def now_stamp() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def filename_stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def format_pt_value(width_pt: float) -> str:
    return f"{float(width_pt):.2f}".replace(".", ",")


class HelperLogger:
    def __init__(self, config: dict):
        self.config = config
        self.lock = threading.Lock()
        self.lines: list[str] = []
        self.callbacks: list[callable] = []
        self.log_dir = self._choose_log_dir()

    def _choose_log_dir(self) -> Path:
        backup_value = str(self.config.get("backup_dir", ""))
        if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", backup_value):
            preferred = APP_DIR / "helper_logs"
        else:
            preferred = as_path(backup_value) / "helper_logs"
        fallback = APP_DIR / "helper_logs"
        for path in (preferred, fallback):
            try:
                path.mkdir(parents=True, exist_ok=True)
                return path
            except Exception:
                continue
        return fallback

    def add_callback(self, callback: callable) -> None:
        self.callbacks.append(callback)

    def _log_file(self) -> Path:
        today = dt.datetime.now().strftime("%Y-%m-%d")
        return self.log_dir / f"helper_{today}.log"

    def log(self, message: str, level: str = "INFO") -> None:
        line = f"{now_stamp()} [{level}] {message}"
        with self.lock:
            self.lines.append(line)
            self.lines = self.lines[-500:]
            try:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                with self._log_file().open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except Exception:
                pass

        for callback in self.callbacks:
            try:
                callback(line)
            except Exception:
                pass

    def recent_text(self, limit: int = 200) -> str:
        with self.lock:
            return "\n".join(self.lines[-limit:])


@dataclass
class SyncResult:
    severity: str
    message: str
    colors: list[str] = field(default_factory=list)
    profiles: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    master_snippets: list[str] = field(default_factory=list)
    autoreplace_snippets: list[str] = field(default_factory=list)
    master_hits: list[str] = field(default_factory=list)


@dataclass
class CosCheckResult:
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    profiles: list[str] = field(default_factory=list)
    master_snippets: list[str] = field(default_factory=list)
    autoreplace_snippets: list[str] = field(default_factory=list)
    master_hits: list[str] = field(default_factory=list)


@dataclass
class SingleColorCandidate:
    name: str
    entry: ET.Element
    source_file: Path
    mtime: float
    ignored_names: list[str] = field(default_factory=list)
    passthrough: bool = False


@dataclass
class SingleColorIssue:
    path: Path
    digest: str
    kind: str
    file_color: str
    entries: list[str]
    can_rename: bool = False
    can_accept_without_replacement: bool = False


class ColorTableManager:
    def __init__(self, config: dict, logger: HelperLogger):
        self.config = config
        self.logger = logger
        self.overview_lock = threading.RLock()
        self.import_corrections: dict[str, dict[str, str]] = {}
        ET.register_namespace("", COLOR_NS)

    def rebuild_master(self, write_master: bool = True) -> SyncResult:
        with self.overview_lock:
            return self._rebuild_master(write_master)

    def _rebuild_master(self, write_master: bool) -> SyncResult:
        action = "Farbabgleich gestartet" if write_master else "Farbabgleich-Prüfung gestartet"
        self.logger.log(action)
        warnings: list[str] = []
        errors: list[str] = []
        color_names: list[str] = []
        profiles: list[str] = []
        source_files: list[str] = []

        color_root = as_path(self.config["color_root"])
        single_dir = as_path(self.config["single_color_dir"])
        backup_dir = as_path(self.config["backup_dir"])
        master_path = as_path(self.config["master_cct"])

        if not color_root.exists():
            error = f"Maschinenfarben nicht erreichbar: {color_root}"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])
        if not single_dir.exists():
            error = f"Ordner für einzelne Kundenfarben fehlt: {single_dir}"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])

        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            error = f"Backup-Ordner konnte nicht erstellt werden: {backup_dir} ({exc})"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])

        color_files = self._find_color_files(single_dir, master_path)
        source_files = [str(path) for path in color_files]
        self.logger.log(f"Gefundene Einzeldateien: {len(color_files)}")

        if not color_files:
            error = f"Keine .cct/.ct-Dateien in {single_dir} gefunden"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])

        master_entries = self._master_entries_by_name(master_path) if master_path.exists() else {}
        import_corrections: dict[str, dict[str, str]] = {}
        candidates_by_name: dict[str, list[SingleColorCandidate]] = {}
        display_names: dict[str, str] = {}
        extra_entry_files = 0
        passthrough_files = 0

        for color_file in color_files:
            candidate, read_errors, read_warnings = self._single_color_candidate_from_file(color_file)
            for error in read_errors:
                errors.append(error)
                self.logger.log(error, "ERROR")
            for warning in read_warnings:
                warnings.append(warning)
                self.logger.log(warning, "WARNING")
            if candidate is None:
                continue
            if candidate.passthrough:
                passthrough_files += 1
                self.logger.log(f"{color_file.name}: keine Ersatzfarbe gewählt; Originalfarbe bleibt unverändert")
                continue
            if candidate.ignored_names:
                extra_entry_files += 1
                self.logger.log(
                    f"{color_file.name}: verwendet {candidate.name}; ignoriert: {', '.join(candidate.ignored_names)}"
                )
            key = self._normalized_color_key(candidate.name)
            candidates_by_name.setdefault(key, []).append(candidate)
            display_names.setdefault(key, candidate.name)

        if not candidates_by_name and not passthrough_files:
            error = "Keine gültigen Einzel-Farbexports gefunden. Der Master wurde nicht verändert."
            errors.append(error)
            self.logger.log(error, "ERROR")

        unique_entries: list[ET.Element] = []
        color_names: list[str] = []
        automatic_conflicts = 0
        updated_colors: list[str] = []
        for key in sorted(candidates_by_name, key=lambda item: display_names[item].casefold()):
            candidates = sorted(
                candidates_by_name[key],
                key=lambda candidate: (candidate.mtime, candidate.source_file.name.casefold()),
                reverse=True,
            )
            winner = candidates[0]
            if len(candidates) > 1:
                automatic_conflicts += 1
                self.logger.log(
                    "Mehrere Quellen für "
                    f"{winner.name} erkannt. Verwendet wurde die zuletzt geänderte Datei: "
                    f"{winner.source_file.name} ({self._mtime_text(winner.mtime)})",
                    "WARNING",
                )
            entry = copy.deepcopy(winner.entry)
            original_name = self._color_entry_name(entry)
            name = winner.name
            correction = self._detect_import_correction(
                name=name,
                original_name=original_name,
                incoming_entry=entry,
                master_entries=master_entries,
            )
            if correction:
                master_entry = master_entries.get(self._normalized_color_key(name))
                if master_entry is not None:
                    entry = copy.deepcopy(master_entry)
                    warning = self._import_correction_warning_text()
                    if warning not in warnings:
                        warnings.append(warning)
                    import_corrections[self._normalized_color_key(name)] = correction
                    self.logger.log(
                        f"Farbimport-Schutz: {name} aus {winner.source_file.name} korrigiert. "
                        "Bestehende MPRINT-Zuordnung beibehalten.",
                        "WARNING",
                    )
            master_entry = master_entries.get(self._normalized_color_key(name))
            if master_entry is not None and self._entry_signature(master_entry) != self._entry_signature(entry):
                updated_colors.append(name)
                self.logger.log(f"{name} wurde aus {winner.source_file.name} aktualisiert.")
            unique_entries.append(entry)
            color_names.append(name)

        if errors:
            return SyncResult(
                "red",
                "Farbabgleich abgebrochen: XML-/Lesefehler",
                color_names,
                profiles,
                warnings,
                errors,
                source_files,
            )

        if write_master and unique_entries:
            try:
                self._write_master_atomically(master_path, backup_dir, unique_entries)
            except Exception as exc:
                error = f"Master konnte nicht geschrieben werden: {exc}"
                self.logger.log(error, "ERROR")
                return SyncResult(
                    "red",
                    error,
                    color_names,
                    profiles,
                    warnings,
                    errors + [error],
                    source_files,
                )
        elif not write_master:
            self.logger.log("Nur Prüfung: Master wurde nicht geschrieben")
        else:
            self.logger.log("Keine Ersatzfarben erforderlich: bestehender Master bleibt unverändert")

        try:
            self.import_corrections = dict(import_corrections)
            master_names = color_names if write_master and unique_entries else self._master_color_names(master_path)
            overview_warning = self._write_color_overview(color_names, master_names)
            if overview_warning:
                warnings.append(overview_warning)
        except Exception as exc:
            warning = f"Farbübersicht konnte nicht geschrieben werden: {exc}"
            warnings.append(warning)
            self.logger.log(warning, "WARNING")
        finally:
            self.import_corrections = {}

        self.logger.log(f"Übernommene Farben: {len(unique_entries)}")
        if extra_entry_files:
            self.logger.log(
                f"{extra_entry_files} Mehrfarben-Exportdatei(en) automatisch auf Dateiname-Farbe reduziert"
            )
        if passthrough_files:
            self.logger.log(f"{passthrough_files} Datei(en) ohne Ersatzfarbe regulär akzeptiert")
        if automatic_conflicts:
            self.logger.log(f"{automatic_conflicts} mehrdeutige Quellen automatisch nach Änderungsdatum aufgelöst")
        if updated_colors:
            self.logger.log("Aktualisierte Farben: " + ", ".join(updated_colors[:20]))

        if errors:
            return SyncResult(
                "red",
                "Farbabgleich fehlgeschlagen",
                color_names,
                profiles,
                warnings,
                errors,
                source_files,
            )
        operation_done = "Master gebaut" if write_master and unique_entries else "Master geprüft"
        if warnings:
            if import_corrections:
                return SyncResult(
                    "yellow",
                    "Farbänderung erkannt und automatisch korrigiert",
                    color_names,
                    profiles,
                    warnings,
                    errors,
                    source_files,
                )
            return SyncResult(
                "yellow",
                f"{operation_done}, aber Warnungen vorhanden",
                color_names,
                profiles,
                warnings,
                errors,
                source_files,
            )
        success_message = (
            "Master erfolgreich gebaut"
            if write_master and unique_entries
            else "Farbabgleich erfolgreich: keine Ersatzfarbe nötig"
            if write_master
            else "Master-Prüfung erfolgreich"
        )
        success_notes: list[str] = []
        if extra_entry_files:
            success_notes.append(
                "Mehrfarben-Exports wurden automatisch auf die passende Dateiname-Farbe reduziert."
            )
        if automatic_conflicts:
            success_notes.append("Mehrere Quellen wurden nach Änderungsdatum eindeutig aufgelöst.")
        if updated_colors:
            color_list = ", ".join(updated_colors[:10])
            if len(updated_colors) > 10:
                color_list += f" und {len(updated_colors) - 10} weitere"
            success_notes.append(f"Aktualisierte Farben: {color_list}.")
        if success_notes:
            success_message = "Farbabgleich erfolgreich. " + " ".join(success_notes)
        return SyncResult(
            "green",
            success_message,
            color_names,
            profiles,
            warnings,
            errors,
            source_files,
        )

    def check_master_status(self) -> SyncResult:
        self.logger.log("Startprüfung Farbabgleich")
        warnings: list[str] = []
        errors: list[str] = []
        color_names: list[str] = []

        color_root = as_path(self.config["color_root"])
        single_dir = as_path(self.config["single_color_dir"])
        master_path = as_path(self.config["master_cct"])

        if not color_root.exists():
            error = f"Maschinenfarben nicht erreichbar: {color_root}"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])
        if not single_dir.exists():
            error = f"Ordner für einzelne Kundenfarben fehlt: {single_dir}"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error])
        if not master_path.exists():
            warning = "Masterdatei fehlt - Farbabgleich starten"
            self.logger.log(warning, "WARNING")
            return SyncResult("yellow", warning, warnings=[warning])

        color_files = self._find_color_files(single_dir, master_path)
        source_files = [str(path) for path in color_files]
        if not color_files:
            error = f"Keine .cct/.ct-Dateien in {single_dir} gefunden"
            self.logger.log(error, "ERROR")
            return SyncResult("red", error, errors=[error], files=source_files)

        single_signatures: dict[str, str] = {}
        master_entries = self._master_entries_by_name(master_path)
        import_corrections: dict[str, dict[str, str]] = {}
        candidates_by_name: dict[str, list[SingleColorCandidate]] = {}
        display_names: dict[str, str] = {}
        passthrough_files = 0
        for color_file in color_files:
            candidate, read_errors, read_warnings = self._single_color_candidate_from_file(color_file)
            errors.extend(read_errors)
            warnings.extend(read_warnings)
            if candidate is None:
                continue
            if candidate.passthrough:
                passthrough_files += 1
                self.logger.log(f"{color_file.name}: keine Ersatzfarbe gewählt; kein Master-Abgleich nötig")
                continue
            key = self._normalized_color_key(candidate.name)
            candidates_by_name.setdefault(key, []).append(candidate)
            display_names.setdefault(key, candidate.name)

        if not candidates_by_name and not passthrough_files:
            error = "Keine gültigen Einzel-Farbexports gefunden"
            errors.append(error)

        for key in sorted(candidates_by_name, key=lambda item: display_names[item].casefold()):
            candidates = sorted(
                candidates_by_name[key],
                key=lambda candidate: (candidate.mtime, candidate.source_file.name.casefold()),
                reverse=True,
            )
            winner = candidates[0]
            normalized_entry = copy.deepcopy(winner.entry)
            original_name = self._color_entry_name(normalized_entry)
            name = winner.name
            if len(candidates) > 1:
                self.logger.log(
                    "Mehrere Quellen für "
                    f"{name} erkannt. Verwendet wurde die zuletzt geänderte Datei: "
                    f"{winner.source_file.name} ({self._mtime_text(winner.mtime)})",
                    "WARNING",
                )
            correction = self._detect_import_correction(
                name=name,
                original_name=original_name,
                incoming_entry=normalized_entry,
                master_entries=master_entries,
            )
            if correction:
                master_entry = master_entries.get(self._normalized_color_key(name))
                if master_entry is not None:
                    normalized_entry = copy.deepcopy(master_entry)
                    warning = self._import_correction_warning_text()
                    if warning not in warnings:
                        warnings.append(warning)
                    import_corrections[self._normalized_color_key(name)] = correction
                    self.logger.log(
                        f"Farbimport-Schutz: {name} aus {winner.source_file.name} erkannt. "
                        "Bestehende MPRINT-Zuordnung bleibt maßgeblich.",
                        "WARNING",
                    )
            single_signatures[name] = self._entry_signature(normalized_entry)
            color_names.append(name)

        if errors:
            for error in errors:
                self.logger.log(error, "ERROR")
            return SyncResult(
                "red",
                "Startprüfung abgebrochen: XML-/Lesefehler",
                color_names,
                warnings=warnings,
                errors=errors,
                files=source_files,
            )

        master_signatures = self._master_entry_signatures(master_path)
        master_signature_lookup = {
            self._normalized_color_key(name): signature
            for name, signature in master_signatures.items()
        }
        missing_or_changed = [
            name
            for name, signature in single_signatures.items()
            if master_signature_lookup.get(self._normalized_color_key(name)) != signature
        ]

        try:
            self.import_corrections = dict(import_corrections)
            overview_warning = self._write_color_overview(color_names, list(master_signatures.keys()))
            if overview_warning:
                warnings.append(overview_warning)
        except Exception as exc:
            warning = f"Farbübersicht konnte nicht geschrieben werden: {exc}"
            warnings.append(warning)
            self.logger.log(warning, "WARNING")
        finally:
            self.import_corrections = {}

        if missing_or_changed:
            warning = f"{len(missing_or_changed)} Farbe(n) noch nicht in der Masterdatei"
            warnings.insert(0, warning)
            self.logger.log(warning, "WARNING")
            return SyncResult(
                "yellow",
                "Farbabgleich nötig",
                color_names,
                warnings=warnings,
                files=source_files,
            )

        if warnings:
            return SyncResult(
                "yellow",
                "Master aktuell, aber Warnungen vorhanden",
                color_names,
                warnings=warnings,
                files=source_files,
            )

        return SyncResult(
            "green",
            "Master aktuell",
            color_names,
            files=source_files,
        )

    def _find_color_files(self, single_dir: Path, master_path: Path) -> list[Path]:
        files: list[Path] = []
        master_name = master_path.name.lower()
        for path in sorted(single_dir.iterdir(), key=lambda item: item.name.lower()):
            if not path.is_file():
                continue
            name_lower = path.name.lower()
            suffix_lower = path.suffix.lower()
            if suffix_lower not in {".cct", ".ct"}:
                continue
            if name_lower == master_name:
                continue
            if self._is_ignored_file(path):
                continue
            if "backup" in [part.lower() for part in path.parts]:
                continue
            files.append(path)
        return files

    def inspect_single_color_issues(self) -> list[SingleColorIssue]:
        single_dir = as_path(self.config["single_color_dir"])
        master_path = as_path(self.config["master_cct"])
        if not single_dir.is_dir():
            return []  # The regular sync reports missing directories.
        issues: list[SingleColorIssue] = []
        for path in self._find_color_files(single_dir, master_path):
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            file_color = self._target_color_name_from_file(path)
            try:
                root = ET.fromstring(raw)
            except ET.ParseError as exc:
                issues.append(SingleColorIssue(path, digest, "invalid_xml", file_color, [str(exc)]))
                continue
            entries = [entry for entry in root.iter() if local_name(entry.tag) == "ColorEntry"]
            if not entries:
                issues.append(SingleColorIssue(path, digest, "empty", file_color, []))
                continue

            descriptions: list[str] = []
            for entry in entries:
                name = self._clean_color_name(self._color_entry_name(entry))
                color_out = next((part for part in entry.iter() if local_name(part.tag) == "ColorOut"), None)
                model = color_out.get("ColorModel", "unbekannt") if color_out is not None else "fehlt"
                values = self._color_entry_cmyk(entry)
                descriptions.append(
                    f"{name}\n  Ersatz aktiv: {entry.get('ReplacementEnabled', 'unbekannt')}"
                    f" | Farbmodell: {model} | Werte: {values or 'keine'}"
                )

            matching = [entry for entry in entries if self._normalized_color_key(self._color_entry_name(entry)) == self._normalized_color_key(file_color)]
            if len(matching) > 1:
                issues.append(SingleColorIssue(path, digest, "duplicate", file_color, descriptions))
                continue
            if all(self._entry_without_replacement(entry) for entry in entries):
                continue
            inconsistent = [entry for entry in entries if self._replacement_flag_without_values(entry)]
            if matching and not inconsistent:
                continue

            one_entry = len(entries) == 1
            entry_name = self._clean_color_name(self._color_entry_name(entries[0])) if one_entry else ""
            similar = one_entry and self._names_probably_related(file_color, entry_name)
            different_names = self._normalized_color_key(file_color) != self._normalized_color_key(entry_name)
            foreign = not matching and not similar
            kind = "foreign" if foreign else ("missing_replacement" if inconsistent else "mismatch")
            issues.append(SingleColorIssue(
                path, digest, kind, file_color, descriptions,
                can_rename=bool(similar and different_names and entry_name),
                can_accept_without_replacement=bool(one_entry and inconsistent and not foreign),
            ))
        return issues

    def _replacement_flag_without_values(self, entry: ET.Element) -> bool:
        if str(entry.get("ReplacementEnabled", "")).casefold() != "true":
            return False
        color_out = next((part for part in entry.iter() if local_name(part.tag) == "ColorOut"), None)
        if color_out is None:
            return True
        if color_out.get("ColorModel", "").casefold() != "none":
            return False
        return not any(
            local_name(part.tag) == "ComponentValues" and (part.text or "").strip()
            for part in color_out.iter()
        )

    def _names_probably_related(self, file_name: str, entry_name: str) -> bool:
        left = re.findall(r"\w+", unicodedata.normalize("NFC", file_name).casefold())
        right = re.findall(r"\w+", unicodedata.normalize("NFC", entry_name).casefold())
        if not left or not right:
            return False
        if sorted(left) == sorted(right):
            return True
        left_numbers = {word for word in left if word.isdigit()}
        right_numbers = {word for word in right if word.isdigit()}
        if left_numbers and right_numbers and left_numbers != right_numbers:
            return False
        if left[0] == right[0] and len(left[0]) >= 5:
            return True
        if left_numbers != right_numbers:
            return False
        return difflib.SequenceMatcher(None, " ".join(left), " ".join(right)).ratio() >= 0.82

    def resolve_single_color_issue(self, issue: SingleColorIssue, action: str) -> Path:
        current = next((item for item in self.inspect_single_color_issues() if item.path == issue.path), None)
        if current is None or current.digest != issue.digest:
            raise RuntimeError("Die Farbdatei wurde inzwischen verändert. Bitte Farbabgleich erneut starten.")
        if action in {"rename_file", "rename_entry"} and not current.can_rename:
            raise ValueError("Diese Farbnamen sind nicht eindeutig ähnlich. Bitte Datei manuell prüfen.")
        if action == "without_replacement" and not current.can_accept_without_replacement:
            raise ValueError("Die Datei enthält möglicherweise echte Ersatzwerte. Keine automatische Änderung.")

        path = issue.path
        tree = ET.parse(path)
        entry = next((part for part in tree.getroot().iter() if local_name(part.tag) == "ColorEntry"), None)
        if entry is None:
            raise ValueError("Kein Farbeintrag vorhanden.")
        target = path
        if action == "rename_file":
            name = self._clean_color_name(self._color_entry_name(entry))
            if not name or name in {".", ".."} or re.search(r'[<>:"/\\|?*]', name) or name.endswith((" ", ".")):
                raise ValueError("Der enthaltene Farbname ist kein gültiger Dateiname.")
            target = path.with_name(name + path.suffix)
            if any(other.name.casefold() == target.name.casefold() for other in path.parent.iterdir() if other != path):
                raise FileExistsError(f"Eine Datei mit diesem Namen existiert bereits: {target.name}")
        elif action not in {"rename_entry", "without_replacement"}:
            raise ValueError("Unbekannte Korrekturaktion.")

        backup_dir = as_path(self.config["backup_dir"])
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{path.stem}_vor_Korrektur_{dt.datetime.now():%Y%m%d_%H%M%S_%f}{path.suffix}"
        shutil.copy2(path, backup_path)
        self.logger.log(f"Farbdatei vor Korrektur gesichert: {backup_path}")

        if action == "rename_file":
            path.rename(target)
        else:
            if action == "rename_entry":
                entry.set("Name", issue.file_color)
            else:
                entry.set("ReplacementEnabled", "false")
                if not any(local_name(part.tag) == "ColorOut" for part in entry.iter()):
                    ET.SubElement(entry, f"{{{COLOR_NS}}}ColorOut", ColorModel="None")
            fd, temp_name = tempfile.mkstemp(prefix="farbe-korrektur-", suffix=".tmp", dir=str(path.parent))
            os.close(fd)
            temp_path = Path(temp_name)
            try:
                tree.write(temp_path, encoding="utf-8", xml_declaration=True, short_empty_elements=True)
                ET.parse(temp_path)
                os.replace(temp_path, path)
            finally:
                temp_path.unlink(missing_ok=True)
        self.logger.log(f"Farbdatei korrigiert ({action}): {path.name} -> {target.name}")
        return target

    def _single_color_candidate_from_file(
        self,
        color_file: Path,
    ) -> tuple[SingleColorCandidate | None, list[str], list[str]]:
        file_mtime = self._safe_mtime(color_file)
        target_name = self._target_color_name_from_file(color_file)
        errors: list[str] = []
        warnings: list[str] = []
        try:
            tree = ET.parse(color_file)
        except ET.ParseError as exc:
            return None, [f"XML fehlerhaft in {color_file.name}: {exc}"], []
        except Exception as exc:
            return None, [f"Datei konnte nicht gelesen werden: {color_file.name}: {exc}"], []

        entries = [
            copy.deepcopy(elem)
            for elem in tree.getroot().iter()
            if local_name(elem.tag) == "ColorEntry"
        ]
        self.logger.log(f"{color_file.name}: {len(entries)} ColorEntry-Einträge")
        matching: list[ET.Element] = []
        ignored_names: list[str] = []
        target_key = self._normalized_color_key(target_name)
        for entry in entries:
            entry_name = self._clean_color_name(self._color_entry_name(entry))
            if self._normalized_color_key(entry_name) == target_key:
                entry.set("Name", target_name)
                matching.append(entry)
            elif entry_name:
                ignored_names.append(entry_name)

        if entries and all(self._entry_without_replacement(entry) for entry in entries):
            passthrough = not matching
            return (
                SingleColorCandidate(
                    name=target_name,
                    entry=matching[0] if matching else entries[0],
                    source_file=color_file,
                    mtime=file_mtime,
                    passthrough=passthrough,
                ),
                errors,
                warnings,
            )

        if not matching:
            if entries and all(self._entry_without_replacement(entry) for entry in entries):
                return (
                    SingleColorCandidate(
                        name=target_name,
                        entry=entries[0],
                        source_file=color_file,
                        mtime=file_mtime,
                        passthrough=True,
                    ),
                    errors,
                    warnings,
                )
            active_names = [
                self._clean_color_name(self._color_entry_name(entry))
                for entry in entries
                if str(entry.get("ReplacementEnabled", "")).casefold() == "true"
            ]
            if active_names:
                warnings.append(
                    f"{color_file.name}: Ersatzfarbe aktiv, aber enthaltener Farbname "
                    f"'{self._short_text(', '.join(active_names), 100)}' passt nicht zum Dateinamen "
                    f"'{target_name}'. Die Datei wurde nicht übernommen."
                )
            else:
                warnings.append(
                    f"{color_file.name} enthält keinen passenden Farbeintrag '{target_name}'. "
                    "Die Datei wurde nicht übernommen."
                )
            return None, errors, warnings

        if len(matching) > 1:
            warnings.append(
                f"{color_file.name} enthält mehrere passende Farbeinträge '{target_name}'. "
                "Der erste passende Eintrag wurde verwendet."
            )

        return (
            SingleColorCandidate(
                name=target_name,
                entry=matching[0],
                source_file=color_file,
                mtime=file_mtime,
                ignored_names=ignored_names,
            ),
            errors,
            warnings,
        )

    def _entry_without_replacement(self, entry: ET.Element) -> bool:
        if str(entry.get("ReplacementEnabled", "")).casefold() == "false":
            return True
        color_out = next((part for part in entry.iter() if local_name(part.tag) == "ColorOut"), None)
        if color_out is None or color_out.get("ColorModel", "").casefold() == "none":
            return True
        return not any(
            local_name(part.tag) == "ComponentValues" and (part.text or "").strip()
            for part in color_out.iter()
        )

    def _target_color_name_from_file(self, color_file: Path) -> str:
        return self._clean_color_name(unicodedata.normalize("NFC", color_file.stem))

    def _normalized_color_key(self, value: str) -> str:
        normalized = unicodedata.normalize("NFC", self._clean_color_name(value))
        return normalized.casefold()

    def _color_alias_names(self, row: dict[str, str]) -> list[str]:
        raw = str(row.get("color_aliases", "") or "").strip()
        try:
            values = json.loads(raw) if raw else []
        except (TypeError, ValueError):
            values = []
        return [str(value).strip() for value in values if str(value).strip()] if isinstance(values, list) else []

    def _machine_color_base_key(self, value: str) -> str:
        base = re.sub(r"[\s_-]+\d+$", "", self._clean_color_name(value)).strip()
        return self._normalized_color_key(base)

    def _machine_color_version(self, value: str) -> int:
        match = re.search(r"[\s_-]+(\d+)$", self._clean_color_name(value))
        return int(match.group(1)) if match else -1

    def _mtime_text(self, value: float) -> str:
        if not value:
            return "Datum nicht lesbar"
        try:
            return dt.datetime.fromtimestamp(value).strftime("%d.%m.%Y %H:%M")
        except Exception:
            return "Datum nicht lesbar"

    def _is_ignored_file(self, path: Path) -> bool:
        name = path.name
        lower = name.lower()
        if name.startswith(".") or name.startswith("~"):
            return True
        if lower in {".ds_store", "thumbs.db"}:
            return True
        if lower.endswith((".tmp", ".temp", ".bak", ".part", ".crdownload")):
            return True
        if os.name == "nt":
            try:
                attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
                if attrs != -1 and attrs & 0x2:
                    return True
            except Exception:
                pass
        return False

    def _color_entry_name(self, entry: ET.Element) -> str:
        for attr in ("Name", "name", "ColorName", "colorName"):
            value = entry.attrib.get(attr)
            if value:
                return value.strip()

        for child in entry:
            if local_name(child.tag).lower() in {"name", "colorname"} and child.text:
                return child.text.strip()

        content = ET.tostring(entry, encoding="unicode")
        compact = re.sub(r"\s+", " ", content).strip()
        return compact[:80] or f"ColorEntry-{id(entry)}"

    def _entry_signature(self, entry: ET.Element) -> str:
        def normalize(node: ET.Element) -> tuple:
            attrs = tuple(sorted((local_name(key), str(value).strip()) for key, value in node.attrib.items()))
            text = (node.text or "").strip()
            children = tuple(normalize(child) for child in list(node))
            return (local_name(node.tag), attrs, text, children)

        return repr(normalize(entry))

    def _master_entry_signatures(self, master_path: Path) -> dict[str, str]:
        try:
            tree = ET.parse(master_path)
        except Exception as exc:
            self.logger.log(f"Master konnte nicht gelesen werden: {master_path} ({exc})", "ERROR")
            return {}

        signatures: dict[str, str] = {}
        for entry in tree.getroot().iter():
            if local_name(entry.tag) == "ColorEntry":
                signatures[self._color_entry_name(entry)] = self._entry_signature(entry)
        return signatures

    def _master_entries_by_name(self, master_path: Path) -> dict[str, ET.Element]:
        if not master_path.exists():
            return {}
        try:
            tree = ET.parse(master_path)
        except Exception as exc:
            self.logger.log(f"Master konnte für Import-Schutz nicht gelesen werden: {master_path} ({exc})", "WARNING")
            return {}
        entries: dict[str, ET.Element] = {}
        for entry in tree.getroot().iter():
            if local_name(entry.tag) == "ColorEntry":
                name = self._clean_color_name(self._color_entry_name(entry))
                if name:
                    entries[self._normalized_color_key(name)] = copy.deepcopy(entry)
        return entries

    def _detect_import_correction(
        self,
        name: str,
        original_name: str,
        incoming_entry: ET.Element,
        master_entries: dict[str, ET.Element],
    ) -> dict[str, str] | None:
        cleaned_name = self._clean_color_name(name)
        cleaned_original = self._clean_color_name(original_name)
        if not cleaned_name:
            return None
        master_entry = master_entries.get(self._normalized_color_key(cleaned_name))
        if master_entry is None:
            return None
        if not self._is_technical_color_name(cleaned_original):
            return None
        if cleaned_original.casefold() == cleaned_name.casefold():
            return None
        incoming_values = self._entry_cmyk_values(incoming_entry)
        master_values = self._entry_cmyk_values(master_entry)
        if incoming_values is None or master_values is None:
            return None
        if incoming_values == master_values:
            return None
        return {
            "event": "import_correction",
            "timestamp": self._event_timestamp(now_stamp()),
            "user": "MJET Helper",
            "details": (
                "Importabweichung erkannt. Eine technische Farbe wurde versehentlich als "
                "Produktionsfarbe verwendet. Die ursprüngliche MPRINT-Zuordnung wurde beibehalten."
            ),
            "original_name": cleaned_original,
            "target_name": cleaned_name,
            "old_cmyk": self._cmyk_values_text(master_values),
            "incoming_cmyk": self._cmyk_values_text(incoming_values),
        }

    def _is_technical_color_name(self, name: str) -> bool:
        normalized = re.sub(r"[^a-z0-9äöüß]+", "", str(name).casefold())
        return normalized in {
            "eindruckfarbe",
            "eindruckfarbe2",
            "passer",
            "cut",
            "crop",
            "custom",
            "sonderfarbe",
            "technical",
            "hilfsfarbe",
        }

    def _entry_cmyk_values(self, entry: ET.Element) -> tuple[int, int, int, int] | None:
        text = self._color_entry_cmyk(entry)
        values = self._parse_cmyk_values(text)
        if values is None:
            return None
        return (values["c"], values["m"], values["y"], values["k"])

    def _cmyk_values_text(self, values: tuple[int, int, int, int]) -> str:
        return f"C {values[0]} / M {values[1]} / Y {values[2]} / K {values[3]}"

    def _import_correction_warning_text(self) -> str:
        return (
            "⚠️ Farbänderung erkannt\n\n"
            "Eine unplausible Änderung in der Farbtabelle wurde erkannt.\n\n"
            "Der MJET Helper hat die Änderung automatisch korrigiert.\n\n"
            "Die bestätigten Produktionsfarben wurden nicht verändert."
        )

    def _master_color_names(self, master_path: Path) -> list[str]:
        return list(self._master_entry_signatures(master_path).keys())

    def _write_color_overview(self, single_names: list[str], master_names: list[str]) -> str | None:
        with self.overview_lock:
            return self._write_color_overview_locked(single_names, master_names)

    def _write_color_overview_locked(self, single_names: list[str], master_names: list[str]) -> str | None:
        csv_path = self._overview_csv_path()
        html_path = as_path(self.config.get("color_overview_html", ""))
        if not str(html_path):
            return None
        single_info = self._single_color_info()

        existing_rows, existing_fields = self._read_color_overview_with_legacy(csv_path)
        name_column = self._find_name_column(existing_fields) or "Farbbezeichnung"
        generated_fields = [
            "color_id",
            "Farbbezeichnung",
            "Kunde",
            "machine_color_name",
            "color_aliases",
            "Status",
            "Angelegt am",
            "Gedruckt am",
            "Abgeglichen am",
            "CMYK",
            "Einzelfarbe vorhanden",
            "In Masterdatei",
            "Letzter Abgleich",
            "Quelle",
            "created_at",
            "last_printed_at",
            "last_synced_at",
            "legacy_created_at",
            "legacy_printed_at",
            "sk_assignments",
            "printed",
            "printed_at",
            "approved",
            "approved_at",
            "transfer",
            "not_printable",
            "not_printable_at",
            "not_printable_by",
            "not_printable_reason",
            "approval_notification_json",
            "approval_mail_preview",
            "source",
            "machine_values",
            "history_events",
        ]
        extra_fields = [
            field
            for field in existing_fields
            if field and field not in generated_fields and field != name_column
        ]
        fieldnames = generated_fields + extra_fields

        single_lookup = {self._normalized_color_key(name): name for name in single_names}
        master_lookup = {self._normalized_color_key(name): name for name in master_names}
        row_lookup: dict[str, dict[str, str]] = {}
        machine_alias_lookup: dict[str, dict[str, str]] = {}
        alias_base_candidates: dict[str, list[dict[str, str]]] = {}
        machine_sources_by_display: dict[str, set[str]] = {}
        display_names: dict[str, str] = {}

        for row in existing_rows:
            raw_name = (row.get(name_column) or row.get("Farbbezeichnung") or "").strip()
            if not raw_name:
                continue
            key = self._normalized_color_key(raw_name)
            row_lookup.setdefault(key, row)
            display_names.setdefault(key, raw_name)
            machine_name = self._clean_color_name(row.get("machine_color_name", ""))
            aliases = self._color_alias_names(row)
            for alias in aliases:
                machine_alias_lookup.setdefault(self._normalized_color_key(alias), row)
            if machine_name:
                machine_alias_lookup.setdefault(self._normalized_color_key(machine_name), row)
            if (machine_name and self._normalized_color_key(raw_name) != self._normalized_color_key(machine_name)) or aliases:
                machine_alias_lookup.setdefault(key, row)
                base_key = self._machine_color_base_key(raw_name)
                if base_key:
                    alias_base_candidates.setdefault(base_key, []).append(row)
        for base_key, candidates in alias_base_candidates.items():
            unique_candidates = {id(candidate): candidate for candidate in candidates}
            if len(unique_candidates) == 1:
                machine_alias_lookup.setdefault(base_key, next(iter(unique_candidates.values())))

        id_lookup = self._existing_color_ids(existing_rows, name_column)
        next_color_number = self._next_color_id_number_from_values(id_lookup.values())
        for name in single_names + master_names + [info["name"] for info in single_info.values()]:
            key = self._normalized_color_key(name)
            alias_row = machine_alias_lookup.get(key) or machine_alias_lookup.get(self._machine_color_base_key(name))
            if alias_row:
                alias_name = self._clean_color_name(alias_row.get("Farbbezeichnung", ""))
                display_key = self._normalized_color_key(alias_name)
                display_names[display_key] = alias_name
                machine_sources_by_display.setdefault(display_key, set()).add(name)
            else:
                display_names[key] = name

        now_text = now_stamp()
        rows: list[dict[str, str]] = []
        for key in sorted(display_names, key=lambda item: display_names[item].casefold()):
            name = display_names[key]
            existing = row_lookup.get(key, {})
            source_names = machine_sources_by_display.get(key, set())
            if existing:
                source_names.update(
                    alias for alias in self._color_alias_names(existing)
                    if self._normalized_color_key(alias) in single_lookup or self._normalized_color_key(alias) in master_lookup
                )
                primary_source = self._clean_color_name(existing.get("machine_color_name", ""))
                if primary_source and (self._normalized_color_key(primary_source) in single_lookup or self._normalized_color_key(primary_source) in master_lookup):
                    source_names.add(primary_source)
            source_candidates = [candidate for candidate in source_names if
                self._normalized_color_key(candidate) in single_lookup or self._normalized_color_key(candidate) in master_lookup]
            effective_source = max(
                source_candidates,
                key=lambda candidate: (
                    self._machine_color_version(candidate),
                    float(single_info.get(self._normalized_color_key(candidate), {}).get("mtime", "0") or 0),
                    candidate.casefold(),
                ),
                default="",
            )
            source_key = self._normalized_color_key(effective_source) or key
            if not effective_source and key in single_lookup | master_lookup:
                effective_source = (single_lookup | master_lookup)[key]
                source_key = key
            info = single_info.get(source_key, {})
            in_single = source_key in single_lookup or bool(info.get("passthrough"))
            in_master = source_key in master_lookup
            if info.get("passthrough"):
                status = "Originalfarbe ohne Ersatzfarbe"
            elif in_single and in_master:
                status = "MPRINT angepasst / druckbar"
            elif in_single:
                status = "Einzelfarbe vorhanden - Farbabgleich offen"
            elif in_master:
                status = "In Masterdatei - Einzelfarbe fehlt"
            else:
                status = "Noch nicht an MPRINT gedruckt"

            existing_source = existing.get("Quelle", "").strip().casefold()
            was_prepress_row = key in row_lookup and existing_source != "mprint"
            if was_prepress_row and in_single:
                source = "Vorstufe + MPRINT"
            elif in_single or in_master:
                source = "MPRINT"
            else:
                source = "Vorstufe"
            if in_single or in_master:
                technical_source = "MPRINT"
            else:
                technical_source = self._technical_color_source(existing.get("source", "") or source)

            legacy_created_at = (
                existing.get("legacy_created_at", "").strip()
                or existing.get("Angelegt am", "").strip()
                or existing.get("AngelegtAm", "").strip()
            )
            legacy_printed_at = (
                existing.get("legacy_printed_at", "").strip()
                or existing.get("Gedruckt am", "").strip()
                or existing.get("GedrucktAm", "").strip()
            )
            created_at = existing.get("created_at", "").strip()
            if not created_at and not existing:
                created_at = now_text
            last_printed_at = existing.get("last_printed_at", "").strip()
            last_synced_at = now_text
            correction_event = self.import_corrections.get(key)
            cmyk = str(info.get("cmyk", "") or existing.get("CMYK", "")).strip()
            if correction_event and correction_event.get("old_cmyk"):
                cmyk = str(correction_event.get("old_cmyk") or cmyk).strip()
            sk_assignments = self._parse_sk_assignments(existing)
            printed, printed_at, approved, approved_at, transfer = self._color_workflow_from_row(existing, sk_assignments)
            not_printable = self._truthy(existing.get("not_printable", ""))
            not_printable_at = existing.get("not_printable_at", "").strip()
            not_printable_by = existing.get("not_printable_by", "").strip()
            not_printable_reason = existing.get("not_printable_reason", "").strip()
            color_id = existing.get("color_id", "").strip() or id_lookup.get(key, "")
            if not color_id:
                color_id = self._format_color_id(next_color_number)
                next_color_number += 1
            history_events = self._merge_history_events(
                existing.get("history_events", ""),
                printed=printed,
                printed_at=printed_at,
                approved=approved,
                approved_at=approved_at,
                transfer=transfer,
                assignments=sk_assignments,
                not_printable=not_printable,
                not_printable_at=not_printable_at,
                not_printable_by=not_printable_by,
                not_printable_reason=not_printable_reason,
            )
            if correction_event:
                history_events.append(correction_event)
                history_events = self._dedupe_history_events(history_events)
            machine_values = self._machine_values_for_row(
                cmyk,
                technical_source,
                printed=printed,
                approved=approved,
                transfer=transfer,
            )

            output_row = {field: existing.get(field, "") for field in extra_fields}
            machine_color_name = effective_source or self._clean_color_name(existing.get("machine_color_name", ""))
            color_aliases = self._color_alias_names(existing)
            is_alias_family = bool(color_aliases) or (
                bool(machine_color_name)
                and self._normalized_color_key(machine_color_name) != self._normalized_color_key(name)
            ) or len(source_names) > 1
            for alias in (source_names if is_alias_family else ()):
                if all(self._normalized_color_key(alias) != self._normalized_color_key(item) for item in color_aliases):
                    color_aliases.append(alias)
            output_row.update(
                {
                    "color_id": color_id,
                    "Farbbezeichnung": name,
                    "Kunde": existing.get("Kunde", "").strip(),
                    "machine_color_name": machine_color_name,
                    "color_aliases": json.dumps(color_aliases, ensure_ascii=False, separators=(",", ":")),
                    "Status": status,
                    "Angelegt am": created_at,
                    "Gedruckt am": last_printed_at,
                    "Abgeglichen am": last_synced_at,
                    "CMYK": cmyk,
                    "Einzelfarbe vorhanden": "ja" if in_single else "nein",
                    "In Masterdatei": "ja" if in_master else "nein",
                    "Letzter Abgleich": last_synced_at,
                    "Quelle": source,
                    "created_at": created_at,
                    "last_printed_at": last_printed_at,
                    "last_synced_at": last_synced_at,
                    "legacy_created_at": legacy_created_at,
                    "legacy_printed_at": legacy_printed_at,
                    "sk_assignments": self._dump_sk_assignments(sk_assignments),
                    "printed": "ja" if printed else "nein",
                    "printed_at": printed_at,
                    "approved": "ja" if approved else "nein",
                    "approved_at": approved_at,
                    "transfer": self._dump_transfer(transfer),
                    "not_printable": "ja" if not_printable else "nein",
                    "not_printable_at": not_printable_at,
                    "not_printable_by": not_printable_by,
                    "not_printable_reason": not_printable_reason,
                    "approval_notification_json": existing.get("approval_notification_json", ""),
                    "approval_mail_preview": existing.get("approval_mail_preview", ""),
                    "source": technical_source,
                    "machine_values": self._dump_machine_values(machine_values),
                    "history_events": self._dump_history_events(history_events),
                }
            )
            rows.append(output_row)

        with self.overview_lock:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            self._backup_color_overview_before_timestamp_migration(csv_path, existing_fields)
            self._backup_color_overview_before_sk_migration(csv_path, existing_fields)
            self._backup_color_overview_before_transfer_migration(csv_path, existing_fields)
            self._backup_color_overview_before_router_migration(csv_path, existing_fields)
            temp_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
            with temp_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";")
                writer.writeheader()
                writer.writerows(rows)
            regression = self._overview_state_regression(existing_rows, rows, name_column)
            if regression:
                temp_csv.unlink(missing_ok=True)
                self.logger.log(regression, "ERROR")
                return regression
            self._replace_color_overview(temp_csv, csv_path)
            self.logger.log(f"Interne Farbdaten geschrieben: {csv_path}")

            self._write_color_overview_html(html_path, self._visible_overview_rows(rows))
            self._write_color_export(rows)
        return None

    def add_requested_color(self, color_name: str) -> str:
        cleaned = re.sub(r"\s+", " ", color_name).strip()
        if not cleaned:
            return "Bitte eine Farbbezeichnung eintragen."
        if len(cleaned) > 160:
            return "Die Farbbezeichnung ist zu lang."

        csv_path = self._overview_csv_path()
        with self.overview_lock:
            rows, fields = self._read_color_overview_with_legacy(csv_path)
            original_fields = list(fields)
            name_column = self._find_name_column(fields) or "Farbbezeichnung"
            if "Farbbezeichnung" not in fields:
                fields = ["Farbbezeichnung"] + [field for field in fields if field != name_column]
                name_column = "Farbbezeichnung"
            if "Quelle" not in fields:
                fields.append("Quelle")
            for field in (
                "color_id",
                "Kunde",
                "created_at",
                "last_printed_at",
                "last_synced_at",
                "sk_assignments",
                "printed",
                "printed_at",
                "approved",
                "approved_at",
                "transfer",
                "not_printable",
                "not_printable_at",
                "not_printable_by",
                "not_printable_reason",
                "approval_notification_json",
                "approval_mail_preview",
                "source",
                "machine_values",
                "history_events",
            ):
                if field not in fields:
                    fields.append(field)

            existing_keys = {
                (row.get(name_column) or row.get("Farbbezeichnung") or "").strip().casefold()
                for row in rows
            }
            if cleaned.casefold() not in existing_keys:
                created_at = now_stamp()
                color_id = self._format_color_id(self._next_color_id_number(rows))
                rows.append(
                    {
                        "color_id": color_id,
                        "Farbbezeichnung": cleaned,
                        "Kunde": "",
                        "Quelle": "Vorstufe",
                        "created_at": created_at,
                        "last_printed_at": "",
                        "last_synced_at": created_at,
                        "sk_assignments": "[]",
                        "printed": "nein",
                        "printed_at": "",
                        "approved": "nein",
                        "approved_at": "",
                        "transfer": self._dump_transfer(self._empty_transfer()),
                        "not_printable": "nein",
                        "not_printable_at": "",
                        "not_printable_by": "",
                        "not_printable_reason": "",
                        "approval_notification_json": "",
                        "approval_mail_preview": "",
                        "source": "PREPRESS",
                        "machine_values": "[]",
                        "history_events": "[]",
                    }
                )
                csv_path.parent.mkdir(parents=True, exist_ok=True)
                temp_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
                with temp_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, delimiter=";")
                    writer.writeheader()
                    for row in rows:
                        normalized = dict(row)
                        if name_column != "Farbbezeichnung":
                            normalized["Farbbezeichnung"] = row.get(name_column, "")
                        writer.writerow({field: normalized.get(field, "") for field in fields})
                self._replace_color_overview(temp_csv, csv_path)
                self.logger.log(f"Kundenfarbe eingetragen: {cleaned}")
            else:
                return f"Kundenfarbe ist bereits in der Übersicht: {cleaned}"

        self.refresh_color_overview()
        return f"Kundenfarbe eingetragen: {cleaned}"

    def add_sk_assignment(self, color_name: str, sk_number: str) -> dict:
        cleaned_color = self._clean_color_name(color_name)
        cleaned_sk = self._clean_sk_number(sk_number)
        if not cleaned_color:
            return self._api_result(False, "Keine Kundenfarbe übergeben.", 400)
        if not cleaned_sk:
            return self._api_result(False, "Bitte eine SK-Nr. eintragen.", 400)

        def update(row: dict[str, str], assignments: list[dict[str, object]]) -> tuple[bool, str]:
            if any(str(item.get("sk_number", "")).casefold() == cleaned_sk.casefold() for item in assignments):
                return False, f"Diese SK-Nr. ist bei {cleaned_color} bereits eingetragen."
            assignments.append(
                {
                    "sk_number": cleaned_sk,
                    "printed": False,
                    "printed_at": "",
                    "approved": False,
                    "approved_at": "",
                    "template_updated": False,
                    "template_updated_at": "",
                    "portal_informed": False,
                    "transfer_completed": False,
                    "transfer_completed_at": "",
                    "transfer_completed_by": "",
                    "transfer_note": "",
                }
            )
            row["sk_assignments"] = self._dump_sk_assignments(assignments)
            return True, f"{self._sk_label(cleaned_sk)} wurde bei {cleaned_color} hinzugefügt."

        return self._update_sk_assignment(cleaned_color, cleaned_sk, update)

    def mark_sk_printed(self, color_name: str, sk_number: str) -> dict:
        cleaned_color = self._clean_color_name(color_name)
        if not cleaned_color:
            return self._api_result(False, "Keine Kundenfarbe übergeben.", 400)
        return self._update_color_workflow(
            cleaned_color,
            lambda row, assignments: self._set_color_printed(row, assignments),
        )

    def mark_template_updated(
        self,
        color_name: str,
        sk_number: str,
        template_updated: bool = False,
        portal_informed: bool = False,
        completed_by: str = "",
        note: str = "",
    ) -> dict:
        cleaned_color = self._clean_color_name(color_name)
        if not cleaned_color:
            return self._api_result(False, "Keine Kundenfarbe übergeben.", 400)
        if not template_updated and not portal_informed:
            return self._api_result(False, "Bitte mindestens eine Übernahmeart auswählen.", 400)
        cleaned_sk = self._clean_sk_number(sk_number)
        if not cleaned_sk:
            return self._api_result(False, "Bitte eine SK-Nr. auswählen.", 400)
        return self._update_sk_assignment(
            cleaned_color,
            cleaned_sk,
            lambda row, assignments: self._set_sk_transfer(
                row,
                assignments,
                sk_number=cleaned_sk,
                template_updated=template_updated,
                portal_informed=portal_informed,
                completed_by=self._clean_color_name(completed_by),
                note=str(note).strip(),
            ),
        )

    def set_color_not_printable(
        self,
        color_name: str,
        reason: str,
        completed_by: str = "",
    ) -> dict:
        cleaned_color = self._clean_color_name(color_name)
        cleaned_reason = str(reason or "").strip()
        if not cleaned_color:
            return self._api_result(False, "Keine Kundenfarbe übergeben.", 400)
        if not cleaned_reason:
            return self._api_result(False, "Bitte einen Grund eintragen.", 400)
        return self._update_color_workflow(
            cleaned_color,
            lambda row, assignments: self._set_not_printable(row, assignments, cleaned_reason, self._clean_color_name(completed_by)),
        )

    def clear_color_not_printable(self, color_name: str, completed_by: str = "") -> dict:
        cleaned_color = self._clean_color_name(color_name)
        if not cleaned_color:
            return self._api_result(False, "Keine Kundenfarbe übergeben.", 400)
        return self._update_color_workflow(
            cleaned_color,
            lambda row, assignments: self._clear_not_printable(row, assignments, self._clean_color_name(completed_by)),
        )

    def add_prepress_note(
        self,
        title: str,
        text: str,
        customer: str = "",
        color_name: str = "",
        sk_number: str = "",
        created_by: str = "",
    ) -> dict:
        cleaned_title = self._clean_color_name(title)
        cleaned_text = str(text or "").strip()
        if not cleaned_title:
            return self._api_result(False, "Bitte einen Titel eintragen.", 400)
        if not cleaned_text:
            return self._api_result(False, "Bitte eine Information eintragen.", 400)
        notes = self._read_prepress_notes()
        now_text = now_stamp()
        note = {
            "id": self._next_prepress_note_id(notes),
            "title": cleaned_title,
            "text": cleaned_text,
            "customer": self._clean_color_name(customer),
            "color": self._clean_color_name(color_name),
            "sk_number": self._clean_sk_number(sk_number),
            "created_at": now_text,
            "created_by": self._clean_color_name(created_by),
            "status": "offen",
            "completed_at": "",
            "completed_by": "",
            "history": [
                {
                    "event": "prepress_note_created",
                    "timestamp": self._event_timestamp(now_text),
                    "user": self._clean_color_name(created_by),
                }
            ],
        }
        notes.append(note)
        self._write_prepress_notes(notes)
        self.refresh_color_overview()
        result = self._api_result(True, "Vorstufen-Hinweis wurde gespeichert.", 200)
        result["note"] = note
        return result

    def complete_prepress_note(self, note_id: str, completed_by: str = "") -> dict:
        cleaned_id = str(note_id or "").strip()
        if not cleaned_id:
            return self._api_result(False, "Kein Hinweis ausgewählt.", 400)
        notes = self._read_prepress_notes()
        for note in notes:
            if str(note.get("id") or "") != cleaned_id:
                continue
            if str(note.get("status") or "") == "erledigt":
                result = self._api_result(True, "Vorstufen-Hinweis war bereits übernommen.", 200)
                result["note"] = note
                return result
            note["status"] = "erledigt"
            completed_at = now_stamp()
            note["completed_at"] = completed_at
            note["completed_by"] = self._clean_color_name(completed_by)
            history = note.get("history") if isinstance(note.get("history"), list) else []
            history.append(
                {
                    "event": "prepress_note_completed",
                    "timestamp": self._event_timestamp(completed_at),
                    "user": self._clean_color_name(completed_by),
                }
            )
            note["history"] = history
            self._write_prepress_notes(notes)
            self.refresh_color_overview()
            result = self._api_result(True, "Vorstufen-Hinweis wurde als übernommen markiert.", 200)
            result["note"] = note
            return result
        return self._api_result(False, "Vorstufen-Hinweis nicht gefunden.", 404)

    def _cmyk_orders_path(self) -> Path:
        return self._persistent_data_path("cmyk_orders_json", "work/cmyk_orders.json")

    def _read_cmyk_orders(self) -> list[dict[str, object]]:
        path = self._cmyk_orders_path()
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.logger.log(f"CMYK-Aufträge konnten nicht gelesen werden: {exc}", "ERROR")
            raise ValueError("Die gespeicherten CMYK-Aufträge sind beschädigt. Die Datei wurde nicht verändert.") from exc
        if not isinstance(payload, list):
            raise ValueError("Die gespeicherten CMYK-Aufträge haben ein ungültiges Format. Die Datei wurde nicht verändert.")
        orders = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            order = {
                "id": str(item.get("id") or ""),
                "customer": self._clean_color_name(str(item.get("customer") or "")),
                "sk_number": self._clean_sk_number(str(item.get("sk_number") or "")),
                "machine_info": str(item.get("machine_info") or "").strip(),
                "status": str(item.get("status") or "offen"),
                "created_at": str(item.get("created_at") or ""),
                "created_by": str(item.get("created_by") or ""),
                "updated_at": str(item.get("updated_at") or ""),
                "hidden": bool(item.get("hidden", False)),
                "history": item.get("history") if isinstance(item.get("history"), list) else [],
            }
            if order["id"] and order["customer"] and order["sk_number"]:
                if order["status"] not in {"offen", "druckbar", "nicht_druckbar"}:
                    order["status"] = "offen"
                orders.append(order)
        return orders

    def _write_cmyk_orders(self, orders: list[dict[str, object]]) -> None:
        path = self._cmyk_orders_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ValueError("Die vorhandenen CMYK-Aufträge sind beschädigt. Bitte Datei prüfen; es wurde nichts überschrieben.") from exc
            if not isinstance(existing, list):
                raise ValueError("Die vorhandenen CMYK-Aufträge haben ein ungültiges Format. Es wurde nichts überschrieben.")
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps(orders, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp_path, path)

    def add_cmyk_order(
        self,
        customer: str,
        sk_number: str,
        machine_info: str = "",
        created_by: str = "",
    ) -> dict:
        customer = self._clean_color_name(customer)
        sk_number = self._clean_sk_number(sk_number)
        machine_info = str(machine_info or "").strip()
        created_by = self._clean_color_name(created_by)
        if not customer:
            return self._api_result(False, "Bitte einen Kundennamen eintragen.", 400)
        if not sk_number:
            return self._api_result(False, "Bitte eine SK-Nummer eintragen.", 400)
        if len(customer) > 120 or len(sk_number) > 80 or len(machine_info) > 500 or len(created_by) > 80:
            return self._api_result(False, "Eine Eingabe ist zu lang.", 400)
        now = now_stamp()
        with self.overview_lock:
            orders = self._read_cmyk_orders()
            duplicate = next(
                (
                    order for order in orders
                    if str(order.get("customer", "")).casefold() == customer.casefold()
                    and str(order.get("sk_number", "")).casefold() == sk_number.casefold()
                ),
                None,
            )
            if duplicate:
                result = self._api_result(False, f"Diese SK ist bei {customer} bereits eingetragen.", 409)
                result["order"] = duplicate
                return result
            order = {
                "id": uuid.uuid4().hex,
                "customer": customer,
                "sk_number": sk_number,
                "machine_info": machine_info,
                "status": "offen",
                "created_at": now,
                "created_by": created_by,
                "updated_at": now,
                "history": [{"event": "created", "timestamp": now, "user": created_by}],
            }
            orders.append(order)
            self._write_cmyk_orders(orders)
        self.refresh_color_overview()
        result = self._api_result(True, "CMYK-Auftrag wurde eingetragen.")
        result["order"] = order
        return result

    def update_cmyk_order(
        self,
        order_id: str,
        status: str | None = None,
        machine_info: str | None = None,
        changed_by: str = "",
    ) -> dict:
        order_id = str(order_id or "").strip()
        changed_by = self._clean_color_name(changed_by)
        if status is not None and status not in {"offen", "druckbar", "nicht_druckbar"}:
            return self._api_result(False, "Ungültiger Druckstatus.", 400)
        if machine_info is not None:
            machine_info = str(machine_info or "").strip()
            if len(machine_info) > 500:
                return self._api_result(False, "Die Maschineninfo ist zu lang.", 400)
        with self.overview_lock:
            orders = self._read_cmyk_orders()
            order = next((item for item in orders if str(item.get("id")) == order_id), None)
            if order is None:
                return self._api_result(False, "CMYK-Auftrag wurde nicht gefunden.", 404)
            events = []
            if status is not None and status != order.get("status"):
                order["status"] = status
                events.append("status_" + status)
            if machine_info is not None and machine_info != order.get("machine_info"):
                order["machine_info"] = machine_info
                events.append("machine_info_updated")
            if not events:
                result = self._api_result(True, "Es gab keine Änderung.")
                result["order"] = order
                return result
            now = now_stamp()
            order["updated_at"] = now
            history = order.get("history") if isinstance(order.get("history"), list) else []
            history.extend({"event": event, "timestamp": now, "user": changed_by} for event in events)
            order["history"] = history
            self._write_cmyk_orders(orders)
        self.refresh_color_overview()
        result = self._api_result(True, "CMYK-Auftrag wurde aktualisiert.")
        result["order"] = order
        return result

    def set_cmyk_order_hidden(self, order_id: str, hidden: bool, changed_by: str = "") -> dict:
        order_id = str(order_id or "").strip()
        changed_by = self._clean_color_name(changed_by)
        with self.overview_lock:
            orders = self._read_cmyk_orders()
            order = next((item for item in orders if str(item.get("id")) == order_id), None)
            if order is None:
                return self._api_result(False, "CMYK-Auftrag wurde nicht gefunden.", 404)
            if bool(order.get("hidden")) == hidden:
                result = self._api_result(True, "Der CMYK-Auftrag war bereits entsprechend markiert.")
                result["order"] = order
                return result
            now = now_stamp()
            order["hidden"] = hidden
            order["updated_at"] = now
            history = order.get("history") if isinstance(order.get("history"), list) else []
            history.append({"event": "hidden" if hidden else "restored", "timestamp": now, "user": changed_by})
            order["history"] = history
            self._write_cmyk_orders(orders)
        self.refresh_color_overview()
        result = self._api_result(True, "CMYK-Auftrag wurde ausgeblendet." if hidden else "CMYK-Auftrag wurde wiederhergestellt.")
        result["order"] = order
        return result

    def hide_overview_color(self, color_name: str) -> str:
        cleaned = re.sub(r"\s+", " ", color_name).strip()
        if not cleaned:
            return "Keine Farbbezeichnung übergeben."

        hidden_path = self._hidden_colors_path()
        with self.overview_lock:
            hidden = self._read_hidden_colors()
            if any(item.casefold() == cleaned.casefold() for item in hidden):
                return f"Farbe ist bereits ausgeblendet: {cleaned}"
            self._backup_hidden_colors_before_change(hidden_path, hidden)
            hidden.append(cleaned)
            self._write_hidden_colors(hidden)
            self.logger.log(f"Farbe aus Übersicht ausgeblendet: {cleaned}")

        self.refresh_color_overview()
        return f"Farbe ausgeblendet: {cleaned}"

    def rename_overview_color(
        self,
        old_name: str,
        new_name: str,
        customer_name: str | None = None,
        aliases: list[str] | str | None = None,
    ) -> dict:
        old_name = self._clean_color_name(old_name)
        new_name = self._clean_color_name(new_name)
        if not old_name or (customer_name is None and not new_name):
            return self._api_result(False, "Bitte einen Farbnamen eintragen.", 400)
        if customer_name is None:
            new_name = new_name or old_name
        else:
            customer_name = self._clean_color_name(customer_name)
        if not new_name:
            return self._api_result(False, "Bitte einen Farbnamen eintragen.", 400)
        if len(new_name) > 160:
            return self._api_result(False, "Die Farbbezeichnung ist zu lang.", 400)
        if customer_name is not None and len(customer_name) > 160:
            return self._api_result(False, "Der Kundenname ist zu lang.", 400)
        if isinstance(aliases, str):
            aliases = re.split(r"[\r\n;]+", aliases)
        cleaned_aliases: list[str] = []
        for alias in aliases or []:
            cleaned_alias = self._clean_color_name(str(alias))
            if cleaned_alias and len(cleaned_alias) <= 160 and all(
                self._normalized_color_key(cleaned_alias) != self._normalized_color_key(item)
                for item in cleaned_aliases
            ):
                cleaned_aliases.append(cleaned_alias)
        rename_requested = self._normalized_color_key(old_name) != self._normalized_color_key(new_name)
        if not rename_requested:
            new_name = old_name

        csv_path = self._overview_csv_path()
        with self.overview_lock:
            rows, fields = self._read_color_overview_with_legacy(csv_path)
            name_column = self._find_name_column(fields) or "Farbbezeichnung"
            target = next(
                (row for row in rows if self._normalized_color_key(row.get(name_column, "")) == self._normalized_color_key(old_name)),
                None,
            )
            if target is None:
                return self._api_result(False, f"Kundenfarbe nicht gefunden: {old_name}", 404)
            alias_keys = {
                self._normalized_color_key(item)
                for item in [old_name, *cleaned_aliases]
            }
            duplicate_rows = [
                row for row in rows
                if row is not target and self._normalized_color_key(row.get(name_column, "")) in alias_keys
            ]
            name_collisions = [
                row for row in rows
                if row is not target and self._normalized_color_key(row.get(name_column, "")) == self._normalized_color_key(new_name)
            ]
            for collision in name_collisions:
                if collision not in duplicate_rows:
                    duplicate_rows.append(collision)
                    collision_name = self._clean_color_name(collision.get(name_column, ""))
                    if collision_name:
                        cleaned_aliases.append(collision_name)

            backup_dir = csv_path.parent / "Backup"
            backup_dir.mkdir(parents=True, exist_ok=True)
            if csv_path.exists():
                backup_path = backup_dir / f"{csv_path.stem}_vor_bearbeitung_{dt.datetime.now():%Y%m%d_%H%M%S_%f}{csv_path.suffix}"
                shutil.copy2(csv_path, backup_path)
            is_machine_color = (
                self._technical_color_source(target.get("source", "") or target.get("Quelle", "")) != "PREPRESS"
                or self._truthy(target.get("Einzelfarbe vorhanden", ""))
                or self._truthy(target.get("In Masterdatei", ""))
                or bool(self._clean_color_name(target.get("machine_color_name", "")))
            )
            merged_aliases = self._color_alias_names(target)
            for alias in [old_name, self._clean_color_name(target.get("machine_color_name", "")), *cleaned_aliases]:
                if all(self._normalized_color_key(alias) != self._normalized_color_key(item) for item in merged_aliases):
                    merged_aliases.append(alias)
            if is_machine_color and not self._clean_color_name(target.get("machine_color_name", "")):
                target["machine_color_name"] = old_name
            for duplicate in duplicate_rows:
                duplicate_name = self._clean_color_name(duplicate.get(name_column, "") or duplicate.get("Farbbezeichnung", ""))
                for alias in [
                    duplicate_name,
                    self._clean_color_name(duplicate.get("machine_color_name", "")),
                    *self._color_alias_names(duplicate),
                ]:
                    if alias and all(self._normalized_color_key(alias) != self._normalized_color_key(item) for item in merged_aliases):
                        merged_aliases.append(alias)
                self._merge_duplicate_color_data(target, duplicate)
                rows.remove(duplicate)
            if rename_requested:
                target[name_column] = new_name
                target["Farbbezeichnung"] = new_name
            target["color_aliases"] = json.dumps(merged_aliases, ensure_ascii=False, separators=(",", ":"))
            if "color_aliases" not in fields:
                fields.append("color_aliases")
            if "machine_color_name" not in fields:
                fields.append("machine_color_name")
            if customer_name is not None:
                target["Kunde"] = customer_name
                if "Kunde" not in fields:
                    fields.append("Kunde")
            if "Farbbezeichnung" not in fields:
                fields.append("Farbbezeichnung")
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            temp_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
            with temp_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter=";")
                writer.writeheader()
                writer.writerows({field: row.get(field, "") for field in fields} for row in rows)
            self._replace_color_overview(temp_csv, csv_path)
            if rename_requested and customer_name is not None:
                self.logger.log(f"Vorstufenfarbe bearbeitet: {old_name} -> {new_name}; Kunde: {customer_name or '(entfernt)'}")
            elif rename_requested:
                self.logger.log(f"Vorstufenfarbe umbenannt: {old_name} -> {new_name}")
            else:
                self.logger.log(f"Kundenzuordnung geändert: {old_name} -> {customer_name or '(entfernt)'}")

        self.refresh_color_overview()
        if rename_requested:
            message = f"Farbname korrigiert: {new_name}"
        else:
            message = f"Kundenzuordnung gespeichert: {customer_name or 'entfernt'}"
        if duplicate_rows:
            message += f" ({len(duplicate_rows)} Dublette(n) zusammengeführt)"
        result = self._api_result(True, message)
        result["old_name"] = old_name
        result["new_name"] = new_name
        result["merged_duplicates"] = len(duplicate_rows)
        result["aliases"] = merged_aliases
        return result

    def _merge_duplicate_color_data(self, target: dict[str, str], duplicate: dict[str, str]) -> None:
        for field in ("printed", "approved", "not_printable"):
            if self._truthy(duplicate.get(field, "")):
                target[field] = "ja"
        for field in (
            "printed_at", "approved_at", "last_printed_at", "Gedruckt am",
            "not_printable_at", "not_printable_by", "not_printable_reason",
        ):
            if not str(target.get(field, "") or "").strip() and str(duplicate.get(field, "") or "").strip():
                target[field] = duplicate[field]
        if not str(target.get("Kunde", "") or "").strip():
            target["Kunde"] = str(duplicate.get("Kunde", "") or "").strip()

        assignments = self._parse_sk_assignments(target)
        assignment_lookup = {
            self._normalized_color_key(str(item.get("sk_number", ""))): item
            for item in assignments
        }
        for incoming in self._parse_sk_assignments(duplicate):
            sk_key = self._normalized_color_key(str(incoming.get("sk_number", "")))
            current = assignment_lookup.get(sk_key)
            if current is None:
                copied = dict(incoming)
                assignments.append(copied)
                assignment_lookup[sk_key] = copied
                continue
            for field in ("printed", "approved", "template_updated", "portal_informed", "transfer_completed"):
                current[field] = bool(current.get(field)) or bool(incoming.get(field))
            for field in (
                "printed_at", "approved_at", "template_updated_at", "transfer_completed_at",
                "transfer_completed_by", "transfer_note",
            ):
                if not str(current.get(field, "") or "").strip() and str(incoming.get(field, "") or "").strip():
                    current[field] = incoming[field]
        target["sk_assignments"] = self._dump_sk_assignments(assignments)

        events = self._parse_history_events(target.get("history_events", ""))
        events.extend(self._parse_history_events(duplicate.get("history_events", "")))
        duplicate_name = self._clean_color_name(duplicate.get("Farbbezeichnung", ""))
        if duplicate_name:
            events.append({"event": "color_alias_merged", "timestamp": now_stamp(), "user": "", "details": duplicate_name})
        target["history_events"] = self._dump_history_events(self._dedupe_history_events(events))
        transfer = self._aggregate_assignment_transfer(assignments, self._parse_transfer(target.get("transfer", "")))
        target["transfer"] = self._dump_transfer(transfer)

        machine_values = self._parse_machine_values(target.get("machine_values", ""))
        for item in self._parse_machine_values(duplicate.get("machine_values", "")):
            if item not in machine_values:
                machine_values.append(item)
        target["machine_values"] = self._dump_machine_values(machine_values)

    def _update_sk_assignment(self, color_name: str, sk_number: str | None, update: callable) -> dict:
        csv_path = self._overview_csv_path()
        changed = False
        result_message = ""
        result_status = 200
        with self.overview_lock:
            rows, fields = self._read_color_overview_with_legacy(csv_path)
            original_fields = list(fields)
            name_column = self._find_name_column(fields) or "Farbbezeichnung"
            if "Farbbezeichnung" not in fields:
                fields = ["Farbbezeichnung"] + [field for field in fields if field != name_column]
                name_column = "Farbbezeichnung"
            if "sk_assignments" not in fields:
                fields.append("sk_assignments")

            target_row = None
            for row in rows:
                raw_name = self._clean_color_name(row.get(name_column) or row.get("Farbbezeichnung") or "")
                if raw_name.casefold() == color_name.casefold():
                    target_row = row
                    break
            if target_row is None:
                return self._api_result(False, f"Kundenfarbe nicht gefunden: {color_name}", 404)

            assignments = self._parse_sk_assignments(target_row)
            target_row["Farbbezeichnung"] = target_row.get(name_column) or target_row.get("Farbbezeichnung") or color_name
            changed, result_message = update(target_row, assignments)
            if not changed:
                result_status = 409 if sk_number else 400
                return self._api_result(False, result_message, result_status)

            self._backup_color_overview_before_sk_migration(csv_path, original_fields)
            target_row["sk_assignments"] = self._dump_sk_assignments(assignments)
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            temp_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
            with temp_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter=";")
                writer.writeheader()
                for row in rows:
                    normalized = dict(row)
                    if name_column != "Farbbezeichnung":
                        normalized["Farbbezeichnung"] = row.get(name_column, "")
                    writer.writerow({field: normalized.get(field, "") for field in fields})
            self._replace_color_overview(temp_csv, csv_path)

        self.refresh_color_overview()
        return self._api_result(True, result_message, 200)

    def _update_color_workflow(self, color_name: str, update: callable) -> dict:
        csv_path = self._overview_csv_path()
        with self.overview_lock:
            rows, fields = self._read_color_overview_with_legacy(csv_path)
            original_fields = list(fields)
            name_column = self._find_name_column(fields) or "Farbbezeichnung"
            if "Farbbezeichnung" not in fields:
                fields = ["Farbbezeichnung"] + [field for field in fields if field != name_column]
                name_column = "Farbbezeichnung"
            for field in (
                "printed",
                "printed_at",
                "approved",
                "approved_at",
                "transfer",
                "not_printable",
                "not_printable_at",
                "not_printable_by",
                "not_printable_reason",
                "approval_notification_json",
                "approval_mail_preview",
                "history_events",
                "machine_values",
            ):
                if field not in fields:
                    fields.append(field)

            target_row = None
            assignments: list[dict[str, object]] = []
            for row in rows:
                raw_name = self._clean_color_name(row.get(name_column) or row.get("Farbbezeichnung") or "")
                if raw_name.casefold() == color_name.casefold():
                    target_row = row
                    assignments = self._parse_sk_assignments(row)
                    break
            if target_row is None:
                return self._api_result(False, f"Kundenfarbe nicht gefunden: {color_name}", 404)

            target_row["Farbbezeichnung"] = target_row.get(name_column) or target_row.get("Farbbezeichnung") or color_name
            changed, message = update(target_row, assignments)
            if not changed:
                return self._api_result(False, message, 409)

            self._backup_color_overview_before_transfer_migration(csv_path, original_fields)
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            temp_csv = csv_path.with_suffix(csv_path.suffix + ".tmp")
            with temp_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter=";")
                writer.writeheader()
                for row in rows:
                    normalized = dict(row)
                    if name_column != "Farbbezeichnung":
                        normalized["Farbbezeichnung"] = row.get(name_column, "")
                    writer.writerow({field: normalized.get(field, "") for field in fields})
            self._replace_color_overview(temp_csv, csv_path)

        self.refresh_color_overview()
        return self._api_result(True, message, 200)

    def _set_color_printed(
        self,
        row: dict[str, str],
        assignments: list[dict[str, object]],
    ) -> tuple[bool, str]:
        printed, printed_at, _approved, _approved_at, transfer = self._color_workflow_from_row(row, assignments)
        if printed:
            return True, "Farbe ist bereits als gedruckt markiert."
        printed_at = now_stamp()
        row["printed"] = "ja"
        row["printed_at"] = printed_at
        row["last_printed_at"] = printed_at
        row["Gedruckt am"] = printed_at
        row["transfer"] = self._dump_transfer(transfer)
        return True, "Farbe wurde als gedruckt markiert."

    def _set_sk_transfer(
        self,
        row: dict[str, str],
        assignments: list[dict[str, object]],
        sk_number: str,
        template_updated: bool,
        portal_informed: bool,
        completed_by: str,
        note: str,
    ) -> tuple[bool, str]:
        printed, printed_at, _approved, _approved_at, transfer = self._color_workflow_from_row(row, assignments)
        if not printed:
            return False, "Die Farbe muss zuerst als druckbar markiert werden."
        assignment = self._find_sk_assignment(assignments, sk_number)
        if assignment is None:
            return False, f"SK nicht gefunden: {sk_number}"
        completed_at = now_stamp()
        assignment["transfer_completed"] = True
        assignment["template_updated"] = bool(template_updated)
        assignment["portal_informed"] = bool(portal_informed)
        assignment["transfer_completed_at"] = completed_at
        assignment["template_updated_at"] = completed_at if template_updated else ""
        assignment["transfer_completed_by"] = completed_by
        assignment["transfer_note"] = note
        row["printed"] = "ja" if printed else "nein"
        row["printed_at"] = printed_at
        row["sk_assignments"] = self._dump_sk_assignments(assignments)
        row["transfer"] = self._dump_transfer(self._aggregate_assignment_transfer(assignments, transfer))
        return True, f"Übernahme für SK {sk_number} wurde gespeichert."

    def _set_not_printable(
        self,
        row: dict[str, str],
        assignments: list[dict[str, object]],
        reason: str,
        completed_by: str,
    ) -> tuple[bool, str]:
        timestamp = now_stamp()
        row["not_printable"] = "ja"
        row["not_printable_at"] = timestamp
        row["not_printable_by"] = completed_by
        row["not_printable_reason"] = reason
        events = self._parse_history_events(row.get("history_events", ""))
        events.append(
            {
                "event": "not_printable_set",
                "timestamp": self._event_timestamp(timestamp),
                "user": completed_by,
                "details": reason,
            }
        )
        row["history_events"] = self._dump_history_events(events)
        return True, "Farbe wurde als auf MJET nicht druckbar markiert."

    def _clear_not_printable(
        self,
        row: dict[str, str],
        assignments: list[dict[str, object]],
        completed_by: str,
    ) -> tuple[bool, str]:
        if not self._truthy(row.get("not_printable", "")):
            return True, "Farbe war nicht als nicht druckbar markiert."
        timestamp = now_stamp()
        old_reason = row.get("not_printable_reason", "")
        row["not_printable"] = "nein"
        row["not_printable_at"] = ""
        row["not_printable_by"] = ""
        row["not_printable_reason"] = ""
        events = self._parse_history_events(row.get("history_events", ""))
        events.append(
            {
                "event": "not_printable_cleared",
                "timestamp": self._event_timestamp(timestamp),
                "user": completed_by,
                "details": old_reason,
            }
        )
        row["history_events"] = self._dump_history_events(events)
        return True, "Nicht-druckbar-Markierung wurde aufgehoben."

    def _color_workflow_from_row(
        self,
        row: dict[str, str],
        assignments: list[dict[str, object]],
    ) -> tuple[bool, str, bool, str, dict[str, object]]:
        legacy_printed = any(bool(item.get("printed")) for item in assignments)
        legacy_approved = any(bool(item.get("approved")) for item in assignments)
        legacy_transfer = any(bool(item.get("template_updated")) for item in assignments)
        printed = self._truthy(row.get("printed", "")) or legacy_printed
        approved = self._truthy(row.get("approved", "")) or legacy_approved
        printed_at = str(row.get("printed_at", "") or "")
        approved_at = str(row.get("approved_at", "") or "")
        if not printed_at:
            printed_at = self._first_assignment_time(assignments, "printed_at")
        if not approved_at:
            approved_at = self._first_assignment_time(assignments, "approved_at")
        transfer = self._parse_transfer(row.get("transfer", ""))
        has_assignment_transfer_state = any(bool(item.get("_transfer_state_present")) for item in assignments)
        has_completed_assignment = any(bool(self._assignment_transfer(item).get("completed")) for item in assignments)
        if transfer.get("completed") and assignments and not has_assignment_transfer_state and not has_completed_assignment:
            self._apply_legacy_color_transfer_to_assignments(assignments, transfer)
        elif legacy_transfer and not has_assignment_transfer_state:
            legacy = self._empty_transfer()
            legacy["completed"] = True
            legacy["template_updated"] = True
            legacy["portal_informed"] = False
            legacy["completed_at"] = self._first_assignment_time(assignments, "template_updated_at")
            self._apply_legacy_color_transfer_to_assignments(assignments, legacy)
            transfer = legacy
        transfer = self._aggregate_assignment_transfer(assignments, transfer)
        return printed, printed_at, approved, approved_at, transfer

    def _first_assignment_time(self, assignments: list[dict[str, object]], field: str) -> str:
        for item in assignments:
            value = str(item.get(field) or "").strip()
            if value:
                return value
        return ""

    def _empty_transfer(self) -> dict[str, object]:
        return {
            "completed": False,
            "template_updated": False,
            "portal_informed": False,
            "completed_at": "",
            "completed_by": "",
            "note": "",
        }

    def _parse_transfer(self, raw: object) -> dict[str, object]:
        transfer = self._empty_transfer()
        if isinstance(raw, dict):
            data = raw
        else:
            text = str(raw or "").strip()
            if not text:
                return transfer
            try:
                data = json.loads(text)
            except Exception:
                return transfer
        if not isinstance(data, dict):
            return transfer
        transfer["completed"] = bool(data.get("completed"))
        transfer["template_updated"] = bool(data.get("template_updated"))
        transfer["portal_informed"] = bool(data.get("portal_informed"))
        transfer["completed_at"] = str(data.get("completed_at") or "")
        transfer["completed_by"] = str(data.get("completed_by") or "")
        transfer["note"] = str(data.get("note") or "")
        return transfer

    def _dump_transfer(self, transfer: dict[str, object]) -> str:
        normalized = self._parse_transfer(transfer)
        return json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))

    def _truthy(self, value: object) -> bool:
        return str(value).strip().casefold() in {"1", "true", "ja", "yes", "y", "x"}

    def _transfer_method_text(self, transfer: dict[str, object]) -> str:
        template = bool(transfer.get("template_updated"))
        portal = bool(transfer.get("portal_informed"))
        if template and portal:
            return "Vorlage + Portal"
        if template:
            return "Vorlage angepasst"
        if portal:
            return "Portal informiert"
        if transfer.get("completed"):
            return "nicht erfasst"
        return "offen"

    def _apply_legacy_color_transfer_to_assignments(
        self,
        assignments: list[dict[str, object]],
        transfer: dict[str, object],
    ) -> None:
        if not assignments or not transfer.get("completed"):
            return
        for assignment in assignments:
            if assignment.get("transfer_completed"):
                continue
            assignment["transfer_completed"] = True
            assignment["template_updated"] = bool(transfer.get("template_updated"))
            assignment["portal_informed"] = bool(transfer.get("portal_informed"))
            assignment["transfer_completed_at"] = str(transfer.get("completed_at") or "")
            assignment["template_updated_at"] = str(transfer.get("completed_at") or "")
            assignment["transfer_completed_by"] = str(transfer.get("completed_by") or "")
            assignment["transfer_note"] = str(transfer.get("note") or "")

    def _assignment_transfer(self, assignment: dict[str, object]) -> dict[str, object]:
        transfer = self._empty_transfer()
        transfer["completed"] = bool(assignment.get("transfer_completed") or assignment.get("template_updated"))
        transfer["template_updated"] = bool(assignment.get("template_updated"))
        transfer["portal_informed"] = bool(assignment.get("portal_informed"))
        transfer["completed_at"] = str(
            assignment.get("transfer_completed_at") or assignment.get("template_updated_at") or ""
        )
        transfer["completed_by"] = str(assignment.get("transfer_completed_by") or "")
        transfer["note"] = str(assignment.get("transfer_note") or "")
        return transfer

    def _aggregate_assignment_transfer(
        self,
        assignments: list[dict[str, object]],
        fallback: dict[str, object] | None = None,
    ) -> dict[str, object]:
        transfer = self._empty_transfer()
        if not assignments:
            return self._parse_transfer(fallback or transfer)
        completed = [self._assignment_transfer(item) for item in assignments if self._assignment_transfer(item).get("completed")]
        if not completed:
            return transfer
        transfer["completed"] = len(completed) == len(assignments)
        transfer["template_updated"] = any(bool(item.get("template_updated")) for item in completed)
        transfer["portal_informed"] = any(bool(item.get("portal_informed")) for item in completed)
        transfer["completed_at"] = str(completed[-1].get("completed_at") or "")
        transfer["completed_by"] = str(completed[-1].get("completed_by") or "")
        transfer["note"] = str(completed[-1].get("note") or "")
        return transfer

    def _transfer_counts(self, assignments: list[dict[str, object]]) -> tuple[int, int]:
        total = len(assignments)
        completed = sum(1 for item in assignments if self._assignment_transfer(item).get("completed"))
        return completed, total

    def _workflow_history(
        self,
        printed: bool,
        printed_at: str,
        approved: bool,
        approved_at: str,
        assignments: list[dict[str, object]] | None = None,
    ) -> list[str]:
        entries: list[str] = []
        if printed:
            entries.append(f"{printed_at or 'Datum nicht erfasst'} - Gedruckt")
        for assignment in assignments or []:
            transfer = self._assignment_transfer(assignment)
            if not transfer.get("completed"):
                continue
            method = self._transfer_method_text(transfer)
            at = str(transfer.get("completed_at") or "Datum nicht erfasst")
            sk_number = str(assignment.get("sk_number") or "").strip()
            entries.append(f"{at} - {self._sk_label(sk_number)}: {method}")
        return entries

    def _history_event_lines(self, raw: object) -> list[str]:
        labels = {
            "not_printable_set": "Auf MJET nicht druckbar markiert",
            "not_printable_cleared": "Nicht-druckbar-Status aufgehoben",
            "prepress_note_created": "Vorstufen-Hinweis angelegt",
            "prepress_note_completed": "Vorstufen-Hinweis übernommen",
            "color_alias_merged": "Farbbezeichnung zusammengeführt",
            "approval": "Frühere Freigabe",
        }
        lines: list[str] = []
        for event in self._parse_history_events(raw):
            label = labels.get(event.get("event", ""), "")
            if not label:
                continue
            timestamp = event.get("timestamp") or "Datum nicht erfasst"
            user = event.get("user") or ""
            details = event.get("details") or ""
            line = f"{timestamp} - {label}"
            if user:
                line += f" ({user})"
            if details and event.get("event") != "not_printable_set":
                line += f": {details}"
            lines.append(line)
        return lines

    def _format_color_id(self, number: int) -> str:
        return f"CLR-{max(1, int(number)):06d}"

    def _next_color_id_number(self, rows: list[dict[str, str]]) -> int:
        highest = 0
        for row in rows:
            match = re.match(r"^CLR-(\d+)$", str(row.get("color_id", "")).strip(), re.IGNORECASE)
            if match:
                highest = max(highest, int(match.group(1)))
        return highest + 1

    def _next_color_id_number_from_values(self, values: object) -> int:
        highest = 0
        for value in values:
            match = re.match(r"^CLR-(\d+)$", str(value).strip(), re.IGNORECASE)
            if match:
                highest = max(highest, int(match.group(1)))
        return highest + 1

    def _existing_color_ids(self, rows: list[dict[str, str]], name_column: str) -> dict[str, str]:
        ids: dict[str, str] = {}
        used: set[str] = set()
        next_number = self._next_color_id_number(rows)
        for row in rows:
            name = self._clean_color_name(row.get(name_column) or row.get("Farbbezeichnung") or "")
            if not name:
                continue
            color_id = str(row.get("color_id", "")).strip()
            if not re.match(r"^CLR-\d+$", color_id, re.IGNORECASE) or color_id in used:
                color_id = self._format_color_id(next_number)
                next_number += 1
            used.add(color_id)
            ids[name.casefold()] = color_id
        return ids

    def _technical_color_source(self, source_text: str) -> str:
        text = str(source_text or "").strip().upper()
        if text in {"MPRINT", "PANTONE_REFERENCE", "HKS_REFERENCE", "PREPRESS"}:
            return text
        if "PANTONE" in text:
            return "PANTONE_REFERENCE"
        if "HKS" in text:
            return "HKS_REFERENCE"
        if "MPRINT" in text:
            return "MPRINT"
        return "PREPRESS"

    def _parse_cmyk_values(self, cmyk: str) -> dict[str, int] | None:
        parts = re.findall(r"-?\d+(?:[.,]\d+)?", str(cmyk or ""))
        if len(parts) < 4:
            return None
        values = [max(0, min(100, int(round(float(part.replace(",", ".")))))) for part in parts[:4]]
        return {"c": values[0], "m": values[1], "y": values[2], "k": values[3]}

    def _machine_values_for_row(
        self,
        cmyk: str,
        source: str,
        printed: bool,
        approved: bool,
        transfer: dict[str, object],
    ) -> list[dict[str, object]]:
        values = self._parse_cmyk_values(cmyk)
        if source != "MPRINT" or values is None:
            return []
        if printed:
            status = "printed"
        elif transfer.get("completed"):
            status = "transfer_completed"
        else:
            status = "pending"
        return [
            {
                "machine": "MJET_X",
                **values,
                "status": status,
            }
        ]

    def _parse_machine_values(self, raw: object) -> list[dict[str, object]]:
        if isinstance(raw, list):
            data = raw
        else:
            text = str(raw or "").strip()
            if not text:
                return []
            try:
                data = json.loads(text)
            except Exception:
                return []
        values: list[dict[str, object]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            cmyk = {
                "c": self._clamp_percent_value(item.get("c", 0)),
                "m": self._clamp_percent_value(item.get("m", 0)),
                "y": self._clamp_percent_value(item.get("y", 0)),
                "k": self._clamp_percent_value(item.get("k", 0)),
            }
            values.append(
                {
                    "machine": str(item.get("machine") or "MJET_X"),
                    **cmyk,
                    "status": str(item.get("status") or "pending"),
                }
            )
        return values

    def _dump_machine_values(self, values: list[dict[str, object]]) -> str:
        return json.dumps(self._parse_machine_values(values), ensure_ascii=False, separators=(",", ":"))

    def _merge_history_events(
        self,
        raw: object,
        printed: bool,
        printed_at: str,
        approved: bool,
        approved_at: str,
        transfer: dict[str, object],
        assignments: list[dict[str, object]] | None = None,
        not_printable: bool = False,
        not_printable_at: str = "",
        not_printable_by: str = "",
        not_printable_reason: str = "",
    ) -> list[dict[str, str]]:
        events = self._parse_history_events(raw)
        if printed:
            events.append({"event": "printed", "timestamp": self._event_timestamp(printed_at), "user": ""})
        if approved:
            events.append({"event": "approved", "timestamp": self._event_timestamp(approved_at), "user": "Andreas"})
        if not_printable:
            events.append(
                {
                    "event": "not_printable_set",
                    "timestamp": self._event_timestamp(not_printable_at),
                    "user": not_printable_by,
                    "details": not_printable_reason,
                }
            )
        for assignment in assignments or []:
            assignment_transfer = self._assignment_transfer(assignment)
            if not assignment_transfer.get("completed"):
                continue
            completed_at = self._event_timestamp(str(assignment_transfer.get("completed_at") or ""))
            user = str(assignment_transfer.get("completed_by") or "")
            sk_number = str(assignment.get("sk_number") or "")
            details = f"SK {sk_number}".strip()
            if assignment_transfer.get("template_updated"):
                events.append({"event": "template_updated", "timestamp": completed_at, "user": user, "details": details})
            if assignment_transfer.get("portal_informed"):
                events.append({"event": "portal_informed", "timestamp": completed_at, "user": user, "details": details})
        if transfer.get("completed") and not assignments:
            completed_at = self._event_timestamp(str(transfer.get("completed_at") or ""))
            user = str(transfer.get("completed_by") or "")
            if transfer.get("template_updated"):
                events.append({"event": "template_updated", "timestamp": completed_at, "user": user})
            if transfer.get("portal_informed"):
                events.append({"event": "portal_informed", "timestamp": completed_at, "user": user})
        return self._dedupe_history_events(events)

    def _parse_history_events(self, raw: object) -> list[dict[str, str]]:
        if isinstance(raw, list):
            data = raw
        else:
            text = str(raw or "").strip()
            if not text:
                return []
            try:
                data = json.loads(text)
            except Exception:
                return []
        events: list[dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            event = str(item.get("event") or "").strip()
            timestamp = self._event_timestamp(str(item.get("timestamp") or ""))
            if not event:
                continue
            events.append(
                {
                    "event": event,
                    "timestamp": timestamp,
                    "user": str(item.get("user") or ""),
                    "details": str(item.get("details") or ""),
                }
            )
        return events

    def _dedupe_history_events(self, events: list[dict[str, str]]) -> list[dict[str, str]]:
        unique: list[dict[str, str]] = []
        seen: set[tuple[str, str, str, str]] = set()
        for event in events:
            key = (
                event.get("event", ""),
                event.get("timestamp", ""),
                event.get("user", ""),
                event.get("details", ""),
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append(event)
        return unique

    def _dump_history_events(self, events: list[dict[str, str]]) -> str:
        return json.dumps(self._dedupe_history_events(events), ensure_ascii=False, separators=(",", ":"))

    def _event_timestamp(self, value: str) -> str:
        text = str(value or "").strip()
        if not text:
            return ""
        return text.replace(" ", "T", 1)

    def _clamp_percent_value(self, value: object) -> int:
        try:
            number = int(round(float(str(value).replace(",", "."))))
        except Exception:
            number = 0
        return max(0, min(100, number))

    def _parse_sk_assignments(self, row: dict[str, str]) -> list[dict[str, object]]:
        raw = str(row.get("sk_assignments", "") or row.get("SK-Zuordnungen", "")).strip()
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except Exception:
            return []
        if not isinstance(data, list):
            return []
        assignments: list[dict[str, object]] = []
        seen: set[str] = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            sk_number = self._clean_sk_number(str(item.get("sk_number", "")))
            if not sk_number:
                continue
            transfer_state_present = any(
                key in item
                for key in (
                    "transfer_completed",
                    "transfer_completed_at",
                    "transfer_completed_by",
                    "transfer_note",
                    "portal_informed",
                )
            )
            key = sk_number.casefold()
            if key in seen:
                continue
            seen.add(key)
            assignments.append(
                {
                    "sk_number": sk_number,
                    "printed": bool(item.get("printed")),
                    "printed_at": str(item.get("printed_at") or ""),
                    "approved": bool(item.get("approved")),
                    "approved_at": str(item.get("approved_at") or ""),
                    "template_updated": bool(item.get("template_updated")),
                    "template_updated_at": str(item.get("template_updated_at") or ""),
                    "portal_informed": bool(item.get("portal_informed")),
                    "transfer_completed": bool(item.get("transfer_completed") or item.get("template_updated")),
                    "transfer_completed_at": str(
                        item.get("transfer_completed_at") or item.get("template_updated_at") or ""
                    ),
                    "transfer_completed_by": str(item.get("transfer_completed_by") or ""),
                    "transfer_note": str(item.get("transfer_note") or ""),
                    "_transfer_state_present": transfer_state_present,
                }
            )
        return assignments

    def _dump_sk_assignments(self, assignments: list[dict[str, object]]) -> str:
        cleaned: list[dict[str, object]] = []
        for assignment in assignments:
            cleaned.append({key: value for key, value in assignment.items() if not str(key).startswith("_")})
        return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))

    def _find_sk_assignment(
        self,
        assignments: list[dict[str, object]],
        sk_number: str,
    ) -> dict[str, object] | None:
        for assignment in assignments:
            if str(assignment.get("sk_number", "")).casefold() == sk_number.casefold():
                return assignment
        return None

    def _clean_color_name(self, value: str) -> str:
        return re.sub(r"\s+", " ", str(value)).strip()

    def _clean_sk_number(self, value: str) -> str:
        return re.sub(r"\s+", " ", str(value)).strip()

    def _sk_label(self, value: str) -> str:
        cleaned = self._clean_sk_number(value)
        if not cleaned:
            return "SK"
        if cleaned.casefold().startswith("sk"):
            return cleaned
        return f"SK {cleaned}"

    def _short_text(self, value: str, limit: int = 160) -> str:
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 5)].rstrip() + " ..."

    def _api_result(self, ok: bool, message: str, status: int = 200) -> dict:
        return {"ok": ok, "message": message, "status": status}

    def _backup_color_overview_before_timestamp_migration(
        self,
        csv_path: Path,
        existing_fields: list[str],
    ) -> None:
        if not csv_path.exists():
            return
        required_fields = {"created_at", "last_printed_at", "last_synced_at"}
        if required_fields.issubset(set(existing_fields)):
            return
        backup_path = csv_path.with_name(
            f"{csv_path.stem}_backup_vor_timestamp_migration_{filename_stamp()}{csv_path.suffix}"
        )
        try:
            shutil.copy2(csv_path, backup_path)
            self.logger.log(f"Backup vor Zeitstempel-Migration geschrieben: {backup_path}")
        except Exception as exc:
            self.logger.log(f"Backup vor Zeitstempel-Migration fehlgeschlagen: {exc}", "WARN")

    def _backup_color_overview_before_sk_migration(
        self,
        csv_path: Path,
        existing_fields: list[str],
    ) -> None:
        if not csv_path.exists():
            return
        if "sk_assignments" in set(existing_fields):
            return
        backup_path = csv_path.with_name(
            f"{csv_path.stem}_backup_vor_sk_workflow_migration_{filename_stamp()}{csv_path.suffix}"
        )
        try:
            shutil.copy2(csv_path, backup_path)
            self.logger.log(f"Backup vor SK-Workflow-Migration geschrieben: {backup_path}")
        except Exception as exc:
            self.logger.log(f"Backup vor SK-Workflow-Migration fehlgeschlagen: {exc}", "WARN")

    def _backup_color_overview_before_transfer_migration(
        self,
        csv_path: Path,
        existing_fields: list[str],
    ) -> None:
        if not csv_path.exists():
            return
        required = {"printed", "approved", "transfer"}
        if required.issubset(set(existing_fields)):
            return
        backup_path = csv_path.with_name(
            f"{csv_path.stem}_backup_vor_transfer_workflow_migration_{filename_stamp()}{csv_path.suffix}"
        )
        try:
            shutil.copy2(csv_path, backup_path)
            self.logger.log(f"Backup vor Übernahme-Workflow-Migration geschrieben: {backup_path}")
        except Exception as exc:
            self.logger.log(f"Backup vor Übernahme-Workflow-Migration fehlgeschlagen: {exc}", "WARN")

    def _backup_color_overview_before_router_migration(
        self,
        csv_path: Path,
        existing_fields: list[str],
    ) -> None:
        if not csv_path.exists():
            return
        required = {"color_id", "source", "machine_values", "history_events"}
        if required.issubset(set(existing_fields)):
            return
        backup_path = csv_path.with_name(
            f"{csv_path.stem}_backup_vor_router_export_migration_{filename_stamp()}{csv_path.suffix}"
        )
        try:
            shutil.copy2(csv_path, backup_path)
            self.logger.log(f"Backup vor Router-Export-Migration geschrieben: {backup_path}")
        except Exception as exc:
            self.logger.log(f"Backup vor Router-Export-Migration fehlgeschlagen: {exc}", "WARN")

    def _backup_color_overview_before_write(self, csv_path: Path) -> bool:
        if not csv_path.is_file():
            return True
        backup_dir = csv_path.parent / "Backup"
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_path = backup_dir / (
                f"{csv_path.stem}_vor_Aenderung_{dt.datetime.now():%Y%m%d_%H%M%S_%f}{csv_path.suffix}"
            )
            shutil.copy2(csv_path, backup_path)
            backups = sorted(
                backup_dir.glob(f"{csv_path.stem}_vor_Aenderung_*{csv_path.suffix}"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
            for old_backup in backups[50:]:
                old_backup.unlink(missing_ok=True)
            self.logger.log(f"Farbübersicht vor Änderung gesichert: {backup_path}")
            return True
        except Exception as exc:
            self.logger.log(f"Backup der Farbübersicht fehlgeschlagen: {exc}", "WARN")
            return False

    def _archive_color_overview(self, source_path: Path) -> Path:
        backup_value = str(self.config.get("backup_dir", "") or "").strip()
        if not backup_value:
            raise OSError("Für die Farbübersicht ist kein Backup-Ordner eingerichtet.")
        backup_root = as_path(backup_value)
        archive_dir = backup_root / "Farbuebersicht"
        archive_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        archive_path = archive_dir / f"Farbuebersicht_{stamp}.csv"
        temp_path = archive_path.with_suffix(".csv.tmp")
        shutil.copy2(source_path, temp_path)
        os.replace(temp_path, archive_path)
        self.logger.log(f"Dauerhafte Farbübersicht-Sicherung geschrieben: {archive_path}")
        return archive_path

    def _replace_color_overview(self, temp_csv: Path, csv_path: Path) -> None:
        if not self._backup_color_overview_before_write(csv_path):
            temp_csv.unlink(missing_ok=True)
            raise OSError("Sicherheitskopie der Farbübersicht konnte nicht erstellt werden; Daten wurden nicht geändert.")
        try:
            self._archive_color_overview(temp_csv)
        except Exception as exc:
            temp_csv.unlink(missing_ok=True)
            self.logger.log(f"Dauerhafte Farbübersicht-Sicherung fehlgeschlagen: {exc}", "ERROR")
            raise OSError(
                "Die Farbübersicht wurde nicht geändert, weil keine dauerhafte Sicherung "
                "im Maschinen-Backup erstellt werden konnte."
            ) from exc
        os.replace(temp_csv, csv_path)

    def _row_has_saved_workflow_state(self, row: dict[str, str]) -> bool:
        if any(
            self._truthy(row.get(field, ""))
            for field in ("printed", "approved", "not_printable")
        ):
            return True
        if any(
            str(row.get(field, "") or "").strip()
            for field in (
                "printed_at",
                "approved_at",
                "not_printable_at",
                "not_printable_by",
                "not_printable_reason",
                "Gedruckt am",
                "legacy_printed_at",
            )
        ):
            return True
        if self._parse_sk_assignments(row) or self._parse_history_events(row.get("history_events", "")):
            return True
        transfer = self._parse_transfer(row.get("transfer", ""))
        if any(bool(transfer.get(field)) for field in ("completed", "template_updated", "portal_informed")):
            return True
        return any(
            item.get("status") in {"printed", "approved", "transfer_completed"}
            for item in self._parse_machine_values(row.get("machine_values", ""))
        )

    def _workflow_state_regression(
        self,
        old_row: dict[str, str],
        new_row: dict[str, str],
    ) -> str | None:
        for field in ("printed", "approved", "not_printable"):
            if self._truthy(old_row.get(field, "")) and not self._truthy(new_row.get(field, "")):
                return f"Farbübersicht geschützt: Status '{field}' würde für {old_row.get('Farbbezeichnung', '')} verloren gehen."
        for field in ("printed_at", "approved_at", "not_printable_at", "not_printable_reason"):
            if str(old_row.get(field, "") or "").strip() and not str(new_row.get(field, "") or "").strip():
                return f"Farbübersicht geschützt: gespeicherte Angaben '{field}' würden für {old_row.get('Farbbezeichnung', '')} verloren gehen."

        new_assignments = {
            str(item.get("sk_number", "")).casefold(): item
            for item in self._parse_sk_assignments(new_row)
        }
        for old_assignment in self._parse_sk_assignments(old_row):
            sk_key = str(old_assignment.get("sk_number", "")).casefold()
            new_assignment = new_assignments.get(sk_key)
            if new_assignment is None:
                return f"Farbübersicht geschützt: SK {old_assignment.get('sk_number', '')} würde für {old_row.get('Farbbezeichnung', '')} verloren gehen."
            if self._assignment_transfer(old_assignment).get("completed") and not self._assignment_transfer(new_assignment).get("completed"):
                return f"Farbübersicht geschützt: erledigte Übernahme für SK {old_assignment.get('sk_number', '')} würde verloren gehen."

        old_events = {
            (event.get("event"), event.get("timestamp"), event.get("user"), event.get("details"))
            for event in self._parse_history_events(old_row.get("history_events", ""))
        }
        new_events = {
            (event.get("event"), event.get("timestamp"), event.get("user"), event.get("details"))
            for event in self._parse_history_events(new_row.get("history_events", ""))
        }
        if not old_events.issubset(new_events):
            return f"Farbübersicht geschützt: Historieneinträge würden für {old_row.get('Farbbezeichnung', '')} verloren gehen."
        return None

    def _overview_state_regression(
        self,
        old_rows: list[dict[str, str]],
        new_rows: list[dict[str, str]],
        old_name_column: str,
    ) -> str | None:
        new_by_name = {
            self._normalized_color_key(row.get("Farbbezeichnung", "")): row
            for row in new_rows
        }
        new_by_id = {
            str(row.get("color_id", "")).strip().casefold(): row
            for row in new_rows
            if str(row.get("color_id", "")).strip()
        }
        for row in new_rows:
            for alias in self._color_alias_names(row):
                new_by_name.setdefault(self._normalized_color_key(alias), row)
        for old_row in old_rows:
            if not self._row_has_saved_workflow_state(old_row):
                continue
            name = str(old_row.get(old_name_column) or old_row.get("Farbbezeichnung") or "")
            new_row = new_by_name.get(self._normalized_color_key(name))
            if new_row is None:
                new_row = new_by_id.get(str(old_row.get("color_id", "")).strip().casefold())
            if new_row is None:
                return f"Farbübersicht geschützt: Farbe '{name}' mit gespeicherten Statusdaten würde entfernt."
            regression = self._workflow_state_regression(old_row, new_row)
            if regression:
                return regression
        return None

    def refresh_color_overview(self) -> str | None:
        single_names = self._single_color_names()
        master_path = as_path(self.config["master_cct"])
        master_names = self._master_color_names(master_path) if master_path.exists() else []
        return self._write_color_overview(single_names, master_names)

    def _single_color_names(self) -> list[str]:
        return [info["name"] for info in self._single_color_info().values()]

    def _single_color_info(self) -> dict[str, dict[str, str]]:
        single_dir = as_path(self.config["single_color_dir"])
        master_path = as_path(self.config["master_cct"])
        if not single_dir.exists():
            return {}

        info_by_key: dict[str, dict[str, str]] = {}
        for color_file in self._find_color_files(single_dir, master_path):
            candidate, _errors, _warnings = self._single_color_candidate_from_file(color_file)
            if candidate is None:
                continue
            key = self._normalized_color_key(candidate.name)
            existing = info_by_key.get(key)
            if existing and float(existing.get("mtime", "0") or 0) > candidate.mtime:
                continue
            info_by_key[key] = {
                "name": candidate.name,
                "cmyk": "" if candidate.passthrough else self._color_entry_cmyk(candidate.entry),
                "mtime": str(candidate.mtime),
                "source_file": candidate.source_file.name,
                "passthrough": candidate.passthrough or self._entry_without_replacement(candidate.entry),
            }
        return info_by_key

    def _color_entry_cmyk(self, entry: ET.Element) -> str:
        color_out = None
        for elem in entry.iter():
            if local_name(elem.tag) == "ColorOut":
                color_out = elem
                break
        if color_out is None:
            return ""

        values_text = ""
        for elem in color_out.iter():
            if local_name(elem.tag) == "ComponentValues" and elem.text:
                values_text = elem.text.strip()
                break
        if not values_text:
            return ""

        parts = re.findall(r"-?\d+(?:[.,]\d+)?", values_text)
        if len(parts) < 4:
            return re.sub(r"\s+", " ", values_text)
        c, m, y, k = [part.replace(".", ",") for part in parts[:4]]
        return f"C {c} / M {m} / Y {y} / K {k}"

    def _overview_csv_path(self) -> Path:
        return self._persistent_data_path(
            "color_overview_csv", "work/MPRINT_Farbuebersicht_daten.csv"
        )

    def _persistent_data_path(self, key: str, default_relative: str) -> Path:
        configured = str(self.config.get(key, "") or default_relative).strip()
        path = Path(configured)
        if path.is_absolute() or re.match(r"^[A-Za-z]:[\\/]", configured):
            return path

        persistent_path = user_data_dir() / path
        legacy_path = APP_DIR / path
        if not persistent_path.exists() and legacy_path.is_file():
            try:
                persistent_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(legacy_path, persistent_path)
                self.logger.log(f"Lokale Arbeitsdaten übernommen: {legacy_path} -> {persistent_path}")
            except Exception as exc:
                self.logger.log(f"Arbeitsdaten konnten nicht übernommen werden: {exc}", "WARN")
                return legacy_path
        return persistent_path

    def _read_color_overview_with_legacy(self, csv_path: Path) -> tuple[list[dict[str, str]], list[str]]:
        rows, fields = self._read_color_overview(csv_path)
        legacy_paths: list[Path] = []
        backup_root = as_path(self.config.get("backup_dir", ""))
        archive_dir = backup_root / "Farbuebersicht"
        if archive_dir.is_dir():
            legacy_paths.extend(
                sorted(
                    archive_dir.glob("Farbuebersicht_*.csv"),
                    key=lambda path: path.stat().st_mtime,
                    reverse=True,
                )
            )
        configured_csv = str(self.config.get("color_overview_csv", "") or "").strip()
        if configured_csv:
            install_path = Path(configured_csv)
            if not install_path.is_absolute() and not re.match(r"^[A-Za-z]:[\\/]", configured_csv):
                install_path = APP_DIR / configured_csv
            legacy_paths.append(install_path)
        legacy_value = str(self.config.get("legacy_color_overview_csv", "")).strip()
        if legacy_value:
            legacy_paths.append(Path(legacy_value))

        unique_legacy_paths: list[Path] = []
        current_resolved = csv_path.resolve(strict=False)
        seen_paths = {current_resolved}
        for path in legacy_paths:
            resolved = path.resolve(strict=False)
            if resolved not in seen_paths:
                seen_paths.add(resolved)
                unique_legacy_paths.append(path)

        legacy_sources: list[tuple[Path, list[dict[str, str]], list[str]]] = []
        for path in unique_legacy_paths:
            legacy_rows, legacy_fields = self._read_color_overview(path)
            if legacy_rows:
                legacy_sources.append((path, legacy_rows, legacy_fields))

        if not rows:
            for path, legacy_rows, legacy_fields in legacy_sources:
                self.logger.log(f"Alte Farbübersichtsdaten werden übernommen: {path}")
                return legacy_rows, legacy_fields
            return rows, fields

        # Recover from a freshly-created overview when the old install still has
        # workflow data. Never replace a current row that already has history.
        current_has_state = any(self._row_has_saved_workflow_state(row) for row in rows)
        legacy_has_state = any(
            self._row_has_saved_workflow_state(row)
            for _path, legacy_rows, _legacy_fields in legacy_sources
            for row in legacy_rows
        )
        recovering_reset = not current_has_state and legacy_has_state
        merged = 0
        legacy_workflow_fields = {
            "color_id",
            "printed",
            "printed_at",
            "last_printed_at",
            "Gedruckt am",
            "legacy_printed_at",
            "approved",
            "approved_at",
            "sk_assignments",
            "SK-Zuordnungen",
            "transfer",
            "not_printable",
            "not_printable_at",
            "not_printable_by",
            "not_printable_reason",
            "approval_notification_json",
            "approval_mail_preview",
            "history_events",
            "machine_values",
        }
        for path, legacy_rows, legacy_fields in legacy_sources:
            legacy_name_column = self._find_name_column(legacy_fields) or "Farbbezeichnung"
            for legacy_row in legacy_rows:
                legacy_name = str(legacy_row.get(legacy_name_column) or legacy_row.get("Farbbezeichnung") or "").strip()
                legacy_id = str(legacy_row.get("color_id") or "").strip().casefold()
                target = next(
                    (
                        row for row in rows
                        if (legacy_name and self._normalized_color_key(
                            row.get(self._find_name_column(fields) or "Farbbezeichnung") or row.get("Farbbezeichnung") or ""
                        ) == self._normalized_color_key(legacy_name))
                        or (legacy_id and str(row.get("color_id") or "").strip().casefold() == legacy_id)
                    ),
                    None,
                )
                legacy_has_workflow = self._row_has_saved_workflow_state(legacy_row)
                legacy_is_prepress = self._technical_color_source(
                    legacy_row.get("source", "") or legacy_row.get("Quelle", "")
                ) == "PREPRESS"
                if target is None:
                    if recovering_reset and (legacy_has_workflow or legacy_is_prepress):
                        rows.append(dict(legacy_row))
                        for field in legacy_fields:
                            if field and field not in fields:
                                fields.append(field)
                        merged += 1
                    continue
                if self._row_has_saved_workflow_state(target) or not legacy_has_workflow:
                    continue
                for field in legacy_workflow_fields:
                    if field in legacy_row:
                        target[field] = legacy_row.get(field, "")
                        if field not in fields:
                            fields.append(field)
                merged += 1
            if merged:
                self.logger.log(
                    f"{merged} Farbübersichts-Datensatz/Datensätze aus dem älteren Speicherstand "
                    f"abgesichert übernommen ({path}).",
                    "WARNING",
                )
        return rows, fields

    def _read_color_overview(self, csv_path: Path) -> tuple[list[dict[str, str]], list[str]]:
        if not csv_path.exists():
            return [], []

        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = csv_path.read_text(encoding=encoding)
                break
            except Exception:
                text = ""
        if not text.strip():
            return [], []

        first_line = text.splitlines()[0] if text.splitlines() else ""
        if ";" in first_line:
            delimiter = ";"
        elif "," in first_line:
            delimiter = ","
        else:
            delimiter = ";" if text.count(";") >= text.count(",") else ","
        reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
        rows = [{key: value for key, value in row.items() if key} for row in reader]
        return rows, list(reader.fieldnames or [])

    def export_color_records(self) -> list[dict[str, object]]:
        rows, _fields = self._read_color_overview_with_legacy(self._overview_csv_path())
        return self._color_export_records(rows)

    def _color_export_path(self) -> Path:
        return self._persistent_data_path("color_export_json", "export/mprint_colors.json")

    def _write_color_export(self, rows: list[dict[str, str]]) -> None:
        export_path = self._color_export_path()
        try:
            export_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = export_path.with_suffix(export_path.suffix + ".tmp")
            temp_path.write_text(
                json.dumps(self._color_export_records(rows), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temp_path, export_path)
            self.logger.log(f"Farb-Export geschrieben: {export_path}")
        except Exception as exc:
            self.logger.log(f"Farb-Export konnte nicht geschrieben werden: {exc}", "WARN")

    def _color_export_records(self, rows: list[dict[str, str]]) -> list[dict[str, object]]:
        records: list[dict[str, object]] = []
        for row in rows:
            assignments = self._parse_sk_assignments(row)
            printed, printed_at, approved, approved_at, transfer = self._color_workflow_from_row(row, assignments)
            cmyk = self._parse_cmyk_values(str(row.get("CMYK", "")))
            source = self._technical_color_source(row.get("source") or row.get("Quelle", ""))
            machine_values = self._parse_machine_values(row.get("machine_values", ""))
            if not machine_values:
                machine_values = self._machine_values_for_row(
                    str(row.get("CMYK", "")),
                    source,
                    printed=printed,
                    approved=approved,
                    transfer=transfer,
                )
            history = self._merge_history_events(
                row.get("history_events", ""),
                printed=printed,
                printed_at=printed_at,
                approved=approved,
                approved_at=approved_at,
                transfer=transfer,
                assignments=assignments,
            )
            records.append(
                {
                    "color_id": str(row.get("color_id", "")).strip(),
                    "name": str(row.get("Farbbezeichnung", "")).strip(),
                    "aliases": self._color_alias_names(row),
                    "source": source,
                    "cmyk": cmyk or {"c": None, "m": None, "y": None, "k": None},
                    "status": {
                        "printed": bool(printed),
                        "approved": bool(approved),
                        "transfer_completed": bool(transfer.get("completed")),
                        "not_printable": self._truthy(row.get("not_printable", "")),
                    },
                    "not_printable": {
                        "active": self._truthy(row.get("not_printable", "")),
                        "reason": str(row.get("not_printable_reason", "")).strip(),
                        "at": str(row.get("not_printable_at", "")).strip(),
                        "by": str(row.get("not_printable_by", "")).strip(),
                    },
                    "affected_templates": [
                        str(item.get("sk_number", ""))
                        for item in assignments
                        if str(item.get("sk_number", "")).strip()
                    ],
                    "machine_values": machine_values,
                    "history": history,
                    "approval_notification": self._parse_json_object(row.get("approval_notification_json", "")),
                    "approval_mail_preview": str(row.get("approval_mail_preview", "")),
                }
            )
        return records

    def _parse_json_object(self, raw: object) -> dict[str, object]:
        text = str(raw or "").strip()
        if not text:
            return {}
        try:
            data = json.loads(text)
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _hidden_colors_path(self) -> Path:
        return self._persistent_data_path("hidden_colors_json", "config/hidden_colors.json")

    def _prepress_notes_path(self) -> Path:
        return self._persistent_data_path("prepress_notes_json", "work/prepress_notes.json")

    def _read_prepress_notes(self) -> list[dict[str, str]]:
        path = self._prepress_notes_path()
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(data, list):
            return []
        notes: list[dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            note = {
                "id": str(item.get("id") or ""),
                "title": str(item.get("title") or ""),
                "text": str(item.get("text") or ""),
                "customer": str(item.get("customer") or ""),
                "color": str(item.get("color") or ""),
                "sk_number": str(item.get("sk_number") or ""),
                "created_at": str(item.get("created_at") or ""),
                "created_by": str(item.get("created_by") or ""),
                "status": str(item.get("status") or "offen"),
                "completed_at": str(item.get("completed_at") or ""),
                "completed_by": str(item.get("completed_by") or ""),
                "history": item.get("history") if isinstance(item.get("history"), list) else [],
            }
            if note["id"] and note["title"]:
                notes.append(note)
        return notes

    def _write_prepress_notes(self, notes: list[dict[str, str]]) -> None:
        path = self._prepress_notes_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp_path, path)

    def _next_prepress_note_id(self, notes: list[dict[str, str]]) -> str:
        highest = 0
        for note in notes:
            match = re.match(r"^NOTE-(\d+)$", str(note.get("id") or ""), re.IGNORECASE)
            if match:
                highest = max(highest, int(match.group(1)))
        return f"NOTE-{highest + 1:06d}"

    def _read_hidden_colors(self) -> list[str]:
        path = self._hidden_colors_path()
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.logger.log(f"Ausblend-Liste konnte nicht gelesen werden: {exc}", "WARN")
            return []
        raw_items = payload.get("hidden_colors", []) if isinstance(payload, dict) else []
        if not isinstance(raw_items, list):
            return []
        hidden: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            value = self._clean_color_name(str(item))
            key = value.casefold()
            if not value or key in seen:
                continue
            seen.add(key)
            hidden.append(value)
        return hidden

    def _write_hidden_colors(self, hidden: list[str]) -> None:
        path = self._hidden_colors_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in hidden:
            value = self._clean_color_name(str(item))
            key = value.casefold()
            if not value or key in seen:
                continue
            seen.add(key)
            cleaned.append(value)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(
            json.dumps({"hidden_colors": cleaned}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp_path, path)

    def _backup_hidden_colors_before_change(self, hidden_path: Path, hidden: list[str]) -> None:
        hidden_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path = hidden_path.with_name(
            f"{hidden_path.stem}_backup_vor_aenderung_{filename_stamp()}{hidden_path.suffix}"
        )
        try:
            if hidden_path.exists():
                shutil.copy2(hidden_path, backup_path)
            else:
                backup_path.write_text(
                    json.dumps({"hidden_colors": hidden}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            self.logger.log(f"Backup vor Ausblend-Änderung geschrieben: {backup_path}")
        except Exception as exc:
            self.logger.log(f"Backup vor Ausblend-Änderung fehlgeschlagen: {exc}", "WARN")

    def _visible_overview_rows(self, rows: list[dict[str, str]]) -> list[dict[str, str]]:
        hidden = self._read_hidden_colors()
        if not hidden:
            return rows
        return [
            row
            for row in rows
            if not self._is_hidden_color(str(row.get("Farbbezeichnung", "")), hidden)
        ]

    def _is_hidden_color(self, color_name: str, hidden: list[str]) -> bool:
        normalized = self._clean_color_name(color_name).casefold()
        if not normalized:
            return False
        for rule in hidden:
            pattern = self._clean_color_name(rule).casefold()
            if not pattern:
                continue
            if "*" in pattern and fnmatch.fnmatchcase(normalized, pattern):
                return True
            if normalized == pattern:
                return True
        return False

    def _prepress_notes_html(self, notes: list[dict[str, str]]) -> str:
        if not notes:
            return "<p class=\"muted\">Noch keine Vorstufen-Hinweise.</p>"
        items: list[str] = []
        for note in notes:
            note_id = html.escape(str(note.get("id") or ""), quote=True)
            title = html.escape(str(note.get("title") or "Ohne Titel"))
            text = html.escape(str(note.get("text") or ""))
            customer = html.escape(str(note.get("customer") or ""))
            color = html.escape(str(note.get("color") or ""))
            sk_number = html.escape(str(note.get("sk_number") or ""))
            created_at = html.escape(str(note.get("created_at") or "nicht erfasst"))
            created_by = html.escape(str(note.get("created_by") or ""))
            completed_at = html.escape(str(note.get("completed_at") or ""))
            completed_by = html.escape(str(note.get("completed_by") or ""))
            done = str(note.get("status") or "").casefold() == "erledigt"
            meta_parts = []
            if customer:
                meta_parts.append(f"Kunde: {customer}")
            if color:
                meta_parts.append(f"Farbe: {color}")
            if sk_number:
                meta_parts.append(f"SK: {sk_number}")
            meta = " · ".join(meta_parts)
            done_text = f"✓ übernommen {completed_at}" if done else "offen"
            if done and completed_by:
                done_text += f" · {completed_by}"
            action = "" if done else f"<button type=\"button\" class=\"completePrepressNote\" data-note-id=\"{note_id}\">Als übernommen markieren</button>"
            items.append(
                f"<div class=\"prepressNote {'done' if done else 'open'}\" data-note-id=\"{note_id}\">"
                f"<strong>{title}</strong>"
                f"<p>{text}</p>"
                f"<div class=\"skMeta\">{meta if meta else 'kein direkter Farb-/SK-Bezug'}</div>"
                f"<div class=\"skMeta\">Erstellt: {created_at}{' · ' + created_by if created_by else ''}</div>"
                f"<div class=\"prepressNoteStatus\">{html.escape(done_text)}</div>"
                f"{action}"
                "</div>"
            )
        return "".join(items)

    def _find_name_column(self, fields: list[str]) -> str | None:
        preferred = {
            "farbbezeichnung",
            "farbe",
            "farbname",
            "color",
            "name",
            "sonderfarbe",
            "spotfarbe",
        }
        for field in fields:
            normalized = re.sub(r"[^a-z0-9äöüß]", "", field.casefold())
            if normalized in preferred:
                return field
        return fields[0] if fields else None

    def _write_color_overview_html(
        self,
        html_path: Path,
        rows: list[dict[str, str]],
    ) -> None:
        submit_url = self._color_request_submit_url()
        hide_url = submit_url.rsplit("/", 1)[0] + "/farbe-ausblenden"
        rename_url = submit_url.rsplit("/", 1)[0] + "/farbe-umbenennen"
        status_url = submit_url.rsplit("/", 1)[0] + "/status"
        sk_add_url = submit_url.rsplit("/", 1)[0] + "/sk-hinzufuegen"
        sk_printed_url = submit_url.rsplit("/", 1)[0] + "/sk-gedruckt"
        sk_template_url = submit_url.rsplit("/", 1)[0] + "/sk-uebernommen"
        not_printable_url = submit_url.rsplit("/", 1)[0] + "/farbe-nicht-druckbar"
        prepress_note_url = submit_url.rsplit("/", 1)[0] + "/vorstufen-hinweis"
        prepress_note_done_url = submit_url.rsplit("/", 1)[0] + "/vorstufen-hinweis-erledigt"
        cmyk_order_url = submit_url.rsplit("/", 1)[0] + "/cmyk-auftrag"
        cmyk_status_url = submit_url.rsplit("/", 1)[0] + "/cmyk-status"
        cmyk_info_url = submit_url.rsplit("/", 1)[0] + "/cmyk-info"
        cmyk_visibility_url = submit_url.rsplit("/", 1)[0] + "/cmyk-ausblenden"
        submit_url_json = json.dumps(submit_url)
        hide_url_json = json.dumps(hide_url)
        rename_url_json = json.dumps(rename_url)
        status_url_json = json.dumps(status_url)
        sk_add_url_json = json.dumps(sk_add_url)
        sk_printed_url_json = json.dumps(sk_printed_url)
        sk_template_url_json = json.dumps(sk_template_url)
        not_printable_url_json = json.dumps(not_printable_url)
        prepress_note_url_json = json.dumps(prepress_note_url)
        prepress_note_done_url_json = json.dumps(prepress_note_done_url)
        cmyk_order_url_json = json.dumps(cmyk_order_url)
        cmyk_status_url_json = json.dumps(cmyk_status_url)
        cmyk_info_url_json = json.dumps(cmyk_info_url)
        cmyk_visibility_url_json = json.dumps(cmyk_visibility_url)
        body_rows = []
        open_print_tests = 0
        open_template_updates = 0
        prepress_notes = self._read_prepress_notes()
        prepress_note_html = self._prepress_notes_html(prepress_notes)
        logo_path = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "assets" / "mprint_logo.svg"
        logo_html = ""
        try:
            logo_data = base64.b64encode(logo_path.read_bytes()).decode("ascii")
            logo_html = f'<img class="brandLogo" src="data:image/svg+xml;base64,{logo_data}" alt="MPRINT">'
        except OSError as exc:
            self.logger.log(f"MPRINT-Logo konnte nicht geladen werden: {exc}", "WARNING")
        preview_mode = bool(self.config.get("ui_preview_mode"))
        preview_banner = (
            "<div class=\"previewBanner\">UI PREVIEW - keine Produktionsdaten</div>"
            if preview_mode
            else ""
        )
        machine_sort: dict[int, int] = {}
        sort_items: list[tuple[int, str, int]] = []
        for index, row in enumerate(rows):
            name = str(row.get("Farbbezeichnung", ""))
            assignments = self._parse_sk_assignments(row)
            printed, _printed_at, approved, _approved_at, _transfer = self._color_workflow_from_row(row, assignments)
            not_printable = self._truthy(row.get("not_printable", ""))
            transfer_done_count, transfer_total_count = self._transfer_counts(assignments)
            transfer_done = transfer_total_count > 0 and transfer_done_count == transfer_total_count
            if not_printable:
                group = 3
            elif transfer_done:
                group = 0
            elif printed:
                group = 1
            else:
                group = 2
            sort_items.append((group, name.casefold(), index))
        for order_index, (_group, _name, original_index) in enumerate(sorted(sort_items), start=1):
            machine_sort[original_index] = order_index
        for row_index, row in enumerate(rows):
            name = str(row.get("Farbbezeichnung", ""))
            status = row.get("Status", "")
            angelegt_am = str(row.get("Angelegt am", ""))
            gedruckt_am = str(row.get("Gedruckt am", ""))
            abgeglichen_am = str(row.get("Abgeglichen am", "") or row.get("Letzter Abgleich", ""))
            cmyk = str(row.get("CMYK", ""))
            assignments = self._parse_sk_assignments(row)
            printed, printed_at, approved, approved_at, transfer = self._color_workflow_from_row(row, assignments)
            not_printable = self._truthy(row.get("not_printable", ""))
            not_printable_reason = str(row.get("not_printable_reason", "") or "").strip()
            not_printable_at = str(row.get("not_printable_at", "") or "").strip()
            not_printable_by = str(row.get("not_printable_by", "") or "").strip()
            transfer_done_count, transfer_total_count = self._transfer_counts(assignments)
            transfer_done = transfer_total_count > 0 and transfer_done_count == transfer_total_count
            if not_printable:
                machine_state = "blocked"
            elif transfer_done:
                machine_state = "transferred"
            elif printed:
                machine_state = "printed"
            else:
                machine_state = "pending"
            workflow_label = {
                "pending": "Angelegt",
                "printed": "Druckbar",
                "transferred": "In Vorlage übernommen",
                "blocked": "Nicht druckbar",
            }[machine_state]
            if not printed and not not_printable:
                open_print_tests += 1
            if printed and not not_printable:
                open_template_updates += max(0, transfer_total_count - transfer_done_count)
            if not_printable:
                css = "blocked"
            elif status == "Originalfarbe ohne Ersatzfarbe":
                css = "passthrough"
            elif "druckbar" in status:
                css = "ok"
            elif "offen" in status:
                css = "wait"
            elif "Noch nicht" in status:
                css = "new"
            else:
                css = "warn"
            escaped_name = html.escape(name)
            escaped_status = html.escape(str(status))
            escaped_angelegt_am = html.escape(angelegt_am or "nicht erfasst")
            escaped_gedruckt_am = html.escape(gedruckt_am or "nicht erfasst")
            escaped_abgeglichen_am = html.escape(abgeglichen_am or "nicht erfasst")
            escaped_cmyk = html.escape(cmyk or "nicht erfasst")
            escaped_not_printable_reason = html.escape(not_printable_reason or "kein Grund erfasst")
            escaped_not_printable_reason_short = html.escape(self._short_text(not_printable_reason or "kein Grund erfasst", 170))
            escaped_not_printable_at = html.escape(not_printable_at or "nicht erfasst")
            escaped_not_printable_by = html.escape(not_printable_by or "nicht erfasst")
            button_name = html.escape(name, quote=True)
            button_cmyk = html.escape(cmyk, quote=True)
            customer_name = str(row.get("Kunde") or "").strip()
            button_customer = html.escape(customer_name, quote=True)
            button_aliases = html.escape(json.dumps(self._color_alias_names(row), ensure_ascii=False), quote=True)
            search_parts = [name, cmyk, customer_name]
            sk_state = []
            for assignment in assignments:
                search_parts.append(str(assignment.get("sk_number") or ""))
                assignment_transfer = self._assignment_transfer(assignment)
                sk_state.append(
                    {
                        "sk": str(assignment.get("sk_number") or ""),
                        "completed": bool(assignment_transfer.get("completed")),
                        "method": self._transfer_method_text(assignment_transfer),
                        "at": str(assignment_transfer.get("completed_at") or ""),
                        "by": str(assignment_transfer.get("completed_by") or ""),
                        "note": str(assignment_transfer.get("note") or ""),
                    }
                )
            sk_state_attr = html.escape(json.dumps(sk_state, ensure_ascii=False), quote=True)
            search_attr = html.escape(" ".join(search_parts), quote=True)
            if not_printable:
                print_summary = (
                    "<div class=\"printDecision\">"
                    "<span class=\"printChoice notPrintable active\">✕ Nicht druckbar</span>"
                    "</div>"
                )
            elif printed:
                print_summary = (
                    "<div class=\"printDecision\">"
                    "<span class=\"printChoice printable active\">✓ Druckbar</span>"
                    f"<button type=\"button\" class=\"printChoice notPrintable workflow detailStatusChange\" data-action=\"notPrintable\" "
                    f"data-color=\"{button_name}\" data-cmyk=\"{button_cmyk}\" "
                    f"data-sk-state=\"{sk_state_attr}\">Status ändern</button>"
                    "</div>"
                )
            else:
                print_summary = (
                    "<div class=\"printDecision\">"
                    f"<button type=\"button\" class=\"printChoice printable workflow\" data-action=\"printed\" "
                    f"data-color=\"{button_name}\" data-cmyk=\"{button_cmyk}\">Druckbar</button>"
                    f"<button type=\"button\" class=\"printChoice notPrintable workflow\" data-action=\"notPrintable\" "
                    f"data-color=\"{button_name}\" data-cmyk=\"{button_cmyk}\" "
                    f"data-sk-state=\"{sk_state_attr}\">Nicht druckbar</button>"
                    "</div>"
                )
            if not_printable:
                template_summary = "<div class=\"machineTransferSummary idle\" title=\"Übernahme zurückgestellt\">–</div><div class=\"transferSummary idle\">Workflow zurückgestellt</div>"
            else:
                open_transfer_count = max(0, transfer_total_count - transfer_done_count)
                transfer_class = "idle" if transfer_total_count == 0 else ("done" if transfer_done else "open")
                transfer_text = (
                    "Keine SK hinterlegt"
                    if transfer_total_count == 0
                    else f"{transfer_done_count} / {transfer_total_count} Vorlagen übernommen"
                )
                machine_transfer_text = (
                    "–"
                    if transfer_total_count == 0
                    else f"✓ {transfer_done_count} / {transfer_total_count}"
                    if transfer_done
                    else f"{transfer_done_count} / {transfer_total_count}"
                )
                machine_transfer_title = (
                    "Keine SK hinterlegt"
                    if transfer_total_count == 0
                    else ("Alle SK übernommen" if transfer_done else f"{open_transfer_count} SK offen")
                )
                template_summary = (
                    f"<div class=\"transferSummary {transfer_class}\">{html.escape(transfer_text)}</div>"
                    f"<div class=\"machineTransferSummary {transfer_class}\" title=\"{html.escape(machine_transfer_title, quote=True)}\">{html.escape(machine_transfer_text)}</div>"
                )
                if printed:
                    template_summary += (
                        f"<button type=\"button\" class=\"workflow danger\" data-action=\"template\" "
                        f"data-color=\"{button_name}\" data-cmyk=\"{button_cmyk}\" "
                        f"data-sk-state=\"{sk_state_attr}\" data-open-count=\"{open_transfer_count}\">"
                        "Übernahmen verwalten</button>"
                    )
            history_entries = self._workflow_history(printed, printed_at, approved, approved_at, assignments)
            history_entries.extend(self._history_event_lines(row.get("history_events", "")))
            history_count = len(history_entries)
            history_body_html = "<br>".join(html.escape(item) for item in history_entries)
            if not history_body_html:
                history_body_html = "<span class=\"muted\">keine Workflow-Historie</span>"
            history_summary = "keine Historie" if history_count == 0 else f"Historie · {history_count}"
            history_html = (
                "<details class=\"historyDetails\">"
                f"<summary>{html.escape(history_summary)}</summary>"
                f"<div class=\"historyList\">{history_body_html}</div>"
                f"<div class=\"historyMeta\"><span title=\"Angelegt am\">Angelegt: {escaped_angelegt_am}</span><br>"
                f"<span title=\"Abgeglichen am\">Abgleich: {escaped_abgeglichen_am}</span></div>"
                "</details>"
            )
            if assignments:
                detail_items = []
                for assignment in assignments:
                    raw_sk_number = str(assignment.get("sk_number", ""))
                    sk_number = html.escape(raw_sk_number)
                    sk_label = html.escape(self._sk_label(raw_sk_number))
                    assignment_transfer = self._assignment_transfer(assignment)
                    if assignment_transfer.get("completed"):
                        sk_status = (
                            f"<span class=\"statusLine done\">✓ übernommen</span>"
                            f"<div class=\"skMeta\">{html.escape(self._transfer_method_text(assignment_transfer))}"
                            f" · {html.escape(str(assignment_transfer.get('completed_at') or 'Datum nicht erfasst'))}</div>"
                        )
                    else:
                        sk_status = "<span class=\"statusLine open\">○ Übernahme offen</span>"
                    detail_items.append(
                        "<div class=\"skItem\">"
                        f"<strong>{sk_label}</strong>"
                        f"{sk_status}"
                        "</div>"
                    )
                sk_html = (
                    f"<details class=\"skDetails\"><summary><span class=\"machineSkSummary\">SK {len(assignments)}</span><span class=\"detailSkSummary\">{len(assignments)} Eindruckvorlage(n)</span></summary>"
                    f"{''.join(detail_items)}</details>"
                )
            else:
                sk_html = "<span class=\"muted skEmpty\">Vorlagen 0</span>"
            sk_button_html = (
                f"<span class=\"templateButtonCount\">{len(assignments) if assignments else '+'}</span>"
            )
            sk_button = (
                f"<button type=\"button\" class=\"addSk skPanelButton\" data-color=\"{button_name}\" "
                f"data-cmyk=\"{button_cmyk}\" data-sk-state=\"{sk_state_attr}\" title=\"SK-Nummer hinzufügen oder anzeigen\">{sk_button_html}</button>"
            )
            not_printable_banner = ""
            clear_not_printable_button = ""
            if not_printable:
                not_printable_banner = (
                    "<div class=\"notPrintableBanner\">✕ NICHT DRUCKBAR</div>"
                    f"<div class=\"notPrintableCardReason\" title=\"{html.escape(not_printable_reason, quote=True)}\">{escaped_not_printable_reason_short}</div>"
                    "<details class=\"notPrintableReasonDetails\">"
                    "<summary>Grund</summary>"
                    f"<div>{escaped_not_printable_reason}</div>"
                    "</details>"
                )
                clear_not_printable_button = (
                    f"<button type=\"button\" class=\"workflow clearNotPrintable\" data-action=\"clearNotPrintable\" "
                    f"data-color=\"{button_name}\" data-cmyk=\"{button_cmyk}\">Status aufheben</button>"
                )
            body_rows.append(
                f"<tr class=\"colorRow {css} machine-{machine_state}\" style=\"--machine-order:{machine_sort.get(row_index, row_index + 1)}\" data-customer=\"{html.escape(customer_name, quote=True)}\" data-customer-label=\"{html.escape(customer_name, quote=True)}\" data-color-search=\"{search_attr}\">"
                f"<td class=\"indicator\"><span class=\"workflowMarker\" title=\"{workflow_label}\" aria-hidden=\"true\"></span></td>"
                f"<td class=\"name\"><span class=\"customerGlow\" data-cmyk=\"{button_cmyk}\" title=\"{button_name} · {button_cmyk}\" aria-hidden=\"true\"></span><span class=\"colorNameText\" title=\"{button_name}\">{escaped_name}</span><span class=\"machineCmyk\" title=\"{button_cmyk}\">{escaped_cmyk}</span><span class=\"workflowStateBadge\">{workflow_label}</span>{not_printable_banner}</td>"
                f"<td><button type=\"button\" class=\"copy\" data-name=\"{button_name}\" title=\"Farbnamen kopieren\" aria-label=\"Farbnamen kopieren\">⧉</button></td>"
                f"<td class=\"cmykCell\">{escaped_cmyk}</td>"
                f"<td class=\"printCell\">{print_summary}</td>"
                f"<td class=\"skCell\">{sk_html}{sk_button}</td>"
                f"<td class=\"transferCell\">{template_summary}</td>"
                f"<td class=\"history\">{history_html}{clear_not_printable_button}</td>"
                f"<td class=\"adminOnly adminActions\"><button type=\"button\" class=\"renameColor\" data-name=\"{button_name}\" data-customer=\"{button_customer}\" data-aliases=\"{button_aliases}\" title=\"Farbname, Kunde und Aliase bearbeiten\" aria-label=\"Farbname, Kunde und Aliase bearbeiten\">✎</button><button type=\"button\" class=\"hideColor\" data-name=\"{button_name}\">Ausblenden</button></td>"
                f"</tr>"
            )

        summary_html = (
            f"<button type=\"button\" class=\"summaryPill\" data-filter=\"print\"><strong>{open_print_tests}</strong><span>Drucke offen</span></button>"
            f"<button type=\"button\" class=\"summaryPill\" data-filter=\"template\"><strong>{open_template_updates}</strong><span>Vorlagen offen</span></button>"
        )

        color_count_label = f"Farben gesamt: {len(body_rows)}"
        document = f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <title>MPRINT Farbübersicht</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 22px 24px; color: #20242a; background: #dfe4e8; }}
    h1 {{ margin: 0 0 6px; font-size: 25px; }}
    .meta {{ margin: 0 0 12px; color: #626b75; font-size: 13px; }}
    .colorCount {{ margin-left: 8px; color: #7a828a; font-size: 12px; white-space: nowrap; }}
    .machineHeader {{ position: relative; display: flex; justify-content: space-between; gap: 18px; align-items: flex-start; margin: 0 0 14px; }}
    .titleBlock {{ display: flex; align-items: center; gap: 18px; min-width: 0; }}
    .brandLogo {{ width: 144px; height: auto; flex: none; }}
    .headerActions {{ display: flex; align-items: center; justify-content: flex-end; gap: 10px; flex-wrap: wrap; padding-top: 22px; }}
    .versionTag {{ position: absolute; top: 0; right: 0; padding: 4px 7px; border: 1px solid #c8cdd3; border-radius: 3px; background: #f5f6f7; color: #59636d; font-size: 11px; font-weight: 700; white-space: nowrap; }}
    .previewBanner {{ display: inline-flex; margin: 0 0 10px; padding: 7px 10px; background: #fff4cc; color: #6b4d00; border: 1px solid #e5ca72; font-weight: 800; font-size: 13px; }}
    .topBar {{ display: grid; grid-template-columns: minmax(280px, 640px) minmax(240px, 420px); gap: 14px; align-items: end; margin: 0 0 14px; }}
    .searchBar {{ display: flex; flex-direction: column; gap: 6px; }}
    .searchBar label {{ color: #626b75; font-weight: 700; font-size: 13px; }}
    .searchBar input {{ font-size: 16px; padding: 11px 13px; }}
    body:not(.detailMode) .searchBar {{ grid-column: 1 / -1; max-width: 640px; }}
    body.detailMode .topBar {{ display: block; margin-bottom: 14px; }}
    body.detailMode .searchBar {{ max-width: 920px; margin-bottom: 14px; }}
    body.detailMode .searchBar label {{ color: #1d3348; font-size: 16px; }}
    body.detailMode .searchBar input {{ font-size: 22px; padding: 15px 17px; }}
    body.detailMode .entry {{ max-width: 760px; margin: 0 0 14px; padding: 12px 14px; background: #f3f6f8; border-left: 4px solid #2f6545; }}
    body.detailMode .entry label {{ font-size: 15px; }}
    .viewControls {{ margin: 0 0 16px; }}
    .viewToggle {{ min-width: 155px; }}
    .prepressControls {{ margin: 0 0 14px; }}
    .summary {{ display: grid; grid-template-columns: repeat(3, minmax(150px, 1fr)); gap: 10px; margin: 0 0 14px; max-width: 760px; }}
    .summaryPill {{ display: flex; align-items: baseline; gap: 8px; padding: 12px 14px; background: #fff; border-color: #d1d6dc; text-align: left; }}
    .summaryPill strong {{ font-size: 22px; color: #20242a; }}
    .summaryPill span {{ color: #626b75; }}
    .entry {{ display: flex; flex-direction: column; gap: 6px; margin: 0; min-width: 0; }}
    .entry label {{ color: #1d3348; font-weight: 800; font-size: 14px; }}
    .entryRow {{ display: flex; gap: 8px; min-width: 0; }}
    .entryRow input {{ min-width: 0; font-size: 16px; }}
    .entryRow button {{ flex: none; background: #2f6545; border-color: #2f6545; color: #fff; }}
    .entryRow button:hover {{ background: #245136; }}
    input {{ flex: 1; padding: 10px 12px; border: 1px solid #c8cdd3; font-size: 15px; }}
    button {{ border: 1px solid #b7c0ca; background: #d8e1ec; color: #1d3348; padding: 9px 12px; cursor: pointer; font-weight: 600; }}
    button:hover {{ background: #c7d5e5; }}
    .connection {{ display: inline-flex; align-items: center; gap: 8px; margin: 0; color: #626b75; font-size: 13px; white-space: nowrap; }}
    .connection::before {{ content: ""; width: 10px; height: 10px; border-radius: 50%; background: #8c939b; }}
    .connection.ok::before {{ background: #2f8f4e; }}
    .connection.down::before {{ background: #bd3f3f; }}
    .connection.checking::before {{ background: #c9901a; }}
    .transferNotice {{ display: none; position: sticky; top: 8px; z-index: 20; width: fit-content; max-width: min(680px, 100%); align-items: center; gap: 10px; margin: 0 0 12px; padding: 10px 14px; border: 1px solid #b8c8d5; background: #f4f8fb; color: #1d3348; box-shadow: 0 2px 8px rgba(20, 35, 48, 0.14); font-size: 14px; font-weight: 700; }}
    .transferNotice.visible {{ display: flex; }}
    .transferNotice.success {{ border-color: #78aa87; background: #eef7f0; color: #245136; }}
    .transferNotice.error {{ border-color: #ca7777; background: #fff2f1; color: #762f2f; }}
    .transferSpinner {{ width: 16px; height: 16px; flex: none; border: 2px solid #c6d2dc; border-top-color: #2f6545; border-radius: 50%; animation: transferSpin 0.8s linear infinite; }}
    .transferNotice.success .transferSpinner, .transferNotice.error .transferSpinner {{ display: none; }}
    @keyframes transferSpin {{ to {{ transform: rotate(360deg); }} }}
    #entryStatus {{ margin: -8px 0 16px; color: #626b75; min-height: 20px; }}
    table {{ width: 100%; border-collapse: collapse; background: white; box-shadow: 0 0 0 1px #c8cdd3; }}
    .tableWrap {{ width: 100%; overflow-x: auto; }}
    body.detailMode table {{ table-layout: fixed; min-width: 1350px; }}
    body.detailMode th, body.detailMode td {{ white-space: normal; overflow-wrap: anywhere; }}
    body.detailMode th.indicator {{ width: 20px; }}
    body.detailMode th:nth-child(3) {{ width: 55px; }}
    body.detailMode th:nth-child(4) {{ width: 140px; }}
    body.detailMode th:nth-child(5) {{ width: 120px; }}
    body.detailMode th:nth-child(6) {{ width: 140px; }}
    body.detailMode th:nth-child(7) {{ width: 100px; }}
    body.detailMode th:nth-child(8) {{ width: 150px; }}
    body.detailMode th:nth-child(9) {{ width: 155px; }}
    body.detailMode th:nth-child(10) {{ width: 110px; }}
    .noResults {{ display: none; margin: 12px 0 0; color: #626b75; font-weight: 700; }}
    .noResults.visible {{ display: block; }}
    th, td {{ padding: 9px 10px; border-bottom: 1px solid #dfe3e7; text-align: left; font-size: 14px; vertical-align: top; }}
    th {{ background: #e7e9ec; }}
    tr[hidden] {{ display: none !important; }}
    [data-prepress-only][hidden] {{ display: none !important; }}
    [data-machine-only][hidden] {{ display: none !important; }}
    th.indicator, td:first-child {{ width: 34px; text-align: center; }}
    .name {{ font-weight: 600; }}
    .copy, .addSk, .workflow {{ padding: 6px 9px; font-size: 12px; }}
    .copy {{ width: 32px; height: 30px; padding: 0; font-size: 20px; line-height: 1; }}
    .addSk {{ margin-top: 7px; margin-right: 6px; }}
    td:nth-child(4), td:nth-child(5), td:nth-child(7), td:nth-child(8), .history {{ color: #626b75; white-space: nowrap; }}
    details summary {{ cursor: pointer; color: #1d3348; font-weight: 700; }}
    .skItem {{ padding: 7px 0; border-top: 1px solid #eef1f4; }}
    .skItem strong {{ display: block; margin-bottom: 4px; }}
    .skMeta {{ color: #626b75; font-size: 12px; margin-top: 3px; }}
    .transferSummary {{ font-weight: 800; margin-bottom: 7px; }}
    .transferSummary.done {{ color: #2f8f4e; }}
    .transferSummary.open {{ color: #c9901a; }}
    .printDecision {{ display: inline-flex; flex-wrap: wrap; gap: 7px; }}
    .printChoice {{ border-radius: 999px; padding: 7px 10px; border: 1px solid #cfd5dc; background: rgba(255,255,255,0.62); color: #4b5560; font-weight: 800; }}
    .printChoice.printable.active {{ border-color: #a7bfae; background: #ffffff; color: #23382a; }}
    .printChoice.notPrintable {{ border-color: #d8d0d0; background: rgba(255,255,255,0.52); color: #5f4646; }}
    .printChoice.notPrintable.active {{ border-color: #c8a6a6; background: #fffafa; color: #6b3030; }}
    .printChoice.active {{ box-shadow: 0 1px 3px rgba(32,36,42,0.08); }}
    .notPrintableBanner {{ display: inline-flex; align-items: center; margin-top: 10px; padding: 0; background: transparent; color: #6d5555; border: 0; font-size: 14px; font-weight: 900; }}
    .notPrintableCardReason {{ margin-top: 7px; color: #776b6b; font-size: 13px; line-height: 1.35; font-weight: 600; }}
    .notPrintableReasonDetails {{ display: none; margin-top: 7px; color: #6d5555; font-size: 12px; }}
    .notPrintableReasonDetails summary {{ color: #6d5555; font-weight: 900; }}
    .notPrintableReasonDetails div {{ margin-top: 5px; line-height: 1.35; white-space: normal; overflow-wrap: anywhere; }}
    .customerGlow {{ display: none; }}
    .cornerCmyk {{ display: none; }}
    .machineCmyk {{ display: none; }}
    .badge {{ display: inline-block; padding: 5px 8px; border: 1px solid #c8cdd3; background: #eef1f4; font-size: 12px; font-weight: 700; }}
    .badge.done {{ border-color: #2f8f4e; background: #e3f0e7; color: #1f5c35; }}
    .badge.idle {{ color: #626b75; }}
    .workflow.warn {{ background: #f0dfbc; color: #4a3510; }}
    .workflow.danger {{ background: #e5c0c0; color: #3e1f1f; }}
    .muted {{ color: #8c939b; }}
    .history {{ font-size: 12px; }}
    .historyDetails {{ max-width: 330px; }}
    .historyDetails summary {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 0; color: #4f5964; font-weight: 800; cursor: pointer; }}
    .historyList {{ margin-top: 6px; line-height: 1.35; white-space: normal; overflow-wrap: anywhere; }}
    .historyMeta {{ margin-top: 4px; color: #626b75; line-height: 1.25; }}
    body.detailMode .adminActions {{ white-space: nowrap; }}
    .adminActions button {{ padding: 6px 7px; font-size: 12px; margin-right: 4px; }}
    .hideColor {{ background: #f0dfbc; color: #4a3510; }}
    .renameColor {{ width: 28px; height: 28px; padding: 0 !important; background: #e7edf3; color: #1d3348; font-size: 17px !important; }}
    .adminOnly {{ display: none; }}
    body.admin .adminOnly {{ display: table-cell; }}
    .prepressNotes {{ display: none; margin: 14px 0; background: #fff; border: 1px solid #cbd3d9; }}
    body.detailMode .prepressNotes {{ display: block; }}
    .prepressNotes > summary {{ padding: 11px 14px; font-size: 15px; font-weight: 800; }}
    .prepressNotes > summary span {{ margin-left: 6px; color: #626b75; font-size: 13px; font-weight: 600; }}
    .prepressNotesBody {{ padding: 8px 14px 14px; }}
    .prepressEntry {{ display: grid; grid-template-columns: repeat(5, minmax(120px, 1fr)) auto; gap: 8px; margin-bottom: 12px; }}
    .prepressEntry input {{ min-width: 0; font-size: 13px; }}
    .prepressEntry textarea {{ grid-column: 1 / -2; min-height: 62px; padding: 10px 12px; border: 1px solid #c8cdd3; font: inherit; }}
    .prepressNoteList {{ display: grid; gap: 8px; }}
    .prepressNote {{ border-left: 5px solid #c9901a; background: #f6f7f8; padding: 10px; }}
    .prepressNote.done {{ border-left-color: #2f8f4e; }}
    .prepressNote p {{ margin: 6px 0; }}
    .prepressNoteStatus {{ margin: 6px 0; font-weight: 800; color: #c9901a; }}
    .prepressNote.done .prepressNoteStatus {{ color: #2f8f4e; }}
    .cmykOrderForm {{ display: grid; grid-template-columns: minmax(150px, 1fr) minmax(120px, .7fr) minmax(180px, 1.2fr) minmax(120px, .7fr) auto; gap: 8px; max-width: 1200px; margin: 0 0 14px; padding: 12px 14px; border: 1px solid #cbd3d9; border-left: 4px solid #286a48; background: #f7f8f9; }}
    .cmykOrderFormHead {{ grid-column: 1 / -1; display: flex; align-items: baseline; gap: 12px; }}
    .cmykOrderFormHead strong {{ color: #1d3348; }}
    .cmykOrderFormHead span {{ color: #68727c; font-size: 12px; }}
    .cmykOrderForm input {{ min-width: 0; width: 100%; padding: 9px 10px; border: 1px solid #c8cdd3; }}
    .cmykOrderForm button {{ background: #286a48; border-color: #286a48; color: #fff; }}
    #cmykOrderMessage {{ grid-column: 1 / -1; min-height: 16px; color: #626b75; font-size: 12px; }}
    .cmykOrderIcon {{ display: inline-grid; place-items: center; min-width: 38px; height: 24px; margin-right: 7px; padding: 0 5px; border: 1px solid #aeb8c0; background: #eef1f4; color: #38444f; font-size: 10px; font-weight: 900; vertical-align: middle; }}
    .cmykOrderInfo {{ display: block; margin-top: 4px; color: #56616c; font-size: 12px; line-height: 1.3; overflow-wrap: anywhere; white-space: normal; }}
    .cmykOrderActions {{ display: flex; flex-wrap: wrap; gap: 5px; }}
    .cmykOrderStatus {{ border-radius: 16px; padding: 6px 8px; font-size: 11px; white-space: nowrap; }}
    .cmykOrderStatus.selected.printable {{ border-color: #83ad8e; background: #f1f8f2; color: #315d3c; }}
    .cmykOrderStatus.selected.blocked {{ border-color: #c99999; background: #fbf3f3; color: #864343; }}
    .cmykInfoEdit {{ padding: 5px 7px; font-size: 11px; white-space: nowrap; }}
    .customerGroupHeader td {{ padding: 0; background: #f0f2f4; color: #263645; font-weight: 800; border-top: 2px solid #c6cdd3; }}
    .customerGroupHeaderContent {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; min-width: 0; box-sizing: border-box; padding: 9px 12px; }}
    .customerGroupHeader strong {{ min-width: 0; overflow-wrap: anywhere; font-size: 15px; }}
    .customerGroupHeader span {{ margin-left: auto; color: #65717b; font-size: 12px; font-weight: 600; text-align: right; white-space: nowrap; }}
    .customerGroupHeader[hidden] {{ display: none !important; }}
    body:not(.detailMode) tr.customerGroupHeader {{ grid-column: 1 / -1 !important; grid-row: auto !important; justify-self: stretch; align-self: stretch; width: 100%; min-width: 0; display: block; height: auto; min-height: 0; padding: 0; overflow: visible; background: transparent; border: 0; box-shadow: none; color: #263645; }}
    body:not(.detailMode) tr.customerGroupHeader td {{ display: block; width: 100%; min-width: 0; min-height: 34px; box-sizing: border-box; padding: 0; background: #e9edf0; border: 0; }}
    body:not(.detailMode) .customerGroupHeaderContent {{ min-height: 34px; padding: 8px 12px; }}
    .cmykOrderRow td {{ vertical-align: top; }}
    .cmykOrderRow .cmykOrderIcon {{ margin: 0 0 5px; }}
    .cmykOrderRow .cmykOrderInfo {{ white-space: normal; }}
    .cmykOrderHidden {{ opacity: .78; }}
    .cmykInfoInline {{ display: none; margin-top: 5px; font-size: 12px; line-height: 1.25; color: #59636d; font-weight: 600; }}
    .cmykOrderRow[hidden], .colorRow[hidden] {{ display: none !important; }}
    body:not(.detailMode) thead {{ display: none; }}
    body:not(.detailMode) table {{ display: block; background: transparent; box-shadow: none; }}
    body:not(.detailMode) #entryStatus {{ margin-top: 0; }}
    body:not(.detailMode) .viewToggle {{ min-width: 142px; }}
    body:not(.detailMode) tbody {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 12px; align-items: start; }}
    body:not(.detailMode) tr {{ order: var(--machine-order, 0); position: relative; overflow: hidden; display: grid; grid-template-columns: 54px minmax(0, 1fr) 68px; grid-template-rows: 60px 28px 48px; gap: 6px 8px; height: 178px; padding: 12px; background: #f8fafb; border: 1px solid #cbd3d9; border-left: 3px solid #aeb8c0; box-shadow: 0 2px 8px rgba(32,36,42,0.06); box-sizing: border-box; color: #5c6770; }}
    body:not(.detailMode) tr.ok {{ background: #ffffff; border-color: #bfd2c5; border-left-color: #3f8050; box-shadow: 0 2px 9px rgba(32,36,42,0.09); color: #151a20; }}
    body:not(.detailMode) tr.wait,
    body:not(.detailMode) tr.new,
    body:not(.detailMode) tr.warn,
    body:not(.detailMode) tr.passthrough {{ background: #f8fafb; border-color: #cbd3d9; border-left-color: #aeb8c0; color: #5c6770; box-shadow: 0 2px 8px rgba(32,36,42,0.06); }}
    body:not(.detailMode) tr.blocked {{ background: #fbf7f6; border-color: #dccdca; border-left-color: #a76560; box-shadow: 0 2px 8px rgba(32,36,42,0.04); color: #695c5b; }}
    body:not(.detailMode) tr.machine-pending {{ background: #e9ecef; border-color: #d5dade; border-left: 5px solid #aab2b9; box-shadow: none; color: #6c757e; }}
    body:not(.detailMode) tr.machine-pending .machineCmyk {{ color: #737c84; }}
    body:not(.detailMode) tr.machine-printed {{ background: #f3f8fc; border: 2px solid #5c8bad; border-left: 6px solid #376f98; box-shadow: none; color: #202b34; }}
    body:not(.detailMode) tr.machine-transferred {{ background: #f1f8f2; border: 2px solid #438052; border-left: 6px solid #347448; box-shadow: 0 0 0 1px rgba(52,116,72,0.16), 0 3px 10px rgba(45,95,57,0.12); color: #17271b; }}
    body:not(.detailMode) tr.machine-blocked {{ background: #f0eeee; border: 2px solid #b66360; border-left: 6px solid #a94340; box-shadow: none; color: #716665; }}
    body:not(.detailMode) td {{ display: block; border: 0; padding: 0; white-space: normal; }}
    body:not(.detailMode) td:first-child,
    body:not(.detailMode) td:nth-child(3),
    body:not(.detailMode) td:nth-child(8),
    body:not(.detailMode) td:nth-child(9) {{ display: none; }}
    body:not(.detailMode) tr.customerGroupHeader td:first-child {{ display: block !important; }}
    body:not(.detailMode) .cmykOrderRow td:nth-child(4) {{ display: none; }}
    body:not(.detailMode) td.name {{ grid-column: 1 / -1; grid-row: 1; min-height: 0; padding-right: 48px; font-size: 18px; line-height: 1.15; color: inherit; font-weight: 800; z-index: 1; }}
    body:not(.detailMode) .colorNameText {{ display: -webkit-box; max-width: 100%; overflow: hidden; overflow-wrap: anywhere; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }}
    body:not(.detailMode) .cmykInfoInline {{ display: block; max-height: 30px; overflow: hidden; }}
    body:not(.detailMode) .machineCmyk {{ display: block; max-width: calc(100% - 4px); margin-top: 5px; color: #626b75; font-size: 12px; line-height: 1.1; font-weight: 800; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    body:not(.detailMode) .customerGlow {{ display: block; position: absolute; top: 14px; right: 14px; width: 34px; height: 34px; z-index: 0; pointer-events: none; border: 1px solid rgba(32,36,42,0.16); border-radius: 4px; background: rgb(var(--customer-rgb, 210,216,222)); }}
    body:not(.detailMode) tr.wait .customerGlow,
    body:not(.detailMode) tr.new .customerGlow,
    body:not(.detailMode) tr.warn .customerGlow {{ opacity: 0.8; }}
    body:not(.detailMode) tr.blocked .customerGlow {{ opacity: 0.65; }}
    body:not(.detailMode) .cornerCmyk {{ display: none; }}
    body:not(.detailMode) .cmykCell {{ display: none; }}
    body:not(.detailMode) .printCell {{ grid-column: 1 / -1; grid-row: 2; align-self: stretch; min-width: 0; padding-top: 0; z-index: 1; }}
    body:not(.detailMode) .printCell::before {{ content: none; }}
    body:not(.detailMode) td:nth-child(6) {{ grid-column: 1; grid-row: 3; padding: 0; z-index: 1; }}
    body:not(.detailMode) .transferCell {{ grid-column: 3; grid-row: 3; }}
    body:not(.detailMode) .skCell {{ display: grid; grid-template-rows: 12px 32px; align-content: end; justify-items: start; gap: 4px; min-width: 0; }}
    body:not(.detailMode) .transferCell {{ display: grid; grid-template-rows: 12px 32px; align-content: end; justify-items: end; gap: 4px; min-width: 0; padding: 0; background: transparent; border: 0; box-sizing: border-box; z-index: 1; }}
    body:not(.detailMode) .skCell::before,
    body:not(.detailMode) .transferCell::before {{ color: #777f88; font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0; }}
    body:not(.detailMode) .skCell::before {{ content: "SK"; }}
    body:not(.detailMode) .transferCell::before {{ content: "Übernahme"; }}
    body:not(.detailMode) .cmykOrderRow .transferCell::before {{ content: "Art"; }}
    body:not(.detailMode) tr.ok .transferCell {{ background: transparent; border-color: transparent; }}
    body:not(.detailMode) .printDecision {{ display: flex; flex-wrap: nowrap; align-items: center; gap: 6px; min-width: 0; height: 100%; }}
    body:not(.detailMode) .printChoice {{ flex: 0 0 auto; padding: 6px 8px; font-size: 12px; white-space: nowrap; }}
    body:not(.detailMode) .addSk {{ display: inline-grid; box-sizing: border-box; width: 54px; min-width: 54px; height: 32px; margin: 0; padding: 0 12px; place-items: center; background: rgba(255,255,255,0.78); border: 1px solid #c3cbd2; color: #20242a; text-align: center; cursor: pointer; }}
    body:not(.detailMode) .addSk:hover {{ background: #fff; border-color: #9aa7b3; }}
    body:not(.detailMode) tr.ok .addSk {{ background: #ffffff; border-color: #abc0b0; }}
    body:not(.detailMode) .templateButtonLabel,
    body:not(.detailMode) .templateButtonPlus {{ display: none; }}
    body:not(.detailMode) .templateButtonCount {{ color: #20242a; font-size: 23px; line-height: 1; font-weight: 900; }}
    body:not(.detailMode) .workflow.danger {{ display: none; }}
    body:not(.detailMode) .detailStatusChange {{ display: none; }}
    body:not(.detailMode) .transferSummary {{ display: none; }}
    body:not(.detailMode) .machineTransferSummary {{ display: flex; align-items: center; justify-content: flex-end; height: 32px; min-width: 0; font-size: 20px; line-height: 1; font-weight: 900; white-space: nowrap; overflow: visible; }}
    body:not(.detailMode) .machineTransferSummary.done {{ color: #3f6248; }}
    body:not(.detailMode) .machineTransferSummary.open {{ color: #6d6f72; }}
    body:not(.detailMode) .machineTransferSummary.idle {{ color: #8c939b; }}
    body:not(.detailMode) .statusLine {{ min-width: 0; font-size: 16px; line-height: 1; font-weight: 900; white-space: nowrap; overflow: visible; }}
    body:not(.detailMode) .statusLine.done {{ color: #3f6248; }}
    body:not(.detailMode) .statusLine.idle {{ color: #8c939b; }}
    body:not(.detailMode) .skMeta {{ display: none; }}
    body:not(.detailMode) tr.blocked .printCell,
    body:not(.detailMode) tr.blocked .transferCell {{ display: none; }}
    body:not(.detailMode) tr.blocked td.name {{ grid-row: 1 / 3; min-height: 0; }}
    body:not(.detailMode) tr.blocked .notPrintableBanner {{ display: flex; width: fit-content; margin-top: 6px; padding: 0; font-size: 12px; }}
    body:not(.detailMode) tr.blocked .notPrintableCardReason {{ display: block; overflow: hidden; padding-right: 4px; font-size: 12px; white-space: nowrap; text-overflow: ellipsis; }}
    body:not(.detailMode) tr.blocked .skCell {{ grid-column: 1; grid-row: 3; }}
    body:not(.detailMode) tr.blocked .addSk {{ display: inline-grid; place-items: center; padding: 0 12px; background: rgba(255,255,255,0.45); border-color: #cbc4c1; }}
    body:not(.detailMode) tr.blocked .templateButtonCount {{ font-size: 20px; }}
    body:not(.detailMode) details {{ display: none; }}
    body:not(.detailMode) .skEmpty {{ display: none; }}
    body:not(.detailMode) details summary {{ display: inline-block; padding: 8px 10px; border: 1px solid #d1d6dc; background: #f6f7f8; }}
    body:not(.detailMode) details[open] summary {{ margin-bottom: 6px; }}
    body:not(.detailMode) .detailSkSummary {{ display: none; }}
    body.detailMode .machineSkSummary {{ display: none; }}
    body.detailMode .skPanelButton {{ display: none; }}
    body.detailMode .machineCmyk {{ display: none; }}
    body.detailMode .notPrintableCardReason {{ display: none; }}
    body.detailMode .notPrintableReasonDetails {{ display: block; }}
    body.detailMode tr.blocked .printCell,
    body.detailMode tr.blocked .transferCell {{ visibility: hidden; }}
    body.detailMode tr.blocked .historyMeta {{ display: none; }}
    body.detailMode tr.blocked .notPrintableBanner {{ display: block; margin-top: 5px; font-size: 12px; }}
    body.detailMode tr.blocked .notPrintableReasonDetails {{ margin-top: 4px; }}
    body.detailMode tr.blocked .clearNotPrintable {{ margin-top: 4px; }}
    body.detailMode .machineTransferSummary {{ display: none; }}
    body.detailMode .detailStatusChange {{ display: inline-block; margin-left: 8px; }}
    body.detailMode .adminOnly {{ display: table-cell; }}
    @media (max-width: 760px) {{
      body {{ margin: 16px; }}
      .machineHeader {{ display: grid; gap: 10px; }}
      .titleBlock {{ gap: 10px; }}
      .brandLogo {{ width: 108px; }}
      .headerActions {{ justify-content: stretch; padding-top: 24px; }}
      .headerActions .connection {{ flex: 1; }}
      .topBar, .summary {{ grid-template-columns: 1fr; }}
      .searchBar {{ grid-column: 1; }}
      .prepressEntry {{ grid-template-columns: 1fr; }}
      .prepressEntry textarea {{ grid-column: auto; }}
      .cmykOrderForm {{ grid-template-columns: 1fr; }}
      .cmykOrderFormHead {{ flex-direction: column; gap: 3px; }}
      .cmykOrderForm input {{ width: 100%; }}
      .viewToggle {{ width: 100%; }}
      body:not(.detailMode) tr {{ grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }}
    }}
    tr.machine-pending {{ --state-ink: #59636b; --state-bg: #e5e8eb; --state-line: #aeb6bd; --state-symbol: "○"; }}
    tr.machine-printed {{ --state-ink: #22597f; --state-bg: #e4eff8; --state-line: #5c8bad; --state-symbol: "✓"; }}
    tr.machine-transferred {{ --state-ink: #25633a; --state-bg: #e0f0e5; --state-line: #438052; --state-symbol: "✓✓"; }}
    tr.machine-blocked {{ --state-ink: #973c38; --state-bg: #f6e5e4; --state-line: #b66360; --state-symbol: "×"; }}
    .workflowMarker {{ display: inline-grid; place-items: center; width: 22px; height: 22px; margin-top: 2px; border: 1px solid var(--state-line); border-radius: 4px; background: var(--state-bg); color: var(--state-ink); font-size: 12px; font-weight: 800; }}
    .workflowMarker::before {{ content: var(--state-symbol); }}
    .workflowStateBadge {{ display: block; width: fit-content; max-width: 100%; box-sizing: border-box; margin-top: 7px; padding: 3px 7px; border: 1px solid var(--state-line); border-radius: 3px; background: var(--state-bg); color: var(--state-ink); font-size: 12px; line-height: 16px; font-weight: 700; white-space: normal; }}
    .workflowStateBadge::before {{ content: var(--state-symbol); margin-right: 5px; }}
    body:not(.detailMode) .workflowStateBadge {{ position: absolute; left: 80px; right: 88px; bottom: 12px; display: flex; align-items: center; justify-content: center; width: auto; min-height: 32px; margin: 0; padding: 3px 5px; font-size: 11px; line-height: 13px; text-align: center; }}
    body:not(.detailMode) .printChoice.active, body:not(.detailMode) .cmykOrderStatus.selected {{ display: none; }}
    body:not(.detailMode) .detailStatusChange {{ display: inline-block; margin: 0; }}
    body:not(.detailMode) .cmykSkNumber, body:not(.detailMode) .machineOrderKind {{ display: block; max-width: 100%; height: 32px; line-height: 32px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 700; }}
    body:not(.detailMode) .cmykSkNumber {{ width: 54px; }}
    tr.machine-printed .printChoice.printable.active, tr.machine-printed .cmykOrderStatus.selected.printable {{ color: #22597f; border-color: #5c8bad; background: #e4eff8; }}
    body:not(.detailMode) tr.machine-pending .customerGlow {{ opacity: 0.55; }}
    body.detailMode tr.machine-pending > td {{ background: #f5f6f7; }}
    body.detailMode tr.machine-printed > td {{ background: #f3f8fc; }}
    body.detailMode tr.machine-transferred > td {{ background: #eef7f0; }}
    body.detailMode tr.machine-blocked > td {{ background: #f6f2f2; }}
    body.detailMode tr.colorRow > td:first-child, body.detailMode tr.cmykOrderRow > td:first-child {{ border-left: 4px solid var(--state-line); }}
    .notPrintableBanner {{ display: none !important; }}
    .dialogBackdrop {{ position: fixed; inset: 0; background: rgba(32, 36, 42, 0.28); display: none; align-items: center; justify-content: center; z-index: 10; }}
    .dialogBackdrop.open {{ display: flex; }}
    .dialogBox {{ width: min(420px, calc(100vw - 32px)); background: #fff; border: 1px solid #b7c0ca; box-shadow: 0 18px 45px rgba(0, 0, 0, 0.22); padding: 16px; }}
    .dialogBox h2 {{ margin: 0 0 12px; font-size: 20px; }}
    .dialogBody {{ color: #20242a; line-height: 1.45; }}
    .statusLine {{ font-weight: 700; }}
    .statusLine.done {{ color: #2f8f4e; }}
    .statusLine.idle {{ color: #8c939b; }}
    .statusLine.open {{ color: #c9901a; }}
    .transferList {{ display: grid; gap: 10px; margin: 10px 0; }}
    .transferItem {{ border: 1px solid #dfe3e7; padding: 10px; background: #f6f7f8; }}
    .transferItem.done {{ border-left: 5px solid #2f8f4e; }}
    .transferItem.open {{ border-left: 5px solid #c9901a; }}
    .skPopupList {{ display: grid; gap: 7px; margin: 10px 0 14px; }}
    .skPopupItem {{ display: flex; justify-content: space-between; gap: 10px; padding: 8px 10px; background: #f6f7f8; border: 1px solid #e0e4e8; }}
    .skPopupItem span {{ color: #626b75; font-weight: 700; }}
    .dialogBody input[type="text"], .dialogBody input:not([type]), .dialogBody textarea {{ width: 100%; box-sizing: border-box; margin-top: 6px; }}
    .dialogBody input[type="checkbox"] {{ width: auto; margin: 0 6px 0 0; }}
    .dialogActions {{ display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }}
  </style>
</head>
<body>
  <header class="machineHeader">
    <div class="titleBlock">
      {logo_html}
      <div>
        <h1 id="title">Farbübersicht</h1>
        <p class="meta">Automatisch aktualisiert: {html.escape(now_stamp())}<span class="colorCount">· {html.escape(color_count_label)}</span></p>
      </div>
    </div>
    <div class="headerActions">
      <div id="connectionStatus" class="connection checking">Verbindung wird geprüft</div>
      <button type="button" id="detailToggle" class="viewToggle">Vorstufenansicht</button>
      <span class="versionTag">Version {html.escape(APP_VERSION)}</span>
    </div>
  </header>
  {preview_banner}
  <div id="transferNotice" class="transferNotice" role="status" aria-live="polite"><span class="transferSpinner" aria-hidden="true"></span><span id="transferNoticeText"></span></div>
  <div class="topBar">
    <div class="searchBar">
      <label for="colorSearch">Farbe, Kunde oder SK suchen</label>
      <input type="search" id="colorSearch" autocomplete="off" placeholder="Farbname, Kunde oder SK suchen...">
    </div>
  </div>
  <details class="prepressNotes" aria-label="Vorstufen-Hinweise" data-prepress-only hidden>
    <summary>Vorstufen-Hinweise <span id="prepressNoteCount">{len(prepress_notes)}</span></summary>
    <div class="prepressNotesBody">
    <form id="prepressNoteForm" class="prepressEntry">
      <input name="title" autocomplete="off" placeholder="Titel">
      <input name="customer" autocomplete="off" placeholder="Kunde optional">
      <input name="color" autocomplete="off" placeholder="Farbe optional">
      <input name="sk" autocomplete="off" placeholder="SK optional">
      <input name="created_by" autocomplete="off" placeholder="Erstellt von optional">
      <button type="submit">Hinweis speichern</button>
      <textarea name="text" placeholder="Information"></textarea>
    </form>
    <div id="prepressNoteList" class="prepressNoteList">{prepress_note_html}</div>
    </div>
  </details>
  <form class="entry" method="post" action="{html.escape(submit_url, quote=True)}" target="submitFrame" data-prepress-only hidden>
    <label for="farbe">Kundenfarbe eintragen</label>
    <div class="entryRow">
      <input name="farbe" id="farbe" autocomplete="off" placeholder="Neue Farbbezeichnung">
      <button type="submit">Eintragen</button>
    </div>
  </form>
  <div id="entryStatus"></div>
  <iframe name="submitFrame" style="display:none"></iframe>
  <section id="prepressControls" class="prepressControls" data-prepress-only hidden>
    <div class="summary">{summary_html}</div>
  </section>
  <form id="cmykOrderForm" class="cmykOrderForm" data-prepress-only hidden>
      <div class="cmykOrderFormHead"><strong>CMYK-Auftrag eintragen</strong><span>Für Aufträge ohne Kunden-Volltonfarbe</span></div>
      <input name="customer" maxlength="120" autocomplete="off" placeholder="Kunde" aria-label="Kunde" required>
      <input name="sk" maxlength="80" autocomplete="off" placeholder="SK-Nummer" aria-label="SK-Nummer" required>
      <input name="machine_info" maxlength="500" autocomplete="off" placeholder="Maschineninfo optional" aria-label="Maschineninfo optional">
      <input name="created_by" maxlength="80" autocomplete="off" placeholder="Eingetragen von optional" aria-label="Eingetragen von optional">
      <button type="submit">Eintragen</button>
      <div id="cmykOrderMessage" role="status"></div>
  </form>
  <div class="tableWrap"><table>
    <thead><tr><th class="indicator"></th><th>Kundenfarbe / Auftrag</th><th></th><th>CMYK / Maschineninfo</th><th>Druck</th><th>SK / Eindruckvorlagen</th><th>Übernahme</th><th>Historie</th><th class="adminOnly"></th></tr></thead>
    <tbody id="overviewRows">{''.join(body_rows)}</tbody>
  </table></div>
  <div id="noSearchResults" class="noResults">Keine passenden Farben oder Aufträge gefunden</div>
  <div id="dialogBackdrop" class="dialogBackdrop" role="dialog" aria-modal="true">
    <div class="dialogBox">
      <h2 id="dialogTitle"></h2>
      <div id="dialogBody" class="dialogBody"></div>
      <div class="dialogActions">
        <button type="button" id="dialogCancel">Abbrechen</button>
        <button type="button" id="dialogOk"></button>
      </div>
    </div>
  </div>
  <script>
    function fetchWithTimeout(url, options, timeoutMs) {{
      if (!window.AbortController) {{
        return fetch(url, options);
      }}
      var controller = new AbortController();
      var timeout = window.setTimeout(function() {{ controller.abort(); }}, timeoutMs || 8000);
      var merged = Object.assign({{}}, options || {{}}, {{ signal: controller.signal }});
      return fetch(url, merged).finally(function() {{ window.clearTimeout(timeout); }});
    }}
    function responseTextOrError(response) {{
      return response.text().then(function(text) {{
        var payload = null;
        try {{
          payload = text ? JSON.parse(text) : null;
        }} catch (_error) {{
          payload = null;
        }}
        var message = payload && payload.message ? payload.message : text;
        if (!response.ok) {{
          var error = new Error(message || ('Servermeldung ' + response.status));
          error.status = response.status;
          error.payload = payload;
          throw error;
        }}
        return payload || {{ ok: true, message: message }};
      }});
    }}
    function friendlyFetchError(error) {{
      var message = error && error.message ? error.message : '';
      if (error && error.name === 'AbortError') {{
        return 'Die Verbindung zur MJET hat zu lange gedauert.';
      }}
      if (error instanceof TypeError || /Failed to fetch|NetworkError|Load failed/i.test(message)) {{
        return 'Die MJET beziehungsweise der Little MPRINT Helper ist derzeit nicht erreichbar. Die Farbe konnte nicht gespeichert werden.';
      }}
      return message || 'Die Farbe konnte nicht gespeichert werden.';
    }}
    function setConnectionStatus(kind, text) {{
      var node = document.getElementById('connectionStatus');
      node.className = 'connection ' + kind;
      node.textContent = text;
    }}
    function checkConnection() {{
      if (!window.fetch) {{
        setConnectionStatus('down', 'MJET-Verbindung kann mit diesem Browser nicht geprüft werden');
        return;
      }}
      setConnectionStatus('checking', 'Verbindung wird geprüft');
      fetchWithTimeout({status_url_json}, {{ method: 'GET', cache: 'no-store' }}, 5000)
        .then(responseTextOrError)
        .then(function() {{ setConnectionStatus('ok', 'MJET erreichbar'); }})
        .catch(function() {{ setConnectionStatus('down', 'MJET nicht erreichbar'); }});
    }}
    checkConnection();
    window.setInterval(checkConnection, 15000);
    document.querySelectorAll('.copy').forEach(function(button) {{
      button.addEventListener('click', function() {{
        var name = button.getAttribute('data-name') || '';
        if (navigator.clipboard) {{
          navigator.clipboard.writeText(name);
        }}
        button.textContent = '✓';
        button.title = 'Kopiert';
        window.setTimeout(function() {{ button.textContent = '⧉'; button.title = 'Farbnamen kopieren'; }}, 1200);
      }});
    }});
    var activeTransfers = 0;
    var transferSuccessTimer = null;
    function setTransferNotice(state, text) {{
      var notice = document.getElementById('transferNotice');
      var label = document.getElementById('transferNoticeText');
      if (!notice || !label) return;
      notice.className = 'transferNotice visible ' + state;
      label.textContent = text;
    }}
    function postHelper(url, data) {{
      var requestData = Object.assign({{}}, data || {{}});
      var requestId = window.crypto && window.crypto.randomUUID
        ? window.crypto.randomUUID()
        : String(Date.now()) + '-' + Math.random().toString(36).slice(2);
      requestData.request_id = requestId;
      activeTransfers += 1;
      window.clearTimeout(transferSuccessTimer);
      setTransferNotice('working', 'Änderungen werden an den Helper übertragen …');
      var attempt = 0;
      function send() {{
        attempt += 1;
        return fetchWithTimeout(url, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' }},
          body: new URLSearchParams(requestData).toString()
        }}, 15000).then(responseTextOrError).catch(function(error) {{
          if (error && (error.name === 'AbortError' || error instanceof TypeError || /Failed to fetch|NetworkError|Load failed/i.test(error.message || ''))) {{
            var waitSeconds = Math.min(10, attempt);
            setTransferNotice('working', 'Verbindung unterbrochen. Neuer Sendeversuch in ' + waitSeconds + ' s … (Versuch ' + (attempt + 1) + ')');
            return new Promise(function(resolve) {{ window.setTimeout(resolve, waitSeconds * 1000); }}).then(send);
          }}
          throw error;
        }});
      }}
      return send().then(function(payload) {{
        activeTransfers = Math.max(0, activeTransfers - 1);
        if (!activeTransfers) {{
          setTransferNotice('success', 'Änderungen erfolgreich übertragen.');
          transferSuccessTimer = window.setTimeout(function() {{
            var notice = document.getElementById('transferNotice');
            if (notice) notice.className = 'transferNotice';
          }}, 2600);
        }}
        return payload;
      }}).catch(function(error) {{
        activeTransfers = Math.max(0, activeTransfers - 1);
        setTransferNotice('error', 'Änderung nicht gespeichert: ' + friendlyFetchError(error));
        throw error;
      }});
    }}
    function payloadMessage(payload, fallback) {{
      return payload && payload.message ? payload.message : fallback;
    }}
    function cmykApiMessage(text) {{
      var node = document.getElementById('cmykOrderMessage');
      if (node) node.textContent = text || '';
    }}
    function cmykElement(tag, className, text) {{
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text) node.textContent = text;
      return node;
    }}
    function cmykStatusButton(order, state, label) {{
      var button = cmykElement('button', 'cmykOrderStatus', label);
      button.type = 'button';
      button.classList.toggle('selected', order.status === state);
      button.classList.add(state === 'druckbar' ? 'printable' : 'blocked');
      if (order.status === state) button.textContent = '✓ ' + label;
      button.addEventListener('click', function() {{
        if (order.status === state) return;
        cmykApiMessage('Druckstatus wird gespeichert …');
        postHelper({cmyk_status_url_json}, {{
          order_id: order.id,
          status: state,
          changed_by: ''
        }}).then(function(payload) {{
          cmykApiMessage(payloadMessage(payload, 'Druckstatus gespeichert.'));
          loadCmykOrders();
        }}).catch(function(error) {{
          cmykApiMessage('Druckstatus konnte nicht gespeichert werden: ' + friendlyFetchError(error));
        }});
      }});
      return button;
    }}
    function renderCmykOrders(orders) {{
      window.mjetCmykOrders = Array.isArray(orders) ? orders : [];
      var tbody = document.getElementById('overviewRows');
      if (!tbody) return;
      if (!window.mjetSpotColorRows) window.mjetSpotColorRows = Array.from(tbody.querySelectorAll('tr.colorRow'));
      var colorCountLabel = document.querySelector('.colorCount');
      if (colorCountLabel) colorCountLabel.textContent = '· Farben gesamt: ' + (window.mjetSpotColorRows.length + window.mjetCmykOrders.length);
      var groups = new Map();
      function groupFor(customer, label) {{
        var key = normalizeSearchText(customer) || '__ohne_kunde__';
        if (!groups.has(key)) groups.set(key, {{ label: label || customer || 'Ohne Kundenzuordnung', rows: [], spot: 0, cmyk: 0, rank: 9 }});
        return groups.get(key);
      }}
      function stateRank(row) {{
        if (row.classList.contains('machine-blocked')) return 3;
        if (row.classList.contains('machine-transferred')) return 0;
        if (row.classList.contains('machine-printed')) return 1;
        return 2;
      }}
      window.mjetSpotColorRows.forEach(function(row) {{
        var customer = row.getAttribute('data-customer') || '';
        var group = groupFor(customer, row.getAttribute('data-customer-label') || customer);
        group.rows.push(row);
        group.spot += 1;
        group.rank = Math.min(group.rank, stateRank(row));
      }});
      window.mjetCmykOrders.forEach(function(order) {{
        var customer = String(order.customer || '').trim();
        var group = order.hidden
          ? groupFor('__hidden_cmyk_orders__', 'Ausgeblendete CMYK-Aufträge')
          : groupFor(customer, customer);
        if (order.hidden) group.rank = 10;
        var row = cmykElement('tr', 'cmykOrderRow ' + (order.status === 'nicht_druckbar' ? 'machine-blocked' : order.status === 'druckbar' ? 'machine-printed' : 'machine-pending'));
        row.dataset.customer = customer;
        if (order.hidden) row.classList.add('cmykOrderHidden');
        row.dataset.searchText = normalizeSearchText([customer, order.sk_number, order.machine_info, 'CMYK ohne Volltonfarbe'].join(' '));
        var indicator = cmykElement('td', 'indicator');
        var name = cmykElement('td', 'name');
        var icon = cmykElement('span', 'cmykOrderIcon', 'CMYK');
        name.append(icon, cmykElement('span', 'colorNameText', 'Ohne Volltonfarbe'));
        if (order.machine_info) name.append(cmykElement('span', 'cmykInfoInline', order.machine_info));
        var copy = cmykElement('td');
        var cmyk = cmykElement('td', 'cmykOrderInfo machineCmyk', order.machine_info || 'Maschineninfo nicht eingetragen');
        var print = cmykElement('td', 'printCell');
        var statusActions = cmykElement('div', 'printDecision');
        statusActions.append(cmykStatusButton(order, 'druckbar', 'Druckbar'));
        statusActions.append(cmykStatusButton(order, 'nicht_druckbar', 'Nicht druckbar'));
        print.append(statusActions);
        var sk = cmykElement('td', 'skCell');
        var skNumber = cmykElement('span', 'cmykSkNumber', order.sk_number);
        skNumber.title = 'SK ' + order.sk_number;
        sk.append(skNumber);
        var transfer = cmykElement('td', 'transferCell');
        transfer.append(cmykElement('span', 'machineOrderKind', 'CMYK'));
        var historyCell = cmykElement('td');
        var history = Array.isArray(order.history) ? order.history : [];
        if (history.length) {{
          var historyDetails = cmykElement('details', 'historyDetails');
          historyDetails.append(cmykElement('summary', '', 'Historie · ' + history.length));
          var historyList = cmykElement('div', 'historyList');
          history.slice().reverse().forEach(function(event) {{
            var label = event.event === 'created' ? 'Auftrag eingetragen' : event.event === 'machine_info_updated' ? 'Maschineninfo geändert' : event.event === 'status_druckbar' ? 'Als druckbar markiert' : event.event === 'status_nicht_druckbar' ? 'Als nicht druckbar markiert' : event.event === 'hidden' ? 'Auftrag ausgeblendet' : event.event === 'restored' ? 'Auftrag wiederhergestellt' : 'Status geändert';
            historyList.append(cmykElement('div', '', (event.timestamp || '') + ' · ' + label + (event.user ? ' · ' + event.user : '')));
          }});
          historyDetails.append(historyList);
          historyCell.append(historyDetails);
        }} else historyCell.textContent = 'keine Historie';
        var actions = cmykElement('td', 'adminOnly adminActions');
        var edit = cmykElement('button', 'cmykInfoEdit', 'Info ändern');
        edit.type = 'button';
        edit.addEventListener('click', function() {{
          showDialog({{ title: 'Maschineninfo ändern', body: '<p>' + escapeHtml(customer) + ' · SK ' + escapeHtml(order.sk_number) + '</p><input type="text" maxlength="500" aria-label="Maschineninfo">', okText: 'Speichern', returnInput: true, inputValue: order.machine_info || '' }})
            .then(function(next) {{
              if (next === null) return;
              postHelper({cmyk_info_url_json}, {{ order_id: order.id, machine_info: next, changed_by: '' }})
                .then(function(payload) {{ cmykApiMessage(payloadMessage(payload, 'Maschineninfo gespeichert.')); loadCmykOrders(); }})
                .catch(function(error) {{ cmykApiMessage('Maschineninfo konnte nicht gespeichert werden: ' + friendlyFetchError(error)); }});
            }});
        }});
        actions.append(edit);
        var visibility = cmykElement('button', 'cmykInfoEdit ' + (order.hidden ? '' : 'hideColor'), order.hidden ? 'Wiederherstellen' : 'Auftrag ausblenden');
        visibility.type = 'button';
        visibility.addEventListener('click', function() {{
          var nextHidden = !order.hidden;
          var prompt = nextHidden
            ? 'Diesen CMYK-Auftrag für ' + customer + ' · SK ' + order.sk_number + ' aus der normalen Liste ausblenden? Der Eintrag und seine Historie bleiben gespeichert.'
            : 'Diesen CMYK-Auftrag wieder in der normalen Liste anzeigen?';
          showDialog({{ title: nextHidden ? 'CMYK-Auftrag ausblenden?' : 'CMYK-Auftrag wiederherstellen?', body: '<p>' + escapeHtml(prompt) + '</p>', okText: nextHidden ? 'Ausblenden' : 'Wiederherstellen' }})
            .then(function(confirmed) {{
              if (!confirmed) return;
              postHelper({cmyk_visibility_url_json}, {{ order_id: order.id, hidden: nextHidden ? '1' : '0', changed_by: '' }})
                .then(function(payload) {{ cmykApiMessage(payloadMessage(payload, nextHidden ? 'CMYK-Auftrag ausgeblendet.' : 'CMYK-Auftrag wiederhergestellt.')); loadCmykOrders(); }})
                .catch(function(error) {{ cmykApiMessage('CMYK-Auftrag konnte nicht geändert werden: ' + friendlyFetchError(error)); }});
            }});
        }});
        actions.append(visibility);
        row.append(indicator, name, copy, cmyk, print, sk, transfer, historyCell, actions);
        group.rows.push(row);
        group.cmyk += 1;
        group.rank = Math.min(group.rank, stateRank(row));
      }});
      tbody.replaceChildren();
      Array.from(groups.values()).sort(function(a, b) {{
        if (a.label === 'Ausgeblendete CMYK-Aufträge') return 1;
        if (b.label === 'Ausgeblendete CMYK-Aufträge') return -1;
        var aUnassigned = !a.rows.some(function(row) {{ return (row.dataset.customer || '').trim(); }});
        var bUnassigned = !b.rows.some(function(row) {{ return (row.dataset.customer || '').trim(); }});
        return Number(aUnassigned) - Number(bUnassigned) || a.label.localeCompare(b.label, 'de');
      }}).forEach(function(group) {{
        var header = cmykElement('tr', 'customerGroupHeader');
        var cell = cmykElement('td');
        cell.colSpan = 9;
        var title = cmykElement('strong', '', group.label);
        var counts = [];
        if (group.spot) counts.push(group.spot + (group.spot === 1 ? ' Volltonfarbe' : ' Volltonfarben'));
        if (group.cmyk) counts.push(group.cmyk + (group.cmyk === 1 ? ' CMYK-Auftrag' : ' CMYK-Aufträge'));
        var content = cmykElement('div', 'customerGroupHeaderContent');
        content.append(title, cmykElement('span', '', counts.join(' · ')));
        cell.append(content);
        header.append(cell);
        tbody.append(header);
        group.rows.sort(function(a, b) {{
          var rankDifference = stateRank(a) - stateRank(b);
          if (rankDifference) return rankDifference;
          var aName = (a.querySelector('.colorNameText') || {{ textContent: a.dataset.searchText || '' }}).textContent;
          var bName = (b.querySelector('.colorNameText') || {{ textContent: b.dataset.searchText || '' }}).textContent;
          return aName.localeCompare(bName, 'de');
        }}).forEach(function(row) {{ tbody.append(row); }});
      }});
      applyColorSearch();
      sortMachineCards();
    }}
    function loadCmykOrders() {{
      if (!window.mjetSpotColorRows) renderCmykOrders([]);
      fetchWithTimeout({json.dumps(cmyk_order_url.rsplit('/', 1)[0] + '/api/cmyk-orders')}, {{ method: 'GET', cache: 'no-store' }}, 8000)
        .then(responseTextOrError)
        .then(function(payload) {{ renderCmykOrders(payload.orders || []); }})
        .catch(function(error) {{
          cmykApiMessage('CMYK-Aufträge sind aktuell nicht erreichbar: ' + friendlyFetchError(error));
        }});
    }}
    function escapeHtml(value) {{
      return String(value || '').replace(/[&<>"']/g, function(char) {{
        return {{ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }}[char];
      }});
    }}
    function cmykToCssColor(raw) {{
      var parts = String(raw || '').match(/-?\\d+(?:[\\.,]\\d+)?/g);
      if (!parts || parts.length < 4) {{
        return 'rgb(238, 241, 244)';
      }}
      var values = parts.slice(0, 4).map(function(part) {{
        var value = Math.round(parseFloat(String(part).replace(',', '.')));
        return isFinite(value) ? Math.max(0, Math.min(100, value)) : null;
      }});
      if (values.some(function(value) {{ return value === null; }})) {{
        return 'rgb(238, 241, 244)';
      }}
      var c = values[0] / 100;
      var m = values[1] / 100;
      var y = values[2] / 100;
      var k = values[3] / 100;
      var r = Math.round(255 * (1 - c) * (1 - k));
      var g = Math.round(255 * (1 - m) * (1 - k));
      var b = Math.round(255 * (1 - y) * (1 - k));
      if (values[0] === 0 && values[1] === 0 && values[2] === 0 && values[3] === 0) {{
        return 'rgb(247, 248, 249)';
      }}
      return 'rgb(' + r + ', ' + g + ', ' + b + ')';
    }}
    function cmykContrast(raw) {{
      var color = cmykToCssColor(raw);
      var match = color.match(/\\d+/g);
      if (!match || match.length < 3) {{
        return {{ text: '#20242a', shadow: '0 1px 1px rgba(255,255,255,0.55)' }};
      }}
      var r = parseInt(match[0], 10);
      var g = parseInt(match[1], 10);
      var b = parseInt(match[2], 10);
      var lightness = (r * 299 + g * 587 + b * 114) / 1000;
      if (lightness < 118) {{
        return {{ text: '#ffffff', shadow: '0 1px 2px rgba(0,0,0,0.55)' }};
      }}
      return {{ text: '#20242a', shadow: '0 1px 1px rgba(255,255,255,0.55)' }};
    }}
    document.querySelectorAll('.customerGlow').forEach(function(swatch) {{
      var cmyk = swatch.getAttribute('data-cmyk') || '';
      var color = cmykToCssColor(cmyk);
      var match = color.match(/\\d+/g);
      var rgb = match && match.length >= 3 ? match.slice(0, 3).join(', ') : '210, 216, 222';
      swatch.style.setProperty('--customer-rgb', rgb);
    }});
    function normalizeSearchText(value) {{
      return String(value || '').replace(/\\s+/g, ' ').trim().toLocaleLowerCase('de-DE');
    }}
    function refreshRowSearchText(row) {{
      if (!row) return;
      var stableSearch = row.getAttribute('data-color-search') || '';
      row.dataset.searchText = normalizeSearchText(stableSearch + ' ' + (row.textContent || ''));
    }}
    function applyColorSearch() {{
      var input = document.getElementById('colorSearch');
      var message = document.getElementById('noSearchResults');
      var query = normalizeSearchText(input ? input.value.trim() : '');
      var visible = 0;
      document.querySelectorAll('#overviewRows').forEach(function(tbody) {{
        var header = null;
        var rows = [];
        function applyGroup() {{
          if (!header) return;
          var customerTitle = header.querySelector('strong');
          var customerMatches = !query || normalizeSearchText(customerTitle ? customerTitle.textContent : '').indexOf(query) !== -1;
          var matchingRows = rows.filter(function(row) {{
            if (!row.dataset.searchText) refreshRowSearchText(row);
            return row.dataset.searchText.indexOf(query) !== -1;
          }});
          header.hidden = !customerMatches && matchingRows.length === 0;
          rows.forEach(function(row) {{
            var rowMatches = !query || customerMatches || matchingRows.indexOf(row) !== -1;
            row.hidden = !rowMatches;
            if (rowMatches) visible += 1;
          }});
          rows = [];
        }}
        Array.from(tbody.children).forEach(function(row) {{
          if (row.classList.contains('customerGroupHeader')) {{ applyGroup(); header = row; }}
          else if (row.matches('.colorRow, .cmykOrderRow')) rows.push(row);
        }});
        applyGroup();
      }});
      if (message) {{
        message.textContent = 'Keine passenden Farben oder Aufträge gefunden';
        message.classList.toggle('visible', visible === 0);
      }}
    }}
    document.querySelectorAll('tbody tr.colorRow').forEach(refreshRowSearchText);
    var colorSearch = document.getElementById('colorSearch');
    if (colorSearch) {{
      colorSearch.addEventListener('input', applyColorSearch);
    }}
    loadCmykOrders();
    var cmykOrderForm = document.getElementById('cmykOrderForm');
    if (cmykOrderForm) {{
      cmykOrderForm.addEventListener('submit', function(event) {{
        event.preventDefault();
        var data = Object.fromEntries(new FormData(cmykOrderForm).entries());
        cmykApiMessage('CMYK-Auftrag wird gespeichert …');
        postHelper({cmyk_order_url_json}, data).then(function(payload) {{
          cmykOrderForm.reset();
          cmykApiMessage(payloadMessage(payload, 'CMYK-Auftrag eingetragen.'));
          loadCmykOrders();
        }}).catch(function(error) {{
          cmykApiMessage('CMYK-Auftrag konnte nicht gespeichert werden: ' + friendlyFetchError(error));
        }});
      }});
    }}
    var detailToggle = document.getElementById('detailToggle');
    try {{
      if (window.sessionStorage.getItem('mjetDetailMode') === '1') document.body.classList.add('detailMode');
    }} catch (_error) {{}}
    function syncViewMode() {{
      var detailMode = document.body.classList.contains('detailMode');
      try {{ window.sessionStorage.setItem('mjetDetailMode', detailMode ? '1' : '0'); }} catch (_error) {{}}
      document.querySelectorAll('[data-prepress-only]').forEach(function(node) {{
        node.hidden = !detailMode;
      }});
      document.querySelectorAll('[data-machine-only]').forEach(function(node) {{
        node.hidden = detailMode;
      }});
      if (detailToggle) {{
        detailToggle.textContent = detailMode ? 'Maschinenansicht' : 'Vorstufenansicht';
      }}
    }}
    if (detailToggle) {{
      syncViewMode();
      detailToggle.addEventListener('click', function() {{
        document.body.classList.toggle('detailMode');
        syncViewMode();
      }});
    }}
    function showDialog(options) {{
      return new Promise(function(resolve) {{
        var backdrop = document.getElementById('dialogBackdrop');
        var title = document.getElementById('dialogTitle');
        var body = document.getElementById('dialogBody');
        var cancel = document.getElementById('dialogCancel');
        var ok = document.getElementById('dialogOk');
        title.textContent = options.title || '';
        body.innerHTML = options.body || '';
        ok.textContent = options.okText || 'OK';
        cancel.style.display = options.hideCancel ? 'none' : '';
        backdrop.classList.add('open');
        var input = (options.returnInput || options.returnInputs) ? body.querySelector('input') : null;
        if (input && options.inputValue !== undefined) input.value = options.inputValue;
        function dialogValue() {{
          if (options.returnInputs) {{
            var values = {{}};
            body.querySelectorAll('input').forEach(function(field) {{ values[field.id] = field.value; }});
            return values;
          }}
          return input ? input.value : true;
        }}
        function cleanup(value) {{
          backdrop.classList.remove('open');
          cancel.style.display = '';
          cancel.onclick = null;
          ok.onclick = null;
          document.removeEventListener('keydown', onKey);
          resolve(value);
        }}
        function onKey(event) {{
          if (event.key === 'Escape') {{
            event.preventDefault();
            cleanup(null);
          }} else if (event.key === 'Enter' && (options.returnInput || options.returnInputs)) {{
            event.preventDefault();
	            cleanup(dialogValue());
          }}
        }}
        cancel.onclick = function() {{ cleanup(null); }};
        ok.onclick = function() {{ cleanup(dialogValue()); }};
        document.addEventListener('keydown', onKey);
        window.setTimeout(function() {{ (input || ok).focus(); }}, 0);
      }});
    }}
    function findColorRow(color) {{
      var buttons = document.querySelectorAll('.addSk[data-color]');
      for (var i = 0; i < buttons.length; i += 1) {{
        if ((buttons[i].getAttribute('data-color') || '') === color) {{
          return buttons[i].closest('tr');
        }}
      }}
      return null;
    }}
    function sortMachineCards() {{
      Array.from(document.querySelectorAll('#overviewRows > tr')).forEach(function(row, index) {{
        row.style.setProperty('--machine-order', String(index + 1));
        syncWorkflowStatus(row);
      }});
    }}
    function syncWorkflowStatus(row) {{
      if (!row.matches('.colorRow, .cmykOrderRow')) return;
      var state = row.classList.contains('machine-blocked') ? 'blocked'
        : row.classList.contains('machine-transferred') ? 'transferred'
        : row.classList.contains('machine-printed') ? 'printed' : 'pending';
      var label = {{ pending: 'Angelegt', printed: 'Druckbar', transferred: 'In Vorlage übernommen', blocked: 'Nicht druckbar' }}[state];
      var name = row.querySelector('td.name');
      var badge = row.querySelector('.workflowStateBadge');
      if (!badge && name) {{
        badge = cmykElement('span', 'workflowStateBadge');
        name.append(badge);
      }}
      if (badge) badge.textContent = label;
      var indicator = row.querySelector('td.indicator');
      if (indicator && !indicator.querySelector('.workflowMarker')) indicator.append(cmykElement('span', 'workflowMarker'));
      var marker = row.querySelector('.workflowMarker');
      if (marker) {{ marker.title = label; marker.setAttribute('aria-hidden', 'true'); }}
    }}
    function updateSummaries() {{
      var printOpen = document.querySelectorAll('.workflow[data-action="printed"]').length;
      var templateOpen = 0;
      document.querySelectorAll('.workflow[data-action="template"]').forEach(function(button) {{
        templateOpen += parseInt(button.getAttribute('data-open-count') || '0', 10) || 0;
      }});
      var pills = document.querySelectorAll('.summaryPill');
      function setPill(pill, count, label) {{
        if (pill) pill.innerHTML = '<strong>' + String(count) + '</strong><span>' + escapeHtml(label) + '</span>';
      }}
      setPill(pills[0], printOpen, 'Drucke offen');
      setPill(pills[1], templateOpen, 'Vorlagen offen');
    }}
    function updateSkSummary(row) {{
      if (!row) return;
      var items = row.querySelectorAll('.skItem').length;
      var summary = row.querySelector('details summary');
      if (summary) summary.innerHTML = '<span class="machineSkSummary">SK ' + items + '</span><span class="detailSkSummary">' + items + ' Eindruckvorlage(n)</span>';
    }}
    function templateButtonHtml(count) {{
      return '<span class="templateButtonCount">' + (count ? String(count) : '+') + '</span>';
    }}
    function bindWorkflowButton(button) {{
      button.addEventListener('click', handleWorkflowClick);
    }}
    function createWorkflowButton(action, color, sk, cmyk, text, className) {{
      var button = document.createElement('button');
      button.type = 'button';
      button.className = className || 'workflow';
      button.dataset.action = action;
      button.dataset.color = color;
      if (sk) button.dataset.sk = sk;
      button.dataset.cmyk = cmyk || '';
      button.textContent = text;
      bindWorkflowButton(button);
      return button;
    }}
    function makeBadge(text, className) {{
      var badge = document.createElement('span');
      badge.className = className || 'badge done';
      badge.textContent = text;
      return badge;
    }}
    function parseSkState(button) {{
      try {{
        var parsed = JSON.parse(button.getAttribute('data-sk-state') || '[]');
        return Array.isArray(parsed) ? parsed : [];
      }} catch (_error) {{
        return [];
      }}
    }}
    function transferDialogBody(color, cmyk, skState) {{
      function skLabel(value) {{
        var cleaned = String(value || '').replace(/\\s+/g, ' ').trim();
        if (!cleaned) return 'SK';
        return /^sk/i.test(cleaned) ? cleaned : 'SK ' + cleaned;
      }}
      var items = skState.map(function(item, index) {{
        var sk = item.sk || '';
        var method = item.method || 'offen';
        var at = item.at || 'Datum nicht erfasst';
        var by = item.by || 'nicht erfasst';
        var note = item.note || '';
        if (item.completed) {{
          return '<div class="transferItem done"><strong>' + escapeHtml(skLabel(sk)) + '</strong><div><span class="statusLine done">● erledigt</span></div><div class="skMeta">Methode: ' + escapeHtml(method) + '</div><div class="skMeta">Datum: ' + escapeHtml(at) + '</div><div class="skMeta">Bearbeiter: ' + escapeHtml(by) + '</div>' + (note ? '<div class="skMeta">Notiz: ' + escapeHtml(note) + '</div>' : '') + '</div>';
        }}
        return '<label class="transferItem open"><input type="checkbox" class="transferSk" value="' + escapeHtml(sk) + '"><strong>' + escapeHtml(skLabel(sk)) + '</strong><div><span class="statusLine open">● offen</span></div></label>';
      }}).join('');
      if (!items) {{
        items = '<p>Keine Eindruckvorlage hinterlegt.</p>';
      }}
      return '<p><strong>Kundenfarbe:</strong><br>' + escapeHtml(color) + '</p><p><strong>CMYK:</strong><br>' + escapeHtml(cmyk) + '</p><div class="transferList">' + items + '</div><p>Ausgewählte offene SKs als übernommen speichern:</p><label><input type="checkbox" id="transferTemplate"> Eindruckvorlage angepasst</label><br><label><input type="checkbox" id="transferPortal"> Portal informiert</label><p><label>Bearbeitet durch:<input id="transferBy" autocomplete="off"></label></p><p><label>Notiz:<textarea id="transferNote" rows="3"></textarea></label></p>';
    }}
    function skDialogBody(color, skState) {{
      function skLabel(value) {{
        var cleaned = String(value || '').replace(/\\s+/g, ' ').trim();
        if (!cleaned) return 'SK';
        return /^sk/i.test(cleaned) ? cleaned : 'SK ' + cleaned;
      }}
      var items = skState.map(function(item) {{
        var sk = item.sk || '';
        var status = item.completed ? '✓ übernommen' : '○ Übernahme offen';
        return '<div class="skPopupItem"><strong>' + escapeHtml(skLabel(sk)) + '</strong><span>' + escapeHtml(status) + '</span></div>';
      }}).join('');
      if (!items) {{
        items = '<p class="muted">Noch keine SK hinterlegt.</p>';
      }}
      return '<p><strong>Kundenfarbe:</strong><br>' + escapeHtml(color) + '</p><div class="skPopupList">' + items + '</div><label>SK-Nummer hinzufügen<input id="skInput" autocomplete="off"></label>';
    }}
    function ensureDetails(row) {{
      var cell = row.cells[5];
      var details = cell.querySelector('details');
      if (details) return details;
      cell.querySelector('.muted')?.remove();
      details = document.createElement('details');
      details.open = true;
      var summary = document.createElement('summary');
      summary.textContent = '0 Eindruckvorlage(n)';
      summary.innerHTML = '<span class="machineSkSummary">SK 0</span><span class="detailSkSummary">0 Eindruckvorlage(n)</span>';
      details.appendChild(summary);
      cell.insertBefore(details, cell.firstChild);
      return details;
    }}
    function appendSkRow(color, sk, cmyk) {{
      var row = findColorRow(color);
      if (!row) return;
      var details = ensureDetails(row);
      var item = document.createElement('div');
      item.className = 'skItem';
      item.innerHTML = '<strong>' + escapeHtml(/^sk/i.test(sk) ? sk : 'SK ' + sk) + '</strong><span class="statusLine open">○ Übernahme offen</span>';
      details.appendChild(item);
      details.open = true;
      row.setAttribute('data-color-search', ((row.getAttribute('data-color-search') || '') + ' ' + sk).trim());
      updateSkSummary(row);
      var skButtons = row.querySelectorAll('.skPanelButton');
      skButtons.forEach(function(button) {{
        var currentState = parseSkState(button);
        currentState.push({{ sk: sk, completed: false, method: 'offen', at: '', by: '', note: '' }});
        button.setAttribute('data-sk-state', JSON.stringify(currentState));
        button.innerHTML = templateButtonHtml(currentState.length);
      }});
      var transfer = row.querySelector('.machineTransferSummary');
      if (transfer && !row.classList.contains('blocked')) {{
        var state = skButtons.length ? parseSkState(skButtons[0]) : [];
        var total = state.length;
        var done = state.filter(function(item) {{ return !!item.completed; }}).length;
        transfer.className = 'machineTransferSummary ' + (total && done === total ? 'done' : 'open');
        transfer.title = total && done === total ? 'Alle SK übernommen' : String(Math.max(0, total - done)) + ' SK offen';
        transfer.textContent = total && done === total ? '✓ ' + done + ' / ' + total : done + ' / ' + total;
      }}
      if (row.classList.contains('machine-transferred')) {{
        row.classList.remove('machine-transferred');
        row.classList.add('machine-printed');
      }}
      syncWorkflowStatus(row);
      refreshRowSearchText(row);
      applyColorSearch();
    }}
    document.querySelectorAll('.summaryPill').forEach(function(button) {{
      button.addEventListener('click', function() {{
        document.querySelectorAll('tbody details').forEach(function(details) {{ details.open = true; }});
        document.getElementById('entryStatus').textContent = 'SK-Details geöffnet.';
      }});
    }});
    document.querySelectorAll('.hideColor').forEach(function(button) {{
      button.addEventListener('click', function() {{
        var name = button.getAttribute('data-name') || '';
        var status = document.getElementById('entryStatus');
        var row = button.closest('tr');
        if (!window.fetch) {{
          status.textContent = 'Ausblenden braucht einen aktuellen Browser.';
          return;
        }}
        showDialog({{
          title: 'Farbe ausblenden?',
          body: '<p><strong>Farbname:</strong><br>' + escapeHtml(name) + '</p><p>Die Farbe wird nur aus der MPRINT Farbübersicht ausgeblendet.<br>Die ursprünglichen Farbdaten werden nicht gelöscht.</p>',
          okText: 'Ausblenden'
        }}).then(function(confirmed) {{
          if (!confirmed) {{
            return;
          }}
          status.textContent = 'Farbe wird ausgeblendet...';
          postHelper({hide_url_json}, {{ farbe: name }})
          .then(function(payload) {{
            status.textContent = payloadMessage(payload, 'Farbe ausgeblendet.');
            if (row) {{
              row.remove();
            }}
            applyColorSearch();
            updateSummaries();
          }})
          .catch(function(error) {{
            status.textContent = 'Farbe nicht ausgeblendet: ' + friendlyFetchError(error);
          }});
        }});
      }});
    }});
    document.querySelectorAll('.renameColor').forEach(function(button) {{
      button.addEventListener('click', function() {{
        var oldName = button.getAttribute('data-name') || '';
        var oldCustomer = button.getAttribute('data-customer') || '';
        var oldAliases = [];
        try {{ oldAliases = JSON.parse(button.getAttribute('data-aliases') || '[]'); }} catch (_error) {{ oldAliases = []; }}
        var customerSuggestions = Array.from(new Set(
          Array.from(document.querySelectorAll('#overviewRows tr.colorRow[data-customer-label]'))
            .map(function(item) {{ return (item.getAttribute('data-customer-label') || '').trim(); }})
            .concat((window.mjetCmykOrders || []).map(function(order) {{ return String(order.customer || '').trim(); }}))
            .filter(Boolean)
        )).sort(function(a, b) {{ return a.localeCompare(b, 'de'); }});
        var customerOptions = customerSuggestions.map(function(name) {{ return '<option value="' + escapeHtml(name) + '"></option>'; }}).join('');
        var status = document.getElementById('entryStatus');
        var row = button.closest('tr');
        showDialog({{
          title: 'Farbe bearbeiten',
          body: '<label>Farbname<input id="renamedColor" value="' + escapeHtml(oldName) + '" maxlength="160" autocomplete="off"></label><label>Kunde optional<input id="renamedCustomer" list="existingCustomerNames" value="' + escapeHtml(oldCustomer) + '" maxlength="160" placeholder="Kundennamen eingeben oder auswählen"><datalist id="existingCustomerNames">' + customerOptions + '</datalist></label><label>Weitere Namen / Dubletten<textarea id="renamedAliases" rows="3" placeholder="Je Zeile ein weiterer Name">' + escapeHtml(oldAliases.join("\\n")) + '</textarea></label><p>Einträge mit diesen Namen werden in der Übersicht zusammengeführt. Die CCT-Dateien bleiben unverändert.</p>',
          okText: 'Speichern',
          returnInputs: true
        }}).then(function(values) {{
          if (values === null) return;
          var newName = String(values.renamedColor || '').trim();
          var customerName = String(values.renamedCustomer || '').trim();
          var aliasText = String(values.renamedAliases || '').trim();
          if (!newName) {{
            status.textContent = 'Bitte einen Farbnamen eintragen.';
            return;
          }}
          status.textContent = 'Änderungen werden gespeichert...';
          postHelper({rename_url_json}, {{ farbe: oldName, neuer_name: newName, kunde: customerName, aliase: aliasText }})
            .then(function(payload) {{
              status.textContent = payloadMessage(payload, 'Farbname korrigiert.');
              if (!row) return;
              row.querySelector('.colorNameText').textContent = newName;
              row.querySelectorAll('[data-name]').forEach(function(item) {{ item.setAttribute('data-name', newName); }});
              row.querySelectorAll('[data-color]').forEach(function(item) {{ item.setAttribute('data-color', newName); }});
              row.querySelector('.colorNameText').title = newName;
              row.setAttribute('data-customer', customerName);
              row.setAttribute('data-customer-label', customerName);
              var renameButton = row.querySelector('.renameColor');
              if (renameButton) {{
                renameButton.setAttribute('data-customer', customerName);
                renameButton.setAttribute('data-aliases', JSON.stringify(payload.aliases || []));
              }}
              var mergedNames = aliasText.split(/[\\r\\n;]+/).concat([newName]).map(function(value) {{ return String(value || '').replace(/\\s+/g, ' ').trim().toLocaleLowerCase(); }});
              document.querySelectorAll('#overviewRows tr.colorRow').forEach(function(otherRow) {{
                if (otherRow === row) return;
                var otherName = (otherRow.querySelector('.colorNameText') || {{ textContent: '' }}).textContent.replace(/\\s+/g, ' ').trim().toLocaleLowerCase();
                if (mergedNames.indexOf(otherName) >= 0) {{
                  otherRow.remove();
                  window.mjetSpotColorRows = (window.mjetSpotColorRows || []).filter(function(item) {{ return item !== otherRow; }});
                }}
              }});
              var countLabel = document.querySelector('.colorCount');
              var mergedCount = parseInt(payload.merged_duplicates || '0', 10) || 0;
              if (countLabel && mergedCount) {{
                var colorCountMatch = countLabel.textContent.match(/(\\d+)/);
                if (colorCountMatch) countLabel.textContent = '· Farben gesamt: ' + Math.max(0, parseInt(colorCountMatch[1], 10) - mergedCount);
              }}
              var swatch = row.querySelector('.customerGlow');
              if (swatch) swatch.title = newName + ' · ' + (swatch.getAttribute('data-cmyk') || '');
              var skNames = Array.from(row.querySelectorAll('.skItem strong')).map(function(item) {{ return item.textContent; }}).join(' ');
              row.setAttribute('data-color-search', newName + ' ' + customerName + ' ' + (row.querySelector('.cmykCell') || {{ textContent: '' }}).textContent + ' ' + skNames);
              refreshRowSearchText(row);
              renderCmykOrders(window.mjetCmykOrders || []);
              applyColorSearch();
              sortMachineCards();
            }})
            .catch(function(error) {{ status.textContent = 'Farbname nicht korrigiert: ' + friendlyFetchError(error); }});
        }});
      }});
    }});
    document.querySelectorAll('.addSk').forEach(function(button) {{
      button.addEventListener('click', function() {{
        var color = button.getAttribute('data-color') || '';
        var cmyk = button.getAttribute('data-cmyk') || 'nicht erfasst';
        var skState = parseSkState(button);
        var status = document.getElementById('entryStatus');
        showDialog({{
	          title: 'Betroffene Eindruckvorlagen',
	          body: skDialogBody(color, skState),
	          okText: 'Hinzufügen',
	          returnInput: true
	        }}).then(function(sk) {{
          if (sk === null) {{
            return;
          }}
          sk = String(sk).trim();
          if (!sk) {{
            status.textContent = 'Bitte eine SK-Nr. eintragen.';
            return;
          }}
          status.textContent = 'SK wird hinzugefügt...';
          postHelper({sk_add_url_json}, {{ farbe: color, sk: sk }})
            .then(function(payload) {{
              status.textContent = payloadMessage(payload, 'SK hinzugefügt.');
              appendSkRow(color, sk, cmyk);
            }})
            .catch(function(error) {{
              status.textContent = 'SK nicht gespeichert: ' + friendlyFetchError(error);
              checkConnection();
            }});
        }});
      }});
    }});
    function handleWorkflowClick() {{
        var button = this;
        var action = button.getAttribute('data-action') || '';
        var color = button.getAttribute('data-color') || '';
        var cmyk = button.getAttribute('data-cmyk') || 'nicht erfasst';
        var status = document.getElementById('entryStatus');
        var url = '';
        var dialog = null;
        if (action === 'printed') {{
          url = {sk_printed_url_json};
        }} else if (action === 'template') {{
          url = {sk_template_url_json};
          var skState = parseSkState(button);
          dialog = {{
            title: 'Übernahmen verwalten',
            body: transferDialogBody(color, cmyk, skState),
            okText: 'Speichern'
          }};
        }} else if (action === 'notPrintable') {{
          url = {not_printable_url_json};
          var skStateForBlock = parseSkState(button).map(function(item) {{ return item.sk; }}).filter(Boolean).join('<br>');
          dialog = {{
            title: 'Auf MJET nicht druckbar',
            body: '<p><strong>Farbe:</strong><br>' + escapeHtml(color) + '</p><p><strong>CMYK:</strong><br>' + escapeHtml(cmyk) + '</p>' + (skStateForBlock ? '<p><strong>Betroffene SK:</strong><br>' + skStateForBlock + '</p>' : '') + '<label>Grund<textarea id="notPrintableReason" rows="4" required></textarea></label>',
            okText: 'Als nicht druckbar markieren'
          }};
        }} else if (action === 'clearNotPrintable') {{
          url = {not_printable_url_json};
          dialog = {{
            title: 'Nicht-druckbar-Status aufheben',
            body: '<p><strong>Farbe:</strong><br>' + escapeHtml(color) + '</p><p>Der bisherige Grund bleibt in der Historie erhalten.</p><label>Bearbeitet durch:<input id="clearNotPrintableBy" autocomplete="off"></label>',
            okText: 'Status aufheben'
          }};
        }} else {{
          return;
        }}
        var confirmation = action === 'printed' ? Promise.resolve(true) : showDialog(dialog);
        confirmation.then(function(confirmed) {{
          if (!confirmed) {{
            return;
          }}
          status.textContent = 'Status wird gespeichert...';
          var data = {{ farbe: color }};
          if (action === 'template') {{
            var selectedSk = Array.from(document.querySelectorAll('.transferSk:checked')).map(function(input) {{ return input.value; }});
            if (!selectedSk.length) {{
              status.textContent = 'Keine offene SK ausgewählt.';
              return;
            }}
            var templateChecked = document.getElementById('transferTemplate') && document.getElementById('transferTemplate').checked;
            var portalChecked = document.getElementById('transferPortal') && document.getElementById('transferPortal').checked;
            if (!templateChecked && !portalChecked) {{
              status.textContent = 'Bitte mindestens eine Übernahmeart auswählen.';
              return;
            }}
            data.template_updated = templateChecked ? '1' : '';
            data.portal_informed = portalChecked ? '1' : '';
            data.completed_by = document.getElementById('transferBy') ? document.getElementById('transferBy').value : '';
            data.note = document.getElementById('transferNote') ? document.getElementById('transferNote').value : '';
            Promise.all(selectedSk.map(function(sk) {{
              var skData = Object.assign({{}}, data, {{ sk: sk }});
              return postHelper(url, skData);
            }}))
            .then(function(payloads) {{
              status.textContent = payloads.length + ' Übernahme(n) gespeichert.';
              window.setTimeout(function() {{ window.location.reload(); }}, 700);
            }})
            .catch(function(error) {{
              status.textContent = 'Status nicht gespeichert: ' + friendlyFetchError(error);
              checkConnection();
            }});
            return;
          }}
          if (action === 'notPrintable') {{
            var reasonInput = document.getElementById('notPrintableReason');
            var reason = reasonInput ? reasonInput.value.trim() : '';
            if (!reason) {{
              status.textContent = 'Bitte einen Grund eintragen.';
              return;
            }}
            data.reason = reason;
          }} else if (action === 'clearNotPrintable') {{
            data.clear = '1';
            data.completed_by = document.getElementById('clearNotPrintableBy') ? document.getElementById('clearNotPrintableBy').value : '';
          }}
          postHelper(url, data)
            .then(function(payload) {{
              var row = button.closest('tr');
              status.textContent = payloadMessage(payload, 'Status gespeichert.');
              if (action === 'printed') {{
                row.cells[4].innerHTML = '<div class="printDecision"><span class="printChoice printable active">✓ Druckbar</span></div>';
                var notPrintableButton = createWorkflowButton('notPrintable', color, '', cmyk, 'Status ändern', 'printChoice notPrintable workflow detailStatusChange');
                var skButtonForBlock = row.querySelector('.skPanelButton');
                if (skButtonForBlock) {{
                  notPrintableButton.setAttribute('data-sk-state', skButtonForBlock.getAttribute('data-sk-state') || '[]');
                }}
                row.cells[4].querySelector('.printDecision').appendChild(notPrintableButton);
                var transferCell = row.cells[6];
                var skState = skButtonForBlock ? parseSkState(skButtonForBlock) : [];
                var doneCount = skState.filter(function(item) {{ return !!item.completed; }}).length;
                var openCount = Math.max(0, skState.length - doneCount);
                var transferButton = createWorkflowButton('template', color, '', cmyk, 'Übernahmen verwalten', 'workflow danger');
                transferButton.setAttribute('data-open-count', String(openCount));
                transferButton.setAttribute('data-sk-state', JSON.stringify(skState));
                transferCell.appendChild(transferButton);
                row.classList.remove('machine-pending');
                row.classList.add(skState.length && doneCount === skState.length ? 'machine-transferred' : 'machine-printed');
                sortMachineCards();
              }} else if (action === 'notPrintable' || action === 'clearNotPrintable') {{
                window.setTimeout(function() {{ window.location.reload(); }}, 500);
              }}
              refreshRowSearchText(row);
              applyColorSearch();
              updateSummaries();
            }})
            .catch(function(error) {{
              status.textContent = 'Status nicht gespeichert: ' + friendlyFetchError(error);
              checkConnection();
            }});
        }});
    }}
    document.querySelectorAll('.workflow').forEach(bindWorkflowButton);
    (function() {{
      var clicks = 0;
      var timer = null;
      document.getElementById('title').addEventListener('click', function() {{
        clicks += 1;
        window.clearTimeout(timer);
        timer = window.setTimeout(function() {{ clicks = 0; }}, 1800);
        if (clicks >= 5) {{
          document.body.classList.toggle('admin');
          document.getElementById('entryStatus').textContent = document.body.classList.contains('admin')
            ? 'Adminmodus aktiv: Einträge können ausgeblendet werden.'
            : '';
          clicks = 0;
        }}
      }});
    }})();
    document.querySelector('.entry').addEventListener('submit', function(event) {{
      if (!window.fetch) {{
        return;
      }}
      event.preventDefault();
      var input = document.getElementById('farbe');
      var status = document.getElementById('entryStatus');
      var value = input.value.trim();
      if (!value) {{
        status.textContent = 'Bitte eine Farbbezeichnung eintragen.';
        return;
      }}
      status.textContent = 'Eintrag wird gesendet...';
      postHelper({submit_url_json}, {{ farbe: value }})
      .then(function(payload) {{
        status.textContent = payloadMessage(payload, 'Kundenfarbe eingetragen.');
        input.value = '';
        checkConnection();
        window.setTimeout(function() {{ window.location.reload(); }}, 900);
      }})
      .catch(function(error) {{
        status.textContent = 'Eintrag nicht gespeichert: ' + friendlyFetchError(error);
        checkConnection();
      }});
    }});
    var prepressForm = document.getElementById('prepressNoteForm');
    var prepressNoteList = document.getElementById('prepressNoteList');
    function prepressNoteHtml(note) {{
      note = note || {{}};
      var id = escapeHtml(note.id || '');
      var title = escapeHtml(note.title || 'Ohne Titel');
      var text = escapeHtml(note.text || '');
      var metaParts = [];
      if (note.customer) metaParts.push('Kunde: ' + escapeHtml(note.customer));
      if (note.color) metaParts.push('Farbe: ' + escapeHtml(note.color));
      if (note.sk_number) metaParts.push('SK: ' + escapeHtml(note.sk_number));
      var meta = metaParts.length ? metaParts.join(' · ') : 'kein direkter Farb-/SK-Bezug';
      var created = 'Erstellt: ' + escapeHtml(note.created_at || 'nicht erfasst');
      if (note.created_by) created += ' · ' + escapeHtml(note.created_by);
      var done = String(note.status || '').toLowerCase() === 'erledigt';
      var statusText = done ? '✓ übernommen ' + escapeHtml(note.completed_at || '') : 'offen';
      if (done && note.completed_by) statusText += ' · ' + escapeHtml(note.completed_by);
      var action = done ? '' : '<button type="button" class="completePrepressNote" data-note-id="' + id + '">Als übernommen markieren</button>';
      return '<div class="prepressNote ' + (done ? 'done' : 'open') + '" data-note-id="' + id + '">'
        + '<strong>' + title + '</strong>'
        + '<p>' + text + '</p>'
        + '<div class="skMeta">' + meta + '</div>'
        + '<div class="skMeta">' + created + '</div>'
        + '<div class="prepressNoteStatus">' + statusText + '</div>'
        + action
        + '</div>';
    }}
    function upsertPrepressNote(note) {{
      if (!prepressNoteList || !note || !note.id) return;
      var existing = null;
      prepressNoteList.querySelectorAll('.prepressNote[data-note-id]').forEach(function(item) {{
        if ((item.getAttribute('data-note-id') || '') === String(note.id)) {{
          existing = item;
        }}
      }});
      var html = prepressNoteHtml(note);
      if (existing) {{
        existing.outerHTML = html;
        return;
      }}
      if (prepressNoteList.querySelector('.muted')) {{
        prepressNoteList.innerHTML = '';
      }}
      prepressNoteList.insertAdjacentHTML('beforeend', html);
      var count = document.getElementById('prepressNoteCount');
      if (count) count.textContent = String(prepressNoteList.querySelectorAll('.prepressNote').length);
    }}
    if (prepressForm) {{
      prepressForm.addEventListener('submit', function(event) {{
        event.preventDefault();
        var status = document.getElementById('entryStatus');
        var formData = new FormData(prepressForm);
        var title = String(formData.get('title') || '').trim();
        var text = String(formData.get('text') || '').trim();
        if (!title || !text) {{
          status.textContent = 'Bitte Titel und Information für den Hinweis eintragen.';
          return;
        }}
        status.textContent = 'Vorstufen-Hinweis wird gespeichert...';
        postHelper({prepress_note_url_json}, {{
          title: title,
          text: text,
          customer: formData.get('customer') || '',
          color: formData.get('color') || '',
          sk: formData.get('sk') || '',
          created_by: formData.get('created_by') || ''
        }})
          .then(function(payload) {{
            status.textContent = payloadMessage(payload, 'Vorstufen-Hinweis gespeichert.');
            upsertPrepressNote(payload.note);
            prepressForm.reset();
            document.body.classList.add('detailMode');
            syncViewMode();
          }})
          .catch(function(error) {{
            status.textContent = 'Vorstufen-Hinweis konnte nicht gespeichert werden: ' + friendlyFetchError(error);
          }});
      }});
    }}
    if (prepressNoteList) {{
      prepressNoteList.addEventListener('click', function(event) {{
        var button = event.target.closest('.completePrepressNote');
        if (!button || !prepressNoteList.contains(button)) return;
        var status = document.getElementById('entryStatus');
        showDialog({{
          title: 'Hinweis übernehmen?',
          body: '<p>Vorstufen-Hinweis als übernommen markieren.</p><label>Übernommen von:<input id="prepressDoneBy" autocomplete="off"></label>',
          okText: 'Als übernommen markieren'
        }}).then(function(confirmed) {{
          if (!confirmed) return;
          status.textContent = 'Vorstufen-Hinweis wird aktualisiert...';
          postHelper({prepress_note_done_url_json}, {{
            note_id: button.getAttribute('data-note-id') || '',
            completed_by: document.getElementById('prepressDoneBy') ? document.getElementById('prepressDoneBy').value : ''
          }})
            .then(function(payload) {{
              status.textContent = payloadMessage(payload, 'Vorstufen-Hinweis übernommen.');
              upsertPrepressNote(payload.note);
              document.body.classList.add('detailMode');
              syncViewMode();
            }})
            .catch(function(error) {{
              status.textContent = 'Vorstufen-Hinweis konnte nicht aktualisiert werden: ' + friendlyFetchError(error);
            }});
        }});
      }});
    }}
  </script>
</body>
</html>
"""
        html_path.parent.mkdir(parents=True, exist_ok=True)
        temp_html = html_path.with_suffix(html_path.suffix + ".tmp")
        temp_html.write_text(document, encoding="utf-8")
        os.replace(temp_html, html_path)
        self.logger.log(f"Farbübersicht HTML geschrieben: {html_path}")

    def _color_request_submit_url(self) -> str:
        configured = str(self.config.get("color_request_submit_url", "")).strip()
        if configured:
            return configured
        host = socket.gethostname() or "localhost"
        port = int(self.config.get("color_request_server_port", 8765))
        return f"http://{host}:{port}/farbe"

    def _safe_mtime(self, path: Path) -> float:
        try:
            return path.stat().st_mtime
        except Exception:
            return 0.0

    def _write_master_atomically(
        self,
        master_path: Path,
        backup_dir: Path,
        entries: list[ET.Element],
    ) -> None:
        root = ET.Element(
            f"{{{COLOR_NS}}}ColorTable",
            {
                "Name": "mprint4c-master",
                "Version": "3",
            },
        )
        for entry in entries:
            root.append(copy.deepcopy(entry))

        master_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix="mprint4c-master-",
            suffix=".tmp",
            dir=str(master_path.parent),
        )
        os.close(fd)
        temp_path = Path(temp_name)

        try:
            ET.ElementTree(root).write(
                temp_path,
                encoding="utf-8",
                xml_declaration=True,
                short_empty_elements=True,
            )
            ET.parse(temp_path)

            if master_path.exists():
                backup_name = f"{master_path.stem}_{filename_stamp()}{master_path.suffix}"
                backup_path = backup_dir / backup_name
                shutil.copy2(master_path, backup_path)
                self.logger.log(f"Master Backup erstellt: {backup_path}")
            else:
                self.logger.log("Keine alte Masterdatei vorhanden, Backup übersprungen")

            os.replace(temp_path, master_path)
            self.logger.log(f"Master geschrieben: {master_path}")
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except Exception:
                    pass

    def _check_cos(self, cos_path: Path) -> CosCheckResult:
        result = CosCheckResult()

        if not cos_path.exists():
            error = f"ColorGate .cos fehlt: {cos_path}"
            self.logger.log(error, "ERROR")
            result.errors.append(error)
            return result

        try:
            raw = cos_path.read_bytes()
        except Exception as exc:
            error = f"ColorGate .cos konnte nicht gelesen werden: {exc}"
            self.logger.log(error, "ERROR")
            result.errors.append(error)
            return result

        decoded_texts = self._decode_cos_bytes(raw)
        display_text = "\n".join(decoded_texts)
        normalized = "\n".join(self._normalize_for_search(text) for text in decoded_texts)
        expected_master = self._normalize_for_search(self.config["expected_master_path"])
        expected_master_name = self._normalize_for_search(Path(self.config["expected_master_path"]).name)

        for profile in self.config.get("expected_profiles", []):
            profile_norm = self._normalize_for_search(profile)
            if profile_norm in normalized:
                result.profiles.append(profile)
            else:
                error = f"Profil fehlt in .cos: {profile}"
                result.errors.append(error)
                self.logger.log(error, "ERROR")

        master_path_found = expected_master in normalized if expected_master else False
        master_name_found = expected_master_name in normalized if expected_master_name else False
        if master_path_found:
            result.master_hits.append(str(self.config["expected_master_path"]))
        if master_name_found:
            result.master_hits.append(Path(self.config["expected_master_path"]).name)

        result.master_snippets = self._extract_snippets(display_text, "mprint4c-master.cct")
        result.autoreplace_snippets = self._extract_snippets(display_text, "autoreplace")

        if not master_path_found and not master_name_found:
            error = "Masterpfad/Masterdatei nicht in .cos gefunden"
            result.errors.append(error)
            self.logger.log(error, "ERROR")

        if not self._has_autoreplace_true(normalized):
            warning = "AutoReplace nicht eindeutig geprüft"
            result.warnings.append(warning)
            self.logger.log(warning, "WARNING")

        if result.master_hits:
            self.logger.log(f"Master in .cos gefunden: {', '.join(result.master_hits)}")
        if result.autoreplace_snippets:
            self.logger.log("AutoReplace-Hinweise in .cos gefunden")

        return result

    def _decode_cos_bytes(self, raw: bytes) -> list[str]:
        texts: list[str] = []
        for encoding in ("utf-8", "utf-16-le", "latin-1"):
            try:
                text = raw.decode(encoding, errors="ignore")
            except Exception:
                continue
            text = text.replace("\x00", "")
            text = re.sub(r"[ \t]+", " ", text)
            if text.strip() and text not in texts:
                texts.append(text)
        return texts or [raw.decode("latin-1", errors="ignore").replace("\x00", "")]

    def _normalize_for_search(self, text: str) -> str:
        normalized = text.replace("\x00", "").replace("/", "\\").replace("\r\n", "\n").lower()
        normalized = re.sub(r"\\+", r"\\", normalized)
        return normalized

    def _has_autoreplace_true(self, text: str) -> bool:
        return bool(
            re.search(r"autoreplace.{0,160}(true|1|yes)", text, re.IGNORECASE | re.DOTALL)
        )

    def _extract_snippets(self, text: str, needle: str, limit: int = 8) -> list[str]:
        snippets: list[str] = []
        pattern = re.compile(re.escape(needle), re.IGNORECASE)
        for match in pattern.finditer(text):
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 140)
            snippet = re.sub(r"\s+", " ", text[start:end]).strip()
            if snippet and snippet not in snippets:
                snippets.append(snippet)
            if len(snippets) >= limit:
                break
        return snippets


class SafeCleaner:
    def __init__(self, config: dict, logger: HelperLogger):
        self.config = config
        self.logger = logger

    def output_status(self) -> tuple[str, str]:
        directory = as_path(self.config["output_printdata_dir"])
        if not directory.exists():
            return "red", "fehlt"
        files = self._files_only(directory)
        if not files:
            return "green", "leer"
        delay = int(self.config.get("output_clean_delay_seconds", 120))
        newest_age = min(time.time() - self._safe_stat_mtime(path) for path in files)
        if newest_age < delay:
            remaining = max(0, int(delay - newest_age))
            return "yellow", f"wartet {remaining}s"
        return "yellow", "enthält Daten"

    def jobdir_status(self) -> tuple[str, str]:
        directory = as_path(self.config["colorgate_jobdir"])
        if not directory.exists():
            return "red", "fehlt"
        files = self._files_only(directory)
        if files:
            return "yellow", f"{len(files)} Datei(en)"
        return "green", "aufgeräumt"

    def clean_output(
        self,
        manual: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> tuple[int, list[str]]:
        directory = as_path(self.config["output_printdata_dir"])
        delay = int(self.config.get("output_clean_delay_seconds", 120))
        return self._clean_directory(
            directory,
            delay,
            preferred_output=True,
            label="OUTPUT_PRINTDATA",
            cancel_event=cancel_event,
        )

    def clean_jobdir(self, cancel_event: threading.Event | None = None) -> tuple[int, list[str]]:
        directory = as_path(self.config["colorgate_jobdir"])
        delay = int(self.config.get("output_clean_delay_seconds", 120))
        return self._clean_directory(
            directory,
            delay,
            preferred_output=False,
            label="JobDir",
            cancel_event=cancel_event,
        )

    def contains_files(self, directory_value: str) -> bool:
        directory = as_path(directory_value)
        return directory.exists() and bool(self._files_only(directory))

    def _clean_directory(
        self,
        directory: Path,
        delay_seconds: int,
        preferred_output: bool,
        label: str,
        cancel_event: threading.Event | None = None,
    ) -> tuple[int, list[str]]:
        if not directory.exists():
            message = f"{label} fehlt: {directory}"
            self.logger.log(message, "ERROR")
            return 0, [message]

        files = self._files_only(directory)
        if preferred_output:
            preferred = [path for path in files if path.suffix.lower() in PREFERRED_OUTPUT_SUFFIXES]
            targets = preferred if preferred else files
        else:
            targets = files

        deleted = 0
        skipped: list[str] = []
        now = time.time()

        for path in targets:
            if cancel_event and cancel_event.is_set():
                skipped.append("Aufräumen abgebrochen")
                self.logger.log(f"{label}: Aufräumen abgebrochen", "WARNING")
                break
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            except Exception as exc:
                skipped.append(f"{path.name}: Status nicht lesbar ({exc})")
                continue

            age = now - stat.st_mtime
            if age < delay_seconds:
                skipped.append(f"{path.name}: noch nicht alt genug ({int(age)}s)")
                continue

            if cancel_event and cancel_event.is_set():
                skipped.append("Aufräumen abgebrochen")
                self.logger.log(f"{label}: Aufräumen abgebrochen", "WARNING")
                break
            if not self._is_size_stable(path, cancel_event=cancel_event):
                skipped.append(f"{path.name}: wird wahrscheinlich noch geschrieben")
                continue

            try:
                path.unlink()
                deleted += 1
                self.logger.log(f"{label} gelöscht: {path}")
            except Exception as exc:
                skipped.append(f"{path.name}: konnte nicht gelöscht werden ({exc})")
                self.logger.log(f"{label} konnte nicht gelöscht werden: {path} ({exc})", "ERROR")

        if deleted == 0 and not skipped:
            self.logger.log(f"{label}: nichts zu löschen")
        return deleted, skipped

    def _is_size_stable(
        self,
        path: Path,
        cancel_event: threading.Event | None = None,
    ) -> bool:
        try:
            size_before = path.stat().st_size
            for _ in range(20):
                if cancel_event and cancel_event.is_set():
                    return False
                time.sleep(0.1)
            size_after = path.stat().st_size
            return size_before == size_after
        except FileNotFoundError:
            return False
        except Exception:
            return False

    def _files_only(self, directory: Path) -> list[Path]:
        try:
            return [path for path in directory.iterdir() if path.is_file()]
        except Exception:
            return []

    def _safe_stat_mtime(self, path: Path) -> float:
        try:
            return path.stat().st_mtime
        except Exception:
            return time.time()


class SafeCalculator:
    OPS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.USub: operator.neg,
        ast.UAdd: operator.pos,
    }

    def evaluate(self, expression: str) -> float:
        expression = expression.strip().replace(",", ".")
        if not expression:
            raise ValueError("Leerer Ausdruck")
        if len(expression) > 120:
            raise ValueError("Ausdruck zu lang")
        tree = ast.parse(expression, mode="eval")
        return self._eval_node(tree.body)

    def _eval_node(self, node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in self.OPS:
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                raise ValueError("Division durch 0")
            return float(self.OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in self.OPS:
            return float(self.OPS[type(node.op)](self._eval_node(node.operand)))
        raise ValueError("Nur Zahlen, + - * / und Klammern sind erlaubt")

    def pt_to_mm(self, value: float) -> float:
        return value * 25.4 / 72.0

    def mm_to_pt(self, value: float) -> float:
        return value * 72.0 / 25.4


class ColorRequestServer:
    def __init__(self, config: dict, logger: HelperLogger, color_manager: ColorTableManager):
        self.config = config
        self.logger = logger
        self.color_manager = color_manager
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.config.get("color_request_server_enabled", True):
            return

        host = str(self.config.get("color_request_server_host", "0.0.0.0"))
        port = int(self.config.get("color_request_server_port", 8765))
        color_manager = self.color_manager
        logger = self.logger
        idempotency_guard = threading.Lock()
        idempotency_locks: dict[str, threading.Lock] = {}
        idempotency_results: dict[str, tuple[str, str, object, int]] = {}

        class Handler(BaseHTTPRequestHandler):
            def do_OPTIONS(self) -> None:
                self.send_response(204)
                self._send_common_headers(0, "text/plain; charset=utf-8")
                self.end_headers()

            def do_POST(self) -> None:
                path = self.path.split("?", 1)[0]
                if path not in {
                    "/farbe",
                    "/farbe-loeschen",
                    "/farbe-ausblenden",
                    "/farbe-umbenennen",
                    "/sk-hinzufuegen",
                    "/sk-gedruckt",
                    "/sk-uebernommen",
                    "/farbe-nicht-druckbar",
                    "/vorstufen-hinweis",
                    "/vorstufen-hinweis-erledigt",
                    "/cmyk-auftrag",
                    "/cmyk-status",
                    "/cmyk-info",
                    "/cmyk-ausblenden",
                }:
                    self.send_error(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = self.rfile.read(min(length, 8192)).decode("utf-8", errors="replace")
                    values = parse_qs(body)
                    request_id = values.get("request_id", [""])[0].strip()[:100]
                    if request_id:
                        signature = (path, hashlib.sha256(body.encode("utf-8")).hexdigest())
                        with idempotency_guard:
                            request_lock = idempotency_locks.setdefault(request_id, threading.Lock())
                        request_lock.acquire()
                        with idempotency_guard:
                            cached = idempotency_results.get(request_id)
                        if cached:
                            if cached[:2] != signature:
                                self._request_lock = request_lock
                                self._request_id = request_id
                                self._request_signature = signature
                                self._send_json({"ok": False, "message": "Anfragekennung wurde bereits für eine andere Änderung verwendet."}, status=409)
                            else:
                                self._request_lock = request_lock
                                self._request_id = request_id
                                self._request_signature = signature
                                self._send_json(cached[2], status=cached[3])
                            return
                        self._request_lock = request_lock
                        self._request_id = request_id
                        self._request_signature = signature
                    color_name = values.get("farbe", [""])[0]
                    sk_number = values.get("sk", [""])[0]
                    template_updated = bool(values.get("template_updated", [""])[0].strip())
                    portal_informed = bool(values.get("portal_informed", [""])[0].strip())
                    completed_by = values.get("completed_by", [""])[0]
                    note = values.get("note", [""])[0]
                    reason = values.get("reason", [""])[0]
                    clear_flag = bool(values.get("clear", [""])[0].strip())
                    if path == "/cmyk-auftrag":
                        result = color_manager.add_cmyk_order(
                            values.get("customer", [""])[0],
                            values.get("sk", [""])[0],
                            machine_info=values.get("machine_info", [""])[0],
                            created_by=values.get("created_by", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/cmyk-status":
                        result = color_manager.update_cmyk_order(
                            values.get("order_id", [""])[0],
                            status=values.get("status", [""])[0],
                            changed_by=values.get("changed_by", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/cmyk-info":
                        result = color_manager.update_cmyk_order(
                            values.get("order_id", [""])[0],
                            machine_info=values.get("machine_info", [""])[0],
                            changed_by=values.get("changed_by", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/cmyk-ausblenden":
                        hidden_value = values.get("hidden", ["1"])[0].strip().casefold()
                        result = color_manager.set_cmyk_order_hidden(
                            values.get("order_id", [""])[0],
                            hidden=hidden_value not in {"0", "false", "nein"},
                            changed_by=values.get("changed_by", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path in {"/farbe-loeschen", "/farbe-ausblenden"}:
                        if not color_name.strip():
                            self._send_json({"ok": False, "message": "Keine Farbbezeichnung übergeben."}, status=400)
                            return
                        message = color_manager.hide_overview_color(color_name)
                        self._send_json({"ok": True, "message": message})
                        return
                    if path == "/farbe":
                        if not color_name.strip():
                            self._send_json({"ok": False, "message": "Bitte eine Farbbezeichnung eintragen."}, status=400)
                            return
                        if len(re.sub(r"\s+", " ", color_name).strip()) > 160:
                            self._send_json({"ok": False, "message": "Die Farbbezeichnung ist zu lang."}, status=400)
                            return
                        message = color_manager.add_requested_color(color_name)
                        if message.startswith("Kundenfarbe ist bereits"):
                            self._send_json({"ok": False, "message": message}, status=409)
                            return
                        self._send_json({"ok": True, "message": message})
                        return
                    if path == "/farbe-umbenennen":
                        result = color_manager.rename_overview_color(
                            color_name,
                            values.get("neuer_name", [""])[0],
                            values.get("kunde", [""])[0],
                            aliases=values.get("aliase", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/farbe-nicht-druckbar":
                        if clear_flag:
                            result = color_manager.clear_color_not_printable(color_name, completed_by=completed_by)
                        else:
                            result = color_manager.set_color_not_printable(color_name, reason=reason, completed_by=completed_by)
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/vorstufen-hinweis":
                        result = color_manager.add_prepress_note(
                            values.get("title", [""])[0],
                            values.get("text", [""])[0],
                            customer=values.get("customer", [""])[0],
                            color_name=values.get("color", [""])[0],
                            sk_number=values.get("sk", [""])[0],
                            created_by=values.get("created_by", [""])[0],
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/vorstufen-hinweis-erledigt":
                        result = color_manager.complete_prepress_note(
                            values.get("note_id", [""])[0],
                            completed_by=completed_by,
                        )
                        self._send_json(result, status=int(result.get("status", 200)))
                        return
                    if path == "/sk-hinzufuegen":
                        result = color_manager.add_sk_assignment(color_name, sk_number)
                    elif path == "/sk-gedruckt":
                        result = color_manager.mark_sk_printed(color_name, sk_number)
                    else:
                        result = color_manager.mark_template_updated(
                            color_name,
                            sk_number,
                            template_updated=template_updated,
                            portal_informed=portal_informed,
                            completed_by=completed_by,
                            note=note,
                        )
                    self._send_json(result, status=int(result.get("status", 200)))
                except Exception as exc:
                    logger.log(f"Kundenfarbe konnte nicht übernommen werden: {exc}", "ERROR")
                    self._send_json({"ok": False, "message": f"Fehler: {exc}"}, status=500)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0]
                if color_manager.config.get("ui_preview_mode") and path in {"/", "/preview"}:
                    preview_path = as_path(color_manager.config.get("color_overview_html", ""))
                    try:
                        self._send_text(preview_path.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")
                    except Exception as exc:
                        self._send_text(f"Preview konnte nicht geladen werden: {exc}", status=500)
                    return
                if path == "/status":
                    self._send_text(f"{APP_NAME} bereit")
                    return
                if path == "/api/colors":
                    try:
                        self._send_json(color_manager.export_color_records())
                    except Exception as exc:
                        logger.log(f"Farb-API konnte nicht gelesen werden: {exc}", "ERROR")
                        self._send_json({"ok": False, "message": f"Fehler: {exc}"}, status=500)
                    return
                if path == "/api/cmyk-orders":
                    try:
                        self._send_json({"orders": color_manager._read_cmyk_orders()})
                    except Exception as exc:
                        logger.log(f"CMYK-Aufträge konnten nicht gelesen werden: {exc}", "ERROR")
                        self._send_json({"ok": False, "message": "CMYK-Aufträge konnten nicht gelesen werden."}, status=500)
                    return
                self.send_error(404)

            def log_message(self, _format: str, *_args: object) -> None:
                return

            def _send_text(
                self,
                text: str,
                status: int = 200,
                content_type: str = "text/plain; charset=utf-8",
            ) -> None:
                data = text.encode("utf-8")
                self.send_response(status)
                self._send_common_headers(len(data), content_type)
                self.end_headers()
                self.wfile.write(data)

            def _send_json(self, payload: object, status: int = 200) -> None:
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                request_lock = getattr(self, "_request_lock", None)
                if request_lock is not None:
                    with idempotency_guard:
                        idempotency_results[self._request_id] = (*self._request_signature, payload, status)
                        while len(idempotency_results) > 500:
                            oldest = next(iter(idempotency_results))
                            idempotency_results.pop(oldest, None)
                            idempotency_locks.pop(oldest, None)
                    self._request_lock = None
                    request_lock.release()
                self.send_response(status)
                self._send_common_headers(len(data), "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(data)

            def _send_common_headers(self, length: int, content_type: str) -> None:
                self.send_header("Content-Type", content_type)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS, GET")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Content-Length", str(length))

        try:
            self.server = ThreadingHTTPServer((host, port), Handler)
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.thread.start()
            self.logger.log(f"Kundenfarben-Empfang aktiv: {host}:{port}")
        except Exception as exc:
            self.server = None
            self.logger.log(f"Kundenfarben-Empfang konnte nicht gestartet werden: {exc}", "ERROR")

    def stop(self) -> None:
        if not self.server:
            return
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass
        self.server = None


class PreviewColorTableManager(ColorTableManager):
    def refresh_color_overview(self) -> None:
        csv_path = self._overview_csv_path()
        html_path = as_path(self.config.get("color_overview_html", ""))
        rows, _fields = self._read_color_overview_with_legacy(csv_path)
        self._write_color_overview_html(html_path, self._visible_overview_rows(rows))
        self._write_color_export(rows)


def _preview_sk(
    manager: ColorTableManager,
    sk_number: str,
    transfer_completed: bool = False,
    completed_by: str = "",
) -> dict[str, object]:
    return {
        "sk_number": sk_number,
        "printed": False,
        "printed_at": "",
        "approved": False,
        "approved_at": "",
        "template_updated": bool(transfer_completed),
        "template_updated_at": "2026-09-11 10:30:00" if transfer_completed else "",
        "portal_informed": bool(transfer_completed),
        "transfer_completed": bool(transfer_completed),
        "transfer_completed_at": "2026-09-11 10:30:00" if transfer_completed else "",
        "transfer_completed_by": completed_by,
        "transfer_note": "",
    }


def _preview_row(
    manager: ColorTableManager,
    color_id: str,
    name: str,
    cmyk: str,
    status: str,
    printed: bool = False,
    approved: bool = False,
    sks: list[dict[str, object]] | None = None,
    not_printable: bool = False,
    reason: str = "",
) -> dict[str, str]:
    assignments = sks or []
    printed_at = "2026-09-11 09:15:00" if printed else ""
    approved_at = "2026-09-11 09:45:00" if approved else ""
    done_count, total_count = manager._transfer_counts(assignments)
    transfer = manager._aggregate_assignment_transfer(assignments, manager._empty_transfer())
    events = manager._merge_history_events(
        "[]",
        printed=printed,
        printed_at=printed_at,
        approved=approved,
        approved_at=approved_at,
        transfer=transfer,
        assignments=assignments,
        not_printable=not_printable,
        not_printable_at="2026-09-11 11:10:00" if not_printable else "",
        not_printable_by="Marvin" if not_printable else "",
        not_printable_reason=reason,
    )
    return {
        "color_id": color_id,
        "Farbbezeichnung": name,
        "Status": status,
        "Angelegt am": "2026-09-11 08:00:00",
        "Gedruckt am": printed_at,
        "Abgeglichen am": now_stamp(),
        "CMYK": cmyk,
        "Einzelfarbe vorhanden": "ja",
        "In Masterdatei": "ja" if printed else "nein",
        "Letzter Abgleich": now_stamp(),
        "Quelle": "MPRINT",
        "created_at": "2026-09-11 08:00:00",
        "last_printed_at": printed_at,
        "last_synced_at": now_stamp(),
        "legacy_created_at": "",
        "legacy_printed_at": "",
        "sk_assignments": manager._dump_sk_assignments(assignments),
        "printed": "ja" if printed else "nein",
        "printed_at": printed_at,
        "approved": "ja" if approved else "nein",
        "approved_at": approved_at,
        "transfer": manager._dump_transfer(transfer),
        "not_printable": "ja" if not_printable else "nein",
        "not_printable_at": "2026-09-11 11:10:00" if not_printable else "",
        "not_printable_by": "Marvin" if not_printable else "",
        "not_printable_reason": reason,
        "approval_notification_json": "",
        "approval_mail_preview": "",
        "source": "MPRINT",
        "machine_values": "[]",
        "history_events": manager._dump_history_events(events),
        "_preview_done_count": str(done_count),
        "_preview_total_count": str(total_count),
    }


def _write_preview_data(config: dict, manager: ColorTableManager) -> None:
    csv_path = manager._overview_csv_path()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        _preview_row(manager, "CLR-900001", "MUSTERMANN ROT", "C 0 / M 90 / Y 80 / K 5", "Einzelfarbe vorhanden - Farbabgleich offen", sks=[_preview_sk(manager, "SK 100001")]),
        _preview_row(manager, "CLR-900002", "VOGT BLAU", "C 100 / M 60 / Y 10 / K 10", "MPRINT angepasst / druckbar", printed=True, sks=[_preview_sk(manager, "FOG_BAD_003")]),
        _preview_row(manager, "CLR-900006", "ADAM ROT", "C 5 / M 90 / Y 80 / K 5", "MPRINT angepasst / druckbar", printed=True, approved=True, sks=[_preview_sk(manager, "SK 400001"), _preview_sk(manager, "SK 400002")], not_printable=True, reason="Feine und fette schwarze Schriften im selben Eindruck - keine stabile gemeinsame Maschineneinstellung möglich."),
        _preview_row(manager, "CLR-900003", "ANDREAS GRUEN", "C 70 / M 0 / Y 90 / K 10", "MPRINT angepasst / druckbar", printed=True, approved=True, sks=[_preview_sk(manager, "SK 200010")]),
        _preview_row(manager, "CLR-900004", "FOGT BLAU MIT LANGER BEZEICHNUNG FUER MASCHINENTEST", "C 100 / M 60 / Y 10 / K 10", "MPRINT angepasst / druckbar", printed=True, approved=True, sks=[_preview_sk(manager, "FOG_BAD_003", True, "Marvin"), _preview_sk(manager, "FOG_BAD_011"), _preview_sk(manager, "FOG_BAD_020")]),
        _preview_row(manager, "CLR-900005", "ALLES ABGESCHLOSSEN", "C 30 / M 20 / Y 10 / K 0", "MPRINT angepasst / druckbar", printed=True, approved=True, sks=[_preview_sk(manager, "SK 300001", True, "Marvin"), _preview_sk(manager, "SK 300002", True, "Marvin")]),
        _preview_row(manager, "CLR-900007", "ADAM SCHWARZ LANGER GRUND", "C 80 / M 70 / Y 60 / K 100", "MPRINT angepasst / druckbar", printed=True, approved=True, sks=[_preview_sk(manager, "SK-SEHR-LANGE-123456789")], not_printable=True, reason="Sehr feine Negativschrift und massive Volltonflächen liegen in einer Anwendung zusammen. Die Maschine kann für diesen Eindruck nicht gleichzeitig scharf genug und flächig stabil genug eingestellt werden, ohne sichtbare Qualitätsverluste zu erzeugen."),
        _preview_row(manager, "CLR-900008", "SEHR HELLE FARBE", "C 0 / M 0 / Y 0 / K 0", "Noch nicht an MPRINT gedruckt"),
        _preview_row(manager, "CLR-900009", "TIEFSCHWARZ TEST", "C 80 / M 70 / Y 60 / K 100", "MPRINT angepasst / druckbar", printed=True, approved=True),
        _preview_row(manager, "CLR-900010", "OHNE CMYK WERT", "", "Noch nicht an MPRINT gedruckt"),
    ]
    fieldnames = [field for field in rows[0] if not field.startswith("_preview_")]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})
    manager._write_prepress_notes(
        [
            {
                "id": "NOTE-900001",
                "title": "Weinbiet Feldgrau",
                "text": "44 % Schwarz",
                "customer": "Weinbiet",
                "color": "Feldgrau",
                "sk_number": "SK 123456",
                "created_at": "2026-09-11 08:30:00",
                "created_by": "Marvin",
                "status": "offen",
                "completed_at": "",
                "completed_by": "",
                "history": [],
            }
        ]
    )


def _free_preview_port(start_port: int) -> int:
    for port in range(start_port, start_port + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    return start_port


def run_color_overview_preview(port: int = 8766) -> None:
    preview_root = Path(tempfile.mkdtemp(prefix="mjet-helper-preview-"))
    preview_port = _free_preview_port(port)
    config = dict(DEFAULT_CONFIG)
    config.update(
        {
            "ui_preview_mode": True,
            "color_request_server_host": "127.0.0.1",
            "color_request_server_port": preview_port,
            "color_request_submit_url": f"http://127.0.0.1:{preview_port}/farbe",
            "color_overview_csv": str(preview_root / "work" / "preview_colors.csv"),
            "legacy_color_overview_csv": "",
            "color_overview_html": str(preview_root / "preview.html"),
            "color_export_json": str(preview_root / "export" / "preview_colors.json"),
            "hidden_colors_json": str(preview_root / "config" / "hidden_colors.json"),
            "prepress_notes_json": str(preview_root / "work" / "prepress_notes.json"),
            "backup_dir": str(preview_root / "backup"),
            "single_color_dir": str(preview_root / "unused_single_colors"),
            "color_root": str(preview_root / "unused_color_root"),
            "master_cct": str(preview_root / "unused_color_root" / "mprint4c-master.cct"),
        }
    )
    logger = HelperLogger(config)
    manager = PreviewColorTableManager(config, logger)
    _write_preview_data(config, manager)
    manager.refresh_color_overview()
    server = ColorRequestServer(config, logger, manager)
    server.start()
    url = f"http://127.0.0.1:{preview_port}/preview"
    print("UI PREVIEW - keine Produktionsdaten", flush=True)
    print(f"Preview-URL: {url}", flush=True)
    print(f"Temporärer Preview-Ordner: {preview_root}", flush=True)
    print("Beenden mit Ctrl+C", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()
        shutil.rmtree(preview_root, ignore_errors=True)


class PdfReductionError(RuntimeError):
    pass


@dataclass
class PdfSpotColor:
    name: str
    cmyk: tuple[float, float, float, float]


class PdfReducer:
    def __init__(
        self,
        config: dict,
        logger: HelperLogger,
        status_callback: callable | None = None,
        cancel_event: threading.Event | None = None,
        variants_pt: list[float] | None = None,
        missing_codes_callback: callable | None = None,
        confirm_without_codes_callback: callable | None = None,
    ):
        self.config = config
        self.logger = logger
        self.status_callback = status_callback
        self.cancel_event = cancel_event or threading.Event()
        self.missing_codes_callback = missing_codes_callback
        self.confirm_without_codes_callback = confirm_without_codes_callback
        self.allow_without_codes = False
        self.dpi = int(config.get("pdf_reduce_dpi", 3600))
        self.detect_dpi = int(config.get("pdf_reduce_detect_dpi", 300))
        configured_variants = variants_pt if variants_pt is not None else config.get("pdf_reduce_variants_pt", [0.05, 0.07, 0.1, 0.15])
        self.variants = [float(value) for value in configured_variants]
        self.margin_mm = float(config.get("pdf_reduce_code_protect_margin_mm", 3.0))

    def reduce_pdf(self, pdf_path: Path) -> list[Path]:
        try:
            import fitz
            from PIL import Image, ImageChops, ImageFilter
        except Exception as exc:
            raise PdfReductionError(
                "PDF-Reduktion braucht PyMuPDF und Pillow. Bitte mit PyInstaller einpacken "
                "oder auf dem Rechner installieren: python -m pip install PyMuPDF Pillow"
            ) from exc

        if not pdf_path.exists():
            raise PdfReductionError(f"PDF fehlt: {pdf_path}")
        if not self.variants:
            raise PdfReductionError("Keine PDF-Reduktionsvarianten in der Config gefunden")

        output_dir = pdf_path.with_name(f"{pdf_path.stem}_reduziert")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_paths = [
            output_dir / f"{pdf_path.stem}_reduce_{self._variant_label(width_pt)}pt.pdf"
            for width_pt in self.variants
        ]

        source_doc = fitz.open(pdf_path)
        spot_color = self._find_source_spot_color(source_doc)
        if not spot_color:
            source_doc.close()
            raise PdfReductionError(
                "Keine Volltonfarbe in der Quell-PDF gefunden. "
                "PDF-Reduktion wurde gestoppt, damit keine RGB-Ausgabe entsteht."
            )

        output_docs = [fitz.open() for _ in self.variants]
        try:
            if source_doc.page_count == 0:
                raise PdfReductionError("PDF hat keine Seiten")

            self._status(f"PDF-Reduktion gestartet: {pdf_path.name}")
            self.logger.log(f"PDF-Reduktion gestartet: {pdf_path}")
            self.logger.log(f"PDF-Reduktion nutzt Volltonfarbe: {spot_color.name}")

            for page_index in range(source_doc.page_count):
                self._check_cancel()
                page = source_doc[page_index]
                self._status(f"PDF Seite {page_index + 1}/{source_doc.page_count}: Codes suchen...")

                detect_image = self._render_page(page, self.detect_dpi, fitz, Image)
                code_boxes_detect = self._detect_code_boxes_for_page(page, detect_image)
                if not code_boxes_detect and self.config.get("pdf_reduce_abort_if_no_codes_found", True):
                    if self.allow_without_codes:
                        self.allow_without_codes = True
                        self.logger.log(
                            f"PDF Seite {page_index + 1}: keine Codes erkannt, Bediener hat trotzdem reduziert",
                            "WARNING",
                        )
                    else:
                        manual_boxes = self._resolve_missing_codes(page_index + 1, detect_image)
                        if manual_boxes is None:
                            raise PdfReductionError(
                                f"Seite {page_index + 1}: Kein QR/EAN-Code sicher erkannt. "
                                "PDF wurde nicht verändert."
                            )
                        if manual_boxes:
                            code_boxes_detect = manual_boxes
                            self.logger.log(
                                f"PDF Seite {page_index + 1}: {len(manual_boxes)} manuelle Code-Schutzbereich(e) übernommen",
                                "WARNING",
                            )
                        else:
                            self.allow_without_codes = True
                            self.logger.log(
                                f"PDF Seite {page_index + 1}: keine Codes erkannt, Bediener hat trotzdem reduziert",
                                "WARNING",
                            )

                self.logger.log(
                    f"PDF Seite {page_index + 1}: {len(code_boxes_detect)} Code-Schutzbereich(e) erkannt"
                )
                self._status(f"PDF Seite {page_index + 1}: {self.dpi}-dpi-Raster wird erzeugt...")
                high_image = self._render_page(page, self.dpi, fitz, Image)
                code_boxes_high = self._scale_boxes(
                    code_boxes_detect,
                    detect_image.size,
                    high_image.size,
                    self._margin_px(),
                )

                for variant_index, width_pt in enumerate(self.variants):
                    self._check_cancel()
                    self._status(
                        f"PDF Seite {page_index + 1}: Variante {self._format_pt(width_pt)} pt..."
                    )
                    reduced = self._apply_white_reduction(
                        high_image,
                        width_pt,
                        code_boxes_high,
                        Image,
                        ImageChops,
                        ImageFilter,
                    )
                    spot_layer = self._blank_protected_boxes(reduced, code_boxes_high, Image)
                    tint_image = self._rgb_to_spot_tint_image(spot_layer, Image, ImageChops)
                    output_page = output_docs[variant_index].new_page(
                        width=page.rect.width,
                        height=page.rect.height,
                    )
                    self._insert_spot_tint_image(
                        output_docs[variant_index],
                        output_page,
                        page.rect,
                        tint_image,
                        spot_color,
                    )
                    self._insert_protected_code_crops(
                        output_page,
                        page.rect,
                        high_image,
                        code_boxes_high,
                    )
                    spot_layer.close()
                    tint_image.close()
                    reduced.close()

                high_image.close()
                detect_image.close()

            saved_paths: list[Path] = []
            for output_doc, output_path in zip(output_docs, output_paths):
                self._check_cancel()
                output_doc.save(output_path, garbage=4, deflate=True)
                saved_paths.append(output_path)
                self.logger.log(f"PDF-Reduktion geschrieben: {output_path}")

            self._status("PDF-Reduktion fertig")
            return saved_paths
        finally:
            source_doc.close()
            for output_doc in output_docs:
                output_doc.close()

    def _render_page(self, page: object, dpi: int, fitz: object, Image: object) -> object:
        scale = dpi / 72.0
        matrix = fitz.Matrix(scale, scale)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False, colorspace=fitz.csRGB)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)

    def _find_source_spot_color(self, doc: object) -> PdfSpotColor | None:
        spots: list[PdfSpotColor] = []
        for xref in range(1, doc.xref_length()):
            try:
                text = doc.xref_object(xref, compressed=False)
            except Exception:
                continue
            if "/Separation" not in text:
                continue
            spot = self._parse_separation_color(text)
            if spot and spot.name.lower() not in {"all", "none", "registration"}:
                spots.append(spot)

        if len(spots) > 1:
            names = ", ".join(spot.name for spot in spots)
            self.logger.log(
                f"Mehrere Volltonfarben gefunden, nutze erste: {spots[0].name} ({names})",
                "WARNING",
            )
        return spots[0] if spots else None

    def _parse_separation_color(self, text: str) -> PdfSpotColor | None:
        match = re.search(r"/Separation\s*/([^\s<>\[\]\(\)/]+)\s*/DeviceCMYK", text)
        if not match:
            return None
        name = self._decode_pdf_name(match.group(1))
        c1_match = re.search(r"/C1\s*\[\s*([^\]]+)\]", text)
        if not c1_match:
            return PdfSpotColor(name=name, cmyk=(0.0, 0.0, 0.0, 1.0))
        values = self._parse_pdf_number_list(c1_match.group(1))
        if len(values) < 4:
            return PdfSpotColor(name=name, cmyk=(0.0, 0.0, 0.0, 1.0))
        cmyk = tuple(max(0.0, min(1.0, float(value))) for value in values[:4])
        return PdfSpotColor(name=name, cmyk=cmyk)

    def _parse_pdf_number_list(self, text: str) -> list[float]:
        values: list[float] = []
        for match in re.finditer(r"[-+]?(?:\d+\.\d+|\d+|\.\d+)", text):
            try:
                values.append(float(match.group(0)))
            except ValueError:
                continue
        return values

    def _decode_pdf_name(self, value: str) -> str:
        def replace(match: re.Match[str]) -> str:
            try:
                return bytes.fromhex(match.group(1)).decode("latin-1")
            except Exception:
                return match.group(0)

        return re.sub(r"#([0-9A-Fa-f]{2})", replace, value)

    def _encode_pdf_name(self, value: str) -> str:
        safe = []
        for char in value:
            code = ord(char)
            if (
                33 <= code <= 126
                and char not in "#%()/<>[]{}"
                and not char.isspace()
            ):
                safe.append(char)
            elif code <= 255:
                safe.append(f"#{code:02X}")
            else:
                for byte in char.encode("utf-8"):
                    safe.append(f"#{byte:02X}")
        return "".join(safe) or "MPRINT#20Spot"

    def _spot_color_space_object(self, spot_color: PdfSpotColor) -> str:
        name = self._encode_pdf_name(spot_color.name)
        c, m, y, k = (self._pdf_number(value) for value in spot_color.cmyk)
        return (
            f"[ /Separation /{name} /DeviceCMYK "
            f"<< /FunctionType 2 /Domain [ 0 1 ] /C0 [ 0 0 0 0 ] "
            f"/C1 [ {c} {m} {y} {k} ] /N 1 "
            f"/Range [ 0 1 0 1 0 1 0 1 ] >> ]"
        )

    def _pdf_number(self, value: float) -> str:
        text = f"{float(value):.6f}".rstrip("0").rstrip(".")
        if text == "-0":
            return "0"
        if text.startswith("0."):
            return text[1:]
        if text.startswith("-0."):
            return "-" + text[2:]
        return text or "0"

    def _detect_code_boxes_for_page(self, page: object, image: object) -> list[tuple[int, int, int, int]]:
        boxes: list[tuple[int, int, int, int]] = []
        if self.config.get("pdf_reduce_vector_detection", True):
            boxes.extend(self._detect_vector_code_boxes(page, image.size))
        boxes.extend(self._detect_code_boxes(image))
        return self._merge_boxes(boxes, padding=max(2, int(round(self.detect_dpi / 72.0))))

    def _detect_vector_code_boxes(self, page: object, image_size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
        try:
            drawings = page.get_drawings()
        except Exception:
            return []

        module_rects: list[object] = []
        direct_code_rects: list[object] = []
        module_max_pt = float(self.config.get("pdf_reduce_vector_module_max_pt", 4.0))
        barcode_min_items = int(self.config.get("pdf_reduce_vector_barcode_min_items", 40))

        for drawing in drawings:
            rect = drawing.get("rect")
            if rect is None or drawing.get("fill") is None:
                continue
            width = max(0.0, rect.x1 - rect.x0)
            height = max(0.0, rect.y1 - rect.y0)
            if width <= 0 or height <= 0:
                continue

            item_count = len(drawing.get("items", []))
            ratio = max(width / height, height / width)

            if (
                item_count >= barcode_min_items
                and width >= 10
                and height >= 3
                and 2.0 <= ratio <= float(self.config.get("pdf_reduce_max_code_ratio", 12.0))
            ):
                direct_code_rects.append(rect)
                continue

            if (
                item_count <= 4
                and 0.2 <= min(width, height)
                and max(width, height) <= module_max_pt * 3
                and min(width, height) <= module_max_pt
            ):
                module_rects.append(rect)

        clustered_rects = self._cluster_vector_modules(module_rects)
        page_boxes = direct_code_rects + clustered_rects
        pixel_boxes = [self._page_rect_to_image_box(page, rect, image_size) for rect in page_boxes]
        return self._merge_boxes([box for box in pixel_boxes if box], padding=max(2, int(round(self.detect_dpi / 72.0))))

    def _cluster_vector_modules(self, rects: list[object]) -> list[object]:
        if not rects:
            return []
        gap = float(self.config.get("pdf_reduce_vector_module_cluster_gap_pt", 2.0))
        min_count = int(self.config.get("pdf_reduce_vector_module_min_count", 20))
        remaining = list(rects)
        clusters: list[tuple[object, int]] = []

        while remaining:
            cluster_rect = remaining.pop()
            count = 1
            changed = True
            while changed:
                changed = False
                next_remaining = []
                for rect in remaining:
                    if self._rects_near(cluster_rect, rect, gap):
                        cluster_rect = cluster_rect | rect
                        count += 1
                        changed = True
                    else:
                        next_remaining.append(rect)
                remaining = next_remaining
            clusters.append((cluster_rect, count))

        result = []
        for rect, count in clusters:
            if count < min_count:
                continue
            width = max(0.0, rect.x1 - rect.x0)
            height = max(0.0, rect.y1 - rect.y0)
            width_mm = width / 72.0 * 25.4
            height_mm = height / 72.0 * 25.4
            if min(width_mm, height_mm) < float(self.config.get("pdf_reduce_min_code_size_mm", 5.0)):
                continue
            if max(width_mm, height_mm) > float(self.config.get("pdf_reduce_max_code_size_mm", 120.0)):
                continue
            if max(width / max(1e-6, height), height / max(1e-6, width)) > float(self.config.get("pdf_reduce_max_code_ratio", 12.0)):
                continue
            result.append(rect)
        return result

    def _rects_near(self, first: object, second: object, gap: float) -> bool:
        return not (
            first.x1 + gap < second.x0
            or second.x1 + gap < first.x0
            or first.y1 + gap < second.y0
            or second.y1 + gap < first.y0
        )

    def _page_rect_to_image_box(
        self,
        page: object,
        rect: object,
        image_size: tuple[int, int],
    ) -> tuple[int, int, int, int] | None:
        page_rect = page.rect
        scale_x = image_size[0] / max(1e-6, page_rect.width)
        scale_y = image_size[1] / max(1e-6, page_rect.height)
        x0 = int(round((rect.x0 - page_rect.x0) * scale_x))
        y0 = int(round((rect.y0 - page_rect.y0) * scale_y))
        x1 = int(round((rect.x1 - page_rect.x0) * scale_x))
        y1 = int(round((rect.y1 - page_rect.y0) * scale_y))
        if x1 <= x0 or y1 <= y0:
            return None
        return (
            max(0, min(image_size[0], x0)),
            max(0, min(image_size[1], y0)),
            max(0, min(image_size[0], x1)),
            max(0, min(image_size[1], y1)),
        )

    def _detect_code_boxes(self, image: object) -> list[tuple[int, int, int, int]]:
        from PIL import ImageChops, ImageFilter

        rgb = image.convert("RGB")
        edge = None
        for channel in rgb.split():
            channel_edge = channel.filter(ImageFilter.FIND_EDGES)
            edge = channel_edge if edge is None else ImageChops.lighter(edge, channel_edge)
        edge = edge.filter(ImageFilter.MaxFilter(3))

        edge_threshold = int(self.config.get("pdf_reduce_edge_threshold", 24))
        mask = edge.point(lambda value: 255 if value >= edge_threshold else 0, "L")
        tile_size = max(4, int(self.config.get("pdf_reduce_tile_size", 8)))
        tile_density = float(self.config.get("pdf_reduce_tile_density", 0.08))
        width, height = mask.size
        cols = (width + tile_size - 1) // tile_size
        rows = (height + tile_size - 1) // tile_size

        grid: list[list[bool]] = []
        for row in range(rows):
            row_values: list[bool] = []
            y0 = row * tile_size
            y1 = min(height, y0 + tile_size)
            for col in range(cols):
                x0 = col * tile_size
                x1 = min(width, x0 + tile_size)
                tile = mask.crop((x0, y0, x1, y1))
                histogram = tile.histogram()
                active_pixels = sum(histogram[1:])
                row_values.append(active_pixels >= ((x1 - x0) * (y1 - y0) * tile_density))
            grid.append(row_values)

        grid = self._dilate_grid(grid, rows, cols)
        components = self._grid_components(grid, rows, cols)
        boxes: list[tuple[int, int, int, int]] = []
        for min_col, min_row, max_col, max_row, count in components:
            x0 = max(0, min_col * tile_size)
            y0 = max(0, min_row * tile_size)
            x1 = min(width, (max_col + 1) * tile_size)
            y1 = min(height, (max_row + 1) * tile_size)
            if self._looks_like_code_box((x0, y0, x1, y1), count, tile_size, image.size):
                boxes.append((x0, y0, x1, y1))
        return self._merge_boxes(boxes, padding=tile_size * 2)

    def _dilate_grid(self, grid: list[list[bool]], rows: int, cols: int) -> list[list[bool]]:
        dilated = [[False for _ in range(cols)] for _ in range(rows)]
        for row in range(rows):
            for col in range(cols):
                if not grid[row][col]:
                    continue
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nr = row + dy
                        nc = col + dx
                        if 0 <= nr < rows and 0 <= nc < cols:
                            dilated[nr][nc] = True
        return dilated

    def _grid_components(
        self,
        grid: list[list[bool]],
        rows: int,
        cols: int,
    ) -> list[tuple[int, int, int, int, int]]:
        visited = [[False for _ in range(cols)] for _ in range(rows)]
        components: list[tuple[int, int, int, int, int]] = []
        for row in range(rows):
            for col in range(cols):
                if visited[row][col] or not grid[row][col]:
                    continue
                stack = [(row, col)]
                visited[row][col] = True
                min_row = max_row = row
                min_col = max_col = col
                count = 0
                while stack:
                    current_row, current_col = stack.pop()
                    count += 1
                    min_row = min(min_row, current_row)
                    max_row = max(max_row, current_row)
                    min_col = min(min_col, current_col)
                    max_col = max(max_col, current_col)
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nr = current_row + dy
                        nc = current_col + dx
                        if 0 <= nr < rows and 0 <= nc < cols and not visited[nr][nc] and grid[nr][nc]:
                            visited[nr][nc] = True
                            stack.append((nr, nc))
                components.append((min_col, min_row, max_col, max_row, count))
        return components

    def _looks_like_code_box(
        self,
        box: tuple[int, int, int, int],
        component_tiles: int,
        tile_size: int,
        image_size: tuple[int, int],
    ) -> bool:
        x0, y0, x1, y1 = box
        width = max(1, x1 - x0)
        height = max(1, y1 - y0)
        width_mm = width / self.detect_dpi * 25.4
        height_mm = height / self.detect_dpi * 25.4
        min_size = float(self.config.get("pdf_reduce_min_code_size_mm", 5.0))
        max_size = float(self.config.get("pdf_reduce_max_code_size_mm", 120.0))
        if min(width_mm, height_mm) < min_size:
            return False
        if max(width_mm, height_mm) > max_size:
            return False

        ratio = max(width / height, height / width)
        if ratio > float(self.config.get("pdf_reduce_max_code_ratio", 12.0)):
            return False

        page_area = max(1, image_size[0] * image_size[1])
        if (width * height) / page_area > 0.35:
            return False

        box_tiles = max(1, ((width + tile_size - 1) // tile_size) * ((height + tile_size - 1) // tile_size))
        density = component_tiles / box_tiles
        return density >= float(self.config.get("pdf_reduce_component_density", 0.08))

    def _merge_boxes(
        self,
        boxes: list[tuple[int, int, int, int]],
        padding: int,
    ) -> list[tuple[int, int, int, int]]:
        merged: list[tuple[int, int, int, int]] = []
        for box in boxes:
            expanded = (box[0] - padding, box[1] - padding, box[2] + padding, box[3] + padding)
            for index, existing in enumerate(merged):
                if self._boxes_overlap(expanded, existing):
                    merged[index] = (
                        min(existing[0], expanded[0]),
                        min(existing[1], expanded[1]),
                        max(existing[2], expanded[2]),
                        max(existing[3], expanded[3]),
                    )
                    break
            else:
                merged.append(expanded)
        return [(max(0, x0), max(0, y0), max(0, x1), max(0, y1)) for x0, y0, x1, y1 in merged]

    def _boxes_overlap(
        self,
        first: tuple[int, int, int, int],
        second: tuple[int, int, int, int],
    ) -> bool:
        return not (
            first[2] < second[0]
            or second[2] < first[0]
            or first[3] < second[1]
            or second[3] < first[1]
        )

    def _scale_boxes(
        self,
        boxes: list[tuple[int, int, int, int]],
        detect_size: tuple[int, int],
        target_size: tuple[int, int],
        margin_px: int,
    ) -> list[tuple[int, int, int, int]]:
        scale_x = target_size[0] / max(1, detect_size[0])
        scale_y = target_size[1] / max(1, detect_size[1])
        scaled: list[tuple[int, int, int, int]] = []
        for x0, y0, x1, y1 in boxes:
            scaled.append(
                (
                    max(0, int(x0 * scale_x) - margin_px),
                    max(0, int(y0 * scale_y) - margin_px),
                    min(target_size[0], int(x1 * scale_x) + margin_px),
                    min(target_size[1], int(y1 * scale_y) + margin_px),
                )
            )
        return scaled

    def _apply_white_reduction(
        self,
        image: object,
        width_pt: float,
        protect_boxes: list[tuple[int, int, int, int]],
        Image: object,
        ImageChops: object,
        ImageFilter: object,
    ) -> object:
        rgb = image.convert("RGB")
        white = Image.new("RGB", rgb.size, (255, 255, 255))
        diff = ImageChops.difference(rgb, white).convert("L")
        foreground_threshold = int(self.config.get("pdf_reduce_foreground_threshold", 8))
        foreground = diff.point(lambda value: 255 if value > foreground_threshold else 0, "L")
        radius = max(1, int(round(width_pt * self.dpi / 72.0)))
        kernel = radius * 2 + 1
        eroded = foreground.filter(ImageFilter.MinFilter(kernel))
        removed = ImageChops.subtract(foreground, eroded)
        reduced = rgb.copy()
        reduced.paste((255, 255, 255), mask=removed)
        for box in protect_boxes:
            reduced.paste(rgb.crop(box), box)
        return reduced

    def _blank_protected_boxes(
        self,
        image: object,
        protect_boxes: list[tuple[int, int, int, int]],
        Image: object,
    ) -> object:
        spot_layer = image.copy()
        white = Image.new("RGB", spot_layer.size, (255, 255, 255))
        for box in protect_boxes:
            spot_layer.paste(white.crop(box), box)
        return spot_layer

    def _rgb_to_spot_tint_image(self, image: object, Image: object, ImageChops: object) -> object:
        rgb = image.convert("RGB")
        white = Image.new("RGB", rgb.size, (255, 255, 255))
        diff_channels = ImageChops.difference(rgb, white).split()
        tint = ImageChops.lighter(ImageChops.lighter(diff_channels[0], diff_channels[1]), diff_channels[2])
        max_tint = tint.getextrema()[1]
        if max_tint <= 0:
            return tint
        return tint.point(lambda value: min(255, int(round(value * 255 / max_tint))), "L")

    def _insert_spot_tint_image(
        self,
        output_doc: object,
        output_page: object,
        page_rect: object,
        tint_image: object,
        spot_color: PdfSpotColor,
    ) -> None:
        stream = self._image_to_png_stream(tint_image)
        image_xref = output_page.insert_image(page_rect, stream=stream)
        color_space_xref = output_doc.get_new_xref()
        output_doc.update_object(color_space_xref, self._spot_color_space_object(spot_color))
        output_doc.xref_set_key(image_xref, "ColorSpace", f"{color_space_xref} 0 R")
        output_doc.xref_set_key(image_xref, "Interpolate", "false")

    def _insert_protected_code_crops(
        self,
        output_page: object,
        page_rect: object,
        high_image: object,
        protect_boxes: list[tuple[int, int, int, int]],
    ) -> None:
        if not protect_boxes:
            return
        for box in protect_boxes:
            x0, y0, x1, y1 = box
            if x1 <= x0 or y1 <= y0:
                continue
            crop = high_image.crop(box)
            crop_stream = self._image_to_png_stream(crop)
            crop.close()
            output_page.insert_image(
                self._image_box_to_page_rect(box, high_image.size, page_rect),
                stream=crop_stream,
            )

    def _image_box_to_page_rect(
        self,
        box: tuple[int, int, int, int],
        image_size: tuple[int, int],
        page_rect: object,
    ) -> object:
        import fitz

        image_width, image_height = image_size
        scale_x = page_rect.width / max(1, image_width)
        scale_y = page_rect.height / max(1, image_height)
        x0, y0, x1, y1 = box
        return fitz.Rect(
            page_rect.x0 + x0 * scale_x,
            page_rect.y0 + y0 * scale_y,
            page_rect.x0 + x1 * scale_x,
            page_rect.y0 + y1 * scale_y,
        )

    def _image_to_png_stream(self, image: object) -> bytes:
        stream = BytesIO()
        image.save(stream, format="PNG", optimize=False)
        return stream.getvalue()

    def _margin_px(self) -> int:
        return max(0, int(round(self.margin_mm / 25.4 * self.dpi)))

    def _variant_label(self, width_pt: float) -> str:
        return self._format_pt(width_pt).replace(",", "")

    def _format_pt(self, width_pt: float) -> str:
        return format_pt_value(width_pt)

    def _status(self, text: str) -> None:
        if self.status_callback:
            self.status_callback(text)

    def _check_cancel(self) -> None:
        if self.cancel_event.is_set():
            raise PdfReductionError("PDF-Reduktion abgebrochen")

    def _resolve_missing_codes(
        self,
        page_number: int,
        detect_image: object,
    ) -> list[tuple[int, int, int, int]] | None:
        if self.missing_codes_callback:
            try:
                result = self.missing_codes_callback(page_number, detect_image.copy())
            except Exception as exc:
                self.logger.log(f"PDF-Reduktion: Code-Markierung fehlgeschlagen: {exc}", "ERROR")
                return None
            return self._normalize_manual_boxes(result)

        if self._confirm_without_codes(page_number):
            return []
        return None

    def _normalize_manual_boxes(self, result: object) -> list[tuple[int, int, int, int]] | None:
        if result is None or result is False:
            return None
        if result is True:
            return []

        boxes: list[tuple[int, int, int, int]] = []
        try:
            for box in result:
                x0, y0, x1, y1 = [int(round(float(value))) for value in box]
                if x1 > x0 and y1 > y0:
                    boxes.append((x0, y0, x1, y1))
        except Exception as exc:
            self.logger.log(f"PDF-Reduktion: manuelle Code-Boxen unlesbar: {exc}", "ERROR")
            return None
        return boxes

    def _confirm_without_codes(self, page_number: int) -> bool:
        if not self.confirm_without_codes_callback:
            return False
        try:
            return bool(self.confirm_without_codes_callback(page_number))
        except Exception as exc:
            self.logger.log(f"PDF-Reduktion: Bestätigung ohne Codes fehlgeschlagen: {exc}", "ERROR")
            return False


class StatusRow:
    COLORS = {
        "green": THEME["green"],
        "yellow": THEME["yellow"],
        "red": THEME["red"],
        "gray": THEME["gray"],
    }

    def __init__(self, parent: tk.Widget, title: str, emphasis: bool = False):
        self.emphasis = emphasis
        self.frame = tk.Frame(
            parent,
            bg=THEME["panel"],
            highlightbackground=THEME["border"],
            highlightthickness=1 if emphasis else 0,
            padx=4 if emphasis else 0,
            pady=4 if emphasis else 0,
        )
        self.frame.pack(fill="x", pady=5 if emphasis else 3)
        dot_size = 20 if emphasis else 14
        self.dot = tk.Canvas(
            self.frame,
            width=dot_size,
            height=dot_size,
            bg=THEME["panel"],
            highlightthickness=0,
        )
        self.dot.pack(side="left", padx=(0, 8))
        self.oval = self.dot.create_oval(
            2,
            2,
            dot_size - 2,
            dot_size - 2,
            fill=self.COLORS["gray"],
            outline="",
        )
        self.title = tk.Label(
            self.frame,
            text=title,
            bg=THEME["panel"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 11 if emphasis else 9, "bold" if emphasis else "normal"),
        )
        self.title.pack(side="left", fill="x", expand=True)
        self.value = tk.Label(
            self.frame,
            text="-",
            bg=THEME["panel"],
            fg=THEME["muted"],
            anchor="e",
            font=("Segoe UI", 11 if emphasis else 9, "bold" if emphasis else "normal"),
        )
        self.value.pack(side="right")

    def set(self, color: str, text: str) -> None:
        self.dot.itemconfigure(self.oval, fill=self.COLORS.get(color, self.COLORS["gray"]))
        self.value.configure(text=text)


class SetupDialog(tk.Toplevel):
    FIELD_DEFINITIONS = [
        (
            "work",
            "Wichtige Arbeitsorte",
            "",
            "",
            "section",
        ),
        (
            "nas_root",
            "Hauptordner der Maschine",
            "dir",
            "Der gemeinsame Ordner, in dem die MJET-X ihre Farbdaten und die Übersicht ablegt.",
            "normal",
        ),
        (
            "color_root",
            "Ordner für Maschinenfarben",
            "dir",
            "Hier liegen die Farbdaten der Maschine, inklusive Master-Farbtabelle und einzelne Kundenfarben.",
            "normal",
        ),
        (
            "single_color_dir",
            "Ordner für einzelne Kundenfarben",
            "dir",
            "Dort landen einzelne Spotfarben mit Kundennamen, zum Beispiel Weingut_Beispiel_Blau.",
            "normal",
        ),
        (
            "backup_dir",
            "Backup-Ordner",
            "dir",
            "Vor Änderungen speichert der Helper hier Sicherungskopien, damit nichts endgültig verloren geht.",
            "normal",
        ),
        (
            "master_cct",
            "Master-Farbtabelle",
            "file",
            "Die Sammeldatei für alle Kundenfarben. Der Helper überträgt neue Farbnamen automatisch dorthin.",
            "normal",
        ),
        (
            "output_printdata_dir",
            "Druckdaten-Übergabeordner",
            "dir",
            "Hier legt ColorGate fertige Druckdaten ab, die in LP2000i geöffnet werden. Der Helper räumt alte Dateien automatisch auf.",
            "normal",
        ),
        (
            "color_overview_html",
            "Farbübersicht für die Vorstufe",
            "save_file",
            "Eine gut lesbare HTML-Datei mit Kundenfarbnamen, Status, Datum und CMYK-Werten.",
            "normal",
        ),
        (
            "colorgate",
            "ColorGate - meistens automatisch erkannt",
            "",
            "Diese Felder nur ändern, wenn die automatische Erkennung falsch ist.",
            "section",
        ),
        (
            "colorgate_root",
            "ColorGate-Programmordner",
            "dir",
            "Der Installationsordner von ColorGate auf dem Maschinenrechner.",
            "advanced",
        ),
        (
            "colorgate_ini",
            "ColorGate-Einstellungsdatei",
            "file",
            "Interne Einstellungsdatei von ColorGate. Normalerweise muss hier nichts geändert werden.",
            "advanced",
        ),
        (
            "colorgate_cos",
            "ColorGate-Profil-/Auftragsdatei",
            "file",
            "Datei mit dem MPRINT-Auftrag beziehungsweise Profil. Normalerweise wird sie automatisch gefunden.",
            "advanced",
        ),
        (
            "colorgate_jobdir",
            "ColorGate-Jobordner",
            "dir",
            "ColorGate-Arbeitsordner für Jobs. Der Helper zeigt den Status, leert ihn aber nicht automatisch.",
            "advanced",
        ),
        (
            "updates",
            "Updates",
            "",
            "",
            "section",
        ),
        (
            "update_check_url",
            "Prüfung auf neue Version",
            "file",
            "Quelle, über die der Helper nur prüft, ob eine neue Version bereitliegt. Es wird nichts automatisch installiert.",
            "advanced",
        ),
    ]

    def __init__(self, parent: tk.Tk, config: dict, required: bool = False):
        super().__init__(parent)
        self.result = False
        self.config = config
        self.vars: dict[str, tk.StringVar] = {}
        self.field_labels = {
            key: label
            for key, label, _kind, _help_text, mode in self.FIELD_DEFINITIONS
            if mode != "section"
        }
        self.title(f"{APP_NAME} Setup")
        self.configure(bg=THEME["window"])
        self.transient(parent)
        self.grab_set()
        self.resizable(True, True)
        self.geometry("780x620")
        self.minsize(700, 520)

        header = tk.Frame(self, bg=THEME["window"], padx=14, pady=12)
        header.pack(fill="x")
        title = "Ersteinrichtung" if required else "Setup / Pfade ändern"
        tk.Label(
            header,
            text=title,
            bg=THEME["window"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 15, "bold"),
        ).pack(fill="x")
        tk.Label(
            header,
            text="Beim ersten Start werden nur die Orte festgelegt, an denen die Maschine arbeitet. Wenn ein Vorschlag passt, einfach so lassen.",
            bg=THEME["window"],
            fg=THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=720,
            font=("Segoe UI", 9),
        ).pack(fill="x", pady=(4, 0))

        canvas = tk.Canvas(self, bg=THEME["window"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        form = tk.Frame(canvas, bg=THEME["window"], padx=14, pady=4)
        form.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(form_window, width=event.width),
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        row_index = 0
        for key, label, kind, help_text, mode in self.FIELD_DEFINITIONS:
            if mode == "section":
                tk.Label(
                    form,
                    text=label,
                    bg=THEME["window"],
                    fg=THEME["button_text"],
                    anchor="w",
                    font=("Segoe UI", 10, "bold"),
                ).grid(row=row_index, column=0, columnspan=3, sticky="ew", pady=(12, 3))
                if help_text:
                    row_index += 1
                    tk.Label(
                        form,
                        text=help_text,
                        bg=THEME["window"],
                        fg=THEME["muted"],
                        anchor="w",
                        justify="left",
                        wraplength=720,
                        font=("Segoe UI", 8),
                    ).grid(row=row_index, column=0, columnspan=3, sticky="ew", pady=(0, 4))
                row_index += 1
                continue

            fg = THEME["muted"] if mode == "advanced" else THEME["text"]
            entry_bg = THEME["panel_alt"] if mode == "advanced" else THEME["entry"]
            tk.Label(
                form,
                text=label,
                bg=THEME["window"],
                fg=fg,
                anchor="w",
                font=("Segoe UI", 9, "bold"),
            ).grid(row=row_index, column=0, sticky="w", pady=(5, 1))
            var = tk.StringVar(value=str(config.get(key, "")))
            self.vars[key] = var
            entry = tk.Entry(form, textvariable=var, bg=entry_bg, fg=fg, relief="solid", bd=1)
            entry.grid(row=row_index, column=1, sticky="ew", padx=(8, 6), pady=(5, 1), ipady=3)
            ttk.Button(
                form,
                text="Ändern" if mode == "advanced" else "Wählen",
                command=lambda field_key=key, field_kind=kind: self.choose_path(field_key, field_kind),
            ).grid(row=row_index, column=2, sticky="ew", pady=(5, 1))
            row_index += 1
            tk.Label(
                form,
                text=help_text,
                bg=THEME["window"],
                fg=THEME["muted"],
                anchor="w",
                justify="left",
                wraplength=500,
                font=("Segoe UI", 8),
            ).grid(row=row_index, column=1, sticky="ew", padx=(8, 6), pady=(0, 4))
            row_index += 1
        form.columnconfigure(1, weight=1)

        button_bar = tk.Frame(self, bg=THEME["window"], padx=14, pady=12)
        button_bar.pack(fill="x", side="bottom")
        ttk.Button(button_bar, text="Ordner automatisch suchen", command=self.apply_detected_paths).pack(side="left")
        ttk.Button(button_bar, text="Abbrechen", command=self.cancel).pack(side="right")
        ttk.Button(button_bar, text="Speichern", command=self.save).pack(side="right", padx=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.update_idletasks()
        self.wait_window(self)

    def choose_path(self, key: str, kind: str) -> None:
        current = self.vars[key].get().strip()
        title = f"{self.field_labels.get(key, key)} wählen"
        if kind == "dir":
            selected = filedialog.askdirectory(parent=self, title=title, initialdir=self._initial_dir(current))
        elif kind == "save_file":
            selected = filedialog.asksaveasfilename(
                parent=self,
                title=title,
                initialdir=self._initial_dir(current),
                initialfile=Path(current).name or "MPRINT_Farbuebersicht.html",
                defaultextension=".html",
                filetypes=[("HTML", "*.html"), ("Alle Dateien", "*.*")],
            )
        else:
            selected = filedialog.askopenfilename(
                parent=self,
                title=title,
                initialdir=self._initial_dir(current),
                filetypes=[("Alle Dateien", "*.*")],
            )
        if selected:
            self.vars[key].set(selected)
            self._derive_related_paths(key, selected)

    def apply_detected_paths(self) -> None:
        detected = detect_setup_paths(self.config)
        for key, value in detected.items():
            if value:
                self.vars[key].set(str(value))
        if "nas_root" not in detected:
            messagebox.showinfo(
                f"{APP_NAME} Setup",
                "Der Maschinenfarben-Ordner wurde nicht gefunden. "
                "Bitte prüfen, ob das Netzlaufwerk verbunden ist, und den Ordner auswählen.",
                parent=self,
            )

    def save(self) -> None:
        for key, var in self.vars.items():
            self.config[key] = var.get().strip()
        self.result = True
        self.destroy()

    def cancel(self) -> None:
        self.result = False
        self.destroy()

    def _initial_dir(self, current: str) -> str:
        if not current:
            return str(APP_DIR)
        path = Path(current)
        if path.is_dir():
            return str(path)
        if path.parent.exists():
            return str(path.parent)
        return str(APP_DIR)

    def _derive_related_paths(self, key: str, value: str) -> None:
        path = Path(value)
        if key == "nas_root":
            self._set_if_empty_or_default("color_root", str(path / "Maschinenfarben"))
            self._set_if_empty_or_default("color_overview_html", str(path / "MPRINT_Farbuebersicht.html"))
        if key == "color_root":
            self._set_if_empty_or_default("single_color_dir", str(path / "Einzelfarben"))
            self._set_if_empty_or_default("backup_dir", str(path / "Backup"))
            self._set_if_empty_or_default("master_cct", str(path / "mprint4c-master.cct"))
        if key == "colorgate_root":
            self._set_if_empty_or_default("colorgate_ini", str(path / "Productionserver25.INI"))
            self._set_if_empty_or_default("colorgate_cos", str(path / "Settings" / "mprint mlabel.cos"))
            self._set_if_empty_or_default("colorgate_jobdir", str(path / "JobDir" / "mprint mlabel"))

    def _set_if_empty_or_default(self, key: str, value: str) -> None:
        current = self.vars[key].get().strip()
        default = str(DEFAULT_CONFIG.get(key, ""))
        if not current or current == default or not Path(current).exists():
            self.vars[key].set(value)


def detect_setup_paths(config: dict) -> dict[str, str]:
    detected: dict[str, str] = {}
    drive_roots = [Path(f"{letter}:\\") for letter in ("Z", "Y", "X")]
    root_candidates = [
        *([Path(str(config["nas_root"]))] if str(config.get("nas_root", "")).strip() else []),
        *drive_roots,
        Path("/Volumes/NAS_Public"),
        *(root / "_MPRINT_4c" for root in drive_roots),
        Path("/Volumes/NAS_Public/_MPRINT_4c"),
    ]
    root = next((candidate for candidate in root_candidates if (candidate / "Maschinenfarben").is_dir()), None)
    if root is not None:
        detected["nas_root"] = str(root)
        detected["color_root"] = str(root / "Maschinenfarben")
        detected["single_color_dir"] = str(root / "Maschinenfarben" / "Einzelfarben")
        detected["backup_dir"] = str(root / "Maschinenfarben" / "Backup")
        detected["master_cct"] = str(root / "Maschinenfarben" / "mprint4c-master.cct")
        detected["expected_master_path"] = str(root / "Maschinenfarben" / "mprint4c-master.cct")
        detected["legacy_color_overview_csv"] = str(root / "MPRINT_Farbuebersicht.csv")
        detected["color_overview_html"] = str(root / "MPRINT_Farbuebersicht.html")

    colorgate_candidates = [
        Path(r"C:\ProgramData\ColorGATE Software\Productionserver25"),
        Path(str(config.get("colorgate_root", ""))),
    ]
    for root in colorgate_candidates:
        if root.exists():
            detected["colorgate_root"] = str(root)
            detected["colorgate_ini"] = str(root / "Productionserver25.INI")
            detected["colorgate_cos"] = str(root / "Settings" / "mprint mlabel.cos")
            detected["colorgate_jobdir"] = str(root / "JobDir" / "mprint mlabel")
            break

    output_candidates = [
        Path(r"C:\Users\user\Desktop\OUTPUT_PRINTDATA"),
        Path.home() / "Desktop" / "OUTPUT_PRINTDATA",
        Path(str(config.get("output_printdata_dir", ""))),
    ]
    for output_path in output_candidates:
        if output_path.exists():
            detected["output_printdata_dir"] = str(output_path)
            break

    return detected


def parse_version(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", str(value))
    return tuple(int(part) for part in parts[:4]) or (0,)


def is_newer_version(candidate: str, current: str) -> bool:
    candidate_parts = parse_version(candidate)
    current_parts = parse_version(current)
    max_len = max(len(candidate_parts), len(current_parts))
    candidate_parts += (0,) * (max_len - len(candidate_parts))
    current_parts += (0,) * (max_len - len(current_parts))
    return candidate_parts > current_parts


def load_update_info(update_source: str) -> dict:
    return load_release_update_info(update_source)


class MainApp:
    def __init__(self, root: tk.Tk, config: dict, logger: HelperLogger):
        self.root = root
        self.config = config
        self.logger = logger
        self.color_manager = ColorTableManager(config, logger)
        self.color_request_server = ColorRequestServer(config, logger, self.color_manager)
        self.cleaner = SafeCleaner(config, logger)
        self.calculator = SafeCalculator()
        self.expert_visible = False
        self.output_clean_running = False
        self.output_clean_cancel_event = threading.Event()
        self.pdf_reduce_running = False
        self.pdf_reduce_cancel_event = threading.Event()
        self.last_sync_result: SyncResult | None = None
        self._preflight_issue_files: set[str] = set()
        self.update_install_running = False
        self.update_progress_window: tk.Toplevel | None = None
        self.update_progress_label: tk.Label | None = None
        self.update_progress_bar: ttk.Progressbar | None = None
        self.last_auto_clean_at = 0.0
        self.color_mixer_window: ColorMixerWindow | None = None

        self.logger.add_callback(self._on_log_line)
        self._configure_root()
        self._build_ui()
        self.window_layout = WindowLayout(self.root, self.container)
        self.root.bind("<Configure>", lambda event: self.window_layout.schedule(self._fit_main_window, event), add="+")
        self.root.bind("<FocusIn>", lambda event: self.window_layout.schedule(self._fit_main_window, event), add="+")
        self.root.after_idle(self._fit_main_window)
        self.color_request_server.start()
        self._schedule_status_refresh()
        self.root.after(400, self.maybe_open_initial_setup)
        self.root.after(700, self.startup_color_check)
        self.root.after(1800, self.check_for_updates_startup)
        self.logger.log("Start Tool")

    def _configure_root(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=THEME["window"])
        self.root.minsize(240, 200)
        width = int(self.config.get("window_width", 260))
        geometry = self.config.get("window_geometry")
        if geometry:
            self.root.geometry(geometry)
        else:
            self.root.update_idletasks()
            screen_width = self.root.winfo_screenwidth()
            height = min(820, max(700, self.root.winfo_screenheight() - 60))
            x_pos = max(0, screen_width - width - 8)
            self.root.geometry(f"{width}x{height}+{x_pos}+20")
        self.root.attributes("-topmost", bool(self.config.get("always_on_top", True)))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.container = tk.Frame(self.root, bg=THEME["window"], padx=10, pady=10)
        self.container.pack(fill="both", expand=True)

        self.normal_frame = tk.Frame(self.container, bg=THEME["window"])
        self.normal_frame.pack(fill="x")

        title_row = tk.Frame(self.normal_frame, bg=THEME["window"])
        title_row.pack(fill="x", pady=(0, 10))
        self.title_label = tk.Label(
            title_row,
            text=APP_NAME,
            bg=THEME["window"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 13, "bold"),
        )
        self.title_label.pack(side="left", fill="x", expand=True)
        self.expert_toggle_button = self._small_button(title_row, "...", self.toggle_expert)
        self.expert_toggle_button.pack(side="right")

        status_box = tk.Frame(
            self.normal_frame,
            bg=THEME["panel"],
            padx=8,
            pady=8,
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        status_box.pack(fill="x", pady=(0, 10))
        self.status_match = StatusRow(status_box, "Farbabgleich", emphasis=True)
        self.status_color_overview = StatusRow(status_box, "Farbstatus", emphasis=True)
        self.status_output = StatusRow(status_box, "OUTPUT", emphasis=True)
        secondary_status = tk.Frame(status_box, bg=THEME["panel"])
        secondary_status.pack(fill="x", pady=(3, 0))
        self.status_network = StatusRow(secondary_status, "Netzwerk")
        self.status_local = StatusRow(secondary_status, "ColorGate")

        self.main_status_label = tk.Label(
            self.normal_frame,
            text="Bereit",
            bg=THEME["window"],
            fg=THEME["muted"],
            anchor="w",
            wraplength=230,
            justify="left",
            font=("Segoe UI", 9),
        )
        self.main_status_label.pack(fill="x", pady=(0, 10))

        self._button(self.normal_frame, "🎨 Farbabgleich starten", self.start_color_sync)
        self._button(self.normal_frame, "📋 Farbübersicht", self.open_color_overview)
        self.color_tools_row = tk.Frame(self.normal_frame, bg=THEME["window"])
        self.color_tools_row.pack(fill="x", pady=3)
        self.color_tools_row.columnconfigure((0, 1), weight=1, uniform="color-tools")
        self.color_mixer_button = self._button(self.color_tools_row, "🎚 Farbmischer", self.open_color_mixer, pack_now=False)
        self.color_picker_button = self._button(self.color_tools_row, "Color-Picker", self.open_color_picker, pack_now=False)
        for column, button in enumerate((self.color_mixer_button, self.color_picker_button)):
            button.configure(wraplength=max(60, (int(self.config.get("window_width", 260))-40)//2))
            button.grid(row=0, column=column, sticky="nsew", padx=(0, 3) if column==0 else (3, 0))
        self._button(self.normal_frame, "🧹 Druckdaten-Ordner leeren", self.clean_output_manual)
        self._build_pdf_controls(self.normal_frame)
        self.cancel_output_button = self._button(
            self.normal_frame,
            "⏹ Aufräumen stoppen",
            self.cancel_output_cleaning,
            style="secondary",
            pack_now=False,
        )
        self.rechner_button = self._button(self.normal_frame, "🧮 Rechner", self.toggle_calculator)

        self.calc_frame = self._build_calculator(self.normal_frame)
        self.calc_frame.pack_forget()

        spacer = tk.Frame(self.normal_frame, height=12, bg=THEME["window"])
        spacer.pack(fill="x")
        self._button(
            self.normal_frame,
            "⏻ Feierabend / Herunterfahren",
            self.shutdown_flow,
            style="danger",
        )

        self.expert_frame = self._build_expert_frame(self.container)
        self.expert_frame.pack_forget()

    def _button(
        self,
        parent: tk.Widget,
        text: str,
        command: callable,
        style: str = "normal",
        pack_now: bool = True,
    ) -> tk.Button:
        if style == "danger":
            bg = THEME["danger"]
            active = THEME["danger_active"]
            fg = "#3e1f1f"
        elif style == "secondary":
            bg = THEME["panel_alt"]
            active = THEME["border"]
            fg = THEME["text"]
        else:
            bg = THEME["button"]
            active = THEME["button_active"]
            fg = THEME["button_text"]
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active,
            activeforeground=fg,
            relief="solid",
            bd=1,
            highlightthickness=0,
            padx=8,
            pady=8,
            font=("Segoe UI", 9, "bold"),
            wraplength=max(180, int(self.config.get("window_width", 260)) - 50),
        )
        if pack_now:
            button.pack(fill="x", pady=3)
        return button

    def _build_pdf_controls(self, parent: tk.Widget) -> None:
        frame = tk.Frame(
            parent,
            bg=THEME["panel"],
            padx=8,
            pady=8,
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        frame.pack(fill="x", pady=(7, 4))
        self.pdf_controls_visible = False
        self.pdf_toggle_button = tk.Button(
            frame,
            text="▸ PDF verfeinern",
            command=self.toggle_pdf_controls,
            relief="flat",
            bd=0,
            highlightthickness=0,
            bg=THEME["panel"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 10, "bold"),
        )
        self.pdf_toggle_button.pack(fill="x", pady=(0, 5))

        button_grid = tk.Frame(frame, bg=THEME["panel"])
        self.pdf_button_grid = button_grid
        pdf_variants = [float(value) for value in self.config.get("pdf_reduce_variants_pt", [0.05, 0.07, 0.1, 0.15])]
        for index, width_pt in enumerate(pdf_variants):
            button = tk.Button(
                button_grid,
                text=f"{format_pt_value(width_pt)} pt",
                command=lambda value=width_pt: self.choose_pdf_for_reduction(value),
                bg=THEME["button"],
                fg=THEME["button_text"],
                activebackground=THEME["button_active"],
                activeforeground=THEME["button_text"],
                relief="solid",
                bd=1,
                highlightthickness=0,
                padx=4,
                pady=7,
                font=("Segoe UI", 9, "bold"),
            )
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2)
        button_grid.columnconfigure(0, weight=1)
        button_grid.columnconfigure(1, weight=1)

        self.cancel_pdf_button = self._button(
            frame,
            "PDF stoppen",
            self.cancel_pdf_reduction,
            style="secondary",
            pack_now=False,
        )

    def _small_button(self, parent: tk.Widget, text: str, command: callable) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=THEME["window"],
            fg=THEME["muted"],
            activebackground=THEME["panel_alt"],
            activeforeground=THEME["text"],
            relief="flat",
            padx=4,
            pady=1,
            font=("Segoe UI", 8),
            width=3,
        )

    def _build_calculator(self, parent: tk.Widget) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=THEME["panel"],
            padx=8,
            pady=8,
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        self.calc_entry = tk.Entry(
            frame,
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            relief="solid",
            bd=1,
            font=("Segoe UI", 12),
            justify="right",
        )
        self.calc_entry.pack(fill="x", ipady=5)
        self.calc_result = tk.Label(
            frame,
            text="",
            bg=THEME["panel"],
            fg=THEME["text"],
            anchor="w",
            wraplength=220,
            font=("Segoe UI", 10, "bold"),
        )
        self.calc_result.pack(fill="x", pady=(6, 4))

        keypad = tk.Frame(frame, bg=THEME["panel"])
        keypad.pack(fill="x")
        rows = [
            ("7", "8", "9", "/"),
            ("4", "5", "6", "*"),
            ("1", "2", "3", "-"),
            ("0", ".", "=", "+"),
        ]
        for row_index, row_values in enumerate(rows):
            for col_index, label in enumerate(row_values):
                command = self.calculate_expression if label == "=" else lambda value=label: self._append_calc(value)
                self._calc_button(keypad, label, command).grid(
                    row=row_index,
                    column=col_index,
                    sticky="nsew",
                    padx=2,
                    pady=2,
                )
        for index in range(4):
            keypad.columnconfigure(index, weight=1, uniform="calc")

        utility_row = tk.Frame(frame, bg=THEME["panel"])
        utility_row.pack(fill="x", pady=(4, 0))
        self._calc_button(utility_row, "C", self._clear_calc).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._calc_button(utility_row, "pt → mm", self.convert_pt_to_mm).pack(side="left", fill="x", expand=True, padx=2)
        self._calc_button(utility_row, "mm → pt", self.convert_mm_to_pt).pack(side="left", fill="x", expand=True, padx=(2, 0))
        self.calc_entry.bind("<Return>", lambda _event: self.calculate_expression())
        return frame

    def _calc_button(self, parent: tk.Widget, text: str, command: callable) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=THEME["panel_alt"],
            fg=THEME["text"],
            activebackground=THEME["button_active"],
            activeforeground=THEME["text"],
            relief="solid",
            bd=1,
            highlightthickness=0,
            padx=5,
            pady=6,
            font=("Segoe UI", 10, "bold"),
        )

    def _append_calc(self, value: str) -> None:
        self.calc_entry.insert("end", value)
        self.calc_entry.focus_set()

    def _clear_calc(self) -> None:
        self.calc_entry.delete(0, "end")
        self.calc_result.configure(text="")
        self.calc_entry.focus_set()

    def _build_expert_frame(self, parent: tk.Widget) -> tk.Frame:
        frame = tk.Frame(parent, bg=THEME["window"])
        tk.Label(
            frame,
            text="Expertmodus",
            bg=THEME["window"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 11, "bold"),
        ).pack(fill="x", pady=(10, 6))

        self.expert_jobdir_label = tk.Label(
            frame,
            text="JobDir: -",
            bg=THEME["window"],
            fg=THEME["muted"],
            anchor="w",
            font=("Segoe UI", 9),
        )
        self.expert_jobdir_label.pack(fill="x", pady=(0, 4))

        path_grid = tk.Frame(frame, bg=THEME["window"])
        path_grid.pack(fill="x")
        path_buttons = [
            ("Setup", self.open_setup_dialog),
            ("Konfig", lambda: self.open_path(CONFIG_PATH)),
            ("Backup", lambda: self.open_path(self.config["backup_dir"])),
            ("Farben", lambda: self.open_path(self.config["color_root"])),
            ("CG Profil", lambda: self.open_path(Path(self.config["colorgate_cos"]).parent)),
            ("Druckdaten", lambda: self.open_path(self.config["output_printdata_dir"])),
            ("CG Jobs", lambda: self.open_path(self.config["colorgate_jobdir"])),
            ("Info", self.show_about),
            ("Update", self.check_for_updates_manual),
        ]
        for index, (label, command) in enumerate(path_buttons):
            button = tk.Button(
                path_grid,
                text=label,
                command=command,
                bg=THEME["panel_alt"],
                fg=THEME["text"],
                activebackground=THEME["button_active"],
                activeforeground=THEME["text"],
                relief="solid",
                bd=1,
                highlightthickness=0,
                padx=4,
                pady=5,
                font=("Segoe UI", 8),
            )
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2)
        path_grid.columnconfigure(0, weight=1)
        path_grid.columnconfigure(1, weight=1)

        action_grid = tk.Frame(frame, bg=THEME["window"])
        action_grid.pack(fill="x", pady=(6, 4))
        ttk.Button(action_grid, text="Nur prüfen", command=self.check_color_sync).grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(action_grid, text="Master neu bauen", command=self.start_color_sync).grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(action_grid, text="JobDir leeren", command=self.clean_jobdir_manual).grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(action_grid, text="Shutdown erzwingen", command=self.force_shutdown).grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        action_grid.columnconfigure(0, weight=1)
        action_grid.columnconfigure(1, weight=1)

        self.paths_text = tk.Text(
            frame,
            height=7,
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            relief="flat",
            font=("Consolas", 8),
            wrap="word",
        )
        self.paths_text.pack(fill="x", pady=(4, 0))
        self.paths_text.insert("end", self._path_summary())
        self.paths_text.configure(state="disabled")

        details = tk.PanedWindow(frame, orient="horizontal", bg=THEME["window"], sashwidth=4)
        details.pack(fill="both", expand=True, pady=(6, 0))
        self.colors_text = tk.Text(
            details,
            height=8,
            width=24,
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
        )
        self.profiles_text = tk.Text(
            details,
            height=8,
            width=24,
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
        )
        details.add(self.colors_text)
        details.add(self.profiles_text)

        self.log_text = tk.Text(
            frame,
            height=10,
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
        )
        self.log_text.pack(fill="both", expand=True, pady=(6, 0))
        self.log_text.insert("end", self.logger.recent_text())
        self.log_text.configure(state="disabled")
        return frame

    def _schedule_status_refresh(self) -> None:
        self.refresh_statuses()
        self.root.after(5000, self._schedule_status_refresh)

    def refresh_statuses(self) -> None:
        nas_root = as_path(self.config["nas_root"])
        color_root = as_path(self.config["color_root"])
        local_paths = [
            as_path(self.config["colorgate_root"]),
            as_path(self.config["colorgate_ini"]),
            as_path(self.config["colorgate_cos"]),
        ]

        self.status_network.set(
            "green" if nas_root.exists() and color_root.exists() else "red",
            "ok" if nas_root.exists() and color_root.exists() else "fehlt",
        )
        local_ok = all(path.exists() for path in local_paths)
        self.status_local.set("green" if local_ok else "red", "ok" if local_ok else "fehlt")

        if self.last_sync_result:
            self.status_match.set(
                self.last_sync_result.severity,
                self._sync_short_text(self.last_sync_result),
            )
        else:
            self.status_match.set("gray", "nicht geprüft")
        self._update_color_overview_status()

        output_color, output_text = self.cleaner.output_status()
        job_color, job_text = self.cleaner.jobdir_status()
        self.status_output.set(output_color, output_text)
        if hasattr(self, "expert_jobdir_label"):
            self.expert_jobdir_label.configure(text=f"JobDir: {job_text}")
        self._maybe_auto_clean_output()

    def _update_color_overview_status(self) -> None:
        if not hasattr(self, "status_color_overview"):
            return
        if self.last_sync_result and self._result_has_color_overview_error(self.last_sync_result):
            self.status_color_overview.set("red", "Fehler")
            return
        if self.last_sync_result and self.last_sync_result.severity in {"green", "yellow"}:
            self.status_color_overview.set("green", "aktuell")
            return
        overview_csv = as_path(self.config.get("color_overview_csv", ""))
        overview_html = as_path(self.config.get("color_overview_html", ""))
        if overview_csv.exists() and overview_html.exists():
            self.status_color_overview.set("yellow", "prüfen")
        else:
            self.status_color_overview.set("red", "Fehler")

    def _result_has_color_overview_error(self, result: SyncResult) -> bool:
        messages = result.errors + result.warnings
        return any("Farbübersicht konnte nicht geschrieben werden" in message for message in messages)

    def _maybe_auto_clean_output(self) -> None:
        if not self.config.get("auto_clean_output_printdata", True):
            return
        interval = int(self.config.get("output_clean_interval_seconds", 60))
        if self.output_clean_running:
            return
        if time.time() - self.last_auto_clean_at < interval:
            return

        self.last_auto_clean_at = time.time()
        output_color, output_text = self.cleaner.output_status()
        if output_color == "yellow" and "enthält" in output_text:
            self._start_output_clean(manual=False)

    def _set_pdf_controls(self, visible: bool) -> None:
        self.pdf_controls_visible = visible
        self.pdf_toggle_button.configure(text=("▾" if visible else "▸") + " PDF verfeinern")
        if visible:
            self.pdf_button_grid.pack(fill="x")
        else:
            self.pdf_button_grid.pack_forget()

    def toggle_pdf_controls(self) -> None:
        self._set_pdf_controls(not self.pdf_controls_visible)
        self._fit_main_window()

    def _fit_main_window(self) -> None:
        if not hasattr(self, "window_layout"):
            return
        collapse = (lambda: self._set_pdf_controls(False)) if self.calc_frame.winfo_manager() else None
        self.window_layout.fit(collapse_pdf=collapse, min_width=520 if self.expert_visible else 240)

    def toggle_calculator(self) -> None:
        if self.calc_frame.winfo_manager():
            self.calc_frame.pack_forget()
        else:
            self.calc_frame.pack(after=self.rechner_button, fill="x", pady=(4, 8))
            self.calc_entry.focus_set()
        self._fit_main_window()

    def calculate_expression(self) -> None:
        try:
            result = self.calculator.evaluate(self.calc_entry.get())
            self.calc_result.configure(text=f"Ergebnis: {self._format_number(result)}")
        except Exception as exc:
            self.calc_result.configure(text=f"Fehler: {exc}")

    def convert_pt_to_mm(self) -> None:
        try:
            value = self.calculator.evaluate(self.calc_entry.get())
            self.calc_result.configure(text=f"{self._format_number(self.calculator.pt_to_mm(value))} mm")
        except Exception as exc:
            self.calc_result.configure(text=f"Fehler: {exc}")

    def convert_mm_to_pt(self) -> None:
        try:
            value = self.calculator.evaluate(self.calc_entry.get())
            self.calc_result.configure(text=f"{self._format_number(self.calculator.mm_to_pt(value))} pt")
        except Exception as exc:
            self.calc_result.configure(text=f"Fehler: {exc}")

    def _format_number(self, value: float) -> str:
        return f"{value:.4f}".rstrip("0").rstrip(".")

    def start_color_sync(self) -> None:
        try:
            issues = self.color_manager.inspect_single_color_issues()
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Farbdateien konnten nicht geprüft werden:\n{exc}")
            return
        self._preflight_issue_files = {issue.path.name for issue in issues}
        for issue in issues:
            choice = self._show_single_color_issue(issue)
            if choice == "abort":
                self._preflight_issue_files = set()
                self.main_status_label.configure(text="Farbabgleich abgebrochen; keine Änderung am Master")
                return
        self.main_status_label.configure(text="Farbabgleich läuft...")
        self._run_background(self._sync_worker, write_master=True)

    def _show_single_color_issue(self, issue: SingleColorIssue) -> str:
        dialog = tk.Toplevel(self.root)
        dialog.title("Farbdatei prüfen")
        dialog.configure(bg=THEME["window"])
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.geometry("560x410")
        result = {"choice": "abort"}

        entry_names = [line.split("\n", 1)[0] for line in issue.entries if line.strip()]
        actual_name = entry_names[0] if entry_names else "Kein Farbname gespeichert"
        if issue.kind == "foreign":
            title = "Achtung: anderer Farbname gespeichert"
            notice = "Diese Datei sieht nicht nach einem einfachen Tippfehler aus. Sie wird nicht übernommen."
            notice_color = THEME["red"]
        elif issue.kind == "missing_replacement":
            title = "Keine Ersatzfarbe in der Datei"
            notice = "Die Datei enthält keine wirksamen Ersatzwerte und wird als Originalfarbe akzeptiert."
            notice_color = THEME["text"]
        elif issue.kind == "mismatch":
            title = "Dateiname und gespeicherter Farbname unterscheiden sich"
            notice = "Hast du dich vertippt? Wähle, welcher Name stimmen soll. Vorher wird ein Backup erstellt."
            notice_color = THEME["text"]
        elif issue.kind == "duplicate":
            title = "Mehrere gleiche Farbnamen in einer Datei"
            notice = "Bitte prüfe die Datei im Ordner. Sie wird bis dahin nicht übernommen."
            notice_color = THEME["red"]
        elif issue.kind == "empty":
            title = "In der Datei fehlt der Farbname"
            notice = "Die Datei enthält keinen gespeicherten Farbeintrag und wird nicht übernommen."
            notice_color = THEME["red"]
        else:
            title = "Die Farbdatei kann nicht gelesen werden"
            notice = "Die Datei wird nicht übernommen. Bitte prüfe sie im Ordner."
            notice_color = THEME["red"]

        tk.Label(
            dialog,
            text=title,
            bg=THEME["window"],
            fg=notice_color,
            justify="left",
            anchor="w",
            wraplength=500,
            font=("Segoe UI", 13, "bold"),
        ).pack(fill="x", padx=16, pady=(16, 6))
        tk.Label(
            dialog,
            text=notice,
            bg=THEME["window"],
            fg=THEME["text"],
            justify="left",
            anchor="w",
            wraplength=500,
        ).pack(fill="x", padx=16, pady=(0, 10))

        preview = tk.Frame(dialog, bg=THEME["panel"], padx=12, pady=10,
                           highlightbackground=THEME["border"], highlightthickness=1)
        preview.pack(fill="x", padx=16, pady=(0, 10))
        file_row = tk.Frame(preview, bg=THEME["panel"])
        file_row.pack(fill="x")
        file_icon = tk.Canvas(file_row, width=30, height=36, bg=THEME["panel"],
                              highlightthickness=0, bd=0)
        file_icon.pack(side="left", padx=(0, 10))
        file_icon.create_rectangle(7, 2, 23, 33, fill=THEME["entry"], outline=THEME["muted"])
        file_icon.create_line(11, 11, 19, 11, fill=THEME["muted"])
        file_icon.create_line(11, 16, 19, 16, fill=THEME["muted"])
        file_icon.create_line(11, 21, 19, 21, fill=THEME["muted"])
        file_text = tk.Frame(file_row, bg=THEME["panel"])
        file_text.pack(side="left", fill="x", expand=True)
        tk.Label(file_text, text="DATEINAME", bg=THEME["panel"], fg=THEME["muted"],
                 anchor="w", font=("Segoe UI", 8, "bold")).pack(fill="x")
        tk.Label(file_text, text=issue.path.name, bg=THEME["panel"], fg=THEME["text"],
                 anchor="w", font=("Segoe UI", 11, "bold"), wraplength=455).pack(fill="x", pady=(0, 7))
        tk.Label(file_text, text=f"Farbname in der Datei: {actual_name}", bg=THEME["panel"],
                 fg=THEME["text"], anchor="w", font=("Segoe UI", 10), wraplength=455).pack(fill="x")

        buttons = tk.Frame(dialog, bg=THEME["window"])
        buttons.pack(fill="x", padx=16, pady=(0, 4))
        navigation = tk.Frame(dialog, bg=THEME["window"])
        navigation.pack(fill="x", padx=16, pady=(0, 16))

        def finish(choice: str) -> None:
            result["choice"] = choice
            dialog.destroy()

        def correct(action: str) -> None:
            try:
                self.color_manager.resolve_single_color_issue(issue, action)
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Korrektur nicht möglich:\n{exc}", parent=dialog)
                return
            finish("fixed")

        if issue.can_rename:
            tk.Button(
                buttons,
                text="Gespeicherten Farbnamen übernehmen",
                command=lambda: correct("rename_file"),
                wraplength=215,
                justify="center",
            ).pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=5)
            tk.Button(
                buttons,
                text="Dateinamen übernehmen",
                command=lambda: correct("rename_entry"),
                wraplength=190,
                justify="center",
            ).pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=5)
        elif issue.kind == "foreign":
            tk.Label(
                buttons,
                text=f"Datei enthält: {actual_name}\nErwartet laut Dateiname: {issue.file_color}",
                bg=THEME["window"], fg=THEME["red"], justify="left", anchor="w",
                wraplength=500,
            ).pack(fill="x", pady=(0, 8))
        tk.Label(
            navigation,
            text="Bei einer Änderung wird vorher automatisch eine Sicherung erstellt.",
            bg=THEME["window"], fg=THEME["muted"], anchor="w", wraplength=500,
        ).pack(fill="x", pady=(0, 8))
        tk.Button(
            navigation,
            text="Ordner öffnen",
            command=lambda: (self.open_path(issue.path.parent), finish("abort")),
        ).pack(side="left")
        tk.Button(navigation, text="Überspringen", command=lambda: finish("skip")).pack(side="right", padx=(6, 0))
        tk.Button(navigation, text="Abbrechen", command=lambda: finish("abort")).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", lambda: finish("abort"))
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result["choice"]

    def startup_color_check(self) -> None:
        if self.setup_required():
            return
        if self.last_sync_result is not None:
            return
        self.main_status_label.configure(text="Farbabgleich wird geprüft...")
        self._run_background(self._startup_color_check_worker)

    def _startup_color_check_worker(self) -> None:
        result = self.color_manager.check_master_status()
        self.root.after(0, lambda: self._apply_sync_result_no_dialog(result))

    def check_color_sync(self) -> None:
        self.main_status_label.configure(text="Farbabgleich-Prüfung läuft...")
        self._run_background(self._sync_worker, write_master=False)

    def _sync_worker(self, write_master: bool = True) -> None:
        if write_master:
            result = self.color_manager.rebuild_master(write_master=True)
        else:
            result = self.color_manager.check_master_status()
        self.root.after(0, lambda: self._apply_sync_result(result))

    def _apply_sync_result(self, result: SyncResult) -> None:
        self.last_sync_result = result
        self.main_status_label.configure(text=self._sync_detail_text(result))
        self.status_match.set(result.severity, self._sync_short_text(result))
        self._update_color_overview_status()
        self._update_expert_details(result)
        explained = self._preflight_issue_files
        self._preflight_issue_files = set()
        remaining_warnings = [warning for warning in result.warnings if not any(warning.startswith(name + ":") or warning.startswith(name + " enthält") for name in explained)]
        if result.severity == "red":
            messagebox.showerror(APP_NAME, result.message + self._detail_suffix(result))
        elif result.severity == "yellow":
            if remaining_warnings or result.errors or not explained:
                shown = copy.copy(result)
                shown.warnings = remaining_warnings
                messagebox.showwarning(APP_NAME, result.message + self._detail_suffix(shown))
        else:
            messagebox.showinfo(APP_NAME, result.message)

    def _detail_suffix(self, result: SyncResult) -> str:
        details = result.errors or result.warnings
        if not details:
            return ""
        if details and details[0] == result.message:
            details = details[1:]
        if not details:
            return ""
        return "\n\n" + "\n".join(details[:8])

    def _update_expert_details(self, result: SyncResult) -> None:
        if not hasattr(self, "colors_text"):
            return
        self.colors_text.configure(state="normal")
        self.colors_text.delete("1.0", "end")
        self.colors_text.insert("end", "ColorEntry-Namen\n\n" + "\n".join(result.colors))
        self.colors_text.configure(state="disabled")

        profile_lines = [
            "Profilprüfung:",
            f"Im normalen Farbabgleich für Version {APP_VERSION} deaktiviert.",
            "",
            "ColorGate übernimmt Änderungen an mprint4c-master.cct beim Import neuer Jobs.",
        ]
        if result.warnings:
            profile_lines.append("")
            profile_lines.append("Warnungen:")
            profile_lines.extend(result.warnings)
        if result.errors:
            profile_lines.append("")
            profile_lines.append("Fehler:")
            profile_lines.extend(result.errors)
        self.profiles_text.configure(state="normal")
        self.profiles_text.delete("1.0", "end")
        self.profiles_text.insert("end", "Profile / Zusatzprüfung\n\n" + "\n".join(profile_lines))
        self.profiles_text.configure(state="disabled")

    def clean_output_manual(self) -> None:
        self._start_output_clean(manual=True)

    def _start_output_clean(self, manual: bool) -> None:
        if self.output_clean_running:
            return
        self.output_clean_cancel_event.clear()
        self.output_clean_running = True
        self.status_output.set("yellow", "wird geleert")
        self.main_status_label.configure(text="Output wird geleert...")
        if hasattr(self, "cancel_output_button") and not self.cancel_output_button.winfo_ismapped():
            self.cancel_output_button.pack(fill="x", pady=3, before=self.rechner_button)
        self._run_background(self._clean_output_worker, manual=manual)

    def cancel_output_cleaning(self) -> None:
        if self.output_clean_running:
            self.output_clean_cancel_event.set()
            self.main_status_label.configure(text="Aufräumen wird gestoppt...")

    def _clean_output_worker(self, manual: bool = False) -> None:
        deleted = 0
        skipped: list[str] = []
        try:
            deleted, skipped = self.cleaner.clean_output(
                manual=manual,
                cancel_event=self.output_clean_cancel_event,
            )
        except Exception as exc:
            skipped = [f"Fehler beim Aufräumen: {exc}"]
            self.logger.log(skipped[0], "ERROR")
        finally:
            self.output_clean_running = False
        self.root.after(0, lambda: self._after_clean("OUTPUT_PRINTDATA", deleted, skipped, manual))

    def clean_jobdir_manual(self) -> None:
        if not messagebox.askyesno(
            APP_NAME,
            "JobDir wirklich leeren?\n\nEs werden nur stabile Dateien gelöscht, keine Ordner.",
        ):
            return
        self.main_status_label.configure(text="JobDir wird geprüft...")
        self._run_background(self._clean_jobdir_worker)

    def _clean_jobdir_worker(self) -> None:
        deleted, skipped = self.cleaner.clean_jobdir()
        self.root.after(0, lambda: self._after_clean("JobDir", deleted, skipped, True))

    def _after_clean(self, label: str, deleted: int, skipped: list[str], show_dialog: bool) -> None:
        if hasattr(self, "cancel_output_button") and self.cancel_output_button.winfo_ismapped():
            self.cancel_output_button.pack_forget()
        text = f"{label}: {deleted} Datei(en) gelöscht"
        if skipped:
            text += f", {len(skipped)} übersprungen"
        self.main_status_label.configure(text=text)
        self.refresh_statuses()
        if show_dialog:
            if skipped:
                messagebox.showwarning(APP_NAME, text + "\n\n" + "\n".join(skipped[:10]))
            else:
                messagebox.showinfo(APP_NAME, text)

    def choose_pdf_for_reduction(self, width_pt: float) -> None:
        if self.pdf_reduce_running:
            messagebox.showwarning(APP_NAME, "PDF-Reduktion läuft bereits.")
            return
        width_label = format_pt_value(width_pt)
        pdf_names = filedialog.askopenfilenames(
            title=f"PDF reduzieren - {width_label} pt",
            filetypes=[("PDF-Dateien", "*.pdf"), ("Alle Dateien", "*.*")],
        )
        if not pdf_names:
            return
        self.pdf_reduce_cancel_event.clear()
        self.pdf_reduce_running = True
        if hasattr(self, "cancel_pdf_button") and not self.cancel_pdf_button.winfo_ismapped():
            self.cancel_pdf_button.pack(fill="x", pady=(6, 0))
        self.main_status_label.configure(text=f"PDF-Reduktion {width_label} pt startet...")
        self.logger.log(f"PDF-Reduktion {width_label} pt ausgewählt: {len(pdf_names)} PDF(s)")
        self._run_background(
            self._pdf_reduce_worker,
            pdf_paths=[Path(pdf_name) for pdf_name in pdf_names],
            width_pt=width_pt,
        )

    def cancel_pdf_reduction(self) -> None:
        if self.pdf_reduce_running:
            self.pdf_reduce_cancel_event.set()
            self.main_status_label.configure(text="PDF-Reduktion wird gestoppt...")

    def _pdf_reduce_worker(self, pdf_paths: list[Path], width_pt: float) -> None:
        saved_paths: list[Path] = []
        errors: list[str] = []
        try:
            total = len(pdf_paths)
            for index, pdf_path in enumerate(pdf_paths, start=1):
                if self.pdf_reduce_cancel_event.is_set():
                    errors.append("PDF-Reduktion wurde gestoppt.")
                    break
                self.root.after(
                    0,
                    lambda current=index, count=total, name=pdf_path.name: self.main_status_label.configure(
                        text=f"PDF {current}/{count}: {name}"
                    ),
                )
                try:
                    reducer = PdfReducer(
                        self.config,
                        self.logger,
                        status_callback=lambda text: self.root.after(0, lambda: self.main_status_label.configure(text=text)),
                        cancel_event=self.pdf_reduce_cancel_event,
                        variants_pt=[width_pt],
                        missing_codes_callback=self._resolve_missing_pdf_codes,
                        confirm_without_codes_callback=self._confirm_pdf_reduce_without_codes,
                    )
                    saved_paths.extend(reducer.reduce_pdf(pdf_path))
                except Exception as exc:
                    error = f"{pdf_path.name}: {exc}"
                    errors.append(error)
                    self.logger.log(f"PDF-Reduktion fehlgeschlagen: {error}", "ERROR")
        finally:
            self.pdf_reduce_running = False
        self.root.after(0, lambda: self._after_pdf_reduction(saved_paths, errors))

    def _after_pdf_reduction(self, saved_paths: list[Path], errors: list[str]) -> None:
        if hasattr(self, "cancel_pdf_button") and self.cancel_pdf_button.winfo_ismapped():
            self.cancel_pdf_button.pack_forget()
        if not saved_paths:
            self.main_status_label.configure(text="Keine PDF-Dateien erzeugt")
            detail = "\n\n" + "\n".join(errors[:8]) if errors else ""
            messagebox.showwarning(APP_NAME, "Keine PDF-Dateien erzeugt." + detail)
            return
        if errors:
            self.main_status_label.configure(text=f"PDF-Reduktion fertig: {len(saved_paths)} Datei(en), Warnungen")
            messagebox.showwarning(
                APP_NAME,
                f"PDF-Reduktion fertig: {len(saved_paths)} Datei(en)\n\n"
                "Nicht verarbeitet:\n"
                + "\n".join(errors[:8]),
            )
        else:
            self.main_status_label.configure(text=f"PDF-Reduktion fertig: {len(saved_paths)} Datei(en)")
            messagebox.showinfo(
                APP_NAME,
                "PDF-Reduktion fertig:\n\n" + "\n".join(str(path) for path in saved_paths),
            )

    def _confirm_pdf_reduce_without_codes(self, page_number: int) -> bool:
        decision = {"value": False}
        finished = threading.Event()

        def ask() -> None:
            decision["value"] = messagebox.askyesno(
                APP_NAME,
                f"Auf Seite {page_number} wurde kein QR/EAN-Code sicher erkannt.\n\n"
                "Trotzdem reduzieren?\n\n"
                "Nur mit Ja fortfahren, wenn diese PDF wirklich keine Codes enthält.",
            )
            finished.set()

        self.root.after(0, ask)
        finished.wait()
        return decision["value"]

    def _resolve_missing_pdf_codes(
        self,
        page_number: int,
        detect_image: object,
    ) -> list[tuple[int, int, int, int]] | None:
        decision: dict[str, list[tuple[int, int, int, int]] | None] = {"value": None}
        finished = threading.Event()

        def ask() -> None:
            try:
                decision["value"] = self._show_manual_code_dialog(page_number, detect_image)
            finally:
                finished.set()

        self.root.after(0, ask)
        finished.wait()
        return decision["value"]

    def _show_manual_code_dialog(
        self,
        page_number: int,
        detect_image: object,
    ) -> list[tuple[int, int, int, int]] | None:
        try:
            from PIL import Image as PILImage
            from PIL import ImageTk
        except Exception:
            if self._confirm_pdf_reduce_without_codes(page_number):
                return []
            return None

        result: dict[str, list[tuple[int, int, int, int]] | None] = {"value": None}
        original_width, original_height = detect_image.size
        screen_width = max(640, self.root.winfo_screenwidth())
        screen_height = max(480, self.root.winfo_screenheight())
        max_width = min(960, screen_width - 120)
        max_height = min(680, screen_height - 230)
        scale = min(max_width / max(1, original_width), max_height / max(1, original_height), 1.0)
        preview_size = (
            max(1, int(round(original_width * scale))),
            max(1, int(round(original_height * scale))),
        )

        preview_image = detect_image.convert("RGB")
        if preview_size != detect_image.size:
            resample = getattr(getattr(PILImage, "Resampling", PILImage), "LANCZOS")
            preview_image = preview_image.resize(preview_size, resample)

        dialog = tk.Toplevel(self.root)
        dialog.title("QR/EAN markieren")
        dialog.configure(bg=THEME["window"])
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(True, True)

        message = tk.Label(
            dialog,
            text=(
                f"Seite {page_number}: Kein QR/EAN-Code sicher erkannt.\n"
                "Ziehe einen oder mehrere Kästen um QR/EAN-Codes. Bei EAN bitte die Zahlen mit einschließen."
            ),
            bg=THEME["window"],
            fg=THEME["text"],
            justify="left",
            anchor="w",
            wraplength=max(360, preview_size[0]),
            font=("Segoe UI", 10),
        )
        message.pack(fill="x", padx=12, pady=(12, 8))

        canvas_frame = tk.Frame(dialog, bg=THEME["window"])
        canvas_frame.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        canvas = tk.Canvas(
            canvas_frame,
            width=preview_size[0],
            height=preview_size[1],
            bg=THEME["entry"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            cursor="crosshair",
        )
        canvas.pack(fill="both", expand=True)

        photo = ImageTk.PhotoImage(preview_image)
        canvas.create_image(0, 0, anchor="nw", image=photo)
        canvas.image = photo

        status_label = tk.Label(
            dialog,
            text="Noch keine Markierung.",
            bg=THEME["window"],
            fg=THEME["muted"],
            anchor="w",
            font=("Segoe UI", 9),
        )
        status_label.pack(fill="x", padx=12, pady=(0, 8))

        boxes: list[tuple[int, int, int, int]] = []
        rect_ids: list[int] = []
        drag_state: dict[str, int | None] = {
            "x": None,
            "y": None,
            "rect": None,
        }

        def clamp(value: int, minimum: int, maximum: int) -> int:
            return max(minimum, min(maximum, value))

        def update_status() -> None:
            count = len(boxes)
            if count == 1:
                status_label.configure(text="1 Schutzbereich markiert.")
            else:
                status_label.configure(text=f"{count} Schutzbereiche markiert.")

        def to_original_box(x0: int, y0: int, x1: int, y1: int) -> tuple[int, int, int, int]:
            return (
                clamp(int(round(x0 / scale)), 0, original_width),
                clamp(int(round(y0 / scale)), 0, original_height),
                clamp(int(round(x1 / scale)), 0, original_width),
                clamp(int(round(y1 / scale)), 0, original_height),
            )

        def canvas_xy(event: tk.Event) -> tuple[int, int]:
            return (
                clamp(int(canvas.canvasx(event.x)), 0, preview_size[0]),
                clamp(int(canvas.canvasy(event.y)), 0, preview_size[1]),
            )

        def on_press(event: tk.Event) -> None:
            x, y = canvas_xy(event)
            drag_state["x"] = x
            drag_state["y"] = y
            rect_id = canvas.create_rectangle(x, y, x, y, outline="#d11d1d", width=2)
            drag_state["rect"] = rect_id

        def on_drag(event: tk.Event) -> None:
            rect_id = drag_state.get("rect")
            start_x = drag_state.get("x")
            start_y = drag_state.get("y")
            if rect_id is None or start_x is None or start_y is None:
                return
            x, y = canvas_xy(event)
            canvas.coords(rect_id, start_x, start_y, x, y)

        def on_release(event: tk.Event) -> None:
            rect_id = drag_state.get("rect")
            start_x = drag_state.get("x")
            start_y = drag_state.get("y")
            if rect_id is None or start_x is None or start_y is None:
                return
            end_x, end_y = canvas_xy(event)
            x0, x1 = sorted((int(start_x), end_x))
            y0, y1 = sorted((int(start_y), end_y))
            drag_state["x"] = None
            drag_state["y"] = None
            drag_state["rect"] = None
            if x1 - x0 < 6 or y1 - y0 < 6:
                canvas.delete(rect_id)
                return
            canvas.coords(rect_id, x0, y0, x1, y1)
            rect_ids.append(int(rect_id))
            boxes.append(to_original_box(x0, y0, x1, y1))
            update_status()

        def delete_last() -> None:
            if not boxes:
                return
            boxes.pop()
            rect_id = rect_ids.pop()
            canvas.delete(rect_id)
            update_status()

        def accept_boxes() -> None:
            if not boxes:
                messagebox.showwarning(
                    APP_NAME,
                    "Bitte erst einen Kasten ziehen oder bewusst ohne Code reduzieren.",
                    parent=dialog,
                )
                return
            result["value"] = list(boxes)
            dialog.destroy()

        def accept_without_codes() -> None:
            if messagebox.askyesno(
                APP_NAME,
                "Wirklich ohne QR/EAN-Schutz reduzieren?\n\n"
                "Nur mit Ja fortfahren, wenn diese PDF keine Codes enthält oder die Codes egal sind.",
                parent=dialog,
            ):
                result["value"] = []
                dialog.destroy()

        def cancel() -> None:
            result["value"] = None
            dialog.destroy()

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<ButtonRelease-1>", on_release)

        button_row = tk.Frame(dialog, bg=THEME["window"])
        button_row.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(button_row, text="Abbrechen", command=cancel).pack(side="left")
        ttk.Button(button_row, text="Letzte löschen", command=delete_last).pack(side="left", padx=(8, 0))
        ttk.Button(button_row, text="Trotzdem ohne Code reduzieren", command=accept_without_codes).pack(side="right")
        ttk.Button(button_row, text="Markierung übernehmen", command=accept_boxes).pack(side="right", padx=(0, 8))

        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.update_idletasks()
        x_pos = max(0, (screen_width - dialog.winfo_width()) // 2)
        y_pos = max(0, (screen_height - dialog.winfo_height()) // 3)
        dialog.geometry(f"+{x_pos}+{y_pos}")
        dialog.focus_force()
        self.root.wait_window(dialog)
        return result["value"]

    def shutdown_flow(self) -> None:
        if not messagebox.askyesno(
            APP_NAME,
            "Wollen Sie den Rechner wirklich herunterfahren?",
            default=messagebox.NO,
        ):
            self.main_status_label.configure(text="Herunterfahren abgebrochen.")
            return
        self.main_status_label.configure(text="Feierabend läuft. Sie müssen nichts mehr tun.")
        self._run_background(self._shutdown_prepare_worker)

    def _shutdown_prepare_worker(self) -> None:
        sync_result = self.color_manager.rebuild_master(write_master=True)
        deleted, skipped = self.cleaner.clean_output(manual=True)
        self.root.after(0, lambda: self._continue_shutdown(sync_result, deleted, skipped))

    def _continue_shutdown(self, sync_result: SyncResult, deleted: int, skipped: list[str]) -> None:
        self._apply_sync_result_no_dialog(sync_result)
        if sync_result.severity == "red":
            self.logger.log(
                "Feierabend: Farbabgleich rot, Shutdown wird trotzdem ohne Rückfrage gestartet",
                "ERROR",
            )

        if skipped:
            self.logger.log(
                f"Feierabend: OUTPUT_PRINTDATA übersprungen: {len(skipped)} Datei(en)",
                "WARNING",
            )

        open_processes = self._close_known_processes()
        if open_processes:
            self.logger.log(
                "Feierabend: Prozesse noch offen: " + ", ".join(open_processes),
                "WARNING",
            )

        self.main_status_label.configure(text="Rechner wird jetzt heruntergefahren. Sie müssen nichts mehr tun.")
        self._run_windows_shutdown(force=False)

    def _apply_sync_result_no_dialog(self, result: SyncResult) -> None:
        self.last_sync_result = result
        self.status_match.set(result.severity, self._sync_short_text(result))
        self.main_status_label.configure(text=self._sync_detail_text(result))
        self._update_color_overview_status()
        self._update_expert_details(result)

    def _sync_short_text(self, result: SyncResult) -> str:
        if result.severity == "green":
            return "OK"
        if result.severity == "yellow":
            return "Warnung"
        if result.severity == "red":
            return "Fehler"
        return "unbekannt"

    def _sync_detail_text(self, result: SyncResult) -> str:
        if result.severity == "red":
            return result.message
        if result.severity == "yellow":
            if result.warnings:
                return "; ".join(result.warnings[:2])
            return "Prüfung mit Warnung abgeschlossen"
        return result.message

    def force_shutdown(self) -> None:
        if not self.expert_visible:
            return
        if messagebox.askyesno(
            APP_NAME,
            "Shutdown erzwingen?\n\nDas ist nur für den Expertmodus gedacht.",
        ):
            self._run_windows_shutdown(force=True)

    def _close_known_processes(self) -> list[str]:
        if os.name != "nt":
            self.logger.log("Prozess-Schließen übersprungen: nicht Windows", "WARNING")
            return []

        remaining: list[str] = []
        for process_name in self.config.get("known_processes", []):
            if not process_name:
                continue
            if not self._is_process_running(process_name):
                continue
            self.logger.log(f"Versuche Prozess sauber zu schließen: {process_name}")
            try:
                subprocess.run(
                    ["taskkill", "/IM", process_name],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except Exception as exc:
                self.logger.log(f"taskkill fehlgeschlagen für {process_name}: {exc}", "ERROR")
            time.sleep(3)
            if self._is_process_running(process_name):
                remaining.append(process_name)
        return remaining

    def _is_process_running(self, process_name: str) -> bool:
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {process_name}"],
                check=False,
                capture_output=True,
                text=True,
                timeout=8,
            )
            return process_name.lower() in completed.stdout.lower()
        except Exception:
            return False

    def _run_windows_shutdown(self, force: bool = False) -> None:
        if os.name != "nt":
            messagebox.showwarning(APP_NAME, "Shutdown wird nur auf Windows ausgefuehrt.")
            self.logger.log("Shutdown übersprungen: nicht Windows", "WARNING")
            return

        command = ["shutdown", "/s", "/t", "5", "/c", f"{APP_NAME}: Feierabend"]
        if force:
            command.insert(2, "/f")
        try:
            subprocess.Popen(command)
            self.logger.log("Windows-Shutdown gestartet")
            self.main_status_label.configure(text="Rechner wird jetzt heruntergefahren. Sie müssen nichts mehr tun.")
        except Exception as exc:
            self.logger.log(f"Shutdown fehlgeschlagen: {exc}", "ERROR")
            messagebox.showerror(APP_NAME, f"Shutdown fehlgeschlagen:\n{exc}")

    def toggle_expert(self, _event: object | None = None) -> None:
        current_y = self.root.winfo_y()
        right_edge = self.expert_toggle_button.winfo_rootx() + self.expert_toggle_button.winfo_width()
        self.expert_visible = not self.expert_visible
        if self.expert_visible:
            self.expert_frame.pack(fill="both", expand=True)
            self.root.minsize(520, 620)
            current_height = max(self.root.winfo_height(), 720)
            target_width = 520
        else:
            self.expert_frame.pack_forget()
            target_width = int(self.config.get("window_width", 260))
            self.root.minsize(240, 520)
            current_height = max(self.root.winfo_height(), 620)
        target_x = max(0, right_edge - target_width)
        self.root.geometry(f"{target_width}x{current_height}+{target_x}+{max(0, current_y)}")

    def show_about(self) -> None:
        messagebox.showinfo(
            f"Info - {APP_NAME}",
            "\n".join(
                [
                    f"{APP_NAME} {APP_VERSION}",
                    "",
                    "Hilfstool für MJET-X / ColorGate / LP2000i.",
                    "",
                    "Funktionen:",
                    "- Kundenfarben in die Master-Farbtabelle übertragen",
                    "- Druckdaten-Übergabeordner sicher aufräumen",
                    "- PDF-Verfeinerung mit QR/EAN-Schutz",
                    "- Farbübersicht für die Vorstufe schreiben",
                    "",
                    f"by {APP_AUTHOR}",
                    APP_CONTACT,
                ]
            ),
        )

    def check_for_updates_startup(self) -> None:
        if not self.config.get("update_check_enabled", True):
            return
        if not str(self.config.get("update_check_url", "")).strip():
            return
        self._run_background(self._update_check_worker, show_if_current=False)

    def check_for_updates_manual(self) -> None:
        if self.update_install_running:
            return
        self.main_status_label.configure(text="Update wird geprüft...")
        self._run_background(self._update_check_worker, show_if_current=True)

    def _update_check_worker(self, show_if_current: bool = False) -> None:
        try:
            info = load_update_info(str(self.config.get("update_check_url", "")))
            latest_version = str(info.get("version", "")).strip()
            is_new = is_newer_version(latest_version, APP_VERSION)
            self.root.after(0, lambda: self._apply_update_check_result(info, is_new, show_if_current))
        except Exception as exc:
            self.logger.log(f"Update-Prüfung fehlgeschlagen: {exc}", "WARNING")
            if show_if_current:
                self.root.after(0, lambda: messagebox.showwarning(APP_NAME, f"Update-Prüfung fehlgeschlagen:\n{exc}"))
            self.root.after(0, lambda: self.main_status_label.configure(text="Update-Prüfung nicht möglich"))

    def _apply_update_check_result(self, info: dict, is_new: bool, show_if_current: bool) -> None:
        latest_version = str(info.get("version", "")).strip()
        download_url = str(info.get("url", "") or info.get("download_url", "")).strip()
        notes = str(info.get("notes", "") or info.get("hinweis", "")).strip()
        if is_new:
            message_lines = [
                f"Neue Version verfügbar: {latest_version}",
                f"Aktuelle Version: {APP_VERSION}",
            ]
            if notes:
                message_lines.extend(["", notes[:500]])
            self.main_status_label.configure(text=f"Update verfügbar: {latest_version}")
            if os.name == "nt" and getattr(sys, "frozen", False) and is_installable_release(info):
                if self.update_install_running:
                    return
                message_lines.extend(["", "Update herunterladen? Die Installation startet erst nach einer weiteren Bestätigung."])
                if messagebox.askyesno(APP_NAME, "\n".join(message_lines), parent=self.root):
                    self.update_install_running = True
                    self.main_status_label.configure(text=f"Update {latest_version} wird geladen...")
                    self._show_update_progress(latest_version)
                    self._run_background(self._download_update_worker, info=dict(info))
            else:
                if download_url:
                    message_lines.extend(["", f"Download: {download_url}"])
                message_lines.extend(["", "Die Installation per Klick ist nur in der Windows-EXE aus einem geprüften GitHub-Release verfügbar."])
                messagebox.showinfo(APP_NAME, "\n".join(message_lines), parent=self.root)
            return

        self.main_status_label.configure(text=f"{APP_NAME} ist aktuell")
        if show_if_current:
            messagebox.showinfo(APP_NAME, f"{APP_NAME} ist aktuell.\n\nInstalliert: {APP_VERSION}")

    def _show_update_progress(self, version: str) -> None:
        if self.update_progress_window is not None:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("MJET-X Helper aktualisieren")
        dialog.configure(bg=THEME["window"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(
            dialog,
            text=f"Version {version} wird heruntergeladen und geprüft...",
            bg=THEME["window"],
            fg=THEME["text"],
            anchor="w",
            font=("Segoe UI", 10, "bold"),
        ).pack(fill="x", padx=16, pady=(16, 8))
        self.update_progress_label = tk.Label(
            dialog,
            text="Download wird vorbereitet...",
            bg=THEME["window"],
            fg=THEME["muted"],
            anchor="w",
            font=("Segoe UI", 9),
        )
        self.update_progress_label.pack(fill="x", padx=16, pady=(0, 8))
        self.update_progress_bar = ttk.Progressbar(dialog, mode="indeterminate", maximum=100)
        self.update_progress_bar.pack(fill="x", padx=16, pady=(0, 16))
        self.update_progress_bar.start(12)
        self.update_progress_window = dialog
        self.root.update_idletasks()
        width, height = 400, 128
        x_pos = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y_pos = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x_pos}+{y_pos}")
        dialog.grab_set()

    def _set_update_progress(self, downloaded: int, total: int | None) -> None:
        if self.update_progress_window is None or self.update_progress_bar is None or self.update_progress_label is None:
            return
        if total and total > 0:
            if str(self.update_progress_bar.cget("mode")) != "determinate":
                self.update_progress_bar.stop()
                self.update_progress_bar.configure(mode="determinate")
            self.update_progress_bar.configure(maximum=100, value=min(100, downloaded * 100 / total))
            downloaded_mb = downloaded / (1024 * 1024)
            total_mb = total / (1024 * 1024)
            self.update_progress_label.configure(text=f"Download: {downloaded_mb:.1f} von {total_mb:.1f} MB")
        else:
            if str(self.update_progress_bar.cget("mode")) != "indeterminate":
                self.update_progress_bar.configure(mode="indeterminate")
                self.update_progress_bar.start(12)
            self.update_progress_label.configure(text=f"Download: {downloaded / (1024 * 1024):.1f} MB")

    def _close_update_progress(self) -> None:
        dialog = self.update_progress_window
        self.update_progress_window = None
        self.update_progress_bar = None
        self.update_progress_label = None
        if dialog is None:
            return
        try:
            dialog.grab_release()
            dialog.destroy()
        except tk.TclError:
            pass

    def _download_update_worker(self, info: dict) -> None:
        try:
            installer = download_verified_installer(
                info,
                progress_callback=lambda downloaded, total: self.root.after(
                    0, lambda done=downloaded, size=total: self._set_update_progress(done, size)
                ),
            )
            self.root.after(
                0,
                lambda path=installer, version=str(info["version"]): self._finish_update_download(path, version),
            )
        except Exception as exc:
            self.logger.log(f"Update-Download fehlgeschlagen: {exc}", "WARNING")
            self.root.after(0, lambda error=str(exc): self._update_download_failed(error))

    def _finish_update_download(self, installer: Path, version: str) -> None:
        self._close_update_progress()
        self._offer_verified_update(installer, version)

    def _update_download_failed(self, error: str) -> None:
        self._close_update_progress()
        self.update_install_running = False
        self.main_status_label.configure(text="Update konnte nicht geladen werden")
        messagebox.showerror(APP_NAME, f"Das Update wurde nicht gestartet:\n{error}", parent=self.root)

    def _offer_verified_update(self, installer: Path, version: str) -> None:
        self.main_status_label.configure(text=f"Update {version} bereit")
        confirmed = messagebox.askyesno(
            APP_NAME,
            f"Version {version} ist heruntergeladen und geprüft.\n\n"
            "Jetzt installieren? Der Helper wird dafür beendet. "
            "Bitte nur fortfahren, wenn gerade kein Druckauftrag läuft.",
            parent=self.root,
        )
        if not confirmed:
            self.update_install_running = False
            shutil.rmtree(installer.parent, ignore_errors=True)
            self.main_status_label.configure(text="Update auf später verschoben")
            return
        try:
            subprocess.Popen(
                [str(installer), "/SILENT", "/NORESTART", "/SP-"],
                cwd=str(installer.parent),
                close_fds=True,
                # The installer restarts the helper after this instance's temp files are removed.
                env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            )
        except Exception as exc:
            self.update_install_running = False
            shutil.rmtree(installer.parent, ignore_errors=True)
            messagebox.showerror(APP_NAME, f"Installer konnte nicht gestartet werden:\n{exc}", parent=self.root)
            return
        self.logger.log(f"Update-Installer für Version {version} gestartet")
        self._on_close()

    def maybe_open_initial_setup(self) -> None:
        if os.name != "nt" and not default_config_created():
            return
        if default_config_created() or self.setup_required():
            self.open_setup_dialog(required=True)

    def setup_required(self) -> bool:
        required_paths = [
            "color_root",
            "single_color_dir",
            "backup_dir",
            "output_printdata_dir",
        ]
        if not str(self.config.get("master_cct", "")).strip():
            return True
        if not str(self.config.get("color_overview_html", "")).strip():
            return True
        for key in required_paths:
            value = str(self.config.get(key, "")).strip()
            if not value:
                return True
            if key in {"color_root", "single_color_dir"} and not as_path(value).exists():
                return True
        return False

    def open_setup_dialog(self, required: bool = False) -> None:
        dialog = SetupDialog(self.root, self.config, required=required)
        if not dialog.result:
            return
        save_config(self.config)
        self._apply_config_after_setup()
        self.main_status_label.configure(text="Setup gespeichert")
        self.refresh_statuses()

    def _apply_config_after_setup(self) -> None:
        self.color_request_server.stop()
        self.color_manager = ColorTableManager(self.config, self.logger)
        self.color_request_server = ColorRequestServer(self.config, self.logger, self.color_manager)
        self.cleaner = SafeCleaner(self.config, self.logger)
        self.color_request_server.start()
        if hasattr(self, "paths_text"):
            self.paths_text.configure(state="normal")
            self.paths_text.delete("1.0", "end")
            self.paths_text.insert("end", self._path_summary())
            self.paths_text.configure(state="disabled")
        self.last_sync_result = None

    def open_color_overview(self) -> None:
        configured = str(self.config.get("color_overview_html", "")).strip()
        if not configured:
            messagebox.showinfo(APP_NAME, "Die Farbübersicht wurde noch nicht erstellt.")
            return
        path = Path(configured)
        try:
            if not path.exists():
                parent = path.parent
                if str(parent) and not parent.exists():
                    messagebox.showwarning(APP_NAME, "Die Farbübersicht ist derzeit nicht erreichbar.")
                else:
                    messagebox.showinfo(APP_NAME, "Die Farbübersicht wurde noch nicht erstellt.")
                return
            if path.is_absolute():
                webbrowser.open(path.resolve().as_uri())
            else:
                webbrowser.open(str(path.resolve()))
            self.main_status_label.configure(text="Farbübersicht geöffnet")
        except Exception as exc:
            self.logger.log(f"Farbübersicht konnte nicht geöffnet werden: {exc}", "ERROR")
            messagebox.showwarning(APP_NAME, "Die Farbübersicht ist derzeit nicht erreichbar.")

    def open_color_picker(self) -> None:
        try:
            from color_picker.dialog import ColorPickerDialog
            return ColorPickerDialog(self.root, self.config.get("colorgate_jobdir"), self.config,
                              color_manager=self.color_manager, sync_callback=self._apply_sync_result_no_dialog)
        except ImportError as exc:
            messagebox.showerror("Color-Picker", f"Abhängigkeit fehlt: {exc}\n"
                                 "python -m pip install PyMuPDF Pillow pikepdf", parent=self.root)

    def open_color_mixer(self) -> None:
        try:
            if self.color_mixer_window and self.color_mixer_window.exists():
                self.color_mixer_window.show()
                return
            self.color_mixer_window = ColorMixerWindow(self.root, self.config)
            self.main_status_label.configure(text="Farbmischer geöffnet")
        except Exception as exc:
            self.logger.log(f"Farbmischer konnte nicht geöffnet werden: {exc}", "ERROR")
            messagebox.showerror(APP_NAME, f"Farbmischer konnte nicht geöffnet werden:\n{exc}")

    def open_path(self, value: str | os.PathLike[str]) -> None:
        path = Path(value)
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Konnte nicht öffnen:\n{path}\n\n{exc}")

    def _path_summary(self) -> str:
        keys = [
            "nas_root",
            "color_root",
            "single_color_dir",
            "backup_dir",
            "master_cct",
            "colorgate_cos",
            "colorgate_jobdir",
            "output_printdata_dir",
        ]
        return "Pfade\n\n" + "\n".join(f"{key}: {self.config.get(key, '')}" for key in keys)

    def _on_log_line(self, line: str) -> None:
        if not hasattr(self, "log_text"):
            return

        def update() -> None:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        self.root.after(0, update)

    def _run_background(self, target: callable, **kwargs: object) -> None:
        thread = threading.Thread(target=target, kwargs=kwargs, daemon=True)
        thread.start()

    def _on_close(self) -> None:
        self.config["window_geometry"] = self.root.geometry()
        save_config(self.config)
        self.color_request_server.stop()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--preview", action="store_true", help="lokalen UI-Preview mit Demo-Daten starten")
    parser.add_argument("--preview-port", type=int, default=8766, help="Start-Port für den lokalen UI-Preview")
    parser.add_argument("--color-picker-self-test", metavar="BERICHT", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.color_picker_self_test:
        # Exercise only temporary synthetic jobs, before opening configuration or production services.
        import traceback
        report = Path(args.color_picker_self_test)
        try:
            from test_release.gui_trial import run
            from test_release.layout_trial import run as run_layout
            run()
            run_layout()
        except Exception:
            report.write_text(traceback.format_exc(), encoding="utf-8")
            raise SystemExit(1)
        report.write_text("OK " + APP_VERSION, encoding="utf-8")
        return
    if args.preview:
        run_color_overview_preview(args.preview_port)
        return

    try:
        config = load_config()
    except Exception as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME, str(exc))
        return

    logger = HelperLogger(config)
    root = tk.Tk()
    MainApp(root, config, logger)
    root.mainloop()


if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    main()
