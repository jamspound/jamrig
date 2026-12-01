# تسليم متابعة JAMRIG — بعد Sprint 6

**التاريخ:** 30 نوفمبر 2026
**حالة العمل:** أساس Sprint 6 منفذ ومختبر، رُفع إلى fork، وطلب الدمج مفتوح للمراجعة.

## الحالة الحالية في GitHub

- مجلد المشروع: `/home/ubuntu/jamrig`
- الفرع المحلي: `autocut-ai-studio`
- commit تنفيذ Sprint 6: `9851e92` — `feat: add sprint 6 cover seo and publishing foundations`؛ تلاه commit توثيق التسليم الحالي.
- commit Sprint 5 السابق: `a394218` — `feat: add sprint 5 timeline and visual options`
- الـremote الصحيح للرفع: `sprint6fork` → `https://github.com/dlailmofed-code/jamrig-sprint6`
- upstream الأصلي: `origin` → `https://github.com/jamspound/jamrig`، وصلاحية الحساب عليه قراءة فقط؛ لا تدفع إليه مباشرة.
- فرع fork `autocut-ai-studio` يتضمن commitَي Sprint 5 وSprint 6 وملف التسليم الحالي؛ استخدم `git log` لمعرفة أحدث HEAD.
- طلب الدمج مفتوح: [PR #1 إلى jamspound/jamrig](https://github.com/jamspound/jamrig/pull/1)، من `dlailmofed-code:autocut-ai-studio` إلى `jamspound:autocut-ai-studio`.
- لا تستخدم `--force`. ارفع أي متابعة على الفرع نفسه كي تظهر في PR: `git push sprint6fork HEAD:autocut-ai-studio`.

## ما أُنجز في Sprint 6

1. **Cover Studio foundation — `engine/cover_design.py`:** عقود `CoverCandidate` مرتبطة بمعرفات الأدلة، توليد 3–5 مرشحين غير معتمدين، وتقييم موزون بحسب المواصفة (وضوح القراءة 35%، الصدق 30%، وضوح الموضوع 20%، توافق العلامة 10%، الجاذبية 5%). يرندر Pillow مسودة PNG من إطار مصدر مع لوحة ألوان ونص. دعم النص العربي يستفيد من RAQM والخطوط المتوفرة محليًا.
2. **SEO evidence-first — `engine/seo.py`:** اقتراحات استخراجية محلية بلا اتصال أو نموذج توليدي، مع إحالات إلى الأدلة ومؤشرات مخاطر. يمكن أن تتضمن حتى ثلاثة عناوين متميزة حرفية، ووصفًا، وhook وكلمة مفتاحية وهاشتاغ ونص غلاف. لا توجد موافقة تلقائية أو وعود ترتيب/انتشار.
3. **حزم المنصات — `engine/publishing.py`:** إنشاء manifests مراجعة فقط لـYouTube وTikTok وFacebook وInstagram. لا تُنسخ ملفات المصدر ولا تُستدعى واجهات المنصات ولا يحدث رفع أو نشر. الحزمة تظل `user_approved: false` و`auto_upload: false` و`publish_ready: false`.
4. **تكامل خط المعالجة — `engine/pipeline.py`:** يحفظ `seo_plan.json` و`cover_plan.json` ومسودات `covers/*.png` و`publish_packages/<platform>/publish_package.json`، ويضيف مساراتها إلى `processing_report.json`. إذا لم توجد أدلة نصية/مشهدية، ينتج خططًا فارغة ويضع حواجز نشر مناسبة بدل اختلاق نصوص.
5. أضيفت مخططات JSON في `schemas/cover.schema.json` و`schemas/cover_plan.schema.json` و`schemas/seo.schema.json` و`schemas/publish_package.schema.json`، وأضيفت Pillow إلى `pyproject.toml` و`requirements.txt`.
6. حُدّثت `README.md` و`docs/IMPLEMENTATION_STATUS.md` و`docs/ROADMAP.md` لتوضيح ما يعمل وما لا يعمل.

## التحقق المنفذ

- `QT_QPA_PLATFORM=offscreen python3 -m pytest -q` — **144 اختبارًا ناجحًا**.
- `python3 -m compileall -q app core engine tests` — ناجح.
- `python3 -m app.cli process --help` — ناجح؛ لا توجد خيارات CLI جديدة لـSprint 6، فالخطط تُنشأ تلقائيًا أثناء المعالجة.
- فُحصت ملفات المخططات كـJSON، واجتازت مخططات Sprint 6 تحقق Draft 2020-12، واجتاز `git diff --check`.
- اختبار FFmpeg اصطناعي لمدة ثانيتين استخرج الإطارات فعليًا ورندر ثلاث صور غلاف عربية PNG بأبعاد 1280×720 عبر Pillow RAQM؛ الصور فُتحت بنجاح وبقيت غير معتمدة.

هذه اختبارات Sandbox/Linux. **لم** يُختبر الغلاف على فيديو إنتاج حقيقي، ولم تُختبر جودة التصميم بصريًا على محتوى إنتاجي، ولم يتم بناء/تشغيل مثبت Windows أو التحقق من الخطوط وRAQM على Windows.

## حدود مهمة — لا تبالغ في وصف المنجز

- ما أُنجز أساس pipeline/API، وليس واجهة Cover Studio تفاعلية أو محرر موافقة في GUI.
- الرندر يضيف النص واللوحات اللونية فقط؛ لا يزيل الخلفية، ولا يكتشف/يتتبع الوجوه أو اللاعب/الموضوع، ولا يضمن اختيار أفضل إطار.
- اقتراحات SEO استخراجية وليست ملائمة تلقائيًا لكل منصة. بعض الأنواع قد تكون قليلة أو غائبة حين لا يوفر المصدر أدلة كافية.
- لا يوجد تدفق اعتماد قابل للاستخدام للمستخدم داخل GUI؛ لا تغيّر بوابة عدم الاعتماد ولا تفعّل الرفع التلقائي ضمن متابعة بسيطة.
- Full Original يجب أن يبقى نسخة كاملة كما هو، دون معالجة أو قص أو حرق ترجمة غير معتمدة.
- لا تصف Timeline الحالي بأنه محرر كامل أو رندر متعدد المقاطع؛ كل Hook/Promo/Story ما يزال مقطع مصدر واحدًا وفق الحدود الموثقة في README.

## ما ينبغي أن يكمله وكيل AI التالي

1. راجع حالة [PR #1](https://github.com/jamspound/jamrig/pull/1)، وتعامل مع ملاحظات المراجعين، ثم ادفع التعديلات إلى `sprint6fork` على الفرع `autocut-ai-studio` دون force push.
2. نفّذ واجهة مراجعة واضحة في GUI لعرض SEO والأغلفة وصور PNG وإحالات الأدلة ودرجاتها ومؤشرات المخاطر، مع أفعال موافقة/رفض صريحة وسجل واضح. اربط الاعتماد بمعرفات الأدلة أو hashes الحالية كي لا تبقى الموافقة صالحة بعد تغيّر المصدر.
3. أضف اختبارًا تكامليًا لفيديو قصير يحتوي transcript وscene evidence، يتحقق من وجود ثلاثة عناوين عند توفر ثلاثة شواهد مستقلة، ومن إنشاء صور الأغلفة والحزم، ومن بقاء كل شيء غير معتمد حتى فعل المستخدم.
4. حسّن عرض العربية وتوازن الخط والتباين وتحديد منطقة النص على صور متنوعة، مع fallbacks واضحة عندما لا يتوفر خط عربي صالح. اختبر بصريًا على عينات فعلية مع الاحتفاظ بالأصل وعدم الإضرار به.
5. أضف تكييفًا لكل منصة فقط عندما تكون القواعد موثقة، مع إبقاء كل نص مسنودًا بالأدلة. اجعل manifest يوضح الموافقات المطلوبة وحالة الجودة بدقة. لا تنفذ رفعًا أو نشرًا تلقائيًا من دون تفويض منفصل وتصميم تأكيد مناسب.
6. أعد اختبار Linux الكامل، ثم نفذ اختبار فيديو حقيقي اختياريًا وبناء/تثبيت نظيف على Windows 10/11 قبل وصفه بأنه جاهز للإصدار. حدّث هذا الملف وسجل الحالة وREADME بما تم فعليًا.

## أوامر المتابعة الموصى بها

```bash
cd /home/ubuntu/jamrig
git status --short --branch
git log --oneline -5
QT_QPA_PLATFORM=offscreen python3 -m pytest -q
python3 -m compileall -q app core engine tests
python3 -m app.cli process --help
git diff --check
git push sprint6fork HEAD:autocut-ai-studio
```
