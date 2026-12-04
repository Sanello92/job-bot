"""
Бот вакансій: збирає нові вакансії з DOU, Djinni, work.ua і robota.ua
та надсилає їх у Telegram.

Запуск:  python bot.py
Потрібні змінні оточення: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

import config

STATE_FILE = Path(__file__).with_name("seen.json")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.8",
}
TIMEOUT = 20


@dataclass
class Job:
    source: str          # dou / djinni / workua / robota
    id: str              # унікальний id у межах джерела
    title: str
    url: str
    company: str = ""
    location: str = ""
    salary: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"

    @property
    def dup_key(self) -> str:
        """Ключ для склеювання однієї вакансії з різних сайтів."""
        norm = lambda s: re.sub(r"[^a-zа-яіїєґ0-9]+", "", s.lower())
        if not norm(self.company):
            # без назви компанії склеювати небезпечно: різні компанії
            # часто мають однакові назви вакансій
            return f"dup:{self.key}"
        return f"dup:{norm(self.title)}|{norm(self.company)}"


# --------------------------------------------------------------------------
# Парсери
# --------------------------------------------------------------------------

def _clean(text: str | None) -> str:
    if not text:
        return ""
    # DOU інколи подвійно екранує (&amp;amp;) — розекрануємо двічі.
    return html.unescape(html.unescape(text)).strip()


def parse_dou_rss(xml_text: str) -> list[Job]:
    """Заголовок DOU: '<Посада> в <Компанія>, <зарплата>, <місто>'."""
    jobs = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        raw_title = _clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        m = re.search(r"/vacancies/(\d+)/", link)
        if not m:
            continue
        link = link.split("?")[0]

        title, company, salary, location = raw_title, "", "", ""
        if " в " in raw_title:
            title, rest = raw_title.rsplit(" в ", 1)
            parts = [p.strip() for p in rest.split(",")]
            company = parts[0]
            tail = parts[1:]
            # зарплата — частина з $, ₴, грн або цифрами
            sal = [p for p in tail if re.search(r"[\$₴€]|грн|\d", p)]
            loc = [p for p in tail if p not in sal]
            salary = ", ".join(sal)
            location = ", ".join(loc)
        jobs.append(Job("dou", m.group(1), title.strip(), link, company, location, salary))
    return jobs


def parse_djinni_rss(xml_text: str) -> list[Job]:
    jobs = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        m = re.search(r"/jobs/(\d+)", link)
        if not m:
            continue
        desc = _clean(item.findtext("description"))
        jobs.append(Job("djinni", m.group(1), title, link.split("?")[0],
                        location="", extra={"description": desc[:500]}))
    return jobs


def parse_workua_html(page_html: str, page_url: str) -> list[Job]:
    """
    Шукаємо заголовки вакансій: <h2><a href="/jobs/1234567/">Назва</a></h2>.
    Не залежимо від CSS-класів, бо вони часто змінюються.
    """
    soup = BeautifulSoup(page_html, "html.parser")
    jobs, seen_ids = [], set()
    location = "віддалено" if "/jobs-remote-" in page_url else ("Київ" if "-kyiv-" in page_url else "")
    for a in soup.select("h2 a[href]"):
        m = re.fullmatch(r"/jobs/(\d+)/?", a["href"].split("?")[0])
        if not m or m.group(1) in seen_ids:
            continue
        seen_ids.add(m.group(1))
        title = a.get_text(" ", strip=True)
        card = a.find_parent(lambda t: t.name == "div" and "card" in (t.get("class") or []))
        company, salary = "", ""
        if card:
            # компанія зазвичай перша жирна позначка після заголовка
            strong = card.select_one("span.strong-600, span.mr-xs b, b")
            if strong:
                company = strong.get_text(" ", strip=True)
            sal = card.find(string=re.compile(r"грн|₴|\$"))
            if sal:
                salary = re.sub(r"\s+", " ", sal).strip()
        jobs.append(Job("workua", m.group(1), title, urljoin("https://www.work.ua", a["href"]),
                        company, location, salary))
    return jobs


def parse_robota_json(data: dict) -> list[Job]:
    jobs = []
    for d in data.get("documents") or []:
        vid, cid = d.get("id"), d.get("notebookId")
        if not vid:
            continue
        salary = ""
        if d.get("salaryFrom") and d.get("salaryTo"):
            salary = f"{d['salaryFrom']}–{d['salaryTo']} грн"
        elif d.get("salary"):
            salary = f"{d['salary']} грн"
        url = f"https://robota.ua/company{cid}/vacancy{vid}" if cid else f"https://robota.ua/vacancy{vid}"
        jobs.append(Job("robota", str(vid), (d.get("name") or "").strip(), url,
                        (d.get("companyName") or "").strip(),
                        (d.get("cityName") or "").strip(), salary))
    return jobs


# --------------------------------------------------------------------------
# Завантаження
# --------------------------------------------------------------------------

def _get(url: str, **kw) -> requests.Response:
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def _each(items, load, label: str) -> list[Job]:
    """
    Завантажує кожну сторінку окремо: одна невдала сторінка не ламає весь сайт.
    Помилка всього джерела — лише якщо не вдалося жодної сторінки.
    """
    out, errors = [], []
    for item in items:
        try:
            got = load(item)
            print(f"   {label} ✓ {len(got):>3}  {item}")
            out += got
        except Exception as exc:
            print(f"   {label} ✗ {item}: {exc}", file=sys.stderr)
            errors.append(exc)
    if errors and len(errors) == len(items):
        raise errors[0]
    return out


def fetch_dou() -> list[Job]:
    return _each(config.DOU_FEEDS, lambda u: parse_dou_rss(_get(u).text), "DOU")


def fetch_djinni() -> list[Job]:
    return _each(config.DJINNI_FEEDS, lambda u: parse_djinni_rss(_get(u).text), "Djinni")


def fetch_workua() -> list[Job]:
    def load(url):
        time.sleep(1)  # не навантажуємо сайт
        return parse_workua_html(_get(url).text, url)
    return _each(config.WORKUA_PAGES, load, "Work.ua")


def fetch_robota() -> list[Job]:
    def load(q):
        r = _get("https://api.robota.ua/vacancy/search",
                 params={"keyWords": q, "cityId": config.ROBOTA_CITY_ID, "count": 40})
        return parse_robota_json(r.json())
    return _each(config.ROBOTA_QUERIES, load, "robota.ua")


SOURCES = {
    "dou": fetch_dou,
    "djinni": fetch_djinni,
    "workua": fetch_workua,
    "robota": fetch_robota,
}
SOURCE_NAMES = {"dou": "DOU", "djinni": "Djinni", "workua": "Work.ua", "robota": "robota.ua"}


# --------------------------------------------------------------------------
# Фільтри
# --------------------------------------------------------------------------

def _has_any(text: str, words: list[str]) -> bool:
    t = f" {text.lower()} "
    return any(w.lower() in t for w in words)


def passes_filters(job: Job) -> bool:
    if not _has_any(job.title, config.INCLUDE_KEYWORDS):
        return False
    if _has_any(job.title, config.EXCLUDE_KEYWORDS):
        return False
    # Місто перевіряємо лише якщо сайт його вказав.
    loc = job.location.lower()
    if loc and not _has_any(loc, config.CITIES) and not _has_any(loc, config.REMOTE_WORDS):
        return False
    return True


# --------------------------------------------------------------------------
# Стан (що вже надіслано)
# --------------------------------------------------------------------------

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen": [], "fails": {}}


def save_state(state: dict) -> None:
    state["seen"] = state["seen"][-config.SEEN_LIMIT:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=0), encoding="utf-8")


# --------------------------------------------------------------------------
# Telegram
# --------------------------------------------------------------------------

def format_job(job: Job) -> str:
    e = html.escape
    lines = [f"💼 <b>{e(job.title)}</b>"]
    meta = []
    if job.company:
        meta.append(f"🏢 {e(job.company)}")
    if job.location:
        meta.append(f"📍 {e(job.location)}")
    if job.salary:
        meta.append(f"💰 {e(job.salary)}")
    if meta:
        lines.append("  ·  ".join(meta))
    lines.append(f'🔗 <a href="{e(job.url)}">Відкрити на {SOURCE_NAMES[job.source]}</a>')
    return "\n".join(lines)


def send_telegram(text: str) -> None:
    token, chat_id = os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    for attempt in range(3):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
            timeout=TIMEOUT,
        )
        if r.status_code == 429:  # забагато повідомлень — чекаємо, скільки просить Telegram
            time.sleep(r.json().get("parameters", {}).get("retry_after", 5) + 1)
            continue
        r.raise_for_status()
        return
    raise RuntimeError("Telegram не прийняв повідомлення після 3 спроб")


# --------------------------------------------------------------------------
# Головний цикл
# --------------------------------------------------------------------------

def collect(state: dict) -> tuple[list[Job], list[str]]:
    jobs, alerts = [], []
    for name, fetch in SOURCES.items():
        try:
            found = fetch()
            print(f"{SOURCE_NAMES[name]}: отримано {len(found)}")
            if state["fails"].get(name, 0) >= config.FAIL_ALERT_AFTER:
                alerts.append(f"✅ {SOURCE_NAMES[name]} знову працює.")
            state["fails"][name] = 0
            jobs += found
        except Exception as exc:  # одне джерело не повинно ламати решту
            n = state["fails"].get(name, 0) + 1
            state["fails"][name] = n
            print(f"{SOURCE_NAMES[name]}: помилка ({n} підряд): {exc}", file=sys.stderr)
            if n == config.FAIL_ALERT_AFTER:
                alerts.append(f"⚠️ {SOURCE_NAMES[name]} не відповідає вже {n} запусків підряд. "
                              f"Можливо, сайт змінився. Помилка: {html.escape(str(exc))[:200]}")
    return jobs, alerts


def select_new(jobs: list[Job], seen: set[str]) -> list[Job]:
    new, batch_keys = [], set()
    for job in jobs:
        if not job.title or job.key in seen or job.key in batch_keys:
            continue
        batch_keys.add(job.key)
        if not passes_filters(job):
            continue
        if job.dup_key in seen or job.dup_key in batch_keys:
            continue  # ця ж вакансія вже прийшла з іншого сайту
        batch_keys.add(job.dup_key)
        new.append(job)
    return new


def main() -> int:
    state = load_state()
    first_run = not state["seen"]
    seen = set(state["seen"])

    jobs, alerts = collect(state)
    new = select_new(jobs, seen)
    print(f"Нових, що пройшли фільтри: {len(new)}")

    def remember(job: Job) -> None:
        for k in (job.key, job.dup_key):
            if k not in seen:
                seen.add(k)
                state["seen"].append(k)

    to_send = new[: config.MAX_MESSAGES_PER_RUN]
    to_send_keys = {j.key for j in to_send}
    # Усе, що не надсилаємо зараз (не пройшло фільтр або понад ліміт), запам'ятовуємо одразу.
    for job in jobs:
        if job.key not in to_send_keys:
            remember(job)

    try:
        if first_run and jobs:
            send_telegram(
                "🤖 <b>Бот вакансій запущено!</b>\n"
                f"Зараз за вашими фільтрами є {len(new)} вакансій — ось найсвіжіші. "
                "Далі надсилатиму тільки нові."
            )
        for text in alerts:
            send_telegram(text)
        for job in to_send:
            send_telegram(format_job(job))
            remember(job)  # запам'ятовуємо лише після успішної відправки
            time.sleep(1)
        if len(new) > len(to_send):
            send_telegram(f"…і ще {len(new) - len(to_send)} вакансій. "
                          "Звузьте фільтри в config.py, якщо їх забагато.")
    finally:
        save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
