#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Core AI Engine for Sadeem AI Manager:
- Model catalog loading & background refresh
- Official llama.cpp (llama-server) binary auto-installer (CUDA / CPU)
- Hugging Face GGUF & mmproj downloader with live progress, speed, and cancel support
- Local llama-server lifecycle manager (127.0.0.1) with streaming OpenAI-compatible chat
- Local document text extraction (pdftotext + text files) & image base64 encoding
"""

import atexit
import base64
import collections
import hashlib
import json
import logging
import mimetypes
import os
import shutil
import socket
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

logger = logging.getLogger("sadeem-ai-manager")
_SERVER_INSTALL_LOCK = threading.Lock()
_ACTIVE_DOWNLOADS_LOCK = threading.Lock()
_ACTIVE_DOWNLOAD_RESPS = {}
_LOCAL_HTTP_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser("~/.local/share/sadeem-ai")
BIN_DIR = os.path.join(DATA_DIR, "bin")
MODELS_DIR = os.path.join(DATA_DIR, "models")
CONFIG_DIR = os.path.expanduser("~/.config/sadeem-ai-manager")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")
CACHED_CATALOG_FILE = os.path.join(CONFIG_DIR, "models_catalog_cache.json")
BUNDLED_CATALOG_FILE = os.path.join(APP_DIR, "models_catalog.json")

LLAMA_CPP_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"
USER_AGENT = "SadeemAIManager/1.0 (+https://github.com/saifdiv432/sadeem-ai-manager)"


def ensure_dirs():
    for d in (DATA_DIR, BIN_DIR, MODELS_DIR, CONFIG_DIR):
        os.makedirs(d, exist_ok=True)


def load_settings():
    ensure_dirs()
    defaults = {
        "onboarding_done": False,
        "last_model_id": "",
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    defaults.update(data)
        except Exception:
            pass
    return defaults


def save_settings(settings):
    ensure_dirs()
    try:
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)
    except Exception:
        pass


def _catalog_version_key(data):
    if not isinstance(data, dict):
        return (0, "")
    try:
        schema = int(data.get("schema_version") or 0)
    except (TypeError, ValueError):
        schema = 0
    updated = str(data.get("updated_at") or "").strip()
    return (schema, updated)


def _read_valid_catalog(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("models"):
            return data
    except Exception:
        pass
    return None


def load_catalog():
    """Load bundled catalog (or newer cached remote catalog if valid)."""
    bundled = _read_valid_catalog(BUNDLED_CATALOG_FILE)
    cached = _read_valid_catalog(CACHED_CATALOG_FILE)
    if bundled and cached:
        if _catalog_version_key(cached) > _catalog_version_key(bundled):
            return cached
        return bundled
    return cached or bundled or {"tiers": [], "models": []}


def _validate_http_url(url, label="URL"):
    raw = str(url or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Unsafe or invalid {label}: {raw!r}")
    return raw


def _local_urlopen(req_or_url, timeout=10):
    """Open loopback (127.0.0.1) URL bypassing system HTTP_PROXY/ALL_PROXY settings."""
    return _LOCAL_HTTP_OPENER.open(req_or_url, timeout=timeout)


def refresh_catalog_remote(current_catalog):
    """Optionally refresh models_catalog.json from GitHub raw in background."""
    url = current_catalog.get("remote_catalog_url", "")
    if not url:
        return None
    try:
        url = _validate_http_url(url, "remote catalog URL")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=6) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict) and data.get("models") and data.get("tiers"):
                    if _catalog_version_key(data) < _catalog_version_key(current_catalog):
                        return None
                    ensure_dirs()
                    tmp = CACHED_CATALOG_FILE + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                    os.replace(tmp, CACHED_CATALOG_FILE)
                    return data
    except Exception:
        pass
    return None


def get_llama_server_path():
    return os.path.join(BIN_DIR, "llama-server")


def is_llama_server_installed():
    p = get_llama_server_path()
    return os.path.isfile(p) and os.access(p, os.X_OK)


def _safe_models_child(raw_name, field_name="filename"):
    name = str(raw_name or "").strip()
    if not name or "/" in name or "\\" in name or "\x00" in name or name in (".", ".."):
        raise ValueError(f"Unsafe model {field_name}: {raw_name!r}")
    full = os.path.abspath(os.path.join(MODELS_DIR, name))
    if not _is_within_directory(MODELS_DIR, full) or full == os.path.abspath(MODELS_DIR):
        raise ValueError(f"Unsafe model {field_name} path traversal: {raw_name!r}")
    return full


def get_model_gguf_path(model):
    model_id = str(model.get("id") or "").strip()
    raw_fname = model.get("gguf_filename")
    if raw_fname:
        return _safe_models_child(raw_fname, "gguf_filename")
    _safe_models_child(f"{model_id}.gguf", "id")
    return os.path.abspath(os.path.join(MODELS_DIR, f"{model_id}.gguf"))


def get_model_mmproj_path(model):
    if not model.get("vision") or not model.get("mmproj_filename"):
        return ""
    model_id = str(model.get("id") or "").strip()
    mm_fname = str(model.get("mmproj_filename") or "").strip()
    if not model_id or "/" in model_id or "\\" in model_id or model_id in (".", ".."):
        raise ValueError(f"Unsafe model id for mmproj: {model_id!r}")
    return _safe_models_child(f"{model_id}-{mm_fname}", "mmproj_filename")


def _has_gguf_magic(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"GGUF"
    except OSError:
        return False


def is_model_installed(model):
    try:
        gguf_p = get_model_gguf_path(model)
        mm_p = get_model_mmproj_path(model)
    except ValueError:
        return False
    if not (os.path.isfile(gguf_p) and os.path.getsize(gguf_p) > 50 * 1024 * 1024 and _has_gguf_magic(gguf_p)):
        return False
    if mm_p:
        if not (os.path.isfile(mm_p) and os.path.getsize(mm_p) > 5 * 1024 * 1024):
            return False
        if mm_p.lower().endswith(".gguf") and not _has_gguf_magic(mm_p):
            return False
    return True


def delete_model_files(model):
    paths = []
    try:
        gguf_p = get_model_gguf_path(model)
        paths.extend([gguf_p, gguf_p + ".part"])
    except ValueError:
        pass
    try:
        mm_p = get_model_mmproj_path(model)
        if mm_p:
            paths.extend([mm_p, mm_p + ".part"])
    except ValueError:
        pass
    for p in paths:
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass


def compute_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class DownloadCancelled(Exception):
    pass


def abort_download(cancel_event):
    """Set cancel_event and abort any in-flight HTTP socket registered for it."""
    if cancel_event is None:
        return
    cancel_event.set()
    with _ACTIVE_DOWNLOADS_LOCK:
        resps = list(_ACTIVE_DOWNLOAD_RESPS.get(id(cancel_event), ()))
    for resp in resps:
        _abort_http_response(resp)


def _stream_download(url, dest_path, label, progress_cb, cancel_event, expected_sha256=None, allow_resume=False):
    if cancel_event and cancel_event.is_set():
        raise DownloadCancelled("Download cancelled by user")
    url = _validate_http_url(url, f"download URL for {label}")
    ensure_dirs()
    part_path = dest_path + ".part"
    existing_size = 0
    headers = {"User-Agent": USER_AGENT}
    if allow_resume and os.path.isfile(part_path):
        try:
            existing_size = os.path.getsize(part_path)
            if existing_size > 0:
                headers["Range"] = f"bytes={existing_size}-"
        except OSError:
            existing_size = 0
    req = urllib.request.Request(url, headers=headers)
    ev_key = id(cancel_event) if cancel_event is not None else None
    sha_mismatch = False
    try:
        try:
            resp_ctx = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e:
            if e.code == 416 and existing_size > 0:
                existing_size = 0
                headers.pop("Range", None)
                req = urllib.request.Request(url, headers=headers)
                resp_ctx = urllib.request.urlopen(req, timeout=30)
            else:
                raise
        with resp_ctx as resp:
            if ev_key is not None:
                with _ACTIVE_DOWNLOADS_LOCK:
                    _ACTIVE_DOWNLOAD_RESPS.setdefault(ev_key, set()).add(resp)
            try:
                if cancel_event and cancel_event.is_set():
                    _abort_http_response(resp)
                    raise DownloadCancelled("Download cancelled by user")

                status_code = getattr(resp, "status", None)
                if status_code is None and hasattr(resp, "getcode"):
                    try:
                        status_code = resp.getcode()
                    except Exception:
                        status_code = 200
                resuming = bool(allow_resume and existing_size > 0 and status_code == 206)

                raw_cl = resp.headers.get("Content-Length") if resp.headers is not None else None
                has_content_length = raw_cl is not None and str(raw_cl).strip().isdigit()
                resp_len = int(str(raw_cl).strip()) if has_content_length else 0
                total_bytes = (existing_size + resp_len) if (resuming and has_content_length) else resp_len
                downloaded = existing_size if resuming else 0
                session_bytes = 0
                start_t = time.monotonic()
                last_report_t = 0.0

                file_mode = "ab" if resuming else "wb"
                with open(part_path, file_mode) as out_f:
                    while True:
                        if cancel_event and cancel_event.is_set():
                            _abort_http_response(resp)
                            raise DownloadCancelled("Download cancelled by user")

                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        session_bytes += len(chunk)

                        now = time.monotonic()
                        if progress_cb and (now - last_report_t >= 0.15 or (total_bytes and downloaded >= total_bytes)):
                            elapsed = max(now - start_t, 0.001)
                            speed_mb = (session_bytes / (1024 * 1024)) / elapsed
                            frac = (downloaded / total_bytes) if total_bytes > 0 else 0.0
                            progress_cb({
                                "label": label,
                                "fraction": min(1.0, frac),
                                "downloaded_mb": downloaded / (1024 * 1024),
                                "total_mb": total_bytes / (1024 * 1024),
                                "speed_mb": speed_mb,
                            })
                            last_report_t = now
            finally:
                if ev_key is not None:
                    with _ACTIVE_DOWNLOADS_LOCK:
                        bucket = _ACTIVE_DOWNLOAD_RESPS.get(ev_key)
                        if bucket is not None:
                            bucket.discard(resp)
                            if not bucket:
                                _ACTIVE_DOWNLOAD_RESPS.pop(ev_key, None)

        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user")

        if has_content_length and downloaded != total_bytes:
            raise RuntimeError(
                f"Incomplete download for {label}: received {downloaded} of {total_bytes} bytes."
            )

        expected_sha = str(expected_sha256 or "").strip().lower()
        if expected_sha:
            actual_sha = compute_sha256(part_path).lower()
            if actual_sha != expected_sha:
                sha_mismatch = True
                raise RuntimeError(
                    f"SHA-256 verification failed for {label}: expected {expected_sha}, got {actual_sha}."
                )

        os.replace(part_path, dest_path)
    except DownloadCancelled:
        if not allow_resume or (os.path.exists(part_path) and os.path.getsize(part_path) == 0):
            if os.path.exists(part_path):
                try:
                    os.remove(part_path)
                except OSError:
                    pass
        raise
    except Exception as exc:
        keep_part = (
            allow_resume
            and not sha_mismatch
            and os.path.exists(part_path)
            and os.path.getsize(part_path) > 0
        )
        if not keep_part and os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user") from exc
        raise


def _is_within_directory(base_dir, target_path):
    abs_base = os.path.abspath(base_dir)
    abs_target = os.path.abspath(target_path)
    try:
        return os.path.commonpath([abs_base, abs_target]) == abs_base
    except ValueError:
        return False


def _validate_tar_members(tf, dest_dir):
    abs_dest = os.path.abspath(dest_dir)
    for member in tf.getmembers():
        if os.path.isabs(member.name):
            raise RuntimeError(f"Unsafe absolute tar member path: {member.name}")
        target = os.path.abspath(os.path.join(abs_dest, member.name))
        if not _is_within_directory(abs_dest, target):
            raise RuntimeError(f"Unsafe tar member path traversal: {member.name}")
        if member.issym() or member.islnk():
            if os.path.isabs(member.linkname):
                raise RuntimeError(f"Unsafe absolute tar link target: {member.linkname}")
            if member.issym():
                link_target = os.path.abspath(os.path.join(os.path.dirname(target), member.linkname))
            else:
                link_target = os.path.abspath(os.path.join(abs_dest, member.linkname))
            if not _is_within_directory(abs_dest, link_target):
                raise RuntimeError(f"Unsafe tar link traversal: {member.linkname}")


def _validate_zip_members(zf, dest_dir):
    abs_dest = os.path.abspath(dest_dir)
    for info in zf.infolist():
        if os.path.isabs(info.filename):
            raise RuntimeError(f"Unsafe absolute zip member path: {info.filename}")
        target = os.path.abspath(os.path.join(abs_dest, info.filename))
        if not _is_within_directory(abs_dest, target):
            raise RuntimeError(f"Unsafe zip member path traversal: {info.filename}")


def _extract_llama_archive(archive_path, target_dir=None):
    """Extract llama-server and shared libraries (.so*) flat into target_dir (default BIN_DIR)."""
    ensure_dirs()
    dest_root = target_dir or BIN_DIR
    os.makedirs(dest_root, exist_ok=True)
    extracted_server = False
    tmp_dir = tempfile.mkdtemp(prefix="sadeem-llama-")
    try:
        if archive_path.endswith((".tar.gz", ".tgz")):
            with tarfile.open(archive_path, "r:gz") as tf:
                _validate_tar_members(tf, tmp_dir)
                if hasattr(tarfile, "data_filter"):
                    tf.extractall(tmp_dir, filter="data")
                else:
                    tf.extractall(tmp_dir)
        elif archive_path.endswith(".zip"):
            with zipfile.ZipFile(archive_path, "r") as zf:
                _validate_zip_members(zf, tmp_dir)
                for info in zf.infolist():
                    mode = info.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        link_target = zf.read(info).decode("utf-8", errors="ignore").strip()
                        base_target = os.path.basename(link_target)
                        dst_link = os.path.normpath(os.path.join(tmp_dir, info.filename))
                        if base_target and base_target not in (".", "..") and _is_within_directory(tmp_dir, dst_link):
                            os.makedirs(os.path.dirname(dst_link), exist_ok=True)
                            if os.path.lexists(dst_link):
                                os.remove(dst_link)
                            os.symlink(base_target, dst_link)
                    else:
                        zf.extract(info, tmp_dir)
        else:
            raise RuntimeError(f"Unsupported llama.cpp archive format: {os.path.basename(archive_path)}")

        abs_bin = os.path.abspath(dest_root)
        for root, _, files in os.walk(tmp_dir):
            for fname in files:
                src = os.path.join(root, fname)
                if not _is_within_directory(tmp_dir, os.path.realpath(src)):
                    continue
                if fname == "llama-server":
                    dst = os.path.join(dest_root, "llama-server")
                    if not _is_within_directory(abs_bin, dst):
                        continue
                    tmp_dst = dst + ".tmp"
                    shutil.copy2(src, tmp_dst)
                    os.chmod(tmp_dst, 0o755)
                    os.replace(tmp_dst, dst)
                    extracted_server = True
                elif ".so" in fname:
                    dst = os.path.join(dest_root, fname)
                    if not _is_within_directory(abs_bin, dst):
                        continue
                    if os.path.islink(src):
                        link_target = os.path.basename(os.readlink(src))
                        if not link_target or link_target in (".", ".."):
                            continue
                        if os.path.lexists(dst):
                            os.remove(dst)
                        os.symlink(link_target, dst)
                    else:
                        tmp_dst = dst + ".tmp"
                        shutil.copy2(src, tmp_dst)
                        os.chmod(tmp_dst, 0o755)
                        os.replace(tmp_dst, dst)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return extracted_server


def ensure_llama_server(hw, progress_cb=None, cancel_event=None):
    """Download and install official llama.cpp llama-server binary if not already present."""
    with _SERVER_INSTALL_LOCK:
        if is_llama_server_installed():
            return get_llama_server_path()

        ensure_dirs()
        req = urllib.request.Request(LLAMA_CPP_RELEASES_API, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            releases = json.loads(resp.read().decode("utf-8"))

        use_cuda = bool(hw.get("has_cuda"))
        use_vulkan = bool(hw.get("has_vulkan")) or hw.get("gpu_vendor") in ("amd", "intel")
        main_asset = None
        cudart_asset = None

        def _prefer_tar(names):
            return sorted(names, key=lambda n: (0 if n.endswith(".tar.gz") else 1, n))

        if use_cuda:
            for rel in releases:
                assets = rel.get("assets", [])
                if not assets:
                    continue
                by_name = {a["name"]: a for a in assets}
                # Prefer CUDA 12.x x64 Ubuntu build (most compatible with current NVIDIA drivers)
                cuda_bins = _prefer_tar([
                    name for name in by_name
                    if name.startswith("llama-") and "ubuntu-cuda-" in name and "x64" in name and name.endswith((".tar.gz", ".zip"))
                ])
                cuda12 = [n for n in cuda_bins if "cuda-12" in n]
                chosen = cuda12[0] if cuda12 else (cuda_bins[0] if cuda_bins else None)
                if chosen:
                    main_asset = by_name[chosen]
                    cudart_name = "cudart-" + chosen
                    if cudart_name in by_name:
                        cudart_asset = by_name[cudart_name]
                    break

        if not main_asset and use_vulkan:
            for rel in releases:
                assets = rel.get("assets", [])
                if not assets:
                    continue
                by_name = {a["name"]: a for a in assets}
                vk_bins = _prefer_tar([
                    name for name in by_name
                    if name.startswith("llama-") and "ubuntu-vulkan-x64" in name and name.endswith((".tar.gz", ".zip"))
                ])
                if vk_bins:
                    main_asset = by_name[vk_bins[0]]
                    break

        if not main_asset:
            for rel in releases:
                assets = rel.get("assets", [])
                if not assets:
                    continue
                by_name = {a["name"]: a for a in assets}
                cpu_bins = _prefer_tar([
                    name for name in by_name
                    if name.startswith("llama-") and "ubuntu-x64" in name and name.endswith((".tar.gz", ".zip"))
                ])
                if cpu_bins:
                    main_asset = by_name[cpu_bins[0]]
                    break

        if not main_asset:
            raise RuntimeError("Could not find a compatible Linux x64 llama.cpp release asset on GitHub.")

        dl_tmp_dir = tempfile.mkdtemp(prefix="sadeem-llama-dl-", dir=DATA_DIR)
        stage_bin_dir = tempfile.mkdtemp(prefix="sadeem-llama-stage-", dir=BIN_DIR)
        try:
            tmp_archive = os.path.join(dl_tmp_dir, os.path.basename(main_asset["name"]))
            main_digest = str(main_asset.get("digest") or "")
            main_sha = main_digest.split(":", 1)[1].strip() if main_digest.startswith("sha256:") else None
            backend_tag = "CUDA" if "cuda" in main_asset["name"] else ("Vulkan" if "vulkan" in main_asset["name"] else "Linux x64")
            _stream_download(
                main_asset["browser_download_url"],
                tmp_archive,
                f"llama-server ({backend_tag})",
                progress_cb,
                cancel_event,
                expected_sha256=main_sha,
            )
            ok = _extract_llama_archive(tmp_archive, target_dir=stage_bin_dir)

            if cudart_asset:
                tmp_rt = os.path.join(dl_tmp_dir, os.path.basename(cudart_asset["name"]))
                rt_digest = str(cudart_asset.get("digest") or "")
                rt_sha = rt_digest.split(":", 1)[1].strip() if rt_digest.startswith("sha256:") else None
                try:
                    _stream_download(
                        cudart_asset["browser_download_url"],
                        tmp_rt,
                        "CUDA Runtime (cudart)",
                        progress_cb,
                        cancel_event,
                        expected_sha256=rt_sha,
                    )
                    _extract_llama_archive(tmp_rt, target_dir=stage_bin_dir)
                except DownloadCancelled:
                    raise
                except Exception as exc:
                    logger.warning("Failed to download or extract CUDA runtime (%s): %s", cudart_asset["name"], exc)

            if not ok or not os.path.isfile(os.path.join(stage_bin_dir, "llama-server")):
                raise RuntimeError("llama-server binary was not found inside the downloaded archive.")

            # Atomically promote staged binaries only after complete installation
            for entry in os.listdir(stage_bin_dir):
                src_p = os.path.join(stage_bin_dir, entry)
                dst_p = os.path.join(BIN_DIR, entry)
                if os.path.lexists(dst_p) and (os.path.islink(dst_p) or os.path.islink(src_p)):
                    os.remove(dst_p)
                os.replace(src_p, dst_p)
        finally:
            shutil.rmtree(stage_bin_dir, ignore_errors=True)
            shutil.rmtree(dl_tmp_dir, ignore_errors=True)

        if not is_llama_server_installed():
            raise RuntimeError("llama-server binary was not found inside the downloaded archive.")
        return get_llama_server_path()


def _fetch_hf_sha256(hf_repo, filename):
    """Best-effort lookup of authoritative Git-LFS SHA-256 digest from Hugging Face API."""
    repo_clean = str(hf_repo or "").strip().strip("/")
    fname = str(filename or "").strip()
    if not repo_clean or not fname or "://" in repo_clean or ".." in repo_clean or repo_clean.count("/") != 1:
        return ""
    try:
        api_url = _validate_http_url(f"https://huggingface.co/api/models/{repo_clean}/tree/main", "Hugging Face API URL")
        req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        for item in items:
            if item.get("path") == fname:
                oid = str((item.get("lfs") or {}).get("oid") or "").strip().lower()
                if len(oid) == 64 and all(c in "0123456789abcdef" for c in oid):
                    return oid
    except Exception:
        pass
    return ""


def _resolve_hf_url(hf_repo, preferred_filename, prefer_mmproj=False):
    """Fallback lookup via Hugging Face public API if a direct URL returns 404."""
    repo_clean = str(hf_repo or "").strip().strip("/")
    if not repo_clean or "://" in repo_clean or ".." in repo_clean or repo_clean.count("/") != 1:
        raise ValueError(f"Unsafe Hugging Face repo identifier: {hf_repo!r}")
    api_url = _validate_http_url(f"https://huggingface.co/api/models/{repo_clean}/tree/main", "Hugging Face API URL")
    req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        items = json.loads(resp.read().decode("utf-8"))
    paths = [i.get("path", "") for i in items if i.get("path", "").endswith(".gguf")]
    if preferred_filename in paths:
        q = urllib.parse.quote(preferred_filename, safe="/")
        return f"https://huggingface.co/{repo_clean}/resolve/main/{q}"
    if prefer_mmproj:
        for kw in ("mmproj-f16", "mmproj-bf16", "mmproj"):
            for p in paths:
                if kw in p.lower():
                    q = urllib.parse.quote(p, safe="/")
                    return f"https://huggingface.co/{repo_clean}/resolve/main/{q}"
    else:
        for kw in ("q4_k_m", "q4_k_s", "q4_0"):
            for p in paths:
                if kw in p.lower() and "mmproj" not in p.lower():
                    q = urllib.parse.quote(p, safe="/")
                    return f"https://huggingface.co/{repo_clean}/resolve/main/{q}"
    return ""


def download_model_and_engine(model, hw, progress_cb=None, cancel_event=None):
    """Ensure llama-server is present, then download GGUF (and mmproj for Vision models)."""
    ensure_dirs()
    ensure_llama_server(hw, progress_cb=progress_cb, cancel_event=cancel_event)

    # 1. Download main GGUF model
    gguf_dst = get_model_gguf_path(model)
    gguf_sha = str(model.get("sha256") or "").strip()
    if not gguf_sha and model.get("hf_repo") and model.get("gguf_filename"):
        gguf_sha = _fetch_hf_sha256(model["hf_repo"], model["gguf_filename"])
    if not (os.path.isfile(gguf_dst) and os.path.getsize(gguf_dst) > 50 * 1024 * 1024 and _has_gguf_magic(gguf_dst)):
        url = model.get("gguf_url", "")
        try:
            _stream_download(url, gguf_dst, model["name"], progress_cb, cancel_event, expected_sha256=gguf_sha, allow_resume=True)
        except urllib.error.HTTPError as e:
            if e.code == 404 and model.get("hf_repo"):
                resolved = _resolve_hf_url(model["hf_repo"], model.get("gguf_filename", ""), prefer_mmproj=False)
                if not resolved:
                    raise
                res_name = urllib.parse.unquote(resolved.rsplit("/", 1)[-1])
                res_sha = gguf_sha or _fetch_hf_sha256(model["hf_repo"], res_name)
                _stream_download(resolved, gguf_dst, model["name"], progress_cb, cancel_event, expected_sha256=res_sha, allow_resume=True)
            else:
                raise

    # 2. Download Vision mmproj file if supported
    mm_dst = get_model_mmproj_path(model)
    mm_sha = str(model.get("mmproj_sha256") or "").strip()
    if mm_dst and not mm_sha and model.get("hf_repo") and model.get("mmproj_filename"):
        mm_sha = _fetch_hf_sha256(model["hf_repo"], model["mmproj_filename"])
    mm_valid = (
        bool(mm_dst)
        and os.path.isfile(mm_dst)
        and os.path.getsize(mm_dst) > 5 * 1024 * 1024
        and (not mm_dst.lower().endswith(".gguf") or _has_gguf_magic(mm_dst))
    )
    if mm_dst and not mm_valid:
        mm_url = model.get("mmproj_url", "")
        try:
            _stream_download(mm_url, mm_dst, f"{model['name']} (Vision)", progress_cb, cancel_event, expected_sha256=mm_sha, allow_resume=True)
        except urllib.error.HTTPError as e:
            if e.code == 404 and model.get("hf_repo"):
                resolved = _resolve_hf_url(model["hf_repo"], model.get("mmproj_filename", ""), prefer_mmproj=True)
                if not resolved:
                    raise
                res_name = urllib.parse.unquote(resolved.rsplit("/", 1)[-1])
                res_sha = mm_sha or _fetch_hf_sha256(model["hf_repo"], res_name)
                _stream_download(resolved, mm_dst, f"{model['name']} (Vision)", progress_cb, cancel_event, expected_sha256=res_sha, allow_resume=True)
            else:
                raise

    return gguf_dst


ENGINE_STRINGS = {
    "ar": {
        "doc_truncated": "\n\n[... تم اقتطاع بقية الملف ليتناسب مع نافذة السياق ...]",
        "pdf_missing": "أداة pdftotext غير مثبّتة. ثبّت حزمة poppler-utils لقراءة ملفات PDF.",
        "doc_empty": "الملف فارغ أو لا يحتوي على نص قابل للاستخراج (قد يكون ملف PDF ممسوحاً ضوئياً).",
    },
    "en": {
        "doc_truncated": "\n\n[... remainder of file truncated to fit context window ...]",
        "pdf_missing": "pdftotext is not installed. Install poppler-utils to read PDF files.",
        "doc_empty": "File is empty or contains no extractable text (the PDF may be scanned images).",
    },
}


def _detect_lang():
    saw_env = False
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var, "")
        if val:
            saw_env = True
            code = val.split(":")[0].split(".")[0].split("_")[0].split("@")[0].lower()
            if code in ("ar", "en"):
                return code
    return "en" if saw_env else "ar"


def _t(key):
    lang = _detect_lang()
    return ENGINE_STRINGS.get(lang, ENGINE_STRINGS["ar"]).get(key) or ENGINE_STRINGS["en"].get(key, key)


def get_effective_context_size(model, hw):
    """Compute effective llama-server context tokens capped reasonably by system RAM."""
    ram_total = float((hw or {}).get("ram_total_gb", 8.0))
    max_ctx = 4096 if ram_total < 12.0 else (8192 if ram_total < 24.0 else 16384)
    return min(int((model or {}).get("context_window", 8192)), max_ctx)


def trim_messages_for_context(messages, max_ctx_tokens):
    """Trim oldest non-system chat turns so prompts stay within the active context budget."""
    if not messages:
        return []
    reply_reserve = min(2048, max(512, int(max_ctx_tokens) // 4))
    prompt_budget_tokens = max(512, int(max_ctx_tokens) - reply_reserve)
    # Conservative 2 chars/token average (covers Arabic, code, and English safely)
    char_budget = int(prompt_budget_tokens * 2)

    def _msg_cost(msg):
        content = msg.get("content", "")
        if isinstance(content, list):
            cost = 0
            for part in content:
                if isinstance(part, dict):
                    if part.get("type") == "text":
                        cost += len(str(part.get("text") or ""))
                    elif part.get("type") == "image_url":
                        cost += 600
            return cost
        return len(str(content or ""))

    has_sys = messages[0].get("role") == "system"
    head = [messages[0]] if has_sys else []
    tail = list(messages[1:] if has_sys else messages)
    if not tail:
        return head

    sys_cost = _msg_cost(head[0]) if head else 0
    remaining = max(0, char_budget - sys_cost)
    kept_rev = []
    # Always keep the latest message, then walk backward until char budget is reached
    for idx, msg in enumerate(reversed(tail)):
        cost = _msg_cost(msg)
        if idx == 0 or cost <= remaining:
            kept_rev.append(msg)
            remaining = max(0, remaining - cost)
        else:
            break
    kept_rev.reverse()
    return head + kept_rev


def extract_document_text(filepath, max_chars=16000):
    """Extract readable text from .pdf (via pdftotext) or text/code files."""
    ext = os.path.splitext(filepath)[1].lower()
    text = ""
    if ext == ".pdf":
        try:
            res = subprocess.run(
                ["pdftotext", filepath, "-"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
                timeout=20
            )
        except FileNotFoundError as exc:
            raise RuntimeError(_t("pdf_missing")) from exc
        if res.returncode == 0:
            text = res.stdout
        else:
            raise RuntimeError(res.stderr.strip() or "pdftotext failed to read PDF")
    else:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(max_chars + 1024)

    text = text.strip()
    if not text:
        raise RuntimeError(_t("doc_empty"))
    if len(text) > max_chars:
        text = text[:max_chars] + _t("doc_truncated")
    return text


def encode_image_data_uri(filepath, max_dim=1568, max_bytes=16 * 1024 * 1024):
    """Encode an image file to a bounded base64 data URI for OpenAI-compatible Vision API."""
    mime, _ = mimetypes.guess_type(filepath)
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    try:
        from PIL import Image, ImageOps
        import io
        with Image.open(filepath) as im:
            im = ImageOps.exif_transpose(im)
            if max(im.width, im.height) > max_dim or os.path.getsize(filepath) > 2 * 1024 * 1024:
                im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.convert("RGB").save(buf, format="JPEG", quality=85, optimize=True)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return f"data:image/jpeg;base64,{b64}"
    except Exception:
        pass
    if os.path.getsize(filepath) > max_bytes:
        raise ValueError(f"Image file exceeds {max_bytes // (1024 * 1024)} MB limit")
    with open(filepath, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _pick_free_port(preferred=18080):
    for port in (preferred, preferred + 1, preferred + 2, 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
        except OSError:
            continue
    return preferred


class ServerSupersededError(RuntimeError):
    """Raised when a server startup is superseded by stop() or another start()."""


def _abort_http_response(resp):
    """Close an open HTTP response and shut down its underlying socket immediately."""
    try:
        fp = getattr(resp, "fp", None)
        raw = getattr(fp, "raw", None) if fp is not None else None
        sock = getattr(raw, "_sock", None) if raw is not None else None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
    except Exception:
        pass
    try:
        resp.close()
    except Exception:
        pass


class LlamaServerManager:
    """Manages local 127.0.0.1 llama-server lifecycle and streaming chat completions."""

    def __init__(self):
        self._lock = threading.Lock()
        self._generation = 0
        self.proc = None
        self.port = None
        self.active_model_id = None
        self._stderr_lines = collections.deque(maxlen=100)
        self._stderr_thread = None
        self._active_stream_resps = set()
        atexit.register(self.stop)

    def _drain_stderr(self, pipe):
        if pipe is None:
            return
        try:
            for line in iter(pipe.readline, ""):
                self._stderr_lines.append(line.rstrip("\r\n"))
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    def is_running(self):
        with self._lock:
            return self.proc is not None and self.proc.poll() is None

    def cancel_active_streams(self):
        with self._lock:
            resps = list(self._active_stream_resps)
        for resp in resps:
            _abort_http_response(resp)

    def _stop_locked(self):
        self._generation += 1
        for resp in list(self._active_stream_resps):
            _abort_http_response(resp)
        proc = self.proc
        stderr_thread = self._stderr_thread
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=4)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            try:
                if proc.stderr and not proc.stderr.closed:
                    proc.stderr.close()
            except Exception:
                pass
            if stderr_thread is not None and stderr_thread.is_alive():
                try:
                    stderr_thread.join(timeout=0.5)
                except Exception:
                    pass
            self.proc = None
        self._stderr_thread = None
        self.active_model_id = None
        self.port = None

    def stop(self):
        with self._lock:
            self._stop_locked()

    def start(self, model, hw):
        with self._lock:
            if self.proc is not None and self.proc.poll() is None and self.active_model_id == model["id"]:
                return self.port

            self._stop_locked()

            server_bin = get_llama_server_path()
            if not is_llama_server_installed():
                raise RuntimeError("llama-server is not installed yet.")

            gguf_path = get_model_gguf_path(model)
            if not os.path.isfile(gguf_path):
                raise RuntimeError(f"Model file not found: {gguf_path}")

            port = _pick_free_port(18080)
            threads = max(2, min((hw.get("cpu_cores") or 4) - 1, 12))
            ctx_size = get_effective_context_size(model, hw)

            cmd = [
                server_bin,
                "--host", "127.0.0.1",
                "--port", str(port),
                "-m", gguf_path,
                "-c", str(ctx_size),
                "-t", str(threads),
            ]

            mm_path = get_model_mmproj_path(model)
            if mm_path and os.path.isfile(mm_path):
                cmd.extend(["--mmproj", mm_path])

            if hw.get("has_cuda") or hw.get("has_vulkan") or hw.get("gpu_vendor") in ("amd", "intel"):
                cmd.extend(["-ngl", "99"])

            env = os.environ.copy()
            ld_prev = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = f"{BIN_DIR}:{ld_prev}" if ld_prev else BIN_DIR

            self._stderr_lines.clear()
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                env=env
            )
            stderr_thread = threading.Thread(
                target=self._drain_stderr,
                args=(proc.stderr,),
                daemon=True,
            )
            stderr_thread.start()
            self.proc = proc
            self._stderr_thread = stderr_thread
            self.port = port
            self.active_model_id = model["id"]
            gen = self._generation

        # Poll /health until llama-server is ready (up to 60s for large models)
        deadline = time.monotonic() + 60.0
        health_url = f"http://127.0.0.1:{port}/health"
        while time.monotonic() < deadline:
            with self._lock:
                if self._generation != gen or self.proc is not proc:
                    raise ServerSupersededError("llama-server startup was superseded or stopped.")
                if proc.poll() is not None:
                    if stderr_thread is not None:
                        stderr_thread.join(timeout=0.5)
                    err_tail = "\n".join(self._stderr_lines)[-500:]
                    self._stop_locked()
                    raise RuntimeError(f"llama-server exited early:\n{err_tail}")
            try:
                with _local_urlopen(health_url, timeout=1.5) as resp:
                    if resp.status == 200:
                        with self._lock:
                            if self._generation != gen or self.proc is not proc:
                                raise ServerSupersededError("llama-server startup was superseded or stopped.")
                            return port
            except ServerSupersededError:
                raise
            except Exception:
                pass
            time.sleep(0.4)

        with self._lock:
            if self._generation == gen and self.proc is proc:
                self._stop_locked()
        raise RuntimeError("Timed out waiting for local llama-server to load model.")

    def stream_chat(self, messages, on_token, cancel_event=None):
        """Stream OpenAI-compatible chat completion tokens from local 127.0.0.1 llama-server."""
        with self._lock:
            if self.proc is None or self.proc.poll() is not None or not self.port:
                raise RuntimeError("Local AI server is not running.")
            port = self.port
            active_model_id = self.active_model_id or "local-model"

        url = f"http://127.0.0.1:{port}/v1/chat/completions"
        payload = json.dumps({
            "model": active_model_id,
            "messages": messages,
            "stream": True,
            "temperature": 0.65,
            "max_tokens": 2048,
        }).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST"
        )

        full_text = []
        if cancel_event and cancel_event.is_set():
            return ""
        try:
            with _local_urlopen(req, timeout=180) as resp:
                with self._lock:
                    self._active_stream_resps.add(resp)
                try:
                    if cancel_event and cancel_event.is_set():
                        _abort_http_response(resp)
                        return ""
                    for raw_line in resp:
                        if cancel_event and cancel_event.is_set():
                            _abort_http_response(resp)
                            break
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                            choices = chunk.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            piece = delta.get("content") or ""
                            if not piece and delta.get("reasoning_content"):
                                piece = delta.get("reasoning_content")
                            if piece:
                                full_text.append(piece)
                                if on_token:
                                    on_token(piece)
                        except Exception:
                            continue
                finally:
                    with self._lock:
                        self._active_stream_resps.discard(resp)
        except urllib.error.HTTPError as exc:
            if cancel_event and cancel_event.is_set():
                return "".join(full_text)
            detail = ""
            try:
                raw_body = exc.read().decode("utf-8", errors="replace").strip()
                if raw_body:
                    parsed_err = json.loads(raw_body)
                    err_obj = parsed_err.get("error") if isinstance(parsed_err, dict) else None
                    if isinstance(err_obj, dict):
                        detail = str(err_obj.get("message") or raw_body)
                    else:
                        detail = raw_body
            except Exception:
                pass
            raise RuntimeError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
        except Exception:
            if cancel_event and cancel_event.is_set():
                return "".join(full_text)
            raise
        return "".join(full_text)
