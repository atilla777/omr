# Проверка модернизации OMR: серии, шаблоны, Three.js и художественные ресурсы

Дата: 21 декабря 2026.
Окружение проверки: OpenCode `v2.6.4`, Node.js `v26.14.0`, npm `11.21.3`,
Python `3.14.10` (`Pillow`, `numpy`), `ffmpeg` / `ffprobe` `n9.1`,
Manim CE `0.22.0`, `rsvg-convert`, `/usr/bin/chromium`.

В соответствии с решением владельца в репозитории сохранены этот отчёт и
раскадровки PNG; временные тестовые проекты (`/tmp/opencode/omr-mod-e2e/` и
`projects/_omr_disc_tmp/`) удалены после проверок.

## Сводка 9 сквозных проверок

| # | Проверка | Результат | Фактические свидетельства |
|---|---|---|---|
| 1 | Самостоятельный видеоролик по существующему workflow | Выполнено | `standalone-demo` (`requirements.md` → `content/index.md` + `topic.md` → `script.md` → `src/manim/demo.py` → `out/video.mp4`): H.264, `640×360`, 30 FPS, ровно 90 кадров / 3.000 с, 0 аудиопотоков, полное декодирование без ошибок, без `series.md`/`package.json`/`node_modules`. Раскадровка: [standalone-contact-sheet.png](omr-modernization/standalone-contact-sheet.png). |
| 2 | Тестовая серия с общими требованиями и шаблоном сценария | Выполнено | `series-neutral/` с `series.md`, `template.md` (3 блока всех типов: `B1 fixed`, `B2 parameterized`, `B3 unique`), `shared/assets.md`, `shared/media/`, `shared/src/remotion/` и общим окружением Remotion + Three.js (`remotion@4.0.536`, `@remotion/three@4.0.536`, `react@19.3.1`, `@react-three/fiber@9.8.2`, `three@0.175.0`). `npx tsc --noEmit` прошёл без ошибок. |
| 3 | Два разных выпуска с переиспользованием общих ресурсов и программных компонентов | Выполнено | `episodes/ep-01/` и `episodes/ep-02/` переиспользуют общие `node_modules`, `FixedIntro.tsx` (`B1`), `ParamTitleCard.tsx` (`B2` с разными параметрами), `PuppetCharacter.tsx` + `RigPart.tsx` + `puppet.rig.json`, `series-badge.png`, `chime.wav`. Оба отрендерены независимо через staged `episodes/<ep>/renders/public/` (`--public-dir`). Раскадровки: [series-ep01-contact-sheet.png](omr-modernization/series-ep01-contact-sheet.png), [series-ep02-contact-sheet.png](omr-modernization/series-ep02-contact-sheet.png). |
| 4 | Изменение уникальной сцены одного выпуска без изменения другого выпуска и `shared/` | Выполнено | Зафиксированы SHA-256 38 файлов (`series.md`, `template.md`, весь `shared/`, весь `episodes/ep-02/` вкл. `out/video.mp4`, и `ep-01/out/video.mp4`). После правки только `episodes/ep-01/src/remotion/UniqueScene3D.tsx` и повторного рендера `ep-01`: изменился **только** `episodes/ep-01/out/video.mp4`; все 37 файлов серии и `ep-02` (включая `ep-02/out/video.mp4`) совпали побайтово. |
| 5 | Использование готовых растровых изображений и SVG в сцене Three.js | Выполнено | В `ep-01`: растровый фон `ep01-backdrop.png` (2.5D-плоскость), растеризованный через `rsvg-convert` SVG `ep01-emblem.png` (2.5D-плоскость с `alphaTest`) и прямой векторный `ep01-emblem.svg` через `SVGLoader` + `ExtrudeGeometry`. В `ep-02`: растровая карточка `ep02-card.png` + 3D-тор. Все визуально подтверждены на кадрах. |
| 6 | Программная анимация послойного/составного персонажа | Выполнено | 4 прозрачных PNG-части (`torso`, `head`, `arm-l`, `arm-r`) с описанием пивотов/сокетов `puppet.rig.json` и иерархией `<group>` (`RigPart` / `PuppetCharacter`) с `alphaTest={0.45}` и тенями на 3D-подиуме. В `ep-01` — взмах правой руки синхронно со звуковым акцентом на кадре 90; в `ep-02` — независимое движение обеих рук и корпуса. Щелей в суставах и цветной каймы альфы нет. |
| 7 | Рендеринг полноценного видео с 3D/2.5D-сценой, звуком и общими элементами серии | Выполнено | Оба выпуска: H.264 `640×360`, 30 FPS, ровно 150 видеокадров / 5.000 с, AAC stereo 48 кГц (5.013 с), `--gl=swangle`, полное декодирование без ошибок. Измерения `ebur128` и `silencedetect`: `B1 chime` `[0.000, 0.641 с]`, `B3 cue` `[3.0005, 3.543 с]` (совпадает с кадром 90), true peak `−13.9` / `−13.5 dBFS`. Детерминированность подтверждена повторным рендером кадров 60 и 110 (`--frames=60,110 --sequence`): побайтово идентичные PNG (`caff8103...` и `6ae4bb12...`), первый кадр 3D-сцены (кадр 60) без пустых текстур. |
| 8 | Обнаружение новых скилов, команд и зависимостей из каталогов серии и выпуска | Выполнено | Через `skill` загружены `omr-series`, `omr-assets`, `omr-three` с вложенными `references/`. Через `opencode debug config` и `opencode api command.list` / `skill.list` с `x-opencode-directory` проверены оба уровня вложенности (`projects/_omr_disc_tmp/demo-series` и `.../episodes/ep-01` без вложенного `.git`): в обоих каталогах обнаружены все 8 команд (6 OMR + 2 RIS) и 16 скилов (все 13 OMR/RIS, включая `omr-series`, `omr-assets`, `omr-three` с непустым телом, плюс `remotion-best-practices`, `manim`, `manim-local`). |
| 9 | Обратная совместимость | Выполнено | Самостоятельный проект работает по прежней структуре без `series.md`/`template.md`; все 6 команд OMR сохранены; прошли все 5 существующих тестов `tests/test_audio_recipes.py`; проверены метаданные, локальные ссылки в скилах/документации и `git diff --check`. |

## Выявленные в ходе живых проверок технические нюансы (внесены в скилы)

1. **Симлинки в `--public-dir` Remotion:** при первой попытке staging через
   симлинки сборщик Remotion пропустил ссылки (`dirent.isFile() === false`) и
   вернул `404` для медиа выпуска. Заменено на реальные подкаталоги + жёсткие
   ссылки `fs.linkSync` с копированием `fs.copyFileSync` как fallback; правило
   зафиксировано в `SPEC.md`, `omr-series/references/series-layout.md` и
   `omr-render/SKILL.md`.
2. **Порядок `delayRender()` с `<ThreeCanvas>`:** вызов `delayRender()` только
   внутри `<ThreeCanvas>` или освобождение `continueRender()` до коммита React и
   отрисовки WebGL может давать пустые текстуры на первом кадре сцены и в
   `remotion still`. Вынесение предзагрузки текстур/SVG наружу `<ThreeCanvas>` с
   отпусканием `continueRender()` после коммита (через `requestAnimationFrame`)
   устранило проблему — подтверждено побайтовой проверкой кадра 60 и кадра 110
   через `remotion render --frames`. Зафиксировано в
   `omr-three/references/setup-and-rendering.md`.

## Явные ограничения проверок

- Звук проверен численно (`ffprobe`, декодирование, `ebur128`, `silencedetect`),
  но не прослушивался человеком в реальном времени.
- Движение и переходы проверены по ключевым кадрам и раскадровкам PNG, без
  интерактивного просмотра MP4 в видеоплеере и без запуска Remotion Studio GUI.
- Живой вызов внешних платных/облачных генераторов изображений, загрузка
  внешних `.glb`/`.gltf`-моделей, интерактивный многошаговый диалог `omr-series`
  в TUI, делегирование субагентам в `/omr` и повторная установка нового набора
  из 13 скилов в отдельную чистую Git-область в этом прогоне не выполнялись.
- Тестовая серия использовала только минимальные нейтральные геометрические
  ассеты; художественные направления в архитектуру OMR не встраивались.
