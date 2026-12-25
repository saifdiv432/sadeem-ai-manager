Name:           sadeem-ai-manager
Version:        %{?pkg_version}%{!?pkg_version:1.0.3}
Release:        1
Summary:        Sadeem AI Manager — Local Offline AI Model Manager & Chat (GTK4 + Libadwaita)
License:        GPL-3.0-or-later
URL:            https://github.com/saifdiv432/sadeem-ai-manager
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       pciutils
Requires:       libgomp
Requires:       hicolor-icon-theme
Recommends:     vulkan-loader
Recommends:     poppler-utils

%description
Sadeem AI Manager (مدير سديم للذكاء الاصطناعي) discovers, benchmarks, downloads,
and runs local GGUF AI models offline via llama.cpp (llama-server), featuring
automatic RAM/CPU/GPU hardware compatibility analysis, comparison tables,
and streaming local chat across Fedora Silverblue (GNOME) and Kinoite (KDE).

%prep
%setup -q

%build
# Pure Python + GTK4/Libadwaita UI; no native compilation required.

%install
install -D -m 0755 usr/bin/sadeem-ai-manager %{buildroot}%{_bindir}/sadeem-ai-manager
install -D -m 0644 usr/share/applications/sadeem-ai-manager.desktop %{buildroot}%{_datadir}/applications/sadeem-ai-manager.desktop
install -D -m 0644 usr/share/icons/hicolor/scalable/apps/sadeem-ai-manager.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/sadeem-ai-manager.svg
ln -sfn sadeem-ai-manager.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/org.sadeem.AIManager.svg
install -d -m 0755 %{buildroot}%{_datadir}/sadeem-ai-manager
install -m 0644 usr/share/sadeem-ai-manager/*.py %{buildroot}%{_datadir}/sadeem-ai-manager/
install -m 0644 usr/share/sadeem-ai-manager/models_catalog.json %{buildroot}%{_datadir}/sadeem-ai-manager/

%files
%license LICENSE
%doc README.md
%attr(0755,root,root) %{_bindir}/sadeem-ai-manager
%{_datadir}/applications/sadeem-ai-manager.desktop
%{_datadir}/icons/hicolor/scalable/apps/sadeem-ai-manager.svg
%{_datadir}/icons/hicolor/scalable/apps/org.sadeem.AIManager.svg
%{_datadir}/sadeem-ai-manager/

%changelog
* Thu Dec 03 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.2-1
- Verify download Content-Length, optional SHA-256, and GGUF magic header
- Drain llama-server stderr continuously and protect server lifecycle with locks
- Guard Gtk.DropDown updates and defer server startup until entering chat
- Prevent Tar/Zip Slip, compare catalog versions, fix UI thread toasts and stream cancel
- Add unit tests for download integrity, stderr drain, archive security, locking, and catalog priority

* Sun Nov 29 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.0-1
- Initial standalone RPM release (v1.0.0) split from Sadeem OS
