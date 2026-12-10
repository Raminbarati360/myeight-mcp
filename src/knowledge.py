#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared knowledge for both myeight MCP servers: services, tariffs, NAP, checklists."""

SITE = 'https://myeight.digital'
BOT_URL = 'https://t.me/raminbarati'
PHONE = '09124654968'
PHONE_FA = '۰۹۱۲ ۴۶۵ ۴۹۶۸'

NAP = {
    'name': 'ایت (EIGHT) — استودیو طراحی سایت و سئو',
    'name_en': 'EIGHT / myeight.digital',
    'founder': 'رامین براتی',
    'phone': PHONE,
    'phone_display': PHONE_FA,
    'whatsapp': f'https://wa.me/989124654968',
    'telegram': '@raminbarati',
    'telegram_consult_bot': BOT_URL,
    'bale': '@raminbaraati',
    'email': 'info@myeight.digital',
    'address': 'مرکز نوآوری نوفل لوشاتو، خیابان نوفل لوشاتو، جنب کوچهٔ یاسمن، پلاک ۷۲، تهران، ایران',
    'url': SITE,
}

SERVICES = [
    {'slug': '/website-design/', 'title': 'طراحی سایت اختصاصی',
     'desc': 'سایت شرکتی، سازمانی و خدماتی با طراحی اختصاصی، سرعت بالا و سئوی پایه از روز اول.'},
    {'slug': '/design-shop-online/', 'title': 'طراحی فروشگاه اینترنتی',
     'desc': 'فروشگاه کامل با درگاه پرداخت، مدیریت انبار و صفحهٔ محصول بهینه برای گوگل.'},
    {'slug': '/seo-services/', 'title': 'خدمات سئو',
     'desc': 'سئوی فنی، محتوایی و لینک‌سازی واقعی با گزارش شفاف ماهانه.'},
    {'slug': '/local-seo/', 'title': 'سئوی محلی',
     'desc': 'دیده‌شدن در جست‌وجوهای شهری؛ پروفایل گوگل، نظرات و صفحات محلی.'},
    {'slug': '/pricing/', 'title': 'تعرفه‌های ایت',
     'desc': 'قیمت مکتوب و شفاف هر نوع پروژه؛ بدون هزینهٔ پنهان.'},
    {'slug': '/website-price/', 'title': 'قیمت طراحی سایت',
     'desc': 'راهنمای کامل هزینهٔ طراحی هر نوع سایت با جدول تعرفه.'},
    {'slug': '/education-hub/', 'title': 'آموزش‌هاب ایت',
     'desc': 'راهنماهای قدم‌به‌قدم طراحی سایت و سئو به زبان فارسی ساده.'},
    {'slug': '/mcp/', 'title': 'مرکز ام‌سی‌پی ایت',
     'desc': 'دو سرور ام‌سی‌پی رایگان برای سئو و طراحی سایت با خروجی فارسی.'},
]

TARIFFS = [
    {'type': 'landing', 'label': 'لندینگ تک‌صفحه‌ای', 'from': 'از ۱۲ میلیون تومان', 'weeks': '۱ تا ۲ هفته'},
    {'type': 'corporate', 'label': 'سایت شرکتی چندصفحه‌ای', 'from': 'از ۱۸ میلیون تومان', 'weeks': '۲ تا ۴ هفته'},
    {'type': 'shop', 'label': 'فروشگاه اینترنتی', 'from': 'از ۳۵ میلیون تومان', 'weeks': '۴ تا ۸ هفته'},
    {'type': 'seo', 'label': 'سئو ماهانه', 'from': 'از ۸ میلیون تومان در ماه', 'weeks': 'قرارداد ماهانه'},
]

FEATURE_ADDONS = [
    ('blog', 'وبلاگ فعال', 'محتوای پایه + ساختار سئو؛ زمان را حدود یک هفته بیشتر می‌کند.'),
    ('multilingual', 'دو زبانه', 'ساختار دو زبانه با hreflang؛ برای بازار صادرات پیشنهاد می‌شود.'),
    ('booking', 'نوبت‌دهی / رزرو', 'فرم رزرو با اعلان؛ برای کلینیک و خدمات پیشنهاد می‌شود.'),
    ('panel', 'پنل مدیریت فارسی', 'مدیریت محتوا و محصولات بدون دانش فنی.'),
    ('payment', 'درگاه پرداخت', 'اتصال درگاه بانکی یا واسط ایرانی؛ برای فروشگاه الزامی است.'),
    ('crm', 'اتصال به CRM / انبار', 'همگام‌سازی سفارش‌ها یا موجودی با سیستم فعلی شما.'),
]

AI_BOTS = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'anthropic-ai',
           'PerplexityBot', 'Perplexity-User', 'Google-Extended', 'CCBot',
           'Amazonbot', 'Applebot-Extended', 'Meta-ExternalAgent', 'Bytespider']


def services_catalog():
    lines = ['فهرست خدمات و صفحات اصلی ایت:']
    for s in SERVICES:
        lines.append(f"- {s['title']} ({s['slug']}): {s['desc']}")
    lines.append(f"مشاورهٔ رایگان: تلگرام ایت {BOT_URL} یا تلفن {PHONE_FA}")
    return '\n'.join(lines)


def fa_text():
    return '\n'.join([
        'FAQ ایت (برای پاسخ کوتاه به پرسش‌های پرتکرار مشتری):',
        '- قیمت طراحی سایت؟ لندینگ از ۱۲ میلیون تومان، شرکتی از ۱۸ میلیون، فروشگاه از ۳۵ میلیون؛ برآورد مکتوب و رایگان قبل از قرارداد.',
        '- سئو ماهانه چقدر؟ از ۸ میلیون تومان در ماه؛ فهرست کارها و گزارش هر ماه مکتوب است.',
        '- زمان تحویل؟ لندینگ ۱-۲ هفته، شرکتی ۲-۴ هفته، فروشگاه ۴-۸ هفته بسته به محتوا.',
        '- پشتیبانی؟ پاسخ در همان روز کاری؛ آموزش پنل بخشی از تحویل است.',
        '- تماس سریع: تلگرام ایت ' + BOT_URL + ' | تلفن ' + PHONE_FA,
    ])
