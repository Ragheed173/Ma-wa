# Ma'wa V3 — خطوات التسجيل والإعداد بالترتيب

كل الخدمات هنا لها طبقة مجانية حسب معلوماتي (تقريباً أكتوبر 2026). **شروط التسجيل وأسماء القوائم تتغير**، فإذا اختلف شي عن الوصف، اتبع الصفحة الرسمية، ولا تفعّل أي فوترة أو بطاقة بنكية إذا ما بدك.

**قواعد عامة**
- ما تحط أي مفتاح أو كلمة سر في المحادثة، ولا في Git، ولا في أي ملف داخل المستودع (المستودع عام).
- خزّن كل المفاتيح في مدير كلمات سر. بنحتاجها في مكانين: متغيرات البيئة على جهازك، و**GitHub Secrets**.
- حط كل شي بأقل صلاحية ممكنة (مستخدم لقاعدة `maawa_v3` فقط، مفتاح لحاوية واحدة فقط).

## أبسط مسار (جُرّب فعلاً، بدون أي حساب): Docker Mongo المحلي
المستودع فيه خدمة `mongodb` جاهزة في `docker-compose.yml` (على `127.0.0.1:27017`). V3 بيكتب فقط في قاعدة `maawa_v3`، فما بيلمس بيانات V1/V2.
1. شغّل `docker compose up -d mongodb` (أو استخدم الحاوية الشغالة أصلاً من مشروعك القديم).
2. اعمل ملف إعدادات **خارج المستودع**، مثلاً `~/v3env.sh`، فيه `MONGO_V3_URI` (يُبنى من `MONGO_ROOT_USERNAME`/`MONGO_ROOT_PASSWORD` تبعك، مع ترميز URL لكلمة السر)، و`V3_RAW_DIR`، و`V3_SECRET_KEY`، و`V3_INSECURE_COOKIES=1`، و`PYTHONPATH` يشير إلى مجلد `v3`.
3. `python -m maawa_v3 create-user NAME --role admin` ثم `discover` ثم `stage` ثم `mapping-review`.
4. `python v3/dev_server.py` وافتح `http://127.0.0.1:8000/admin`. (`gunicorn` ما بيشتغل على ويندوز.)

هاد المسار مناسب للتجربة المحلية فقط (بيستخدم مستخدم root). للنشر استخدم Atlas بمستخدمين بأقل صلاحية، كما بالخطوة 1.

## المسار الأدنى للنشر (ساعة تقريباً): Atlas + تشغيل محلي
بعد الخطوة 1 و6 بتقدر تشغّل الاكتشاف والمراجعة كلها على جهازك. باقي الخطوات إضافات.

---

## 1) MongoDB Atlas (مطلوب)
1. ادخل على حسابك الحالي في Atlas (نفس حساب V1). بتقدر تستخدم **نفس الـ cluster المجاني**: قاعدة `maawa_v3` منفصلة عن `maawa`. المساحة المجانية 512 ميغا مشتركة بين كل القواعد.
2. **Database Access ← Add New Database User**، وأنشئ مستخدمين بكلمات سر قوية مختلفة:
   - `v3_app`: صلاحية `readWrite` على قاعدة `maawa_v3` فقط (Specific Privileges).
   - `v3_readonly`: صلاحية `read` على `maawa_v3` فقط (للـ API العام).
   - لا تستخدم مستخدم V1 ولا تعطي أي منهم صلاحية على `maawa`.
3. **Network Access**: GitHub Actions وRender بعناوين IP متغيرة، فالخيار العملي هو السماح من أي مكان (`0.0.0.0/0`). هاد بيعتمد كلياً على قوة كلمة السر، فاستخدم كلمات عشوائية طويلة.
4. **Connect ← Drivers**: انسخ الـ connection string واستبدل `<password>`. بتحتاج اتنين:
   - `MONGO_V3_URI` (مستخدم `v3_app`)
   - `MONGO_V3_READONLY_URI` (مستخدم `v3_readonly`)
   - تأكد إن اسم القاعدة في آخر الرابط `maawa_v3` أو اتركه، الكود بيختار `maawa_v3` دائماً.

## 2) Cloudflare R2 (تخزين الملفات الخاصة؛ ممكن تأجله)
1. سجّل في Cloudflare، وافتح **R2 Object Storage**. **تحقق هل بيطلب بطاقة بنكية.** إذا طلب وما بدك، استخدم Backblaze B2 بدلاً (نفس الخطوات تقريباً، S3-compatible).
2. **Create bucket**: اسمه `maawa-v3-raw`. ممنوع تفعّل Public access أو `r2.dev` أبداً.
3. **Manage R2 API Tokens ← Create API token**: الصلاحية **Object Read & Write**، ومحدودة على هالـ bucket فقط.
4. سجّل: `Access Key ID`، `Secret Access Key`، و`Account ID`. القيم المطلوبة:
   - `R2_ENDPOINT_URL` = `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`
   - `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`
   - `R2_BUCKET` = `maawa-v3-raw`
5. قبل ما تعتمد: شوف حدود الطبقة المجانية الحالية (10 جيجا تقريباً) في صفحة الأسعار الرسمية.

بدون R2: ضع `V3_RAW_DIR` على مجلد **خارج** المستودع (مثل `~/maawa-raw`). الكود بيرفض مجلد داخل Git.

## 3) مفاتيح الذكاء الاصطناعي (اختياري)
**Gemini**
1. ادخل Google AI Studio بحساب جوجل، وأنشئ API key.
2. **لا تفعّل Cloud Billing** على المشروع: الطبقة المجانية بتسمح لجوجل تستخدم المحتوى لتحسين منتجاتها، وتفعيل الفوترة بيغيّر الشروط. اقرأ الشروط الحالية قبل أول استخدام.
3. اختر اسم نموذج من قائمة النماذج الحالية في التوثيق: `GEMINI_MODEL`. (أنا ما خمّنت اسم.)
4. `GEMINI_API_KEY`.

**Groq**
1. سجّل في console.groq.com وأنشئ API key.
2. **اقرأ شروط استخدام البيانات عندهم قبل أول طلب** (ما تأكدت منها).
3. اختر نموذج: `GROQ_MODEL`، و`GROQ_API_KEY`.

تذكير: لا يُرسل لأي منهما إلا بيانات مصدر رخصته `cleared`.

## 4) ReliefWeb (اختياري، بس بيفتح تقارير مئات المنظمات)
ReliefWeb بيطلب **اسم تطبيق مسجّل (appname)**. ادخل على صفحة توثيق الـ API عندهم واطلب appname واتبع تعليماتهم (ممكن ياخد وقت للموافقة). بعد ما توصلك: `RELIEFWEB_APPNAME`.

## 5) GitHub Secrets (للفحص اليومي التلقائي)
مستودع `ma-wa` ← **Settings ← Secrets and variables ← Actions ← New repository secret**. أضف بنفس الأسماء:
`MONGO_V3_URI`, `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `RELIEFWEB_APPNAME`.

تنبيه: الجدولة اليومية بتشتغل **فقط بعد ما ملف الـ workflow يكون على `main`** (قرار معلق لحد ما يخلص تقييم المساق). قبلها شغّل الاكتشاف يدوياً من تبويب Actions (Run workflow) أو من جهازك.

## 6) جهازك: أول تشغيل
```bash
git fetch origin claude/pensive-davinci-0ezqem && git checkout claude/pensive-davinci-0ezqem
python -m venv .venv && source .venv/bin/activate
pip install -r v3/requirements.txt

export PYTHONPATH=v3
export MONGO_V3_URI='...'                 # من الخطوة 1
export V3_RAW_DIR="$HOME/maawa-raw"       # أو متغيرات R2 من الخطوة 2
# (اختياري) GEMINI_*, GROQ_*, RELIEFWEB_APPNAME

(cd v3 && python -m unittest discover -s tests)                   # لازم تنجح كلها (181 اختبار)
python -m maawa_v3 create-user YOURNAME --role admin               # بيسأل عن كلمة السر (12 حرف على الأقل)
python -m maawa_v3 discover
python -m maawa_v3 stage            # أو: stage --ai
```
على Windows استخدم `set` بدل `export`، و`.venv\Scripts\activate`.

شغّل الواجهة محلياً:
```bash
export V3_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
export V3_INSECURE_COOKIES=1              # محلياً فقط، لأن http بدون HTTPS
python v3/dev_server.py        # ويندوز (أو gunicorn --chdir v3 wsgi:app --bind 127.0.0.1:8000 على لينكس)
```
افتح `http://127.0.0.1:8000/admin` (الإدارة) و`/v3/map` (الخريطة العامة).

## 7) قبل أي نشر: مراجعة الرخص
افتح `config/sources.yaml` لكل مصدر، واقرأ شروط الناشر، وعدّل:
```yaml
license: {status: cleared_aggregates_only, terms: "...", attribution: "...", reviewed_by: "اسمك", reviewed_on: "2026-12-xx"}
publishable: true
```
(`cleared_aggregates_only` = بتنشر مجاميع بالشهر والمحافظة فقط، وهاد اللي بينشره V3 أصلاً.) بدون هالخطوة ما رح يدخل أي مصدر بأي إصدار.

ثم من الواجهة: **Inbox** ← أكد ربط الأعمدة لكل مصدر جديد ← **Build** ← راجع صفحة الإصدار ← اكتب رقم الإصدار واضغط **Approve** ← **Publish**.

## 8) Render (اختياري: نشر الواجهة والخريطة على الإنترنت)
أنشئ خدمة **Web Service جديدة منفصلة** عن خدمة V1 (لا تعدّل خدمة V1).
- Repository: نفس المستودع، Branch: فرع V3 (مش `main`).
- Runtime: Python 3. Build command: `pip install -r v3/requirements.txt`
- Start command: `gunicorn --chdir v3 wsgi:app`
- Environment variables: `MONGO_V3_URI`, `MONGO_V3_READONLY_URI`, `V3_SECRET_KEY` (قيمة عشوائية طويلة)، وأي من R2/AI. **لا تضع `V3_INSECURE_COOKIES`**.
- الطبقة المجانية بتنام بعد خمول، فأول طلب بيتأخر.
- أنشئ حساب الأدمن مرة وحدة من جهازك (الخطوة 6) بنفس `MONGO_V3_URI`.

## ترتيب مقترح
1 (Atlas) ← 6 (تشغيل محلي) ← 7 (رخصة مصدر واحد) ← تجربة كاملة محلياً ← 2 (R2) ← 5 (Secrets) ← 3 و4 (AI وReliefWeb) ← 8 (Render).
