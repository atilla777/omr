# Технические зависимости OMR

## База и зависимости по режимам

Установка OMR копирует скилы/команды, но не устанавливает автоматически движки,
системные пакеты, TTS или модели alignment. Проверяй применимые зависимости до
работы, установку отсутствующего ПО согласуй. Не устанавливай всё из таблицы
немому ролику или проекту только на одном движке.

| Зависимость | Когда и как подключать | Официальный источник установки |
|---|---|---|
| OpenCode / Antigravity | Для скилов/команд (OpenCode читает `.opencode/skills/` и `.opencode/commands/`; Antigravity обнаруживает скилы через `.agents/skills/` или `~/.gemini/config/skills/` и при наличии предоставляет встроенный `image-generator`); `/omr` дополнительно требует делегирование и разрешения субагентов | [OpenCode V2](https://opencode.ai/v2/docs/) |
| Git | Для получения исходников и рабочей области; без вложенного `.git` ролика | [Git downloads](https://git-scm.com/downloads) |
| Python 3 и HTTPS | Для `scripts/install-remotion-skills.py`; стандартная библиотека, без pip-зависимостей | [Python downloads](https://www.python.org/downloads/) |
| FFmpeg и FFprobe | CLI в PATH для проверки всех MP4, а при звуке — анализа/сведения; встроенный бинарник движка не заменяет эту проверку | [FFmpeg download](https://ffmpeg.org/download.html), [FFprobe](https://ffmpeg.org/ffprobe.html) |
| Node.js / npm | Только Remotion/гибрид, до установки локальных пакетов; совместимость сверять с выбранной версией Remotion | [Node.js](https://nodejs.org/en/download), [npm](https://docs.npmjs.com/downloading-and-installing-node-js-and-npm) |
| React, Remotion и CLI | В папке ролика либо единожды в корне серии; совместимые точные версии и lock-файл; непустую папку с Markdown не затирать шаблоном | [Remotion installation](https://www.remotion.dev/docs/), [existing project](https://www.remotion.dev/docs/brownfield) |
| Three.js и `@remotion/three` (опционально) | Только для 3D/2.5D-сцен в Remotion/гибриде (в проекте или корне серии): `three`, `@react-three/fiber`, `@remotion/three`, `@types/three` (+ опционально `@react-three/drei`). Точная версия `@remotion/three` = `remotion`; React 19 ↔ R3F v9, React 18 ↔ R3F v8. Для WebGL-рендера настроить `--gl` (`angle` / `angle-egl` / `swangle`) | [`@remotion/three`](https://www.remotion.dev/docs/three), [GL options](https://www.remotion.dev/docs/gl-options), [Three.js](https://threejs.org/) |
| Браузер Remotion и библиотеки ОС | Из локального проекта/серии с установленным CLI: `npx remotion browser ensure`; скачивание согласовать. Linux-пакеты зависят от ОС | [Browser ensure](https://www.remotion.dev/docs/cli/browser/ensure), [Linux dependencies](https://www.remotion.dev/docs/miscellaneous/linux-dependencies) |
| Локальная обработка графики и `Python 2D` (`omr-assets`, `omr-2d-layers`, опционально) | При локальной вырезке/масках/растеризации SVG/спрайтах и для режима `Python 2D` (`omr-2d-layers/scripts/omr_2d_kit.py`): Python `Pillow`, `numpy`, `scipy` (для `omr-2d-layers`), опционально ImageMagick (`magick`) или `rsvg-convert`; проверять по факту, не требовать в проектах без обработки графики. Генераторы изображений (встроенный `image-generator` или внешние сервисы) не закреплены за конкретным поставщиком | [Pillow](https://pillow.readthedocs.io/), [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [ImageMagick](https://imagemagick.org/), [librsvg](https://gitlab.gnome.org/GNOME/librsvg) |
| Manim CE, Python и библиотеки Cairo/Pango и др. | Только Manim/гибрид; использовать подходящее имеющееся окружение либо изолированное окружение проекта. Требования Python/ОС сверять с выбранной версией | [Manim installation](https://docs.manim.community/en/stable/installation.html), [local installation with uv](https://docs.manim.community/en/stable/installation/uv.html) |
| uv | Если выбран для окружения Manim/других Python-инструментов; не обязательный пакет Remotion | [uv installation](https://docs.astral.sh/uv/getting-started/installation/) |
| Шрифты | Все режимы с текстом: реальные файлы, нужный язык, начертания, лицензия; не доверять одному fallback имени | Например, [Noto fonts](https://notofonts.github.io/) |
| TeX + dvisvgm или Typst-путь | Только при соответствующих формулах. Для Manim Typst проверь extra/модуль и API выбранной версии; Typst CLI не всегда требуется | [Manim text](https://docs.manim.community/en/stable/guides/using_text.html), [TeX Live](https://tug.org/texlive/), [dvisvgm](https://dvisvgm.de/), [Manim Typst](https://docs.manim.community/en/stable/reference/manim.mobject.text.typst_mobject.html), [Typst installation](https://github.com/typst/typst#installation) |
| Средство просмотра/прослушивания | Для проверки движения и звука; нужен реальный слушатель, если агент не воспринимает аудио | [mpv](https://mpv.io/installation/), [ffplay](https://ffmpeg.org/ffplay.html) или доступный аналог |
| TTS | Только при порученной генерации; инструмент/провайдер выбирается проектом, не входит в обязательную базу OMR | Инструкция выбранного поставщика; никаких универсальных Qwen-путей или параметров |
| ASR / forced alignment | Только для соответствующих субтитров/синхронизации; проверить до производства, модель, язык, лицензии, CPU/GPU, приватность; отдельное окружение с версиями | Примеры: [Stable-ts](https://github.com/jianfch/stable-ts#installation), [WhisperX](https://github.com/m-bain/whisperX#setup), [Whisper](https://github.com/openai/whisper#setup); выбрать нужное, не ставить всё |

Лицензии движков, FFmpeg-сборки, шрифтов, моделей и медиа независимы от MIT OMR.
Официальная страница FFmpeg публикует исходники и ссылки на сторонние готовые
сборки; выбирай пакет для фактической ОС, а не случайный download-сайт.
SoX, Rubber Band, ffmpeg-normalize, облачная обработка и конкретный TTS не нужны
для базового процесса `omr-audio`.

### Проверка FFmpeg

```sh
ffmpeg -version
ffprobe -version
ffmpeg -hide_banner -filters
ffmpeg -hide_banner -encoders
ffmpeg -hide_banner -h filter=loudnorm
```

Для `omr-audio` проверь `ebur128` (с `peak=true`), `astats`, `silencedetect`,
`volume`, `acompressor`, `afade`, `aresample`, `loudnorm`, кодировщик `pcm_f32le`
и выбранный доставочный кодек (обычно `aac`). Для H.264-производства проверь
кодировщик выбранного движка; для прямых FFmpeg-команд с `libx264` нужен именно он.
`alimiter`, `dynaudnorm`, `speechnorm`, `amix`, `sidechaincompress`, `rubberband`
проверяй только при использовании: наличие и опции зависят от сборки.
Одной строки версии недостаточно: выполни анализ короткого файла и проверь
результат. Примеры — в `omr-audio/references/ffmpeg.md` внутри установленного скила.
Официальная справка: [filters](https://ffmpeg.org/ffmpeg-filters.html).

Локальная проверка 19 октября 2026: CLI FFmpeg/FFprobe доступны, FFmpeg `n9.0.1`;
все перечисленные базовые фильтры найдены. Проверки команд и ограничения —
в [отчёте по аудио](audio-verification.md). Это снимок машины, не гарантия будущей
установки и не требование ровно этой версии. Проверяй заново при переносе.

## Официальные Remotion Agent Skills

- Источник: https://github.com/remotion-dev/skills.
- Автор/поставщик: Remotion; исходный пакет `@remotion/skills` в
  [монорепозитории](https://github.com/remotion-dev/remotion/tree/main/packages/skills).
- Зафиксированная ревизия: `1441a11e95db35443bd76bb318386c0d3ca00053`,
  версия в метаданных `4.0.536`.
- Выбран `skills/remotion-best-practices/` целиком: это самодостаточный общий
  скил с вложенными `REFERENCE.md`, примерами и ресурсами. Он охватывает создание,
  React-разметку, Studio, экспорт, субтитры, карты, медиа и справку по API.
  Отдельные верхнеуровневые скилы того же набора не нужны: они дублируют руководства.
- Локальное размещение: `.opencode/skills/remotion-best-practices/`.
  Файлы загружаются без изменений; MIT OMR на них не распространяется.

В указанной ревизии репозитория skills нет отдельного `LICENSE` и поля
`license` в `package.json`/главном `SKILL.md`. Официальный README предлагает
установку скилов. Основной проект публикует [Remotion License](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md),
а не MIT. Отдельное разрешение на перераспространение скилов под MIT не установлено.
Поэтому OMR хранит ссылку и установщик, а скачанное дерево исключено из Git.
Не добавляйте его в публикацию OMR и не приписывайте ему MIT.
При обновлении проверяйте происхождение и условия заново; имеющиеся уведомления
и атрибуцию upstream сохраняйте. Условия движка проверяются отдельно при его использовании.

Из корня исходников OMR, при наличии Python 3 и HTTPS-доступа:

```sh
python3 scripts/install-remotion-skills.py
```

Для другой существующей Git-рабочей области:

```sh
python3 scripts/install-remotion-skills.py --workspace /path/to/workspace
```

Во втором случае добавьте `/.opencode/skills/remotion-best-practices/` в
`.gitignore` целевой области. Скрипт получает архив по точному commit SHA,
не устанавливает Node-пакеты и не меняет конфигурацию OpenCode. Повторный запуск
сверяет все файлы; отличающееся дерево не перезаписывает. Обновление ревизии —
отдельное осознанное изменение установщика с повторной проверкой.

После установки перезапустите OpenCode. Загрузите `remotion-best-practices`
через `skill`, затем читайте указанные в нём руководства по необходимости.
До установки обязательная Remotion-зависимость отсутствует, даже если есть OMR.

## Остальные скилы

| Зависимость | Размещение и назначение |
|---|---|
| `omr-dialogue` | Локально в `.opencode/skills/`; обязательные общие правила диалога всех скилов OMR, загрузка через `skill` в каждом контексте |
| `omr-audio` | Входит в OMR, вместе с `references/{ffmpeg,procedural-sfx}.md`; обработка готовых файлов на FFmpeg и правила чистых процедурных/природных звуковых сцен. Производство и ревью звука явно загружают через `skill`; отдельной команды и TTS-зависимости нет |
| `omr-series` | Входит в OMR, вместе с `references/{series-layout,templates}.md`; создание/настройка серий, шаблонов блоков (`template.md`), правил наследования и общей библиотеки `shared/`. Вызывается из `/omr` или по естественному запросу; отдельной команды нет |
| `omr-assets` | Входит в OMR, вместе с `references/{external-briefs,image-generation-bridge,processing-and-rigging,ai-video-clips}.md` и скриптами `scripts/{omr_image_gen,omr_image_mcp}.py`; получение, подготовка и проверка художественных ресурсов (существующие, доступные инструменты, кросс-харнес мост генерации через `agy` CLI / MCP / `gemini-api`, ручные задания с промптами и референсами, вырезка, маски, слои, спрайты, текстуры, пивоты, AI-видеоклипы). Отдельной команды нет |
| `omr-animatic` | Входит в OMR, вместе с `references/{audio-first-timeline,animatic-and-handoff}.md` и командой `/omr-animatic`; опциональный процедурный Animatic для генеративной видеомультипликации: режиссёрское аудио (`omr-audio`), измерение длительности/таймлайна, детерминированный аниматик и чистые шоты в `renders/animatic/`, пакет промптов и материалов для внешней видеогенерации (без создания `out/video.mp4`) |
| `omr-three` | Входит в OMR, вместе с `references/{setup-and-rendering,scenes-and-animation,characters-and-rigs}.md`; программная детерминированная 3D/2.5D-анимация на Three.js + R3F через `@remotion/three` в составе режима Remotion/гибрида. Загружается вместе с `remotion-best-practices`; отдельной команды нет |
| `omr-2d-layers` | Входит в OMR, вместе с `references/{sprite-sheets-and-calibration,motion-phase-library,4layer-compositing-contract,python-compositor}.md` и переиспользуемым модулем `scripts/omr_2d_kit.py`; многослойная 2D-анимация на спрайт-шитах без видеомоделей (4/8/12 фаз, биомеханика фаз + Phase Gate; самостоятельный лёгкий режим `Python 2D` на `Pillow`/`NumPy`/`SciPy` + `FFmpeg` или гибридные 2D-сцены в Remotion). Отдельной команды нет |
| `ris-port-op-interview` | Локально в `.opencode/skills/`; метод интервью |
| `ris-port-op-author-skill` | Локально в `.opencode/skills/`; создание скилов OMR |
| `manim` | На текущей машине — пользовательский набор iart-ai/manim-skills |
| `manim-local` | На текущей машине — пользовательский скил об окружении Manim |

RIS-скилы включены под MIT OMR с разрешения владельца. Manim-скилы в OMR не
включены; на другой машине проверьте их наличие и загрузку, при отсутствии
согласуйте подключение `manim` и подготовку `manim-local` под реальное окружение.
Не переносите абсолютные пути и сведения об установленном ПО как проверенные факты.

Общий `manim` на текущей машине происходит из сообщества
[iart-ai/manim-skills](https://github.com/iart-ai/manim-skills), это **не официальный
пакет Manim Community**. Перед подключением проверь актуальные файлы/лицензию
источника и обнаружение нужного ID `manim`; установка движка не устанавливает скил.
`manim-local` — пользовательская инструкция, не скачиваемая зависимость:
подготовь её под проверенное окружение целевой машины. Отсутствие готового
локального скила нельзя скрыть копированием путей автора.

`omr-dialogue` — локальная адаптация
[правил диалога RIS](https://github.com/atilla777/ris/blob/main/skills/ris-proj-lib-common/references/dialogue.md).
Он не требует `ris-proj-lib-common` или доступа к upstream во время интервью.
Все скилы-потребители OMR явно загружают его через `skill`; автоматических импортов нет.
Для выбора используется доступный `question`, иначе — нумерованные текстовые
варианты. Отдельной команды у зависимости нет: она не запускает этап или интервью.

На текущей машине `manim --version` и `uv tool list` подтвердили Manim CE 0.22.0
в общем `uv tool`-окружении. Реальный рендер Pango-текста проверен в задачах 6–7.
В задаче 7 найдены `latex` и `dvisvgm` в PATH, импортирован Python-модуль `typst`,
Typst CLI не найден. Компиляция TeX/Typst не проверялась. Старое описание отсутствия
TeX в `manim-local` не заменяет проверку текущей машины. Аналогично проверяйте шрифты:
в сквозном тесте DejaVu Sans был недоступен, Noto Sans доступен.
Встроенные примеры `pip install` из общего Manim-скила не заменяют локальные
правила окружения. Не меняйте общее окружение без согласования.

## Формат команд и обнаружение

Первоначальная сквозная проверка выполнена на OpenCode `1.18.33`. Формат четырёх команд:
`.opencode/commands/omr-<этап>.md`, YAML frontmatter с `description`, тело —
инструкция загрузить одноимённый скил через `skill` и передать `$ARGUMENTS`.
Используется текущий агент без закреплённой модели и без `subtask`.

Дополнение для единого режима: `.opencode/commands/omr.md` запускает ведущего
в текущем диалоге без закреплённой модели. Он делегирует этапы и ревью через
доступный инструмент субагентов. Отдельная `.opencode/commands/omr-review.md`
использует `agent: general`, `subtask: true`, чтобы проверку выполнял другой
исполнитель. Это исключение из формата четырёх команд этапов. При установке
переноси `omr-review/references/` целиком. Наличие инструмента и разрешений для
дочерних задач проверяется фактически; см. [проверку ведущего](checks/omr-coordinator.md).
Образец механизма — существующая `ris-port-op-interview.md`.
Имена этапов: `requirements`, `content`, `script`, опциональный `animatic`, `render`.
Файлы команд создаются только вместе с реализацией соответствующего скила.

Текущие источники V2: [команды OpenCode](https://opencode.ai/v2/docs/commands),
[обнаружение скилов](https://opencode.ai/v2/docs/skills).
Ниже и в предыдущих отчётах `1.18.33` — историческая проверенная CLI, не требование
отката. Проверяй доступность диагностических команд по справке установленной
версии; отсутствие старой `debug`-команды само по себе не означает отсутствия скила.
Результаты исходной проверки механизма записаны в задаче 2 `TODO.md`,
полная установка и вызовы из отдельной области — в [сквозном отчёте](checks/omr-workflow.md).
В той исторической CLI `opencode debug skill` показывал доступные скилы с содержимым,
`opencode debug config` — распознанные команды с шаблонами.
В локальной V2 `2.0.32` подкоманды `debug skill` нет, а `debug config` показывает
источники конфигурации. Для текущей установки проверяй загрузку через `skill` в
новой сессии из подпапки и наличие команд в интерфейсе; сверяй синтаксис со справкой
и [документацией V2](https://opencode.ai/v2/docs/skills).
Обнаружение не подтверждает предметное выполнение. Реальные вызовы четырёх команд проверены отдельно
и в последовательной передаче материалов; ограничения записаны в отчётах.

В `1.18.33` большой вывод `debug skill` при прямой передаче в pipe оказался
обрезан (неполный JSON). Для автоматической проверки на этой Linux-машине
использован псевдотерминал: `script -q -c 'opencode debug skill' /dev/null`;
перед JSON-разбором удаляются символы `\r`. Это особенность диагностического
вывода той версии, а не отсутствие скилов. В исторической проверке уже запущенная
сессия не видела новый скил до перезапуска. В текущей V2 `omr-audio` обнаружен и
загружен через `skill` без перезапуска, но при установке всё равно проверяй новую
сессию: не обещай одинаковое обновление списка всем клиентам.
