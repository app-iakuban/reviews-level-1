#!/usr/bin/env python3
"""Сборка v2: мозаика лиц в hero + стена кружочков + аватар-ряд финала.

Данные: data/quotes_p{1,2,3}.json. Порядок: свежий выпуск сверху (p3 → p2 → p1).
Фото: assets/people/<key>.jpg (из фотоохоты); если фото нет — фолбэк на
assets/posters/<key>.jpg (кадр из Zoom). Числа-статистика — по data-stat.
Блоки «Как проверить академию» и FAQ «Отзывы и результаты» — из data/faq.json
(29.09.2026, этап 7 SERM: LLM-readiness), они же дают FAQPage в JSON-LD.

Персональные страницы отзывов (08.12.2026): /reviews/level-1/<ключ>/ — по одной на каждую
публичную карточку (hold и SKIP страниц не получают). Это копия главной, где hero заменён
блоком «один человек»: плеер Kinescope, цитата, кнопки на /icf-level-1/ и в Telegram, ниже
вся стена. Свои title/og (превью в Telegram с лицом: assets/og/<ключ>.jpg, делает
build_og.py), noindex,follow + canonical на главную, в sitemap не идут. Собираются только
в режиме --media kinescope; папки людей, ушедших со стены, сборка удаляет сама.
В зеркало deploy/reviews/level-1/ копировать вместе с index.html: папки p*_*/ и assets/og/.

Запуск:  python3 build.py [--media local|kinescope]
  local     — data-video = media/pN/<file>.mp4 (локальный превью)
  kinescope — embed-ссылки из data/kinescope.json (после заливки видео)
"""
import json
import html
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
INDEX = HERE / "index.html"
PEOPLE = HERE / "assets" / "people"

MEDIA_MODE = "kinescope" if "--media" in sys.argv and "kinescope" in sys.argv else "local"

def dur_iso(d):
    m, s = d.split(":")
    return f"PT{int(m)}M{int(s)}S"


MADRID = ZoneInfo("Europe/Madrid")


def upload_iso(day):
    """uploadDate у VideoObject должен быть полным ISO 8601 с таймзоной.

    Одной даты Google не хватает: Search Console жалуется «missing a timezone»
    и «invalid datetime value» (письмо 08.08.2026). Берём полдень по Мадриду —
    смещение подставляется по дате (зимой +01:00, летом +02:00).
    """
    return datetime.fromisoformat(day).replace(hour=12, tzinfo=MADRID).isoformat(timespec="seconds")

MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def date_ru(day):
    """'2026-07-25' → '25 июля 2026'. Даты выпусков и дата проверки блока «Как проверить»."""
    y, m, d = (int(x) for x in day.split("-"))
    return f"{d} {MONTHS_RU[m - 1]} {y}"


def plural(n, one, few, many):
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many

# Мозаика hero: 16 плиток, 4×4 на десктопе. Первые 12 — отобранные Алексеем лучшие отзывы
# (09.08.2026): на мобилке видны ровно они (CSS прячет .mtile:nth-child(n+13)), и по первому
# экрану кликают чаще всего. Последние 4 — добор до ровного ряда, микс потоков.
MOSAIC = [
    "p2_13_valeriya_pozhichkevich", "p1_01_mariya_silaeva", "p3_09_nursulu_tsupko", "p2_01_andrey_idrisov",
    "p3_12_olga_meerbach", "p2_10_mariya_gnitsevich", "p1_29_nadya_eliseeva", "p3_08_marina_belaya",
    "p2_18_tatyana_bogunova", "p1_27_yaromila_yulanova", "p2_03_veniamin_kozlovskiy", "p1_02_tamilla_buhmiller",
    "p3_04_irina_nakonechnaya", "p1_07_denis_boyko", "p2_14_polina_kartashova", "p3_06_nina_marabyan",
]
# Аватар-ряд в финале
AVATARS = MOSAIC[:16]


def load_cohorts():
    cohorts = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(DATA.glob("quotes_p*.json"))]
    cohorts.sort(key=lambda c: c["graduation"], reverse=True)
    return cohorts


def kinescope_map():
    f = DATA / "kinescope.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


COACH_TAG = ('<span class="ct-long">Профиль на платформе →</span>'
             '<span class="ct-short">Профиль на платформе →</span>')  # короткая — на мобиле ≤600px


def load_coaches():
    """data/coaches.json → (по key, по нормализованному имени) → slug профиля коуча на iakuban.com.

    Выпускник с публичным профилем на платформе получает ссылку на /<slug> (Nuxt, без слэша)
    у имени и метку «Профиль на платформе →». Тот же файл читает /reviews/level-2/ (по имени).
    """
    f = DATA / "coaches.json"
    if not f.exists():
        return {}, {}
    by_key, by_name = {}, {}
    for c in json.loads(f.read_text(encoding="utf-8"))["coaches"]:
        for k in c.get("keys", []):
            by_key[k] = c["slug"]
        for n in [c["name"], *c.get("aliases", [])]:
            by_name[norm_name(n)] = c["slug"]
    return by_key, by_name


def norm_name(n):
    return " ".join(n.lower().replace("ё", "е").split())


COACH_BY_KEY, COACH_BY_NAME = {}, {}


def coach_slug(key, name):
    return COACH_BY_KEY.get(key) or COACH_BY_NAME.get(norm_name(name))


def coach_links(slug, name_html):
    """(имя-ссылка, метка-ссылка). Обычные <a> на Nuxt-профиль без слэша и без UTM;
    data-coach-link ловит скрипт событий coach_profile_click (GA4 + Метрика)."""
    href = f"/{slug}"
    name_a = f'<a class="coach-name" href="{href}" data-coach-link="{slug}">{name_html}</a>'
    tag_a = (f'<a class="coach-tag" href="{href}" data-coach-link="{slug}" '
             f'aria-label="{name_html}: профиль на платформе академии">{COACH_TAG}</a>')
    return name_a, tag_a


def key_of(cohort, item):
    return f'p{cohort["cohort"]}_{item["file"][:-4]}'


def face_src(key):
    """Путь к фото + ?v=mtime — кэш-бастинг: браузер Алексея показывал старые фото из кэша."""
    p = PEOPLE / f"{key}.jpg"
    if not p.exists():
        p = HERE / "assets" / "posters" / f"{key}.jpg"
        rel = f"assets/posters/{key}.jpg"
    else:
        rel = f"assets/people/{key}.jpg"
    return f"{rel}?v={int(p.stat().st_mtime)}"


def video_src(cohort, item, kmap):
    if MEDIA_MODE == "kinescope":
        key = key_of(cohort, item)
        if key not in kmap:
            raise SystemExit(f"нет kinescope-ссылки для {key}")
        return kmap[key]
    return f'media/p{cohort["cohort"]}/{item["file"]}'


def pcard(cohort, item, kmap):
    """Карточка стены: article → кнопка-фото, h3 имя, blockquote цитата, footer с датой выпуска в time.

    blockquote/footer/time — семантика типа «отзывы о компании» (skill seo-llm-readiness,
    page_type_rules §8, 29.09.2026); классы pquote/pdur сохранены, CSS не менялся.
    """
    key = key_of(cohort, item)
    name = html.escape(item["name"])
    quote = html.escape(item["quote"])
    src = html.escape(video_src(cohort, item, kmap))
    grad = cohort["graduation"]
    slug = coach_slug(key, item["name"])
    title, tag = (name, "")
    if slug:
        title, tag_a = coach_links(slug, name)
        tag = f'\n  {tag_a}'
    return (
        f'<article class="pcard reveal">\n'
        f'  <button class="pcircle" data-video="{src}" data-name="{name}" data-quote="«{quote}»" '
        f'aria-label="Видеоотзыв: {name}">'
        f'<img src="{face_src(key)}" alt="{name}" width="560" height="560" loading="lazy">'
        f'<span class="pplay" aria-hidden="true"></span>'
        f'</button>\n'
        f'  <h3>{title}</h3>{tag}\n'
        f'  <blockquote class="pquote">«{quote}»</blockquote>\n'
        f'  <footer class="pdur"><time datetime="{grad}">{date_ru(grad)}</time></footer>\n'
        f'</article>'
    )


def ccard(case, index, kmap):
    """Карточка кейса для карусели «Результаты выпускников».

    case: {key?, name, role, was, now, quote} — key указывает на карточку стены
    (фото + видео того же человека); без key фото берётся из photo (путь).
    «Было/стало» размечено dl: dt «До программы» / «После программы» скрыты визуально
    (.sr-only), но остаются в HTML — иначе парсер не понимает, какая строка «до», а какая «после».
    """
    name = html.escape(case["name"])
    role = html.escape(case.get("role", ""))
    was = html.escape(case["was"])
    now = html.escape(case["now"])
    quote = html.escape(case["quote"])
    key = case.get("key")
    slug = coach_slug(key or "", case["name"])
    title, tag = (name, "")
    if slug:
        title, tag = coach_links(slug, name)
    if key:
        img = face_src(key)
        c, it = index[key]
        video = html.escape(video_src(c, it, kmap))
        vbtn = (
            f'\n  <button class="cvideo" data-video="{video}" data-name="{name}" '
            f'data-quote="«{html.escape(it["quote"])}»"><span class="ic" aria-hidden="true"></span>'
            f'Смотреть видеоотзыв</button>'
        )
    else:
        img = html.escape(case["photo"])
        vbtn = ""
    return (
        f'<article class="ccard">\n'
        f'  <div class="ccard-top">'
        f'<img src="{img}" alt="{name}" width="120" height="120" loading="lazy">'
        f'<div><h3 class="cname">{title}</h3><div class="crole">{role}</div>{tag}</div></div>\n'
        f'  <dl class="cab">\n'
        f'    <div class="row was"><dt class="sr-only">До программы</dt><dd>{was}</dd></div>\n'
        f'    <div class="row now"><dt class="sr-only">После программы</dt><dd>{now}</dd></div>\n'
        f'  </dl>\n'
        f'  <q>{quote}</q>{vbtn}\n'
        f'</article>'
    )


BASE_URL = "https://iakuban.com/reviews/level-1"
PAGE_URL = BASE_URL + "/"   # канонический адрес статики — со слэшем
PUBLISHED = "2026-08-07"     # день публикации страницы («го» Алексея 07.08.2026)


def load_faq():
    f = DATA / "faq.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def fill(text, ctx):
    """Плейсхолдеры faq.json: {total}, {total_word}, {updated_time}. Без str.format — в HTML есть фигурные скобки CSS."""
    for k, v in ctx.items():
        text = text.replace("{" + k + "}", v)
    return text


def strip_tags(s):
    """Текст ответа для FAQPage: все теги снимаем, кроме <a href> (Google допускает ссылки в acceptedAnswer.text;
    без них в разметке висело бы «Ссылки: Яндекс.Карты, b17.ru…» без адресов). target/rel у ссылок убираем."""
    s = re.sub(r'<a\s+href="([^"]+)"[^>]*>', r'<a href="\1">', s)
    s = re.sub(r"<(?!a href=|/a>)[^>]+>", "", s)
    return html.unescape(s).replace("\xa0", " ")


def verify_html(faq, ctx):
    return "\n".join(
        f'<div class="vitem">\n  <dt>{html.escape(v["dt"])}</dt>\n  <dd>{fill(v["dd"], ctx)}</dd>\n</div>'
        for v in faq["verify"]
    )


def faq_html(faq, ctx):
    out = []
    for i, it in enumerate(faq["items"], 1):
        out.append(
            f'<details class="faq-item" id="faq-{i}">\n'
            f'  <summary><h3>{html.escape(it["q"])}</h3></summary>\n'
            f'  <div class="faq-body"><p>{fill(it["a"], ctx)}</p></div>\n'
            f'</details>'
        )
    return "\n".join(out)


def jsonld(ordered, kmap, faq, ctx):
    """@graph: CollectionPage + ItemList из VideoObject (без aggregateRating — решение Алексея №9)
    и FAQPage из data/faq.json (текст ответов = видимый текст без тегов)."""
    items = []
    for pos, (c, it) in enumerate(ordered, 1):
        key = key_of(c, it)
        video = {
            "@type": "VideoObject",
            "name": f'Видеоотзыв: {it["name"]}',
            "description": it["quote"],
            "thumbnailUrl": f"{BASE_URL}/assets/posters/{key}.jpg",
            "uploadDate": upload_iso(c["graduation"]),
            "duration": dur_iso(it["duration"]),
            "inLanguage": "ru",
        }
        if MEDIA_MODE == "kinescope" and key in kmap:
            video["embedUrl"] = kmap[key]
        items.append({"@type": "ListItem", "position": pos, "item": video})
    org = {
        "@type": "EducationalOrganization",
        "@id": "https://iakuban.com/#organization",
        "name": "Iakuban Coaching Academy",
        "alternateName": [
            "Академия коучинга Алексея Якубана",
            "Академия Алексея Якубана",
            "Академия Якубана",
            "IAKUBAN COACHING ACADEMY S.L.",
        ],
        "url": "https://iakuban.com",
        "logo": "https://iakuban.com/logo-512.png",
        # sameAs — ровно три профиля из BRANDCORE 6.3 (карточка Я.Бизнеса числовой формой)
        "sameAs": [
            "https://www.youtube.com/@iakuban",
            "https://t.me/iakuban",
            "https://yandex.ru/maps/org/86349660849/",
        ],
        "founder": {
            "@type": "Person",
            "@id": "https://iakuban.com/#person",
            "name": "Алексей Якубан",
            "alternateName": "Aleksei Iakuban",
            "description": "Основатель Iakuban Coaching Academy, коуч PCC ICF, 2 500+ часов коучинговой практики",
        },
    }
    page = {
        "@type": "CollectionPage",
        "@id": PAGE_URL + "#webpage",
        "name": "Отзывы выпускников: аккредитованная ICF программа, Level 1. Академия Алексея Якубана",
        "description": f"Отзывы выпускников первой ступени академии коучинга Алексея Якубана (аккредитованная ICF программа обучения, уровень Level 1, программа «Магия и наука коучинга»): {len(ordered)} видеоистории — записаны в день вручения сертификатов, без сценария.",
        "url": PAGE_URL,
        "inLanguage": "ru",
        "datePublished": PUBLISHED,
        "about": {"@id": "https://iakuban.com/#organization"},
        "publisher": org,
        "isPartOf": {"@type": "WebSite", "@id": "https://iakuban.com/#website", "name": "Iakuban Coaching Academy", "url": "https://iakuban.com"},
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(ordered), "itemListElement": items},
    }
    graph = [page]
    if faq:
        page["dateModified"] = faq["updated"]
        graph.append({
            "@type": "FAQPage",
            "@id": PAGE_URL + "#faq",
            "url": PAGE_URL + "#faq",
            "name": faq["faq_title"],
            "inLanguage": "ru",
            "isPartOf": {"@id": PAGE_URL + "#webpage"},
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": it["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": strip_tags(fill(it["a"], ctx))},
                }
                for it in faq["items"]
            ],
        })
    data = {"@context": "https://schema.org", "@graph": graph}
    return ('<script type="application/ld+json">\n'
            + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            + "\n</script>")


def replace_block(src, start, end, content):
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(src):
        raise SystemExit(f"в index.html нет блока {start} … {end}")
    # lambda: content подставляется литерально (в JSON-LD есть \" — строковая замена re.sub их съедает)
    return pattern.sub(lambda m: start + "\n" + content + "\n    " + end, src)


# ---------- персональные страницы отзывов: /reviews/level-1/<ключ>/ ----------
PROGRAM = "Магия и наука коучинга"   # имя программы; аккредитация — только описанием рядом (ICF-нейминг)
# та же строка, что в hero главной; на мобильном делится на две строки без висящей точки
LEVEL_LINE = ('<span>Аккредитация ICF, Level 1</span><span class="lv-sep"> · </span>'
              '<span>программа «Магия и наука коучинга»</span>')
LANDING_URL = "https://iakuban.com/icf-level-1/"
DEEP_DIR_RE = re.compile(r"^p\d+_\d+_[a-z0-9_]+$")

DEEP_CSS = """
/* ---------- персональная страница отзыва (build.py, deep_page) ---------- */
.spot{background:linear-gradient(180deg,#F2F5FC 0%,#FFFFFF 100%);padding-top:calc(88px + clamp(20px,4vw,52px));padding-bottom:clamp(40px,6vw,72px)}
.spot-in{display:grid;grid-template-columns:1.25fr 1fr;grid-template-areas:"video head" "video body";grid-template-rows:auto 1fr;column-gap:clamp(28px,4vw,52px);row-gap:22px}
.spot-head{grid-area:head;align-self:end}
.spot-video{grid-area:video;align-self:center}
.spot-body{grid-area:body}
.spot .eyebrow{font-size:14px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink2);margin-bottom:14px;font-weight:500}
.spot h1{font-size:clamp(30px,3.4vw,46px);color:var(--ink);text-wrap:balance}
.spot .level-line{display:inline-block;margin-top:14px;padding:7px 14px;border-radius:999px;background:rgba(61,61,240,.08);color:var(--accent);font-size:clamp(13px,1.4vw,15px);font-weight:500;line-height:1.4;text-wrap:balance}
.spot-video iframe{width:100%;aspect-ratio:16/9;border:0;border-radius:16px;background:#000;display:block;box-shadow:0 18px 48px rgba(20,24,60,.18)}
.spot-quote{font-size:clamp(17px,1.7vw,20px);line-height:1.5;color:var(--ink)}
.spot .cta-row{display:flex;gap:12px;flex-wrap:wrap;margin-top:24px}
.spot .btn{font-size:17px;padding:16px 26px}
.spot-more{margin-top:18px;font-size:15.5px}
.spot-more a{color:var(--accent);font-weight:500;text-decoration:underline;text-underline-offset:3px}
@media (max-width:960px){
  .spot-in{grid-template-columns:1fr;grid-template-areas:"head" "video" "body";grid-template-rows:auto;row-gap:18px}
  .spot-head{align-self:auto}
}
@media (max-width:640px){
  .spot{padding-top:calc(72px + 18px)}
  .spot .eyebrow{font-size:12px;margin-bottom:10px}
  .spot h1{font-size:28px}
  .spot .level-line{margin-top:10px;border-radius:14px}
  .spot .level-line span{display:block}
  .spot .level-line .lv-sep{display:none}
  .spot-video{margin:0 -8px}
  .spot .cta-row{flex-direction:column;align-items:stretch;margin-top:20px}
  .spot .btn{max-width:none}
}
"""

DEEP_JS = """<script>
/* персональная страница: открыли другой ролик в лайтбоксе — ролик наверху останавливаем (перезагрузкой iframe) */
(function(){
  var f = document.getElementById('spot-frame');
  if (!f) return;
  document.addEventListener('click', function(e){
    if (e.target.closest && e.target.closest('[data-video]')) f.src = f.src;
  }, true);
})();
</script>
"""


def sub_once(pattern, repl, src, what):
    """Замена ровно одного вхождения; 0 или 2+ — стоп: шаблон index.html поменялся, страницу молча не портим."""
    out, n = re.subn(pattern, lambda m: repl, src, flags=re.S)
    if n != 1:
        raise SystemExit(f"deep_page: «{what}» — ожидал 1 вхождение, нашёл {n}")
    return out


def og_image(key):
    """Персональная карточка превью 1200×630 (assets/og/<ключ>.jpg, build_og.py) или None, если её нет."""
    p = HERE / "assets" / "og" / f"{key}.jpg"
    if not p.exists():
        return None
    return f"{BASE_URL}/assets/og/{key}.jpg?v={int(p.stat().st_mtime)}"


def deep_page(main_src, cohort, item, kmap, total):
    key = key_of(cohort, item)
    name = html.escape(item["name"])
    quote = html.escape(item["quote"])
    grad = cohort["graduation"]
    embed = html.escape(kmap[key])
    url = f"{BASE_URL}/{key}/"
    title = f"Отзыв: {name} о программе «{PROGRAM}» | Iakuban Coaching Academy"
    og_title = f"{name}: видеоотзыв о программе «{PROGRAM}»"
    desc = (f"«{quote}» Видеоотзыв записан на выпускном {date_ru(grad)} года. "
            f"На странице ещё {total - 1} {plural(total - 1, 'видеоотзыв', 'видеоотзыва', 'видеоотзывов')} выпускников.")
    og_desc = f"«{quote}»"
    img = og_image(key)

    s = main_src
    # canonical остаётся на главную; сама страница в индекс не идёт
    s = sub_once(r'(<link rel="canonical" href="[^"]*">)',
                 f'<link rel="canonical" href="{PAGE_URL}">\n<meta name="robots" content="noindex,follow">', s, "canonical")
    s = sub_once(r"<title>[^<]*</title>", f"<title>{title}</title>", s, "title")
    s = sub_once(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{desc}">', s, "description")
    s = sub_once(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{og_title}">', s, "og:title")
    s = sub_once(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{og_desc}">', s, "og:description")
    s = sub_once(r'<meta property="og:type" content="[^"]*">', '<meta property="og:type" content="video.other">', s, "og:type")
    s = sub_once(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">', s, "og:url")
    s = sub_once(r'<meta name="twitter:title" content="[^"]*">', f'<meta name="twitter:title" content="{og_title}">', s, "twitter:title")
    if img:
        s = sub_once(r'<meta property="og:image" content="[^"]*">', f'<meta property="og:image" content="{img}">', s, "og:image")
        s = sub_once(r'<meta name="twitter:image" content="[^"]*">', f'<meta name="twitter:image" content="{img}">', s, "twitter:image")
    # JSON-LD главной (CollectionPage на 72 ролика) на noindex-копиях не нужен
    s = sub_once(r"<!-- JSONLD:START -->.*?<!-- JSONLD:END -->", "<!-- JSONLD:START -->\n    <!-- JSONLD:END -->", s, "JSON-LD")
    s = s.replace("</style>", DEEP_CSS + "</style>", 1)

    m = re.search(r'<section class="hero">.*?</section>', s, re.S)
    if not m:
        raise SystemExit("deep_page: не нашёл <section class=\"hero\">")
    consult = re.search(r'<a class="btn btn-primary" href="([^"]+)"', m.group(0))
    if not consult:
        raise SystemExit("deep_page: в hero нет кнопки «Получить консультацию»")
    spot = (
        f'<section class="spot" aria-labelledby="spot-title">\n'
        f'  <div class="wrap-wide spot-in">\n'
        f'    <div class="spot-head">\n'
        f'      <p class="eyebrow">Видеоотзыв выпускника</p>\n'
        f'      <h1 id="spot-title">{name}</h1>\n'
        f'      <p class="level-line">{LEVEL_LINE}</p>\n'
        f'    </div>\n'
        f'    <div class="spot-video">\n'
        f'      <iframe id="spot-frame" src="{embed}" title="Видеоотзыв: {name}" '
        f'allow="autoplay; fullscreen; picture-in-picture; encrypted-media" allowfullscreen></iframe>\n'
        f'    </div>\n'
        f'    <div class="spot-body">\n'
        f'      <blockquote class="spot-quote">«{quote}»</blockquote>\n'
        f'      <div class="cta-row">\n'
        f'        <a class="btn btn-primary" href="{LANDING_URL}">О программе обучения →</a>\n'
        f'        <a class="btn btn-ghost-dark" href="{consult.group(1)}" target="_blank" rel="noopener">Получить консультацию</a>\n'
        f'      </div>\n'
        f'      <p class="spot-more"><a href="{key}/#people-title">Все {total} '
        f'{plural(total, "видеоотзыв", "видеоотзыва", "видеоотзывов")} выпускников ↓</a></p>\n'
        f'    </div>\n'
        f'  </div>\n'
        f'</section>'
    )
    s = s[:m.start()] + spot + s[m.end():]
    s = sub_once(r"</body>", DEEP_JS + "</body>", s, "</body>")
    return s


def build_deep_pages(main_src, ordered, kmap, total):
    """Пишет <ключ>/index.html для каждой публичной карточки и сносит папки тех, кого на стене больше нет."""
    keys = set()
    no_og = []
    for c, it in ordered:
        key = key_of(c, it)
        keys.add(key)
        d = HERE / key
        d.mkdir(exist_ok=True)
        page = deep_page(main_src, c, it, kmap, total)
        f = d / "index.html"
        if not f.exists() or f.read_text(encoding="utf-8") != page:
            f.write_text(page, encoding="utf-8")
        if not og_image(key):
            no_og.append(key)
    removed = []
    for d in HERE.iterdir():
        if d.is_dir() and DEEP_DIR_RE.match(d.name) and d.name not in keys:
            for x in d.iterdir():
                x.unlink()
            d.rmdir()
            removed.append(d.name)
    return len(keys), no_og, removed


def main():
    global COACH_BY_KEY, COACH_BY_NAME
    COACH_BY_KEY, COACH_BY_NAME = load_coaches()
    cohorts = load_cohorts()
    kmap = kinescope_map()
    faq = load_faq()

    SKIP = {"p2_02_ekaterina_baltabaeva"}  # дубль: она есть в потоке 3, двойную карточку Алексей счёл ошибкой
    index = {}
    ordered = []
    for c in cohorts:
        for it in c["items"]:
            k = key_of(c, it)
            index[k] = (c, it)
            if k not in SKIP:
                ordered.append((c, it))

    mosaic_html = []
    for k in MOSAIC:
        c, it = index[k]
        name = html.escape(it["name"])
        src = html.escape(video_src(c, it, kmap))
        quote = html.escape(it["quote"])
        mosaic_html.append(
            f'<button class="mtile" data-video="{src}" data-name="{name}" data-quote="«{quote}»" '
            f'aria-label="Видеоотзыв: {name}">'
            f'<img src="{face_src(k)}" alt="{name}" width="560" height="560" '
            f'{"" if MOSAIC.index(k) < 8 else chr(108)+"oading=lazy "}>'
            f'<span class="mname" aria-hidden="true">{name}</span>'
            f'<span class="mplay" aria-hidden="true"></span>'
            f'</button>'
        )

    grid_html = "\n".join(pcard(c, it, kmap) for c, it in ordered)

    cases_file = DATA / "cases.json"
    cases = json.loads(cases_file.read_text(encoding="utf-8")) if cases_file.exists() else []
    cases_html = "\n".join(ccard(cs, index, kmap) for cs in cases)
    avatars_html = "\n".join(
        f'<img src="{face_src(k)}" alt="" width="52" height="52" loading="lazy">' for k in AVATARS
    )

    total = len(ordered)
    ctx = {
        "total": str(total),
        "total_word": plural(total, "видеоотзыв", "видеоотзыва", "видеоотзывов"),
        "updated_time": (f'<time datetime="{faq["updated"]}">{date_ru(faq["updated"])} года</time>' if faq else ""),
    }
    src = INDEX.read_text(encoding="utf-8")
    src = replace_block(src, "<!-- MOSAIC:START -->", "<!-- MOSAIC:END -->", "\n".join(mosaic_html))
    src = replace_block(src, "<!-- GRID:START -->", "<!-- GRID:END -->", grid_html)
    src = replace_block(src, "<!-- CASES:START -->", "<!-- CASES:END -->", cases_html)
    src = replace_block(src, "<!-- AVATARS:START -->", "<!-- AVATARS:END -->", avatars_html)
    if faq:
        src = replace_block(src, "<!-- VERIFY:START -->", "<!-- VERIFY:END -->", verify_html(faq, ctx))
        src = replace_block(src, "<!-- FAQ:START -->", "<!-- FAQ:END -->", faq_html(faq, ctx))
        src = re.sub(r'(id="verify-title"[^>]*>)[^<]*', lambda m: m.group(1) + html.escape(faq["verify_title"]), src)
        src = re.sub(r'(id="verify-intro"[^>]*>)[^<]*', lambda m: m.group(1) + html.escape(faq["verify_intro"]), src)
        src = re.sub(r'(id="faq-title"[^>]*>)[^<]*', lambda m: m.group(1) + html.escape(faq["faq_title"]), src)
        src = re.sub(r'(id="faq-intro"[^>]*>)[^<]*', lambda m: m.group(1) + html.escape(faq["faq_intro"]), src)
    src = replace_block(src, "<!-- JSONLD:START -->", "<!-- JSONLD:END -->", jsonld(ordered, kmap, faq, ctx))
    src = re.sub(r'(data-stat="total"[^>]*>)[^<]*', rf'\g<1>{total}', src)
    src = re.sub(r'(data-stat="cohorts"[^>]*>)[^<]*', rf'\g<1>{len(cohorts)}', src)
    src = re.sub(r"\d+ видеоистори", f"{total} видеоистори", src)  # meta/og description — живое число
    src = re.sub(r"\d+ видео выпускников", f"{total} видео выпускников", src)  # <title>
    INDEX.write_text(src, encoding="utf-8")

    if MEDIA_MODE == "kinescope":
        n_deep, no_og, removed = build_deep_pages(src, ordered, kmap, total)
        print(f"персональные страницы: {n_deep}" + (f", удалено папок: {removed}" if removed else "")
              + (f"; ⚠️ нет assets/og/ для {len(no_og)} (превью будет общее) — python3 build_og.py" if no_og else ""))

    n_coach_wall = sum(1 for c, it in ordered if coach_slug(key_of(c, it), it["name"]))
    n_coach_cases = sum(1 for cs in cases if coach_slug(cs.get("key") or "", cs["name"]))
    n_photo = sum(1 for k in index if (PEOPLE / f"{k}.jpg").exists())
    print(f"ok: total={total}, mosaic={len(MOSAIC)}, фото={n_photo}, фолбэк-постер={total - n_photo}, "
          f"media={MEDIA_MODE}, коучи: стена={n_coach_wall} кейсы={n_coach_cases}, faq={len(faq['items']) if faq else 0}, updated={faq['updated'] if faq else '-'}")


if __name__ == "__main__":
    main()
