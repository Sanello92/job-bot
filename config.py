# ============================================================
#  Налаштування бота. Міняйте тут — код чіпати не треба.
# ============================================================

# --- Які вакансії шукаємо -------------------------------------------------
# Вакансія проходить, якщо в НАЗВІ є хоча б одне з цих слів (регістр не важливий).
INCLUDE_KEYWORDS = [
    "front", "фронт",                     # frontend, front-end, фронтенд
    "react", "vue", "angular", "next.js", "javascript", "typescript",
    "html", "css", "верстальн", "верстальщ", "markup", "layout",
    "full stack", "full-stack", "fullstack", "фулстек", "фуллстек",
    "web developer", "web-developer", "веб-розробн", "веб-разработ",
]

# Вакансія відкидається, якщо в назві є хоча б одне з цих слів.
# (Тут відсікаємо рівні вище middle і нерелевантне.)
EXCLUDE_KEYWORDS = [
    "senior", "sr.", "sr ", "lead", "head of", "architect", "principal",
    "staff ", "тімлід", "тимлид", "сеньйор", "сеньор", "керівник",
    "react native", "1c", "1с",
]

# --- Де шукаємо --------------------------------------------------------------
# Міста, які підходять. Вакансії з інших міст відкидаються
# (там, де сайт чітко вказує місто: DOU, robota.ua).
CITIES = ["київ", "киев", "kyiv", "kiev"]

# Слова, за якими вакансія вважається віддаленою — вона проходить завжди.
REMOTE_WORDS = ["віддалено", "удаленно", "удалённо", "remote", "дистанційн", "дистанц"]

# --- Джерела -----------------------------------------------------------------
# DOU: RSS-стрічки. Параметри ті самі, що у фільтрах на jobs.dou.ua.
# exp: 0-1 = до року, 1-3 = 1–3 роки.
DOU_FEEDS = [
    "https://jobs.dou.ua/vacancies/feeds/?category=Front%20End&exp=0-1",
    "https://jobs.dou.ua/vacancies/feeds/?category=Front%20End&exp=1-3",
    "https://jobs.dou.ua/vacancies/feeds/?search=fullstack",
    "https://jobs.dou.ua/vacancies/feeds/?search=full%20stack",
    "https://jobs.dou.ua/vacancies/feeds/?search=верстальник",
]

# Djinni: RSS-стрічки. exp_level: no_exp, 1y, 2y, 3y.
DJINNI_FEEDS = [
    "https://djinni.co/jobs/rss/?primary_keyword=JavaScript&exp_level=no_exp&exp_level=1y&exp_level=2y&exp_level=3y",
    "https://djinni.co/jobs/rss/?primary_keyword=Fullstack&exp_level=no_exp&exp_level=1y&exp_level=2y&exp_level=3y",
    "https://djinni.co/jobs/rss/?primary_keyword=Markup&exp_level=no_exp&exp_level=1y&exp_level=2y&exp_level=3y",
]

# work.ua: сторінки пошуку. Формат: https://www.work.ua/jobs-<місто>-<запит>/
# Місто: kyiv, remote (віддалено). Пробіл у запиті — це "+".
WORKUA_PAGES = [
    "https://www.work.ua/jobs-kyiv-frontend/",
    "https://www.work.ua/jobs-remote-frontend/",
    "https://www.work.ua/jobs-kyiv-html+css/",
    "https://www.work.ua/jobs-remote-html+css/",
    "https://www.work.ua/jobs-kyiv-full+stack/",
    "https://www.work.ua/jobs-remote-full+stack/",
    "https://www.work.ua/jobs-kyiv-верстальник/",
]

# robota.ua: пошукові запити до їхнього API. cityId: 1 = Київ, 0 = вся Україна.
ROBOTA_QUERIES = ["frontend", "front-end", "верстальник", "fullstack", "full stack", "html"]
ROBOTA_CITY_ID = 1

# --- Поведінка -----------------------------------------------------------
# Скільки максимум повідомлень надсилати за один запуск (захист від спаму).
MAX_MESSAGES_PER_RUN = 25

# Скільки останніх вакансій пам'ятати, щоб не надсилати повторно.
SEEN_LIMIT = 5000

# Після скількох невдалих запусків підряд повідомити, що сайт не відповідає.
# Бот запускається кожні 30 хв, тож 6 = приблизно 3 години.
FAIL_ALERT_AFTER = 6
