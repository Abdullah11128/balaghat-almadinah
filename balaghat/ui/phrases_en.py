"""المقابل الإنجليزي لعبارات الواجهة. المفتاح هو النص العربي كما يظهر في الكود.

عبارة جديدة في الواجهة تُضاف هنا، ويكشف tests/test_i18n.py ما نُسي منها.
"""
from __future__ import annotations

_GENERAL = {
    "بلاغات المدينة": "City Reports", "بوابة المواطن": "Citizen portal", "بوابة الموظف": "Staff portal",
    "موقع تجريبي. للحالات الطارئة اتصل بـ 911.": "Demo site. In an emergency, call 911.",
    "أرسل بلاغك وتابع حالته أولًا بأول.": "Send a report and follow its progress.",
    "أهلًا،": "Hello,", "مواطن": "Citizen", "موظف": "Employee", "مدير": "Admin", "تسجيل الخروج": "Sign out",
    "التنبيهات": "Notifications", "تنبيه جديد": "New notification", "لا توجد تنبيهات": "No notifications",
    "غير محدد": "Not specified", "الكل": "All", "لا يوجد.": "None.", "—": "—", "،": ",", "؟": "?",
}

_PAGES = {
    "تسجيل الدخول": "Sign in", "دخول": "Sign in", "دخول الموظفين": "Staff sign-in", "البريد الإلكتروني": "Email", "كلمة المرور": "Password",
    "ما عندك حساب؟": "No account yet?", "أنشئ حسابًا": "Create an account", "عندك حساب؟": "Already have an account?", "سجّل الدخول": "Sign in",
    "لموظفي البلدية فقط. ينشئ المدير حسابات الموظفين.": "For municipality staff only. The admin creates staff accounts.",
    "نسيت كلمة المرور؟ يعيّنها لك مدير النظام من صفحة الحسابات.": "Forgot your password? The system admin can reset it for you from the accounts page.",
    "الاسم": "Name", "أعد كتابة كلمة المرور": "Repeat the password",
    "أنشئ الحساب": "Create account", "حساب جديد": "New account", "تحتاجه لمتابعة بلاغاتك واستقبال الردود.": "You need it to follow your reports and receive replies.",
    "أنشئ حساب المدير": "Create the admin account", "حساب المدير الأول": "First admin account",
    "يضيف المدير الموظفين ويضبط النظام. تظهر هذه الصفحة مرة واحدة.": "The admin adds staff and configures the system. This page appears only once.",
    "كلمة المرور المؤقتة": "Temporary password", "كلمة المرور الجديدة": "New password", "احفظ وادخل": "Save and continue", "اختر كلمة مرور جديدة": "Choose a new password",
    "دخلت بكلمة مرور مؤقتة. اختر كلمة تعرفها أنت وحدك.": "You signed in with a temporary password. Choose one that only you know.",
    "الخدمة غير متاحة الآن": "The service is unavailable right now", "حاول بعد قليل.": "Please try again shortly.", "حاول مرة أخرى": "Try again",
}

_ACCOUNTS = {
    "اكتب بريدًا إلكترونيًا صحيحًا.": "Enter a valid email address.", "اكتب الاسم من حرفين إلى 80 حرفًا.": "Enter a name of 2 to 80 characters.",
    "كلمة المرور طويلة جدًا.": "The password is too long.",
    "كلمة المرور سهلة التخمين. اختر غيرها.": "That password is easy to guess. Choose another one.",
    "حسابات كثيرة أُنشئت من هذا الجهاز. حاول بعد ساعة.": "Too many accounts were created from this device. Try again in an hour.",
    "هذا البريد مسجل. سجّل الدخول بدل إنشاء حساب جديد.": "This email is already registered. Sign in instead of creating a new account.",
    "رابط الإعداد غير صالح. افتح الرابط من نافذة التشغيل.": "The setup link is not valid. Open the link shown in the terminal.",
    "يوجد مدير بالفعل. سجّل الدخول.": "An admin already exists. Sign in.", "أرسلت كثيرًا خلال وقت قصير. حاول بعد ساعة.": "You have sent a lot in a short time. Try again in an hour.",
    "هذه الإعدادات مؤقتة على الاستضافة": "These settings are temporary on the hosted app", "تعود إلى قيمها الأصلية عند إعادة تشغيل الخادم.": "They return to their original values when the server restarts.",
    "محاولات كثيرة. انتظر خمس دقائق ثم حاول مرة أخرى.": "Too many attempts. Wait five minutes, then try again.",
    "البريد أو كلمة المرور غير صحيحة.": "The email or password is incorrect.", "هذا الحساب موقوف. تواصل مع إدارة البلدية.": "This account is suspended. Contact the municipality.",
    "انتهت جلستك. سجّل الدخول مرة أخرى.": "Your session has ended. Sign in again.", "تحقق من القيم ثم احفظ مرة أخرى.": "Check the values, then save again.",
    "كلمة المرور الحالية غير صحيحة.": "The current password is incorrect.", "اختر كلمة مرور مختلفة عن الحالية.": "Choose a password different from the current one.",
    "كلمتا المرور غير متطابقتين.": "The two passwords do not match.", "هذه الصفحة للمدير فقط.": "This page is for admins only.", "اختر نوع الحساب.": "Choose the account type.",
    "يوجد حساب موظف بهذا البريد.": "A staff account with this email already exists.", "لا يمكنك إيقاف حسابك بنفسك.": "You cannot suspend your own account.",
    "لا يتغير نوع الحساب إلا بين موظف ومدير.": "Only staff accounts can switch between employee and admin.", "لا يمكنك تغيير نوع حسابك بنفسك.": "You cannot change your own account type.",
    "لا بد من مدير واحد مفعّل على الأقل.": "There must be at least one active admin.", "هذا الحساب غير موجود.": "This account does not exist.",
    "اختر حسابًا من القائمة أولًا.": "Choose an account from the list first.",
    "الحسابات": "Accounts", "اسم الموظف": "Employee name", "نوع الحساب": "Account type", "المدير يضيف الحسابات ويغيّر إعدادات النظام": "Admins add accounts and change system settings",
    "أضف الحساب": "Add account", "حساب موجود": "Existing account", "كلمة مرور مؤقتة جديدة": "New temporary password", "أوقف الحساب أو فعّله": "Suspend or reactivate",
    "بدّل بين موظف ومدير": "Switch between employee and admin", "الحساب مفعّل الآن": "The account is active now", "أُوقف الحساب": "Account suspended",
    "خرج صاحبه من كل أجهزته. بلاغاته وسجله لم يتغيرا.": "The owner was signed out everywhere. Their reports and history are unchanged.",
    "صار الحساب مديرًا": "The account is now an admin", "صار الحساب موظفًا": "The account is now an employee", "مفعّل": "Active", "موقوف": "Suspended",
    "لم يغيّر كلمته المؤقتة": "Temporary password not changed yet", "أُنشئ": "Created",
    "أرسلها لصاحب الحساب. تظهر هنا مرة واحدة، وسيُطلب منه تغييرها عند الدخول.": "Send it to the account owner. It is shown only once, and they will be asked to change it when they sign in.",
}

_SETTINGS = {
    "الإعدادات": "Settings", "إعداداتي": "My settings", "اللغة": "Language", "المظهر": "Appearance", "حسب الجهاز": "Same as device", "فاتح": "Light", "داكن": "Dark",
    "حجم الخط": "Text size", "صغير": "Small", "عادي": "Normal", "كبير": "Large", "كبير جدًا": "Extra large",
    "نبّهني عند تغيّر حالة بلاغي": "Notify me when my report's status changes", "نبّهني عند رد البلدية": "Notify me when the municipality replies",
    "نبّهني عند وصول بلاغ عاجل": "Notify me about new urgent reports", "نبّهني عند وصول بلاغ ينتظر المراجعة": "Notify me about new reports waiting for review",
    "أظهر التنبيهات على شاشة الجهاز": "Show notifications on my device", "تظهر ما دامت هذه الصفحة مفتوحة في المتصفح، ولو كنت في تبويب آخر": "They appear while this page is open in the browser, even if you are in another tab",
    "احفظ الاسم": "Save name", "عنواني": "My address", "الشارع، رقم المبنى، أقرب معلم": "Street, building number, nearest landmark",
    "احفظه مرة واحدة، ثم أضفه إلى أي بلاغ بضغطة": "Save it once, then add it to any report with one click", "احفظ العنوان": "Save address", "حُفظ العنوان": "Address saved",
    "تغيير كلمة المرور": "Change password", "كلمة المرور الحالية": "Current password", "غيّر كلمة المرور": "Change password", "تغيّرت كلمة المرور": "Password changed", "حُفظ الاسم": "Name saved",
    "حُفظت إعدادات التنبيهات": "Notification settings saved", "تعذّر الحفظ الآن. حاول بعد قليل.": "Could not save right now. Please try again shortly.",
    "المتصفح يمنع التنبيهات من هذا الموقع. اسمح بها من إعدادات المتصفح ثم فعّلها هنا.": "Your browser blocks notifications from this site. Allow them in the browser settings, then turn this on.",
}

_CITIZEN = {
    "أهلًا بك. وش المشكلة اللي تبي تبلغ عنها؟ اكتبها بكلامك العادي، وتقدر ترفق صورة.": "Hello. What problem would you like to report? Describe it in your own words. You can also attach a photo.",
    "بلاغ جديد": "New report", "محادثة": "Chat", "نموذج": "Form", "بلاغاتي": "My reports", "المساعد": "Assistant", "اكتب المشكلة أو أرفق صورة…": "Describe the problem or attach a photo…",
    "أمثلة": "Examples", "أرسل البلاغ": "Send report", "محادثة جديدة": "New chat", "وصف المشكلة": "Problem description", "وش المشكلة، ومن متى، وهل فيها خطر؟": "What is the problem, since when, and is it dangerous?",
    "صورة المشكلة (اختيارية)": "Photo of the problem (optional)", "الحي": "District", "العنوان": "Address", "استخدم عنواني المحفوظ": "Use my saved address",
    "ما عندك عنوان محفوظ. أضفه من «الإعدادات».": "You have no saved address. Add one in Settings.", "نرسل بلاغك…": "Sending your report…",
    "اشرح المشكلة للمساعد أولًا، أو استخدم «نموذج».": "Describe the problem to the assistant first, or use the form.",
    "المساعد غير متاح الآن. رسالتك باقية في خانة الكتابة، وتقدر ترسل بلاغك من «نموذج».": "The assistant is unavailable right now. Your message is still in the text box, and you can send your report from “Form”.",
    "تحقق من المدخلات.": "Check what you entered.", "تعذّر إرسال البلاغ الآن": "Could not send the report right now", "ما كتبته باقٍ كما هو. حاول مرة أخرى بعد قليل.": "What you wrote is still there. Please try again shortly.",
    "بلاغك": "Your report", "المكان": "Location", "صورة (اختيارية)": "Photo (optional)", "وصل": "Received", "لم يصل بعد": "Not received yet", "جاهز للإرسال": "Ready to send",
    "قد يكون هناك خطر الآن": "There may be danger right now", "ابتعد عن المكان واتصل بالطوارئ 911 قبل إكمال البلاغ.": "Move away and call 911 before finishing the report.",
    "تابع حالته والردود عليه من «بلاغاتي».": "Follow its status and replies in “My reports”.",
    "استلمناه": "Received", "قيد المراجعة": "Under review", "أُحيل إلى القسم المختص": "Sent to the right team", "قيد المعالجة": "In progress", "انتهى": "Done",
    "ما أرسلت أي بلاغ بعد": "You have not sent any reports yet", "أرسل أول بلاغ من «بلاغ جديد»، وتظهر حالته هنا.": "Send your first one from “New report” and its status will appear here.",
    "رد البلدية": "Reply from the municipality", "استلمنا البلاغ": "Report received", "المكان:": "Location:", "أرفقت صورة مع البلاغ.": "You attached a photo.", "فيه رد من البلدية": "New reply",
    "بلاغ بصورة": "Photo report", "ما حدث حتى الآن": "What has happened so far", "تعذّر عرض بلاغاتك الآن": "Could not load your reports right now", "بلاغاتك محفوظة. حاول بعد قليل.": "Your reports are safe. Please try again shortly.",
    "اكتب وصف المشكلة أو أرفق صورة.": "Describe the problem or attach a photo.",
    "صيغة الصورة غير مدعومة. استخدم JPG أو PNG أو WEBP.": "This image format is not supported. Use JPG, PNG or WEBP.", "أبعاد الصورة كبيرة جدًا. صغّرها ثم أعد رفعها.": "The image dimensions are too large. Resize it and upload it again.",
    "الصورة صغيرة جدًا ولا يمكن تحليلها.": "The image is too small.", "تعذّر فتح الصورة. قد يكون الملف تالفًا أو ليس صورة.": "Could not open the image. The file may be damaged or not an image.",
}

_DEPARTMENTS = {
    "الطرق والحفريات": "Roads & Excavations", "الإنارة": "Lighting", "النظافة": "Sanitation", "المياه والصرف": "Water & Sewage", "الحدائق والأرصفة": "Parks & Sidewalks",
    "المخالفات والتشوه البصري": "Violations & Visual Distortion", "خارج الاختصاص": "Outside Jurisdiction",
}

_DISTRICTS = {
    "الدار البيضاء": "Ad Dar Al Baida", "الربوة": "Ar Rabwah", "الروضة": "Ar Rawdah", "السويدي": "As Suwaidi", "الشفا": "Ash Shifa", "العزيزية": "Al Aziziyah", "العليا": "Al Olaya", "المروج": "Al Muruj",
    "الملقا": "Al Malqa", "النرجس": "An Narjis", "النسيم": "An Naseem", "النظيم": "An Nadheem", "الياسمين": "Al Yasmin", "طويق": "Tuwaiq", "ظهرة لبن": "Dhahrat Laban", "قرطبة": "Qurtubah",
}

_BOARD = {
    "لوحة الموظف": "Staff board", "نظرة عامة": "Overview", "حدّث اللوحة": "Refresh", "بحث": "Search", "كلمة أو حي أو رقم بلاغ": "Word, district or report number",
    "القسم": "Department", "الاستعجال": "Urgency", "الحالة": "Status", "مراجعة بلاغ": "Review a report", "البلاغ": "Report", "الأول في القائمة هو الأولى بالمراجعة": "The first one needs review most",
    "القسم بعد المراجعة": "Department after review", "رد على المواطن": "Reply to the citizen", "يصل إلى المواطن في «بلاغاتي» مع تنبيه": "The citizen sees it in “My reports” and gets a notification",
    "اقترح ردًا": "Suggest a reply", "لا يوجد تحليل لهذا البلاغ بعد.": "This report has no analysis yet.", "ملاحظة داخلية": "Internal note", "يراها الموظفون فقط": "Only staff can see it",
    "احفظ المراجعة": "Save review", "أعد التحليل": "Analyse again", "صورة بعد الإصلاح": "Photo after the repair", "قارن مع صورة البلاغ": "Compare with the report photo",
    "المكرر والمترابط": "Duplicates and related", "الزوج": "Pair", "أكد الارتباط": "Confirm link", "استبعد الاقتراح": "Dismiss suggestion", "اسأل Gemini عن الارتباط": "Ask Gemini about the link",
    "عينة للعرض": "Demo sample", "بلاغات حقيقية من ملف dev": "Real reports from the dev file",
    "يحللها Gemini فعلًا وتظهر موسومة «عينة من بيانات المشروع». كل بلاغ يستهلك طلبًا، إلا ما حُلل سابقًا في التقييم.":
        "Gemini really analyses them, and they are labelled “Project data sample”. Each report uses one request, except those already analysed in the evaluation.",
    "عدد البلاغات": "Number of reports", "حلّل وأضف العينة": "Analyse and add sample", "أزل العينة": "Remove sample", "تحليل البلاغات": "Analysing reports",
    "اختر بلاغًا أولًا.": "Choose a report first.", "اختر القسم والاستعجال والحالة قبل الحفظ.": "Choose the department, urgency and status before saving.",
    "هذا البلاغ غير مرتبط بحساب مواطن، فلا يصل الرد لأحد. امسح الرد ثم احفظ.": "This report is not linked to a citizen account, so a reply would reach no one. Clear the reply, then save.",
    "وصل ردك إلى المواطن.": "Your reply was sent to the citizen.", "يعيد Gemini تحليل البلاغ…": "Gemini is analysing the report again…", "ارفع صورة المتابعة أولًا.": "Upload the follow-up photo first.",
    "يقارن Gemini الصورتين…": "Gemini is comparing the two photos…", "اكتملت المقارنة": "Comparison finished",
    "النتيجة في تفاصيل البلاغ أدناه. الصور وحدها لا تؤكد الإصلاح.": "The result is in the report details below. Photos alone do not confirm a repair.",
    "هذا البلاغ بلا صورة أصلية، فلا يمكن مقارنة قبل وبعد.": "This report has no original photo, so before and after cannot be compared.",
    "اختر زوجًا من القائمة أولًا.": "Choose a pair from the list first.", "أُكد الارتباط": "Link confirmed", "استُبعد الاقتراح": "Suggestion dismissed",
    "البلاغان الأصليان محفوظان دون تغيير.": "Both original reports are unchanged.", "يقارن Gemini البلاغين…": "Gemini is comparing the two reports…",
    "بلاغات المواطنين وملفات البيانات لم تتغير.": "Citizen reports and data files are unchanged.", "لا يوجد بلاغ مختار": "No report selected", "تظهر البلاغات في القائمة بعد إرسالها.": "Reports appear in the list once they are sent.",
    "صورة دون نص": "Photo without text", "بلاغ بصورة دون نص": "Photo report without text", "مكرر": "duplicate", "مترابط": "related",
    "بانتظار التحليل": "Waiting for analysis", "بانتظار موظف": "Waiting for staff", "وُجّه آليًا": "Routed automatically", "مغلق": "Closed", "عينة من بيانات المشروع": "Project data sample",
    "لا توجد بلاغات مصنّفة بعد.": "No classified reports yet.", "لا توجد بلاغات محفوظة بعد": "No saved reports yet",
    "تظهر هنا بلاغات المواطنين فور إرسالها. وللتجربة استورد عينة من تبويب «عينة للعرض».": "Citizen reports appear here as soon as they are sent. To try it out, import a sample from the “Demo sample” tab.",
    "كل البلاغات": "All reports", "عولج آليًا": "Automatic", "حُوّل لموظف": "Sent to staff", "مجموعات مكررة محتملة": "Possible duplicate groups",
    "افتح البلاغ في «مراجعة بلاغ» واضغط «أعد التحليل».": "Open the report in “Review a report” and press “Analyse again”.", "توزيع البلاغات على الأقسام": "Reports by department",
    "لا توجد نتائج": "No results", "غيّر كلمة البحث أو الفلاتر.": "Change the search word or the filters.", "الرقم": "Number", "النص": "Text",
    "مقدم البلاغ:": "Submitted by:", "صورة البلاغ": "Report photo", "تعذّر تحميل صورة البلاغ": "Could not load the report photo", "اختر البلاغ مرة أخرى بعد قليل.": "Select the report again shortly.",
    "عدّل موظف نتيجة النظام": "An employee changed the system's result", "غير مصنّف": "not classified", "تفسير Gemini": "Gemini's explanation", "لا يوجد تحليل لهذا البلاغ": "This report has no analysis",
    "سجل الإجراءات": "Activity log", "استلام البلاغ": "Report received", "كلام المواطن كما كتبه": "The citizen's own words", "إعادة التحليل": "Analysed again", "تحديث موظف": "Staff update",
    "مقارنة صورة المتابعة": "Follow-up photo compared", "تأكيد ارتباط": "Link confirmed", "استبعاد ارتباط": "Link dismissed", "بلا تغيير": "No change",
    "تبدو المشكلة محلولة": "The problem looks resolved", "محلولة جزئيًا": "Partly resolved", "ما زالت ظاهرة": "Still visible", "لا يمكن الحكم من الصورتين": "Cannot tell from the two photos",
    "المكان نفسه على الأرجح": "Probably the same place", "المكان مختلف على الأرجح": "Probably a different place", "لا يمكن تأكيد المكان": "Cannot confirm the place",
    "ما تغيّر:": "What changed:", "ما بقي:": "What remains:", "حدود المقارنة:": "Limits of the comparison:", "الصور وحدها لا تؤكد الإصلاح. إغلاق البلاغ قرار الموظف.": "Photos alone do not confirm a repair. Closing the report is the employee's decision.",
    "مقارنة قبل وبعد": "Before and after", "أكده موظف": "Confirmed by staff", "ينتظر التحقق": "Waiting to be checked", "لا توجد بلاغات متشابهة الآن": "No similar reports right now",
    "تظهر هنا المقترحات بعد حفظ أكثر من بلاغ في الحي نفسه خلال مدة قريبة.": "Suggestions appear after several reports are saved in the same district within a short time.",
    "ارتباط محتمل من تقارب المكان والزمن ونوع المشكلة، وليس سببًا مؤكدًا.": "A possible link based on place, time and type of problem. It is not a confirmed cause.",
    "ارتباط محتمل": "Possible link", "ارتباط مستبعد": "Unlikely link", "المعلومات لا تكفي": "Not enough information", "تقدير Gemini للارتباط": "Gemini's view of the link", "ما يُفحص ميدانيًا:": "What to check on site:",
    "تقدير من النص فقط، ولا يثبت سببًا مشتركًا.": "An estimate from the text only. It does not prove a shared cause.",
    "تسرب المياه قد يضعف طبقة الطريق، والحفريات قد تكسر المواسير.": "Water leaks can weaken the road, and excavation can break pipes.", "تسرب المياه قد يسبب هبوط الأرصفة أو يضر الأشجار.": "Water leaks can sink sidewalks or harm trees.",
    "تراكم النفايات قد يسد مصارف المياه.": "Piled-up waste can block drains.", "الحفريات قد تقطع كابلات الإنارة.": "Excavation can cut lighting cables.",
    "نفس الحي": "Same district", "الحي غير محدد في أحد البلاغين": "One report has no district", "الصورتان متشابهتان جدًا": "The two photos are very similar",
}

_ANALYSIS = {
    "مركز التحليل": "Analysis centre", "نص البلاغ": "Report text", "تحليل دون حفظ أو إرسال": "Analysis only. Nothing is saved or sent", "حلّل البلاغ": "Analyse", "أمثلة من بيانات التدريب": "Examples from the training data",
    "يقرأ Gemini البلاغ…": "Gemini is reading the report…", "من الذاكرة المؤقتة دون طلب جديد.": "From the cache, without a new request.", "لا يوجد تحليل بعد": "No analysis yet",
    "اكتب بلاغًا أو ارفع صورة ثم اضغط «حلّل البلاغ». لا يُحفظ شيء من هذه الصفحة.": "Write a report or upload a photo, then press “Analyse”. Nothing on this page is saved.",
    "لم يُحدد القسم": "No department", "قرار المحرك": "Engine decision", "معالجة آلية": "Automatic", "مراجعة موظف": "Staff review", "اجتاز كل البوابات": "Passed every gate", "حرجة": "critical", "مرتفعة": "high", "عادية": "normal",
    "عاجل": "Urgent", "غير عاجل": "Not urgent", "غير محسوم": "Uncertain", "اجتاز": "Passed", "توقف": "Stopped", "قف": "STOP",
    "الخطر": "Danger", "لم يجد Gemini خطرًا مباشرًا": "Gemini found no direct danger", "قواعد السلامة": "Safety rules", "متوافقة مع تقدير Gemini": "Agree with Gemini's view", "لم تُرصد عبارة خطر": "No danger phrase found",
    "إشارة الثقة": "Confidence signal", "وضوح القسم": "Department clarity", "قسم واحد واضح": "One clear department", "يحتمل أكثر من تفسير": "More than one reading is possible",
    "اكتمال المعلومات": "Information completeness", "المشكلة والموقع معروفان": "The problem and location are known", "تطابق النص والصورة": "Text and photo match", "لا توجد صورة": "No photo",
    "الصورة لا تكفي للحكم": "The photo is not enough to judge", "متطابقان": "They match", "الصورة لا تطابق الوصف": "The photo does not match the description", "الاختصاص": "Jurisdiction", "ضمن الاختصاص": "Within jurisdiction",
    "خارج الاختصاص، والمعالجة الآلية مسموحة في الإعدادات": "Outside jurisdiction, and automatic handling is allowed in the settings", "لا يُغلق بلاغ خارج الاختصاص دون موظف": "Reports outside jurisdiction are not closed without staff",
    "توصية Gemini": "Gemini's recommendation", "طلب معلومات إضافية": "Ask for more information", "تحليل Gemini": "Gemini analysis",
    "حادث أو إصابة": "accident or injury", "خطر على المشاة أو المركبات": "danger to pedestrians or vehicles", "كهرباء مكشوفة": "exposed electricity", "حريق أو دخان": "fire or smoke", "جسم ساقط": "falling object",
    "حفرة خطرة": "dangerous hole", "فتحة صرف مكشوفة": "open manhole", "فتحة مكشوفة": "open shaft", "غرق أو طفح داخل المنازل": "flooding inside homes",
    "الصورة": "Photo", "لم تُرفق صورة، والحكم مبني على النص وحده.": "No photo was attached. The result is based on the text only.", "الصورة واضحة": "Clear photo", "الصورة غير واضحة": "Unclear photo",
    "الصورة لا تخص بلاغًا بلديًا": "Photo unrelated to a municipal report", "تطابق جزئي": "partial match", "غير متطابقين": "they do not match", "لا يمكن الحكم": "cannot tell", "المشكلة الظاهرة:": "Visible problem:",
    "القسم المقترح من الصورة وحدها:": "Department suggested by the photo alone:", "المقارنة مع النص:": "Compared with the text:", "ما يدل على الخطر:": "Signs of danger:", "ما لا تثبته الصورة:": "What the photo does not prove:",
    "قراءة الصورة من قدرات Gemini متعددة الوسائط، وليست من نموذج رؤية مدرّب لهذا المشروع.": "The photo is read by Gemini's multimodal abilities, not by a vision model trained for this project.",
    "اكتمال البلاغ": "Report completeness", "مكتمل": "complete", "كافٍ": "sufficient", "ناقص": "incomplete", "تفاصيل مهمة": "Important details", "صورة": "Photo", "الموقع": "Location", "الموقع ووصف المشكلة": "location and problem description",
    "اكتب ما المشكلة بالضبط.": "Say exactly what the problem is.", "أضف الحي أو أقرب معلم.": "Add the district or the nearest landmark.", "أضف المدة أو الحجم أو الموضع الدقيق.": "Add how long, how big, or the exact spot.",
    "أرفق صورة واضحة إن أمكن بأمان.": "Attach a clear photo if it is safe to take one.",
    "الكلمات المظللة هي ما استند إليه Gemini من نص البلاغ.": "The highlighted words are what Gemini relied on in the report.", "المشكلة:": "Problem:", "الملخص:": "Summary:", "لماذا هذا القسم:": "Why this department:",
    "لماذا هذا الاستعجال:": "Why this urgency:", "قسم محتمل آخر:": "Another possible department:", "المخاطر المذكورة أو الظاهرة": "Hazards mentioned or visible", "الإجراء المقترح:": "Suggested action:",
    "الإشارة المستخدمة في القرار (الأقل)": "Signal used in the decision (the lower one)", "كيف فهم Gemini البلاغ": "How Gemini understood the report", "مسار القرار": "Decision path", "الشرح للمواطن": "Explanation for the citizen", "النموذج": "Model",
}

_EVALUATION = {
    "التحليلات والتقييم": "Analytics and evaluation", "حدّث النتائج": "Refresh results", "تجربة العتبة والتكلفة": "Threshold and cost lab",
    "غيّر الأوزان أو العتبة لترى الأثر على بيانات التحقق. لا تُرسل أي طلبات إلى Gemini هنا.": "Change the weights or the threshold to see the effect on the validation data. Nothing is sent to Gemini here.",
    "عاجل عولج آليًا": "Urgent handled automatically", "قسم خاطئ آليًا": "Wrong department, automatic", "تصعيد غير لازم": "Unneeded escalation", "عتبة إشارة الثقة": "Confidence signal threshold",
    "نتيجة الاختبار": "Test result", "نتيجة التحقق": "Validation result", "ملف dev كاملًا، ولم يُستخدم في اختيار العتبة.": "The whole dev file, not used to choose the threshold.",
    "عينة من ملف التدريب، ومنها اختيرت العتبة.": "A sample of the training file, used to choose the threshold.", "تجربة العتبة تحتاج نتائج التحقق": "The threshold lab needs validation results",
    "شغّل التقييم أولًا، ثم اضغط «حدّث النتائج».": "Run the evaluation first, then press “Refresh results”.", "أدخل أوزانًا بين 0 و1000.": "Enter weights between 0 and 1000.",
    "دقة القسم": "Department accuracy", "macro-F1 للقسم": "Department macro-F1", "Recall للعاجل": "Urgent recall", "Precision للعاجل": "Urgent precision", "نسبة المعالجة الآلية": "Automation rate", "نسبة مراجعة الموظف": "Staff review rate",
    "العدد": "Count", "«غير محسوم» محسوب مع العاجل لأنه يذهب لموظف بأولوية مرتفعة.": "“Uncertain” counts as urgent because it goes to staff with high priority.", "بلاغات عولجت آليًا": "Reports handled automatically",
    "منها صحيح": "Of which correct", "منها خاطئ (قسم خاطئ أو عاجل)": "Of which wrong (wrong department or urgent)", "أخطاء القسم في كل البلاغات": "Department errors in all reports", "التكلفة التقديرية": "Estimated cost",
    "ثقة Gemini في القسم": "Gemini's department confidence", "الدقة الفعلية": "Actual accuracy", "يبيّن الجدول الفرق بين ما يقوله Gemini عن ثقته وما حدث فعلًا.": "The table compares what Gemini says about its confidence with what actually happened.",
    "القسم: الحقيقي مقابل المتوقع": "Department: actual versus predicted", "الإطار الأحمر يعني خطأ.": "A red frame means an error.", "مقاييس كل قسم": "Metrics per department", "كشف العاجل": "Urgent detection",
    "قرارات المحرك": "Engine decisions", "هل الثقة موثوقة؟": "Is the confidence reliable?", "الحقيقي \\ المتوقع": "Actual \\ predicted", "، Recall": ", Recall", "، F1": ", F1",
    "لم يُشغّل تقييم Gemini بعد": "The Gemini evaluation has not been run yet", "لا تظهر هنا أي أرقام قبل تشغيله على بياناتك وبمفتاحك.": "No numbers appear here until you run it on your data with your key.",
    "تشغيل التقييم": "Run the evaluation", "نفّذ في نافذة الأوامر داخل مجلد المشروع:": "In a terminal, inside the project folder, run:",
    "الأمر الأول يعرض عدد الطلبات فقط. الثاني يختار العتبة من عينة تحقق مأخوذة من ملف التدريب، ثم يقيس على 124 بلاغًا لم تُستخدم في الاختيار. إن انتهت الحصة فأعد الأمر لاحقًا وسيكمل من حيث توقف.":
        "The first command only shows the number of requests. The second chooses the threshold from a validation sample of the training file, then measures on 124 reports that were not used to choose it. "
        "If the quota runs out, run the command again later and it will continue where it stopped.",
    "التكلفة عند عتبتك": "Cost at your threshold", "خطأ آلي": "Automatic errors", "أفضل عتبة بهذه الأوزان": "Best threshold for these weights", "تكلفة أفضل عتبة": "Cost at the best threshold", "كل العتبات": "All thresholds",
    "العتبة": "Threshold", "آلي": "Auto", "آلي صحيح": "Auto correct", "آلي خاطئ": "Auto wrong", "عاجل آلي": "Auto urgent", "قسم خاطئ": "Wrong department", "التكلفة": "Cost", "أثر العتبة على بيانات التحقق": "Effect of the threshold on the validation data",
    "الأوزان افتراضات قابلة للتعديل، وليست تكاليف رسمية لأي بلدية. لا تُستخدم بيانات الاختبار هنا.": "The weights are adjustable assumptions, not official costs of any municipality. Test data is not used here.",
    "النموذج الأساسي (TF-IDF وانحدار لوجستي)": "Baseline model (TF-IDF and logistic regression)", "مقارنة مع النموذج الأساسي على 124 بلاغًا (dev)": "Comparison with the baseline model on 124 reports (dev)", "الطريقة": "Method",
    "عتبة النموذج الأساسي اختيرت سابقًا على dev نفسه، فأرقامه متفائلة. عتبة Gemini تُختار من التدريب فقط.": "The baseline threshold was chosen on dev itself, so its numbers are optimistic. Gemini's threshold is chosen from training data only.",
}

_SYSTEM = {
    "إعدادات النظام": "System settings", "اختبر الاتصال": "Test the connection", "نموذج Gemini": "Gemini model", "تغيير النموذج يستلزم إعادة التقييم لاختيار عتبته": "After changing the model, run the evaluation again to choose its threshold",
    "لغة المواطن": "The citizen's language", "العربية دائمًا": "Always Arabic", "الإنجليزية دائمًا": "Always English", "لغة ردود Gemini": "Language of Gemini's replies",
    "حدد العتبة يدويًا بدل المختارة من التحقق": "Set the threshold manually instead of using the one from validation", "بلاغات خارج الاختصاص يراجعها موظف": "Staff review reports outside jurisdiction",
    "وزن: عاجل عولج آليًا": "Weight: urgent handled automatically", "وزن: قسم خاطئ": "Weight: wrong department", "وزن: تصعيد غير لازم": "Weight: unneeded escalation", "وزن: مراجعة موظف": "Weight: staff review", "احفظ الإعدادات": "Save settings",
    "يرسل طلبًا صغيرًا إلى Gemini…": "Sending a small request to Gemini…", "الاتصال يعمل": "The connection works", "اسم النموذج يبدأ بـ gemini- كما يظهر في Google AI Studio.": "The model name starts with gemini-, as shown in Google AI Studio.",
    "حُفظت الإعدادات": "Settings saved", "تُطبق على البلاغات الجديدة. القرارات السابقة لا تتغير.": "They apply to new reports. Earlier decisions do not change.", "حالة Gemini والحفظ": "Gemini and storage status",
    "المفتاح": "Key", "موجود في ملف .env": "Found in the .env file", "غير موجود": "Missing", "طلبات اليوم": "Requests today", "حد الدقيقة": "Limit per minute", "رموز اليوم": "Tokens today", "ردود محفوظة": "Cached replies", "عتبة القرار": "Decision threshold",
    "حفظ البلاغات والصور": "Reports and photos are saved", "في Supabase": "in Supabase", "على هذا الجهاز": "on this computer", "اختيار يدوي من الإعدادات": "set manually in the settings", "مختارة من بيانات التحقق": "chosen from the validation data",
    "قيمة مبدئية قبل تشغيل التقييم": "initial value, before running the evaluation", "العتبة المحفوظة قيست بتعليمات سابقة": "The saved threshold was measured with earlier instructions",
    "العتبة المحفوظة قيست بمستوى تفكير مختلف": "The saved threshold was measured with a different thinking level", "إعداد مفتاح Gemini": "Setting up the Gemini key",
    "1. أنشئ مفتاحًا من Google AI Studio: https://aistudio.google.com/apikey": "1. Create a key in Google AI Studio: https://aistudio.google.com/apikey",
    "2. انسخ الملف .env.example إلى .env داخل مجلد المشروع.": "2. Copy .env.example to .env in the project folder.", "3. ضع المفتاح في السطر GEMINI_API_KEY=... ثم احفظ الملف.": "3. Put the key in the line GEMINI_API_KEY=... and save the file.",
    "4. أعد تشغيل التطبيق.": "4. Restart the app.",
}

_ERRORS = {
    "حدث خطأ غير متوقع": "An unexpected error occurred", "التفاصيل في نافذة التشغيل.": "See the terminal for details.", "يلزم نص أو صورة لتحليل البلاغ.": "Text or a photo is needed to analyse the report.",
    "تعذّر الاتصال بـ Gemini": "Could not connect to Gemini", "أعد المحاولة بعد قليل.": "Try again shortly.", "مفتاح Gemini غير موجود": "The Gemini key is missing", "أضف المفتاح إلى ملف .env ثم أعد تشغيل التطبيق.": "Add the key to the .env file, then restart the app.",
    "مفتاح Gemini غير صالح أو لا يملك الصلاحية": "The Gemini key is invalid or lacks permission", "تأكد من نسخ المفتاح كاملًا، ومن أن مشروعه مفعّل في Google AI Studio.": "Make sure the whole key was copied and its project is enabled in Google AI Studio.",
    "مكتبة google-genai غير مثبتة": "The google-genai library is not installed", "نفّذ: python -m pip install -r requirements.txt": "Run: python -m pip install -r requirements.txt", "النموذج المختار غير متاح": "The selected model is not available",
    "اختر نموذجًا آخر من الإعدادات أو غيّر GEMINI_MODEL.": "Choose another model in the settings or change GEMINI_MODEL.", "وصلت إلى حد الطلبات في الدقيقة": "The requests-per-minute limit was reached", "انتظر دقيقة ثم أعد المحاولة.": "Wait a minute, then try again.",
    "انتهت حصة اليوم من طلبات Gemini": "Today's Gemini quota has run out", "انتظر تجدد الحصة، أو اختر نموذجًا بحصة أكبر، أو فعّل الفوترة في مشروعك.": "Wait for the quota to renew, choose a model with a larger quota, or enable billing in your project.",
    "بلغ التطبيق حد الطلبات اليومي الذي ضبطته": "The app reached the daily request limit you set", "ارفع GEMINI_DAILY_REQUEST_LIMIT في ملف .env إن كانت حصتك تسمح.": "Raise GEMINI_DAILY_REQUEST_LIMIT in the .env file if your quota allows.",
    "استغرق Gemini وقتًا أطول من المسموح": "Gemini took longer than allowed", "أعد المحاولة، أو ارفع GEMINI_TIMEOUT_SECONDS.": "Try again, or raise GEMINI_TIMEOUT_SECONDS.", "لا يمكن الوصول إلى خوادم Gemini": "Cannot reach the Gemini servers",
    "تحقق من اتصال الإنترنت أو إعدادات الشبكة.": "Check the internet connection or network settings.", "خدمة Gemini غير متاحة مؤقتًا": "Gemini is temporarily unavailable", "أعد المحاولة بعد دقيقة.": "Try again in a minute.", "رفض Gemini الطلب": "Gemini refused the request",
    "قد لا يدعم النموذج المختار أحد الإعدادات، مثل GEMINI_THINKING_LEVEL.": "The selected model may not support one of the settings, such as GEMINI_THINKING_LEVEL.", "امتنع Gemini عن معالجة هذا المحتوى": "Gemini declined to process this content",
    "أعد صياغة البلاغ، أو أرسله ليراجعه موظف.": "Rephrase the report, or send it for staff review.", "أعاد Gemini ردًا غير مكتمل أو غير مطابق للصيغة": "Gemini returned an incomplete or malformed reply",
    "أعد المحاولة. لم يُستخدم الرد في أي قرار.": "Try again. The reply was not used in any decision.", "لم يكتمل تحليل Gemini": "The Gemini analysis did not finish",
    "تعذّر الوصول إلى Supabase": "Could not reach Supabase",
    "تحقق من الإنترنت. إن كان يعمل فافتح لوحة Supabase: المشروع المجاني يتوقف بعد فترة بلا استخدام ويُشغَّل منها. وإن كانت شبكتك بلا IPv6 فضع رابط Session pooler في SUPABASE_DB_URL.":
        "Check the internet connection. If it works, open the Supabase dashboard: free projects pause after a period without use and can be restarted there. If your network has no IPv6, put the Session pooler link in SUPABASE_DB_URL.",
    "رفض Supabase كلمة مرور قاعدة البيانات": "Supabase refused the database password",
    "راجع SUPABASE_DB_PASSWORD في ملف .env، أو عيّن كلمة جديدة من إعدادات قاعدة البيانات في لوحة Supabase.": "Check SUPABASE_DB_PASSWORD in the .env file, or set a new password in the database settings of the Supabase dashboard.",
    "لم يجد Supabase مشروعك من رابط قاعدة البيانات": "Supabase could not find your project from the database link",
    "تأكد من لوحة Supabase أن المشروع يعمل وليس متوقفًا، ثم انسخ SUPABASE_DB_URL من زر Connect مرة أخرى.": "Make sure the project is running in the Supabase dashboard, then copy SUPABASE_DB_URL from the Connect button again.",
    "جداول التطبيق ناقصة أو قديمة في مشروع Supabase": "The tables are missing or out of date in the Supabase project", "نفّذ ملفات supabase/migrations في محرر SQL داخل لوحة Supabase.": "Run the files in supabase/migrations in the SQL editor of the Supabase dashboard.",
    "لم يعد هذا البلاغ موجودًا. حدّث اللوحة.": "This report no longer exists. Refresh the board.", "رفضت قاعدة البيانات العملية": "The database refused the operation", "لم يُحفظ شيء. التفاصيل في نافذة التشغيل.": "Nothing was saved. See the terminal for details.",
    "رفض Supabase المفتاح السري": "Supabase refused the secret key", "راجع SUPABASE_SECRET_KEY في ملف .env. يبدأ المفتاح بـ sb_secret_.": "Check SUPABASE_SECRET_KEY in the .env file. The key starts with sb_secret_.",
    "تعذّر حفظ الصورة أو قراءتها في Supabase": "Could not save or read the photo in Supabase", "حاوية الصور غير موجودة في مشروع Supabase": "The photo bucket is missing in the Supabase project", "حاوية الصور مفتوحة للعامة": "The photo bucket is public",
}

PHRASES: dict[str, str] = (_GENERAL | _PAGES | _ACCOUNTS | _SETTINGS | _CITIZEN | _DEPARTMENTS | _DISTRICTS | _BOARD | _ANALYSIS | _EVALUATION | _SYSTEM | _ERRORS)

_ID = r"(\S+)"
_N = r"([\d.,]+)"
# عبارات فيها قيم متغيرة. كل مجموعة تُترجم بدورها إن كان لها مقابل.
PATTERNS: list[tuple[str, str]] = [
    (r"(\d+) أحرف على الأقل", "At least {0} characters"), (r"كلمة المرور (\d+) أحرف على الأقل\.", "The password must be at least {0} characters."),
    (rf"بلاغك {_ID}: (.+)", "Your report {0}: {1}"), (rf"وصلك رد على بلاغك {_ID}", "You have a reply on your report {0}"),
    (rf"بلاغ عاجل جديد {_ID}", "New urgent report {0}"), (rf"بلاغ جديد ينتظر المراجعة {_ID}", "New report waiting for review {0}"),
    (rf"استلمنا بلاغك برقم {_ID}", "We received your report. Its number is {0}"), (rf"تم استلام بلاغك برقم {_ID}\. إذا عندك بلاغ ثاني، اكتبه هنا\.", "We received your report. Its number is {0}. If you have another one, write it here."),
    (rf"حجم الصورة أكبر من {_N} ميجابايت\. صغّرها ثم أعد رفعها\.", "The image is larger than {0} MB. Make it smaller and upload it again."),
    (rf"حُفظت مراجعة البلاغ {_ID}", "Review of report {0} saved"), (rf"أُعيد تحليل البلاغ {_ID}", "Report {0} was analysed again"), (rf"لا يوجد بلاغ بالرقم {_ID}", "There is no report with the number {0}"),
    (rf"أُضيف {_N} بلاغ", "{0} reports added"), (rf"منها {_N} من الذاكرة المؤقتة دون طلب جديد\. بقي {_N} في الملف\.", "{0} of them came from the cache without a new request. {1} remain in the file."),
    (rf"أُزيل {_N} بلاغ من العينة", "{0} sample reports removed"), (r"زمن الرد ([\d.]+) ثانية\.", "Response time {0} s."), (rf"حُذف {_N} اقتباس لم يوجد حرفيًا في النص\.", "{0} quotes were removed because they are not in the text word for word."),
    (rf"رد النموذج {_ID} خلال ([\d.]+) ثانية\.", "The model {0} replied in {1} s."), (rf"الموظفون \({_N}\)", "Staff ({0})"), (rf"المواطنون \({_N}\)", "Citizens ({0})"),
    # التحليل
    (r"الأولوية (.+)", "Priority: {0}"), (rf"أوقفته {_N} من {_N} بوابات", "Stopped by {0} of {1} gates"), (r"العتبة ([\d.]+)", "Threshold {0}"), (r"العتبة ([\d.]+): (.+?)( وحدة)?", "Threshold {0}: {1}"),
    (r"رُصد: (.+)", "Found: {0}"), (r"([\d.]+) من حد أدنى ([\d.]+)", "{0}, minimum {1}"), (r"([\d.]+) أقل من الحد ([\d.]+)", "{0} is below the minimum {1}"),
    (r"يحتمل أكثر من تفسير: (.+) أو (.+)", "More than one reading is possible: {0} or {1}"), (r"ناقص: (.+)", "Missing: {0}"), (r"✓ (.+)", "✓ {0}"), (r"النص والصورة: (.+)", "Text and photo: {0}"),
    (r"من 100، (.+)", "of 100, {0}"), (rf"بلاغات تدريب مشابهة أُرسلت مع الطلب \({_N}\)", "Similar training reports sent with the request ({0})"),
    (r"العلامة الداكنة هي العتبة ([\d.]+)\. الثقة تقدير ذاتي يذكره Gemini، فلا تعني 0\.90 أن القرار صحيح بنسبة 90%\.", "The mark is the threshold {0}. Confidence is Gemini's own estimate, so 0.90 does not mean the decision is 90% likely to be right."),
    # اللوحة
    (rf"{_N} بلاغ بانتظار التحليل", "{0} reports are waiting for analysis"), (rf"{_N} من {_N} بلاغ", "{0} of {1} reports"), (rf"{_N} من {_N} بلاغ \(يظهر أول {_N}\)", "{0} of {1} reports (showing the first {2})"),
    (r"(.+): (\d+) من (\d+)", "{0}: {1} of {2}"), (r"المصدر: (.+)", "Source: {0}"), (r"الحي: (.+)", "District: {0}"), (r"الموقع: (.+)", "Location: {0}"), (rf"البلاغ {_ID}", "Report {0}"),
    (r"القسم من «([^»]+)» إلى «([^»]+)»", "Department from “{0}” to “{1}”"), (r"الاستعجال من «([^»]+)» إلى «([^»]+)»", "Urgency from “{0}” to “{1}”"),
    (r"(القسم من «[^»]+» إلى «[^»]+»)، (الاستعجال من «[^»]+» إلى «[^»]+»)", "{0}. {1}"), (r"(القسم|الاستعجال|الحالة): (.+?) ← (.+)", "{0}: {1} → {2}"), (r"ملاحظة: (.+)", "Note: {0}"), (rf"(مكرر|مترابط): {_ID}", "{0}: {1}"),
    (r"مقارنة قبل وبعد \((.+)\)", "Before and after ({0})"), (r"قبل: (.+)", "Before: {0}"), (r"بعد: (.+)", "After: {0}"),
    (rf"مكرر محتمل \({_N}\)", "Possible duplicates ({0})"), (rf"قد تعود لحادث واحد \({_N}\)", "May come from one incident ({0})"),
    (rf"عدد المجموعات {_N}، وعدد البلاغات في كل منها: (.+)\. الأصول محفوظة كلها ولا يُحذف شيء\.", "{0} groups, with this many reports each: {1}. All originals are kept and nothing is deleted."),
    (r"تشابه النص (\d+%)", "Text similarity {0}"), (r"الفارق (\d+) ساعة", "{0} h apart"), (r"الفارق (\d+) دقيقة", "{0} min apart"), (r"نفس الحي: (.+)", "Same district: {0}"),
    # التقييم وإعدادات النظام
    (r"(.+?) العدد (\d+)\. النموذج", "{0} Count {1}. Model"), (r"، العتبة ([\d.]+)، تاريخ التشغيل", ", threshold {0}, run on"), (r"الحقيقي (.+)، المتوقع (.+): (\d+)", "Actual {0}, predicted {1}: {2}"),
    (rf"{_N} من حد {_N}", "{0} of {1} allowed"), (rf"{_N} مدخلة، {_N} مخرجة", "{0} in, {1} out"), (rf"{_N} \(تُعاد دون طلب جديد\)", "{0} (reused without a new request)"), (r"(\d\.\d\d)، (.+)", "{0}, {1}"),
    (rf"العتبة المحفوظة تخص النموذج {_ID}", "The saved threshold belongs to the model {0}"), (r"قيمة مبدئية\. (.+)، فأعد التقييم", "initial value. {0}, so run the evaluation again"),
    (r"اجعل الحاوية (\S+) خاصة من صفحة Storage في لوحة Supabase\.", "Make the bucket {0} private from the Storage page of the Supabase dashboard."),
]
