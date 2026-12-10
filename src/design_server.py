#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eit-design-mcp — the myeight web-design MCP server (port 8801, stdlib-only)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_lib import McpServer, text_result, sibling_call  # noqa: E402
import knowledge as K  # noqa: E402

S = McpServer(
    name='eit-design-mcp',
    title='سرور ام‌سی‌پی طراحی سایت ایت',
    port=8801,
    version='2.0.0',
    instructions='ابزارهای پروژه و استاندارد طراحی سایت با خروجی فارسی از ایت. '
                 'برای برآورد quote_estimator، برای قواعد اجزا component_guidelines و برای متا از پل seo_meta_for_page استفاده کنید.',
)


# ---------------------------------------------------------------- quote_estimator
@S.tool(
    'quote_estimator',
    'برآورد اولیهٔ قیمت و زمان پروژه بر اساس تعرفه‌های مکتوب ایت.',
    {'type': 'object', 'properties': {
        'site_type': {'type': 'string', 'enum': ['landing', 'corporate', 'shop'],
                      'description': 'نوع سایت: لندینگ، شرکتی یا فروشگاه'},
        'pages': {'type': 'integer', 'description': 'تعداد تقریبی صفحه‌ها'},
        'features': {'type': 'array', 'items': {'type': 'string'},
                     'description': 'قابلیت‌های ویژه: blog, multilingual, booking, panel, payment, crm'}},
     'required': ['site_type']},
)
def quote_estimator(site_type: str, pages: int = 5, features=None):
    t = next((x for x in K.TARIFFS if x['type'] == site_type), None)
    if not t:
        return text_result('site_type باید یکی از landing/corporate/shop باشد.', error=True)
    feats = features or []
    extra = []
    add_weeks = 0
    for f in feats:
        row = next((a for a in K.FEATURE_ADDONS if a[0] == f), None)
        if row:
            extra.append(f'{row[1]}: {row[2]}')
            add_weeks += 1 if f in ('blog', 'multilingual', 'booking') else 0
    p = max(1, min(int(pages or 1), 60))
    if site_type == 'landing' and p > 3:
        extra.append('لندینگ تک‌صفحه‌ای است؛ با این تعداد صفحه، مسیر «شرکتی» منطقی‌تر است.')
    weeks_lo, weeks_hi = t['weeks'].split(' تا ')[0], t['weeks'].split(' تا ')[-1] if ' تا ' in t['weeks'] else 'قرارداد'
    out = [f'برآورد اولیهٔ پروژه ({t["label"]})', '─' * 44,
           f'قیمت شروع: {t["from"]}',
           f'تعداد صفحه‌های اعلامی: {p}',
           f'بازهٔ تحویل پایه: {t["weeks"]}']
    if extra:
        out.append('')
        out.append('قابلیت‌های اعلامی:')
        out += [f'- {e}' for e in extra]
        if add_weeks:
            out.append(f'اضافهٔ زمان تقریبی قابلیت‌ها: حدود {add_weeks} هفته')
    out += ['─' * 44,
            'این برآورد «اولیه» است؛ برآورد مکتوب و نهایی بعد از جلسهٔ رایگان و فهرست دقیق تحویل‌ها صادر می‌شود.',
            'قیمت شروع با شرایط قرارداد شامل طراحی اختصاصی، ریسپانسیو کامل و سئوی پایه است.',
            f'برای برآورد مکتوب رایگان: بات تلگرام {K.BOT_URL} یا تلفن {K.PHONE_FA}',
            'صفحهٔ تعرفه‌ها: https://myeight.digital/pricing/']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- stack_recommender
@S.tool(
    'stack_recommender',
    'پیشنهاد فناوری ساخت بر اساس توضیح پروژه و سطح بودجه؛ با دلیل مکتوب.',
    {'type': 'object', 'properties': {
        'project_desc': {'type': 'string', 'description': 'توضیح چند خطی پروژه به فارسی'},
        'budget_level': {'type': 'string', 'enum': ['low', 'mid', 'high'],
                         'description': 'سطح بودجه: کم، میانه، بالا'}},
     'required': ['project_desc']},
)
def stack_recommender(project_desc: str, budget_level: str = 'mid'):
    d = project_desc
    shop = any(w in d for w in ('فروشگاه', 'سبد', 'پرداخت', 'محصول', 'انبار'))
    app = any(w in d for w in ('اپلیکیشن', 'اپ ', 'موبایل', 'اندروید', 'آیفون'))
    simple = any(w in d for w in ('معرفی', 'بروشور', 'کاتالوگ', 'تک‌صفحه', 'لندینگ'))
    content = any(w in d for w in ('مقاله', 'وبلاگ', 'اخبار', 'آموزش'))
    out = ['پیشنهاد فناوری (بر اساس توضیح شما)', '─' * 44]
    if simple and budget_level == 'low' and not shop:
        out.append('پیشنهاد اول: سایت‌ساز یا لندینگ تک‌صفحه‌ای سریع.')
        out.append('دلیل: هدف معرفی است و قابلیت سفارشی سنگینی در نقشه نیست؛ هزینهٔ ساخت اختصاصی توجیه ندارد.')
        out.append('مرز: اگر بعدا فروش یا سئوی جدی اضافه شد، به مسیر بعدی کوچ کنید.')
    elif shop:
        out.append('پیشنهاد اول: فروشگاه‌ساز اختصاصی ایت یا وردپرس + ووکامرس با تنظیمات سرعت.')
        out.append('دلیل: سبد خرید، درگاه پرداخت ایرانی، انبار و صفحهٔ محصول بهینه باید از روز اول درست بسته شود.')
        out.append('بعد از تحویل: پنل فارسی مدیریت محصول و آموزش تیم فروش.')
    elif app:
        out.append('پیشنهاد اول: نسخهٔ وب پیشرفتهٔ قابل‌نصب (PWA) را اول بسنجید، سپس اپ فرا-پلتفرم.')
        out.append('دلیل: خیلی از نیازهای «اپ» با آیکون نصب، اعلان و سرعت وب پوشش داده می‌شود؛ هزینه و نگهداری کمتر.')
        out.append('اگر قابلیت عمیق گوشی لازم است (دوربین، GPS، آفلاین کامل): اپ فرا-پلتفرم با تیم اختصاصی.')
    elif content or budget_level == 'mid':
        out.append('پیشنهاد اول: سایت اختصاصی سبک (مثلا Next.js یا وردپرس با قالب اختصاصی بهینه).')
        out.append('دلیل: محتوای فعال دارید؛ ساختار سئو و سرعت باید از روز اول درست باشد و پنل فارسی برای تیم محتوا لازم است.')
    else:
        out.append('پیشنهاد اول: توسعهٔ اختصاصی کامل با معماری رشدپذیر.')
        out.append('دلیل: بودجهٔ بالا و نیاز سفارشی یعنی سایت وسیلهٔ درآمد است؛ مالکیت کامل کد و بی‌مرزی قالب ارزش دارد.')
    out += ['─' * 44,
            'قاعدهٔ کلی ایت: مسیری را بخرید که رشد را می‌پذیرد؛ مهاجرت بعدی همیشه گران‌تر از انتخاب درستِ اول است.',
            f'برای تصمیم با پروژهٔ واقعی‌تان: بات تلگرام {K.BOT_URL} | تعرفه‌ها: https://myeight.digital/pricing/']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- design_tokens
@S.tool(
    'design_tokens',
    'توکن‌های برند ایت (رنگ، فونت، فاصله) به‌شکل JSON برای یکدستی طراحی.',
    {'type': 'object', 'properties': {}},
)
def design_tokens():
    tokens = {
        'brand': 'EIGHT (ایت)', 'site': K.SITE,
        'color': {
            'primary': '#0f766e', 'primaryDark': '#115e59', 'accent': '#f59e0b',
            'ink': '#0f172a', 'ink2': '#334155', 'muted': '#64748b',
            'line': '#dbe4ee', 'surface': '#f6fafc', 'white': '#ffffff',
            'error': '#dc2626', 'ok': '#16a34a'},
        'font': {
            'family': 'Vazirmatn', 'fallback': 'system-ui, sans-serif',
            'digits': 'Persian digits preferred (۰۱۲۳۴۵۶۷۸۹)'},
        'radius': {'sm': '6px', 'md': '10px', 'lg': '12px'},
        'spacing_unit': '4px',
        'rtl': True,
        'guidelines': ['جهت راست‌به‌چپ در همهٔ حالت‌ها تست شود', 'کنتراست متن حداقل ۴.۵ به ۱',
                       'حداقل اندازهٔ متن ۱۴px روی موبایل', 'نیم‌فاصلهٔ استاندارد در متن‌ها'],
    }
    return text_result(json.dumps(tokens, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- component_guidelines
@S.tool(
    'component_guidelines',
    'دستورالعمل ساخت اجزای سایت با قواعد فارسی، موبایل و دسترس‌پذیری.',
    {'type': 'object', 'properties': {
        'component': {'type': 'string', 'enum': ['header', 'hero', 'contact-form', 'pricing-table',
                                                 'product-card', 'footer', 'faq', 'article'],
                      'description': 'نام جزء'}},
     'required': ['component']},
)
def component_guidelines(component: str):
    G = {
        'header': ['ارتفاع ۶۴px دسکتاپ؛ منوی موبایل با دکمهٔ حداقل ۴۴px',
                   'رنگ متن با کنتراست ۴.۵:۱؛ حالت هاور و فوکوس برای همهٔ لینک‌ها',
                   'CTA اصلی (مشاوره) در دید اول؛ لینک تلفن tel: برای موبایل',
                   'RTL: لوگو سمت راست، منو پس از لوگو؛ در موبایل کشو از راست باز شود'],
        'hero': ['یک پیام اصلی + یک پیام پشتیبان؛ بدون شعار انتزاعی',
                 'دو دکمه: اقدام اصلی (درخواست مشاوره) و اقدام ثانویه (نمونه‌کارها)',
                 'ارتفاع نه بیشتر از ۷۰vh موبایل؛ متن روی تصویر با پس‌زمینهٔ نیمه‌شفاف و کنتراست کافی',
                 'اعداد فارسی و نیم‌فاصلهٔ درست در متن'],
        'contact-form': ['حداکثر ۵ فیلد در نسخهٔ اول؛ هر فیلد با label دیده‌شده (نه فقط placeholder)',
                         'اعتبارسنجی با پیام فارسی مشخص زیر فیلد؛ نوع کیبورد درست برای تلفن',
                         'پیام موفقیت شفاف: چه شد و پاسخ تا کی می‌آید؛ بعد از ارسال، لینک بات تلگرام برای پاسخ سریع‌تر پیشنهاد شود',
                         'ضد اسپم: توکن فرم + محدودیت نرخ؛ بدون CAPTCHA مزاحم'],
        'pricing-table': ['سه ستون یا کمتر روی موبایل؛ ستون‌ها عمیق نشوند',
                          'هر پلن: قیمت شروع فارسی، فهرست تحویل‌ها، یک دکمهٔ اقدام',
                          'عبارت «از» برای قیمت شروع اجباری؛ بدون عدد پنهان',
                          'مقایسه با جدول همان سبک سایت (خط #dbe4ee، هدر #0f766e)'],
        'product-card': ['عکس با نسبت ثابت و alt فارسی توصیفی',
                         'قیمت با اعداد فارسی و واحد تومان؛ وضعیت موجودی شفاف',
                         'دکمهٔ اقدام اصلی برای همهٔ کارت‌ها یکجا؛ اندازهٔ لمسی ۴۴px',
                         'متن توضیح حداکثر دو خط؛ جزئیات در صفحهٔ محصول'],
        'footer': ['سه ستون: خدمات، دسترسی سریع، اطلاعات تماس (NAP کامل)',
                   'همهٔ مسیرهای تماس: تلفن tel:، واتساپ، تلگرام، بله — با آدرس دقیق',
                   'لینک بات مشاورهٔ تلگرام ' + K.BOT_URL + ' برجسته',
                   'کپی‌رایت فارسی + لینک‌های حقوقی'],
        'faq': ['پرسش‌ها واقعی (از گفت‌وگوی مشتری)؛ هر پاسخ ۲ تا ۴ جمله',
                'جزء بازشدنی با کل کارد قابل‌کلیک و aria-expanded',
                'اسکیمای FAQPage فقط برای پرسش‌های نمایش‌داده‌شده',
                'در پایان FAQ یک راه تماس سریع بگذارید'],
        'article': ['عنوان H1 یکتا؛ ساختار H2/H3 منطقی و تو در تو صحیح',
                    'پاراگراف ۳ تا ۵ جمله؛ توضیح اصطلاح در اولین کاربرد',
                    'عکس‌ها با alt فارسی و اندازهٔ بهینه؛ جعبهٔ پاسخ کوتاه در صدر برای GEO',
                    'در پایان: پرسش‌های متداول + جعبهٔ مشاوره با لینک بات تلگرام'],
    }
    if component not in G:
        return text_result('component باید یکی از: header, hero, contact-form, pricing-table, product-card, footer, faq, article باشد.', error=True)
    out = [f'دستورالعمل جزء «{component}» — قواعد ایت', '']
    out += [f'{i}. {g}' for i, g in enumerate(G[component], 1)]
    out += ['', 'همهٔ اجزا: تست روی موبایل واقعی + صفحه‌خوان پایه + حالت RTL.']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- accessibility_checklist
@S.tool(
    'accessibility_checklist',
    'چک‌لیست دسترس‌پذیری (WCAG ساده‌شده) به فارسی؛ قابل اجرا صفحه‌به‌صفحه.',
    {'type': 'object', 'properties': {
        'detail': {'type': 'string', 'description': '«short» برای نسخهٔ کوتاه'}},
     'required': []},
)
def accessibility_checklist(detail: str = 'short'):
    short = ['همهٔ عکس‌های معنادار متن جایگزین فارسی دارند',
             'ترتیب هدینگ‌ها درست است (H1 یکتا، H2 زیر H1)',
             'کنتراست متن و پس‌زمینه حداقل ۴.۵ به ۱',
             'همهٔ فرم‌ها label دیده‌شده و پیام خطای مشخص دارند',
             'همهٔ کارها با کیبورد ممکن است (تب، اینتر، اسکیپ)',
             'لینک‌ها متن معنادار دارند (نه «اینجا کلیک کنید»)',
             'سایت در بزرگ‌نمایی ۲۰۰٪ و بدون رنگ قابل استفاده است']
    full = short + [
        'اувافوکوس کاملا دیده می‌شود؛ هیچ عنصری فوکوس را قفل نمی‌کند',
        'جزوه‌های بازشدنی با aria-expanded وضعیت را اعلام می‌کنند',
        'ویدیوها زیرنویس دارند؛ صوت‌ها متن جایگزین',
        'خطاهای فرم با role="alert" اعلام می‌شوند',
        'جدول‌ها هدر معنایی (th) دارند',
        'انیمیشن‌ها با prefers-reduced-motion خاموش می‌شوند',
        'زبان صفحه در <html lang="fa" dir="rtl"> مشخص است']
    items = short if detail == 'short' else full
    out = ['چک‌لیست دسترس‌پذیری ایت (' + ('کوتاه' if detail == 'short' else 'کامل') + ')', '']
    out += [f'☐ {x}' for x in items]
    out += ['', 'فایدهٔ دوگانه: رعایت این چک‌ها هم برای کاربران با محدودیت است هم سیگنال کیفیت برای گوگل.',
            'برای اجرای خودکار، همین چک‌لیست را ایجنت با ابزارهای بررسی صفحه اجرا کند و موارد انسانی را بپرسد.']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- ui_pattern
@S.tool(
    'ui_pattern',
    'الگوی ساختار صفحات رایج (لندینگ، صفحهٔ محصول، فروشگاه، داشبورد، مقاله) به فارسی.',
    {'type': 'object', 'properties': {
        'pattern': {'type': 'string', 'enum': ['landing', 'product-page', 'shop', 'dashboard', 'article'],
                    'description': 'نوع صفحه'}},
     'required': ['pattern']},
)
def ui_pattern(pattern: str):
    P = {
        'landing': ['۱. هدر: لوگو + منوی کوتاه + دکمهٔ مشاوره',
                    '۲. هیرو: پیام اصلی + دو دکمه + نشانه‌های اعتماد',
                    '۳. خدمات: سه تا شش کارت کوتاه با لینک صفحهٔ خدمت',
                    '۴. نمونه‌کارها: سه پروژهٔ واقعی با عکس و نتیجهٔ عددی',
                    '۵. مراحل کار: پنج قدم از مشاوره تا پشتیبانی',
                    '۶. پرسش‌های متداول (چهار تا شش مورد)',
                    '۷. جعبهٔ مشاورهٔ نهایی با هر سه راه تماس'],
        'product-page': ['۱. گالری عکس سمت چپ (در RTL سمت چپ = پایان بصری)، مشخصات سمت راست',
                         '۲. عنوان محصول + قیمت فارسی + وضعیت موجودی',
                         '۳. دکمهٔ افزودن به سبد (لمسی ۴۴px) + اطلاعات ارسال',
                         '۴. توضیح کامل با جدول مشخصات',
                         '۵. نظرات کاربران + پرسش‌های متداول محصول',
                         '۶. محصولات مرتبط (سه تا چهار مورد)'],
        'shop': ['۱. هدر با جست‌وجوی برجسته و سبد خرید',
                 '۲. دسته‌بندی‌ها به‌شکل کارت تصویری',
                 '۳. فهرست محصولات با فیلترهای ساده (قیمت، دسته، موجودی)',
                 '۴. مرتب‌سازی و صفحه‌بندی بدون تغییر آدرس‌های ایندکس‌پذیر',
                 '۵. بنر فصلی در جای مشخص و بی‌دردسر',
                 '۶. فوتر با NAP کامل و مسیرهای تماس'],
        'dashboard': ['۱. نوار کنار راست (RTL) با آیتم‌های کم و شفاف',
                      '۲. کارت‌های آمار بالای صفحه: سه تا چهار عدد کلیدی',
                      '۳. جدول اصلی با ستون‌های حداقلی و جست‌وجو',
                      '۴. عملیات پرتکرار یک‌کلیکی؛ عملیات خطرناک با تأیید دو مرحله‌ای',
                      '۵. حالت خالی شفاف: وقتی داده نیست، بگو چه باید کرد'],
        'article': ['۱. عنوان H1 + تاریخ فارسی + زمان مطالعه',
                    '۲. جعبهٔ پاسخ کوتاه (GEO) در صدر',
                    '۳. فهرست مطالب برای مقاله‌های بلند',
                    '۴. بدنه با H2/H3، عکس‌های الت‌دار و جدول در جای درست',
                    '۵. پرسش‌های متداول واقعی در پایان',
                    '۶. جعبهٔ مشاوره با لینک بات تلگرام و تلفن'],
    }
    if pattern not in P:
        return text_result('pattern باید یکی از: landing, product-page, shop, dashboard, article باشد.', error=True)
    out = [f'الگوی صفحهٔ «{pattern}» — ساختار پیشنهادی ایت', '']
    out += P[pattern]
    out += ['', 'قاعدهٔ مشترک: RTL کامل، اعداد فارسی، لینک بات مشاورهٔ ' + K.BOT_URL + ' در نقطهٔ تصمیم.']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- project_brief
@S.tool(
    'project_brief',
    'پرسش‌نامهٔ پروژه برای جلسهٔ اول؛ خروجی را پر کنید تا برآورد دقیق شود.',
    {'type': 'object', 'properties': {
        'kind': {'type': 'string', 'enum': ['website', 'shop', 'seo', 'app'],
                 'description': 'نوع پروژه'}},
     'required': ['kind']},
)
def project_brief(kind: str):
    BASE = ['۱. کسب‌وکار شما در دو جمله چه می‌کند و مشتری دقیقش کیست؟',
            '۲. سه هدف اصلی سایت/پروژه چیست؟ (فروش، اعتماد، اطلاعات، نوبت‌دهی...)',
            '۳. نمونه‌های سایت‌هایی که دوست دارید و چرا؟',
            '۴. محتوا (متن و عکس) آماده است یا باید ساخته شود؟',
            '۵. بودجهٔ واقع‌بینانه و ضرب‌الاجل؟',
            '۶. دسترسی‌های لازم: دامنه با شماست؟ هاست دارید؟']
    EXTRA = {
        'website': ['۷. فهرست صفحه‌های موردنیاز؟', '۸. قابلیت خاص: نوبت‌دهی، چندزبانه، وبلاگ؟'],
        'shop': ['۷. تعداد محصولات و نحوهٔ قیمت‌گذاری؟', '۸. درگاه پرداخت و روش ارسال؟', '۹. همگام‌سازی با انبار یا حسابداری؟'],
        'seo': ['۷. آدرس فعلی سایت و سه کلمهٔ کلیدی هدف؟', '۸. رقبایی که حس می‌کنید جلوی شما هستند؟', '۹. سابقهٔ کارهای سئویی قبلی؟'],
        'app': ['۷. قابلیت‌های گوشی لازم: دوربین، GPS، اعلان، آفلاین؟', '۸. انتشار در کدام استورها؟', '۹. نسخهٔ وب هم لازم است؟'],
    }
    if kind not in EXTRA:
        return text_result('kind باید یکی از: website, shop, seo, app باشد.', error=True)
    out = [f'پرسش‌نامهٔ پروژه ({kind}) — جلسهٔ اول ایت', '']
    out += BASE + EXTRA[kind]
    out += ['', 'پاسخ‌ها را بنویسید؛ در جواب، فهرست تحویل‌ها + بازهٔ قیمت + زمان‌بندی مکتوب می‌گیرید.',
            f'ارسال پاسخ‌ها: بات تلگرام {K.BOT_URL} | تلفن {K.PHONE_FA}']
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- bridge tool
@S.tool(
    'seo_meta_for_page',
    'پل به سرور ام‌سی‌پی سئو ایت: تولید عنوان و توضیح متای استاندارد از سرور خواهر.',
    {'type': 'object', 'properties': {
        'keyword': {'type': 'string', 'description': 'کلمهٔ کلیدی اصلی'},
        'page_type': {'type': 'string', 'enum': ['service', 'article', 'product', 'learn', 'local'],
                      'description': 'نوع صفحه'}},
     'required': ['keyword']},
)
def seo_meta_for_page(keyword: str, page_type: str = 'service'):
    out = sibling_call(8802, 'generate_meta', {'keyword': keyword, 'page_type': page_type})
    return text_result('پل از سرور طراحی به سرور سئو ایت:\n\n' + out)


# ---------------------------------------------------------------- resources
@S.resource('myeight://design-checklist', 'چک‌لیست کیفیت تحویل پروژهٔ ایت')
def _r1():
    return '\n'.join([
        'چک‌لیست تحویل پروژهٔ ایت:',
        '۱. تست موبایل واقعی روی حداقل دو دستگاه',
        '۲. سرعت: صفحهٔ اصلی زیر ۳ ثانیه روی اینترنت موبایل',
        '۳. همهٔ فرم‌ها تست ارسال واقعی + ایمیل رسید',
        '۴. عکس‌ها بهینه با الت فارسی',
        '۵. سئوی پایه: عنوان/توضیح/H1/canonical همهٔ صفحه‌ها',
        '۶. آموزش پنل + ویدیوهای راهنما تحویل شده',
        '۷. بک‌آپ اولیه گرفته شده',
    ])


@S.resource('myeight://brand-tokens', 'توکن‌های برند ایت')
def _r2():
    return json.dumps({
        'primary': '#0f766e', 'accent': '#f59e0b', 'ink': '#0f172a',
        'font': 'Vazirmatn', 'rtl': True, 'radius': '12px'}, ensure_ascii=False)


@S.resource('myeight://services', 'فهرست خدمات ایت با آدرس صفحات')
def _r3():
    return K.services_catalog()


@S.resource('myeight://nap', 'اطلاعات تماس رسمی ایت (NAP)')
def _r4():
    return '\n'.join(f'{k}: {v}' for k, v in K.NAP.items())


@S.resource('myeight://faq', 'پاسخ‌های آمادهٔ پرسش‌های پرتکرار مشتری')
def _r5():
    return K.fa_text()



# ---------------- v2.0.0 additions: real design-computation tools ----------------
def _hex_rgb(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if len(h) != 6 or any(c not in '0123456789abcdefABCDEF' for c in h):
        return None
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _luminance(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(a, b):
    la, lb = _luminance(a), _luminance(b)
    lo, hi = min(la, lb), max(la, lb)
    return (hi + 0.05) / (lo + 0.05)


@S.tool(
    'contrast_checker',
    'محاسبهٔ واقعی نسبت کنتراست دو رنگ طبق WCAG 2.1 با حکم AA/AAA برای متن عادی و بزرگ.',
    {'type': 'object', 'properties': {
        'fg': {'type': 'string', 'description': 'رنگ متن، مثل #101828'},
        'bg': {'type': 'string', 'description': 'رنگ پس‌زمینه، مثل #f5f8ff'}},
     'required': ['fg', 'bg']},
)
def contrast_checker(fg: str, bg: str):
    a, b = _hex_rgb(fg), _hex_rgb(bg)
    if not a or not b:
        return text_result('رنگ را مثل #101828 یا #fff بدهید (هگز معتبر).', error=True)
    r = _ratio(a, b)
    aa = r >= 4.5
    aa_l = r >= 3.0
    aaa = r >= 7.0
    lines = [f'نسبت کنتراست: {r:.2f}:1',
             f'متن عادی AA (۴.۵): ' + ('می‌گذرد ✓' if aa else 'رد ✗'),
             f'متن بزرگ AA (۳.۰): ' + ('می‌گذرد ✓' if aa_l else 'رد ✗'),
             f'متن عادی AAA (۷.۰): ' + ('می‌گذرد ✓' if aaa else 'رد ✗')]
    if not aa:
        rw = _ratio((255, 255, 255), b) if _ratio((255, 255, 255), b) > _ratio((0, 0, 0), b) else None
        cand = '#ffffff' if _ratio((255, 255, 255), b) >= 4.5 else '#000000'
        lines.append(f'پیشنهاد: متن {cand} روی همین پس‌زمینه نسبت {_ratio(_hex_rgb(cand), b):.2f}:1 می‌دهد.')
    return text_result('\n'.join(lines))


@S.tool(
    'type_scale',
    'تولید مقیاس تایپوگرافی ماژولار با نسبت هندسی و نگاشت کاربردی h1 تا بدنه.',
    {'type': 'object', 'properties': {
        'base': {'type': 'number', 'description': 'اندازهٔ پایه به پیکسل (پیش‌فرض ۱۶)'},
        'ratio': {'type': 'number', 'description': 'نسبت ماژولار مثل 1.25 یا 1.333'},
        'steps': {'type': 'integer', 'description': 'تعداد پله‌ها (۴ تا ۸)'}},
     'required': []},
)
def type_scale(base: float = 16, ratio: float = 1.25, steps: int = 6):
    steps = max(4, min(8, int(steps)))
    if not (1.1 <= ratio <= 1.618):
        return text_result('نسبت را بین ۱٫۱ تا ۱٫۶۱۸ بدهید (مثل 1.25).', error=True)
    usage = ['body', 'small-heading', 'h4', 'h3', 'h2', 'h1', 'hero', 'display']
    rows = []
    for i in range(steps):
        px = round(base * (ratio ** i))
        rows.append(f'{usage[i]:<13} {px:>3}px  /  {px / base:.3f}rem')
    return text_result('مقیاس تایپوگرافی (پایهٔ ' + str(int(base)) + 'px، نسبت ' + str(ratio) + '):\n' + '\n'.join(rows))


@S.tool(
    'palette_builder',
    'ساخت پالت هماهنگ از یک رنگ پایه با قاعدهٔ ۶۰-۳۰-۱۰ و بررسی کنتراست متن.',
    {'type': 'object', 'properties': {
        'base_hex': {'type': 'string', 'description': 'رنگ برند، مثل #2e7cff'},
        'mood': {'type': 'string', 'description': 'trust | warm | calm | bold'}},
     'required': ['base_hex']},
)
def palette_builder(base_hex: str, mood: str = 'trust'):
    rgb = _hex_rgb(base_hex)
    if not rgb:
        return text_result('هگز معتبر بدهید مثل #2e7cff', error=True)
    import colorsys
    r, g, b = (c / 255.0 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    mood_l = {'trust': (0.12, 0.32), 'warm': (0.16, 0.42), 'calm': (0.10, 0.26), 'bold': (0.22, 0.55)}
    l_soft, l_strong = mood_l.get(mood, mood_l['trust'])
    def to_hex(rgb_):
        return '#' + ''.join(f'{int(round(c * 255)):02x}' for c in rgb_)
    tint = colorsys.hls_to_rgb(h, min(0.92, l + 0.35), max(0.12, s - 0.15))
    soft = colorsys.hls_to_rgb(h, l_soft, max(0.3, s - 0.05))
    strong = colorsys.hls_to_rgb(h, l_strong, s)
    deep = colorsys.hls_to_rgb(h, max(0.10, l - 0.28), min(0.75, s + 0.08))
    comp_h = (h + 0.5) % 1.0
    comp = colorsys.hls_to_rgb(comp_h, 0.5, max(0.15, s * 0.4))
    ink = (16, 24, 40)
    lines = [
        'پالت پیشنهادی (قاعدهٔ ۶۰-۳۰-۱۰):',
        f'۶۰٪ پس‌زمینهٔ روشن: {to_hex(tint)}',
        f'۳۰٪ رنگ نرم برند: {to_hex(soft)}',
        f'۱۰٪ لهجهٔ اصلی (CTA): {to_hex(strong)}',
        f'حالت hover/عمق: {to_hex(deep)}',
        f'رنگ مکمل کم‌اشباع: {to_hex(comp)}',
        f'کنتراست متن #101828 روی رنگ لهجه: {_ratio(ink, tuple(int(c * 255) for c in strong)):.2f}:1 '
        + ('✓ متن سفید بهتر است' if _ratio((255, 255, 255), tuple(int(c * 255) for c in strong)) > _ratio(ink, tuple(int(c * 255) for c in strong)) else ''),
    ]
    return text_result('\n'.join(lines))


@S.tool(
    'spacing_tokens',
    'تولید توکن‌های فاصله، شعاع و سایهٔ سیستم طراحی بر مبنای یک پایهٔ ثابت.',
    {'type': 'object', 'properties': {
        'base': {'type': 'number', 'description': 'پایهٔ پیکسل، معمولاً ۴'},
        'steps': {'type': 'integer', 'description': 'تعداد پله (۶ تا ۱۰)'}},
     'required': []},
)
def spacing_tokens(base: float = 4, steps: int = 8):
    steps = max(6, min(10, int(steps)))
    names = ['xs', 'sm', 'md', 'lg', 'xl', '2xl', '3xl', '4xl', '5xl', '6xl']
    rows = [f'--space-{names[i]}: {int(base * (2 ** (i // 2) + (0.5 if i % 2 else 0))) }px'.replace('.0px', 'px') for i in range(steps)]
    out = ['توکن‌های فاصله:'] + rows + [
        '--radius-sm: 8px', '--radius-md: 12px', '--radius-lg: 18px',
        '--shadow-card: 0 14px 30px -18px rgba(16,24,40,.25)',
        'قاعدهٔ ایت: فاصلهٔ بخش‌ها 2xl، درون کارت md/lg، RTL با padding-inline نه padding-left.']
    return text_result('\n'.join(out))


@S.tool(
    'rtl_checklist',
    'چک‌لیست تخصصی RTL فارسی برای هر جزء سایت: آینه‌شدن، اعداد، آیکون‌ها و جهت.',
    {'type': 'object', 'properties': {
        'component': {'type': 'string', 'description': 'مثل header، breadcrumb، table، form'}},
     'required': ['component']},
)
def rtl_checklist(component: str = 'general'):
    base = [
        'از padding-inline / margin-inline به‌جای left/right استفاده کنید.',
        'آیکون‌های جهت‌دار (فلش، بازگشت، سهم پیمایش) را آینه کنید؛ آیکون‌های مفهومی نه.',
        'اعداد و کدها را با <bdi> یا dir="ltr" ایزوله کنید تا ترتیبشان نپرد.',
        'ellipsis و نشانهٔ «…» سمت چپ می‌افتد؛ متن بریده را در RTL تست کنید.',
        'انیمیشن‌های slide-in را با transform آینه کنید.',
    ]
    spec = {
        'header': ['لوگو سمت راست، منوی اصلی در ادامه، تماس سمت چپ ثابت بماند.', 'منوی موبایل از سمت راست باز شود.'],
        'breadcrumb': ['جداکنندهٔ «/» یا «‹» بعد از هر آیتم سمت راست بماند؛ ترتیب از خانه شروع شود.'],
        'table': ['ستون اول (نام) سمت راست؛ اعداد در ستون‌ها با font-variant-numeric هم‌عرض شوند.'],
        'form': ['برچسب بالای فیلد؛ فیلد شمارهٔ تلفن dir="ltr" با placeholder فارسی.', 'خطای اعتبارسنجی زیر فیلد و به فارسی کامل.'],
        'pricing': ['واحد «تومان» بعد از عدد؛ هزارگان با جداکنندهٔ فارسی.', 'دکمهٔ CTA عرض کامل در موبایل.'],
        'general': [],
    }
    extra = spec.get(component.strip().lower(), spec['general'])
    lines = [f'چک‌لیست RTL برای «{component}»:'] + ['- ' + b for b in base]
    if extra:
        lines += ['- ' + e for e in extra]
    return text_result('\n'.join(lines))


@S.tool(
    'seo_page_audit',
    'پل به سرور سئو ایت: گزارش فنی کامل یک صفحه برای تیم طراحی.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس صفحه'}},
     'required': ['url']},
)
def seo_page_audit(url: str):
    out = sibling_call(8802, 'audit_page', {'url': url})
    return text_result('از سرور سئو ایت:\n' + out)


@S.tool(
    'landing_seo_pack',
    'بستهٔ سئوی لندینگ: متای فارسی + اسکیمای Service با یک فراخوان از سرور سئو.',
    {'type': 'object', 'properties': {
        'keyword': {'type': 'string', 'description': 'کلمهٔ کلیدی اصلی'},
        'page_type': {'type': 'string', 'description': 'service یا article'}},
     'required': ['keyword']},
)
def landing_seo_pack(keyword: str, page_type: str = 'service'):
    meta = sibling_call(8802, 'generate_meta', {'keyword': keyword, 'page_type': page_type})
    schema = sibling_call(8802, 'schema_jsonld', {'schema_type': 'Service', 'data': '{"name": "' + keyword + '", "provider": {"@type": "Organization", "name": "ایت"}}'})
    return text_result('بستهٔ سئوی لندینگ «' + keyword + '»:\n\n— متا:\n' + meta + '\n\n— اسکیمای Service:\n' + schema)


if __name__ == '__main__':
    S.serve()
