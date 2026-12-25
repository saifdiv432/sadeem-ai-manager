#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sadeem AI Manager — مدير سديم للذكاء الاصطناعي
GTK 4 / Libadwaita local AI model manager, hardware profiler, comparison matrix, and offline chat.
Identity: Sadeem Burgundy (#7a1c33)
"""

import os
import re
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import engine
import hardware

APP_ID = "org.sadeem.AIManager"


def detect_lang():
    saw_env = False
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        val = os.environ.get(var, "")
        if val:
            saw_env = True
            code = val.split(":")[0].split(".")[0].split("_")[0].split("@")[0].lower()
            if code in ("ar", "en"):
                return code
    return "en" if saw_env else "ar"


LANG = detect_lang()

STRINGS = {
    "ar": {
        "app_title": "مدير سديم للذكاء الاصطناعي",
        "app_subtitle": "ذكاء اصطناعي محلي وخاص 100% على جهازك بدون إنترنت أو اشتراكات",
        "tab_catalog": "النماذج والعتاد",
        "tab_compare": "مقارنة النماذج",
        "tab_chat": "المحادثة المحلية",
        "btn_guide": "دليل الاستخدام",
        "btn_rescan": "إعادة الفحص",
        "onb_title": "مرحباً بك في مدير سديم للذكاء الاصطناعي",
        "onb_1_title": "ذكاء اصطناعي خاص 100% على جهازك",
        "onb_1_desc": "يعمل دون اتصال بالإنترنت بعد التنزيل، ودون اشتراكات شهرية أو إرسال أي كلمة من بياناتك وملفاتك إلى خوادم خارجية.",
        "onb_2_title": "فحص ذكي لعتاد حاسوبك",
        "onb_2_desc": "يحلّل الذاكرة العشوائية والمعالج وكرت الشاشة تلقائياً ليقترح النماذج المثالية ويحميك من تحميل نماذج ثقيلة تبطئ النظام.",
        "onb_3_title": "تنزيل وتشغيل مباشر بضغطة زر",
        "onb_3_desc": "اختر النموذج المناسب ليتم تنزيله من مصدره الرسمي وتجهيز محرك التشغيل للمحادثة وقراءة الملفات والصور فوراً.",
        "onb_prev": "السابق",
        "onb_next": "التالي",
        "onb_start": "ابدأ الفحص الآن",
        "hw_card_title": "ملخص فحص العتاد التلقائي",
        "hw_scanning": "جارٍ تحليل عتاد الجهاز (الذاكرة، المعالج، بطاقة الرسوميات)...",
        "hw_ram": "الذاكرة العشوائية (RAM)",
        "hw_ram_val": "{total:.1f} GB كلية — {avail:.1f} GB متاحة الآن",
        "hw_cpu": "المعالج المركزي (CPU)",
        "hw_cpu_val": "{model} ({cores} أنوية{avx})",
        "hw_gpu": "البطاقة الرسومية (GPU)",
        "hw_gpu_vram": "{name} — ذاكرة فيديو {vram:.1f} GB{cuda}",
        "hw_gpu_novram": "{name}",
        "hw_rec_tier": "الفئة الأنسب لجهازك",
        "vision_yes": "يدعم الصور (Vision)",
        "vision_no": "نصوص فقط",
        "ctx_label": "سياق {ctx}",
        "size_label": "الحجم: ~{size:.1f} GB",
        "ram_req_label": "الذاكرة المطلوبة: ~{ram:.1f} GB",
        "btn_download": "تنزيل وتهيئة",
        "btn_cancel": "إلغاء",
        "btn_chat_now": "بدء المحادثة الآن",
        "btn_delete": "حذف النموذج",
        "heavy_card_notice": "تنويه: هذا النموذج يتطلب عتاداً أقوى من إمكانات حاسوبك، وقد يعمل ببطء شديد أو يتسبب في تجمد الشاشة وانهيار البرنامج عند تشغيله.",
        "dl_preparing": "جاري تحضير التنزيل ومحرك التشغيل...",
        "dl_progress": "{label}: {pct}% ({done:.0f} / {total:.0f} MB — {speed:.1f} MB/s)",
        "dl_done": "تم تنزيل وتهيئة {name} بنجاح! يمكنك بدء المحادثة الآن.",
        "dl_cancelled": "تم إلغاء التنزيل.",
        "dl_error": "فشل التنزيل: {err}",
        "warn_heavy_title": "تحذير: النموذج يفوق إمكانات جهازك",
        "warn_heavy_body": "النموذج «{name}» يتطلب عتاداً أقوى من إمكانات حاسوبك (يحتاج نحو {req:.1f} GB من الذاكرة)، وقد يعمل ببطء شديد أو يتسبب في تجمد الشاشة وانهيار البرنامج عند تشغيله.\n\nكيف ترغب في المتابعة؟",
        "btn_show_suitable": "عرض النماذج المناسبة",
        "warn_continue": "المواصلة على أي حال",
        "suggest_stronger_title": "جهازك يدعم نماذج أقوى وأكثر دقة",
        "suggest_stronger_body": "عتاد حاسوبك يسمح بتشغيل نماذج أكبر وأقل هلوسة وأفضل في البرمجة والتحليل ({rec_range}) بدلاً من النموذج الخفيف «{name}».\n\nهل تود عرض النماذج المناسبة لقدرات جهازك أم متابعة التنزيل؟",
        "suggest_continue": "متابعة التنزيل",
        "del_confirm_title": "حذف النموذج المحلي؟",
        "del_confirm_body": "سيتم حذف ملفات النموذج «{name}» من جهازك لتوفير مساحة التخزين.",
        "del_confirm_btn": "حذف نهائياً",
        "deleted_toast": "تم حذف النموذج {name} وتحرير المساحة.",
        "cmp_title": "مقارنة شاملة للنماذج المقترحة",
        "cmp_desc": "قارن بين النماذج المفتوحة من حيث التوافق مع عتادك، البرمجة، الدقة، السياق، فهم الصور، وجودة العربية.",
        "cmp_col_model": "النموذج",
        "cmp_col_compat": "التوافق والسرعة المتوقعة",
        "cmp_col_coding": "البرمجة والمنطق",
        "cmp_col_accuracy": "الدقة ومستوى الهلوسة",
        "cmp_col_files": "تحليل الملفات والسياق",
        "cmp_col_vision": "فهم وتحليل الصور",
        "cmp_col_arabic": "العربية وحجم التنزيل",
        "chat_no_models_title": "لا توجد نماذج مثبّتة بعد",
        "chat_no_models_desc": "انتقل إلى تبويب «النماذج والعتاد» لتنزيل أول نموذج ذكاء اصطناعي محلي بضغطة زر.",
        "chat_go_catalog": "تصفح النماذج المتاحة",
        "chat_model_label": "النموذج:",
        "chat_new": "محادثة جديدة",
        "chat_status_idle": "متوقف",
        "chat_status_loading": "جارٍ تحميل النموذج محلياً...",
        "chat_status_ready": "متصل محلياً (127.0.0.1)",
        "chat_status_err": "خطأ في المحرك المحلي",
        "chat_placeholder": "اكتب رسالتك أو سؤالك هنا... (Enter للإرسال، Shift+Enter لسطر جديد)",
        "chat_send": "إرسال",
        "chat_stop": "إيقاف",
        "chat_attach_file": "إرفاق ملف",
        "chat_attach_image": "إرفاق صورة",
        "chat_vision_only_tip": "هذا النموذج للنصوص فقط — اختر نموذجاً داعماً للصور مثل Gemma 4 أو Qwen 3.5",
        "chat_welcome_msg": "مرحباً! أنا مساعدك المحلي الخاص على نظام سديم 45. تعمل محادثاتنا بالكامل على جهازك دون اتصال بالإنترنت. يمكنك طرح الأسئلة، كتابة الأكواد، إرفاق ملفات PDF/نصوص، أو إرفاق الصور مع النماذج الداعمة لها.",
        "chat_you": "أنت",
        "chat_ai": "المساعد المحلي",
        "chat_file_attached": "ملف مرفق: {name}",
        "chat_image_attached": "صورة مرفقة: {name}",
        "chat_file_err": "تعذر قراءة الملف: {err}",
        "chat_server_err": "تعذر تشغيل النموذج المحلي: {err}",
        "chat_stream_err": "خطأ أثناء توليد الإجابة: {err}",
        "chat_analyze_file_prompt": "قم بتحليل هذا الملف وتلخيصه:",
        "chat_analyze_image_prompt": "صف هذه الصورة وحلّل محتواها بدقة.",
        "attach_filter_docs": "المستندات والأكواد (.pdf, .txt, .md, .py, .json, .csv)",
        "attach_filter_imgs": "الصور (.png, .jpg, .jpeg, .webp)",
        "system_prompt": "أنت مساعد ذكي ودقيق يعمل محلياً بالكامل على نظام التشغيل سديم 45 (Sadeem 45). أجب بوضوح واحترافية وباللغة التي يكتب بها المستخدم.",
    },
    "en": {
        "app_title": "Sadeem AI Manager",
        "app_subtitle": "100% private local AI on your computer — offline, no subscriptions",
        "tab_catalog": "Models & Hardware",
        "tab_compare": "Model Comparison",
        "tab_chat": "Local Chat",
        "btn_guide": "User Guide",
        "btn_rescan": "Rescan",
        "onb_title": "Welcome to Sadeem AI Manager",
        "onb_1_title": "100% Private AI on Your Device",
        "onb_1_desc": "Runs completely offline with no subscriptions and never sends your conversations, files, or images to any external server.",
        "onb_2_title": "Smart Hardware Profiling",
        "onb_2_desc": "Automatically analyzes your RAM, CPU, and GPU/VRAM to recommend ideal models and protect your system from heavy downloads.",
        "onb_3_title": "Direct Download & Instant Chat",
        "onb_3_desc": "Pick a model to download directly from official sources and start chatting, analyzing documents, and inspecting images immediately.",
        "onb_prev": "Previous",
        "onb_next": "Next",
        "onb_start": "Start Hardware Scan",
        "hw_card_title": "Automatic Hardware Profile",
        "hw_scanning": "Analyzing system hardware (RAM, CPU, GPU/VRAM)...",
        "hw_ram": "System Memory (RAM)",
        "hw_ram_val": "{total:.1f} GB Total — {avail:.1f} GB Available",
        "hw_cpu": "Processor (CPU)",
        "hw_cpu_val": "{model} ({cores} cores{avx})",
        "hw_gpu": "Graphics Card (GPU)",
        "hw_gpu_vram": "{name} — {vram:.1f} GB VRAM{cuda}",
        "hw_gpu_novram": "{name}",
        "hw_rec_tier": "Recommended Tier for Your PC",
        "vision_yes": "Vision Supported",
        "vision_no": "Text Only",
        "ctx_label": "{ctx} Context",
        "size_label": "Size: ~{size:.1f} GB",
        "ram_req_label": "RAM Required: ~{ram:.1f} GB",
        "btn_download": "Download & Setup",
        "btn_cancel": "Cancel",
        "btn_chat_now": "Start Chat Now",
        "btn_delete": "Delete Model",
        "heavy_card_notice": "Notice: This model requires stronger hardware than your computer provides and may run very slowly or cause screen freezes and app crashes.",
        "dl_preparing": "Preparing download and inference engine...",
        "dl_progress": "{label}: {pct}% ({done:.0f} / {total:.0f} MB — {speed:.1f} MB/s)",
        "dl_done": "{name} downloaded and ready! You can start chatting now.",
        "dl_cancelled": "Download cancelled.",
        "dl_error": "Download failed: {err}",
        "warn_heavy_title": "Warning: Model Exceeds Your Device Capabilities",
        "warn_heavy_body": "'{name}' requires stronger hardware than your computer provides (~{req:.1f} GB RAM) and may run very slowly or cause screen freezes and app crashes.\n\nHow would you like to proceed?",
        "btn_show_suitable": "Show Suitable Models",
        "warn_continue": "Continue Anyway",
        "suggest_stronger_title": "Your Device Supports Stronger, More Accurate Models",
        "suggest_stronger_body": "Your hardware can run larger models with lower hallucination and better coding and analysis ({rec_range}) instead of the lightweight '{name}'.\n\nWould you like to view the recommended models or continue downloading?",
        "suggest_continue": "Continue Download",
        "del_confirm_title": "Delete Local Model?",
        "del_confirm_body": "This will delete '{name}' files from your disk to free up storage space.",
        "del_confirm_btn": "Delete",
        "deleted_toast": "Deleted {name} and freed storage.",
        "cmp_title": "Model Comparison Matrix",
        "cmp_desc": "Compare open-weights models side by side across hardware fit, coding, accuracy, context window, vision, and Arabic fluency.",
        "cmp_col_model": "Model",
        "cmp_col_compat": "Compatibility & Speed",
        "cmp_col_coding": "Coding & Logic",
        "cmp_col_accuracy": "Accuracy & Hallucination",
        "cmp_col_files": "Files & Context Window",
        "cmp_col_vision": "Image / Vision Support",
        "cmp_col_arabic": "Arabic & Download Size",
        "chat_no_models_title": "No Local Models Installed Yet",
        "chat_no_models_desc": "Switch to 'Models & Hardware' to download your first local AI model with one click.",
        "chat_go_catalog": "Browse Models",
        "chat_model_label": "Model:",
        "chat_new": "New Chat",
        "chat_status_idle": "Stopped",
        "chat_status_loading": "Loading model locally...",
        "chat_status_ready": "Connected Locally (127.0.0.1)",
        "chat_status_err": "Local Engine Error",
        "chat_placeholder": "Type your message here... (Enter to send, Shift+Enter for newline)",
        "chat_send": "Send",
        "chat_stop": "Stop",
        "chat_attach_file": "Attach File",
        "chat_attach_image": "Attach Image",
        "chat_vision_only_tip": "Text-only model — choose a Vision model like Gemma 4 or Qwen 3.5",
        "chat_welcome_msg": "Hello! I am your private local AI assistant on Sadeem 45. Everything runs offline on your computer. Ask questions, write code, attach PDF/text documents, or attach images with Vision models.",
        "chat_you": "You",
        "chat_ai": "Local AI",
        "chat_file_attached": "Attached file: {name}",
        "chat_image_attached": "Attached image: {name}",
        "chat_file_err": "Could not read file: {err}",
        "chat_server_err": "Failed to start local model: {err}",
        "chat_stream_err": "Error while generating reply: {err}",
        "chat_analyze_file_prompt": "Analyze and summarize this file:",
        "chat_analyze_image_prompt": "Describe this image and analyze its contents accurately.",
        "attach_filter_docs": "Documents & Code (.pdf, .txt, .md, .py, .json, .csv)",
        "attach_filter_imgs": "Images (.png, .jpg, .jpeg, .webp)",
        "system_prompt": "You are a helpful, accurate AI assistant running 100% locally on Sadeem 45 Linux. Answer clearly in the user's language.",
    },
}


def t(key, **kwargs):
    val = STRINGS.get(LANG, STRINGS["ar"]).get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        try:
            return val.format(**kwargs)
        except Exception:
            return val
    return val


def _text_xalign():
    return 1.0 if LANG == "ar" else 0.0


def safe_icon(names, fallback="applications-science-symbolic"):
    display = Gdk.Display.get_default()
    if display:
        theme = Gtk.IconTheme.get_for_display(display)
        for name in names:
            if theme.has_icon(name):
                return name
    return fallback


SADEEM_CSS = """
.sadeem-ai-badge {
    background: linear-gradient(135deg, #7a1c33 0%, #442646 52%, #0f4c5c 100%);
    border-radius: 9999px;
    border: 2px solid rgba(226, 232, 240, 0.35);
    box-shadow: 0 4px 14px rgba(122, 28, 51, 0.35);
}
.sadeem-ai-badge image {
    color: #ffffff;
}
.sadeem-burgundy-btn, button.suggested-action {
    background-color: @accent_bg_color;
    background-image: none;
    color: @accent_fg_color;
    border-radius: 9999px;
    font-weight: 700;
}
.sadeem-burgundy-btn:hover, button.suggested-action:hover {
    filter: brightness(1.10);
}
button.destructive-action {
    background-color: alpha(#e01b24, 0.14);
    background-image: none;
    color: @error_color;
    border: 1px solid alpha(#e01b24, 0.28);
    border-radius: 9999px;
    font-weight: 700;
}
button.destructive-action:hover {
    background-color: alpha(#e01b24, 0.24);
    border-color: alpha(#e01b24, 0.42);
}
.sadeem-tier-pill {
    background-color: @accent_bg_color;
    color: @accent_fg_color;
    border: 1px solid alpha(@accent_bg_color, 0.45);
    border-radius: 9999px;
    padding: 4px 12px;
    font-weight: 700;
    font-size: 12px;
}
.sadeem-tier-pill label {
    color: @accent_fg_color;
}
.compat-excellent {
    background-color: #14532d;
    color: #bbf7d0;
    border: 1px solid #22c55e;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.compat-excellent label, .compat-excellent image {
    color: #bbf7d0;
}
.compat-acceptable {
    background-color: #713f12;
    color: #fef08a;
    border: 1px solid #eab308;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.compat-acceptable label, .compat-acceptable image {
    color: #fef08a;
}
.compat-too_heavy {
    background-color: #7f1d1d;
    color: #fecaca;
    border: 1px solid #ef4444;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.compat-too_heavy label, .compat-too_heavy image {
    color: #fecaca;
}
.vision-pill {
    background-color: #134e4a;
    color: #99f6e4;
    border: 1px solid #14b8a6;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.vision-pill label {
    color: #99f6e4;
}
.meta-pill {
    background-color: rgba(128, 128, 128, 0.18);
    border: 1px solid rgba(128, 128, 128, 0.28);
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}
.heavy-notice-box {
    background-color: #7f1d1d;
    color: #fecaca;
    border: 1px solid #ef4444;
    border-radius: 10px;
    padding: 8px 12px;
}
.heavy-notice-box label, .heavy-notice-box image {
    color: #fecaca;
    font-size: 12px;
    font-weight: 600;
}
.tier-highlight {
    border: 2px solid @accent_bg_color;
    border-radius: 14px;
    background-color: alpha(@accent_bg_color, 0.12);
    padding: 10px;
}
.onb-dot {
    min-width: 10px;
    min-height: 10px;
    padding: 0;
    border-radius: 9999px;
    background-color: alpha(currentColor, 0.25);
    border: none;
}
.onb-dot-active {
    min-width: 26px;
    min-height: 10px;
    padding: 0;
    border-radius: 9999px;
    background-color: @accent_bg_color;
    border: 1px solid alpha(@accent_bg_color, 0.50);
}
.cmp-header {
    background-color: @accent_bg_color;
    color: @accent_fg_color;
    font-weight: 700;
    padding: 10px 12px;
    border-radius: 8px;
}
.cmp-cell {
    padding: 10px 12px;
}
.chat-bubble-user {
    background-color: @accent_bg_color;
    color: @accent_fg_color;
    border-radius: 16px;
    padding: 12px 16px;
}
.chat-bubble-ai {
    background-color: alpha(currentColor, 0.06);
    border: 1px solid alpha(currentColor, 0.12);
    border-radius: 16px;
    padding: 12px 16px;
}
.chat-code-block {
    background-color: #1e1e2e;
    color: #f8f8f2;
    border-radius: 10px;
    padding: 10px 14px;
    font-family: monospace;
    font-size: 12px;
}
.chat-status-ready {
    background-color: #14532d;
    color: #bbf7d0;
    border: 1px solid #22c55e;
    border-radius: 9999px;
    padding: 3px 12px;
    font-size: 12px;
    font-weight: 700;
}
.chat-status-busy {
    background-color: #713f12;
    color: #fef08a;
    border: 1px solid #eab308;
    border-radius: 9999px;
    padding: 3px 12px;
    font-size: 12px;
    font-weight: 700;
}
.chat-chip {
    background-color: #7a1c33;
    color: #ffffff;
    border: 1px solid #be123c;
    border-radius: 9999px;
    padding: 4px 12px;
    font-size: 12px;
}
.chat-chip label, .chat-chip button {
    color: #ffffff;
}
"""


class OnboardingWindow(Adw.Window):
    """Interactive 3-step Gtk.Stack onboarding guide with single Adw.HeaderBar."""

    def __init__(self, parent_window, on_finish_cb):
        super().__init__(transient_for=parent_window, modal=True)
        self.on_finish_cb = on_finish_cb
        self._finished_notified = False
        self.set_title(t("onb_title"))
        self.set_default_size(560, 470)
        self.set_resizable(False)
        self.connect("close-request", self._on_close_request)

        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        hb = Adw.HeaderBar()
        hb.set_show_start_title_buttons(False)
        hb.set_show_end_title_buttons(True)
        toolbar_view.add_top_bar(hb)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        body.set_margin_top(16)
        body.set_margin_bottom(22)
        body.set_margin_start(24)
        body.set_margin_end(24)
        body.set_vexpand(True)
        body.set_hexpand(True)
        toolbar_view.set_content(body)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.stack.set_transition_duration(260)
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.stack.set_overflow(Gtk.Overflow.HIDDEN)
        body.append(self.stack)

        slides = [
            (["security-high-symbolic", "channel-secure-symbolic"], t("onb_1_title"), t("onb_1_desc")),
            (["computer-symbolic", "video-display-symbolic"], t("onb_2_title"), t("onb_2_desc")),
            (["folder-download-symbolic", "system-software-install-symbolic"], t("onb_3_title"), t("onb_3_desc")),
        ]
        self.slide_names = []
        for idx, (icons, title, desc) in enumerate(slides):
            name = f"slide_{idx}"
            self.slide_names.append(name)
            self.stack.add_named(self._build_slide(icons, title, desc), name)

        # Page indicator dots
        dots_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        dots_box.set_halign(Gtk.Align.CENTER)
        dots_box.set_valign(Gtk.Align.CENTER)
        body.append(dots_box)

        self.dot_buttons = []
        for idx in range(len(self.slide_names)):
            dot = Gtk.Button()
            dot.add_css_class("onb-dot")
            dot.set_valign(Gtk.Align.CENTER)
            dot.connect("clicked", lambda _b, i=idx: self._go_to_page(i))
            dots_box.append(dot)
            self.dot_buttons.append(dot)

        nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        nav_box.set_margin_top(6)
        body.append(nav_box)

        self.btn_prev = Gtk.Button(label=t("onb_prev"))
        self.btn_prev.add_css_class("pill")
        self.btn_prev.connect("clicked", self._on_prev)
        nav_box.append(self.btn_prev)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        nav_box.append(spacer)

        self.btn_next = Gtk.Button(label=t("onb_next"))
        self.btn_next.add_css_class("pill")
        self.btn_next.connect("clicked", self._on_next)
        nav_box.append(self.btn_next)

        self.btn_start = Gtk.Button(label=t("onb_start"))
        self.btn_start.add_css_class("suggested-action")
        self.btn_start.add_css_class("pill")
        self.btn_start.set_size_request(180, 44)
        self.btn_start.connect("clicked", self._on_finish)
        nav_box.append(self.btn_start)

        self.current_index = 0
        self._go_to_page(0)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

    def _on_key_pressed(self, _ctrl, keyval, _keycode, _state):
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _build_slide(self, icons, title, desc):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_valign(Gtk.Align.CENTER)
        box.set_halign(Gtk.Align.FILL)
        box.set_hexpand(True)
        box.set_vexpand(True)
        box.set_overflow(Gtk.Overflow.HIDDEN)
        box.set_margin_start(16)
        box.set_margin_end(16)

        badge = Gtk.Box()
        badge.set_size_request(84, 84)
        badge.set_halign(Gtk.Align.CENTER)
        badge.set_valign(Gtk.Align.CENTER)
        badge.add_css_class("sadeem-ai-badge")
        img = Gtk.Image.new_from_icon_name(safe_icon(icons))
        img.set_pixel_size(40)
        img.set_hexpand(True)
        img.set_vexpand(True)
        badge.append(img)
        box.append(badge)

        lbl_t = Gtk.Label(label=title)
        lbl_t.set_wrap(True)
        lbl_t.set_max_width_chars(38)
        lbl_t.set_halign(Gtk.Align.CENTER)
        lbl_t.set_justify(Gtk.Justification.CENTER)
        lbl_t.add_css_class("title-2")
        box.append(lbl_t)

        lbl_d = Gtk.Label(label=desc)
        lbl_d.set_wrap(True)
        lbl_d.set_max_width_chars(44)
        lbl_d.set_halign(Gtk.Align.CENTER)
        lbl_d.set_justify(Gtk.Justification.CENTER)
        lbl_d.add_css_class("dim-label")
        box.append(lbl_d)
        return box

    def _go_to_page(self, index):
        total = len(self.slide_names)
        index = max(0, min(index, total - 1))
        self.current_index = index
        self.stack.set_visible_child_name(self.slide_names[index])
        self.btn_prev.set_visible(index > 0)
        is_last = index >= total - 1
        self.btn_next.set_visible(not is_last)
        self.btn_start.set_visible(is_last)
        for i, dot in enumerate(self.dot_buttons):
            if i == index:
                dot.remove_css_class("onb-dot")
                dot.add_css_class("onb-dot-active")
            else:
                dot.remove_css_class("onb-dot-active")
                dot.add_css_class("onb-dot")

    def _on_prev(self, *_a):
        if self.current_index > 0:
            self._go_to_page(self.current_index - 1)

    def _on_next(self, *_a):
        if self.current_index + 1 < len(self.slide_names):
            self._go_to_page(self.current_index + 1)

    def _notify_finish_once(self):
        if not self._finished_notified:
            self._finished_notified = True
            if self.on_finish_cb:
                self.on_finish_cb()

    def _on_close_request(self, *_a):
        self._notify_finish_once()
        return False

    def _on_finish(self, *_a):
        self._notify_finish_once()
        self.close()


class SadeemAIManagerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title(t("app_title"))
        self.set_default_size(1020, 740)
        self.set_size_request(760, 580)

        self.settings = engine.load_settings()
        self.catalog = engine.load_catalog()
        self.hw = None
        self.server = engine.LlamaServerManager()

        # Download state per model_id -> {cancel_event, progress_box, bar, label, btn_dl, btn_chat, btn_del}
        self._destroyed = False
        self._force_closing = False
        self._hw_scanning = False
        self._hw_scan_gen = 0
        self._scroll_idle_id = None
        self._onboarding_win = None
        self.active_downloads = {}
        self.model_widgets = {}
        self.tier_sections = {}
        self._tier_highlight_timer = None

        # Chat state
        self.installed_models = []
        self.current_chat_model = None
        self._updating_model_dropdown = False
        self.chat_history = []
        self.chat_streaming = False
        self.chat_cancel_event = None
        self.chat_generation = 0
        self.attached_file = None   # {"name": ..., "text": ...}
        self.attached_image = None  # {"name": ..., "data_uri": ...}

        self._install_css()
        self._build_ui()

        self.connect("close-request", self._on_close_request)
        self.connect("destroy", self._on_destroy)

        # Start hardware profiling + optional remote catalog refresh
        self.start_hardware_profile()
        threading.Thread(target=self._refresh_catalog_worker, daemon=True).start()

        # Show onboarding on first launch
        if not self.settings.get("onboarding_done"):
            GLib.idle_add(self.show_onboarding)

    def _install_css(self):
        prov = Gtk.CssProvider()
        prov.load_from_string(SADEEM_CSS)
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            local_icons = os.path.abspath(os.path.join(APP_DIR, "..", "icons"))
            if os.path.isdir(local_icons):
                theme = Gtk.IconTheme.get_for_display(display)
                theme.add_search_path(local_icons)

    def _on_close_request(self, *_args):
        if self.active_downloads and not self._force_closing:
            is_ar = (LANG == "ar")
            dlg = Adw.AlertDialog.new(
                "إيقاف التنزيل الجاري؟" if is_ar else "Pause Active Download?",
                (
                    "يوجد نموذج قيد التنزيل حالياً. سيتم حفظ الجزء الذي تم تنزيله حتى تتمكن من استئنافه لاحقاً عند إعادة فتح البرنامج."
                    if is_ar
                    else "A model download is currently in progress. Downloaded progress will be kept so you can resume later."
                ),
            )
            dlg.add_response("stay", "متابعة التنزيل" if is_ar else "Keep Downloading")
            dlg.add_response("quit", "إغلاق مؤقتاً" if is_ar else "Pause & Exit")
            dlg.set_response_appearance("quit", Adw.ResponseAppearance.DESTRUCTIVE)
            dlg.set_default_response("stay")
            dlg.set_close_response("stay")

            def _on_resp(_d, res):
                try:
                    choice = _d.choose_finish(res)
                except Exception:
                    choice = "stay"
                if choice == "quit":
                    self._force_closing = True
                    self.close()

            dlg.choose(self, None, _on_resp)
            return True

        for dl in list(self.active_downloads.values()):
            engine.abort_download(dl["cancel"])
        self.chat_generation += 1
        if self.chat_cancel_event:
            self.chat_cancel_event.set()
        self.server.cancel_active_streams()
        self.server.stop()
        return False

    def _on_destroy(self, *_args):
        self._destroyed = True
        if self._tier_highlight_timer:
            try:
                GLib.source_remove(self._tier_highlight_timer)
            except Exception:
                pass
            self._tier_highlight_timer = None
        if self._scroll_idle_id:
            try:
                GLib.source_remove(self._scroll_idle_id)
            except Exception:
                pass
            self._scroll_idle_id = None
        for dl in list(self.active_downloads.values()):
            engine.abort_download(dl["cancel"])
        self.chat_generation += 1
        if self.chat_cancel_event:
            self.chat_cancel_event.set()
        self.server.cancel_active_streams()
        self.server.stop()

    def _build_ui(self):
        self.toast_overlay = Adw.ToastOverlay()
        self.toolbar_view = Adw.ToolbarView()
        self.toast_overlay.set_child(self.toolbar_view)
        self.set_content(self.toast_overlay)

        # HeaderBar
        self.header_bar = Adw.HeaderBar()
        self.view_stack = Adw.ViewStack()

        self.view_switcher = Adw.ViewSwitcher()
        self.view_switcher.set_stack(self.view_stack)
        self.view_switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        self.header_bar.set_title_widget(self.view_switcher)

        # Onboarding / User Guide button in HeaderBar
        btn_guide = Gtk.Button()
        guide_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        guide_box.append(Gtk.Image.new_from_icon_name(safe_icon(["help-about-symbolic", "dialog-information-symbolic"])))
        guide_box.append(Gtk.Label(label=t("btn_guide")))
        btn_guide.set_child(guide_box)
        btn_guide.connect("clicked", lambda b: self.show_onboarding())
        self.header_bar.pack_end(btn_guide)

        self.toolbar_view.add_top_bar(self.header_bar)

        # Adaptive bottom switcher bar via Adw.Breakpoint
        self.switcher_bar = Adw.ViewSwitcherBar()
        self.switcher_bar.set_stack(self.view_stack)
        self.toolbar_view.add_bottom_bar(self.switcher_bar)

        if hasattr(Adw, "Breakpoint"):
            bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 600sp"))
            bp.add_setter(self.switcher_bar, "reveal", True)
            bp.add_setter(self.header_bar, "title-widget", Adw.WindowTitle.new(t("app_title"), ""))
            self.add_breakpoint(bp)

        # Build the 3 core pages
        self.page_catalog = self._build_catalog_page()
        self.page_compare = self._build_compare_page()
        self.page_chat = self._build_chat_page()

        self.view_stack.add_titled_with_icon(
            self.page_catalog, "catalog", t("tab_catalog"), safe_icon(["computer-symbolic", "system-software-install-symbolic"])
        )
        self.view_stack.add_titled_with_icon(
            self.page_compare, "compare", t("tab_compare"), safe_icon(["view-grid-symbolic", "view-list-symbolic"])
        )
        self.view_stack.add_titled_with_icon(
            self.page_chat, "chat", t("tab_chat"), safe_icon(["mail-send-symbolic", "user-available-symbolic"])
        )
        self.view_stack.connect("notify::visible-child-name", self._on_view_tab_changed)

        self.toolbar_view.set_content(self.view_stack)

    def show_onboarding(self):
        if getattr(self, "_destroyed", False):
            return False
        if self._onboarding_win is not None:
            self._onboarding_win.present()
            return False

        def _done():
            self.settings["onboarding_done"] = True
            engine.save_settings(self.settings)
            if self.hw is None and not self._hw_scanning:
                self.start_hardware_profile()

        win = OnboardingWindow(self, _done)
        self._onboarding_win = win
        win.connect("destroy", lambda *_a: setattr(self, "_onboarding_win", None))
        win.present()
        return False

    def _clear_box(self, box):
        child = box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            box.remove(child)
            child = nxt

    def _refresh_catalog_worker(self):
        updated = engine.refresh_catalog_remote(self.catalog)
        if updated:
            def _apply():
                if getattr(self, "_destroyed", False):
                    return False
                self.catalog = updated
                if self.hw:
                    self._render_catalog()
                    self._render_comparison_matrix()
                    self._refresh_chat_model_selector(start_server=False)
                return False
            GLib.idle_add(_apply)

    # =========================================================================
    # PAGE 1: HARDWARE PROFILER & MODEL CATALOG
    # =========================================================================
    def _build_catalog_page(self):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        self.catalog_scroll = scrolled

        clamp = Adw.Clamp()
        clamp.set_maximum_size(860)
        clamp.set_tightening_threshold(620)
        scrolled.set_child(clamp)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        content.set_margin_top(20)
        content.set_margin_bottom(28)
        content.set_margin_start(20)
        content.set_margin_end(20)
        clamp.set_child(content)
        self.catalog_content = content

        # Page Hero Header
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero.set_halign(Gtk.Align.CENTER)
        content.append(hero)

        hero_icon = Gtk.Image.new_from_icon_name("sadeem-ai-manager")
        hero_icon.set_pixel_size(72)
        hero_icon.set_halign(Gtk.Align.CENTER)
        hero.append(hero_icon)

        lbl_title = Gtk.Label(label=t("app_title"))
        lbl_title.add_css_class("title-1")
        hero.append(lbl_title)

        lbl_sub = Gtk.Label(label=t("app_subtitle"))
        lbl_sub.add_css_class("dim-label")
        lbl_sub.set_wrap(True)
        lbl_sub.set_justify(Gtk.Justification.CENTER)
        hero.append(lbl_sub)

        # Hardware Profiler Summary Card
        self.hw_group = Adw.PreferencesGroup(title=t("hw_card_title"))
        self.btn_rescan = Gtk.Button()
        rb_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        rb_box.append(Gtk.Image.new_from_icon_name(safe_icon(["view-refresh-symbolic"])))
        rb_box.append(Gtk.Label(label=t("btn_rescan")))
        self.btn_rescan.set_child(rb_box)
        self.btn_rescan.add_css_class("flat")
        self.btn_rescan.connect("clicked", lambda b: self.start_hardware_profile())
        self.hw_group.set_header_suffix(self.btn_rescan)
        content.append(self.hw_group)

        self.hw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.hw_group.add(self.hw_box)

        # Models container
        self.catalog_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        content.append(self.catalog_box)

        return scrolled

    def start_hardware_profile(self):
        if self._hw_scanning:
            return
        self._hw_scanning = True
        if hasattr(self, "btn_rescan"):
            self.btn_rescan.set_sensitive(False)
        self._hw_scan_gen += 1
        scan_gen = self._hw_scan_gen
        self._clear_box(self.hw_box)
        scan_row = Adw.ActionRow()
        scan_row.set_use_markup(False)
        scan_row.set_title(t("hw_scanning"))
        sp = Gtk.Spinner()
        sp.set_spinning(True)
        scan_row.add_prefix(sp)
        lb = Gtk.ListBox()
        lb.add_css_class("boxed-list")
        lb.set_selection_mode(Gtk.SelectionMode.NONE)
        lb.append(scan_row)
        self.hw_box.append(lb)

        def _worker():
            hw = None
            try:
                hw = hardware.profile_hardware()
            finally:
                GLib.idle_add(self._on_hardware_ready, hw, scan_gen)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_hardware_ready(self, hw, scan_gen=None):
        if scan_gen is None or scan_gen == self._hw_scan_gen:
            self._hw_scanning = False
        if getattr(self, "_destroyed", False):
            return False
        if hasattr(self, "btn_rescan"):
            self.btn_rescan.set_sensitive(True)
        if scan_gen is not None and scan_gen != self._hw_scan_gen:
            return False
        if hw is None:
            return False
        self.hw = hw
        self._render_hw_card()
        self._render_catalog()
        self._render_comparison_matrix()
        self._refresh_chat_model_selector()
        return False

    def _render_hw_card(self):
        self._clear_box(self.hw_box)
        hw = self.hw or {}

        lb = Gtk.ListBox()
        lb.add_css_class("boxed-list")
        lb.set_selection_mode(Gtk.SelectionMode.NONE)
        self.hw_box.append(lb)

        # RAM Row
        r_ram = Adw.ActionRow()
        r_ram.set_use_markup(False)
        r_ram.set_title(t("hw_ram"))
        r_ram.set_subtitle(t("hw_ram_val", total=hw.get("ram_total_gb", 0.0), avail=hw.get("ram_avail_gb", 0.0)))
        r_ram.add_prefix(Gtk.Image.new_from_icon_name(safe_icon(["drive-harddisk-symbolic", "computer-symbolic"])))
        lb.append(r_ram)

        # CPU Row
        r_cpu = Adw.ActionRow()
        r_cpu.set_use_markup(False)
        r_cpu.set_title(t("hw_cpu"))
        avx_txt = " — AVX2" if hw.get("has_avx2") else ""
        r_cpu.set_subtitle(t("hw_cpu_val", model=hw.get("cpu_model", ""), cores=hw.get("cpu_cores", 4), avx=avx_txt))
        r_cpu.add_prefix(Gtk.Image.new_from_icon_name(safe_icon(["applications-engineering-symbolic", "computer-symbolic"])))
        lb.append(r_cpu)

        # GPU Row
        r_gpu = Adw.ActionRow()
        r_gpu.set_use_markup(False)
        r_gpu.set_title(t("hw_gpu"))
        vram = hw.get("vram_gb", 0.0)
        if vram > 0:
            cuda_txt = " (CUDA)" if hw.get("has_cuda") else ""
            r_gpu.set_subtitle(t("hw_gpu_vram", name=hw.get("gpu_name", ""), vram=vram, cuda=cuda_txt))
        else:
            r_gpu.set_subtitle(t("hw_gpu_novram", name=hw.get("gpu_name", "")))
        r_gpu.add_prefix(Gtk.Image.new_from_icon_name(safe_icon(["video-display-symbolic"])))
        lb.append(r_gpu)

        # Recommended Tier Row
        r_rec = Adw.ActionRow()
        r_rec.set_use_markup(False)
        r_rec.set_title(t("hw_rec_tier"))
        rec_lbl = hw.get("recommended_range_ar") if LANG == "ar" else hw.get("recommended_range_en")
        r_rec.set_subtitle(rec_lbl or "")
        r_rec.add_prefix(Gtk.Image.new_from_icon_name(safe_icon(["starred-symbolic", "emblem-ok-symbolic"])))
        pill = Gtk.Label(label=rec_lbl or "")
        pill.set_valign(Gtk.Align.CENTER)
        pill.add_css_class("sadeem-tier-pill")
        r_rec.add_suffix(pill)
        lb.append(r_rec)

    def _render_catalog(self):
        self._clear_box(self.catalog_box)
        self.model_widgets = {}
        self.tier_sections = {}
        tiers = self.catalog.get("tiers", [])
        models = self.catalog.get("models", [])

        for tier in tiers:
            tid = tier["id"]
            tier_models = [m for m in models if m.get("tier") == tid]
            if not tier_models:
                continue

            tier_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            grp = Adw.PreferencesGroup(
                title=tier["name_ar"] if LANG == "ar" else tier["name_en"],
                description=tier["desc_ar"] if LANG == "ar" else tier["desc_en"]
            )
            tier_wrap.append(grp)
            self.catalog_box.append(tier_wrap)
            self.tier_sections[tid] = tier_wrap

            for model in tier_models:
                grp.add(self._build_model_card(model))

    def _build_model_card(self, model):
        mid = model["id"]
        compat = hardware.evaluate_model_compatibility(model, self.hw or {})
        installed = engine.is_model_installed(model)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("card")
        card.set_margin_bottom(10)
        card.set_margin_top(2)
        card.set_margin_start(2)
        card.set_margin_end(2)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        inner.set_margin_top(14)
        inner.set_margin_bottom(14)
        inner.set_margin_start(16)
        inner.set_margin_end(16)
        card.append(inner)

        # Top row: Name + Compatibility Badge
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        inner.append(top)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)
        top.append(title_box)

        lbl_name = Gtk.Label(label=model["name"])
        lbl_name.set_halign(Gtk.Align.START)
        lbl_name.add_css_class("title-4")
        title_box.append(lbl_name)

        lbl_prov = Gtk.Label(label=f"{model.get('provider', '')}  •  {model.get('hf_repo', '')}")
        lbl_prov.set_halign(Gtk.Align.START)
        lbl_prov.add_css_class("dim-label")
        lbl_prov.add_css_class("caption")
        title_box.append(lbl_prov)

        compat_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        compat_box.set_valign(Gtk.Align.CENTER)
        compat_lbl = compat["label_ar"] if LANG == "ar" else compat["label_en"]
        if compat["level"] == "too_heavy":
            lock_ico = Gtk.Image.new_from_icon_name(safe_icon(["changes-prevent-symbolic", "dialog-warning-symbolic"]))
            lock_ico.set_pixel_size(14)
            compat_box.append(lock_ico)
        lbl_compat = Gtk.Label(label=compat_lbl)
        compat_box.append(lbl_compat)
        compat_box.add_css_class(f"compat-{compat['level']}")
        top.append(compat_box)

        # Description
        desc_txt = model.get("desc_ar") if LANG == "ar" else model.get("desc_en")
        lbl_desc = Gtk.Label(label=desc_txt or "")
        lbl_desc.set_halign(Gtk.Align.START)
        lbl_desc.set_wrap(True)
        lbl_desc.set_xalign(_text_xalign())
        lbl_desc.add_css_class("dim-label")
        inner.append(lbl_desc)

        # Metadata pills (size, RAM req, Context, Vision)
        meta_row = Gtk.FlowBox()
        meta_row.set_selection_mode(Gtk.SelectionMode.NONE)
        meta_row.set_row_spacing(6)
        meta_row.set_column_spacing(6)
        inner.append(meta_row)

        total_dl_gb = float(model.get("size_gb", 0)) + float(model.get("mmproj_size_gb", 0))
        for txt, css_cls in [
            (t("size_label", size=total_dl_gb), "meta-pill"),
            (t("ram_req_label", ram=model.get("ram_required_gb", 0)), "meta-pill"),
            (t("ctx_label", ctx=model.get("context_label", "32K")), "meta-pill"),
            (t("vision_yes") if model.get("vision") else t("vision_no"), "vision-pill" if model.get("vision") else "meta-pill"),
        ]:
            pl = Gtk.Label(label=txt)
            pl.add_css_class(css_cls)
            meta_row.append(pl)

        # Download progress box (hidden unless downloading)
        prog_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        prog_box.set_visible(False)
        inner.append(prog_box)

        prog_bar = Gtk.ProgressBar()
        prog_bar.set_show_text(True)
        prog_box.append(prog_bar)

        prog_bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prog_box.append(prog_bottom)

        lbl_prog = Gtk.Label(label=t("dl_preparing"))
        lbl_prog.set_hexpand(True)
        lbl_prog.set_halign(Gtk.Align.START)
        lbl_prog.set_ellipsize(Pango.EllipsizeMode.END)
        lbl_prog.add_css_class("caption")
        lbl_prog.add_css_class("dim-label")
        prog_bottom.append(lbl_prog)

        btn_cancel = Gtk.Button(label=t("btn_cancel"))
        btn_cancel.add_css_class("destructive-action")
        btn_cancel.add_css_class("pill")
        btn_cancel.connect("clicked", lambda b, m_id=mid: self._cancel_download(m_id))
        prog_bottom.append(btn_cancel)

        # Action Buttons Row
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        act_row.set_margin_top(4)
        inner.append(act_row)

        is_heavy = compat.get("level") in ("too_heavy", "heavy")
        btn_dl = Gtk.Button(label=t("btn_download"))
        btn_dl.add_css_class("suggested-action")
        btn_dl.add_css_class("pill")
        btn_dl.set_valign(Gtk.Align.CENTER)
        btn_dl.set_visible(not installed)
        btn_dl.connect("clicked", lambda b, m=model, c=compat: self._on_download_clicked(m, c))
        act_row.append(btn_dl)

        heavy_notice = None
        if is_heavy:
            heavy_notice = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            heavy_notice.add_css_class("heavy-notice-box")
            heavy_notice.set_hexpand(True)
            heavy_notice.set_valign(Gtk.Align.CENTER)
            heavy_notice.set_visible(not installed)

            w_ico = Gtk.Image.new_from_icon_name(safe_icon(["dialog-warning-symbolic", "emblem-important-symbolic"]))
            w_ico.set_pixel_size(16)
            w_ico.set_valign(Gtk.Align.CENTER)
            heavy_notice.append(w_ico)

            w_lbl = Gtk.Label(label=t("heavy_card_notice"))
            w_lbl.set_wrap(True)
            w_lbl.set_xalign(_text_xalign())
            w_lbl.set_halign(Gtk.Align.START)
            w_lbl.set_hexpand(True)
            heavy_notice.append(w_lbl)
            act_row.append(heavy_notice)

        btn_chat = Gtk.Button(label=t("btn_chat_now"))
        btn_chat.add_css_class("suggested-action")
        btn_chat.add_css_class("pill")
        btn_chat.set_valign(Gtk.Align.CENTER)
        btn_chat.set_visible(installed)
        btn_chat.connect("clicked", lambda b, m=model: self._open_chat_with_model(m))
        act_row.append(btn_chat)

        btn_del = Gtk.Button(label=t("btn_delete"))
        btn_del.add_css_class("destructive-action")
        btn_del.add_css_class("pill")
        btn_del.set_valign(Gtk.Align.CENTER)
        btn_del.set_visible(installed)
        btn_del.connect("clicked", lambda b, m=model: self._confirm_delete_model(m))
        act_row.append(btn_del)

        self.model_widgets[mid] = {
            "prog_box": prog_box,
            "prog_bar": prog_bar,
            "lbl_prog": lbl_prog,
            "btn_cancel": btn_cancel,
            "btn_dl": btn_dl,
            "btn_chat": btn_chat,
            "btn_del": btn_del,
            "heavy_notice": heavy_notice,
        }

        # Restore visible progress if download already active
        if mid in self.active_downloads:
            dl_entry = self.active_downloads[mid]
            prog_box.set_visible(True)
            btn_dl.set_visible(False)
            btn_cancel.set_sensitive(not dl_entry.get("cancelling", False))
            if heavy_notice is not None:
                heavy_notice.set_visible(False)
            last_info = dl_entry.get("last_info")
            if last_info:
                frac = last_info.get("fraction", 0.0)
                pct = int(round(frac * 100))
                prog_bar.set_fraction(frac)
                prog_bar.set_text(f"{pct}%")
                lbl_prog.set_text(
                    t(
                        "dl_progress",
                        label=last_info.get("label", model["name"]),
                        pct=pct,
                        done=last_info.get("downloaded_mb", 0.0),
                        total=last_info.get("total_mb", 0.0),
                        speed=last_info.get("speed_mb", 0.0),
                    )
                )

        return card

    def _on_download_clicked(self, model, compat):
        rec_tier = (self.hw or {}).get("recommended_tier", "light")
        if compat.get("level") in ("too_heavy", "heavy"):
            self._show_heavy_warning(model, compat)
        elif model.get("tier") == "light" and rec_tier in ("medium", "pro"):
            self._show_stronger_model_suggestion(model)
        else:
            self._start_model_download(model)

    def _present_alert_dialog(self, heading, body, responses, on_response):
        """Show an Adw.AlertDialog (with Adw.MessageDialog fallback) with custom responses."""
        if hasattr(Adw, "AlertDialog"):
            dlg = Adw.AlertDialog.new(heading, body)
            for resp_id, label, appearance in responses:
                dlg.add_response(resp_id, label)
                if appearance is not None:
                    dlg.set_response_appearance(resp_id, appearance)
            dlg.set_default_response(responses[0][0])
            dlg.set_close_response("cancel")
            dlg.connect("response", lambda _d, r: on_response(r))
            dlg.present(self)
        else:
            dlg = Adw.MessageDialog(transient_for=self, modal=True, heading=heading, body=body)
            for resp_id, label, appearance in responses:
                dlg.add_response(resp_id, label)
                if appearance is not None:
                    dlg.set_response_appearance(resp_id, appearance)
            dlg.set_default_response(responses[0][0])
            dlg.set_close_response("cancel")
            dlg.connect("response", lambda _d, r: on_response(r))
            dlg.present()

    def _scroll_to_recommended_tier(self):
        self.view_stack.set_visible_child_name("catalog")
        rec_tier = (self.hw or {}).get("recommended_tier", "light")
        target_box = self.tier_sections.get(rec_tier)
        if not target_box and self.tier_sections:
            target_box = next(iter(self.tier_sections.values()))
        if not target_box:
            return

        for box in self.tier_sections.values():
            box.remove_css_class("tier-highlight")
        target_box.add_css_class("tier-highlight")

        if self._tier_highlight_timer:
            try:
                GLib.source_remove(self._tier_highlight_timer)
            except Exception:
                pass
            self._tier_highlight_timer = None

        def _clear_highlight():
            self._tier_highlight_timer = None
            for box in self.tier_sections.values():
                box.remove_css_class("tier-highlight")
            return False

        self._tier_highlight_timer = GLib.timeout_add(4500, _clear_highlight)

        def _do_scroll():
            try:
                ok, rect = target_box.compute_bounds(self.catalog_content)
                if ok:
                    adj = self.catalog_scroll.get_vadjustment()
                    target_y = max(0.0, rect.get_y() - 12.0)
                    max_y = max(0.0, adj.get_upper() - adj.get_page_size())
                    adj.set_value(min(target_y, max_y))
            except Exception:
                pass
            return False

        GLib.idle_add(_do_scroll)

    def _show_heavy_warning(self, model, compat):
        heading = t("warn_heavy_title")
        body = t("warn_heavy_body", name=model["name"], req=compat["ram_required_gb"])
        responses = [
            ("show_suitable", t("btn_show_suitable"), Adw.ResponseAppearance.SUGGESTED),
            ("continue", t("warn_continue"), Adw.ResponseAppearance.DESTRUCTIVE),
            ("cancel", t("btn_cancel"), Adw.ResponseAppearance.DEFAULT),
        ]

        def _on_resp(resp_id):
            if resp_id == "show_suitable":
                self._scroll_to_recommended_tier()
            elif resp_id == "continue":
                self._start_model_download(model)

        self._present_alert_dialog(heading, body, responses, _on_resp)

    def _show_stronger_model_suggestion(self, model):
        hw = self.hw or {}
        rec_range = hw.get("recommended_range_ar") if LANG == "ar" else hw.get("recommended_range_en")
        heading = t("suggest_stronger_title")
        body = t("suggest_stronger_body", name=model["name"], rec_range=rec_range or "")
        responses = [
            ("show_suitable", t("btn_show_suitable"), Adw.ResponseAppearance.SUGGESTED),
            ("continue", t("suggest_continue"), Adw.ResponseAppearance.DEFAULT),
            ("cancel", t("btn_cancel"), Adw.ResponseAppearance.DEFAULT),
        ]

        def _on_resp(resp_id):
            if resp_id == "show_suitable":
                self._scroll_to_recommended_tier()
            elif resp_id == "continue":
                self._start_model_download(model)

        self._present_alert_dialog(heading, body, responses, _on_resp)

    def _start_model_download(self, model):
        mid = model["id"]
        if mid in self.active_downloads:
            return
        cancel_ev = threading.Event()
        self.active_downloads[mid] = {"cancel": cancel_ev}

        w = self.model_widgets.get(mid)
        if w:
            w["btn_dl"].set_visible(False)
            if w.get("heavy_notice") is not None:
                w["heavy_notice"].set_visible(False)
            if w.get("btn_cancel") is not None:
                w["btn_cancel"].set_sensitive(True)
            w["prog_box"].set_visible(True)
            w["prog_bar"].set_fraction(0.0)
            w["prog_bar"].set_text("0%")
            w["lbl_prog"].set_text(t("dl_preparing"))

        def _on_prog(info):
            dl_entry = self.active_downloads.get(mid)
            if dl_entry is not None:
                dl_entry["last_info"] = info
            def _upd():
                if getattr(self, "_destroyed", False):
                    return False
                ww = self.model_widgets.get(mid)
                if not ww:
                    return False
                frac = info.get("fraction", 0.0)
                pct = int(round(frac * 100))
                ww["prog_bar"].set_fraction(frac)
                ww["prog_bar"].set_text(f"{pct}%")
                ww["lbl_prog"].set_text(
                    t(
                        "dl_progress",
                        label=info.get("label", model["name"]),
                        pct=pct,
                        done=info.get("downloaded_mb", 0.0),
                        total=info.get("total_mb", 0.0),
                        speed=info.get("speed_mb", 0.0),
                    )
                )
                return False
            GLib.idle_add(_upd)

        def _worker():
            try:
                engine.download_model_and_engine(model, self.hw or {}, progress_cb=_on_prog, cancel_event=cancel_ev)
                GLib.idle_add(self._on_download_finished, model, True, "")
            except engine.DownloadCancelled:
                GLib.idle_add(self._on_download_finished, model, False, "CANCELLED")
            except Exception as exc:
                GLib.idle_add(self._on_download_finished, model, False, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _cancel_download(self, model_id):
        dl = self.active_downloads.get(model_id)
        if dl:
            dl["cancelling"] = True
            engine.abort_download(dl["cancel"])
            w = self.model_widgets.get(model_id)
            if w and w.get("btn_cancel") is not None:
                w["btn_cancel"].set_sensitive(False)

    def _on_download_finished(self, model, success, err):
        mid = model["id"]
        self.active_downloads.pop(mid, None)
        if getattr(self, "_destroyed", False):
            return False
        w = self.model_widgets.get(mid)
        if w:
            w["prog_box"].set_visible(False)
            if success:
                w["btn_dl"].set_visible(False)
                if w.get("heavy_notice") is not None:
                    w["heavy_notice"].set_visible(False)
                w["btn_chat"].set_visible(True)
                w["btn_del"].set_visible(True)
            else:
                w["btn_dl"].set_visible(True)
                if w.get("heavy_notice") is not None:
                    w["heavy_notice"].set_visible(True)

        if success:
            self.toast_overlay.add_toast(Adw.Toast.new(t("dl_done", name=model["name"])))
            self._refresh_chat_model_selector()
            self._render_comparison_matrix()
        elif err == "CANCELLED":
            self.toast_overlay.add_toast(Adw.Toast.new(t("dl_cancelled")))
        else:
            self.toast_overlay.add_toast(Adw.Toast.new(t("dl_error", err=err)))
        return False

    def _confirm_delete_model(self, model):
        heading = t("del_confirm_title")
        body = t("del_confirm_body", name=model["name"])
        responses = [
            ("cancel", t("btn_cancel"), Adw.ResponseAppearance.DEFAULT),
            ("delete", t("del_confirm_btn"), Adw.ResponseAppearance.DESTRUCTIVE),
        ]

        def _on_resp(resp_id):
            if resp_id != "delete":
                return
            if self.current_chat_model and self.current_chat_model["id"] == model["id"] and self.chat_streaming:
                self._cancel_active_chat_stream(bump_generation=True)
            if self.server.active_model_id == model["id"]:
                self.server.stop()
            engine.delete_model_files(model)
            self._render_catalog()
            self._render_comparison_matrix()
            self._refresh_chat_model_selector()
            self.toast_overlay.add_toast(Adw.Toast.new(t("deleted_toast", name=model["name"])))

        self._present_alert_dialog(heading, body, responses, _on_resp)

    # =========================================================================
    # PAGE 2: MODEL COMPARISON MATRIX
    # =========================================================================
    def _build_compare_page(self):
        outer = Gtk.ScrolledWindow()
        outer.set_vexpand(True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_top(20)
        box.set_margin_bottom(28)
        box.set_margin_start(20)
        box.set_margin_end(20)
        outer.set_child(box)

        lbl_t = Gtk.Label(label=t("cmp_title"))
        lbl_t.add_css_class("title-2")
        lbl_t.set_halign(Gtk.Align.START)
        box.append(lbl_t)

        lbl_d = Gtk.Label(label=t("cmp_desc"))
        lbl_d.add_css_class("dim-label")
        lbl_d.set_wrap(True)
        lbl_d.set_halign(Gtk.Align.START)
        box.append(lbl_d)

        hscroll = Gtk.ScrolledWindow()
        hscroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        hscroll.set_vexpand(True)
        box.append(hscroll)

        self.cmp_grid_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hscroll.set_child(self.cmp_grid_holder)
        return outer

    def _render_comparison_matrix(self):
        self._clear_box(self.cmp_grid_holder)
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.add_css_class("card")
        grid.set_margin_top(4)
        grid.set_margin_bottom(4)
        self.cmp_grid_holder.append(grid)

        headers = [
            t("cmp_col_model"),
            t("cmp_col_compat"),
            t("cmp_col_coding"),
            t("cmp_col_accuracy"),
            t("cmp_col_files"),
            t("cmp_col_vision"),
            t("cmp_col_arabic"),
        ]
        for col, htext in enumerate(headers):
            hl = Gtk.Label(label=htext)
            hl.add_css_class("cmp-header")
            hl.set_halign(Gtk.Align.FILL)
            hl.set_xalign(_text_xalign())
            grid.attach(hl, col, 0, 1, 1)

        is_ar = LANG == "ar"
        for row_idx, model in enumerate(self.catalog.get("models", []), start=1):
            compat = hardware.evaluate_model_compatibility(model, self.hw or {})
            ratings = model.get("ratings", {})
            installed = engine.is_model_installed(model)
            total_dl_gb = float(model.get("size_gb", 0)) + float(model.get("mmproj_size_gb", 0))

            # Col 0: Model name + quick button
            c0 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            c0.add_css_class("cmp-cell")
            ln = Gtk.Label(label=model["name"])
            ln.set_halign(Gtk.Align.START)
            ln.add_css_class("heading")
            c0.append(ln)
            if installed:
                qb = Gtk.Button(label=t("btn_chat_now"))
                qb.add_css_class("suggested-action")
                qb.add_css_class("pill")
                qb.set_halign(Gtk.Align.START)
                qb.connect("clicked", lambda b, m=model: self._open_chat_with_model(m))
                c0.append(qb)
            grid.attach(c0, 0, row_idx, 1, 1)

            # Col 1: Compatibility + Expected speed
            c1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            c1.add_css_class("cmp-cell")
            badge = Gtk.Label(label=compat["label_ar"] if is_ar else compat["label_en"])
            badge.add_css_class(f"compat-{compat['level']}")
            badge.set_halign(Gtk.Align.START)
            c1.append(badge)
            sp = Gtk.Label(label=ratings.get("speed_ar" if is_ar else "speed_en", ""))
            sp.set_halign(Gtk.Align.START)
            sp.add_css_class("caption")
            sp.add_css_class("dim-label")
            c1.append(sp)
            grid.attach(c1, 1, row_idx, 1, 1)

            # Col 2..5
            cells = [
                ratings.get("coding_ar" if is_ar else "coding_en", ""),
                ratings.get("accuracy_ar" if is_ar else "accuracy_en", ""),
                ratings.get("files_ar" if is_ar else "files_en", ""),
                ratings.get("vision_ar" if is_ar else "vision_en", ""),
                f"{ratings.get('arabic_ar' if is_ar else 'arabic_en', '')}\n(~{total_dl_gb:.1f} GB)",
            ]
            for offset, text in enumerate(cells, start=2):
                if offset == 5 and model.get("vision"):
                    c_vis = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                    c_vis.add_css_class("cmp-cell")
                    c_vis.set_valign(Gtk.Align.CENTER)
                    v_lbl = Gtk.Label(label=text)
                    v_lbl.add_css_class("vision-pill")
                    v_lbl.set_halign(Gtk.Align.START)
                    v_lbl.set_wrap(True)
                    v_lbl.set_max_width_chars(22)
                    c_vis.append(v_lbl)
                    grid.attach(c_vis, offset, row_idx, 1, 1)
                else:
                    lbl = Gtk.Label(label=text)
                    lbl.add_css_class("cmp-cell")
                    lbl.set_wrap(True)
                    lbl.set_max_width_chars(24)
                    lbl.set_xalign(_text_xalign())
                    grid.attach(lbl, offset, row_idx, 1, 1)

    # =========================================================================
    # PAGE 3: INTEGRATED LOCAL CHAT VIEW
    # =========================================================================
    def _build_chat_page(self):
        self.chat_stack = Gtk.Stack()
        self.chat_stack.set_vexpand(True)

        # Empty state when no model is installed
        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        empty_box.set_valign(Gtk.Align.CENTER)
        empty_box.set_halign(Gtk.Align.CENTER)
        empty_box.set_margin_start(32)
        empty_box.set_margin_end(32)

        e_ico = Gtk.Image.new_from_icon_name(safe_icon(["folder-download-symbolic", "applications-science-symbolic"]))
        e_ico.set_pixel_size(56)
        e_ico.add_css_class("dim-label")
        empty_box.append(e_ico)

        e_title = Gtk.Label(label=t("chat_no_models_title"))
        e_title.add_css_class("title-2")
        empty_box.append(e_title)

        e_desc = Gtk.Label(label=t("chat_no_models_desc"))
        e_desc.add_css_class("dim-label")
        e_desc.set_wrap(True)
        e_desc.set_justify(Gtk.Justification.CENTER)
        empty_box.append(e_desc)

        btn_go = Gtk.Button(label=t("chat_go_catalog"))
        btn_go.add_css_class("suggested-action")
        btn_go.add_css_class("pill")
        btn_go.set_size_request(200, 44)
        btn_go.connect("clicked", lambda b: self.view_stack.set_visible_child_name("catalog"))
        empty_box.append(btn_go)

        self.chat_stack.add_named(empty_box, "empty")

        # Active Chat Interface
        chat_root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Top control bar (Model selector + server status + New Chat)
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        top_bar.set_margin_top(10)
        top_bar.set_margin_bottom(10)
        top_bar.set_margin_start(16)
        top_bar.set_margin_end(16)
        chat_root.append(top_bar)

        lbl_m = Gtk.Label(label=t("chat_model_label"))
        lbl_m.add_css_class("heading")
        top_bar.append(lbl_m)

        self.chat_model_list = Gtk.StringList()
        self.chat_model_dropdown = Gtk.DropDown(model=self.chat_model_list)
        self.chat_model_dropdown.set_hexpand(True)
        self.chat_model_dropdown.connect("notify::selected", self._on_chat_model_selected)
        top_bar.append(self.chat_model_dropdown)

        self.lbl_server_status = Gtk.Label(label=t("chat_status_idle"))
        self.lbl_server_status.add_css_class("meta-pill")
        top_bar.append(self.lbl_server_status)

        btn_new = Gtk.Button(label=t("chat_new"))
        btn_new.add_css_class("pill")
        btn_new.connect("clicked", lambda b: self._reset_chat_conversation())
        top_bar.append(btn_new)

        chat_root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Messages scroll area
        self.chat_scroll = Gtk.ScrolledWindow()
        self.chat_scroll.set_vexpand(True)
        chat_root.append(self.chat_scroll)

        msg_clamp = Adw.Clamp()
        msg_clamp.set_maximum_size(820)
        self.chat_scroll.set_child(msg_clamp)

        self.chat_messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.chat_messages_box.set_margin_top(16)
        self.chat_messages_box.set_margin_bottom(16)
        self.chat_messages_box.set_margin_start(16)
        self.chat_messages_box.set_margin_end(16)
        msg_clamp.set_child(self.chat_messages_box)

        # Attachment preview strip
        self.attach_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.attach_strip.set_margin_start(16)
        self.attach_strip.set_margin_end(16)
        self.attach_strip.set_margin_bottom(6)
        self.attach_strip.set_visible(False)
        chat_root.append(self.attach_strip)

        chat_root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Bottom Composer Bar
        comp_clamp = Adw.Clamp()
        comp_clamp.set_maximum_size(820)
        chat_root.append(comp_clamp)

        composer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        composer.set_margin_top(10)
        composer.set_margin_bottom(12)
        composer.set_margin_start(16)
        composer.set_margin_end(16)
        comp_clamp.set_child(composer)

        # Attach File button
        self.btn_attach_file = Gtk.Button()
        self.btn_attach_file.set_icon_name(safe_icon(["mail-attachment-symbolic", "document-open-symbolic"]))
        self.btn_attach_file.set_tooltip_text(t("chat_attach_file"))
        self.btn_attach_file.add_css_class("circular")
        self.btn_attach_file.set_valign(Gtk.Align.END)
        self.btn_attach_file.connect("clicked", self._on_attach_file_clicked)
        composer.append(self.btn_attach_file)

        # Attach Image button (Vision models only)
        self.btn_attach_image = Gtk.Button()
        self.btn_attach_image.set_icon_name(safe_icon(["insert-image-symbolic", "camera-photo-symbolic"]))
        self.btn_attach_image.set_tooltip_text(t("chat_attach_image"))
        self.btn_attach_image.add_css_class("circular")
        self.btn_attach_image.set_valign(Gtk.Align.END)
        self.btn_attach_image.connect("clicked", self._on_attach_image_clicked)
        composer.append(self.btn_attach_image)

        # Multi-line message input
        in_scroll = Gtk.ScrolledWindow()
        in_scroll.set_hexpand(True)
        in_scroll.set_min_content_height(44)
        in_scroll.set_max_content_height(130)
        in_scroll.add_css_class("card")
        composer.append(in_scroll)

        self.chat_input_buf = Gtk.TextBuffer()
        self.chat_input_view = Gtk.TextView.new_with_buffer(self.chat_input_buf)
        self.chat_input_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.chat_input_view.set_top_margin(10)
        self.chat_input_view.set_bottom_margin(10)
        self.chat_input_view.set_left_margin(12)
        self.chat_input_view.set_right_margin(12)
        in_scroll.set_child(self.chat_input_view)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_chat_key_pressed)
        self.chat_input_view.add_controller(key_ctrl)

        # Send / Stop button
        self.btn_chat_send = Gtk.Button(label=t("chat_send"))
        self.btn_chat_send.add_css_class("suggested-action")
        self.btn_chat_send.add_css_class("pill")
        self.btn_chat_send.set_valign(Gtk.Align.END)
        self.btn_chat_send.set_size_request(96, 44)
        self.btn_chat_send.connect("clicked", self._on_send_or_stop_clicked)
        composer.append(self.btn_chat_send)

        self.chat_stack.add_named(chat_root, "chat")
        self._reset_chat_conversation()
        return self.chat_stack

    def _on_view_tab_changed(self, stack, _pspec):
        if stack.get_visible_child_name() == "chat" and self.current_chat_model:
            self._ensure_server_running_async(self.current_chat_model)

    def _refresh_chat_model_selector(self, start_server=None):
        if start_server is None:
            start_server = (self.view_stack.get_visible_child_name() == "chat")

        self.installed_models = [m for m in self.catalog.get("models", []) if engine.is_model_installed(m)]
        last_id = self.settings.get("last_model_id", "")
        if self.current_chat_model:
            last_id = self.current_chat_model["id"]

        # Rebuild StringList safely under re-entrancy guard
        target_idx = 0
        self._updating_model_dropdown = True
        try:
            n = self.chat_model_list.get_n_items()
            if n > 0:
                self.chat_model_list.splice(0, n, [])
            for m in self.installed_models:
                self.chat_model_list.append(m["name"])

            if not self.installed_models:
                self.current_chat_model = None
                self._reset_chat_conversation()
                self._set_server_status(t("chat_status_idle"), "meta-pill")
                self.chat_stack.set_visible_child_name("empty")
                return

            self.chat_stack.set_visible_child_name("chat")
            for i, m in enumerate(self.installed_models):
                if m["id"] == last_id:
                    target_idx = i
                    break
            self.chat_model_dropdown.set_selected(target_idx)
        finally:
            self._updating_model_dropdown = False

        self._select_chat_model(self.installed_models[target_idx], start_server=start_server)

    def _open_chat_with_model(self, model):
        self._refresh_chat_model_selector(start_server=False)
        selected_model = None
        self._updating_model_dropdown = True
        try:
            for i, m in enumerate(self.installed_models):
                if m["id"] == model["id"]:
                    self.chat_model_dropdown.set_selected(i)
                    selected_model = m
                    break
        finally:
            self._updating_model_dropdown = False

        if selected_model is not None:
            self._select_chat_model(selected_model, start_server=True)
        self.view_stack.set_visible_child_name("chat")

    def _on_chat_model_selected(self, dropdown, _pspec):
        if getattr(self, "_updating_model_dropdown", False):
            return
        idx = dropdown.get_selected()
        if 0 <= idx < len(self.installed_models):
            self._select_chat_model(self.installed_models[idx], start_server=True)

    def _select_chat_model(self, model, start_server=True):
        prev_id = self.current_chat_model["id"] if self.current_chat_model else None
        if self.chat_streaming and prev_id != model["id"]:
            self._cancel_active_chat_stream(bump_generation=True)
        self.current_chat_model = model
        self.settings["last_model_id"] = model["id"]
        engine.save_settings(self.settings)

        # Toggle Vision button based on model support
        supports_vision = bool(model.get("vision"))
        self.btn_attach_image.set_sensitive(supports_vision)
        self.btn_attach_image.set_tooltip_text(
            t("chat_attach_image") if supports_vision else t("chat_vision_only_tip")
        )
        if not supports_vision and self.attached_image:
            self.attached_image = None
            self._render_attach_strip()

        # Start local llama-server for selected model only when in chat or explicitly selected
        if start_server:
            self._ensure_server_running_async(model)

    def _set_server_status(self, text, style_class):
        def _upd():
            if getattr(self, "_destroyed", False):
                return False
            for cls in ("meta-pill", "chat-status-ready", "chat-status-busy", "compat-too_heavy"):
                self.lbl_server_status.remove_css_class(cls)
            self.lbl_server_status.add_css_class(style_class)
            self.lbl_server_status.set_text(text)
            return False
        GLib.idle_add(_upd)

    def _ensure_server_running_async(self, model):
        if self.server.is_running() and self.server.active_model_id == model["id"]:
            self._set_server_status(t("chat_status_ready"), "chat-status-ready")
            return

        self._set_server_status(t("chat_status_loading"), "chat-status-busy")

        def _worker():
            try:
                self.server.start(model, self.hw or {})
                self._set_server_status(t("chat_status_ready"), "chat-status-ready")
            except engine.ServerSupersededError:
                pass
            except Exception as exc:
                err_msg = t("chat_server_err", err=str(exc))
                self._set_server_status(t("chat_status_err"), "compat-too_heavy")
                def _show_toast(msg=err_msg):
                    if getattr(self, "_destroyed", False):
                        return False
                    self.toast_overlay.add_toast(Adw.Toast.new(msg))
                    return False
                GLib.idle_add(_show_toast)

        threading.Thread(target=_worker, daemon=True).start()

    def _cancel_active_chat_stream(self, bump_generation=True):
        if bump_generation:
            self.chat_generation += 1
        if self.chat_cancel_event:
            self.chat_cancel_event.set()
        self.server.cancel_active_streams()
        self.chat_streaming = False
        if hasattr(self, "btn_chat_send"):
            self.btn_chat_send.set_label(t("chat_send"))
            self.btn_chat_send.remove_css_class("destructive-action")
            self.btn_chat_send.add_css_class("suggested-action")

    def _reset_chat_conversation(self):
        self._cancel_active_chat_stream(bump_generation=True)
        self.chat_history = [{"role": "system", "content": t("system_prompt")}]
        self.attached_file = None
        self.attached_image = None
        self._render_attach_strip()
        self._clear_box(self.chat_messages_box)
        self._add_chat_bubble("assistant", t("chat_welcome_msg"))

    def _scroll_chat_bottom(self):
        if getattr(self, "_destroyed", False) or self._scroll_idle_id is not None:
            return
        def _do():
            self._scroll_idle_id = None
            if getattr(self, "_destroyed", False):
                return False
            adj = self.chat_scroll.get_vadjustment()
            adj.set_value(max(0.0, adj.get_upper() - adj.get_page_size()))
            return False
        self._scroll_idle_id = GLib.idle_add(_do)

    def _populate_rich_text_box(self, container, text):
        """Render message text with crisp fenced monospace code blocks, updating in-place when possible."""
        parts = re.split(r"```(?:[a-zA-Z0-9_+-]*)[ \t]*\r?\n?(.*?)```", text, flags=re.DOTALL)
        items = []
        for idx, part in enumerate(parts):
            chunk = part.strip("\n")
            if not chunk and len(parts) > 1:
                continue
            items.append(("code" if idx % 2 == 1 else "text", chunk))

        existing = []
        child = container.get_first_child()
        while child is not None:
            existing.append(child)
            child = child.get_next_sibling()

        if len(existing) == len(items) and all(getattr(w, "_sadeem_kind", None) == kind for w, (kind, _c) in zip(existing, items)):
            xalign = _text_xalign()
            for w, (kind, chunk) in zip(existing, items):
                if w.get_text() != chunk:
                    w.set_text(chunk)
                if kind == "text" and w.get_xalign() != xalign:
                    w.set_xalign(xalign)
            return

        self._clear_box(container)
        xalign = _text_xalign()
        for kind, chunk in items:
            lbl = Gtk.Label(label=chunk)
            lbl.set_selectable(True)
            lbl.set_wrap(True)
            lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            lbl._sadeem_kind = kind
            if kind == "code":
                lbl.set_xalign(0.0)
                lbl.set_direction(Gtk.TextDirection.LTR)
                lbl.add_css_class("chat-code-block")
            else:
                lbl.set_xalign(xalign)
            container.append(lbl)

    def _add_chat_bubble(self, role, text, note=""):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        row.set_hexpand(True)

        bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bubble.set_size_request(120, -1)
        if role == "user":
            row.set_halign(Gtk.Align.END)
            bubble.add_css_class("chat-bubble-user")
        else:
            row.set_halign(Gtk.Align.START)
            bubble.add_css_class("chat-bubble-ai")

        hdr = Gtk.Label(label=t("chat_you") if role == "user" else t("chat_ai"))
        hdr.set_halign(Gtk.Align.START)
        hdr.add_css_class("caption")
        hdr.add_css_class("heading")
        bubble.append(hdr)

        if note:
            n_lbl = Gtk.Label(label=note)
            n_lbl.set_halign(Gtk.Align.START)
            n_lbl.add_css_class("caption")
            bubble.append(n_lbl)

        body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._populate_rich_text_box(body_box, text)
        bubble.append(body_box)

        row.append(bubble)
        self.chat_messages_box.append(row)
        self._scroll_chat_bottom()
        return body_box

    def _render_attach_strip(self):
        self._clear_box(self.attach_strip)
        has_any = False
        if self.attached_file:
            has_any = True
            chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            chip.add_css_class("chat-chip")
            chip.append(Gtk.Label(label=t("chat_file_attached", name=self.attached_file["name"])))
            rm = Gtk.Button(label="×")
            rm.add_css_class("flat")
            rm.connect("clicked", self._clear_attached_file)
            chip.append(rm)
            self.attach_strip.append(chip)

        if self.attached_image:
            has_any = True
            chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            chip.add_css_class("chat-chip")
            chip.append(Gtk.Label(label=t("chat_image_attached", name=self.attached_image["name"])))
            rm = Gtk.Button(label="×")
            rm.add_css_class("flat")
            rm.connect("clicked", self._clear_attached_image)
            chip.append(rm)
            self.attach_strip.append(chip)

        self.attach_strip.set_visible(has_any)

    def _clear_attached_file(self, *_a):
        self.attached_file = None
        self._render_attach_strip()

    def _clear_attached_image(self, *_a):
        self.attached_image = None
        self._render_attach_strip()

    def _on_attach_file_clicked(self, *_a):
        dlg = Gtk.FileDialog()
        dlg.set_title(t("chat_attach_file"))
        flt = Gtk.FileFilter()
        flt.set_name(t("attach_filter_docs"))
        for pat in ("*.pdf", "*.txt", "*.md", "*.py", "*.json", "*.csv", "*.log", "*.yml", "*.yaml", "*.sh"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dlg.set_filters(store)

        def _on_open(dialog, res):
            try:
                gfile = dialog.open_finish(res)
                if not gfile:
                    return
                fpath = gfile.get_path()
                if not fpath:
                    raise RuntimeError("Selected file has no accessible local path.")
            except GLib.Error:
                return
            except Exception as exc:
                self.toast_overlay.add_toast(Adw.Toast.new(t("chat_file_err", err=str(exc))))
                return

            ctx_tokens = engine.get_effective_context_size(self.current_chat_model, self.hw)
            doc_max_chars = min(16000, max(4000, int(ctx_tokens * 1.5)))
            self.btn_attach_file.set_sensitive(False)

            def _apply(name=None, extracted=None, err=None):
                if getattr(self, "_destroyed", False):
                    return False
                self.btn_attach_file.set_sensitive(True)
                if err is not None:
                    self.toast_overlay.add_toast(Adw.Toast.new(t("chat_file_err", err=err)))
                else:
                    self.attached_file = {"name": name, "text": extracted}
                    self._render_attach_strip()
                return False

            def _worker():
                try:
                    extracted = engine.extract_document_text(fpath, max_chars=doc_max_chars)
                    GLib.idle_add(_apply, os.path.basename(fpath), extracted, None)
                except Exception as exc:
                    GLib.idle_add(_apply, None, None, str(exc))

            threading.Thread(target=_worker, daemon=True).start()

        dlg.open(self, None, _on_open)

    def _on_attach_image_clicked(self, *_a):
        dlg = Gtk.FileDialog()
        dlg.set_title(t("chat_attach_image"))
        flt = Gtk.FileFilter()
        flt.set_name(t("attach_filter_imgs"))
        for pat in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dlg.set_filters(store)

        def _on_open(dialog, res):
            try:
                gfile = dialog.open_finish(res)
                if not gfile:
                    return
                fpath = gfile.get_path()
                if not fpath:
                    raise RuntimeError("Selected image has no accessible local path.")
            except GLib.Error:
                return
            except Exception as exc:
                self.toast_overlay.add_toast(Adw.Toast.new(t("chat_file_err", err=str(exc))))
                return

            self.btn_attach_image.set_sensitive(False)

            def _apply(name=None, uri=None, err=None):
                if getattr(self, "_destroyed", False):
                    return False
                supports_vision = bool(self.current_chat_model and self.current_chat_model.get("vision"))
                self.btn_attach_image.set_sensitive(supports_vision)
                if err is not None:
                    self.toast_overlay.add_toast(Adw.Toast.new(t("chat_file_err", err=err)))
                elif supports_vision:
                    self.attached_image = {"name": name, "data_uri": uri}
                    self._render_attach_strip()
                return False

            def _worker():
                try:
                    uri = engine.encode_image_data_uri(fpath)
                    GLib.idle_add(_apply, os.path.basename(fpath), uri, None)
                except Exception as exc:
                    GLib.idle_add(_apply, None, None, str(exc))

            threading.Thread(target=_worker, daemon=True).start()

        dlg.open(self, None, _on_open)

    def _on_chat_key_pressed(self, _ctrl, keyval, _keycode, state):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if not (state & Gdk.ModifierType.SHIFT_MASK):
                self._on_send_or_stop_clicked()
                return True
        return False

    def _on_send_or_stop_clicked(self, *_a):
        if self.chat_streaming:
            self._cancel_active_chat_stream(bump_generation=False)
            return

        if not self.current_chat_model:
            return

        start, end = self.chat_input_buf.get_bounds()
        user_text = self.chat_input_buf.get_text(start, end, False).strip()
        if not user_text and not self.attached_file and not self.attached_image:
            return

        self.chat_input_buf.set_text("")

        # Build message payload (handling attached file + optional Vision image)
        notes = []
        prompt_text = user_text
        if self.attached_file:
            notes.append(t("chat_file_attached", name=self.attached_file["name"]))
            file_block = f"\n\n--- [{self.attached_file['name']}] ---\n{self.attached_file['text']}\n---"
            prompt_text = (prompt_text or t("chat_analyze_file_prompt")) + file_block

        img_data_uri = None
        if self.attached_image and self.current_chat_model.get("vision"):
            notes.append(t("chat_image_attached", name=self.attached_image["name"]))
            img_data_uri = self.attached_image["data_uri"]
            if not prompt_text:
                prompt_text = t("chat_analyze_image_prompt")

        self.attached_file = None
        self.attached_image = None
        self._render_attach_strip()

        self._add_chat_bubble("user", user_text or prompt_text[:120], note="  •  ".join(notes))

        if img_data_uri:
            user_msg = {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image_url", "image_url": {"url": img_data_uri}},
                ],
            }
        else:
            user_msg = {"role": "user", "content": prompt_text}

        self.chat_history.append(user_msg)
        ai_body_box = self._add_chat_bubble("assistant", "…")

        self.chat_generation += 1
        gen = self.chat_generation
        cancel_ev = threading.Event()
        self.chat_streaming = True
        self.chat_cancel_event = cancel_ev
        self.btn_chat_send.set_label(t("chat_stop"))
        self.btn_chat_send.remove_css_class("suggested-action")
        self.btn_chat_send.add_css_class("destructive-action")

        model = self.current_chat_model
        ctx_tokens = engine.get_effective_context_size(model, self.hw)
        messages_snapshot = engine.trim_messages_for_context(self.chat_history, ctx_tokens)
        stream_buf = []
        last_ui_upd = [0.0]

        def _worker():
            try:
                if not (self.server.is_running() and self.server.active_model_id == model["id"]):
                    self._set_server_status(t("chat_status_loading"), "chat-status-busy")
                    self.server.start(model, self.hw or {})
                    self._set_server_status(t("chat_status_ready"), "chat-status-ready")

                if cancel_ev.is_set() or gen != self.chat_generation:
                    GLib.idle_add(self._on_chat_stream_done, gen, ai_body_box, "".join(stream_buf), "", True)
                    return

                import time as _time

                def _on_tok(piece):
                    if cancel_ev.is_set() or gen != self.chat_generation:
                        return
                    stream_buf.append(piece)
                    now = _time.monotonic()
                    if now - last_ui_upd[0] >= 0.06:
                        last_ui_upd[0] = now
                        cur_txt = "".join(stream_buf)
                        GLib.idle_add(self._update_streaming_bubble, gen, ai_body_box, cur_txt)

                full_reply = self.server.stream_chat(
                    messages_snapshot, on_token=_on_tok, cancel_event=cancel_ev
                )
                GLib.idle_add(self._on_chat_stream_done, gen, ai_body_box, full_reply, "", cancel_ev.is_set())
            except engine.ServerSupersededError:
                GLib.idle_add(self._on_chat_stream_done, gen, ai_body_box, "".join(stream_buf), "", True)
            except Exception as exc:
                err_str = "" if cancel_ev.is_set() else str(exc)
                GLib.idle_add(self._on_chat_stream_done, gen, ai_body_box, "".join(stream_buf), err_str, cancel_ev.is_set())

        threading.Thread(target=_worker, daemon=True).start()

    def _update_streaming_bubble(self, gen, body_box, text):
        if getattr(self, "_destroyed", False) or gen != self.chat_generation:
            return False
        self._populate_rich_text_box(body_box, text)
        self._scroll_chat_bottom()
        return False

    def _on_chat_stream_done(self, gen, body_box, reply_text, err, cancelled=False):
        if getattr(self, "_destroyed", False) or gen != self.chat_generation:
            return False
        self.chat_streaming = False
        self.btn_chat_send.set_label(t("chat_send"))
        self.btn_chat_send.remove_css_class("destructive-action")
        self.btn_chat_send.add_css_class("suggested-action")

        if err:
            final_txt = reply_text or t("chat_stream_err", err=err)
            self._populate_rich_text_box(body_box, final_txt)
            self.toast_overlay.add_toast(Adw.Toast.new(t("chat_stream_err", err=err)))
        elif cancelled and not reply_text.strip():
            self._populate_rich_text_box(body_box, t("dl_cancelled"))
        else:
            final_txt = reply_text.strip() or "—"
            self._populate_rich_text_box(body_box, final_txt)
            self.chat_history.append({"role": "assistant", "content": final_txt})
        self._scroll_chat_bottom()
        return False


class SadeemAIManagerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None

    def do_activate(self):
        if LANG == "ar":
            Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)
        else:
            Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)

        if not self.window:
            self.window = SadeemAIManagerWindow(self)
        self.window.present()


def main():
    GLib.set_prgname(APP_ID)
    app = SadeemAIManagerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
