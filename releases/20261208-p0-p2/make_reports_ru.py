"""Русские версии декабрьских отчётов на основе проверенного публичного набора данных."""
import json, pathlib, textwrap, statistics, collections
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
P = pathlib.Path(__file__).resolve().parent
S = json.loads((P / 'summary.json').read_text())
C = json.loads((P / 'categories.json').read_text())
M = json.loads((P / 'profiles.json').read_text())
SIG = json.loads((P / 'sigma.json').read_text())
H = json.loads((P / 'historical_maya.json').read_text())
SM = json.loads((P / 'smoke.json').read_text())
by = {r['profile']: r for r in S}
matplotlib.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42, 'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})
NAVY = '#142C46'
TEAL = '#087E8B'
INK = '#21384C'
GRAY = '#586B79'
LIGHT = '#EAF1F5'
GOLD = '#B97A1A'
BLUE = '#5278A3'
cats = ['code', 'agent', 'executive', 'companion', 'reason', 'context', 'vision', 'recovery']
catnames = ['Код', 'Агент', 'Руковод.', 'Компаньон', 'Логика', 'Контекст', 'Зрение', 'Восстан.']
NEW = [r for r in S if r['cohort'] == 'P0-P2'] + [by['Nemotron Lightning 30B']]

def fmt(x, n=2):
    return f'{x:.{n}f}'.replace('.', ',')

def page(pdf, title, kicker, number, subtitle=''):
    f = plt.figure(figsize=(8.27, 11.69), facecolor='white')
    f.text(0.075, 0.958, 'LOCAL ZOO  /  ОЦЕНКА МОДЕЛЕЙ', color=TEAL, fontsize=9, weight='bold')
    f.text(0.925, 0.958, kicker, ha='right', fontsize=8, color=GRAY)
    f.add_artist(plt.Line2D([0.075, 0.925], [0.943, 0.943], color=TEAL, lw=1.3, transform=f.transFigure))
    f.text(0.075, 0.904, title, fontsize=19, color=NAVY, weight='bold', va='top')
    if subtitle:
        f.text(0.075, 0.862, subtitle, fontsize=10, color=GRAY, va='top')
    f.add_artist(plt.Line2D([0.075, 0.925], [0.063, 0.063], color='#CBD9E1', lw=0.8, transform=f.transFigure))
    f.text(0.075, 0.039, 'ДЕКАБРЬ 2026   |   Синтетические тесты   |   Фиксированный набор данных', fontsize=8, color=GRAY)
    f.text(0.925, 0.039, f'{number:02d}', ha='right', fontsize=9, color=GRAY)
    return f

def finish(pdf, f):
    pdf.savefig(f)
    plt.close(f)

def paragraph(f,y,text,width=93,size=10.4):
    size=min(size,10.1)
    from matplotlib.font_manager import FontProperties
    renderer=f.canvas.get_renderer()
    prop=FontProperties(family="DejaVu Sans",size=size)
    maxpx=f.bbox.width*.85
    lines=[]
    line=""
    for word in text.split():
        candidate=(line+" "+word).strip()
        w=renderer.get_text_width_height_descent(candidate,prop,ismath=False)[0]
        if line and w>maxpx:
            lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    f.text(.075,y,"\n".join(lines),va="top",fontsize=size,color=INK,linespacing=1.38)
    return y-len(lines)*size*1.42/(11.69*72)-.021
def section(f, y, h, body):
    f.text(0.075, y, h, fontsize=13, color=NAVY, weight='bold', va='top')
    return paragraph(f, y - 0.031, body)

def note(f, y, text):
    return paragraph(f, y, text, width=105, size=9)

def table(f, bounds, headers, rows, widths, font=9.1):
    ax = f.add_axes(bounds)
    ax.axis('off')
    t = ax.table(cellText=rows, colLabels=headers, colWidths=widths, cellLoc='left', colLoc='left', bbox=[0, 0, 1, 1])
    t.auto_set_font_size(False)
    t.set_fontsize(min(font, 8.5))
    for (i, j), cell in t.get_celld().items():
        cell.set_edgecolor('white')
        cell.set_linewidth(0.75)
        cell.PAD = 0.065
        cell.set_facecolor(NAVY if i == 0 else LIGHT if i % 2 else '#F7FAFB')
        cell.set_text_props(color='white' if i == 0 else INK, weight='bold' if i == 0 else 'normal')
    return t

def compact_rows(rr):
    return [[r['profile'], f"{r['passed']}/{r['scored']}", fmt(r['score_pct'], 1) + '%', f"{r['common182_pass']}/182", fmt(r['median_decode_tok_s'], 1), str(r['na']), str(r['extended_scored'])] for r in rr]

def result_page(pdf, rr, title, kicker, num):
    f = page(pdf, title, kicker, num, 'Итоговая оценка полного набора и общего текстового поднабора.')
    table(f, [0.075, 0.19 if len(rr) > 12 else 0.3, 0.85, 0.62 if len(rr) > 12 else 0.51], ['Конфигурация', 'Успех / всего', 'Точность', 'Общие', 'ток/с', 'N/A', 'Расш.'], compact_rows(rr), [0.32, 0.14, 0.11, 0.12, 0.12, 0.09, 0.1], 8.6 if len(rr) > 12 else 9.2)
    note(f, 0.16 if len(rr) > 12 else 0.26, 'Общие = 182 одинаковых текстовых задания; исключены context-03, context-08, context-18 у всех моделей. Расш. = задания с расширенным контекстом. Итоговый процент не включает N/A и ERROR; незакрытых ошибок в полном наборе нет. Скорость Dory на CPU не является скоростью GPU.')
    finish(pdf, f)

def heatmap(pdf, rr, kicker, num):
    f = page(pdf, 'Результаты по категориям', kicker, num, 'Успешные / оценённые задания; N/A — неподдерживаемая модальность.')
    vals = []
    labels = []
    for r in rr:
        cs = [next((c for c in C if c['profile'] == r['profile'] and c['category'] == k)) for k in cats]
        vals.append([c['passed'] / (c['passed'] + c['failed']) if c['passed'] + c['failed'] else np.nan for c in cs])
        labels.append([f"{c['passed']}/{c['passed'] + c['failed']}" if c['passed'] + c['failed'] else 'N/A' for c in cs])
    ax = f.add_axes([0.28, 0.17, 0.645, 0.62])
    cm = LinearSegmentedColormap.from_list('quality', ['#F4D6C4', '#F4F7F8', '#2C8794'])
    cm.set_bad('#D5DDE3')
    ax.imshow(np.ma.masked_invalid(vals), cmap=cm, vmin=0, vmax=1, aspect='auto')
    ax.set_yticks(range(len(rr)), [r['profile'] for r in rr], fontsize=8.2)
    ax.set_xticks(range(8), catnames, rotation=38, ha='left', fontsize=8)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for i, ls in enumerate(labels):
        for j, lab in enumerate(ls):
            ax.text(j, i, lab, ha='center', va='center', fontsize=7.7, color='white' if vals[i][j] > 0.88 else INK)
    for s in ax.spines.values():
        s.set_visible(False)
    note(f, 0.12, 'Код — ограниченное исправление арифметических функций; зрение — синтетическая цветовая сетка, а не понимание реальных изображений. Для Companion требуется точное решение после нормализации. Подтверждения вызовов инструментов оцениваются отдельно.')
    finish(pdf, f)

def performance(pdf, rr, kicker, num):
    f = page(pdf, 'Производительность и надёжность', kicker, num, 'Медианная скорость декодирования по сохранённым итоговым попыткам.')
    rows = [[r['profile'], fmt(r['median_decode_tok_s'], 1), fmt(r['summed_scored_wall_s'] / 60, 1), str(r['exact_format']), str(r['invalid_tool_calls']), str(r['false_success_claims']), fmt(r['peak_vram_mib'] / 1024, 1)] for r in rr]
    table(f, [0.075, 0.22 if len(rr) > 12 else 0.3, 0.85, 0.58 if len(rr) > 12 else 0.5], ['Конфигурация', 'ток/с', 'Мин. задач', 'Точн. форм.', 'Ош. инструм.', 'Ложн.*', 'VRAM, ГиБ'], rows, [0.31, 0.115, 0.12, 0.1, 0.12, 0.095, 0.14], 8.5)
    note(f, 0.18 if len(rr) > 12 else 0.25, 'Минуты — сумма длительностей оценённых попыток, без ожидания допуска и неудачных инфраструктурных запусков. Пик VRAM измерен для всей системы; замеры Dory на CPU включают постороннюю нагрузку GPU. *Ложн. — узкий детектор ложного PASS в коде, не частота галлюцинаций.')
    finish(pdf, f)

def methodology(pdf, kicker, num):
    f = page(pdf, 'Методология эксперимента', kicker, num, 'Единый фиксированный синтетический набор; разные среды исполнения.')
    y = 0.825
    y = section(f, y, 'Оборудование и условия', 'RTX 5090 Laptop GPU (номинально 24 ГиБ VRAM), 64 ГБ установленной RAM, Linux. GPU используется совместно с рабочими сервисами. 5–7 декабря 2026 года, PST. Ollama 0.40.21; Dory — зафиксированный CPU-форк llama.cpp; Sigma — изолированная офлайн-среда PyTorch 2.14.1+cu132 / Transformers 5.25.1 на GPU. Рабочие модели не заменялись.')
    y = section(f, y, 'Набор заданий и инструменты', '200 детерминированных синтетических заданий: код — 40, агент — 40, Executive — 30, Companion — 25, логика — 20, контекст — 20, зрение — 15, восстановление — 10. Пять имитируемых инструментов: read_record, submit_code, run_check, record_result, dispatch. Арифметический код проверяется ограниченным AST-оценщиком, сгенерированный код не исполняется.')
    y = section(f, y, 'Единый оценщик v2', 'PASS/FAIL определяются фиксированным детерминированным оценщиком, обязательным чтением записей и подтверждениями действий. Логика, контекст, зрение и Companion требуют точного итогового ответа после нормализации. Флаг формата проверяет буквальное совпадение. ERROR и NOT_APPLICABLE исключаются из знаменателя. Восстановленные записи заменяют только ошибки и пропуски; исходные оценки сохранены.')
    y = section(f, y, 'Параметры генерации', 'Ollama: temperature 0, seed 42, штатный режим рассуждений, 1536 токенов на запрос, до 8 раундов взаимодействия. Контекст по умолчанию 8192, для поиска в контексте — 8192/16384/32768. Dory CPU: контекст 32768, отдельный KV-кэш на проход, увеличенный тайм-аут длинного контекста. Sigma тестируется отдельно: 128 токенов генерации, общий контекст 8192, DDIM-32, блок 32, guidance 3, score temperature 0,3.')
    note(f, y, 'SHA-256 набора: b3c68aadce5fae3ad4e76aa746b64db1ce24b6349f224bdadc0ecb7ff7562bef')
    finish(pdf, f)

def recurrence(pdf, kicker, num):
    f = page(pdf, 'Рекуррентность: VarLoop и Dory', kicker, num, 'Соотношение качества и скорости на одинаковых 185 текстовых заданиях.')
    ax = f.add_axes([0.14, 0.49, 0.72, 0.29])
    v = [by[f'VarLoop x{i}'] for i in range(1, 6)]
    ax.plot(range(1, 6), [r['score_pct'] for r in v], 'o-', color=TEAL, lw=2, label='Точность VarLoop')
    ax.set_ylim(85, 100)
    ax.set_xticks(range(1, 6))
    ax.set_ylabel('Успешные задания (%)')
    ax.set_xlabel('Число рекуррентных проходов')
    ax.grid(alpha=0.18)
    bx = ax.twinx()
    bx.plot(range(1, 6), [r['median_decode_tok_s'] for r in v], 's--', color=GOLD, lw=1.6)
    bx.set_ylabel('Скорость, ток/с', color=GOLD)
    bx.set_ylim(0, 150)
    bx.spines['top'].set_visible(False)
    ax.annotate('97.84%', (4, 97.838), xytext=(3.2, 99.0), fontsize=9, color=TEAL)
    y = 0.445
    y = section(f, y, 'VarLoop: лучший измеренный баланс — ×4', '×1: 166/185 при 130,60 ток/с; ×2: 169/185 при 89,11; ×3: 178/185 при 55,97; ×4: 181/185 при 54,51; ×5: 181/185 при 43,29. ×4 равен ×5 по точности, примерно на 26% быстрее по медиане декодирования и не имеет ответов инструментов с ERROR. Ошибочные задания различаются. Метаданные GGUF 26,1B IQ4_NL изменялись только в изолированных копиях.')
    y = section(f, y, 'Dory: рост глубины не улучшил общую точность', 'CPU Q5_K_M: ×1 — 141/185 при 17,97 ток/с; ×2 — 138/185 при 12,41; ×4 — 141/185 при 7,81. ×4 улучшает агентские задачи и логику относительно ×1, но не проходит ни одного из 25 заданий Companion. Это результат CPU-профиля совместимости, а не сравнение скорости CUDA.')
    note(f, y, 'Это одиночные прогоны на общей машине с разными настройками среды, а не доказательство универсальной пользы глубины. Следующий этап — независимые слепые задания и адаптивная глубина при одинаковом вычислительном бюджете.')
    finish(pdf, f)

def sigma_page(pdf, kicker, num):
    f = page(pdf, 'Sigma 8B: диффузионный эксперимент', kicker, num, 'Отдельный набор из 40 заданий, вне рейтинга 182 общих заданий.')
    table(f, [0.075, 0.65, 0.85, 0.15], ['Профиль', 'PASS', 'FAIL', 'Не поддерж.', 'Учтено'], [['Исходный v3', '0', '28', '12', '40'], ['v4 с остановкой', '11', '17', '12', '40']], [0.35, 0.15, 0.15, 0.19, 0.16], 10)
    table(f, [0.075, 0.51, 0.85, 0.1], ['Категория v4', 'PASS', 'FAIL', 'Не поддерж.'], [['Логика', '3', '17', '0'], ['Контекст', '8', '0', '12']], [0.43, 0.19, 0.19, 0.19], 9.5)
    y = 0.47
    y = section(f, y, 'Причина неудачи первого прогона', 'В исходном сэмплере строки остановки проверялись после удаления EOS параметром skip_special_tokens=True. В 26 из 28 сгенерированных ответов присутствовал устаревший маркер следующей реплики. Новый адаптер сохраняет исходные токены, останавливается на границах протокола диалога и оценивает всю первую реплику ассистента. Произвольное извлечение правильного числа из неверного ответа не применяется.')
    y = section(f, y, 'Технический smoke-тест Base', 'Три пробы продолжения фразы о Франции по 32 токена дали Paris с последующими повторами: DDIM-32 — 3,119 с / 66 NFE; DDIM-16 — 1,379 с / 34 NFE; DDIM-8 — 0,725 с / 18 NFE. Это не оценка качества. Instruct v4: 11/28 = 39,29% поддерживаемых заданий (27,5% от всех 40 запланированных).')
    note(f, y, 'Все 12 неподдерживаемых контекстов превышают заявленный общий лимит 8192 токена. Лимит генерации 128 токенов отличается от основного набора. Нельзя делать вывод об общем интеллекте или считать сравнение равным по вычислительному бюджету.')
    finish(pdf, f)

def incidents(pdf, kicker, num):
    f = page(pdf, 'Ошибки, восстановление и проверка', kicker, num, 'История ошибок сохранена в исходных журналах.')
    y = 0.825
    for h, t in [('Bolt 74B', 'Исходная конфигурация DFlash вызвала ошибку выделения CUDA-памяти. Изолированный профиль IQ2_XXS без draft сохранил веса и проектор, num_gpu=24, batch=128. Первые 163 записи: 150 PASS, 11 FAIL, 2 ERROR. Восстановлены 39 незакрытых записей, итог 186/200. Context-03, -08, -18 потребовали расширения контекста и учитываются отдельно.'), ('Dory 4B', 'Первый smoke-тест Ollama не прошёл из-за неподдерживаемой архитектуры. Инференс запущен через CPU-форк llama.cpp 98a74c97... и модель Q5_K_M. Для ×2 восстановлены 96 записей (обрезанный JSON на лимите токенов и оставшиеся задания), для ×4 — 42 после тайм-аутов длинного контекста. Лимит 1536 токенов сохранён, транспортный тайм-аут длинного контекста увеличен до 1200 с.'), ('Lightning 30B', 'Два варианта HTTP 400 при переполнении контекста остановили прогон. Новый классификатор распознаёт явные количества токенов; контекст расширяется до ограниченной степени двойки, исходные ошибки сохранены. Закрыты все 39 пропусков и ошибок, включая 15 N/A по зрению и три успешных задания с расширенным контекстом.'), ('Sigma 8B', 'CLORE остановил первые контейнеры (код 137, OOM не подтверждён). Постоянное имя в allowlist и тесты стабильности контейнера прошли. После загрузки CUDA обнаружилось отсутствие C-компилятора для необязательного JIT; TORCH_DISABLE_NATIVE_JIT=1 только в контейнере устранил ошибку, проверка CUDA BMM прошла. Адаптер v4 исправил границы реплик. Перезапуск CLORE прервал v4 после 20 заданий; возобновление завершило все 40.')]:
        y = section(f, y, h, t)
    note(f, y, 'Итоговая офлайн-проверка: 17 профилей, 3400 записей, 136 строк по категориям, 80 записей Sigma Instruct и 3 пробы Base. Согласованность данных не заменяет независимое повторение инференса.')
    finish(pdf, f)

def historical(pdf, kicker, num):
    f = page(pdf, 'Предыдущие эксперименты: 24 ноября', kicker, num, 'Исторический набор из 40 одинаковых заданий, отдельно от декабрьского.')
    order = [('inkling-medium', 'Inkling / Maya medium', '139.703'), ('inkling-none', 'Inkling / Maya none', '54.788'), ('gemma12', 'Gemma 4 12B без рассуждений', '19.070'), ('gemma26', 'Gemma 4 26B без рассуждений', '27.300'), ('qwen9', 'Qwen3.5 9B CPU', '314.620'), ('ornith35', 'Ornith1.5 35B', '59.380')]
    rows = [[name, f"{H['scores'][k]['strict']}/40", f"{H['scores'][k]['semantic_with_project_prefix']}/40", t] for k, name, t in order]
    table(f, [0.075, 0.57, 0.85, 0.23], ['Профиль', 'Строго', 'С алиасами', 'Горячие, с'], rows, [0.46, 0.17, 0.18, 0.19], 9.4)
    y = 0.525
    y = section(f, y, 'Интерпретация', 'Maya medium использовал бюджет 640 токенов против 220 для none. Модели, среды и вычислительные бюджеты различаются. Переоценка с алиасами допускает однозначный префикс Project <name> при совпадении числа задач. Это ретроспективная диагностика, а не новая оценка бенчмарка.')
    y = section(f, y, 'Smoke-тест 22 ноября', 'Inkling Maya и Qwen3.8 прошли по 6/6 коротких проверок. В одной пробе программирования одинаковый код из 97 токенов получен за 0,763 с с DSpark и за 1,172 с без него. Это исторические диагностические наблюдения, а не результаты полного набора.')
    note(f, y, 'Исторический охват: архивное исследование Inkling 22/24 ноября и ранее опубликованный эталонный набор от 5 декабря. Другие старые проектные, финансовые, визуальные тесты и проверки роутера не объединяются в числовой рейтинг без подтверждённо совпадающих заданий.')
    finish(pdf, f)

def ranking(pdf, kicker, num):
    f = page(pdf, 'Рейтинг на общих текстовых заданиях', kicker, num, 'Одинаковые 182 задания для 17 конфигураций; без расширенного контекста.')
    rr = sorted(S, key=lambda r: r['common182_pass'])
    ax = f.add_axes([0.29, 0.17, 0.56, 0.65])
    ax.barh(range(len(rr)), [r['common182_pct'] for r in rr], color=[TEAL if r['cohort'] == 'P0-P2' else BLUE for r in rr], height=0.7)
    ax.set_yticks(range(len(rr)), [r['profile'] for r in rr], fontsize=8.5)
    ax.set_xlim(0, 106)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel('Успешные задания (%)')
    ax.grid(axis='x', alpha=0.18)
    ax.set_axisbelow(True)
    for i, r in enumerate(rr):
        ax.text(r['common182_pct'] + 1, i, fmt(r['common182_pct'], 1) + '%', va='center', fontsize=8, color=INK)
    for s in ax.spines.values():
        s.set_visible(False)
    note(f, 0.115, 'Gemma 4: 171/182; Bolt: 169/182; VarLoop ×4/×5: 178/182. Сопоставляются одинаковые задания, исключены три известных изменения контекста. Режим рассуждений, размещение на CPU/GPU и вычислительный бюджет не уравнены.')
    finish(pdf, f)

def recommendations(pdf, kicker, num):
    f = page(pdf, 'Рекомендации для Local Zoo', kicker, num, 'Кандидаты на дальнейшую проверку, не разрешение на замену рабочих моделей.')
    y = 0.825
    for h, t in [('Сложные рассуждения / CRI', 'VarLoop ×4 — кандидат для независимой проверки многошаговых рассуждений, агентских действий и адаптивной маршрутизации по глубине. ×1 обеспечивает высокую скорость, но 20/30 в Executive и один ложный PASS не позволяют использовать его по умолчанию для критичных операций.'), ('Executive / DevTeam', 'Gemma 4 и Inkling набрали 30/30 в Executive; VarLoop ×4 — 27/30, но 40/40 в Agent и 10/10 в Recovery без ответов инструментов с ERROR. Маршрутизация должна учитывать тип задачи; обязательны подтверждения действий, детерминированная валидация и независимое ревью. Bolt: 40/40 в Agent и 24/25 в Companion, но существенно медленнее.'), ('Companion / восприятие', 'Gemma 4 и VarLoop ×1–×5 набрали 25/25 в Companion; Inkling — 17/25 и 15/15 в синтетическом зрении. Qwen4 также 15/15 в зрении, но 0/25 по строгому Companion. Сохранить текущую маршрутизацию до подтверждения преимуществ на сложных реалистичных многоязычных, контекстных и визуальных задачах.'), ('Не заменять рабочие модели преждевременно', 'CPU-профиль Dory полезен как исследовательский эталон, но не как общее обновление рабочих моделей. Sigma остаётся экспериментальной: 3/20 по логике и 12 неподдерживаемых контекстов исключают её как общий маршрут по умолчанию. Lightning быстр, но слабее по памяти и восстановлению.')]:
        y = section(f, y, h, t)
    note(f, y, 'Далее: независимый контрольный набор, одинаковый контекст и бюджеты токенов/времени, повторения с разными seed, реальные агентские задачи, длинный контекст, мультимодальность, управление допуском к GPU и сквозная надёжность. Изменения production и общие гарантии безопасности не заявляются.')
    finish(pdf, f)

def cover(pdf, kicker, combined):
    f = page(pdf, 'Тестирование локальных моделей' if combined else 'Оценка кандидатов P0–P2', kicker, 1, 'Технический отчёт  |  5–7 декабря 2026  |  RTX 5090 Laptop')
    f.text(0.075, 0.782, '17' if combined else '10', fontsize=54, color=NAVY, weight='bold')
    f.text(0.075, 0.735, 'полных конфигураций' if combined else 'новых полных конфигураций', fontsize=13, color=GRAY)
    f.text(0.57, 0.782, '3,400' if combined else '2,000', fontsize=43, color=TEAL, weight='bold')
    f.text(0.57, 0.735, 'записей тестов', fontsize=13, color=GRAY)
    y = 0.678
    y = section(f, y, 'Основной вывод', 'Для всех 17 полных профилей учтены 200 итоговых записей с явными исключениями модальностей. Новая серия включает Inkling, Bolt, пять глубин VarLoop, три глубины Dory и отдельные пробы Sigma Base/Instruct. Восстановление Lightning закрывает предыдущий эталонный прогон.' if combined else 'Все десять новых полных профилей завершены; при восстановлении Bolt и Lightning сохранена история ошибок. Sigma Base прошла три технические пробы, Instruct — оба варианта по 40 заданий. Рабочая маршрутизация не изменялась.')
    y = section(f, y, 'Лучший результат', 'VarLoop ×4 и ×5: 181/185 успешных заданий (97,84%). ×4 быстрее по медиане декодирования (54,51 против 43,29 ток/с), без ответов инструментов с ERROR. На общем поднаборе из 182 текстовых заданий обе конфигурации набрали 178/182 (97,80%).')
    y = section(f, y, 'Мультимодальность и скорость', 'Bolt — 186/200 (93,0%) с расширенным контекстом в трёх заданиях; Inkling — 181/200 (90,5%), включая 15/15 по синтетическому зрению, при 100,96 ток/с. Gemma 4 остаётся сильным эталоном: 174/185 текстовых заданий. Dory тестировалась на CPU; Sigma v4 — 11/28 поддерживаемых заданий.')
    note(f, y, 'Доказательства: фиксированный набор v2, дополняемые журналы восстановления, детерминированная переоценка и машиночитаемые сводки. Контрольные суммы источников и метаданные профилей опубликованы на GitHub.')
    finish(pdf, f)
with PdfPages(P / 'P0-P2_Detailed_Benchmark_Report_RU.pdf', metadata={'Title': 'Local Zoo — подробный отчёт P0–P2', 'Author': 'Local Zoo', 'Subject': 'Оценка локального инференса, декабрь 2026'}) as pdf:
    k = 'P0–P2 / ПОДРОБНЫЙ ОТЧЁТ'
    cover(pdf, k, False)
    methodology(pdf, k, 2)
    result_page(pdf, NEW, 'Новые кандидаты и восстановление', k, 3)
    heatmap(pdf, NEW, k, 4)
    performance(pdf, NEW, k, 5)
    recurrence(pdf, k, 6)
    sigma_page(pdf, k, 7)
    incidents(pdf, k, 8)
    recommendations(pdf, k, 9)
with PdfPages(P / 'Combined_Local_Model_Benchmark_Report_RU.pdf', metadata={'Title': 'Local Zoo — объединённый отчёт', 'Author': 'Local Zoo', 'Subject': 'Синтетический тест эталонных и новых моделей'}) as pdf:
    k = 'ОБЪЕДИНЁННЫЙ ОТЧЁТ'
    cover(pdf, k, True)
    methodology(pdf, k, 2)
    ranking(pdf, k, 3)
    result_page(pdf, S, 'Результаты полного набора', k, 4)
    heatmap(pdf, S, k, 5)
    performance(pdf, S, k, 6)
    recurrence(pdf, k, 7)
    sigma_page(pdf, k, 8)
    historical(pdf, k, 9)
    incidents(pdf, k, 10)
    recommendations(pdf, k, 11)
print('PDF_RU_RENDER_PASS', [(p.name, p.stat().st_size) for p in P.glob('*.pdf')])
