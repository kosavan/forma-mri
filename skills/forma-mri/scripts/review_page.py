"""Offline contact sheet of unverified knee MRI review cues."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image


_FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_REASONS = {
    "paired_articular_signal": ("Signal contrast near the joint", "Разница сигнала у сустава"),
    "paired_dark_band": ("Dark band on two series", "Тёмная полоса на двух сериях"),
    "paired_contour_offset": ("Local change in contour", "Изменение контура"),
    "posterior_bright_cluster": ("Bright area at the back", "Яркий участок сзади"),
    "anterior_superior_bright_cluster": ("Bright area at the upper front", "Яркий участок спереди вверху"),
    "superficial_bright_cluster": ("Bright area near the surface", "Яркий участок у поверхности"),
    "axial_anteromedial_signal": ("Axial signal at the inner front", "Сигнал спереди и изнутри на аксиальном срезе"),
    "other_bright_cluster": ("Bright area", "Яркий участок"),
}
_EMPTY = {
    "no_candidates": ("The filter selected no slices. This does not rule out injury.",
                      "Алгоритм не отобрал срезы. Это не исключает травму."),
    "unsupported": ("The selected series do not support this filter.",
                    "Выбранные серии не подходят для автоматического отбора."),
    "unavailable": ("Automatic selection is unavailable.", "Автоматический отбор недоступен."),
    "laterality_conflict": ("Both knees or conflicting side markers. Select a single confirmed side.",
                            "Указаны оба колена или стороны не совпадают. Для отбора нужна серия одного колена с проверенной стороной."),
    "scipy": ("Install SciPy to enable automatic selection.", "Для автоматического отбора требуется SciPy."),
    "no_supported_fs": ("No supported regular fat-suppressed stack was found.",
                        "Не найдена подходящая серия с подавлением жира и надёжной геометрией."),
}
_STYLE = """
*{box-sizing:border-box}
:root{color-scheme:dark;font:420 16px/1.5 Onest,Arial,sans-serif;color:#f5f5fc;background:#0c0d15;
  --lav:#c7bcff;--dim:#b3b7cd;--line:#ffffff1a;--mint:#83eee1;font-variant-numeric:tabular-nums}
body,h1,h2,p,figure{margin:0}
body{background:radial-gradient(ellipse 75% 460px at 26% 40px,#27254488,transparent)}
header,main,footer{width:min(1200px,93%);margin:auto}
header,.top,figcaption,.title,.tools,footer{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header,footer,.top,figcaption,.tools{justify-content:space-between}
header{padding:18px 0;border-bottom:1px solid var(--line)}
.brand,h1,h2,.num{font-family:Unbounded,Onest,Arial,sans-serif;letter-spacing:-.035em;font-weight:500;line-height:1.28}
.brand{display:flex;gap:10px;align-items:center;font-size:23px;font-weight:610}
.brand svg{color:var(--lav)}
a{color:var(--lav);text-decoration:none;font-weight:590}
header a{padding:9px 16px;border:1px solid #c7bcff45;background:#c7bcff0c;border-radius:12px}
a:hover,summary:hover{color:white}
:focus-visible{outline:2px solid var(--mint);outline-offset:4px}
.top{padding:32px 0 12px}
h1{font-size:clamp(24px,3vw,40px)}
h2{font-size:clamp(17px,1.8vw,22px);flex:1}
.notice{color:#ffd7a3;background:#ffb36b10;border:1px solid #ffb36b33;padding:6px 12px;border-radius:10px;font-size:14px}
p{color:var(--dim);max-width:88ch}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 25px}nav a{font-size:14px;border:1px solid var(--line);border-radius:20px;padding:5px 13px}nav a:hover{background:#272340}
.tools{margin:24px 0 16px;font-size:15px}
label,summary{cursor:pointer;color:var(--lav);font-weight:550}
input{width:17px;height:17px;margin:0 6px 0 0;vertical-align:-3px;accent-color:var(--lav)}
main:has(#marks:not(:checked)) .mark{display:none}
article{background:#161823;border:1px solid var(--line);border-radius:20px;margin-bottom:20px;
  padding:clamp(12px,1.7vw,22px);break-inside:avoid}
.title{margin:2px 0 18px}
.num{color:var(--lav);padding-right:14px;border-right:1px solid #ffffff36;font-size:19px}
.strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:14px}
figure{min-width:0;display:flex;flex-direction:column;background:#050609;border-radius:13px;overflow:hidden}
figcaption{padding:12px 14px;gap:2px 10px;font-size:14px;color:#c0c3d6;border-bottom:1px solid var(--line)}
figcaption b{font-weight:590;color:var(--lav)}
figure:first-child b{color:var(--mint)}
.scan{position:relative;margin:auto;width:min(100%,530px)}
img,.mark{width:100%;display:block}
.mark{position:absolute;inset:0;height:100%;fill:none;stroke:var(--lav);stroke-dasharray:6 4}
figure:first-child .mark{stroke:var(--mint);stroke-dasharray:none}
circle{vector-effect:non-scaling-stroke;stroke-width:1.9}
circle:first-child{stroke:#0009;stroke-width:3.7}
details{font-size:14px;color:var(--dim);margin-top:14px}
details p{margin-top:9px}summary{width:fit-content}
footer{margin-top:30px;padding:20px 0 40px;border-top:1px solid var(--line);font-size:14px}
footer details{width:100%;margin:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}
.empty{margin-top:28px;padding:24px;border:1px solid var(--line);border-radius:15px;color:#fff}
@media(max-width:620px){.brand{font-size:18px}.brand svg{width:28px}header{font-size:14px;gap:6px}
 header a{padding:8px 10px}.top{padding-top:22px}.tools{gap:8px}article{border-radius:15px}
 .strip{grid-template-columns:minmax(0,1fr)}.title{gap:10px}.num{font-size:16px;padding-right:10px}}
"""


def render(folder: Path, review: dict, arrays: dict[str, np.ndarray], lang: str):
    """Write an independent review page. No notes or clinical text are imported."""
    ru = lang == "ru"

    def tr(en, russian):
        return russian if ru else en

    @lru_cache(maxsize=None)
    def window(k):
        # One preview window per series, using a bounded sample of native pixels.
        vol = arrays[str(k)]
        stride = max(1, int(np.ceil(np.sqrt(vol.size / 1_000_000))))
        lo, hi = np.percentile(vol[:, ::stride, ::stride], [0.2, 99.95])
        if hi <= lo:
            lo, hi = float(vol.min()), float(vol.max())
        return float(lo), float(max(hi - lo, 1))

    @lru_cache(maxsize=32)
    def preview(k, n):
        low, span = window(k)
        p = arrays[str(k)][n-1].astype(np.float32)
        img = Image.fromarray(np.rint((p-low)*(255/span)).clip(0, 255).astype("uint8"))
        img.thumbnail((720, 720), Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.save(buf, format="PNG")
        return b64encode(buf.getvalue()).decode("ascii")

    def panel(title, k, n, x, y, radius=None):
        k, n = int(k), int(n)
        volume = arrays.get(str(k))
        if volume is None or not 1 <= n <= len(volume):
            return ""
        h, w = volume.shape[1:]
        pos = tr(f"Series {k} · Slice {n}", f"Серия {k} · Срез {n}")
        mark = ""
        if x is not None and y is not None and 0 <= x < w and 0 <= y < h:
            # A T1 pair has no independently measured radius. Show a locator
            # roughly proportional to its frame, never a projected boundary.
            r = max(min(h, w)*.032, int(radius or 0))
            circle = f'<circle cx="{float(x)+.5}" cy="{float(y)+.5}" r="{r}"/>'
            mark = (f'<svg class="mark" aria-hidden="true" viewBox="0 0 {w} {h}" '
                    f'preserveAspectRatio="none">{circle}{circle}</svg>')
        return (f'<figure><figcaption><b>{title}</b><span>{pos}</span></figcaption>'
                f'<div class="scan"><img alt="{title} · {pos}" loading="lazy" '
                f'src="data:image/png;base64,{preview(k,n)}">{mark}</div></figure>')

    def question(point):
        code = point["reason"]
        if point.get("near_paired_signal"):
            return tr("Review the articular surface in two planes after trauma. Could this be a normal groove or an impaction injury? The filter cannot measure a depression.",
                      "После травмы стоит проверить поверхность кости в двух плоскостях. Это естественная борозда или признак вдавленного перелома? Алгоритм не измеряет глубину вдавления.")
        if code.startswith("paired_"):
            return tr("Is this signal inside bone? Ask the radiologist to check the joint contour and look for a fracture line.",
                      "Находится ли участок внутри кости? Попросите рентгенолога проверить суставной контур и поискать линию перелома.")
        if code == "axial_anteromedial_signal":
            return tr("Ask to check the medial patellar retinaculum separately from the medial collateral ligament. The filter cannot assess fiber continuity.",
                      "Попросите проверить медиальный удерживатель надколенника отдельно от внутренней боковой связки. Целостность волокон алгоритм не оценивает.")
        if code == "posterior_bright_cluster":
            return tr("Is this a vessel, normal fluid or a fluid pocket? A radiologist can check for the neck of a Baker cyst.",
                      "Это сосуд, обычная жидкость или отдельный карман? Рентгенолог может проверить, есть ли характерная для кисты Бейкера шейка.")
        if code == "anterior_superior_bright_cluster":
            return tr("Ask to check the suprapatellar recess. Bright fluid alone cannot establish inflammation.",
                      "Стоит проверить заворот над чашечкой. По яркости жидкости нельзя подтвердить воспаление.")
        return tr("Check the original stack for vessels, ordinary tissue and uneven fat suppression.",
                  "На исходной серии важно исключить сосуды, обычные ткани и неоднородное подавление жира.")

    def card(i, point):
        k, n = point["series"], point["frame"]
        x, y, r = point["x"], point["y"], point["r"]
        title = tr(*_REASONS.get(point["reason"], ("Selected signal", "Выбранный сигнал")))
        figures = panel(tr("FS · Selected", "FS · Основной"), k, n, x, y, r)
        if point.get("paired_series") and point.get("paired_frame"):
            figures += panel(tr("T1 · Mapped", "T1 · Сопоставление"),
                             point["paired_series"], point["paired_frame"],
                             point.get("paired_x"), point.get("paired_y"))
        other = point.get("support_frame")
        if other and abs(int(other)-int(n)) == 1:
            figures += panel(tr("FS · Adjacent", "FS · Соседний"), k, other, x, y, r)
        stats = [f"X {int(x)} · Y {int(y)} " + tr("px", "пкс")]
        for key, name, digits in (("signal_ratio", tr("Relative signal", "Относительный сигнал"), 2),
                                  ("area_mm2", tr("Pixel patch, mm²", "Площадь группы пикселей, мм²"), 1)):
            if point.get(key) is not None and np.isfinite(point[key]):
                value = f"{float(point[key]):.{digits}f}"
                stats.append(name + " " + (value.replace(".", ",") if ru else value))
        detail = tr("Coordinates start at the top left (0, 0). Signal is relative to the series. "
                    "Area counts pixels passing the filter and cannot measure an injury.",
                    "Начало координат в левом верхнем углу (0, 0). Сигнал приведён к шкале серии. "
                    "Площадь рассчитана по пикселям, прошедшим фильтр. По ней нельзя измерить травму.")
        return (f'<article><div class="title"><span class="num">{i:02}</span><h2>{title}</h2></div>'
                f'<div class="strip">{figures}</div><p style="margin-top:12px">{question(point)}</p><details><summary>'
                f'{tr("Filter details", "Параметры отбора")}</summary><p>{" · ".join(stats)}</p>'
                f'<p>{detail}</p></details></article>')

    title = tr("Slices for review", "Срезы для проверки")
    link = tr("Open viewer", "Открыть просмотрщик")
    caution = tr("For review only · No diagnosis", "Для проверки · Без диагноза")
    intro = tr("The filter can miss changes or select normal tissue and artifacts. "
               "A radiologist should review the entire original study.",
               "Алгоритм может пропустить изменения или выделить нормальные ткани и артефакты. "
               "Рентгенологу нужно проверить всё исходное исследование.")
    status = review.get("status", "unavailable")
    points = review.get("candidates") or []
    with (folder / "review.html").open("w", encoding="utf-8", newline="\n") as out:
        out.write(f"""<!doctype html><html lang="{'ru' if ru else 'en'}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex, nofollow">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'">
<title>Forma · {title}</title><style>""")
        for family, start in (("Onest", 100), ("Unbounded", 200)):
            font = b64encode((_FONTS / (family + ".woff2")).read_bytes()).decode("ascii")
            out.write(f"@font-face{{font-family:{family};font-weight:{start} 900;font-display:swap;"
                      f"src:url(data:font/woff2;base64,{font}) format('woff2')}}")
        out.write(_STYLE)
        out.write(f"""</style></head><body><header id="top">
<div class="brand"><svg aria-hidden="true" viewBox="0 0 42 42" width="36" height="36" fill="none" stroke="currentColor" stroke-width="2.85" stroke-linecap="round">
<path d="M7 29C1 24 6 13 14 8S32 2 36 11 31 30 25 34 12 38 7 34 M12 27C8 23 11 15 18 12S32 10 30 19 21 32 15 32 M17 25C15 22 17 18 21 17S26 21 23 24L20 27"/></svg>Forma</div>
<a href="index.html">{link} ↗</a></header><main><div class="top">
<h1>{title}</h1><span class="notice">{caution}</span></div><p>{intro}</p>""")
        if status in ("ok", "no_candidates"):
            msg = tr("Series and slices use the numbering in this Forma viewer. It may differ from the scanner.",
                     "Номера серий и срезов соответствуют этому просмотрщику Forma. В исходном архиве нумерация может отличаться.")
            out.write(f'<p>{msg}</p>')
            if not review.get("side"):
                out.write("<p>" + tr("Unknown side. Medial window skipped.",
                                     "Сторона неизвестна. Поиск у внутреннего края чашечки пропущен.") + "</p>")
            if not review.get("paired_planes"):
                out.write("<p>" + tr("No paired T1 views selected.", "Сопоставленных срезов T1 в подборке нет.") + "</p>")
        if status == "ok" and points:
            guide = tr("The solid circle guides you to the selected area on a fat-suppressed image (FS). "
                       "Dashed circles show approximate positions on comparison slices. "
                       "Motion can shift the anatomy. The circles do not outline tissue boundaries.",
                       "Сплошной круг показывает ориентир на срезе с подавлением сигнала жира (FS). "
                       "Пунктир указывает примерное место на других срезах. При движении оно может сместиться. "
                       "Круги не обозначают границы тканей.")
            out.write(f'<p>{guide}</p><div class="tools"><strong>{tr("Selected views", "Отобрано участков")} · '
                      f'{len(points)}</strong><label><input id="marks" type="checkbox" checked>'
                      f'{tr("Show markers", "Показать метки")}</label></div>')
            starts = {}
            for num, point in enumerate(points, 1):
                starts.setdefault(point["reason"], num)
            out.write('<nav>' + "".join(f'<a href="#p{num}">{tr(*_REASONS[code])}</a>' for code, num in starts.items()) + '</nav>')
            for i, point in enumerate(points, 1):
                out.write(f'<div id="p{i}"></div>')
                out.write(card(i, point))
        else:
            key = "no_candidates" if status == "ok" else status
            out.write(f'<p class="empty">{tr(*_EMPTY.get(review.get("limitation", key), _EMPTY["unavailable"]))}</p>')
        privacy = tr("This page contains private medical information.",
                     "Эта страница содержит личную медицинскую информацию.")
        out.write(f'</main><footer><p>{privacy}</p><a href="#top">{tr("Back to top", "Наверх")} ↑</a>'
                  f'<details><summary>{tr("Font licenses", "Лицензии шрифтов")}</summary><pre>')
        for license_file in sorted(_FONTS.glob("*-OFL.txt")):
            out.write(escape(license_file.read_text(encoding="utf-8")))
        out.write("</pre></details></footer></body></html>\n")
