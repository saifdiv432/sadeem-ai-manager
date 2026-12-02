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
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

logger = logging.getLogger("sadeem-ai-manager")
_SERVER_INSTALL_LOCK = threading.Lock()

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser("~/.local/share/sadeem-ai")
BIN_DIR = os.path.join(DATA_DIR, "bin")
MODELS_DIR = os.path.join(DATA_DIR, "models")
CONFIG_DIR = os.path.expanduser("~/.config/sadeem-ai-manager")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")
CACHED_CATALOG_FILE = os.path.join(CONFIG_DIR, "models_catalog_cache.json")
BUNDLED_CATALOG_FILE = os.path.join(APP_DIR, "models_catalog.json")

LLAMA_CPP_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"
USER_AGENT = "SadeemAIManager/1.0 (+https://github.com/saifdiv432/sadeem)"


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


def refresh_catalog_remote(current_catalog):
    """Optionally refresh models_catalog.json from GitHub raw in background."""
    url = current_catalog.get("remote_catalog_url", "")
    if not url:
        return None
    try:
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


def get_model_gguf_path(model):
    fname = model.get("gguf_filename") or f"{model['id']}.gguf"
    return os.path.join(MODELS_DIR, fname)


def get_model_mmproj_path(model):
    if not model.get("vision") or not model.get("mmproj_filename"):
        return ""
    return os.path.join(MODELS_DIR, f"{model['id']}-{model['mmproj_filename']}")


def _has_gguf_magic(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"GGUF"
    except OSError:
        return False


def is_model_installed(model):
    gguf_p = get_model_gguf_path(model)
    if not (os.path.isfile(gguf_p) and os.path.getsize(gguf_p) > 50 * 1024 * 1024 and _has_gguf_magic(gguf_p)):
        return False
    mm_p = get_model_mmproj_path(model)
    if mm_p:
        if not (os.path.isfile(mm_p) and os.path.getsize(mm_p) > 5 * 1024 * 1024):
            return False
        if mm_p.lower().endswith(".gguf") and not _has_gguf_magic(mm_p):
            return False
    return True


def delete_model_files(model):
    for p in (
        get_model_gguf_path(model),
        get_model_gguf_path(model) + ".part",
        get_model_mmproj_path(model),
        (get_model_mmproj_path(model) + ".part") if get_model_mmproj_path(model) else "",
    ):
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


def _stream_download(url, dest_path, label, progress_cb, cancel_event, expected_sha256=None):
    ensure_dirs()
    part_path = dest_path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw_cl = resp.headers.get("Content-Length") if resp.headers is not None else None
        has_content_length = raw_cl is not None and str(raw_cl).strip().isdigit()
        total_bytes = int(str(raw_cl).strip()) if has_content_length else 0
        downloaded = 0
        start_t = time.monotonic()
        last_report_t = 0.0

        with open(part_path, "wb") as out_f:
            while True:
                if cancel_event and cancel_event.is_set():
                    out_f.close()
                    if os.path.exists(part_path):
                        os.remove(part_path)
                    raise DownloadCancelled("Download cancelled by user")

                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out_f.write(chunk)
                downloaded += len(chunk)

                now = time.monotonic()
                if progress_cb and (now - last_report_t >= 0.15 or (total_bytes and downloaded >= total_bytes)):
                    elapsed = max(now - start_t, 0.001)
                    speed_mb = (downloaded / (1024 * 1024)) / elapsed
                    frac = (downloaded / total_bytes) if total_bytes > 0 else 0.0
                    progress_cb({
                        "label": label,
                        "fraction": min(1.0, frac),
                        "downloaded_mb": downloaded / (1024 * 1024),
                        "total_mb": total_bytes / (1024 * 1024),
                        "speed_mb": speed_mb,
                    })
                    last_report_t = now

    if has_content_length and downloaded != total_bytes:
        if os.path.exists(part_path):
            os.remove(part_path)
        raise RuntimeError(
            f"Incomplete download for {label}: received {downloaded} of {total_bytes} bytes."
        )

    expected_sha = str(expected_sha256 or "").strip().lower()
    if expected_sha:
        actual_sha = compute_sha256(part_path).lower()
        if actual_sha != expected_sha:
            if os.path.exists(part_path):
                os.remove(part_path)
            raise RuntimeError(
                f"SHA-256 verification failed for {label}: expected {expected_sha}, got {actual_sha}."
            )

    os.replace(part_path, dest_path)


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


def _extract_llama_archive(archive_path):
    """Extract llama-server and shared libraries (.so*) flat into BIN_DIR."""
    ensure_dirs()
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
                zf.extractall(tmp_dir)

        abs_bin = os.path.abspath(BIN_DIR)
        for root, _, files in os.walk(tmp_dir):
            for fname in files:
                src = os.path.join(root, fname)
                if not _is_within_directory(tmp_dir, os.path.realpath(src)):
                    continue
                if fname == "llama-server":
                    dst = os.path.join(BIN_DIR, "llama-server")
                    if not _is_within_directory(abs_bin, dst):
                        continue
                    shutil.copy2(src, dst)
                    os.chmod(dst, 0o755)
                    extracted_server = True
                elif ".so" in fname:
                    dst = os.path.join(BIN_DIR, fname)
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
                        shutil.copy2(src, dst)
                        os.chmod(dst, 0o755)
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
        main_asset = None
        cudart_asset = None

        for rel in releases:
            assets = rel.get("assets", [])
            if not assets:
                continue
            by_name = {a["name"]: a for a in assets}

            if use_cuda:
                # Prefer CUDA 12.x x64 Ubuntu build (most compatible with current NVIDIA drivers)
                cuda_bins = sorted([
                    name for name in by_name
                    if name.startswith("llama-") and "ubuntu-cuda-" in name and "x64" in name and name.endswith((".tar.gz", ".zip"))
                ])
                cuda12 = [n for n in cuda_bins if "cuda-12" in n]
                chosen = cuda12[0] if cuda12 else (cuda_bins[0] if cuda_bins else None)
                if chosen:
                    main_asset = by_name[chosen]
                    # Match corresponding cudart runtime archive if published
                    cudart_name = "cudart-" + chosen
                    if cudart_name in by_name:
                        cudart_asset = by_name[cudart_name]
                    break

            # Standard Linux x64 CPU archive
            cpu_bins = [
                name for name in by_name
                if name.startswith("llama-") and "ubuntu-x64" in name and name.endswith((".tar.gz", ".zip"))
            ]
            if cpu_bins:
                main_asset = by_name[cpu_bins[0]]
                break

        if not main_asset:
            raise RuntimeError("Could not find a compatible Linux x64 llama.cpp release asset on GitHub.")

        dl_tmp_dir = tempfile.mkdtemp(prefix="sadeem-llama-dl-", dir=DATA_DIR)
        try:
            tmp_archive = os.path.join(dl_tmp_dir, os.path.basename(main_asset["name"]))
            _stream_download(
                main_asset["browser_download_url"],
                tmp_archive,
                f"llama-server ({'CUDA' if use_cuda and 'cuda' in main_asset['name'] else 'Linux x64'})",
                progress_cb,
                cancel_event
            )
            ok = _extract_llama_archive(tmp_archive)

            if cudart_asset:
                tmp_rt = os.path.join(dl_tmp_dir, os.path.basename(cudart_asset["name"]))
                try:
                    _stream_download(
                        cudart_asset["browser_download_url"],
                        tmp_rt,
                        "CUDA Runtime (cudart)",
                        progress_cb,
                        cancel_event
                    )
                    _extract_llama_archive(tmp_rt)
                except DownloadCancelled:
                    raise
                except Exception as exc:
                    logger.warning("Failed to download or extract CUDA runtime (%s): %s", cudart_asset["name"], exc)
        finally:
            shutil.rmtree(dl_tmp_dir, ignore_errors=True)

        if not ok or not is_llama_server_installed():
            raise RuntimeError("llama-server binary was not found inside the downloaded archive.")
        return get_llama_server_path()


def _resolve_hf_url(hf_repo, preferred_filename, prefer_mmproj=False):
    """Fallback lookup via Hugging Face public API if a direct URL returns 404."""
    api_url = f"https://huggingface.co/api/models/{hf_repo}/tree/main"
    req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        items = json.loads(resp.read().decode("utf-8"))
    paths = [i.get("path", "") for i in items if i.get("path", "").endswith(".gguf")]
    if preferred_filename in paths:
        return f"https://huggingface.co/{hf_repo}/resolve/main/{preferred_filename}"
    if prefer_mmproj:
        for kw in ("mmproj-f16", "mmproj-bf16", "mmproj"):
            for p in paths:
                if kw in p.lower():
                    return f"https://huggingface.co/{hf_repo}/resolve/main/{p}"
    else:
        for kw in ("q4_k_m", "q4_k_s", "q4_0"):
            for p in paths:
                if kw in p.lower() and "mmproj" not in p.lower():
                    return f"https://huggingface.co/{hf_repo}/resolve/main/{p}"
    return ""


def download_model_and_engine(model, hw, progress_cb=None, cancel_event=None):
    """Ensure llama-server is present, then download GGUF (and mmproj for Vision models)."""
    ensure_dirs()
    ensure_llama_server(hw, progress_cb=progress_cb, cancel_event=cancel_event)

    # 1. Download main GGUF model
    gguf_dst = get_model_gguf_path(model)
    gguf_sha = model.get("sha256", "")
    if not (os.path.isfile(gguf_dst) and os.path.getsize(gguf_dst) > 50 * 1024 * 1024 and _has_gguf_magic(gguf_dst)):
        url = model.get("gguf_url", "")
        try:
            _stream_download(url, gguf_dst, model["name"], progress_cb, cancel_event, expected_sha256=gguf_sha)
        except urllib.error.HTTPError as e:
            if e.code == 404 and model.get("hf_repo"):
                resolved = _resolve_hf_url(model["hf_repo"], model.get("gguf_filename", ""), prefer_mmproj=False)
                if not resolved:
                    raise
                _stream_download(resolved, gguf_dst, model["name"], progress_cb, cancel_event, expected_sha256=gguf_sha)
            else:
                raise

    # 2. Download Vision mmproj file if supported
    mm_dst = get_model_mmproj_path(model)
    mm_sha = model.get("mmproj_sha256", "")
    mm_valid = (
        bool(mm_dst)
        and os.path.isfile(mm_dst)
        and os.path.getsize(mm_dst) > 5 * 1024 * 1024
        and (not mm_dst.lower().endswith(".gguf") or _has_gguf_magic(mm_dst))
    )
    if mm_dst and not mm_valid:
        mm_url = model.get("mmproj_url", "")
        try:
            _stream_download(mm_url, mm_dst, f"{model['name']} (Vision)", progress_cb, cancel_event, expected_sha256=mm_sha)
        except urllib.error.HTTPError as e:
            if e.code == 404 and model.get("hf_repo"):
                resolved = _resolve_hf_url(model["hf_repo"], model.get("mmproj_filename", ""), prefer_mmproj=True)
                if not resolved:
                    raise
                _stream_download(resolved, mm_dst, f"{model['name']} (Vision)", progress_cb, cancel_event, expected_sha256=mm_sha)
            else:
                raise

    return gguf_dst


ENGINE_STRINGS = {
    "ar": {
        "doc_truncated": "\n\n[... تم اقتطاع بقية الملف ليتناسب مع نافذة السياق ...]",
    },
    "en": {
        "doc_truncated": "\n\n[... remainder of file truncated to fit context window ...]",
    },
}


def _detect_lang():
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var, "")
        if val:
            code = val.split(":")[0].split(".")[0].split("_")[0].split("@")[0].lower()
            if code in ("ar", "en"):
                return code
    return "ar"


def _t(key):
    lang = _detect_lang()
    return ENGINE_STRINGS.get(lang, ENGINE_STRINGS["ar"]).get(key) or ENGINE_STRINGS["en"].get(key, key)


def extract_document_text(filepath, max_chars=16000):
    """Extract readable text from .pdf (via pdftotext) or text/code files."""
    ext = os.path.splitext(filepath)[1].lower()
    text = ""
    if ext == ".pdf":
        res = subprocess.run(
            ["pdftotext", filepath, "-"],
            capture_output=True,
            text=True,
            check=False,
            timeout=20
        )
        if res.returncode == 0:
            text = res.stdout
        else:
            raise RuntimeError(res.stderr.strip() or "pdftotext failed to read PDF")
    else:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(max_chars + 1024)

    text = text.strip()
    if len(text) > max_chars:
        text = text[:max_chars] + _t("doc_truncated")
    return text


def encode_image_data_uri(filepath):
    """Encode an image file to a base64 data URI for OpenAI-compatible Vision API."""
    mime, _ = mimetypes.guess_type(filepath)
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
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
            # Cap initial context window reasonably on lower-RAM systems to avoid OOM
            ram_total = float(hw.get("ram_total_gb", 8.0))
            max_ctx = 4096 if ram_total < 12.0 else (8192 if ram_total < 24.0 else 16384)
            ctx_size = min(int(model.get("context_window", 8192)), max_ctx)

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

            if hw.get("has_cuda"):
                cmd.extend(["-ngl", "99"])

            env = os.environ.copy()
            ld_prev = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = f"{BIN_DIR}:{ld_prev}" if ld_prev else BIN_DIR

            self._stderr_lines.clear()
            proc = subprocess.Popen(
                cmd,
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
                with urllib.request.urlopen(health_url, timeout=1.5) as resp:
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
            with urllib.request.urlopen(req, timeout=180) as resp:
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
        except Exception:
            if cancel_event and cancel_event.is_set():
                return "".join(full_text)
            raise
        return "".join(full_text)
