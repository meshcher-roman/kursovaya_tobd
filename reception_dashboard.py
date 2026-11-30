r"""Офлайн-дашборд рецепции. Вход — подготовленные DataFrame, одна строка pairs на tmdb_id.

    charts = build_dashboard(pairs, markets, output_dir=".")
    # В ноутбуке с %matplotlib inline: выводится только фигура.
    display(charts[0][2])

output_dir=None строит только фигуры. market_ranking(pairs, markets) — полная таблица
рынков для ноутбука. При чтении CSV рынков сохраняйте код Намибии (keep_default_na=False).
Неизвестные измерения передавайте как NaN, в частности не заменяйте сбой Wikidata нулём.
"""

import json
from dataclasses import dataclass
from html import escape
from pathlib import Path

import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

_WORLD = Path(__file__).parent / "dashboard_assets" / "release_world.json"
_CREDIT = ("Контуры Natural Earth, Admin 0 – Map Units, 1:10 млн, v5.1.2. "
           "Коды IANA tzdata 2026b. Границы показаны по состоянию картографического источника.")

_GENRES = {
    "Action": "Боевик", "Adventure": "Приключения", "Animation": "Анимация", "Comedy": "Комедия",
    "Crime": "Криминал", "Documentary": "Документальный", "Drama": "Драма", "Family": "Семейный",
    "Fantasy": "Фэнтези", "History": "Исторический", "Horror": "Ужасы", "Music": "Музыкальный",
    "Mystery": "Детектив", "Romance": "Мелодрама", "Science Fiction": "Фантастика",
    "Thriller": "Триллер", "TV Movie": "Телефильм", "War": "Военный", "Western": "Вестерн",
}
_TEAL, _GRAY = "#176b73", "#d4d6d7"
_SCALE = LinearSegmentedColormap.from_list("release_share", ["#b7ddf1", "#448abd", "#103961"])
_NUM = ("release_year", "movie_rating", "roi_multiplier", "reviews_count", "book_polarity", "lore_links")


def _genres(value):
    if isinstance(value, str):
        value = value.split(",")
    elif not isinstance(value, (tuple, list, set)):
        return ()
    return tuple(dict.fromkeys(_GENRES.get(s, s) for x in value if isinstance(x, str) and (s := x.strip())))


def _prepare(pairs: pd.DataFrame):
    p = pairs[["tmdb_id", "title", "matched_book_title", "genres", *_NUM]].copy()
    p["book_rating"] = pd.to_numeric(pairs.get("book_rating", np.nan), errors="coerce")
    p["tmdb_id"] = pd.Series(pd.to_numeric(p["tmdb_id"], errors="raise"), index=p.index, dtype="Int64")
    if p.tmdb_id.isna().any() or not p.tmdb_id.is_unique:
        raise ValueError("В pairs нужен непустой уникальный tmdb_id для каждой пары.")
    for k in _NUM:
        values = pd.Series(pd.to_numeric(p[k], errors="coerce"), index=p.index, dtype=float)
        p[k] = values.replace([np.inf, -np.inf], np.nan)
    year = p.release_year
    p["release_year"] = year.where(year.between(1, 9999) & year.mod(1).eq(0)).astype("Int64")
    p["movie_rating"] = p.movie_rating.where(p.movie_rating.between(0, 10))
    p["roi_multiplier"] = p.roi_multiplier.where(p.roi_multiplier.ge(0))
    p["book_rating"] = p.book_rating.where(p.reviews_count.ge(1) & p.book_rating.between(1, 5))
    p["book_polarity"] = p.book_polarity.where(p.reviews_count.ge(1) & p.book_polarity.between(-1, 1))
    p["lore_links"] = p.lore_links.where(p.lore_links.ge(0))  # известный ноль — наблюдение
    p["genres"] = p.genres.map(_genres)
    return p


def _linked(markets, ids):
    m = markets.loc[:, ["tmdb_id", "country_code"]].copy()
    m["tmdb_id"] = pd.to_numeric(m.tmdb_id, errors="coerce")
    m["country_code"] = m.country_code.astype("string").str.strip().str.upper()
    return m.loc[m.tmdb_id.isin(ids) & m.country_code.notna() & m.country_code.ne("")].drop_duplicates()


def _pct(k, n):
    return f"{100*k/n:.1f}".removesuffix(".0").replace(".", ",") + " %" if n else "—"


def _country(code, names):
    return f"{names[code]} ({code})" if code in names else code


def _markets(m, names):
    covered = m.tmdb_id.nunique()
    counts = m.groupby("country_code").size().sort_values(ascending=False, kind="stable")
    rows = [(i, ", ".join(_country(code, names) for code in group.index), k, _pct(k, covered))
            for i, (k, group) in enumerate(counts.groupby(counts, sort=False), 1)]
    table = pd.DataFrame(rows, columns=["Место", "Рынки с равным охватом", "Пар", f"Доля (n={covered})"])
    return covered, counts, table


def summarize_books(pairs):
    """Свернуть повторные экранизации по принятому в витрине названию книги."""
    return pairs.groupby("matched_book_title", as_index=False).agg(
        book_polarity=("book_polarity", "median"),
        lore_links=("lore_links", "median"),
        reviews_count=("reviews_count", "max"),
    )


def _details(table, title):
    content = (table.to_html(index=False, border=0).replace(' style="text-align: right;"', "")
               .replace("<th>", '<th scope="col">'))
    start = content.index(">") + 1
    content = content[:start] + f"<caption>{escape(title)}</caption>" + content[start:]
    return (f"<details><summary>{escape(title)}</summary>"
            f'<div class="table-scroll" tabindex="0" role="region" aria-label="{escape(title)}">'
            f"{content}</div></details>")


def market_ranking(pairs: pd.DataFrame, markets: pd.DataFrame, *, country_names=None) -> pd.DataFrame:
    """Рейтинг по кодам (или локализованным названиям): одно место на каждое различное число фильмов."""
    return _markets(_linked(markets, pairs["tmdb_id"]), country_names or {})[2]


@dataclass
class _Chart:
    title: str
    note: str
    fig: Figure
    details: str = ""


def _chart(title, note, height=3.1):
    fig = Figure(figsize=(5.4, height), layout="constrained", facecolor="white")
    return _Chart(title, note, fig), fig.subplots()


def _empty(chart, ax, message):
    chart.fig.set_figheight(1.2)
    ax.set_axis_off()
    ax.text(.5, .5, message, ha="center", va="center", transform=ax.transAxes)
    return chart


def _map(total, world, covered, counts, table):
    chart, ax = _chart("В каких странах зарегистрированы релизы?",
                       f"n={covered} из {total} пар имеют запись хотя бы об одном рынке.", 3.2)
    if not covered:
        chart.details = _details(table, "Рейтинг стран по числу фильмов")
        return _empty(chart, ax, "Нет записей о рынках — доли не определены.")
    chart.note += (" Цвет показывает долю таких фильмов с релизом в данной стране. "
                   "Серый цвет обозначает отсутствие записи в выгрузке.")
    for country in world:  # порядок источника: анклавы поверх крупных контуров
        code = country["iso2"]
        k = counts.get(code, 0)
        artist = PolyCollection(country["rings"], facecolors=_SCALE(k/covered) if k else _GRAY,
                                edgecolors="white", linewidths=.23)
        ax.add_collection(artist, autolim=False)
    ax.set(xlim=(-180, 180), ylim=(-90, 90), aspect="equal")
    ax.set_axis_off()
    bar = chart.fig.colorbar(ScalarMappable(Normalize(0, 100), _SCALE), ax=ax,
                             orientation="horizontal", shrink=.76, aspect=36, pad=.01, ticks=range(0, 101, 25))
    bar.set_label(f"Релиз на рынке, % от пар с геоданными (n={covered})")
    _, leaders, k, share = table.iloc[0]
    chart.note += f"\nЛидируют {leaders}. В каждой из этих стран отмечено {k} из {covered} фильмов ({share})."
    off_map = sorted(set(counts.index) - {c["iso2"] for c in world})
    if off_map:
        chart.note += "\nБез контура: " + ", ".join(off_map) + ". Исходные коды учтены без переноса на современные страны."
    chart.note += "\n" + _CREDIT
    chart.details = _details(table, f"Полный рейтинг: {len(counts)} рынков")
    return chart


def _timeline(p, market_ids):
    dated = p.loc[p.release_year.notna()]
    years = dated.release_year.astype(int)
    chart, ax = _chart("Когда выходили экранизации?",
                       f"n={len(years)} из {len(p)} пар с известным годом. Считается выход фильма, не число локальных премьер.")
    if years.empty:
        return _empty(chart, ax, "Нет известного года выхода.")
    periods = years // 10 * 10
    grid = range(periods.min(), periods.max() + 1, 10)
    counts = (dated.tmdb_id.isin(market_ids).groupby(periods).agg(total="size", covered="sum")
              .reindex(grid, fill_value=0))
    missing = counts.total - counts.covered
    ax.bar(grid, counts.covered, width=7.2, color=_TEAL, label="С данными о рынках")
    upper = ax.bar(grid, missing, bottom=counts.covered, width=7.2, color=_GRAY, label="Без данных о рынках")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False, fontsize=10,
              handlelength=1.1, columnspacing=1, borderaxespad=0)
    ax.set_xticks(grid[::max(1, (len(grid) + 9) // 10)])
    ax.set(xlabel="Десятилетие (первый год)", ylabel="Число экранизаций")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.margins(y=.25)
    chart.note += (f" Среди пар с известным годом: с записью хотя бы об одном рынке — {counts.covered.sum()}, "
                   f"без записи — {missing.sum()}. Цвета показывают наличие данных, а не страны.")
    if len(grid) <= 12:
        labels = [f"{t}\n{c}+{t-c}" if 0 < c < t else str(t) for t, c in zip(counts.total, counts.covered)]
        ax.bar_label(upper, labels=labels, padding=2, fontsize=10)
        chart.note += " Над столбцом — всего пар; под итогом смешанной группы: с данными + без данных."
    chart.details = _details(pd.DataFrame({
        "Период": [f"{y}–{y + 9}" for y in grid],
        "Всего пар": counts.total, "С данными о рынках": counts.covered, "Без данных": missing,
    }), "Число фильмов по периодам")
    return chart


def _books(p):
    books = summarize_books(p)
    data = books.dropna(subset=["book_polarity", "lore_links"])
    chart, ax = _chart("Охват книги в вики-проектах и тональность отзывов",
                       f"n={len(data)} из {len(books)} книжных названий с отзывом и числом sitelinks. "
                       "Для повторных экранизаций одной книги взяты медианы двух показателей. "
                       "Sitelinks — число ссылок из элемента книги в Wikidata на вики-проекты. "
                       "Пунктир соответствует нулевой тональности.")
    if data.empty:
        return _empty(chart, ax, "Нет книг с обоими измерениями.")
    ax.axhline(0, color="#84959b", linewidth=.8, linestyle="--")
    ax.scatter(data.lore_links, data.book_polarity, color=_TEAL, alpha=.65, s=28, edgecolors="none")
    xmax = max(1, data.lore_links.max())
    ax.set_xlim(-.03 * xmax, 1.05 * xmax)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True, min_n_ticks=1))
    ax.set(xlabel="Охват книги: sitelinks, шт.", ylabel="Средняя тональность (−1…+1)")
    chart.details = _details(data.round({"book_polarity": 3}).rename(columns={
        "matched_book_title": "Книга", "lore_links": "Sitelinks", "book_polarity": "Тональность",
        "reviews_count": "Отзывов (максимум по экранизациям)",
    }), "Данные по книжным названиям")
    return chart


def _ratings(p):
    data = p[["matched_book_title", "title", "book_rating", "movie_rating"]].dropna(
        subset=["book_rating", "movie_rating"]
    )
    chart, ax = _chart("Как связаны оценки книг и экранизаций?",
                       f"Одна точка — одна пара. Оба рейтинга есть у {len(data)} из {len(p)} пар.")
    if data.empty:
        return _empty(chart, ax, "Нет пар с обеими оценками.")
    ranks = data[["book_rating", "movie_rating"]].rank()
    if ranks.nunique().min() > 1:
        rho = ranks.book_rating.corr(ranks.movie_rating)
        chart.note += " Ранговая корреляция Спирмена — " + f"{rho:.2f}".replace(".", ",") + "."
        if 0 <= rho < .3:
            chart.note += " В этой выборке связь слабая."
    ax.scatter(data.book_rating, data.movie_rating, color=_TEAL, alpha=.52, s=19, edgecolors="none")
    ax.set(xlim=(.9, 5.1), ylim=(0, 10.2), xticks=range(1, 6), yticks=range(0, 11, 2),
           xlabel="Оценка книги Goodreads (1–5)", ylabel="Оценка фильма TMDB (0–10)")
    chart.details = _details(data.round({"book_rating": 3, "movie_rating": 2}).rename(columns={
        "matched_book_title": "Книга", "title": "Фильм",
        "book_rating": "Оценка Goodreads", "movie_rating": "Оценка TMDB",
    }), "Оценки по каждой паре")
    return chart


def _finance(p):
    data = p.dropna(subset=["roi_multiplier", "movie_rating"])
    n = len(data)
    chart, ax = _chart("Сборы относительно бюджета и принятие фильма",
                       f"n={n} из {len(p)} пар с обоими показателями.", 2.65)
    if not n:
        return _empty(chart, ax, "Нет пар с кратностью сборов и оценкой фильма.")
    rows, cols = data.roi_multiplier.ge(3), data.movie_rating.ge(7)
    cells = np.array([[(rows.eq(y) & cols.eq(x)).sum() for x in (False, True)] for y in (True, False)])
    chart.note += (f" У {cells[0, 0]} фильмов сборы достигли трёх бюджетов при рейтинге ниже 7. "
                   f"У {cells[1, 1]} фильмов рейтинг достиг 7 при сборах ниже трёх бюджетов. "
                   "Кратность показывает соотношение валовых сборов и бюджета.")
    ax.imshow(cells / n, cmap="Blues", vmin=0, vmax=1, aspect="auto", interpolation="nearest")
    ax.set_xticks([0, 1], ["< 7", "≥ 7"])
    ax.set_yticks([0, 1], ["≥ 3×", "< 3×"])
    ax.set(xlabel="Глобальная оценка фильма TMDB (0–10 баллов)", ylabel="Сборы / бюджет")
    ax.tick_params(length=0)
    for (y, x), k in np.ndenumerate(cells):
        ax.text(x, y, f"{k}\n{_pct(k, n)}", ha="center", va="center", weight="bold",
                color="white" if k/n > .55 else "#132e40")
    chart.details = _details(pd.DataFrame(
        [("≥ 3" if y == 0 else "< 3", "≥ 7" if x == 1 else "< 7", k, _pct(k, n))
         for (y, x), k in np.ndenumerate(cells)],
        columns=["Сборы / бюджет", "Рейтинг TMDB", "Пар", "Доля"],
    ), "Все сочетания кассовых сборов и оценок")
    return chart


def _bars(title, note, counts, denominator):
    chart, ax = _chart(title, note, height=1.1 + .32 * len(counts))
    if not len(counts) or not denominator:
        return _empty(chart, ax, "Нет наблюдений для этого разреза.")
    bars = ax.barh(range(len(counts)), counts, color=_TEAL)
    ax.set_yticks(range(len(counts)), counts.index)
    ax.invert_yaxis()
    ax.set_xlim(0, max(1, counts.max()) * 1.15)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax.set_xlabel(f"Число пар (из {denominator})")
    ax.bar_label(bars, padding=3, fontsize=11)
    return chart


def _genre_chart(p, genre_n):
    stats = (p[["genres", "movie_rating"]].explode("genres").groupby("genres")["movie_rating"]
             .agg(films="size", rated="count", score="median").sort_values("films", ascending=False, kind="stable"))
    stats["score"] = stats.score.map(lambda x: "—" if pd.isna(x) else f"{x:.2f}".replace(".", ","))
    top = stats.nlargest(8, "films", keep="all")
    chart = _bars("Частота жанров и медиана оценки фильма", f"n={genre_n} из {len(p)} пар с известным жанром.",
                  top.films, genre_n)
    if top.empty:
        return chart
    chart.note += (" Пара учтена в каждом своём жанре, поэтому сумма частот может превышать число пар. "
                   "Отбор по частоте: первые восемь жанров и все ничьи на границе. Справа — медиана глобального "
                   "рейтинга фильма TMDB (0–10), n — число фильмов жанра с оценкой, прочерк — оценок нет. "
                   "При малом n медиана описывает лишь эти фильмы, а не жанр в целом.")
    ax = chart.fig.axes[0]
    ax.text(1.03, 1.01, "Медиана TMDB", transform=ax.transAxes, va="bottom", fontsize=10, weight="bold")
    for y, (genre, films, rated, score) in enumerate(top.itertuples(name=None)):
        ax.text(1.03, y, f"{score} · n={rated}", transform=ax.get_yaxis_transform(), va="center", fontsize=11)
    table = stats.rename(columns={"films": "Пар", "rated": "С оценкой (n)", "score": "Медиана TMDB (0–10)"})
    chart.details = _details(table.rename_axis("Жанр").reset_index(), "Частоты и оценки по всем жанрам")
    return chart


def _charts(p, m, world, names):
    total = len(p)
    covered, counts, ranks = _markets(m, names)
    genre_n = p.genres.map(bool).sum()
    coverage = pd.Series({"Оценка фильма": p.movie_rating.count(), "Сборы / бюджет": p.roi_multiplier.count(),
                          "Отзывы о книге": p.reviews_count.ge(1).sum(), "Ссылки на вики-проекты": p.lore_links.count(),
                          "Страны релиза": covered}, dtype=int)
    completeness = _bars("Для скольких пар доступны данные?",
                         f"Сведения о странах релиза есть у {covered} из {total} пар "
                         f"({_pct(covered, total)}). Для остальных {total - covered} пар охват неизвестен.",
                         coverage, total)
    completeness.details = _details(pd.DataFrame({
        "Показатель": coverage.index, "Есть данные": coverage.to_numpy(), "Нет данных": total - coverage.to_numpy(),
        "Доля с данными": [_pct(k, total) for k in coverage],
    }), "Полнота данных по показателям")
    return [_map(total, world, covered, counts, ranks), _timeline(p, m.tmdb_id),
            _books(p), _finance(p), _genre_chart(p, genre_n), completeness]


def _model_chart(model_tables):
    for _, table in model_tables:
        if not {"Модель", "Признаки", "ROC-AUC", "Пар"}.issubset(table):
            continue
        scores = table.loc[table["Модель"].eq("Логистическая регрессия")].set_index("Признаки")
        if {"Финансы", "Книга и география"}.issubset(scores.index):
            break
    else:
        return None
    scores = scores.reindex(["Финансы", "Книга и география", "Совместно"]).dropna(subset=["ROC-AUC"])
    values = scores["ROC-AUC"]
    chart, ax = _chart("Какие признаки лучше различают высокий рейтинг?",
                       f"Логистическая регрессия, {scores['Пар'].iloc[0]} пар. "
                       "Высокий рейтинг — от 7 из 10 в TMDB. Чем ближе ROC-AUC к 1, тем лучше модель "
                       "различает два класса. Пунктир на 0,5 показывает уровень случайного ранжирования.", 2.3)
    if values["Финансы"] > values["Книга и география"]:
        chart.note += " Финансовые признаки дали более высокий ROC-AUC при одинаковом учёте года и жанров."
    y = range(len(scores))
    ax.axvline(.5, color="#84959b", linestyle="--", linewidth=1)
    ax.scatter(values, y, color=_TEAL, s=50, zorder=3)
    ax.set(xlim=(max(0, min(.4, values.min() - .05)), 1), ylim=(len(scores) - .5, -.5),
           yticks=list(y), yticklabels=list(scores.index), xlabel="Средний ROC-AUC по пяти фолдам")
    ax.xaxis.set_major_locator(MaxNLocator(nbins=6))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}".replace(".", ",")))
    for position, value in zip(y, values, strict=True):
        at_right = value > .9
        ax.annotate(f"{value:.3f}".replace(".", ","), (value, position), xytext=(-7 if at_right else 7, 0),
                    textcoords="offset points", ha="right" if at_right else "left", va="center", fontsize=10)
    chart.details = _details(scores.reset_index(), "Значения для логистической регрессии")
    return chart


_CSS = """
*{box-sizing:border-box}body{margin:0 auto;padding:1.5rem clamp(.85rem,3vw,2rem) 3rem;max-width:56rem;font:1rem/1.55 system-ui,sans-serif;color:#18323e;background:#fff}
h1,h2,h3{line-height:1.2}h1{font-size:clamp(1.8rem,5vw,2.65rem);margin:0}h2{margin:1.65rem 0 .6rem}h3{margin:.25rem 0 .65rem}
p{margin:.65rem 0}.byline{color:#40565e;margin:.5rem 0 1.15rem}nav{display:flex;flex-wrap:wrap;gap:.5rem 1.2rem;padding:.7rem 0;border-bottom:1px solid #cbd6da}
a{color:#105779;text-underline-offset:.13em}a:focus-visible,summary:focus-visible,.table-scroll:focus-visible{outline:3px solid #aa5700;outline-offset:3px}
article{padding:1.15rem 0;border-top:1px solid #cbd6da;scroll-margin-top:1rem}figure{margin:0}img{display:block;width:100%;height:auto;max-width:43rem}
figcaption{margin:.65rem 0;white-space:pre-line}.method{background:#f2f7f8;padding:.8rem 1rem;margin:1.4rem 0;border-left:3px solid #176b73}
summary{font-weight:600;cursor:pointer}details{margin:.65rem 0}.table-scroll{overflow:auto;max-height:24rem;margin:.4rem 0;border:1px solid #cbd6da;border-radius:.25rem}
details:target{outline:2px solid #176b73;outline-offset:3px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}caption{text-align:left;font-weight:600;padding:.5rem;background:#eaf3f4}
th,td{padding:.4rem .55rem;text-align:left;vertical-align:top;border-bottom:1px solid #d9e3e6;overflow-wrap:anywhere}
thead th{position:sticky;top:0;background:#f2f7f8}tbody tr:nth-child(even){background:#f8fafb}
@media print{body{max-width:none}figure{break-inside:avoid}nav{display:none}.table-scroll{max-height:none}}
"""


def _page(panels, footer, p, *, author, detailed):
    known = p.release_year.dropna()
    dates = f" Фильмы вышли в {known.min()}–{known.max()} гг." if not known.empty else ""
    signature = f"{escape(author)} · " if author else ""
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file:; '
            'style-src \'self\' file:; base-uri \'none\'; form-action \'none\'">'
            '<title>Рецепция литературных экранизаций</title>'
            '<link rel="stylesheet" href="dashboard_assets/reception_dashboard.css"></head><body><main>'
            '<header><h1>Рецепция литературных экранизаций</h1>'
            f'<p class="byline">{signature}Технологии обработки больших данных · 2026</p>'
            f'<p>В выборке {len(p)} пар «фильм — книжный первоисточник».{dates}</p></header>'
            f'{_navigation(panels, detailed)}{_method()}{_cards(panels, detailed)}'
            f'{footer}{_sources()}</main></body></html>')


def _method():
    return (
        '<details class="method" id="method"><summary>Как собраны данные</summary>'
        '<p>Кандидатов отбирали по исходным метаданным фильмов с бюджетом свыше 10 млн USD и сборами свыше '
        '50 млн USD. Затем сверяли связь с книжным первоисточником через Wikidata и сохраняли пары, для которых '
        'нашёлся идентификатор Goodreads. Один фильм учитывается один раз. Несколько фильмов по одной книге '
        'образуют отдельные пары. Период относится к выходу фильмов; первоисточники могли быть написаны раньше.</p>'
        '<p><strong>Запись о релизе</strong> — непустой код страны для фильма в локальной выгрузке TMDB. '
        'Повторные записи одной страны для одного фильма сворачиваются. В выгрузке отсутствует тип релиза. '
        'На карте доля рассчитывается среди фильмов хотя бы с одной записью о стране. '
        'Пропуски отдельно показаны на диаграмме полноты.</p>'
        '<p><strong>Знаменатель зависит от показателя.</strong> Например, для сравнения оценки и сборов '
        'нужны оба значения, а для сравнения книги с фильмом нужны обе оценки. '
        'Рейтинг фильма — средний балл пользователей TMDB при наличии голосов. '
        'Число стран релиза характеризует географию распространения. Страны голосовавших неизвестны.</p>'
        '</details>'
    )


def _sources():
    return (
        '<section id="sources" aria-labelledby="sources-title"><h2 id="sources-title">Источники данных</h2><ul>'
        '<li><a href="https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset">The Movies Dataset</a> '
        'и выгрузки TMDB. Исходные метаданные, оценки, жанры, бюджеты, сборы и год выхода.</li>'
        '<li><a href="https://developer.themoviedb.org/reference/movie-release-dates">TMDB Release Dates</a>. '
        'Локальная выгрузка стран релиза <code>df_geo_releases.csv</code>.</li>'
        '<li><a href="https://sites.google.com/eng.ucsd.edu/ucsdbookgraph">UCSD Book Graph / Goodreads</a>. '
        'Корпус читательских отзывов для подсчёта рейтинга и средней тональности TextBlob.</li>'
        '<li><a href="https://www.wikidata.org/wiki/Help:Sitelinks">Wikidata</a>. Связи фильмов с первоисточниками '
        'и ссылки на вики-проекты. Сопоставления сохранены в <code>clean_mapping_reference.csv</code>.</li>'
        '<li><a href="https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-details/">Natural Earth</a>. '
        'Контуры для карты, 1:10 млн.</li></ul></section>'
    )


_CHART_ASSETS = Path("dashboard_assets") / "reception_charts"


def _navigation(panels, detailed):
    links = "".join(f'<a href="#{key}">{escape(label)}</a>' for key, label, _ in panels)
    other = ('<a href="adaptations_dashboard.html">Сводная версия</a>' if detailed else
             '<a href="adaptations_dashboard_interactive.html">Подробная версия</a>')
    return f'<nav aria-label="Разделы дашборда">{links}{other}</nav>'


def _cards(panels, detailed):
    articles, tables = [], []
    for key, label, chart in panels:
        table_id = f"data-{key}"
        values = ""
        if chart.details:
            values = f'<p><a href="#{table_id}">Таблица · {escape(label)}</a></p>'
            opened = " open" if detailed and key in {"coverage", "finance", "models"} else ""
            tables.append(chart.details.replace("<details>", f'<details id="{table_id}"{opened}>', 1))
        image_path = (_CHART_ASSETS / f"{key}.png").as_posix()
        articles.append(f'<article id="{key}"><h3>{escape(chart.title)}</h3><figure>'
                        f'<img src="{image_path}" alt="{escape(chart.title)}">'
                        f'<figcaption>{escape(chart.note)}</figcaption></figure>{values}</article>')
    return ('<section aria-labelledby="charts"><h2 id="charts">Пять разрезов исследования</h2>'
            + "".join(articles) + '</section><section aria-labelledby="tables"><h2 id="tables">Данные диаграмм</h2>'
            '<p>Выберите заголовок таблицы, чтобы увидеть значения.</p>'
            + "".join(tables) + '</section>')


def _conclusions_html(notebook_path, conclusions):
    if conclusions is None:
        if notebook_path is None:
            return ""
        notebook = json.loads(Path(notebook_path).read_text(encoding="utf-8"))
        cell = next((cell for cell in notebook["cells"] if cell["cell_type"] == "markdown"
                     and "dashboard-conclusions" in cell.get("metadata", {}).get("tags", [])), None)
        if cell is None:
            raise ValueError("В сохранённом ноутбуке нет Markdown-ячейки с тегом dashboard-conclusions.")
        conclusions = "".join(cell["source"])
    blocks = conclusions.strip().split("\n\n")
    parts = []
    for block in blocks:
        block = block.strip()
        if block.startswith("## "):
            parts.append(f"<h2>{escape(block[3:])}</h2>")
        elif block.startswith("### "):
            parts.append(f"<h3>{escape(block[4:])}</h3>")
        elif block:
            parts.append(f"<p>{escape(block)}</p>")
    return f'<section>{"".join(parts)}</section>'


def build_dashboard(pairs: pd.DataFrame, markets: pd.DataFrame, *, output_dir=".",
                    geometry_path=_WORLD, country_names=None, conclusions_from=None, author="",
                    model_tables=(), conclusions=None) -> list[tuple[str, str, Figure]]:
    """Вернуть прежний набор (заголовок, пояснение, Figure) для анализа в ноутбуке.

    Если output_dir не None, записать две HTML-версии с пятью диаграммами по всей выборке
    и общие файлы PNG/CSS в dashboard_assets. Для просмотра сеть не нужна.

    В pairs используются tmdb_id, title, matched_book_title, release_year, movie_rating (TMDB),
    roi_multiplier, reviews_count, book_polarity, lore_links и genres (список или строка через запятую).
    Если передан book_rating, HTML сопоставляет оценки книги и фильма.
    География пересчитывается из markets[tmdb_id, country_code], не из кэша release_markets.
    conclusions — заголовки и абзацы с пустыми строками между ними. Когда аргумент
    отсутствует, conclusions_from позволяет прочитать прежнюю ячейку dashboard-conclusions.
    model_tables — пары (подпись, DataFrame) для общих результатов проверки гипотезы.
    """
    p = _prepare(pairs)
    m = _linked(markets, p.tmdb_id)
    world = json.loads(Path(geometry_path).read_text(encoding="utf-8"))["countries"]
    names = {country['iso2']: country['name'] for country in world}
    names.update(country_names or {})
    with mpl.rc_context():
        mpl.rcdefaults()  # не наследовать тёмную тему, LaTeX или внешние SVG-ресурсы ноутбука
        mpl.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.parse_math": False})
        charts = _charts(p, m, world, names)
        if output_dir is not None:
            out = Path(output_dir)
            assets = out / _CHART_ASSETS
            assets.mkdir(exist_ok=True, parents=True)
            model_tables = tuple(model_tables)
            model_chart = _model_chart(model_tables)
            books_panel = (("ratings", "Оценки книг и фильмов", _ratings(p)) if p.book_rating.notna().any()
                           else ("ratings", "Отзывы о книгах", charts[2]))
            models_panel = (("models", "Проверка гипотезы", model_chart) if model_chart
                            else ("timeline", "Годы выхода", charts[1]))
            panels = [("coverage", "Полнота данных", charts[5]), ("releases", "География", charts[0]),
                      books_panel, ("finance", "Сборы и рейтинг", charts[3]), models_panel]
            for key, _, chart in panels:
                chart.fig.savefig(assets / f"{key}.png", format="png", dpi=145)
            footer = _conclusions_html(conclusions_from, conclusions)
            if model_tables:
                footer = ('<section aria-labelledby="model-details"><h2 id="model-details">Подробные результаты моделей</h2>'
                          '<p>Модели сравниваются на пяти проверочных частях с группировкой экранизаций по книге.</p>'
                          + "".join(_details(table, title) for title, table in model_tables)
                          + '</section>' + footer)
            css = out / "dashboard_assets" / "reception_dashboard.css"
            css.write_text(_CSS, encoding="utf-8")
            for filename, detailed in (("adaptations_dashboard.html", False),
                                       ("adaptations_dashboard_interactive.html", True)):
                (out / filename).write_text(_page(panels, footer, p, author=author, detailed=detailed),
                                           encoding="utf-8")
    return [(c.title, c.note, c.fig) for c in charts]
