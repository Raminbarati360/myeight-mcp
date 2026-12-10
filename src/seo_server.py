#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eit-seo-mcp — the myeight SEO MCP server (port 8802, stdlib-only)."""
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_lib import McpServer, text_result, safe_fetch, parse_page, sibling_call  # noqa: E402
import knowledge as K  # noqa: E402

S = McpServer(
    name='eit-seo-mcp',
    title='سرور ام‌سی‌پی سئو ایت',
    port=8802,
    version='2.0.0',
    instructions='ابزارهای سئو و محتوا با خروجی فارسی از ایت (myeight.digital). '
                 'برای بررسی صفحه‌ها audit_page، برای متا generate_meta، برای GEO از ai_crawler_check استفاده کنید.',
)

STOP = set('در از به با که و برای این آن های است است؟ چیست چگونه چطور یا تا هم می روی زیر مثل وقتی قبل بعد حالا میشه هست؟ می‌شود'.split())


def _clamp(s, lo, hi):
    s = ' '.join(s.split())
    if len(s) < lo:
        return None
    if len(s) > hi:
        cut = s[:hi]
        if ' ' in cut:
            cut = cut.rsplit(' ', 1)[0]
        return cut.rstrip(' ،؛-') + '…'
    return s


# ---------------------------------------------------------------- audit_page
@S.tool(
    'audit_page',
    'بررسی سئوی فنی یک صفحه با واکشی واقعی؛ خروجی فارسی با نمره و فهرست اقدام.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس کامل صفحه، مثل https://example.com/page/'}},
     'required': ['url']},
)
def audit_page(url: str):
    raw, final_url, err = safe_fetch(url)
    if err:
        return text_result(f'بررسی نشد: {err}', error=True)
    p = parse_page(raw)
    base = urllib.parse.urlparse(final_url or url)
    checks, fixes = [], []

    t = p.title.strip()
    tl = len(t)
    if 20 <= tl <= 60:
        checks.append(('عنوان صفحه', f'موجود و در بازه ({tl} کاراکتر)', True))
    elif tl == 0:
        checks.append(('عنوان صفحه', 'مفقود!', False))
        fixes.append('یک عنوان یکتای ۳۰ تا ۶۰ کاراکتری با کلمهٔ کلیدی اصلی بنویسید.')
    else:
        checks.append(('عنوان صفحه', f'طول خارج از بازه: {tl} کاراکتر (سقف ۶۰)', tl < 75))
        if tl > 60:
            fixes.append('عنوان را به زیر ۶۰ کاراکتر کوتاه کنید تا در نتایج بریده نشود.')

    d = (p.meta.get('description') or '').strip()
    dl = len(d)
    if 110 <= dl <= 160:
        checks.append(('توضیح متا', f'در بازه ({dl} کاراکتر)', True))
    elif dl == 0:
        checks.append(('توضیح متا', 'مفقود!', False))
        fixes.append('توضیح متای ۱۲۰ تا ۱۵۵ کاراکتری با دعوت به اقدام بنویسید.')
    else:
        checks.append(('توضیح متا', f'طول {dl} (بازهٔ ۱۲۰ تا ۱۵۵)', False))
        fixes.append('توضیح متا را داخل بازهٔ ۱۲۰ تا ۱۵۵ کاراکتر تنظیم کنید.')

    n1 = len([x for x in p.h1 if x])
    checks.append(('H1', 'دقیقا یکی' if n1 == 1 else f'{n1} عدد (باید یکی باشد)', n1 == 1))
    if n1 != 1:
        fixes.append('دقیقا یک H1 بگذارید و بقیهٔ عناوین را H2 یا H3 کنید.')
    if len(p.h2) < 2:
        fixes.append('ساختار صفحه را با حداقل دو H2 بچینید؛ صفحهٔ بی‌ساختار در گوگل ضعیف است.')

    if p.img_missing_alt:
        checks.append(('متن جایگزین عکس', f'{p.img_missing_alt} تصویر از {p.images} بدون alt', False))
        fixes.append(f'برای {p.img_missing_alt} تصویرِ بدون alt، متن جایگزین فارسی توصیفی بنویسید.')
    else:
        checks.append(('متن جایگزین عکس', f'همهٔ {p.images} تصویر alt دارند', p.images > 0))

    rob = (p.meta.get('robots') or '').lower()
    if 'noindex' in rob:
        checks.append(('ایندکس‌پذیری', 'robots متا = noindex!', False))
        fixes.append('برچسب noindex را بردارید؛ این صفحه از گوگل حذف می‌شود.')
    else:
        checks.append(('ایندکس‌پذیری', 'مانعی برای ایندکس دیده نشد', True))
    checks.append(('Canonical', p.canonical or 'مفقود', bool(p.canonical)))
    if not p.canonical:
        fixes.append('لینک canonical تنظیم کنید تا نسخهٔ اصلی صفحه برای گوگل مشخص باشد.')
    checks.append(('Viewport موبایل', 'موجود' if p.meta.get('viewport') else 'مفقود', bool(p.meta.get('viewport'))))
    wc = len(p.text.split())
    checks.append(('حجم متن', f'{wc} کلمه', wc >= 300))
    if wc < 300:
        fixes.append('متن صفحه برای ایندکس معنادار کم است (زیر ۳۰۰ کلمه)؛ محتوای واقعی اضافه کنید.')

    llms_ok, llms_note = None, ''
    for path in ('/llms.txt',):
        lraw, _, lerr = safe_fetch(f'{base.scheme}://{base.netloc}{path}', max_bytes=200_000, timeout=8)
        if lraw and not lerr:
            llms_ok, llms_note = True, 'موجود است'
            break
        llms_ok, llms_note = False, 'یافت نشد'
    checks.append(('llms.txt برای GEO', llms_note, llms_ok))
    if not llms_ok:
        fixes.append('برای دیده‌شدن در پاسخ‌های هوش مصنوعی، فایل llms.txt در ریشهٔ سایت بگذارید.')

    good = sum(1 for _, _, ok in checks if ok)
    score = round(good * 100 / len(checks))
    out = [f'گزارش سئوی فنی «{final_url or url}»', f'نمرهٔ کلی: {score}/۱۰۰', '']
    for name, val, ok in checks:
        out.append(f"{'✅' if ok else '⚠️'} {name}: {val}")
    if fixes:
        out.append('')
        out.append('فهرست اقدام (به ترتیب اثر):')
        for i, f in enumerate(fixes, 1):
            out.append(f'{i}. {f}')
    out.append('')
    out.append('برای اصلاح متاها، ابزار generate_meta همین سرور را صدا بزنید.')
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- ai_crawler_check
@S.tool(
    'ai_crawler_check',
    'بررسی مجوز خزنده‌های هوش مصنوعی (robots.txt) و وجود llms.txt برای GEO؛ خروجی فارسی.',
    {'type': 'object', 'properties': {
        'domain': {'type': 'string', 'description': 'دامنه، مثل example.com یا https://example.com'}},
     'required': ['domain']},
)
def ai_crawler_check(domain: str):
    d = domain.strip()
    if not d.startswith('http'):
        d = 'https://' + d
    base = urllib.parse.urlparse(d).netloc or d
    raw, _, err = safe_fetch(f'https://{base}/robots.txt', max_bytes=200_000, timeout=10)
    if err or not raw:
        return text_result(f'robots.txt برای {base} خوانده نشد: {err}', error=True)

    groups, cur = {}, None
    for line in raw.splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith('user-agent:'):
            cur = line.split(':', 1)[1].strip()
        elif cur and low.startswith('disallow:'):
            groups.setdefault(cur, {'dis': [], 'alw': []})['dis'].append(line.split(':', 1)[1].strip())
        elif cur and low.startswith('allow:'):
            groups.setdefault(cur, {'dis': [], 'alw': []})['alw'].append(line.split(':', 1)[1].strip())

    star = groups.get('*', {'dis': [], 'alw': []})
    lines = [f'بررسی GEO برای {base}', '']
    for bot in K.AI_BOTS:
        g = groups.get(bot)
        if g is None:
            verdict = 'قانون اختصاصی ندارد → تابع قانون *'
            ok = '/' not in star['dis']
        else:
            blocked = '/' in g['dis']
            verdict = '⛔ مسدود است' if blocked else '✅ اجازهٔ کل سایت'
            ok = not blocked
        lines.append(f'{bot}: {verdict}')
    lines.append('')

    for path, label in (('/llms.txt', 'llms.txt'), ('/llms-full.txt', 'llms-full.txt')):
        lraw, _, lerr = safe_fetch(f'https://{base}{path}', max_bytes=100_000, timeout=8)
        ok = bool(lraw) and not lerr
        lines.append(f"{label}: {'✅ موجود' if ok else '⚠️ یافت نشد'}")
        if ok and path == '/llms.txt':
            head = lraw[:120].replace('\n', ' ')
            lines.append(f'   شروع محتوا: {head}')

    lines.append('')
    lines.append('جمع‌بندی: خزنده‌های مسدود در بالا با ⛔ مشخص‌اند؛ برای دیده‌شدن برند در پاسخ‌های')
    lines.append('هوش مصنوعی اجازهٔ این خزنده‌ها + فایل llms.txt توصیه می‌شود. (الگوی زنده: myeight.digital)')
    return text_result('\n'.join(lines))


# ---------------------------------------------------------------- generate_meta
@S.tool(
    'generate_meta',
    'تولید ۳ عنوان و ۲ توضیح متای فارسی داخل سقف‌های ۶۰ و ۱۲۰-۱۵۵ کاراکتر.',
    {'type': 'object', 'properties': {
        'keyword': {'type': 'string', 'description': 'کلمهٔ کلیدی اصلی فارسی'},
        'page_type': {'type': 'string', 'enum': ['service', 'article', 'product', 'learn', 'local'],
                      'description': 'نوع صفحه: خدمت، مقاله، محصول، آموزش یا محلی'},
        'brand': {'type': 'string', 'description': 'نام برند؛ پیش‌فرض «ایت»'}},
     'required': ['keyword']},
)
def generate_meta(keyword: str, page_type: str = 'service', brand: str = 'ایت'):
    kw = keyword.strip()
    T = {
        'service': [f'{kw} | {brand}', f'{kw}؛ سریع و اصولی با {brand}', f'{kw} با قیمت مکتوب | {brand}'],
        'article': [f'{kw}؛ راهنمای کامل', f'{kw} چیست؟ راهنمای ساده | {brand}', f'همه‌چیز دربارهٔ {kw} | {brand}'],
        'product': [f'{kw} | خرید با اطمینان از {brand}', f'{kw}؛ مشخصات و قیمت | {brand}', f'{kw} با پشتیبانی واقعی | {brand}'],
        'learn': [f'آموزش {kw} قدم‌به‌قدم', f'آموزش {kw}؛ از صفر | {brand}', f'{kw} را قدم‌به‌قدم یاد بگیرید'],
        'local': [f'{kw} در تهران | {brand}', f'{kw}؛ نزدیک به شما | {brand}', f'{kw} با سئوی محلی | {brand}'],
    }[page_type]
    titles = []
    for t in T:
        t = _clamp(t, 20, 60) or t
        titles.append(t)

    desc_a = f'{kw} را با تیم متخصص {brand} جلو ببرید؛ برآورد مکتوب، تحویل سر وقت و پشتیبانی واقعی. مشاورهٔ اولیهٔ رایگان: {K.PHONE_FA}'
    desc_b = f'راهنمای کاربردی {kw}: نکات مهم، هزینه‌های واقعی و مسیر درست تصمیم؛ به زبان ساده و بدون اصطلاح‌بازی. برای شروع مشاورهٔ رایگان {brand}: {K.PHONE_FA}'
    descs = []
    for d in (desc_a, desc_b):
        d = _clamp(d, 110, 155) or d
        descs.append(d)

    out = [f'متاهای پیشنهادی برای «{kw}» (نوع: {page_type})', '', 'عنوان‌ها (سقف ۶۰ کاراکتر):']
    for i, t in enumerate(titles, 1):
        out.append(f'{i}. {t}  [{len(t)} کاراکتر]')
    out.append('')
    out.append('توضیح متا (بازهٔ ۱۲۰ تا ۱۵۵):')
    for i, d in enumerate(descs, 1):
        out.append(f'{i}. {d}  [{len(d)} کاراکتر]')
    out.append('')
    out.append('نکتهٔ GEO: کلمهٔ کلیدی را اول عنوان بیاورید و توضیح را با یک جواب واقعی شروع کنید.')
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- content_brief
@S.tool(
    'content_brief',
    'بریف محتوای فارسی با ساختار H2، پرسش‌های متداول و پیشنهاد لینک داخلی ایت.',
    {'type': 'object', 'properties': {
        'keyword': {'type': 'string', 'description': 'کلمهٔ کلیدی مقاله'},
        'pillar': {'type': 'string', 'enum': ['design', 'seo', 'shop', 'app', 'mcp', 'general'],
                   'description': 'ستون موضوعی مقاله'},
        'audience': {'type': 'string', 'description': 'مخاطب هدف؛ مثلا صاحب فروشگاه کوچک'}},
     'required': ['keyword']},
)
def content_brief(keyword: str, pillar: str = 'general', audience: str = 'صاحب کسب‌وکار'):
    outlines = {
        'design': ['طراحی سایت در یک نگاه؛ تعریف و مرزها', 'چه چیزی هزینه و زمان را تعیین می‌کند',
                   'مسیرهای ساخت و مقایسهٔ واقعی‌شان', 'استانداردهایی که نباید قربانی شوند',
                   'چک‌لیست انتخاب اجراکننده', 'اشتباه‌های رایج و جلوگیری از آن‌ها'],
        'seo': ['سئو در این موضوع چه نقشی دارد', 'اصول فنی که از روز اول لازم است',
                'نقشهٔ محتوا و خوشه‌بندی کلمه‌ها', 'اندازه‌گیری نتیجه و ابزارها',
                'GEO و دیده‌شدن در پاسخ هوش مصنوعی', 'چک‌لیست اجرایی هفتگی'],
        'shop': ['فروشگاه‌سازی در یک نگاه', 'اجزای فروشگاه که نباید حذف شوند',
                 'درگاه پرداخت و ارسال در ایران', 'محتوای محصول که می‌فروشد',
                 'سئوی فروشگاه و صفحهٔ محصول', 'چک‌لیست راه‌اندازی'],
        'app': ['اپ یا نسخهٔ وب پیشرفته؟ تصمیم درست', 'مراحل ساخت اپلیکیشن',
                'ابزارهای هوشمند در هر مرحله', 'مرزهای امنیتی و مالکیت کد',
                'هزینه و زمان واقعی', 'نقشهٔ هفتهٔ اول پروژه'],
        'mcp': ['ام‌سی‌پی در یک نگاه', 'ابزارهای لازم برای این کار',
                'گردش‌کار گام‌به‌گام با مثال', 'اتصال به Claude و Cursor',
                'مرزها، امنیت و محدودیت‌ها', 'چک‌لیست شروع'],
        'general': ['موضوع در یک نگاه', 'چه چیزی اهمیت دارد و چرا',
                    'گزینه‌ها و مقایسه', 'هزینه و زمان واقعی',
                    'اشتباه‌های رایج', 'چک‌لیست اقدام'],
    }[pillar if pillar in outlines else 'general']
    faqs = [
        f'{keyword} چقدر هزینه دارد؟',
        f'از کجا شروع کنم؟ اولین قدم برای {keyword}',
        'چقدر طول می‌کشد نتیجه ببینم؟',
        'اگر خودم انجام ندهم، چه کسی انجام می‌دهد؟',
    ]
    links = [' / '.join([s['slug'] for s in K.SERVICES[:4]]),
             ' / '.join([s['slug'] for s in K.SERVICES[4:]])]
    out = [f'بریف محتوا: «{keyword}»', f'مخاطب: {audience}', f'ستون: {pillar}',
           'هدف: جواب مستقیم سوال مخاطب با دادهٔ قابل‌اتکا؛ بدون فیل‌کردن.',
           '', 'ساختار پیشنهادی H2:']
    out += [f'{i}. {h}' for i, h in enumerate(outlines, 1)]
    out.append('')
    out.append('جعبهٔ پاسخ کوتاه (GEO): سه جملهٔ اول، پاسخ مستقیم پرسش اصلی مقاله باشد.')
    out.append('پرسش‌های متداول پیشنهادی:')
    out += [f'- {q}' for q in faqs]
    out.append('')
    out.append('لینک داخلی به صفحات ایت (هر مقاله ۵ تا ۸ لینک):')
    out += [f'- {l}' for l in links]
    out.append(f'- لینک مشاوره: {K.BOT_URL} (درون جعبهٔ مشاورهٔ پایان مقاله)')
    out.append('')
    out.append('قواعد کیفیت: ۱۲۰۰ تا ۱۶۰۰ کلمه؛ پاراگراف ۳ تا ۵ جمله؛ توضیح اصطلاح در اولین کاربرد؛')
    out.append('بدون ادعای عددی بی‌مأخذ؛ لحن «خوانندهٔ سرد»: هر بخش باید برای کسی که چیزی نمی‌داند قابل‌فهم باشد.')
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- schema_jsonld
@S.tool(
    'schema_jsonld',
    'تولید JSON-LD آمادهٔ درج برای انواع رایج (Organization, LocalBusiness, Article, FAQPage, Service, SoftwareApplication, BreadcrumbList).',
    {'type': 'object', 'properties': {
        'schema_type': {'type': 'string', 'enum': ['Organization', 'LocalBusiness', 'Article',
                                                   'FAQPage', 'Service', 'SoftwareApplication',
                                                   'BreadcrumbList'],
                        'description': 'نوع اسکیما'},
        'data': {'type': 'string', 'description': 'فیلدها به‌صورت JSON؛ مثلا {"name":"...","questions":[{"q":"...","a":"..."}]}'}},
     'required': ['schema_type']},
)
def schema_jsonld(schema_type: str, data: str = '{}'):
    try:
        d = json.loads(data or '{}')
    except Exception as ex:
        return text_result(f'فیلد data باید JSON معتبر باشد: {str(ex)[:120]}', error=True)
    st = schema_type
    out = None
    if st in ('Organization', 'LocalBusiness'):
        out = {'@context': 'https://schema.org', '@type': st,
               'name': d.get('name', 'ایت (EIGHT)'), 'url': d.get('url', K.SITE),
               'telephone': d.get('telephone', K.PHONE),
               'email': d.get('email', K.NAP['email']),
               'founder': d.get('founder', K.NAP['founder']),
               'address': {'@type': 'PostalAddress',
                           'streetAddress': d.get('streetAddress', K.NAP['address']),
                           'addressLocality': d.get('city', 'تهران'),
                           'addressCountry': 'IR'},
               'sameAs': d.get('sameAs', [K.NAP['whatsapp'],
                                          'https://t.me/raminbarati',
                                          K.BOT_URL])}
        if st == 'LocalBusiness':
            out['priceRange'] = d.get('priceRange', '$$')
    elif st == 'Article':
        out = {'@context': 'https://schema.org', '@type': 'Article',
               'headline': d.get('headline', 'عنوان مقاله'),
               'description': d.get('description', ''),
               'datePublished': d.get('datePublished', '2026-12-10'),
               'dateModified': d.get('dateModified', '2026-12-10'),
               'author': {'@type': 'Person', 'name': d.get('author', K.NAP['founder'])},
               'publisher': {'@type': 'Organization', 'name': 'ایت'},
               'mainEntityOfPage': d.get('url', K.SITE)}
    elif st == 'FAQPage':
        qs = d.get('questions') or []
        out = {'@context': 'https://schema.org', '@type': 'FAQPage',
               'mainEntity': [{'@type': 'Question', 'name': q.get('q', ''),
                               'acceptedAnswer': {'@type': 'Answer', 'text': q.get('a', '')}}
                              for q in qs]}
    elif st == 'Service':
        out = {'@context': 'https://schema.org', '@type': 'Service',
               'name': d.get('name', 'خدمت ایت'),
               'serviceType': d.get('serviceType', ''),
               'provider': {'@type': 'Organization', 'name': 'ایت', 'url': K.SITE},
               'areaServed': d.get('areaServed', 'ایران'),
               'url': d.get('url', K.SITE),
               'offers': {'@type': 'Offer', 'priceCurrency': 'IRT',
                          'description': d.get('offer', 'برآورد مکتوب رایگان')}}
    elif st == 'SoftwareApplication':
        out = {'@context': 'https://schema.org', '@type': 'SoftwareApplication',
               'name': d.get('name', 'سرور ام‌سی‌پی ایت'),
               'applicationCategory': d.get('applicationCategory', 'DeveloperApplication'),
               'operatingSystem': d.get('operatingSystem', 'Web'),
               'url': d.get('url', f'{K.SITE}/mcp/'),
               'description': d.get('description', 'سرور ام‌سی‌پی فارسی برای سئو و طراحی سایت'),
               'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'IRT'}}
    elif st == 'BreadcrumbList':
        items = d.get('items') or [{'name': 'خانه', 'url': K.SITE}]
        out = {'@context': 'https://schema.org', '@type': 'BreadcrumbList',
               'itemListElement': [{'@type': 'ListItem', 'position': i + 1,
                                    'name': it.get('name', ''), 'item': it.get('url', '')}
                                   for i, it in enumerate(items)]}
    else:
        return text_result(f'نوع {st} پشتیبانی نمی‌شود.', error=True)
    body = json.dumps(out, ensure_ascii=False, indent=2)
    note = ('\nنحوهٔ درج: داخل <script type="application/ld+json"> ... </script> در head یا انتهای body صفحه.\n'
            'نکتهٔ FAQPage: فقط پرسش‌هایی که واقعا در صفحه نمایش داده می‌شوند را اضافه کنید.')
    return text_result(body + note)


# ---------------------------------------------------------------- keyword_cluster
@S.tool(
    'keyword_cluster',
    'خوشه‌بندی سبد کلمه‌های کلیدی به گروه‌های هم‌موضوع و نگاشت به ستون‌های ایت.',
    {'type': 'object', 'properties': {
        'keywords': {'type': 'string', 'description': 'کلمه‌ها؛ هر کدام در یک خط یا با کاما جدا'},
        'pillar': {'type': 'string', 'description': 'ستون پیش‌فرض اگر تشخیص داده نشد'}},
     'required': ['keywords']},
)
def keyword_cluster(keywords: str, pillar: str = 'general'):
    kws = [k.strip() for k in keywords.replace('،', ',').splitlines() if k.strip()]
    kws = [x for chunk in kws for x in ([chunk] if ',' not in chunk else chunk.split(','))]
    kws = [k.strip() for k in kws if k.strip()]
    if not kws:
        return text_result('سبد کلمه‌ها خالی است.', error=True)

    def toks(w):
        w = w.replace('\u200c', ' ')
        return [t for t in w.split() if len(t) > 2 and t not in STOP]

    PILLAR_HINTS = [('طراحی', 'design'), ('سئو', 'seo'), ('فروشگاه', 'shop'),
                    ('اپ', 'app'), ('ام‌سی‌پی', 'mcp'), ('مچ پی', 'mcp')]
    clusters = []
    for k in kws:
        placed = False
        kt = set(toks(k))
        for c in clusters:
            if kt & c['tokens']:
                c['items'].append(k)
                c['tokens'] |= kt
                placed = True
                break
        if not placed:
            pil = pillar
            for hint, p in PILLAR_HINTS:
                if hint in k:
                    pil = p
                    break
            clusters.append({'tokens': set(kt), 'items': [k], 'pillar': pil})

    lines = [f'خوشه‌بندی {len(kws)} کلمه → {len(clusters)} خوشه', '']
    for i, c in enumerate(clusters, 1):
        lines.append(f'خوشهٔ {i} (ستون: {c["pillar"]}):')
        lines += [f'  - {k}' for k in c['items']]
    lines.append('')
    lines.append('پیشنهاد: از هر خوشه یک صفحهٔ ستون بسازید و بقیهٔ کلمه‌ها را به مقاله‌های همان خوشه بدهید؛')
    lines.append('هر مقاله به صفحهٔ ستون و به یک صفحهٔ خدمت مرتبط لینک بدهد.')
    lines.append('نکتهٔ صادقانه: حجم جست‌وجوی فارسی در این ابزار نیست؛ اولویت‌بندی را بر اینتنت و سودمندی بچینید.')
    return text_result('\n'.join(lines))


# ---------------------------------------------------------------- serp_preview
@S.tool(
    'serp_preview',
    'پیش‌نمایش نمایش عنوان و توضیح در نتایج گوگل با هشدار بریدگی.',
    {'type': 'object', 'properties': {
        'title': {'type': 'string', 'description': 'عنوان متا'},
        'description': {'type': 'string', 'description': 'توضیح متا'}},
     'required': ['title', 'description']},
)
def serp_preview(title: str, description: str):
    t, d = title.strip(), description.strip()
    tl, dl = len(t), len(d)
    cut_t = t if tl <= 60 else t[:58] + '…'
    cut_d = d if dl <= 155 else d[:153] + '…'
    out = ['پیش‌نمایش نتیجهٔ گوگل (تقریبی):', '─' * 46,
           'https://myeight.digital › صفحه', cut_t,
           cut_d, '─' * 46, '']
    if tl > 60:
        out.append(f'⚠️ عنوان {tl} کاراکتر است؛ {tl - 60} کاراکتر آخر بریده می‌شود. کوتاهش کنید.')
    elif tl < 25:
        out.append(f'⚠️ عنوان {tl} کاراکتر است؛ خیلی کوتاه است و کلمه را هدر می‌دهد.')
    else:
        out.append(f'✅ طول عنوان ({tl}) مناسب است.')
    if dl > 155:
        out.append(f'⚠️ توضیح {dl} کاراکتر است؛ پایانش بریده می‌شود.')
    elif dl < 110:
        out.append(f'⚠️ توضیح {dl} کاراکتر است؛ کوتاه‌تر از حد و فضای نتایج را هدر می‌دهد.')
    else:
        out.append(f'✅ طول توضیح ({dl}) در بازهٔ استاندارد است.')
    out.append('')
    out.append('نکته: کلمهٔ کلیدی را اول عنوان بگذارید و توضیح را با جواب واقعی شروع کنید، نه با معرفی برند.')
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- fetch_as_text
@S.tool(
    'fetch_as_text',
    'دریافت متن تمیز یک صفحهٔ وب (بدون HTML) برای تحلیل رقبا و مطالعه.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس صفحه'},
        'max_chars': {'type': 'integer', 'description': 'حداکثر کاراکتر خروجی (پیش‌فرض ۳۰۰۰)'}},
     'required': ['url']},
)
def fetch_as_text(url: str, max_chars: int = 3000):
    raw, final_url, err = safe_fetch(url)
    if err:
        return text_result(f'واکشی نشد: {err}', error=True)
    p = parse_page(raw)
    txt = p.text[:max(200, min(int(max_chars or 3000), 20000))]
    out = [f'عنوان: {p.title.strip()}', f'آدرس نهایی: {final_url or url}', '', txt]
    return text_result('\n'.join(out))


# ---------------------------------------------------------------- bridge tool
@S.tool(
    'design_guideline',
    'پل به سرور ام‌سی‌پی طراحی ایت: دستورالعمل ساخت اجزای سایت (هدر، فرم، جدول قیمت و...) از سرور خواهر.',
    {'type': 'object', 'properties': {
        'component': {'type': 'string', 'enum': ['header', 'hero', 'contact-form', 'pricing-table',
                                                 'product-card', 'footer', 'faq', 'article'],
                      'description': 'نام جزء'}},
     'required': ['component']},
)
def design_guideline(component: str):
    out = sibling_call(8801, 'component_guidelines', {'component': component})
    return text_result('پل از سرور سئو به سرور طراحی ایت:\n\n' + out)


# ---------------------------------------------------------------- resources
@S.resource('myeight://seo-checklist', 'چک‌لیست سئوی فنی هفتگی ایت')
def _r1():
    return '\n'.join([
        'چک‌لیست سئوی فنی هفتگی ایت:',
        '۱. عنوان و توضیح متای ۵ صفحهٔ مهم: طول ۶۰ / ۱۲۰-۱۵۵',
        '۲. یکتایی H1 و وجود حداقل دو H2 در هر صفحه',
        '۳. عکس‌های بدون متن جایگزین فارسی',
        '۴. canonical و وضعیت noindex',
        '۵. مجوز خزنده‌های AI و سلامت llms.txt',
        '۶. سرعت سه صفحهٔ کلیدی و اصلاح عکس‌های سنگین',
        '۷. لینک‌های شکستهٔ داخلی',
    ])


@S.resource('myeight://geo-guide', 'راهنمای کوتاه GEO ایت')
def _r2():
    return '\n'.join([
        'GEO (دیده‌شدن در پاسخ هوش مصنوعی) — قاعده‌های عملی ایت:',
        '- robots.txt: خزنده‌های GPTBot، ClaudeBot، PerplexityBot، CCBot، Google-Extended و Amazonbot اجازهٔ کل سایت داشته باشند.',
        '- llms.txt + llms-full.txt در ریشه: معرفی برند، خدمات و لینک صفحات کلیدی به زبان ساده.',
        '- جعبهٔ پاسخ کوتاه در صدر مقاله‌ها؛ FAQ واقعی در پایان؛ اسکیمای Article/FAQPage/Service.',
        '- NAP یکدست در همه‌جا: تلفن ' + K.PHONE_FA + ' | بات مشاوره ' + K.BOT_URL,
    ])


@S.resource('myeight://services', 'فهرست خدمات ایت با آدرس صفحات')
def _r3():
    return K.services_catalog()


@S.resource('myeight://nap', 'اطلاعات تماس رسمی ایت (NAP)')
def _r4():
    return '\n'.join(f'{k}: {v}' for k, v in K.NAP.items())



# ---------------- v2.0.0 additions: more real SEO tools ----------------
@S.tool(
    'heading_outline',
    'واکشی صفحه و استخراج نقشهٔ هدینگ‌ها (H1/H2/H3) با تشخیص ایرادهای ساختاری.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس کامل صفحه'}},
     'required': ['url']},
)
def heading_outline(url: str):
    raw, final_url, err = safe_fetch(url)
    if err:
        return text_result(f'واکشی نشد: {err}', error=True)
    p = parse_page(raw)
    h1 = [h for h in p.h1 if h]
    h2 = [h for h in p.h2 if h]
    h3 = [h for h in p.h3 if h]
    issues = []
    if len(h1) != 1:
        issues.append(f'تعداد H1 برابر {len(h1)} است؛ باید دقیقاً یکی باشد.')
    if len(h2) < 2:
        issues.append('هدینگ H2 کم است؛ ساختار محتوا پراکنده به نظر می‌رسد.')
    empties = [h for h in (h2 + h3) if len(h.strip()) < 3]
    if empties:
        issues.append(f'{len(empties)} هدینگ تقریباً خالی پیدا شد.')
    too_long = [h for h in h2 if len(h) > 80]
    if too_long:
        issues.append(f'{len(too_long)} هدینگ H2 بلندتر از ۸۰ کاراکتر است.')
    lines = ['نقشهٔ هدینگ‌های صفحه:', f'H1 ({len(h1)}): ' + (' | '.join(h1[:3]) or '—'),
             f'H2 ({len(h2)}): ' + ' | '.join(h2[:8]), f'H3 ({len(h3)}): ' + ' | '.join(h3[:10])]
    lines.append('')
    lines.append('ایرادها: ' + ('؛ '.join(issues) if issues else 'ساختار هدینگ سالم است.'))
    return text_result('\n'.join(lines))


@S.tool(
    'link_report',
    'گزارش لینک‌های صفحه: داخلی/خارجی، nofollow، متن لنگر و پیشنهاد بهبود.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس کامل صفحه'}},
     'required': ['url']},
)
def link_report(url: str):
    raw, final_url, err = safe_fetch(url)
    if err:
        return text_result(f'واکشی نشد: {err}', error=True)
    netloc = urllib.parse.urlparse(final_url or url).netloc
    tags = re.findall(r'<a\b([^>]*)>(.*?)</a>', raw, re.S | re.I)
    internal, external, nofollow, anchors = 0, 0, 0, []
    for attrs, txt in tags:
        m = re.search(r'href=["\']([^"\']+)', attrs)
        if not m:
            continue
        href = m.group(1).strip()
        anchor = re.sub(r'<[^>]+>', '', txt).strip()[:60]
        if href.startswith(('mailto:', 'tel:', 'javascript:')):
            continue
        loc = urllib.parse.urlparse(href).netloc
        is_internal = (loc == '') or (loc == netloc)
        if is_internal:
            internal += 1
        else:
            external += 1
        if 'nofollow' in attrs.lower():
            nofollow += 1
        if anchor and len(anchors) < 8:
            anchors.append(anchor)
    notes = []
    if internal < 3:
        notes.append('لینک داخلی کم است؛ حداقل ۳ تا ۵ لینک مرتبط اضافه کنید.')
    if external > 30:
        notes.append('لینک خارجی زیاد است؛ از ارزش صفحه می‌کاهد.')
    if anchors and all(len(a) < 12 for a in anchors[:3]):
        notes.append('متن لنگرها خیلی کوتاه‌اند؛ از عبارات توصیفی استفاده کنید.')
    out = [f'لینک داخلی: {internal} | لینک خارجی: {external} | nofollow: {nofollow}',
           'نمونهٔ لنگرها: ' + ' | '.join(anchors[:6]),
           'پیشنهاد: ' + ('؛ '.join(notes) if notes else 'الگوی لینک‌دهی سالم است.')]
    return text_result('\n'.join(out))


@S.tool(
    'image_alt_audit',
    'بررسی متن جایگزین (alt) تک‌تک تصاویر صفحه با فهرست موارد فاقد alt.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس کامل صفحه'}},
     'required': ['url']},
)
def image_alt_audit(url: str):
    raw, final_url, err = safe_fetch(url)
    if err:
        return text_result(f'واکشی نشد: {err}', error=True)
    imgs = re.findall(r'<img\b[^>]*>', raw, re.I)
    missing, decorative, good = [], 0, 0
    for tag in imgs:
        alt = re.search(r'alt=["\']([^"\']*)["\']', tag, re.I)
        src = re.search(r'(?:src|data-src)=["\']([^"\']*)["\']', tag, re.I)
        a = (alt.group(1).strip() if alt else '')
        if not a:
            missing.append((src.group(1)[-60:] if src else '?'))
        elif a.strip() in ('', 'img', 'image', 'عکس', 'تصویر'):
            decorative += 1
        else:
            good += 1
    lines = [f'مجموع تصاویر: {len(imgs)} | alt معنادار: {good} | alt خالی‌عنوان: {decorative} | بدون alt: {len(missing)}']
    if missing:
        lines.append('نمونهٔ srcهای بدون alt:')
        lines += [' - ' + s for s in missing[:6]]
        lines.append('برای هر تصویر متن جایگزین فارسی توصیفی بنویسید؛ فقط تزئینی‌ها alt="" بگیرند.')
    return text_result('\n'.join(lines))


@S.tool(
    'readability_score',
    'سنجش خوانایی متن فارسی: طول جمله، تراکم کلمه‌های بلند و نمرهٔ ۰ تا ۱۰۰.',
    {'type': 'object', 'properties': {
        'text': {'type': 'string', 'description': 'متن فارسی برای سنجش (حداقل ۱۰۰ کلمه)'}},
     'required': ['text']},
)
def readability_score(text: str):
    t = re.sub(r'<[^>]+>', ' ', text)
    t = ' '.join(t.split())
    if len(t.split()) < 60:
        return text_result('متن کوتاه‌تر از ۶۰ کلمه است؛ برای سنجش واقعی متن بلندتری بدهید.', error=True)
    sentences = [s for s in re.split(r'[.!?؟؛…]+', t) if len(s.split()) > 2]
    words = t.split()
    avg = len(words) / max(1, len(sentences))
    long_s = [s for s in sentences if len(s.split()) > 25]
    long_ratio = len(long_s) / max(1, len(sentences))
    heavy = [w for w in words if len(w) > 7]
    heavy_ratio = len(heavy) / max(1, len(words))
    score = 100
    score -= max(0, (avg - 15)) * 3
    score -= long_ratio * 60
    score -= heavy_ratio * 120
    score = max(12, min(100, round(score)))
    tips = []
    if avg > 20:
        tips.append('میانگین جمله‌ها بلند است؛ جمله‌های بالای ۲۰ کلمه را بشکنید.')
    if long_ratio > 0.2:
        tips.append('بیش از ۲۰٪ جمله‌ها بلندند؛ در فارسی وب، جملهٔ ۹ تا ۱۷ کلمه‌ای ایده‌آل است.')
    if heavy_ratio > 0.18:
        tips.append('تراکم کلمه‌های تخصصی بلند بالاست؛ جاهای سخت را ساده باز کنید.')
    verdict = 'عالی' if score >= 80 else ('خوب' if score >= 62 else ('نیازمند بازنویسی' if score >= 45 else 'سخت‌خوان'))
    out = [f'نمرهٔ خوانایی: {score}/100 ({verdict})',
           f'تعداد جمله: {len(sentences)} | میانگین کلمه در جمله: {avg:.1f} | نسبت جملهٔ بلند: {long_ratio:.0%} | واژه‌های سنگین: {heavy_ratio:.0%}']
    if tips:
        out += ['پیشنهاد:', '- ' + '\n- '.join(tips)]
    return text_result('\n'.join(out))


@S.tool(
    'sitemap_check',
    'بررسی sitemap.xml دامنه: شمارش آدرس‌ها، تشخیص ایندکس نقشه‌ها و سلامت llms.txt.',
    {'type': 'object', 'properties': {
        'domain': {'type': 'string', 'description': 'دامنه، مثل example.com'}},
     'required': ['domain']},
)
def sitemap_check(domain: str):
    d = domain.strip().replace('https://', '').replace('http://', '').strip('/')
    raw, _, err = safe_fetch(f'https://{d}/sitemap.xml', max_bytes=1_500_000)
    if err:
        return text_result(f'sitemap.xml واکشی نشد: {err}', error=True)
    locs = re.findall(r'<loc>([^<]+)</loc>', raw)
    is_index = '<sitemapindex' in raw
    llms_raw, _, llms_err = safe_fetch(f'https://{d}/llms.txt', max_bytes=200_000)
    lines = [f'sitemap.xml موجود است؛ تعداد loc: {len(locs)}',
             'نوع: ' + ('نقشهٔ مادر (sitemap index) — خزنده‌ها را به نقشه‌های فرعی هدایت می‌کند' if is_index else 'نقشهٔ سادهٔ URL')]
    if locs:
        lines.append('نمونه‌ها: ' + ' | '.join(u[:70] for u in locs[:5]))
    lines.append('llms.txt: ' + ('موجود ✓' if not llms_err else f'موجود نیست ({llms_err[:60]}) — برای GEO اضافه کنید'))
    if not locs:
        lines.append('هشدار: هیچ loc در نقشه پیدا نشد؛ ساختار XML را بررسی کنید.')
    return text_result('\n'.join(lines))


_SCHEMA_REQ = {
    'Article': ['headline', 'author', 'datePublished'],
    'NewsArticle': ['headline', 'datePublished'],
    'FAQPage': ['mainEntity'],
    'LocalBusiness': ['name', 'address', 'telephone'],
    'Organization': ['name', 'url'],
    'Product': ['name', 'offers'],
    'Service': ['name', 'provider'],
    'BreadcrumbList': ['itemListElement'],
    'HowTo': ['name', 'step'],
    'Event': ['name', 'startDate', 'location'],
}


@S.tool(
    'schema_validate',
    'اعتبارسنجی JSON-LD: فیلدهای الزامی هر نوع اسکیما و ایرادهای ساختاری به فارسی.',
    {'type': 'object', 'properties': {
        'jsonld': {'type': 'string', 'description': 'متن JSON-LD (یک شیء یا آرایهٔ @graph)'}},
     'required': ['jsonld']},
)
def schema_validate(jsonld: str):
    try:
        data = json.loads(jsonld)
    except Exception as ex:
        return text_result(f'JSON نامعتبر است: {type(ex).__name__} — {str(ex)[:120]}', error=True)
    items = data.get('@graph') if isinstance(data, dict) and '@graph' in data else (data if isinstance(data, list) else [data])
    report, ok_all = [], True
    for i, obj in enumerate(items):
        if not isinstance(obj, dict):
            report.append(f'مورد {i+1}: شیء JSON نیست.')
            ok_all = False
            continue
        t = obj.get('@type', '')
        if not t:
            report.append(f'مورد {i+1}: @type تعریف نشده.')
            ok_all = False
            continue
        req = _SCHEMA_REQ.get(str(t), None)
        if req is None:
            report.append(f'مورد {i+1} ({t}): نوع شناخته‌شده نیست؛ فهرست پشتیبانی‌شده: {", ".join(_SCHEMA_REQ)}')
            continue
        missing = [f for f in req if f not in obj or obj[f] in ('', None, [], {})]
        if missing:
            ok_all = False
            report.append(f'مورد {i+1} ({t}): فیلد الزامی غایب — {", ".join(missing)}')
        else:
            report.append(f'مورد {i+1} ({t}): فیلدهای الزامی کامل ✓')
    head = 'نتیجهٔ اعتبارسنجی: ' + ('سلامت ✓ آمادهٔ درج' if ok_all else 'نیازمند اصلاح')
    return text_result(head + '\n' + '\n'.join(report))


@S.tool(
    'redirect_check',
    'ردیابی زنجیرهٔ ریدایرکت یک آدرس تا مقصد نهایی با کد وضعیت هر پرش.',
    {'type': 'object', 'properties': {
        'url': {'type': 'string', 'description': 'آدرس شروع'}},
     'required': ['url']},
)
def redirect_check(url: str):
    import http.client as _hc
    cur = url
    hops = []
    try:
        for _ in range(6):
            p = urllib.parse.urlparse(cur)
            if p.scheme not in ('http', 'https'):
                hops.append('اسکیمای نامعتبر: ' + cur[:80])
                break
            conn = (_hc.HTTPSConnection(p.netloc, timeout=10, context=ssl._create_unverified_context())
                    if p.scheme == 'https' else _hc.HTTPConnection(p.netloc, timeout=10))
            conn.request('GET', p.path or '/', headers={'User-Agent': UA})
            r = conn.getresponse()
            code, loc = r.status, r.headers.get('Location')
            r.read(64)
            conn.close()
            hops.append(f'{code} {cur[:80]}')
            if code in (301, 302, 303, 307, 308) and loc:
                nxt = urllib.parse.urljoin(cur, loc)
                cur = nxt
                continue
            break
        else:
            hops.append('زنجیرهٔ بلندتر از ۶ پرش؛ برای کاربر و خزنده بد است.')
    except Exception as ex:
        hops.append(f'خطا: {type(ex).__name__} — {str(ex)[:120]}')
    final = hops[-1]
    verdict = ('مستقیم و تمیز ✓' if len(hops) == 1 and '200' in final
               else 'یک پرش قابل‌قبول' if len(hops) == 2 else 'زنجیرهٔ طولانی — به مقصد نهایی 301 بزنید')
    return text_result('زنجیرهٔ ریدایرکت:\n- ' + '\n- '.join(hops) + f'\nارزیابی: {verdict}')


@S.tool(
    'design_review_brief',
    'پل به سرور طراحی ایت: دستورالعمل ساخت اجزا برای گزارش سئو/محتوا.',
    {'type': 'object', 'properties': {
        'component': {'type': 'string', 'description': 'نام اجزا مثل header یا pricing_table'}},
     'required': ['component']},
)
def design_review_brief(component: str):
    out = sibling_call(8801, 'component_guidelines', {'component': component})
    return text_result('از سرور طراحی ایت:\n' + out)


if __name__ == '__main__':
    S.serve()
