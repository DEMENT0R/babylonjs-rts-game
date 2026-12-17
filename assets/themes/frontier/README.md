# Модели темы «Рубеж» (Frontier)

Оригинальные низкополигональные GLB-модели, созданные для игры процедурным
скриптом Blender:

```bash
blender -b --factory-startup -P scripts/blender/build_frontier_theme.py
```

Скрипт находится в `scripts/blender/build_frontier_theme.py`, не требует
внешних ассетов и пересобирает все файлы этой папки за один запуск.

## Состав

- Юниты: `engineer.glb`, `marine.glb`, `medic.glb`, `scout.glb`, `tank.glb`,
  `artillery.glb`.
- Постройки: `hq.glb`, `power.glb`, `barracks.glb`, `factory.glb`,
  `derrick.glb`, `turret.glb`, `wall.glb`, `depot.glb`, `lab.glb`,
  `engineering.glb`, `rear.glb`.
- Декор: `rock1.glb`, `rock2.glb`, `rock3.glb`, `crystal.glb`, `crate.glb`,
  `oil.glb`.

Все модели ориентированы вперёд по `+Z` Babylon (в Blender — по `−Y`),
основанием на `y = 0`, масштаб — 1 единица = 1 игровая единица. Материалы
окрашиваются под фракцию в игре (`tint: 0.34`).

## Анимируемые узлы

Игра связывает узлы по именам:

- пехота: `armLeft`, `armRight`, `legLeft`, `legRight`, `muzzle`, `gun`,
  `wrench`, `medkit`;
- техника: `turret`, `barrelGroup`, `muzzle`, `muzzle1…`, `casingPort`,
  `wheel0…`;
- постройки: `radar`, `door`, `flag`, `beacon`, `vortex`, `orb`, `head`,
  `barrels`, `muzzle`, `pump`, `crank`, `flare`.

## Лицензия

Модели созданы для этого проекта; сторонние ассеты не используются.
