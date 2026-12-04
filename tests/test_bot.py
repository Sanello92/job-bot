"""Тести без мережі: парсери на зразках відповідей сайтів, фільтри, дедуплікація, головний цикл."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bot  # noqa: E402

DOU_RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>DOU</title><link>https://jobs.dou.ua/</link><description/>
<item>
  <title>Junior Frontend Developer в Halyard &amp;amp; Keel, $400–800, віддалено</title>
  <link>https://jobs.dou.ua/companies/halyard-and-keel/vacancies/380563/?utm_source=jobsrss</link>
  <description>&lt;p&gt;React&lt;/p&gt;</description>
  <pubDate>Tue, 01 Dec 2026 14:32:58 +0200</pubDate>
  <guid>https://jobs.dou.ua/companies/halyard-and-keel/vacancies/380563/?1796128378</guid>
</item>
<item>
  <title>Junior Frontend Developer в TenThousand, Київ</title>
  <link>https://jobs.dou.ua/companies/tenthousand/vacancies/379824/?utm_source=jobsrss</link>
</item>
<item>
  <title>Frontend Developer в SomeCo, Львів</title>
  <link>https://jobs.dou.ua/companies/someco/vacancies/111111/?utm_source=jobsrss</link>
</item>
<item>
  <title>Senior Frontend Engineer в BigCo, $5000, віддалено</title>
  <link>https://jobs.dou.ua/companies/bigco/vacancies/222222/?utm_source=jobsrss</link>
</item>
</channel></rss>"""

DJINNI_RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>Djinni</title><link>https://djinni.co</link><description>x</description>
<item>
  <title>Junior Frontend Developer</title>
  <link>https://djinni.co/jobs/848367-junior-frontend-developer/</link>
  <description>&lt;p&gt;JavaScript, TypeScript, React&lt;/p&gt;</description>
  <pubDate>Fri, 16 Oct 2026 08:56:48 +0300</pubDate>
  <guid>https://djinni.co/jobs/848367-junior-frontend-developer/</guid>
  <category>JavaScript</category><category></category>
</item>
<item>
  <title>Junior Frontend Developer</title>
  <link>https://djinni.co/jobs/848999-junior-frontend-developer/</link>
</item>
</channel></rss>"""

WORKUA_HTML = """<html><body>
<div class="card card-hover card-visited wordwrap job-link">
  <h2 class="my-0"><a href="/jobs/7001234/" title="HTML-верстальник">HTML-верстальник</a></h2>
  <div class="mt-xs"><span class="strong-600">Esfirum</span></div>
  <div><span>17 500 – 21 000 грн</span></div>
</div>
<div class="card card-hover job-link">
  <h2><a href="/jobs/7005678/">Бухгалтер</a></h2>
</div>
<div class="card"><h2><a href="/jobs/7001234/">HTML-верстальник</a></h2></div>
<h2><a href="/articles/123/">Стаття</a></h2>
</body></html>"""

ROBOTA_JSON = {
    "took": 5, "start": 0, "count": 3, "total": 3, "errorMessage": "",
    "documents": [
        {"id": 11096413, "name": "Intern front-end developer", "salary": 22000, "salaryFrom": 0,
         "salaryTo": 0, "cityName": "Киев", "notebookId": 15216249, "companyName": "King Group"},
        {"id": 11000001, "name": "Junior Frontend Developer", "salary": 0, "salaryFrom": 30000,
         "salaryTo": 40000, "cityName": "Київ", "notebookId": 1, "companyName": "TenThousand"},
        {"id": 11000002, "name": "Менеджер з продажу", "salary": 0, "cityName": "Київ",
         "notebookId": 2, "companyName": "X"},
    ],
}


def test_dou_parse():
    jobs = bot.parse_dou_rss(DOU_RSS)
    assert len(jobs) == 4
    j = jobs[0]
    assert j.id == "380563"
    assert j.title == "Junior Frontend Developer"
    assert j.company == "Halyard & Keel"          # подвійне екранування прибрано
    assert j.salary == "$400–800"
    assert j.location == "віддалено"
    assert j.url == "https://jobs.dou.ua/companies/halyard-and-keel/vacancies/380563/"
    assert jobs[1].location == "Київ" and jobs[1].salary == ""


def test_djinni_parse():
    jobs = bot.parse_djinni_rss(DJINNI_RSS)
    assert [j.id for j in jobs] == ["848367", "848999"]
    assert jobs[0].url == "https://djinni.co/jobs/848367-junior-frontend-developer/"


def test_workua_parse():
    jobs = bot.parse_workua_html(WORKUA_HTML, "https://www.work.ua/jobs-kyiv-html+css/")
    assert [j.id for j in jobs] == ["7001234", "7005678"]   # дублікат і стаття відкинуті
    j = jobs[0]
    assert j.url == "https://www.work.ua/jobs/7001234/"
    assert j.company == "Esfirum"
    assert "грн" in j.salary
    assert j.location == "Київ"


def test_robota_parse():
    jobs = bot.parse_robota_json(ROBOTA_JSON)
    assert jobs[0].url == "https://robota.ua/company15216249/vacancy11096413"
    assert jobs[0].salary == "22000 грн"
    assert jobs[1].salary == "30000–40000 грн"


def test_filters():
    dou = bot.parse_dou_rss(DOU_RSS)
    passed = [j.id for j in dou if bot.passes_filters(j)]
    assert passed == ["380563", "379824"]   # Львів і Senior відсіяні
    robota = bot.parse_robota_json(ROBOTA_JSON)
    assert [bot.passes_filters(j) for j in robota] == [True, True, False]


def test_cross_site_dedup_and_djinni_not_merged():
    jobs = bot.parse_dou_rss(DOU_RSS) + bot.parse_robota_json(ROBOTA_JSON) + bot.parse_djinni_rss(DJINNI_RSS)
    new = bot.select_new(jobs, set())
    keys = [j.key for j in new]
    # TenThousand є і на DOU, і на robota.ua — надсилаємо один раз
    assert "dou:379824" in keys and "robota:11000001" not in keys
    # дві різні вакансії Djinni з однаковою назвою НЕ склеюються
    assert "djinni:848367" in keys and "djinni:848999" in keys


def test_main_flow(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(bot, "STATE_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(bot, "send_telegram", lambda t: sent.append(t))
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise RuntimeError("boom")

    monkeypatch.setattr(bot, "SOURCES", {
        "dou": lambda: bot.parse_dou_rss(DOU_RSS),
        "djinni": lambda: bot.parse_djinni_rss(DJINNI_RSS),
        "workua": flaky,
        "robota": lambda: bot.parse_robota_json(ROBOTA_JSON),
    })

    bot.main()
    assert "запущено" in sent[0]
    first_batch = len(sent)
    assert first_batch == 1 + 5   # привітання + 5 вакансій

    # Другий запуск: нічого нового — нічого не надсилається
    sent.clear()
    bot.main()
    assert sent == []

    # Після N невдач поспіль — одне попередження
    for _ in range(bot.config.FAIL_ALERT_AFTER):
        bot.main()
    assert sum("не відповідає" in s for s in sent) == 1
    state = json.loads((tmp_path / "seen.json").read_text(encoding="utf-8"))
    assert state["fails"]["workua"] == bot.config.FAIL_ALERT_AFTER + 2


def test_failed_send_is_retried_next_run(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "STATE_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    monkeypatch.setattr(bot, "SOURCES", {"dou": lambda: bot.parse_dou_rss(DOU_RSS)})
    (tmp_path / "seen.json").write_text(json.dumps({"seen": ["x"], "fails": {}}))

    def broken(_):
        raise RuntimeError("telegram down")

    monkeypatch.setattr(bot, "send_telegram", broken)
    try:
        bot.main()
    except RuntimeError:
        pass
    sent = []
    monkeypatch.setattr(bot, "send_telegram", lambda t: sent.append(t))
    bot.main()
    assert len(sent) == 2   # обидві вакансії дійшли з другої спроби


def test_format_escapes_html():
    j = bot.Job("dou", "1", "Frontend <React>", "https://x.y/?a=1&b=2", "A & B", "Київ", "$500")
    text = bot.format_job(j)
    assert "&lt;React&gt;" in text and "A &amp; B" in text and "a=1&amp;b=2" in text


def test_one_bad_page_does_not_break_source(monkeypatch):
    def fake_get(url, **kw):
        if "bad" in url:
            raise RuntimeError("404")
        class R: text = WORKUA_HTML
        return R()
    monkeypatch.setattr(bot, "_get", fake_get)
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    monkeypatch.setattr(bot.config, "WORKUA_PAGES",
                        ["https://www.work.ua/jobs-kyiv-bad/", "https://www.work.ua/jobs-kyiv-html+css/"])
    assert len(bot.fetch_workua()) == 2
    monkeypatch.setattr(bot.config, "WORKUA_PAGES", ["https://www.work.ua/jobs-kyiv-bad/"])
    try:
        bot.fetch_workua()
        assert False, "має впасти, коли не вдалося жодної сторінки"
    except RuntimeError:
        pass
