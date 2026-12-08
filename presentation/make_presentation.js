// يبني العرض التقديمي العربي من الأرقام الفعلية في reports/ و outputs/.
// التشغيل (يتطلب Node.js):  npm install pptxgenjs  ثم  node presentation/make_presentation.js
// الملف الناتج: presentation/balaghat-almadinah-presentation.pptx
"use strict";
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const readJSON = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));
function readCSV(p) {
  const [head, ...rows] = fs.readFileSync(path.join(ROOT, p), "utf8").trim().split(/\r?\n/);
  const cols = head.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i], v])));
}

const M = readJSON("reports/metrics.json");
const E = readJSON("reports/eda.json");
const S = readJSON("outputs/submission_validation.json");
const TT = readCSV("reports/threshold_cost_table.csv").filter((r) => r.mode === "hybrid");
const COV = readCSV("reports/coverage_cost_table.csv");
const SENS = readCSV("reports/sensitivity.csv");
const OUT = path.join(__dirname, "balaghat-almadinah-presentation.pptx");

// ---------------- الهوية البصرية ----------------
const THEME = {
  name: "Balaghat",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "1F1B3A", lt1: "FFFFFF", dk2: "2E2378", lt2: "F3F1FB",
    accent1: "2E2378", accent2: "B42318", accent3: "1E7B45", accent4: "B26A00",
    accent5: "8C86B8", accent6: "6B6880", hlink: "2E2378", folHlink: "6B6880",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 × 7.5 بوصة
pres.rtlMode = true;
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "بلاغات المدينة";
pres.subject = "مشروع تعليمي لتصنيف بلاغات البلدية العربية";
const C = pres.SchemeColor;

const W = 13.333, MX = 0.6, CW = W - 2 * MX;
const FOOT = "بلاغات المدينة · مشروع تعليمي على بيانات اصطناعية — ليس أداة لقرارات الطوارئ";

pres.defineSlideMaster({
  title: "DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 2.0, w: CW, h: 1.4, fontSize: 48, bold: true,
      color: C.background1, align: "right", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MX, y: 3.55, w: CW, h: 1.1, fontSize: 22,
      color: C.background2, align: "right", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.4, MX, 0.7, MX],
  slideNumber: { x: MX, y: 6.95, w: 0.6, h: 0.3, fontSize: 10, color: HEX.accent6, fontFace: "Arial" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: MX, y: 0.35, w: CW, h: 0.85, fontSize: 36, bold: true,
      color: C.text2, align: "right", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: MX + 1, y: 6.95, w: CW - 1, h: 0.3, fontSize: 10, color: C.accent6,
      align: "right", rtlMode: true, margin: 0 } } },
  ],
});

// ---------------- أدوات ----------------
const AR = { rtlMode: true, lang: "ar-SA", align: "right" };
function txt(slide, text, opts) {
  slide.addText(text, { isTextBox: true, margin: 0, fontSize: 16, color: C.text1, valign: "top", ...AR, ...opts });
}
function title(slide, t) { slide.addText(t, { placeholder: "title", ...AR }); }
function card(slide, x, y, w, h, name, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || C.background2 },
    line: { type: "none" }, objectName: name });
}
function badge(slide, x, y, d, label, fill, name) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill || C.accent1 }, line: { type: "none" }, objectName: name });
  slide.addText(label, { isTextBox: true, x, y, w: d, h: d, align: "center", valign: "middle", fontSize: 18, bold: true,
    color: C.background1, margin: 0, objectName: name + " label" });
}
function stat(slide, x, y, w, big, small, color, name) {
  txt(slide, big, { x, y, w, h: 0.75, fontSize: 40, bold: true, color: color || C.accent1, valign: "bottom", objectName: name });
  txt(slide, small, { x, y: y + 0.8, w, h: 0.55, fontSize: 13, color: C.accent6, objectName: name + " caption" });
}
const pct = (x, d = 0) => `${(100 * x).toFixed(d)}%`;
const CHART_TXT = { catAxisLabelFontFace: "Arial", valAxisLabelFontFace: "Arial", dataLabelFontFace: "Arial",
  legendFontFace: "Arial", titleFontFace: "Arial", catAxisLabelColor: HEX.dk1, valAxisLabelColor: HEX.accent6,
  dataLabelColor: HEX.dk1, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12 };

// أرقام أساسية
const tr = M.training, dep = M.department.models, urg = M.urgency_before_threshold.classifiers;
const th = M.urgency_threshold, pol = M.routing_policy, fin = M.final_dev_with_policy;
const sel = dep["tfidf_lr (المختار)"];
const atT = th.dev_hybrid_at_chosen;
const seenDev = E.overlap.rows_whose_core_template_seen_in_train.dev.pct;
const seenTest = E.overlap.rows_whose_core_template_seen_in_train.test.pct;

// ===== 1. الغلاف =====
pres.addSection({ title: "المقدمة" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "المقدمة" });
s.addText("بلاغات المدينة", { placeholder: "title", ...AR });
s.addText("نظام يقرأ البلاغ ويقرّر: القسم · عاجل أو لا · تلقائي أو مراجعة موظف", { placeholder: "body", ...AR });
["القسم", "الاستعجال", "المسار"].forEach((t, i) => {
  const x = W - MX - (i + 1) * 2.45 + 0.25;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.0, w: 2.2, h: 0.6, rectRadius: 0.3, fill: { color: C.background1, transparency: 85 },
    line: { color: C.background2, width: 1 }, objectName: `pill ${i + 1}` });
  txt(s, `${i + 1}  ${t}`, { x, y: 5.0, w: 2.2, h: 0.6, align: "center", valign: "middle", fontSize: 16, bold: true, color: C.background1,
    objectName: `pill ${i + 1} text` });
});
txt(s, "مشروع تعليمي · scikit-learn محليًا · ليس أداة حقيقية لقرارات الطوارئ", { x: MX, y: 6.6, w: CW, h: 0.4, fontSize: 13, color: C.background2 });
s.addNotes("مشروع تعليمي: نصنّف بلاغات البلدية العربية إلى سبعة أقسام، ونحدد العاجل، ونقرر متى نترك القرار للنظام ومتى نحوّله لموظف. كل الأرقام في العرض محسوبة فعليًا من الكود المرفق.");

// ===== 2. المشكلة والبيانات =====
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "المقدمة" });
title(s, "ثلاثة قرارات لكل بلاغ");
const cards = [
  ["القسم", "واحد من 7 أقسام: الطرق، الإنارة، النظافة، المياه، الحدائق، المخالفات، خارج الاختصاص"],
  ["عاجل؟", "هل يصف البلاغ خطرًا ماديًا على الناس؟ تفويت العاجل أغلى بكثير من إنذار خاطئ"],
  ["المسار", "تلقائي أم مراجعة موظف؟ عند عدم اليقين أو التعارض يُحوَّل البلاغ لموظف بدل الأتمتة"],
];
cards.forEach(([h, b], i) => {
  const w = 3.85, gap = 0.29, x = W - MX - (i + 1) * w - i * gap, y = 1.5;
  card(s, x, y, w, 2.3, `decision card ${i + 1}`);
  badge(s, x + w - 0.95, y + 0.3, 0.65, String(i + 1), C.accent1, `decision badge ${i + 1}`);
  txt(s, h, { x: x + 0.3, y: y + 0.32, w: w - 1.4, h: 0.6, fontSize: 22, bold: true, color: C.text2, valign: "middle", objectName: `decision title ${i + 1}` });
  txt(s, b, { x: x + 0.3, y: y + 1.1, w: w - 0.6, h: 1.05, fontSize: 15, objectName: `decision body ${i + 1}` });
});
[[String(E.sizes.train), "بلاغ تدريب train، معنون"], [String(E.sizes.dev), "بلاغ تجربة dev، معنون"], [String(E.sizes.test), "بلاغ تسليم test، غير معنون"]]
  .forEach(([b, c], i) => stat(s, W - MX - (i + 1) * 3.6, 4.25, 3.3, b, c, i === 2 ? C.accent6 : C.accent1, `data stat ${i + 1}`));
txt(s, "لم يُستخدم ملف التسليم في التدريب أو اختيار الميزات أو العتبات، وتُولَّد تنبؤاته فقط بعد تجميد النموذج", { x: MX, y: 5.95, w: CW, h: 0.4, fontSize: 14, color: C.accent6 });
s.addNotes("البيانات: 496 تدريب، 124 تجربة، 155 تسليم غير معنون. القاعدة المنهجية: test لا يدخل أي قرار؛ يُقرأ فقط بعد التحقق من بصمة (hash) ملفات النموذج المجمّد.");

// ===== 3. الاستكشاف =====
pres.addSection({ title: "البيانات" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "البيانات" });
title(s, "العاجل يصف ضررًا، لا نبرة غضب");
const LABEL = { "وصار فيه حادث اليوم": "وصار فيه حادث اليوم", "وخطر علي الاطفال والمشاه": "وخطر على الأطفال والمشاة",
  "والسيارات قاعده تنحرف عشانه": "والسيارات قاعدة تنحرف", "ولا احد تحرك": "ولا أحد تحرك", "😡": "إيموجي الغضب",
  "وش دوركم": "وش دوركم", "بليز بسرعه": "بليز بسرعة", "وشكرا": "وشكرًا" };
const sig = Object.keys(LABEL).map((k) => E.phrase_signals.find((p) => p.phrase === k));
s.addChart(pres.charts.BAR, [{ name: "نسبة العاجل في التدريب", labels: sig.map((p) => LABEL[p.phrase]),
  values: sig.map((p) => p.train_urgent_rate_pct) }], {
  x: 4.6, y: 1.35, w: 8.1, h: 5.4, barDir: "bar", catAxisOrientation: "maxMin", valAxisOrientation: "maxMin",
  valAxisHidden: true, valAxisMaxVal: 115, valGridLine: { style: "none" }, catGridLine: { style: "none" },
  chartColors: sig.map((p) => (p.kind.startsWith("تصعيد") ? HEX.accent2 : HEX.accent5)), barGapWidthPct: 45,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', showLegend: false,
  showTitle: true, title: "نسبة العاجل في التدريب عند وجود العبارة", titleFontSize: 14, titleColor: HEX.dk1, ...CHART_TXT,
  objectName: "phrase urgency chart" });
stat(s, MX, 1.45, 3.7, `${E.distribution.train.urgent_rate_pct}%`, `نسبة العاجل في التدريب، مقابل ${E.distribution.dev.urgent_rate_pct}% في التجربة`, C.accent1, "base rate stat");
stat(s, MX, 3.05, 3.7, String(E.templates_train.n_templates), "قالب شكوى متكرر في التدريب؛ البيانات مولّدة من قوالب", C.accent1, "templates stat");
stat(s, MX, 4.65, 3.7, `${(100 - seenTest).toFixed(0)}%`, `من بلاغات التسليم بقوالب جديدة، مقابل ${(100 - seenDev).toFixed(0)}% من التجربة`, C.accent2, "unseen stat");
s.addNotes(`عبارات التصعيد التي تصف ضررًا عاجلة دائمًا في التدريب، بينما عبارات النبرة قريبة من النسبة العامة ${E.distribution.train.urgent_rate_pct}%. القناة ووجود صورة لا يفرّقان. نسبة العاجل تقفز من ${E.distribution.train.urgent_rate_pct}% في train إلى ${E.distribution.dev.urgent_rate_pct}% في dev، لذا احتمالات النموذج غير معايرة. ${(100 - seenDev).toFixed(0)}% من dev و${(100 - seenTest).toFixed(0)}% من test لها قوالب شكوى لم تظهر في التدريب.`);

// ===== 4. الحل =====
pres.addSection({ title: "الحل" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "الحل" });
title(s, "الحل: نموذج + قواعد خطر + كاشف عدم المألوف");
const flow = [
  ["نص البلاغ", "تطبيع عربي: الألف والتاء المربوطة والرموز"],
  ["ثلاث إشارات", `القسم: TF-IDF حروفي + LR (C=${tr.selected_department_model.C})\nالاستعجال: TF-IDF حروفي + LR (C=${tr.selected_urgency_model.C}) + 8 قواعد خطر\nالمألوفية: تشابه لبّ الشكوى مع التدريب`],
  ["سياسة القرار", `عاجل إذا الاحتمال ≥ ${th.chosen_threshold_fn10} أو قاعدة خطر\nمراجعة إذا: غير مألوف (< ${pol.novelty_sim_threshold}) أو تعارض أو حروف لاتينية أو «خارج الاختصاص» + عاجل`],
  ["المخرج", "القسم · عاجل/غير عاجل\nتلقائي/مراجعة موظف · درجة الثقة"],
];
const fw = [2.2, 3.35, 3.35, 2.0];
let fx = W - MX;
flow.forEach(([h, b], i) => {
  const w = fw[i], x = fx - w, y = 1.65, hh = 3.3;
  card(s, x, y, w, hh, `flow card ${i + 1}`, i === 3 ? C.accent1 : C.background2);
  txt(s, h, { x: x + 0.2, y: y + 0.25, w: w - 0.4, h: 0.55, fontSize: 19, bold: true, color: i === 3 ? C.background1 : C.text2, objectName: `flow title ${i + 1}` });
  txt(s, b, { x: x + 0.2, y: y + 0.95, w: w - 0.4, h: hh - 1.15, fontSize: 14, color: i === 3 ? C.background1 : C.text1, paraSpaceAfter: 6, objectName: `flow body ${i + 1}` });
  if (i < 3) s.addShape(pres.shapes.LEFT_ARROW, { x: x - 0.33, y: y + hh / 2 - 0.2, w: 0.26, h: 0.4, fill: { color: C.accent5 }, line: { type: "none" }, objectName: `flow arrow ${i + 1}` });
  fx = x - 0.4;
});
txt(s, [
  { text: "اختيار النموذج: ", options: { bold: true } },
  { text: `تحقق متقاطع على التدريب مجمّع حسب قالب الشكوى، والميزات الحرفية وحدها تفوقت على الحرفية مع الكلمية في تصنيف القسم بنتيجة ${(+tr.selected_department_model.grouped_cv_macro_f1).toFixed(2)} مقابل 0.43. كل شيء محلي، بلا خدمة مدفوعة ولا قاعدة بيانات` },
], { x: MX, y: 5.3, w: CW, h: 0.9, fontSize: 15 });
s.addNotes("لماذا الحروف؟ لأن البلاغات فيها أخطاء إملائية متعمدة (حفره/حفرة، إناره/إنارة) ولهجة؛ n-grams الحرفية تلتقطها. القواعد مشتقة من مصطلحات train عالية الدقة ونُقّحت يدويًا. كاشف المألوفية يقارن لبّ الشكوى بعد حذف التحية والموقع والمدة بقوالب التدريب.");

// ===== 5. نتائج القسم =====
pres.addSection({ title: "النتائج" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "النتائج" });
title(s, `تصنيف القسم: macro-F1 = ${sel.macro_f1.toFixed(3)}`);
s.addChart(pres.charts.BAR, [{ name: "macro-F1", labels: ["الأغلبية (خط أساس)", "بايز الساذج الكلمي", "انحدار لوجستي حروفي"],
  values: [dep.majority.macro_f1, dep.nb_word.macro_f1, sel.macro_f1] }], {
  x: 5.2, y: 1.35, w: 7.5, h: 5.3, barDir: "col", catAxisOrientation: "maxMin", valAxisHidden: true, valAxisMaxVal: 1.1, valAxisMinVal: 0,
  valGridLine: { style: "none" }, catGridLine: { style: "none" }, chartColors: [HEX.accent5, HEX.accent5, HEX.accent1], barGapWidthPct: 60,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000", showLegend: false,
  showTitle: true, title: "النتيجة على بيانات التجربة", titleFontSize: 14, titleColor: HEX.dk1, ...CHART_TXT, objectName: "department f1 chart" });
stat(s, MX, 1.45, 4.3, pct(sel.macro_f1_seen_templates), `على بلاغات التجربة ذات القوالب المألوفة، وهي ${seenDev.toFixed(0)}% منها`, C.accent3, "seen stat");
stat(s, MX, 3.05, 4.3, pct(sel.accuracy_unseen_templates), `دقة القسم على القوالب الجديدة، وفيها تقع كل الأخطاء`, C.accent2, "unseen acc stat");
stat(s, MX, 4.65, 4.3, (+tr.selected_department_model.grouped_cv_macro_f1).toFixed(2), `في تحقق مجمّع حسب القالب، مقابل ${(+tr.selected_department_model.random_cv_macro_f1).toFixed(2)} في التحقق العشوائي`, C.accent4, "grouped cv stat");
s.addNotes(`النموذج المختار ${sel.macro_f1} مقابل ${dep.nb_word.macro_f1} لـ Naive Bayes و${dep.majority.macro_f1} للأغلبية. الرقم المرتفع خادع جزئيًا: البيانات قوالب متكررة، فالأداء على القوالب المألوفة كامل، وعلى الجديدة ${pct(sel.accuracy_unseen_templates)}. التحقق المجمّع يقيس أداء نوع شكوى جديد كليًا: ${tr.selected_department_model.grouped_cv_macro_f1}.`);

// ===== 6. الاستعجال والعتبة =====
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "النتائج" });
title(s, `عتبة الاستعجال ${th.chosen_threshold_fn10} تقلّل التكلفة`);
const keepT = ["0.01", "0.02", "0.03", "0.04", "0.05", "0.1", "0.15", "0.2", "0.3", "0.5", "0.7", "0.9"];
const tsel = TT.filter((r) => keepT.includes(String(parseFloat(r.threshold))));
const tl = tsel.map((r) => String(parseFloat(r.threshold)));
s.addChart(pres.charts.LINE, [
  { name: "وزن التفويت 5", labels: tl, values: tsel.map((r) => +r.cost_fn5) },
  { name: "وزن التفويت 10 الأساسي", labels: tl, values: tsel.map((r) => +r.cost_fn10) },
  { name: "وزن التفويت 20", labels: tl, values: tsel.map((r) => +r.cost_fn20) },
], { x: 4.9, y: 1.35, w: 7.8, h: 5.3, chartColors: [HEX.accent5, HEX.accent2, HEX.accent4], lineSize: 2.5, lineDataSymbolSize: 7,
  valGridLine: { color: "E6E4F0", size: 0.75 }, catGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 12,
  showTitle: true, title: "تكلفة بيانات التجربة حسب العتبة، والإنذار الخاطئ بوزن 1", titleFontSize: 14, titleColor: HEX.dk1,
  showCatAxisTitle: true, catAxisTitle: "العتبة", catAxisTitleFontSize: 12, catAxisTitleColor: HEX.accent6, ...CHART_TXT, objectName: "threshold cost chart" });
stat(s, MX, 1.45, 4.0, pct(atT.recall, 1), `استدعاء العاجل: ${atT.tp} من ${atT.tp + atT.fn}`, C.accent3, "recall stat");
stat(s, MX, 2.95, 4.0, pct(atT.precision, 1), `دقة العاجل، مع ${atT.fp} إنذارًا خاطئًا`, C.accent1, "precision stat");
const tone = urg["naive_tone_keywords (بسرعة/😡/ولا أحد تحرك)"], rul = urg["rules_only (قواعد الخطر)"], m05 = urg["model@0.5"];
txt(s, [
  { text: "خطوط الأساس على بيانات التجربة", options: { bold: true, breakLine: true } },
  { text: `كلمات النبرة: ${pct(tone.recall)} استدعاء و${pct(tone.precision)} دقة`, options: { breakLine: true } },
  { text: `قواعد الخطر وحدها: ${pct(rul.recall)} استدعاء و${pct(rul.precision)} دقة`, options: { breakLine: true } },
  { text: `النموذج عند عتبة 0.5: ${pct(m05.recall)} استدعاء و${pct(m05.precision)} دقة`, options: { breakLine: true } },
  { text: `واختيرت العتبة ${th.independence_check.threshold_from_train_oof} نفسها مستقلًا من تنبؤات التدريب خارج الطيّة` },
], { x: MX, y: 4.45, w: 4.0, h: 2.2, fontSize: 14, paraSpaceAfter: 4 });
s.addNotes(`الأوزان افتراضية لأن ملف المشروع لا يحددها: تفويت عاجل = 10، إنذار خاطئ = 1، مع حساسية 5 و20. أقل تكلفة عند ${th.chosen_threshold_fn10} لوزن 10 و20، و${th.chosen_by_fn_weight["5"]} لوزن 5. العتبة منخفضة لأن احتمالات النموذج غير معايرة ومتطرفة. على dev لم تضف القواعد إيجابيات صحيحة فوق النموذج عند هذه العتبة؛ أبقيناها كشبكة أمان ولكشف التعارض. تقييم dev بعد اختيار العتبة ليس قياسًا مستقلًا.`);

// ===== 7. التغطية والتكلفة =====
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "النتائج" });
title(s, `${fin.auto_only.coverage_pct}% تلقائي دون تفويت أي عاجل`);
const covPick = [
  ["كل البلاغات تلقائية (بلا مراجعة)", "كل شيء تلقائي"],
  ["كل البلاغات للموظف", "كل شيء للموظف"],
  ["+ ثقة القسم ≥ 0.4", "مراجعة إذا ثقة القسم أقل من 0.4"],
  ["أقل تكلفة عند العتبة فقط (غير متين)", "ثقة القسم أقل من 0.3، أرخص لكنه هش"],
  ["السياسة المختارة (متينة)", "المختارة: غير المألوف للموظف"],
].map(([k, lab]) => ({ lab, row: COV.find((r) => r.policy === k) }));
s.addChart(pres.charts.BAR, [{ name: "التكلفة", labels: covPick.map((c) => c.lab), values: covPick.map((c) => +c.row.cost) }], {
  x: 4.7, y: 1.35, w: 8.0, h: 4.6, barDir: "bar", catAxisOrientation: "maxMin", valAxisOrientation: "maxMin", valAxisHidden: true,
  valAxisMaxVal: 75, valGridLine: { style: "none" }, catGridLine: { style: "none" }, barGapWidthPct: 45,
  chartColors: covPick.map((c, i) => (i === 4 ? HEX.accent1 : HEX.accent5)), showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: "0.0", showLegend: false, showTitle: true, title: "التكلفة الكلية على بيانات التجربة، والأقل أفضل",
  titleFontSize: 14, titleColor: HEX.dk1, ...CHART_TXT, objectName: "policy cost chart" });
const fa = fin.auto_only, rv = fin.review;
stat(s, MX, 1.45, 3.8, `${fa.coverage_pct}%`, `تلقائي: ${fa.n} من ${M.dev_size} بلاغًا في التجربة`, C.accent1, "coverage stat");
stat(s, MX, 2.95, 3.8, String(fa.urgent.fn), `عاجل فائت ضمن التلقائي، مع ${fa.urgent.fp} إنذارات خاطئة`, C.accent3, "auto fn stat");
stat(s, MX, 4.45, 3.8, String(rv.n), `للموظف، منها ${rv.urgent_true_among_review} عاجلًا و${rv.dept_errors_sent_to_review} أخطاء قسم`, C.accent4, "review stat");
const maxRegret = Math.max(...SENS.map((r) => +r.regret_vs_min));
txt(s, `أوزان افتراضية: عاجل فائت 10، إنذار خاطئ 1، قسم خاطئ 2، مراجعة 0.5. الاختيار متين عبر العتبة وجارتيها، وفي حساسية 27 مجموعة أوزان بقيت العتبة بين 0.03 و0.05 وأقصى ندم ${maxRegret} وحدة`,
  { x: 4.7, y: 6.05, w: 8.0, h: 0.75, fontSize: 12, color: C.accent6 });
s.addNotes(`كل شيء تلقائي يكلف ${covPick[0].row.cost}، وكل شيء للموظف ${covPick[1].row.cost}. السياسة المختارة ${covPick[4].row.cost}. سياسة «ثقة القسم < 0.3» أرخص قليلًا (${covPick[3].row.cost}) لكنها تعادل المختارة في أسوأ تكلفة عند تحريك العتبة خطوة، ورجّحنا عند التعادل الأمان (أخطاء تلقائية أقل) — وهذا الترجيح حُدد بعد رؤية التعادل. افتراض متفائل: الموظف يصحح كل ما يراجعه.`);

// ===== 8. الواجهة =====
pres.addSection({ title: "التسليم" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "التسليم" });
title(s, "واجهة Gradio عربية تعمل محليًا");
const imgW = 7.0, imgH = imgW * 1365 / 1920;
s.addImage({ path: path.join(__dirname, "app_screenshot.png"), x: MX, y: 1.4, w: imgW, h: imgH, altText: "لقطة من واجهة بلاغات المدينة تعرض بلاغ سلك كهرب مكشوف مصنفًا: الإنارة، عاجل، تلقائي، ثقة 64%", objectName: "app screenshot" });
const ui = [["من اليمين لليسار", "كل النصوص والحقول عربية واتجاهها من اليمين"],
  ["أربع نتائج", "القسم، وعاجل أو غير عاجل، وتلقائي أو مراجعة موظف، ودرجة الثقة"],
  ["شفافية", "احتمال الاستعجال، التشابه مع التدريب، القواعد المفعّلة، وسبب التحويل"],
  ["محلي فقط", "يعمل على 127.0.0.1 مع share=False، بلا رابط عام ولا رفع بيانات"]];
ui.forEach(([h, b], i) => {
  const y = 1.45 + i * 1.3, x = MX + imgW + 0.45, w = W - MX - x;
  badge(s, W - MX - 0.55, y, 0.55, String(i + 1), C.accent1, `ui badge ${i + 1}`);
  txt(s, h, { x, y: y - 0.02, w: w - 0.75, h: 0.45, fontSize: 18, bold: true, color: C.text2, objectName: `ui title ${i + 1}` });
  txt(s, b, { x, y: y + 0.45, w: w - 0.75, h: 0.7, fontSize: 14, objectName: `ui body ${i + 1}` });
});
s.addNotes("التشغيل: python app.py ثم فتح http://127.0.0.1:7860. الأمثلة الجاهزة مأخوذة من dev وليس من test. الاحتمالات تُعرض للشفافية وتُوصف بأنها غير معايرة.");

// ===== 9. ملف التسليم =====
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "التسليم" });
title(s, `ملف التسليم: ${S.n} بلاغًا بالترتيب الأصلي`);
stat(s, W - MX - 3.6, 1.45, 3.6, String(S.route_counts.auto), "تلقائي", C.accent3, "sub auto stat");
stat(s, W - MX - 7.4, 1.45, 3.6, String(S.route_counts.human_review), `مراجعة موظف، كلها غير مألوفة، ومنها ${S.review_reason_counts.non_arabic} بحروف لاتينية`, C.accent4, "sub review stat");
stat(s, W - MX - 11.2, 1.45, 3.6, String(S.urgent_counts["1"]), `عاجل مبدئي: ${S.urgent_by_route["auto|1"]} تلقائي و${S.urgent_by_route["human_review|1"]} للموظف`, C.accent2, "sub urgent stat");
const dc = Object.entries(S.department_counts);
s.addChart(pres.charts.BAR, [{ name: "عدد البلاغات", labels: dc.map((d) => d[0]), values: dc.map((d) => d[1]) }], {
  x: 5.4, y: 3.15, w: 7.3, h: 3.65, barDir: "bar", catAxisOrientation: "maxMin", valAxisOrientation: "maxMin", valAxisHidden: true,
  valGridLine: { style: "none" }, catGridLine: { style: "none" }, chartColors: [HEX.accent1], barGapWidthPct: 40, showValue: true,
  dataLabelPosition: "outEnd", showLegend: false, showTitle: true, title: "توزيع الأقسام المتوقعة في ملف التسليم", titleFontSize: 14, titleColor: HEX.dk1,
  ...CHART_TXT, objectName: "submission department chart" });
const nChecks = Object.keys(S.checks).filter((k) => k !== "all_passed").length;
txt(s, [
  { text: "صيغة مفترضة لعدم وجود مواصفة في المصدر", options: { bold: true, breakLine: true } },
  { text: "report_id,department,urgent,route", options: { breakLine: true, rtlMode: false } },
  { text: "قيم المسار هي auto أو human_review فقط", options: { breakLine: true } },
  { text: `نجحت ${nChecks} من ${nChecks} فحوص تشمل العدد والمعرفات وترتيبها والقيم`, options: { breakLine: true } },
  { text: "لا توجد دقة محسوبة على ملف التسليم لأنه غير معنون" },
], { x: MX, y: 3.3, w: 4.5, h: 3.4, fontSize: 14, paraSpaceAfter: 8 });
s.addNotes(`ملف submission.csv مولّد من النموذج المجمّد بعد التحقق من البصمات. ${S.route_counts.human_review} بلاغًا للموظف لأنها غير مألوفة، وهذا متوقع لأن نحو ${(100 - seenTest).toFixed(0)}% من test بقوالب جديدة. التسمية «عاجل» للبلاغات المحوّلة مبدئية ومائلة للعاجل لأن العتبة منخفضة.`);

// ===== 10. القيود =====
pres.addSection({ title: "الخاتمة" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "الخاتمة" });
txt(s, "القيود والخطوة التالية", { x: MX, y: 0.6, w: CW, h: 0.9, fontSize: 40, bold: true, color: C.background1, valign: "middle" });
const lim = [
  ["القيود", ["بيانات اصطناعية من قوالب متكررة", "بيانات التجربة صغيرة واستُخدمت لاختيار العتبات", "احتمالات غير معايرة وأوزان تكلفة افتراضية",
    `${(100 - seenTest).toFixed(0)}% من بلاغات التسليم بقوالب جديدة`, "قواعد الخطر نُقّحت يدويًا بعد الاطلاع على النصوص"]],
  ["الخطوة التالية", ["بيانات حقيقية معنونة وأوزان يحددها مختصون", "معايرة الاحتمالات ومراقبة تصحيحات الموظفين", "تجربة نموذج عربي محلي أكبر بنفس سياسة المراجعة", "تقييم مستقل على عينة لم تُستخدم في أي اختيار"]],
];
lim.forEach(([h, items], i) => {
  const w = 5.85, x = W - MX - (i + 1) * w - i * 0.43, y = 1.75;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 4.7, rectRadius: 0.12, fill: { color: C.background1, transparency: 90 },
    line: { color: C.accent5, width: 1 }, objectName: `closing card ${i + 1}` });
  txt(s, h, { x: x + 0.35, y: y + 0.3, w: w - 0.7, h: 0.55, fontSize: 22, bold: true, color: C.background1, objectName: `closing title ${i + 1}` });
  items.forEach((t, j) => {
    const iy = y + 1.1 + j * 0.68;
    s.addShape(pres.shapes.OVAL, { x: x + w - 0.5, y: iy + 0.12, w: 0.14, h: 0.14, fill: { color: C.accent5 }, line: { type: "none" }, objectName: `closing dot ${i + 1}.${j + 1}` });
    txt(s, t, { x: x + 0.35, y: iy, w: w - 1.0, h: 0.6, fontSize: 16, color: C.background2, objectName: `closing item ${i + 1}.${j + 1}` });
  });
});
s.addNotes("الخلاصة: النظام يتعامل جيدًا مع أنواع البلاغات المألوفة ويحوّل غير المألوف للموظف. الأرقام على dev متفائلة لأنه استُخدم لاختيار العتبات، والبيانات اصطناعية؛ لا يصلح النظام لقرارات طوارئ حقيقية.");

// ---------------- الكتابة ثم تطبيق ألوان الهوية وخط Arial للعربية ----------------
function patchTheme(xml) {
  const slots = ["dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"];
  const scheme = `<a:clrScheme name="${THEME.name}">` + slots.map((k) => `<a:${k}><a:srgbClr val="${HEX[k]}"/></a:${k}>`).join("") + "</a:clrScheme>";
  let out = xml.replace(/<a:clrScheme\b[\s\S]*?<\/a:clrScheme>/, scheme)
    .replace(/(<a:(?:theme|fontScheme)\b[^>]*?\bname=")[^"]*"/g, `$1${THEME.name}"`)
    .replace(/<a:cs typeface="[^"]*"\/>/g, '<a:cs typeface="Arial"/>')
    .replace(/<a:font script="Arab" typeface="[^"]*"\/>/g, '<a:font script="Arab" typeface="Arial"/>');
  if (!out.includes(scheme)) throw new Error("لم يُعثر على clrScheme في theme1.xml");
  return out;
}
async function main() {
  await pres.writeFile({ fileName: OUT });
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const part = "ppt/theme/theme1.xml";
  zip.file(part, patchTheme(await zip.file(part).async("string")));
  for (const name of Object.keys(zip.files)) {
    if (zip.files[name].dir) { delete zip.files[name]; continue; }
    if (!name.endsWith(".xml")) continue;
    const xml = await zip.file(name).async("string");
    if (/<a:srgbClr val="(?![0-9A-Fa-f]{6}")/.test(xml)) throw new Error(`لون غير صالح في ${name}`);
    if (xml.includes('<c:crossesAt val="autoZero"/>')) zip.file(name, xml.replaceAll('<c:crossesAt val="autoZero"/>', '<c:crosses val="autoZero"/>'));
  }
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("تم: " + OUT);
}
main().catch((e) => { console.error(e); process.exit(1); });
