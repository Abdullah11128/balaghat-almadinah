"""الهوية البصرية: مستوحاة من لوحات الشوارع السعودية (لوحة زرقاء، وعلامة قف، وخط المسار).

الألوان كلها متغيرات لها قيمة نهارية وقيمة ليلية. المقاسات بوحدة rem، فيكفي تغيير حجم خط الصفحة لتكبيرها.
"""
from __future__ import annotations

FONTS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" media="print" onload="this.media='all'"
 href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap">
"""

# يطبّق المظهر وحجم الخط من ملف تعريف الارتباط قبل ظهور الصفحة، ويمنع Gradio من الرجوع إلى مظهر الجهاز.
# المسار هو اسم البوابة، فلا يغيّر حساب المواطن مظهر بوابة الموظف في المتصفح نفسه.
_UI_SCRIPT = """
<script>
(function () {
  var root = document.documentElement, portal = "/" + location.pathname.split("/")[1], night = matchMedia("(prefers-color-scheme: dark)");
  var ui = ((document.cookie.match(/(?:^|; )blg_ui=([a-z.]+)/) || [])[1] || "auto.normal").split(".");
  function apply() {
    var dark = ui[0] === "dark" || (ui[0] !== "light" && night.matches);
    root.lang = "__LANG__"; root.dir = "__DIR__"; root.dataset.font = ui[1] || "normal"; root.style.colorScheme = dark ? "dark" : "light";
    if (document.body && document.body.classList.contains("dark") !== dark) document.body.classList.toggle("dark", dark);
  }
  window.blgUi = function (theme, font) {
    ui = [theme, font];
    document.cookie = "blg_ui=" + theme + "." + font + "; path=" + portal + "; max-age=31536000; samesite=lax";
    apply();
  };
  // عبارات Gradio الجاهزة (مثل رفع صورة) تتبع لغة المتصفح، فنجعلها تتبع لغة الحساب
  try { Object.defineProperty(navigator, "language", { get: function () { return "__LANG__"; } }); } catch (e) {}
  apply();
  night.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", function () {
    apply();
    new MutationObserver(apply).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  });
})();
</script>
"""


def direction(lang: str) -> str:
    return "ltr" if lang == "en" else "rtl"


def head(lang: str) -> str:
    return FONTS + _UI_SCRIPT.replace("__LANG__", lang).replace("__DIR__", direction(lang))


TOKENS = """
:root, .gradio-container {
  --sign: #0b5394; --sign-deep: #083d6e; --sign-ink: #0b5394; --sign-soft: #e4eef7; --sign-soft-ink: #083d6e; --sign-line: #b4cfe6;
  --lane: #f2b705; --ink: #23282d; --ink-2: #566069; --road: #23282d;
  --concrete: #f0f2f3; --paper: #ffffff; --well: #f6f7f8; --line: #d5dade; --chip: #e9edf0; --mark: #ffe9a6;
  --stop: #b3261e; --stop-fill: #b3261e; --stop-soft: #fbe9e7; --stop-line: #e5b0ab;
  --go: #1b6e3c; --go-fill: #1b6e3c; --go-soft: #e5f3ea; --go-line: #a9d3b7;
  --warn: #7d4e00; --warn-soft: #fdf2d5; --warn-line: #ecd08a;
  --blg-font: "IBM Plex Sans Arabic", "Segoe UI", "SF Arabic", "Noto Sans Arabic", Tahoma, "DejaVu Sans", sans-serif;
}
.dark, .dark .gradio-container {
  --sign: #1663a8; --sign-deep: #1f74bf; --sign-ink: #86bff0; --sign-soft: #17324a; --sign-soft-ink: #c3def6; --sign-line: #2b567b;
  --lane: #f2b705; --ink: #e9edf0; --ink-2: #a8b2bb; --road: #0c0f12;
  --concrete: #14181c; --paper: #1d2329; --well: #262d34; --line: #37414a; --chip: #2e363e; --mark: #5f4a0c;
  --stop: #f5aaa3; --stop-fill: #c23a31; --stop-soft: #43211e; --stop-line: #7a3a35;
  --go: #8fd8aa; --go-fill: #24804a; --go-soft: #193525; --go-line: #2f6344;
  --warn: #f3cb6b; --warn-soft: #3b3014; --warn-line: #6e5a25;
}
html[data-font=small] { font-size: 14.5px; } html[data-font=normal] { font-size: 16px; }
html[data-font=large] { font-size: 18.5px; } html[data-font=xlarge] { font-size: 21px; }
"""

# مقاسات نصوص Gradio بالبكسل، فتُربط هنا بحجم خط الصفحة
_GRADIO_TEXT = ":root { " + " ".join(f"--text-{k}: {v / 16:.4g}rem;" for k, v in
                                     {"xxs": 10, "xs": 11, "sm": 13, "md": 15, "lg": 16, "xl": 22, "xxl": 26}.items()) + " }\n"

_CONTAINER = """
.gradio-container {
  direction: __DIR__; text-align: start; width: 100% !important; max-width: 1320px !important; margin: 0 auto !important;
  font-family: var(--blg-font) !important; background: var(--concrete) !important; color: var(--ink);
  --body-background-fill: var(--concrete); --body-text-color: var(--ink); --body-text-color-subdued: var(--ink-2);
  --block-background-fill: var(--paper); --block-info-text-color: var(--ink-2); --background-fill-primary: var(--paper); --background-fill-secondary: var(--well);
  --input-background-fill: var(--paper); --input-border-color: var(--line); --input-placeholder-color: var(--ink-2);
  --block-label-background-fill: var(--paper); --panel-background-fill: var(--well);
  --block-border-color: var(--line); --border-color-primary: var(--line); --block-label-text-color: var(--ink-2);
  --block-title-text-color: var(--ink); --color-accent: var(--sign); --color-accent-soft: var(--sign-soft);
  --button-primary-background-fill: var(--sign); --button-primary-background-fill-hover: var(--sign-deep);
  --button-primary-text-color: #fff; --button-primary-border-color: var(--sign);
  --button-secondary-background-fill: var(--chip); --button-secondary-text-color: var(--ink);
  --slider-color: var(--sign); --link-text-color: var(--sign-ink); --font: var(--blg-font);
}
body, gradio-app { background: var(--concrete) !important; }
.gradio-container button, .gradio-container input, .gradio-container textarea, .gradio-container select { font-family: var(--blg-font) !important; }
/* يكتب Gradio dir=ltr على كل مكوّن، فنعيده إلى اتجاه اللغة. البريد وكلمة المرور والأرقام تبقى من اليسار. */
.gradio-container .block[dir], .gradio-container .block span[dir], .gradio-container .block textarea, .gradio-container .block input[type=text] { direction: __DIR__; text-align: start; }
.gradio-container .block input[type=email], .gradio-container .block input[type=password] { direction: ltr; text-align: left; }
.gradio-container .block label > input[type=radio] + span, .gradio-container .block label > input[type=checkbox] + span { margin: 0; margin-inline-start: 8px; }
/* سهم القائمة في آخر الحقل لا فوق النص */
.gradio-container .block .icon-wrap { right: auto; left: auto; inset-inline-end: 12px; }
.gradio-container button:focus-visible, .gradio-container summary:focus-visible, .gradio-container a:focus-visible { outline: 3px solid var(--lane); outline-offset: 2px; }
.gradio-container button[role=tab] { font-size: 1rem; }
.gradio-container button[role=tab][aria-selected=true] { color: var(--sign-ink); font-weight: 700; }
footer { display: none !important; }
"""

BASE = """
.blg { direction: __DIR__; text-align: start; font-family: var(--blg-font); color: var(--ink); font-size: 0.98rem; line-height: 1.75; }
.blg * { box-sizing: border-box; }
.blg .ltr { direction: ltr; unicode-bidi: isolate; display: inline-block; }
.blg .muted { color: var(--ink-2); }
.blg .small { font-size: 0.87rem; }
.blg .h { font-size: 1.12rem; font-weight: 700; margin: 0 0 8px; line-height: 1.5; color: var(--ink); }
.blg .sheet { background: var(--paper); border: 1px solid var(--line); border-radius: 6px; padding: 18px 20px; margin: 0 0 12px; }
.blg .two { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; align-items: start; }
.blg .two.wide { grid-template-columns: repeat(auto-fit, minmax(min(100%, 440px), 1fr)); } .blg .two > * { min-width: 0; }
.blg .two > .sheet { margin: 0; height: 100%; }
.blg ul.plain { list-style: none; margin: 0; padding: 0; }
.blg ul.plain li { padding: 3px 0; margin: 0; }
.blg code, .blg pre { direction: ltr; text-align: left; background: var(--well); color: var(--ink); border-radius: 4px; font-family: Consolas, Menlo, monospace; }
.blg code { padding: 1px 6px; font-size: 0.88em; unicode-bidi: isolate; }
.blg pre { padding: 10px 12px; overflow-x: auto; margin: 6px 0; font-size: 0.88rem; }
.blg a { color: var(--sign-ink); }

/* اللوحة */
.blg .plate { background: var(--sign); color: #fff; border-radius: 10px; padding: 18px 26px; position: relative; }
.blg .plate::before { content: ""; position: absolute; inset: 6px; border: 2px solid #fff; border-radius: 6px; pointer-events: none; }
.blg .plate .ar { font-size: 1.75rem; font-weight: 700; line-height: 1.4; color: #fff; }
.blg .plate .en { font-size: 1rem; color: #fff; }
.blg .plate.staff { background: var(--road); } .blg .plate.staff::before { border-color: var(--lane); }
.blg .masthead { display: flex; flex-wrap: wrap; gap: 14px 28px; align-items: center; margin: 6px 0 4px; }
.blg .masthead .plate { min-width: 290px; }
.blg .masthead .about { flex: 1; min-width: 220px; }
.blg .masthead .hi { font-size: 1.2rem; font-weight: 700; line-height: 1.5; }
.blg .chip { display: inline-flex; gap: 6px; align-items: center; border-radius: 4px; padding: 2px 10px; font-size: 0.88rem; font-weight: 600; background: var(--chip); color: var(--ink); white-space: nowrap; }
.blg .chip.go { background: var(--go-soft); color: var(--go); } .blg .chip.stop { background: var(--stop-soft); color: var(--stop); }
.blg .chip.warn { background: var(--warn-soft); color: var(--warn); } .blg .chip.sign { background: var(--sign-soft); color: var(--sign-soft-ink); }
.blg .chips { display: flex; flex-wrap: wrap; gap: 6px; }

/* التنبيهات */
.blg .notice { border-radius: 6px; padding: 12px 16px; margin: 0 0 12px; border: 1px solid var(--line); background: var(--paper); }
.blg .notice.stop { background: var(--stop-soft); border-color: var(--stop-line); } .blg .notice.warn { background: var(--warn-soft); border-color: var(--warn-line); }
.blg .notice.go { background: var(--go-soft); border-color: var(--go-line); } .blg .notice.info { background: var(--sign-soft); border-color: var(--sign-line); }
.blg .notice .t { font-weight: 700; }
.blg .wait { display: flex; gap: 14px; align-items: center; }
.blg .wait i { width: 54px; height: 6px; border-radius: 3px; background: repeating-linear-gradient(90deg, var(--sign-ink) 0 12px, transparent 12px 21px); animation: blg-lane .8s linear infinite; }
@keyframes blg-lane { to { background-position: 21px 0; } }
@media (prefers-reduced-motion: reduce) { .blg .wait i { animation: none; } }
"""

_CITIZEN = """
/* بلاغات المواطن: خط مسار من أربع محطات */
.blg .case { background: var(--paper); border: 1px solid var(--line); border-radius: 10px; margin: 0 0 12px; padding: 0; }
.blg .case > summary { list-style: none; cursor: pointer; padding: 16px 20px; color: var(--ink); font-weight: 400; display: grid; gap: 8px; }
.blg .case > summary::-webkit-details-marker { display: none; }
.blg .case .line1 { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; justify-content: space-between; }
.blg .case .said1 { overflow-wrap: anywhere; }
.blg .case .more { padding: 4px 20px 16px; border-top: 1px solid var(--line); }
.blg .lane { display: grid; grid-template-columns: repeat(4, 1fr); margin: 4px 0 0; padding: 0; list-style: none; }
.blg .lane li { position: relative; padding: 20px 4px 0 0; padding-inline: 0 8px; margin: 0; font-size: 0.87rem; color: var(--ink-2); line-height: 1.5; }
.blg .lane li::before { content: ""; position: absolute; top: 5px; inset-inline: 0; height: 4px; background: repeating-linear-gradient(90deg, var(--line) 0 12px, transparent 12px 20px); }
.blg .lane li.done::before { background: var(--go-fill); }
.blg .lane li:last-child::before { display: none; }
.blg .lane li::after { content: ""; position: absolute; top: 0; inset-inline-start: 0; width: 14px; height: 14px; border-radius: 50%; background: var(--paper); border: 3px solid var(--line); }
.blg .lane li.done::after { background: var(--go-fill); border-color: var(--go-fill); }
.blg .lane li.now::after { background: var(--lane); border-color: var(--lane); }
.blg .lane li.now { color: var(--ink); font-weight: 700; } .blg .lane li.done { color: var(--ink); }
.blg .reply { background: var(--sign-soft); border-radius: 6px; padding: 10px 14px; margin: 8px 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.blg .checks { list-style: none; margin: 0; padding: 0; } .blg .checks li { display: flex; gap: 10px; align-items: baseline; padding: 5px 0; margin: 0; }
.blg .checks b { width: 1.4em; text-align: center; color: var(--ink-2); } .blg .checks .ok b { color: var(--go); }
.blg .bell { border-bottom: 1px solid var(--line); padding: 8px 0; } .blg .bell:last-child { border-bottom: 0; }
.blg .bell.new .t { font-weight: 700; } .blg .bell.new .t::before { content: ""; display: inline-block; width: 9px; height: 9px; border-radius: 50%; background: var(--lane); margin-inline-end: 8px; }
"""

_STAFF = """
/* الحكم ومسار القرار */
.blg .verdict { display: grid; grid-template-columns: minmax(260px, 1.25fr) 1fr 1fr; gap: 12px; margin: 0 0 12px; }
.blg .verdict .cell { background: var(--paper); border: 1px solid var(--line); border-radius: 10px; padding: 14px 18px; border-inline-start-width: 6px; }
.blg .verdict .cell .v { font-size: 1.4rem; font-weight: 700; line-height: 1.5; }
.blg .cell.stop { border-inline-start-color: var(--stop-fill); } .blg .cell.stop .v { color: var(--stop); }
.blg .cell.go { border-inline-start-color: var(--go-fill); } .blg .cell.go .v { color: var(--go); }
.blg .cell.warn { border-inline-start-color: var(--lane); } .blg .cell.warn .v { color: var(--warn); }
.blg .road { position: relative; padding-block: 4px; padding-inline: 62px 0; }
.blg .road::before { content: ""; position: absolute; top: 0; bottom: 0; inset-inline-start: 0; width: 46px; border-radius: 6px; background: var(--road); }
.blg .road::after { content: ""; position: absolute; top: 8px; bottom: 8px; inset-inline-start: 21px; width: 4px; background: repeating-linear-gradient(180deg, #fff 0 14px, transparent 14px 26px); opacity: .55; }
.blg .gate { position: relative; padding: 8px 0; min-height: 50px; border-bottom: 1px solid var(--line); }
.blg .gate:last-child { border-bottom: 0; }
.blg .gate .mark { position: absolute; inset-inline-start: -55px; top: 11px; width: 32px; height: 32px; display: grid; place-items: center; color: #fff; font-weight: 700; z-index: 1; line-height: 1; }
.blg .gate .mark.ok { background: var(--go-fill); border-radius: 50%; border: 2px solid #fff; }
.blg .gate .mark.no { background: #fff; clip-path: polygon(30% 0, 70% 0, 100% 30%, 100% 70%, 70% 100%, 30% 100%, 0 70%, 0 30%); width: 36px; height: 36px; inset-inline-start: -57px; top: 9px; }
.blg .gate .mark.no span { width: 32px; height: 32px; display: grid; place-items: center; background: var(--stop-fill); clip-path: inherit; font-size: .7rem; color: #fff; }
.blg .gate .n { font-weight: 600; } .blg .gate.no .n { color: var(--stop); }
.blg .gate .d { color: var(--ink-2); font-size: 0.9rem; line-height: 1.6; }
.blg blockquote.said { margin: 0 0 10px; padding: 10px 14px; background: var(--well); border: 0; border-radius: 6px; font-style: normal; color: var(--ink); overflow-wrap: anywhere; }
.blg mark { background: var(--mark); color: inherit; padding: 1px 2px; border-radius: 3px; }

/* العدادات */
.blg .meter { margin: 8px 0 12px; } .blg .meter .top { display: flex; justify-content: space-between; gap: 10px; }
.blg .meter .track { position: relative; height: 10px; background: var(--sign-soft); border-radius: 5px; margin-top: 4px; }
.blg .meter .fill { position: absolute; inset-block: 0; inset-inline-start: 0; background: var(--sign-ink); border-radius: 5px; }
.blg .meter .tick { position: absolute; top: -4px; bottom: -4px; width: 3px; background: var(--ink); box-shadow: 0 0 0 1px var(--paper); }
.blg details { margin-top: 8px; } .blg summary { cursor: pointer; color: var(--sign-ink); font-weight: 600; }

/* اللوحات الإحصائية */
.blg .figures { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); background: var(--paper); border: 1px solid var(--line); border-radius: 6px; margin: 0 0 12px; }
.blg .figures > div { padding: 14px 18px; border-inline-start: 1px solid var(--line); } .blg .figures > div:first-child { border-inline-start: 0; }
.blg .figures .num { font-size: 1.9rem; font-weight: 700; line-height: 1.35; font-variant-numeric: lining-nums; }
.blg .bars { display: grid; grid-template-columns: max-content 1fr; gap: 8px 14px; align-items: center; }
.blg .bars .b { display: flex; align-items: center; gap: 8px; }
.blg .bars .b i { display: block; height: 16px; background: var(--sign-ink); border-start-end-radius: 4px; border-end-end-radius: 4px; min-width: 2px; }
.blg .scroll { overflow-x: auto; }
.blg table.data { width: 100%; border-collapse: collapse; margin: 0; font-size: 0.92rem; background: var(--paper); border: 0 !important; }
.blg table.data tr, .blg table.matrix tr { border: 0 !important; }
.blg table.data th, .blg table.data td { text-align: start; padding: 8px 10px; border: 0; border-bottom: 1px solid var(--line); vertical-align: top; color: var(--ink); background: none; }
.blg table.data th { font-weight: 600; color: var(--ink-2); white-space: nowrap; }
.blg table.data td.num, .blg table.data th.num { text-align: center; font-variant-numeric: tabular-nums; }
.blg table.data tr.hit td { background: var(--warn-soft); font-weight: 600; } .blg table.data tr.off td { opacity: .6; }
.blg table.data td.txt { min-width: 260px; max-width: 460px; }
.blg table.matrix { border-collapse: separate; border-spacing: 2px; border: 0 !important; margin: 0; font-size: 0.88rem; }
.blg table.matrix th { font-weight: 500; color: var(--ink-2); padding: 4px 8px; text-align: start; border: 0; background: none; }
.blg table.matrix thead th { text-align: center; max-width: 92px; line-height: 1.35; vertical-align: bottom; }
.blg table.matrix td { width: 62px; height: 40px; text-align: center; border: 0; border-radius: 3px; font-variant-numeric: tabular-nums; }
.blg svg text { font-family: var(--blg-font); fill: var(--ink-2); font-size: 12px; }
.blg .photos { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
.blg .photos figure { margin: 0; } .blg .photos img { width: 100%; max-height: 300px; object-fit: cover; border-radius: 6px; display: block; margin: 0; }
.blg .linkrow { padding: 12px 0; border-bottom: 1px solid var(--line); } .blg .linkrow:last-child { border-bottom: 0; }
"""

_NARROW = """
@media (max-width: 760px) {
  .blg .verdict { grid-template-columns: 1fr; } .blg .plate .ar { font-size: 1.45rem; } .blg .sheet { padding: 14px; }
  .blg { contain: inline-size; } .blg .masthead .plate { min-width: 0; width: 100%; }   /* الجداول والأوامر الطويلة تُمرَّر داخلها ولا توسّع الصفحة */
  .blg .lane { grid-template-columns: 1fr 1fr; row-gap: 10px; }
  /* يقيس Gradio التبويبات الزائدة من اليسار لليمين، فلا يخفيها في الواجهة العربية وتتسع الصفحة. هنا تنزل لسطر جديد.
     لا تكتب ‎.gradio-container‎ داخل ‎@media‎: يضيفها Gradio تلقائيًا، وتكرارها يعطل القاعدة. */
  .tab-wrapper { height: auto; }
  .tab-container.visually-hidden { display: none; }
  .tab-container[role=tablist] { flex-wrap: wrap; height: auto; overflow: visible; }
  .tab-container[role=tablist] button { height: 44px; padding-inline: 12px; }
}
"""


def app_css(lang: str) -> str:
    """تنسيق البوابتين داخل Gradio."""
    return (TOKENS + _GRADIO_TEXT + _CONTAINER + BASE + _CITIZEN + _STAFF + _NARROW).replace("__DIR__", direction(lang))


_PAGE = """
html, body { margin: 0; padding: 0; }
body { background: var(--concrete); min-height: 100vh; display: grid; place-items: center; padding: 24px 16px; box-sizing: border-box; }
main.blg { width: min(100%, 430px); }
main .plate { margin-bottom: 14px; }
main h1 { font-size: 1.3rem; margin: 0 0 4px; line-height: 1.5; }
main label { display: block; margin: 14px 0 4px; font-weight: 600; }
main input { width: 100%; font: inherit; padding: 10px 12px; border: 1px solid var(--ink-2); border-radius: 6px; background: var(--paper); color: var(--ink); }
main input[dir=ltr] { text-align: left; }
main input:focus-visible, main button:focus-visible, main a:focus-visible { outline: 3px solid var(--lane); outline-offset: 2px; }
main button { width: 100%; margin-top: 20px; font: inherit; font-weight: 700; padding: 12px; border: 0; border-radius: 6px; background: var(--sign); color: #fff; cursor: pointer; }
main button:hover { background: var(--sign-deep); }
main .alt { margin: 14px 0 0; }
main nav { display: flex; flex-wrap: wrap; gap: 6px 18px; justify-content: space-between; margin-top: 12px; font-size: 0.9rem; }
"""


def page_css(lang: str) -> str:
    """تنسيق صفحات الدخول والتسجيل، وهي HTML عادي خارج Gradio."""
    return (TOKENS + BASE + _PAGE).replace("__DIR__", direction(lang))
