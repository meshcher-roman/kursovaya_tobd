# Контуры стран и территорий проката

Геометрия: [Natural Earth, Admin 0 – Map Units, 1:10 млн, v5.1.2 (исходный GeoJSON)](https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_0_map_units.geojson). [Public domain](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/README.md) ([условия](https://www.naturalearthdata.com/about/terms-of-use/)). SHA-256 исходника: `57da82be755f4afccd8f3b14251bb2752f5df1395f47d2d86f817470c4a48862`.

**Коды.** Все 249 кодов ISO 3166-1 alpha-2 и отдельно `XK` (Косово, пользовательский код). Список ISO и английские названия — из `iso3166.tab` [IANA tzdata](https://www.iana.org/time-zones), 2026b, public domain; для `GB` — United Kingdom. Основа привязки — `ISO_A2_EH`. Острова с `ADM0_A3=UMI` отнесены к `UM`, с `ADM0_ISO=SJM` — к `SJ`; для участков Сомали и Кипра без alpha-2 использован `ADM0_ISO`. Служебные наложения и участки без такой привязки пропущены. Границы — картографическая версия источника, не юридические границы и не реконструкция на дату проката. Чисел проката в ресурсе нет.

**Геометрия.** `countries[].rings` — замкнутые внешние контуры в порядке `[долгота, широта]` (WGS 84 / CRS84, градусы). Соседние части одного кода объединены. Для масштаба мира отброшены отверстия и островки площадью меньше `min(0.08 кв. градуса, 1% площади крупнейшей компоненты своей картографической единицы)`. Общие границы упрощены совместно (Дуглас–Пекер, допуск до 0.12°), координаты округлены до 0.0001°. Для детального зума и измерения площадей не подходит; микротерритории не увеличены.

**Отрисовка.** Рисуйте кольца отдельно и страны в порядке файла (крупные раньше анклавов). Для Plotly используйте декартов `Scatter(fill="toself", connectgaps=False)` с `None` между кольцами, а не `Scattergeo`: внешний TopoJSON не нужен. Для автономного HTML встраивайте сам Plotly.js (`include_plotlyjs=True`).

**Проверка из корня `TOBD`, без сети**, стандартная библиотека Python:

```python
import csv, hashlib, json
from pathlib import Path

raw = Path('dashboard_assets/release_world.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '2773ddd6f2876773259a1afb86dee59e5f2a06b48fa729d74bb2c30b47b5cd9e'
countries = json.loads(raw)['countries']
codes = {c['iso2'] for c in countries}
assert len(countries) == len(codes) == 250
assert all(c['rings'] and all(len(r) >= 4 and r[0] == r[-1] for r in c['rings']) for c in countries)
with open('df_geo_releases.csv', encoding='utf-8-sig', newline='') as f:
    releases = {r['country_code'].strip().upper() for r in csv.DictReader(f)} - {''}
print(len(releases & codes), '/', len(releases), 'без контура:', sorted(releases - codes))
```

`NA` — Намибия, не пропуск. Если читать CSV в pandas, используйте `keep_default_na=False` для сохранения кода.
