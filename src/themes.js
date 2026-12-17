// Темы (скины) моделей.
//
// Тема — это набор 3D-объектов: для каждого типа юнита или постройки можно
// указать GLB-файл, а всё, что не указано, берётся из классических
// процедурных моделей. Поэтому тема может заменять только часть объектов
// или собираться из готовых моделей и новых.
//
// Вид темы:
//   {
//     id: 'frontier',
//     kind: 'glb' | 'procedural',
//     dir: 'assets/themes/frontier/',   // папка GLB-файлов
//     tint: 0.35,                       // доля окраски фракции (0..1)
//     models: { marine: { file: 'marine.glb', scale: 1, native: true }, ... },
//     decor: { rock: { files: ['rock1.glb', ...] }, ... }, // необязательно
//   }
//
// `native: true` означает, что GLB уже содержит узлы для анимации
// (armLeft, turret, barrelGroup, muzzle, radar, door и т.п.).
// `extraFiles` перечисляет файлы, которые не привязаны к типу напрямую
// (например, отдельная модель радара для старой GLB-темы).

export const DEFAULT_THEME = 'primitives';

// CC0 GLB-модели из библиотеки 3D Valley (см. assets/models/README.md).
const VALLEY_MODELS = {
  engineer: { file: 'astronautB.glb', scale: 3.0, infantry: true, rifle: true, wrench: true },
  marine: { file: 'astronautA.glb', scale: 3.1, infantry: true, rifle: true },
  medic: { file: 'astronautB.glb', scale: 3.0, infantry: true, medkit: true },
  scout: { file: 'speederA.glb', scale: 1.3, needle: true },
  tank: { file: 'tank.glb', scale: 3.0, turret: true },
  artillery: { file: 'turretCannon.glb', scale: 3.0, artillery: true },

  hq: { file: 'baseLarge.glb', scale: 1.45, radar: true },
  power: { file: 'solar.glb', scale: 1.9, vortex: true },
  barracks: { file: 'houseLong.glb', enemyFile: 'basemodE.glb', scale: 0.9, door: true },
  factory: { file: 'dome.glb', scale: 1.1 },
  derrick: { file: 'drill.glb', scale: 3.4, derrick: true },
  turret: { file: 'turretSingle.glb', scale: 5.0, defense: true },
  wall: { file: 'wall.glb', scale: 3.0 },
  depot: { file: 'dome.glb', enemyFile: 'cargodepot.glb', scale: 0.62, beacon: true },
  lab: { file: 'houseCyl.glb', scale: 1.25, radar: true },
  engineering: { file: 'houseLong.glb', scale: 1.0, radar: true },
  rear: { file: 'houseCyl.glb', scale: 1.1, radar: true },
};

const FRONTIER_MODEL = (file) => ({ file, scale: 1, native: true });

// Низкополигональные модели «Рубежа» из Blender (scripts/blender).
const FRONTIER_MODELS = {
  engineer: FRONTIER_MODEL('engineer.glb'),
  marine: FRONTIER_MODEL('marine.glb'),
  medic: FRONTIER_MODEL('medic.glb'),
  scout: FRONTIER_MODEL('scout.glb'),
  tank: FRONTIER_MODEL('tank.glb'),
  artillery: FRONTIER_MODEL('artillery.glb'),

  hq: FRONTIER_MODEL('hq.glb'),
  power: FRONTIER_MODEL('power.glb'),
  barracks: FRONTIER_MODEL('barracks.glb'),
  factory: FRONTIER_MODEL('factory.glb'),
  derrick: FRONTIER_MODEL('derrick.glb'),
  turret: FRONTIER_MODEL('turret.glb'),
  wall: FRONTIER_MODEL('wall.glb'),
  depot: FRONTIER_MODEL('depot.glb'),
  lab: FRONTIER_MODEL('lab.glb'),
  engineering: FRONTIER_MODEL('engineering.glb'),
  rear: FRONTIER_MODEL('rear.glb'),
};

export const THEMES = [
  {
    id: 'primitives',
    kind: 'procedural',
    models: {},
  },
  {
    id: 'glb',
    kind: 'glb',
    dir: 'assets/models/',
    tint: 0.48,
    models: VALLEY_MODELS,
    extraFiles: ['radar.glb'],
  },
  {
    id: 'frontier',
    kind: 'glb',
    dir: 'assets/themes/frontier/',
    tint: 0.34,
    models: FRONTIER_MODELS,
    decor: {
      rock: { files: ['rock1.glb', 'rock2.glb', 'rock3.glb'], scale: 1 },
      crystal: { file: 'crystal.glb', scale: 1 },
      crate: { file: 'crate.glb', scale: 1 },
      oil: { file: 'oil.glb', scale: 1 },
    },
  },
];

export function getTheme(id) {
  return THEMES.find((theme) => theme.id === id) ?? null;
}

export function themeIds() {
  return THEMES.map((theme) => theme.id);
}
