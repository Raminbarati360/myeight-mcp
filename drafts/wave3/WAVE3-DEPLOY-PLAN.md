# پلن دیپلوی موج ۳ — es-mcp v4.0 + پایش سلامت + بکاپ خودکار

تاریخ تهیهٔ پیش‌نویس: ۲۰۲۶-۱۲-۱۵
وضعیت: **فقط پیش‌نویس — هیچ تغییری روی پروداکشن اعمال نشده است.** اجرا با تأیید صریح شما.

---

## ۱) محتویات پیش‌نویس

| فایل در `drafts/wave3/` | نقش |
|---|---|
| `server_v4.py` | سرور نسخهٔ ۴.۰ — دقیقاً ۴ بلوک تغییر روی v3.1، بقیهٔ ۲۴۲۰ خط دست‌نخورده |
| `update_knowledge_v4.py` | به‌روزرسان idempotent دانش: `mcp_self.json`، `es_changelog.json`، `health.json` |
| `ops/tg_alert.sh` | ماژول مشترک هشدار تلگرام (از طریق همان گیت‌وی tg-bridge) |
| `ops/health_monitor.sh` | پایش ۴ بررسی + هشدار یک‌بار در هر حادثه + پیام بازیابی |
| `ops/backup_mcp.sh` | بکاپ روزانهٔ `mcp/` بدون venv + چرخش ۱۴ نسخهٔ آخر + sha256 |
| `WAVE3-DEPLOY-PLAN.md` | همین سند |
| `WAVE3-README.md` | خلاصه و نمونهٔ خروجی‌های واقعی دودآزمون |
| `PRE-DEPLOY-BASELINE-2026-12-15.txt` | وضعیت ثبت‌شدهٔ پروداکشن قبل از شروع |

## ۲) تغییرات v4 نسبت به v3.1 (دقیقاً ۴ بلوک)

1. **`SERVER_VERSION = "4.0"`**
2. **۳ ابزار جدید** (همگی فقط‌خواندنی، با همان الگوی `@mcp.tool(annotations=_RO)`):
   - `get_price_table()` — جدول فشردهٔ قیمت همهٔ پلن‌ها + S3 با «پاسخ قابل‌نقل یک‌خطی»؛ مکمل `get_pricing` (که متن پرسر‌وجود دارد) برای ایجنت‌هایی که عدد دقیق می‌خواهند.
   - `get_upgrade_path(current_plan, target_plan=None)` — اختلاف vCPU/RAM/دیسک و قیمت ماهانه/سالانه بین دو پلن؛ بدون پلن مقصد، پلن بالاترِ بعدی پیشنهاد می‌شود. همهٔ عددها محاسبهٔ واقعی از `brand_facts.json` است، چیزی اختراع نمی‌شود.
   - `get_service_status()` — کارت وضعیت: سلامت زندهٔ پروسه (uptime واقعی از `/proc`)، نسخهٔ کورپوس، تعهدات رسمی (SLA ۹۹.۹٪، تحویل زیر ۵ دقیقه، پشتیبانی ۲۴/۷) از دادهٔ محلی.
   - راهنمای فراخوانی هر ۳ ابزار به `TOOL_ARG_HELP` اضافه شد → `get_tool_help` و `self_health` خودکار «۴۴ ابزار» را نشان می‌دهند.
3. **تازه‌ساز زندهٔ `health.json`** — نخ پس‌زمینه هر ۶۰ ثانیه همان فایل موجود را با نوشتن اتمی (tmp + rename) به‌روز می‌کند و فیلدهای زندهٔ `live`، `uptime_seconds`، `pid` اضافه می‌شود. **نتیجه: صفحهٔ عمومی `/health` بدون هیچ تغییری در nginx، دادهٔ زنده می‌شود** (nginx همان فایل ثابت را می‌خواند؛ فقط محتوایش تازه است).
4. **`ES_MCP_PORT`** — پورت اجرا از متغیر محیطی خوانده می‌شود (پیش‌فرض 8377 = رفتار فعلی)؛ فقط برای اجرای تستی ایزوله.

### چیزهایی که تغییر نمی‌کند
nginx، فایل systemd (`es-mcp.service` — فقط توضیح اختیاری اش)، endpoint عمومی `/mcp`، محدودیت ۳۰ درخواست/دقیقه/IP، هر ۴۱ ابزار قبلی، ۱۹ منبع، ۱۳ پرامپت، کورپوس و محتوای سایت.

## ۳) پیش‌بررسی‌ها (قبل از هر تغییر)

```bash
systemctl is-active es-mcp eit-mcp-bridge tg-bridge nginx      # هر ۴: active
curl -fsS https://mcp.eightserver.com/health | head -3         # status ok
sha256sum /opt/eight/mcp/server/server.py                       # 98bcf0c6dce86aff7e5d9339f4de9ea907ded8c253027b0042799702426ad381
df -h /                                                        # فضای کافی (بکاپ ≈ ۳MB)
```

## ۴) گام‌های اجرا

**گام ۰ — بکاپ پیش از استقرار:**
```bash
B=/opt/eight/backups/wave3-pre-$(date +%Y%m%d-%H%M)
mkdir -p "$B"
cp /opt/eight/mcp/server/server.py "$B/server.py.v3.1"
cp /opt/eight/mcp/knowledge/mcp_self.json "$B/"
cp /opt/eight/mcp/knowledge/es_changelog.json "$B/"
cp /opt/eight/mcp/health.json "$B/"
sudo cp /etc/systemd/system/es-mcp.service "$B/"
```

**گام ۱ — جای‌گذاری کد سرور:**
```bash
cp /opt/eight/mcp/server/server.py /opt/eight/mcp/server/server.py.v31.bak   # رول‌بک سریع
cp /opt/eight/mcp/drafts/wave3/server_v4.py /opt/eight/mcp/server/server.py
/opt/eight/mcp/venv/bin/python -m py_compile /opt/eight/mcp/server/server.py && echo COMPILE_OK
```

**گام ۲ — به‌روزرسانی دانش (idempotent؛ اگر خطا داد قبل از ری‌استارت متوقف شوید):**
```bash
cd /opt/eight/mcp && venv/bin/python drafts/wave3/update_knowledge_v4.py
# خروجی موردانتظار: mcp_self.json: +3 tools → tools_count=44 ، es_changelog.json: +v4.0 entry ، health.json rebuilt
```

**گام ۳ — ری‌استارت و لاگ:**
```bash
sudo systemctl restart es-mcp && sleep 2
systemctl is-active es-mcp
tail -5 /var/log/es-mcp/app.log        # باید «es-mcp v4.0 ... (44 tools)» باشد
```

**گام ۴ — دودآزمون:**
```bash
# initialize + tools/list (اسکریپت دودآزمون موجود در بخش ۶ یا همان روش همیشگی)
# مورد انتظار: serverInfo.version=4.0 ، tools=44 ، سه ابزار جدید در فهرست
# فراخوانی سه ابزار جدید + self_health + what_changed("3.1")
curl -fsS https://mcp.eightserver.com/health    # بعد از ≤۶۰ ثانیه: live=true ، uptime_seconds ، server_version=4.0
curl -s -o /dev/null -w '%{http_code}\n' https://eightserver.com/          # 200
curl -s -o /dev/null -w '%{http_code}\n' https://eightserver.com/docs/mcp-tools   # 200
```

**گام ۵ — نصب اسکریپت‌های ops و تست اول (بدون ارسال واقعی):**
```bash
mkdir -p /opt/eight/mcp/ops
cp /opt/eight/mcp/drafts/wave3/ops/*.sh /opt/eight/mcp/ops/
chmod +x /opt/eight/mcp/ops/*.sh
HEALTH_MONITOR_DRY_RUN=1 /opt/eight/mcp/ops/health_monitor.sh   # هر ۴ بررسی OK، هشدار فقط چاپ می‌شود
TG_ALERT_DRY_RUN=1 /opt/eight/mcp/ops/backup_mcp.sh             # ساخت بکاپ آزمایشی
# یک ارسال آزمایشی واقعی (یک پیام در تلگرام می‌رسد):
/opt/eight/mcp/ops/tg_alert.sh "آزمون هشدار موج ۳ — مسیر هشدار فعال است."
```

**گام ۶ — نصب cron (دو خط جدید؛ خطوط موجود دست‌نخورده):**
```bash
crontab -l > /tmp/cron-backup-wave3.txt
( crontab -l; \
  echo '*/5 * * * * /opt/eight/mcp/ops/health_monitor.sh >> /opt/eight/mcp/ops/monitor-cron.log 2>&1 # es-mcp-health-monitor'; \
  echo '50 3 * * * /opt/eight/mcp/ops/backup_mcp.sh >> /opt/eight/mcp/ops/backup-cron.log 2>&1 # es-mcp-daily-backup' \
) | crontab -
crontab -l   # تأیید
```
- ساعت ۰۳:۵۰ عمداً از بکاپ‌های موجود (۰۲:۱۰، ۰۳:۲۵، ۰۳:۳۰، ۰۳:۳۵) فاصله دارد.
- زمان‌ها به وقت سرور (UTC) است؛ ۰۳:۵۰ UTC = ۰۷:۲۰ تهران.

**گام ۷ — پس‌کارهای رجیستری و محتوا (پیشنهاد: به‌عنوان «موج ۳-ب» جداگانه):**
- `registry/server.json`: نسخهٔ 4.0.0 و `toolCount: 44`؛ `registry/tools-catalog.json`: +۳ ابزار
- به‌روزرسانی «۴۱ ابزار» → «۴۴ ابزار» در `docs/mcp-tools`، هاب `/mcp`، `llms-full.txt`
- IndexNow برای صفحات تغییر یافته

## ۵) رول‌بک کامل (هر مرحله مستقل)

```bash
# کد → v3.1:
cp /opt/eight/mcp/server/server.py.v31.bak /opt/eight/mcp/server/server.py
sudo systemctl restart es-mcp
# دانش → قبل از موج ۳:
B=$(ls -1d /opt/eight/backups/wave3-pre-* | tail -1)
cp "$B/mcp_self.json" "$B/es_changelog.json" /opt/eight/mcp/knowledge/
# حذف cronهای موج ۳:
crontab -l | grep -v 'es-mcp-health-monitor\|es-mcp-daily-backup' | crontab -
# health.json → نسخهٔ بدون فیلدهای زنده:
cp "$B/health.json" /opt/eight/mcp/health.json
/opt/eight/mcp/venv/bin/python /opt/eight/mcp/scripts/health_build.py
```
نکته: بعد از رول‌بک، نسخهٔ ۳.۱ فایل health.json را نمی‌نویسد؛ اجرای `health_build.py` فیلدهای زندهٔ v4 را پاک می‌کند.

## ۶) معیار پذیرش

- [ ] `initialize` → `serverInfo.version = 4.0`
- [ ] `tools/list` → دقیقاً ۴۴ ابزار، شامل سه نام جدید
- [ ] خروجی معتبر از هر سه ابزار جدید (نمونهٔ واقعی در `WAVE3-README.md`)
- [ ] `/health` → حداکثر ۶۰ ثانیه بعد از ری‌استارت دارای `live:true` و `uptime_seconds`
- [ ] لاگ مانیتور: یک دور «OK (all checks green)» با `HEALTH_MONITOR_DRY_RUN=1`
- [ ] یک فایل بکاپ در `/opt/eight/backups/mcp/` همراه `.sha256`
- [ ] nginx conf و صفحات سایت: صفر تغییر (mtime و هش ثابت)

## ۷) ریسک‌ها و ملاحظات

- نوشتن `health.json` از پروسهٔ سرور: مجاز طبق `ReadWritePaths=/opt/eight/mcp`؛ اتمی است و خوانندهٔ هم‌زمان نیمه‌فایل نمی‌بیند. اگر `health_build.py` جدا اجرا شود فیلدهای زنده موقتاً حذف می‌شوند و تا ۶۰ ثانیه بعد برمی‌گردند — سازگار.
- مانیتور سشن‌های MCP خود را می‌بندد (`DELETE`) تا روی سرور سشن انباشته نشود؛ مصرفش ~۵ درخواست در ۵ دقیقه (خیلی پایین‌تر از سقف ۳۰/دقیقه).
- بکاپ فقط روی دیسک همین سرور است؛ انتقال برون‌سپاری بکاپ موضوع یک موج جداگانه است.
- ابزار `get_service_status` هیچ عددی اختراع نمی‌کند: uptime از `/proc`، تعهدات از `brand_facts.json`، تازگی از `meta.json`.
