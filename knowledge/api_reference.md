# مرجع API ایت‌سرور

مرجع زیر همهٔ مسیرهای مدیریت نسخهٔ `v1` را خلاصه می‌کند؛ احراز هویت همهٔ مسیرها با سربرگ `Authorization: Bearer <توکن API پروژه>` انجام می‌شود و پیشوند همهٔ مسیرها `/api/v1/` است.

برای آدرس پایهٔ API ایت‌سرور، متغیر `ES_API` را از پنل کاربری تنظیم کنید؛ اکثر فهرست‌ها با پوشش `objects` و `meta` پاسخ می‌دهند و جزئیات به‌صورت شیء مستقیم برمی‌گردد.

## پروژه‌ها

- `GET /api/v1/projects/` — فهرست پروژه‌ها (وضعیت‌های پاسخ: 200، 401)
- `POST /api/v1/projects/` — ساخت پروژه (پارامترها: data؛ وضعیت‌های پاسخ: 201، 400، 401)
- `DELETE /api/v1/projects/{project_guid}/` — حذف پروژهٔ خالی (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200، 401، 404، 409، 500)
- `GET /api/v1/projects/{project_guid}/` — جزئیات پروژه (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200، 400، 401، 403)
- `PUT /api/v1/projects/{project_guid}/` — تغییر نام پروژه (پارامترها: data، project_guid؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)

## توکن‌های API

- `GET /api/v1/project/{project_guid}/security/apitokens/` — فهرست توکن‌ها (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200، 400، 401، 403)
- `POST /api/v1/project/{project_guid}/security/apitokens/` — ساخت توکن API (پارامترها: project_guid، data؛ وضعیت‌های پاسخ: 200، 400، 401، 403)
- `DELETE /api/v1/project/{project_guid}/security/apitokens/{id}` — باطل کردن توکن (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 204، 400، 401، 403)

## کلیدهای SSH

- `GET /api/v1/project/{project_guid}/security/sshkeys/` — فهرست کلیدهای عمومی (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200)
- `POST /api/v1/project/{project_guid}/security/sshkeys/` — ثبت کلید عمومی (پارامترها: project_guid، payload؛ وضعیت‌های پاسخ: 201، 400)
- `DELETE /api/v1/project/{project_guid}/security/sshkeys/{id}` — حذف کلید عمومی (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 204، 400)

## ماشین مجازی

- `GET /api/v1/project/{project_guid}/vmmachine/` — فهرست سرورها (پارامترها: project_guid، offset، limit؛ وضعیت‌های پاسخ: 200، 401، 403)
- `POST /api/v1/project/{project_guid}/vmmachine/` — ساخت سرور (پارامترها: project_guid، data؛ وضعیت‌های پاسخ: 200، 400، 401، 402، 403، 404، 409، 503)
- `GET /api/v1/project/{project_guid}/vmmachine/catalog/` — انتخاب‌های ساخت سرور (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200، 400، 401، 403)
- `GET /api/v1/project/{project_guid}/vmmachine/packages/` — فهرست بسته‌ها (پارامترها: project_guid، vm_id، offset، limit؛ وضعیت‌های پاسخ: 200، 401، 403، 404)
- `DELETE /api/v1/project/{project_guid}/vmmachine/{id}/` — حذف سرور (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/console/` — دریافت آدرس کنسول (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/poweroff/` — خاموش کردن سرور (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/poweron/` — روشن کردن سرور (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/reboot/` — راه‌اندازی مجدد سرور (پارامترها: project_guid، id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/reinstall/` — نصب مجدد سیستم‌عامل (پارامترها: project_guid، id، data؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/vmmachine/{id}/rescale/` — تغییر اندازه سرور (پارامترها: project_guid، id، data؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `GET /api/v1/project/{project_guid}/vmmachine/{name}/` — جزئیات سرور (پارامترها: project_guid، name؛ وضعیت‌های پاسخ: 200، 401، 403، 404)
- `GET /api/v1/project/{project_guid}/vmmachine/{name}/operations/` — تاریخچه عملیات سرور (پارامترها: project_guid، name؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)

## باکت و کلیدهای ذخیره‌سازی

- `GET /api/v1/project/{project_guid}/s3/buckets/` — فهرست باکت‌ها (پارامترها: project_guid، include_usage؛ وضعیت‌های پاسخ: 200، 401، 403، 503)
- `POST /api/v1/project/{project_guid}/s3/buckets/` — ساخت باکت خصوصی یا عمومی (پارامترها: data، project_guid؛ وضعیت‌های پاسخ: 201، 202، 400، 401، 403، 409، 503)
- `DELETE /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/` — حذف امن باکت خالی (پارامترها: project_guid، bucket_name؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 409)
- `GET /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/` — جزئیات و وضعیت باکت (پارامترها: project_guid، bucket_name، include_usage؛ وضعیت‌های پاسخ: 200، 401، 403، 404، 503)
- `PATCH /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/` — تغییر تنظیمات باکت (پارامترها: data، project_guid، bucket_name؛ وضعیت‌های پاسخ: 200، 400، 401، 403)
- `GET /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/keys/` — فهرست کلیدهای باکت (پارامترها: project_guid، bucket_name؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)
- `POST /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/keys/` — ساخت کلید S3 (پارامترها: data، project_guid، bucket_name؛ وضعیت‌های پاسخ: 201، 400، 401، 403، 404)
- `DELETE /api/v1/project/{project_guid}/s3/buckets/{bucket_name}/keys/{key_id}/` — حذف کلید S3 (پارامترها: project_guid، bucket_name، key_id؛ وضعیت‌های پاسخ: 200، 400، 401، 403، 404)

## جست‌وجوی اسناد — مدیریت

- `GET /api/v1/project/{project_guid}/search-service/indexes/` — فهرست ایندکس‌ها (پارامترها: project_guid، offset، limit؛ وضعیت‌های پاسخ: 200)
- `POST /api/v1/project/{project_guid}/search-service/indexes/` — ساخت ایندکس (پارامترها: project_guid، data؛ وضعیت‌های پاسخ: 200، 403، 503)
- `GET /api/v1/project/{project_guid}/search-service/indexes/billing/` — برآورد هزینه جست‌وجو (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200)
- `GET /api/v1/project/{project_guid}/search-service/indexes/summary/` — خلاصه ایندکس‌ها (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200)
- `GET /api/v1/project/{project_guid}/search-service/indexes/usage/` — مصرف روزانه جست‌وجو (پارامترها: project_guid؛ وضعیت‌های پاسخ: 200)
- `DELETE /api/v1/project/{project_guid}/search-service/indexes/{name}/` — حذف ایندکس (پارامترها: name، project_guid؛ وضعیت‌های پاسخ: 200)
- `GET /api/v1/project/{project_guid}/search-service/indexes/{name}/documents/` — مشاهده اسناد ایندکس (پارامترها: project_guid، name، from، size؛ وضعیت‌های پاسخ: 200)
- `POST /api/v1/project/{project_guid}/search-service/indexes/{name}/query/` — اجرای پرس‌وجوی مدیریت (پارامترها: project_guid، name، data؛ وضعیت‌های پاسخ: 200، 400)

## تیکت‌ها

- `GET /api/v1/project/{project_guid}/ticket/` — فهرست تیکت‌های پروژه (پارامترها: project_guid، offset، limit؛ وضعیت‌های پاسخ: 200)
- `POST /api/v1/project/{project_guid}/ticket/` — ثبت تیکت پروژه (پارامترها: project_guid، data؛ وضعیت‌های پاسخ: 200، 400)
- `GET /api/v1/project/{project_guid}/ticket/{ticket_id}` — جزئیات تیکت و پاسخ‌های پشتیبانی (پارامترها: project_guid، ticket_id؛ وضعیت‌های پاسخ: 200، 404)
- `POST /api/v1/project/{project_guid}/ticket/{ticket_id}/message` — افزودن پیام به تیکت (پارامترها: project_guid، ticket_id، data؛ وضعیت‌های پاسخ: 200، 404، 409)

## قراردادهای مشترک

- واحدهای مالی بر حسب تومان با کد `IRT` و ظرفیت باکت بر حسب GiB است.
- برای عیب‌یابی از گزینهٔ `curl --fail-with-body` استفاده کنید تا بدنهٔ خطا حفظ شود.
- عملیات ساخت و تغییر منبع ممکن است غیرهمزمان باشد؛ وضعیت نهایی را از جزئیات منبع یا مسیر پیگیری همان سرویس بگیرید.
