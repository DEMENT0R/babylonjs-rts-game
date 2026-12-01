// Точка входа: движок, сцена, камера и игровой цикл.

import {
  Engine,
  Scene,
  ArcRotateCamera,
  Vector3,
  Color4,
  GlowLayer,
} from './babylon.js';
import { CAMERA } from './config.js';
import { loadLang, applyStatic, t } from './i18n/index.js';
import { createMap, formatSeed, randomSeed, seedFromLocation } from './mapgen.js';
import { findMission } from './missions.js';
import { ModelFactory } from './models.js';
import { World } from './world.js';
import { Effects } from './effects.js';
import { Game } from './game.js';
import { UI } from './ui.js';
import { Input } from './input.js';
import { GamepadInput } from './gamepad.js';
import { AttractMode } from './attract.js';
import { GraphicsSettings, AudioSettings, DifficultySettings, FogSettings } from './settings.js';
import { AudioEngine } from './audio.js';

function fatal(err) {
  console.error(err);
  const overlay = document.querySelector('#overlay');
  if (overlay) overlay.classList.add('is-open');
  const card = document.querySelector('#overlayCard');
  if (card) {
    card.innerHTML = `
      <div class="overlay-top">
        <div class="eyebrow"><i></i> ${t('fatal.eyebrow')}</div>
        <h1>${t('fatal.title')}</h1>
        <p class="tagline">${t('fatal.tagline')}</p>
      </div>
      <div class="end-note">${String(err?.message ?? err)}</div>
      <div class="overlay-actions">
        <button class="btn-primary" onclick="location.reload()">${t('fatal.reload')}</button>
      </div>`;
  }
}

async function boot() {
  loadLang();
  applyStatic();
  const params = new URLSearchParams(window.location.search);
  // Лобби может попросить сразу начать партию на выбранном сиде: так ручной
  // сид применяется без второго клика «Начать операцию».
  const autostart = params.get('start') === '1';
  const requestedSeed = seedFromLocation(window.location.search);
  // Миссия задаёт карту и правила партии; её сид имеет приоритет над адресом.
  const mission = findMission(params.get('mission'));
  if (!mission) params.delete('mission');
  const mode = params.get('mode');
  const seed = mission ? mission.seed : (requestedSeed ?? randomSeed());
  const map = createMap(seed, mission?.map ?? {});

  // Сид попадает в адрес: ссылкой можно поделиться, а F5 сохранит ту же карту.
  // Служебный ?start=1 убираем, чтобы обновление страницы снова открыло лобби.
  let urlChanged = false;
  if (mission) {
    const code = formatSeed(seed);
    if (params.get('seed') !== code) {
      params.set('seed', code);
      urlChanged = true;
    }
  } else if (!params.has('seed')) {
    params.set('seed', formatSeed(seed));
    urlChanged = true;
  }
  if (mission && params.has('mode')) {
    params.delete('mode');
    urlChanged = true;
  }
  if (params.has('start') && (mission || autostart)) {
    params.delete('start');
    urlChanged = true;
  }
  if (urlChanged) {
    const query = params.toString();
    window.history.replaceState(null, '', `${window.location.pathname}?${query}${window.location.hash}`);
  }

  const canvas = document.querySelector('#scene');
  const engine = new Engine(canvas, true, {
    preserveDrawingBuffer: true,
    stencil: true,
    antialias: true,
    powerPreference: 'high-performance',
  }, false);
  engine.setHardwareScalingLevel(1);

  const scene = new Scene(engine);
  scene.clearColor = new Color4(0.015, 0.03, 0.045, 1);
  scene.autoClear = true;
  scene.skipPointerMovePicking = true;
  scene.setRenderingAutoClearDepthStencil(1, true);
  scene.fogEnabled = true;

  const playerHq = map.spawn.player.hq;
  const enemyHq = map.spawn.enemy.hq;
  const toEnemyX = enemyHq.x - playerHq.x;
  const toEnemyZ = enemyHq.z - playerHq.z;
  const toEnemyLen = Math.hypot(toEnemyX, toEnemyZ) || 1;
  const camera = new ArcRotateCamera(
    'camera',
    Math.atan2(playerHq.z - enemyHq.z, playerHq.x - enemyHq.x),
    0.93,
    CAMERA.startRadius,
    new Vector3(
      playerHq.x + (toEnemyX / toEnemyLen) * 5,
      0,
      playerHq.z + (toEnemyZ / toEnemyLen) * 5,
    ),
    scene,
  );
  camera.lowerRadiusLimit = CAMERA.minRadius;
  camera.upperRadiusLimit = CAMERA.maxRadius;
  camera.lowerBetaLimit = CAMERA.minBeta - 0.1;
  camera.upperBetaLimit = CAMERA.maxBeta + 0.1;
  camera.minZ = 0.4;
  camera.maxZ = 1400;
  camera.fov = 0.78;
  camera.inertia = 0;
  camera.panningSensibility = 0;
  camera.wheelDeltaPercentage = 0;

  const glow = new GlowLayer('glow', scene, {
    blurKernelSize: 30,
    mainTextureFixedSize: 512,
    mainTextureRatio: 0.7,
  });
  glow.intensity = 0.42;

  const factory = new ModelFactory(scene);
  // GLB-стиль грузим до первой модели: переключение в настройках после этого
  // не ждёт сеть, а игра стартует уже с выбранным источником моделей.
  await factory.preload('glb');
  const world = new World(scene, factory, map);
  if (world.sky) glow.addExcludedMesh(world.sky);
  const fx = new Effects(scene);

  const audio = new AudioEngine({ camera, map });
  fx.onCasingLand = (position) => audio.casing(position);

  const graphics = new GraphicsSettings({ engine, glow, world, factory });
  graphics.load();
  if (graphics.get('models') === 'glb' && !factory.glb.ready) {
    graphics.set('models', 'primitives');
  } else {
    graphics.apply();
  }

  const audioSettings = new AudioSettings({ audio });
  audioSettings.load();
  audioSettings.apply();

  const difficultySettings = new DifficultySettings();
  difficultySettings.load();

  const fogSettings = new FogSettings();
  fogSettings.load();

  const game = new Game({
    scene,
    camera,
    factory,
    world,
    fx,
    graphics,
    audio,
    audioSettings,
    difficulty: difficultySettings.get(),
    difficultySettings,
    fog: fogSettings.get(),
    fogSettings,
    mission,
  });
  graphics.onChange = (values) => {
    if (values.models !== game.modelStyle) game.setModelStyle(values.models);
  };
  const ui = new UI(game);
  const input = new Input(game);
  const gamepad = new GamepadInput(input);
  input.gamepad = gamepad;

  // Пока партия не началась, за меню идёт демонстрационный бой: его ведёт
  // отдельный режим, а обычная симуляция остаётся выключенной.
  const attract = new AttractMode(game);
  if (!mission && !autostart) attract.start();

  if (mission) ui.showBriefing(mission);
  else if (mode === 'campaign' || mode === 'trial') ui.showMissions(mode);
  else if (autostart) ui.startGame();

  const resize = () => engine.resize();
  window.addEventListener('resize', resize);

  let last = performance.now();
  engine.runRenderLoop(() => {
    const now = performance.now();
    const dt = Math.min(0.1, Math.max(0, (now - last) / 1000));
    last = now;

    // Геймпад работает и в меню: стики не должны ждать начала партии.
    gamepad.update(dt);
    // Витрина сама останавливается, когда начинается настоящая партия.
    attract.update(dt);
    if (game.started && !game.paused && !game.over) game.update(dt);
    // Пока камера летает в витрине, игровое управление не должно её перебивать.
    if (!attract.active) input.update(dt);
    audio.setPaused(!game.started || game.paused || Boolean(game.over));
    audio.update(dt);
    ui.tick(dt);
    scene.render();

    if (!window.__READY__) window.__READY__ = true;
  });

  // Отладочные инструменты доступны только с ?debug и не мешают обычной игре.
  if (new URLSearchParams(window.location.search).has('debug')) {
    window.__GAME__ = { engine, scene, camera, game, ui, input, gamepad, world, map, fx, factory, graphics, audio, audioSettings, difficultySettings, fogSettings, attract };
    window.game = game;
    window.__ATTRACT__ = attract;
    window.__MAP__ = map;
    window.__advance = (seconds = 1) => {
      const wasPaused = game.paused;
      game.paused = false;
      const steps = Math.min(600, Math.round(seconds * 30));
      for (let i = 0; i < steps; i++) game.update(1 / 30);
      game.paused = wasPaused;
      ui.tick(1);
    };
    window.__spawn = (type, x, z, faction = 'player') => game.spawnUnit(faction, type, x, z);
    window.__build = (type, x, z) => game.tryBuild(type, x, z);
    window.__select = (predicate = 'player') => {
      if (predicate === 'hq') game.selectOnly(game.playerBuildings().filter((b) => b.type === 'hq'));
      else game.selectOnly(game.playerUnits());
    };
  }
}

boot().catch(fatal);

