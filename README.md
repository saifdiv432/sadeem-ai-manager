# Sadeem AI Manager (مدير سديم للذكاء الاصطناعي)

Native **GTK4 + Libadwaita** local AI model manager, hardware profiler, comparison matrix, and offline chat client powered by `llama.cpp` (`llama-server`), designed for **Sadeem OS**, **Fedora Silverblue (GNOME)**, and **Fedora Kinoite (KDE)**.

## Features

- Automatic CPU (`AVX2`/`AVX-512`), RAM, and GPU/VRAM hardware profiling (`lspci` + `nvidia-smi` + `/sys/class/drm`)
- Hardware compatibility grading (`excellent`, `acceptable`, `too_heavy`) across curated GGUF models
- One-click `llama-server` (CUDA / CPU) and Hugging Face GGUF / vision `mmproj` download manager
- Streaming offline chat with local PDF/text extraction (`pdftotext`) and image attachment support

## Installation on Fedora

```bash
sudo dnf install https://github.com/saifdiv432/sadeem-ai-manager/releases/latest/download/sadeem-ai-manager-latest.noarch.rpm
```

Or pin `v1.0.0`:

```bash
sudo dnf install https://github.com/saifdiv432/sadeem-ai-manager/releases/download/v1.0.0/sadeem-ai-manager-1.0.0-1.noarch.rpm
```

## License

GNU General Public License v3.0 or later — see [LICENSE](LICENSE).
