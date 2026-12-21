# Установка, совместимость версий, GL-бэкенды и рендеринг

Читай это руководство до установки Three.js-зависимостей и перед рендером
любой 3D/2.5D-сцены в Remotion.

## 1. Совместимость пакетов и установка

Устанавливай пакеты только на этапе производства (или при явной настройке
общего окружения серии), локально в проекте либо в корне серии, с точными
версиями и lock-файлом:

- **`@remotion/three`** обязан иметь **ровно ту же версию**, что `remotion` и
  `@remotion/cli` (например, все `4.0.536`).
- **React ↔ `@react-three/fiber`:**
  - при `react` `19.x` (`>=19 <19.4`) используй `@react-three/fiber` **`9.x`**
    (и при необходимости `@react-three/drei` `10.x`);
  - при `react` `18.x` используй `@react-three/fiber` **`8.x`**
    (и `@react-three/drei` `9.x`).
  Несовпадение мажорной версии React и R3F приводит к падению рендерера на этапе
  исполнения (`ReactCurrentOwner` / reconciler mismatch).
- Базовый набор пакетов: `three`, `@react-three/fiber`, `@remotion/three`,
  `@types/three` (плюс `@react-three/drei` только если реально нужны его хелперы
  вроде `useGLTF`/`Environment` — не ставь лишнего без нужды).
- Проверяй фактическую совместимость `peerDependencies` (`npm view ... peerDependencies`)
  для выбранных версий перед установкой.

## 2. GL-бэкенд и аппаратное ускорение

В Remotion 4.x стандартный Chromium-бэкенд (`null`) часто **не рендерит WebGL /
Three.js** (даёт чёрный кадр или ошибку контекста). Официальная рекомендация
Remotion — явно задавать OpenGL-бэкенд:

- В `remotion.config.ts` (для CLI `render`, `still`, `studio`):
  ```ts
  import { Config } from '@remotion/cli/config';

  Config.setChromiumOpenGlRenderer('angle');
  ```
- При вызове Node API (`renderMedia`, `renderStill`, `getCompositions`) конфиг
  CLI не применяется автоматически — передавай явно:
  `chromiumOptions: { gl: 'angle' }` (или выбранный бэкенд).
- **Выбор бэкенда по среде:**
  - десктоп с GPU: `--gl=angle` (на Linux с GPU часто нужен `--gl=angle-egl`
    и/или `--chrome-mode=chrome-for-testing`);
  - headless-сервер / Linux без GPU / CI: `--gl=swangle` (SwiftShader поверх
    ANGLE; рендерит стабильно на CPU, хотя медленнее GPU).
- **Важное предупреждение из документации Remotion:** у `angle` встречаются
  утечки памяти на длинных рендерах. Для длинных роликов ограничивай
  `--concurrency` (например, `1` или `2`), а при росте памяти разбивай рендер
  на диапазоны `--frames` или проверяй `--gl=swangle`.
- Всегда проверяй выбранный `--gl` на коротком `remotion still` до полного
  рендера MP4 и записывай фактический рабочий флаг в `renders/verification.md`.

## 3. Загрузка текстур, SVG и 3D-моделей (`delayRender`)

Remotion захватывает кадр, как только не осталось активных `delayRender()`.
Если текстура, SVG или `.glb` грузится асинхронно без удержания рендера,
первые кадры окажутся пустыми, чёрными или с белыми прямоугольниками.

- Загружай медиа через `staticFile(...)` (в серии — через staged `renders/public/`
  и `staticFile("shared/...")` / `staticFile("...")`, см. `omr-series`).
- **Критично: вызывай `delayRender()` СНАРУЖИ `<ThreeCanvas>`!** `<ThreeCanvas>`
  создаёт внутренний React Three Fiber root асинхронно после монтирования DOM.
  Если вызывать `delayRender()` только внутри `<ThreeCanvas>` или отпускать
  `continueRender(handle)` в том же тике до коммита React и отрисовки WebGL,
  первый кадр `<Sequence>` или `remotion still` захватит пустой холст без текстур.
  Предзагружай текстуры (`THREE.TextureLoader`), SVG (`SVGLoader`) и модели
  в родительском компоненте-обёртке Remotion, отпускай `continueRender(handle)`
  в `useEffect` после коммита состояния (через 1–2 `requestAnimationFrame`), и
  передавай готовые `THREE.Texture`/данные внутрь `<ThreeCanvas>` пропсами:
  ```tsx
  export function useLoadedTexture(src: string): THREE.Texture | null {
    const [texture, setTexture] = useState<THREE.Texture | null>(null);
    const [handle] = useState(() => delayRender(`Loading texture ${src}`));

    useEffect(() => {
      let active = true;
      let loaded: THREE.Texture | null = null;
      new THREE.TextureLoader().load(
        src,
        (tex) => {
          if (!active) { tex.dispose(); return; }
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.needsUpdate = true;
          loaded = tex;
          setTexture(tex);
        },
        undefined,
        (err) => active && cancelRender(err instanceof Error ? err : new Error(String(err))),
      );
      return () => { active = false; loaded?.dispose(); };
    }, [src]);

    useEffect(() => {
      if (!texture) return;
      let a = 0, b = 0;
      a = requestAnimationFrame(() => { b = requestAnimationFrame(() => continueRender(handle)); });
      return () => { cancelAnimationFrame(a); cancelAnimationFrame(b); };
    }, [handle, texture]);

    return texture;
  }
  ```
- Обязательно освобождай созданные вручную `THREE.Texture`, `BufferGeometry` и
  `Material` (`.dispose()` при размонтировании), чтобы не течь по памяти GPU
  между кадрами и сценами.
- Для `<ThreeCanvas>` задавай явные `width`, `height`, нужную `camera` и
  `shadows` (если тени используются), а также `gl={{ antialias: true, preserveDrawingBuffer: false }}`
  (проверь совместимость на целевом бэкенде).

## 4. Предпросмотр и отладка

- В `remotion studio` и при отладке проверяй кадры в произвольном порядке
  (например, кадр 0 → середина → конец → обратно кадр 0): если состояние
  меняется при возврате назад — есть скрытая недетерминированность.
- Для надёжного визуального контроля и проверки детерминированности WebGL-кадров
  используй выборку кадров через `remotion render --frames`:
  `npx remotion render ... out/frames --frames=0,15,30,45 --sequence --image-format=png --gl=...`
  и просматривай полученные PNG (на ряде сборок Chromium/R3F `remotion render --frames`
  надежнее захватывает текстуры в WebGL, чем `remotion still`).
