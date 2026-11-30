# Анализ глобальной рецепции экранизаций популярных литературных произведений XX–XXI веков для выявления географических и социокультурных паттернов

Курсовой проект по дисциплине «Технологии обработки больших данных». Цель проекта — сопоставить финансовые признаки фильма с признаками книги и географии релизов при оценке зрительского рейтинга.

## Файлы проекта

- Курсовая ТОБД Мещеряков.ipynb — изучение источников, подготовка данных, вычислительный эксперимент и экспорт.
- reception_dashboard.py — построение диаграмм и экспорт двух HTML-отчётов.
- dashboard_assets — таблица стилей и географический слой с описанием источников.

## Повторение итогового эксперимента

1. Создайте окружение на Python 3.11 и установите пакеты командой `python -m pip install -r requirements.txt`.
2. Откройте ноутбук в Jupyter и начните с раздела 2.4. Для этого запуска положите в рабочую папку шесть CSV из локального комплекта проекта.
3. Выполните разделы 2.4–2.6. Контрольные значения — 365 пар, 141 пара со сведениями о релизах и 265 пар с обоими рейтингами. Экспорт создаёт adaptations_dashboard.html и adaptations_dashboard_interactive.html. При переносе этих файлов сохраните рядом папку dashboard_assets.

| Файл для локального запуска | Источник |
| --- | --- |
| movies_metadata.csv | [The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) |
| tmdb_real_data_checkpoint.csv | [TMDB API](https://developer.themoviedb.org/docs/getting-started), выгрузка метаданных кандидатов |
| df_geo_releases.csv | [TMDB Release Dates](https://developer.themoviedb.org/reference/movie-release-dates), выгрузка событий релиза |
| clean_mapping_reference.csv | Справочник пар после сопоставления по [Wikidata P144](https://www.wikidata.org/wiki/Property:P144) |
| wikidata_lore_complexity.csv | Агрегированные [ссылки Wikidata](https://www.wikidata.org/wiki/Help:Sitelinks) |
| Golden_Dataset_Final.csv | Витрина после подготовки источников, включая агрегаты [UCSD Book Graph](https://sites.google.com/eng.ucsd.edu/ucsdbookgraph) |

Код обработки исходных наборов и промежуточных выгрузок находится перед разделом 2.4. Архив содержит код, а для воспроизведения использованного среза требуются перечисленные локальные данные. Учебный разбор XML использует выгрузку [Harry Potter Wiki](https://harrypotter.fandom.com/wiki/Harry_Potter_Wiki).

Для сетевых ячеек задайте собственные TMDB_API_KEY и TMDB_READ_ACCESS_TOKEN в окружении Jupyter. Сохранённые расчёты разделов 2.4–2.6 выполняются без API.

This product uses the TMDB API but is not endorsed or certified by TMDB.
