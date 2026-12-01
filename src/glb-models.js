// CC0 GLB-модели для альтернативного стиля графики.
//
// Все файлы лежат в assets/models и скачаны с 3D Valley (CC0 1.0).
// Модели приводятся к игровым размерам, получают фракционную подсветку и
// недостающие анимируемые части: дула, башни, радары, маяки и двери.

import {
  B,
  MeshBuilder,
  TransformNode,
  Color3,
  Vector3,
} from './babylon.js';
import { FACTIONS, UNITS } from './config.js';

const MODEL_DIR = 'assets/models/';

// Масштабы подобраны под height/radius из config.js. Источник — метрические
// GLB с origin у основания, поэтому остаётся только выровнять bbox по земле.
const SPECS = {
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

const FACTION_TINT = 0.48;

function finiteBox(box) {
  return Number.isFinite(box.min.x) && Number.isFinite(box.max.y);
}

export class GlbModels {
  constructor(factory) {
    this.factory = factory;
    this.scene = factory.scene;
    this.containers = new Map();
    this.templates = new Map();
    this.ready = false;
    this.error = null;
  }

  /** Загружает все уникальные GLB. Повторный вызов безопасен. */
  async preload() {
    if (this.ready) return true;
    if (this.loading) return this.loading;
    const files = [...new Set([
      ...Object.values(SPECS).flatMap((spec) => [spec.file, spec.enemyFile].filter(Boolean)),
      'radar.glb',
    ])];
    this.loading = (async () => {
      const missing = [];
      await Promise.all(files.map(async (file) => {
        try {
          const container = await B.SceneLoader.LoadAssetContainerAsync(
            MODEL_DIR,
            file,
            this.scene,
            undefined,
            undefined,
            '.glb',
          );
          container.removeAllFromScene?.();
          this.containers.set(file, container);
        } catch (err) {
          missing.push(file);
          console.warn(`[models] GLB ${file} не загрузился:`, err?.message ?? err);
        }
      }));
      this.ready = this.containers.size > 0;
      this.error = missing.length ? `Не загрузились: ${missing.join(', ')}` : null;
      this.loading = null;
      return this.ready;
    })();
    return this.loading;
  }

  /** Готовый шаблон модели для типа и фракции или null. */
  template(type, faction) {
    const spec = SPECS[type];
    if (!spec) return null;
    const key = `${type}:${faction}`;
    const cached = this.templates.get(key);
    if (cached) return cached;

    const file = faction === 'enemy' && spec.enemyFile ? spec.enemyFile : spec.file;
    const container = this.containers.get(file);
    if (!container) return null;

    const built = this.build(type, spec, faction, container);
    if (built) this.templates.set(key, built);
    return built;
  }

  build(type, spec, faction, container) {
    const root = new TransformNode(`glb_${type}_${faction}`, this.scene);
    const body = this.instantiate(container, faction, `body_${type}_${faction}`);
    if (!body) {
      root.dispose();
      return null;
    }
    body.root.parent = root;
    const dims = this.ground(body, spec.scale);

    const parts = {};

    if (spec.infantry) {
      this.infantryParts(body, parts, faction);
    } else if (spec.turret) {
      this.turretParts(root, parts, faction, dims);
    } else if (spec.artillery) {
      this.artilleryParts(root, body, parts, faction);
    } else if (spec.defense) {
      this.defenseParts(root, body, parts, faction);
    }

    if (spec.rifle || spec.wrench || spec.medkit) {
      this.infantryAccessories(body, parts, faction, spec);
    }

    if (spec.door) this.doorParts(root, parts, faction, dims);
    if (spec.beacon) this.beaconParts(root, parts, faction, dims);
    if (spec.vortex) this.vortexParts(root, parts, faction, dims);
    if (spec.derrick) this.derrickParts(root, parts, faction, dims);
    if (spec.needle) this.needleParts(root, parts, faction, dims);
    this.factionMark(root, faction, dims, type);

    let height = dims.height;
    if (spec.radar) {
      const radar = this.radarParts(root, parts, faction, dims);
      if (radar) height = Math.max(height, radar.top);
    }
    if (spec.turret || spec.artillery) height = Math.max(height, dims.height + 1.05);
    if (spec.derrick) height = Math.max(height, dims.height + 0.6);

    // У GLB уже своя иерархия и материалы: склейка статичных мешей сломала бы
    // масштаб/позиционирование. Клонирование оставляем как есть.
    return { root, parts, height, skipOptimize: true };
  }

  instantiate(container, faction, name) {
    const entries = container.instantiateModelsToScene(undefined, true);
    const root = new TransformNode(name, this.scene);
    for (const node of entries.rootNodes) node.parent = root;
    const meshes = root.getChildMeshes(false).filter((mesh) => mesh.getTotalVertices?.() > 0);
    if (!meshes.length) {
      root.dispose();
      return null;
    }
    this.tint(meshes, faction);
    const box = this.bounds(meshes);
    if (!finiteBox(box)) {
      root.dispose();
      return null;
    }
    return { root, meshes, box };
  }

  /** Центрирует модель по X/Z и ставит основанием на y=0. */
  ground(model, scale) {
    const { root, box } = model;
    const cx = (box.min.x + box.max.x) / 2;
    const cz = (box.min.z + box.max.z) / 2;
    root.scaling.setAll(scale);
    root.position.set(-cx * scale, -box.min.y * scale, -cz * scale);
    return {
      width: (box.max.x - box.min.x) * scale,
      height: (box.max.y - box.min.y) * scale,
      depth: (box.max.z - box.min.z) * scale,
    };
  }

  bounds(meshes) {
    const min = new Vector3(Infinity, Infinity, Infinity);
    const max = new Vector3(-Infinity, -Infinity, -Infinity);
    for (const mesh of meshes) {
      mesh.computeWorldMatrix(true);
      const bb = mesh.getBoundingInfo?.()?.boundingBox;
      if (!bb) continue;
      min.x = Math.min(min.x, bb.minimumWorld.x);
      min.y = Math.min(min.y, bb.minimumWorld.y);
      min.z = Math.min(min.z, bb.minimumWorld.z);
      max.x = Math.max(max.x, bb.maximumWorld.x);
      max.y = Math.max(max.y, bb.maximumWorld.y);
      max.z = Math.max(max.z, bb.maximumWorld.z);
    }
    return { min, max };
  }

  /** Ищет узел по имени, игнорируя префикс «Clone of » от instantiate. */
  findNode(root, name) {
    const target = name.toLowerCase();
    return root.getDescendants(false).find((node) => {
      const nodeName = String(node.name ?? '').replace(/^Clone of /i, '').toLowerCase();
      return nodeName === target;
    });
  }

  /** Подкрашивает материалы под фракцию, не разрушая текстуры. */
  tint(meshes, faction) {
    const color = Color3.FromHexString(FACTIONS[faction]?.primary ?? '#808080');
    const cache = new Map();
    for (const mesh of meshes) {
      const material = mesh.material;
      if (!material) continue;
      if (!cache.has(material.uniqueId)) {
        let tinted = material;
        try {
          tinted = material.clone(`${material.name}_${faction}`) ?? material;
          if (tinted.albedoColor) {
            tinted.albedoColor = Color3.Lerp(tinted.albedoColor, color, FACTION_TINT);
          } else if (tinted.diffuseColor) {
            tinted.diffuseColor = Color3.Lerp(tinted.diffuseColor, color, FACTION_TINT);
          }
        } catch {
          tinted = material;
        }
        cache.set(material.uniqueId, tinted);
      }
      mesh.material = cache.get(material.uniqueId);
    }
  }

  infantryParts(body, parts, faction) {
    const armL = this.findNode(body.root, 'armLeft');
    const armR = this.findNode(body.root, 'armRight');
    const legL = this.findNode(body.root, 'legLeft');
    const legR = this.findNode(body.root, 'legRight');
    if (armL && armR) parts.arms = [armL, armR];
    if (legL && legR) parts.hips = [legL, legR];
    if (armR) {
      const muzzle = new TransformNode(`muzzle_${faction}`, this.scene);
      muzzle.parent = armR;
      muzzle.position.set(0.02, -0.19, 0.2);
      parts.muzzle = muzzle;
      parts.casingPort = muzzle;
    }
  }

  infantryAccessories(body, parts, faction, spec) {
    const [armL, armR] = parts.arms ?? [];
    if (!armL && !armR) return;
    const metal = this.factory.factionMat(faction, 'steel');
    const dark = this.factory.factionMat(faction, 'dark');
    const accent = this.factory.factionMat(faction, 'accent');

    if (spec.rifle && armR) {
      const gun = MeshBuilder.CreateBox('glb_rifle', {
        width: 0.05,
        height: 0.06,
        depth: 0.34,
      }, this.scene);
      gun.parent = armR;
      gun.position.set(0.02, -0.19, 0.15);
      gun.material = dark;
      gun.isPickable = false;
      gun.receiveShadows = false;
      if (parts.muzzle) parts.muzzle.position.set(0.02, -0.19, 0.32);
    }
    if (spec.wrench && armR) {
      const wrench = MeshBuilder.CreateBox('glb_wrench', {
        width: 0.035,
        height: 0.2,
        depth: 0.035,
      }, this.scene);
      wrench.parent = armR;
      wrench.position.set(0.02, -0.3, 0.1);
      wrench.rotation.x = -0.5;
      wrench.material = metal;
      wrench.isPickable = false;
      wrench.receiveShadows = false;
      parts.wrench = wrench;
    }
    if (spec.medkit && armL) {
      const kit = MeshBuilder.CreateBox('glb_medkit', {
        width: 0.16,
        height: 0.11,
        depth: 0.07,
      }, this.scene);
      kit.parent = armL;
      kit.position.set(-0.06, -0.2, 0.08);
      kit.material = accent;
      kit.isPickable = false;
      kit.receiveShadows = false;
      parts.medkit = kit;
    }
  }

  turretParts(root, parts, faction, dims) {
    const panel = this.factory.factionMat(faction, 'panel');
    const steel = this.factory.factionMat(faction, 'steel');
    const accent = this.factory.factionMat(faction, 'accent');
    const turret = new TransformNode('turret', this.scene);
    turret.parent = root;
    turret.position.y = dims.height * 0.7;

    const base = MeshBuilder.CreateCylinder('glb_turret_base', {
      diameter: Math.max(0.9, Math.min(1.8, dims.width * 0.55)),
      height: 0.35,
      tessellation: 8,
    }, this.scene);
    base.parent = turret;
    base.position.y = 0.17;
    base.material = panel;

    const barrelGroup = new TransformNode('barrelGroup', this.scene);
    barrelGroup.parent = turret;
    barrelGroup.position.set(0, 0.32, 0.45);

    const barrel = MeshBuilder.CreateCylinder('glb_barrel', {
      diameter: 0.22,
      height: 1.45,
      tessellation: 8,
    }, this.scene);
    barrel.parent = barrelGroup;
    barrel.rotation.x = Math.PI / 2;
    barrel.position.z = 0.62;
    barrel.material = steel;

    const muzzle = new TransformNode('muzzle', this.scene);
    muzzle.parent = barrelGroup;
    muzzle.position.z = 1.35;
    const tip = MeshBuilder.CreateCylinder('glb_muzzle_tip', {
      diameter: 0.3,
      height: 0.14,
      tessellation: 8,
    }, this.scene);
    tip.parent = muzzle;
    tip.rotation.x = Math.PI / 2;
    tip.material = accent;

    parts.turret = turret;
    parts.barrelGroup = barrelGroup;
    parts.muzzle = muzzle;
  }

  artilleryParts(root, body, parts, faction) {
    const top = this.findNode(body.root, 'Turret_Cannon_Top');
    const pod = new TransformNode('barrelGroup', this.scene);
    pod.parent = top ?? root;
    pod.position.set(0, 0.24, 0.2);

    const dark = this.factory.factionMat(faction, 'dark');
    const accent = this.factory.factionMat(faction, 'accent');
    const rack = MeshBuilder.CreateBox('glb_rocket_rack', {
      width: 0.62,
      height: 0.34,
      depth: 0.42,
    }, this.scene);
    rack.parent = pod;
    rack.position.y = 0.14;
    rack.material = dark;

    for (let i = 0; i < 3; i++) {
      const tube = MeshBuilder.CreateCylinder(`glb_rocket_${i}`, {
        diameter: 0.12,
        height: 0.55,
        tessellation: 6,
      }, this.scene);
      tube.parent = pod;
      tube.rotation.x = Math.PI / 2;
      tube.position.set((i - 1) * 0.18, 0.2, 0.15);
      tube.material = accent;
    }

    const muzzle = new TransformNode('muzzle', this.scene);
    muzzle.parent = pod;
    muzzle.position.set(0, 0.22, 0.45);
    parts.turret = top ?? root;
    parts.barrelGroup = pod;
    parts.muzzle = muzzle;
    parts.wheels = [];
  }

  defenseParts(root, body, parts, faction) {
    const head = this.findNode(body.root, 'turret');
    const accent = this.factory.factionMat(faction, 'accent');
    const muzzle = new TransformNode('muzzle', this.scene);
    muzzle.parent = head ?? root;
    muzzle.position.set(0, 0.55, 0.42);
    const tip = MeshBuilder.CreateCylinder('glb_turret_tip', {
      diameter: 0.18,
      height: 0.48,
      tessellation: 6,
    }, this.scene);
    tip.parent = muzzle;
    tip.rotation.x = Math.PI / 2;
    tip.material = accent;
    if (head) {
      parts.head = head;
      parts.turret = head;
    }
    parts.muzzle = muzzle;
  }

  /** Небольшая эмблема фракции: силуэт читается даже без выделения. */
  factionMark(root, faction, dims, type) {
    const accent = this.factory.factionMat(faction, 'accent');
    const building = Boolean(UNITS[type] === undefined);
    const width = building
      ? Math.max(1.0, Math.min(3.0, dims.width * 0.3))
      : Math.max(0.18, Math.min(0.5, dims.width * 0.16));
    const mark = MeshBuilder.CreateBox(`faction_mark_${faction}`, {
      width,
      height: building ? 0.14 : 0.09,
      depth: 0.07,
    }, this.scene);
    mark.parent = root;
    mark.position.set(
      0,
      building ? Math.max(0.8, dims.height * 0.48) : dims.height * 0.78,
      building ? dims.depth * 0.5 + 0.04 : -dims.depth * 0.5,
    );
    mark.material = accent;
    mark.isPickable = false;
    mark.receiveShadows = false;
  }

  doorParts(root, parts, faction, dims) {
    const width = Math.max(1.2, Math.min(2.4, dims.width * 0.35));
    const height = Math.max(1.1, Math.min(2.3, dims.height * 0.42));
    const door = MeshBuilder.CreateBox('glb_door', {
      width,
      height,
      depth: 0.12,
    }, this.scene);
    door.parent = root;
    door.position.set(0, height / 2 + 0.05, dims.depth / 2 + 0.04);
    door.material = this.factory.factionMat(faction, 'panel');
    parts.door = door;
    parts.doorBaseY = door.position.y;
  }

  beaconParts(root, parts, faction, dims) {
    const beacon = MeshBuilder.CreateSphere('glb_beacon', {
      diameter: 0.32,
      segments: 8,
    }, this.scene);
    beacon.parent = root;
    beacon.position.y = dims.height * 0.92;
    beacon.material = this.factory.factionMat(faction, 'accent');
    parts.beacon = beacon;
  }

  vortexParts(root, parts, faction, dims) {
    const vortex = MeshBuilder.CreateTorus('glb_vortex', {
      diameter: Math.max(2.5, dims.width * 0.6),
      thickness: 0.09,
      tessellation: 24,
    }, this.scene);
    vortex.parent = root;
    vortex.position.y = dims.height * 0.78;
    vortex.material = this.factory.factionMat(faction, 'accent');
    parts.vortex = vortex;
  }

  derrickParts(root, parts, faction, dims) {
    const dark = this.factory.factionMat(faction, 'dark');
    const accent = this.factory.factionMat(faction, 'accent');
    const pump = MeshBuilder.CreateBox('glb_pump', {
      width: 1.1,
      height: 0.28,
      depth: 0.3,
    }, this.scene);
    pump.parent = root;
    pump.position.set(0, dims.height * 0.35, dims.depth * 0.28);
    pump.material = dark;
    parts.pump = pump;
    parts.pumpBase = -0.13;

    const crank = MeshBuilder.CreateCylinder('glb_crank', {
      diameter: 0.18,
      height: 1.3,
      tessellation: 6,
    }, this.scene);
    crank.parent = root;
    crank.position.set(dims.width * 0.32, 0.7, -dims.depth * 0.18);
    crank.material = dark;
    parts.crank = crank;

    const flare = MeshBuilder.CreateCylinder('glb_flare', {
      diameter: 0.16,
      height: 1.1,
      tessellation: 6,
    }, this.scene);
    flare.parent = root;
    flare.position.set(dims.width * 0.3, dims.height * 0.78, -dims.depth * 0.2);
    flare.material = accent;
    parts.flare = flare;
  }

  needleParts(root, parts, faction, dims) {
    const muzzle = new TransformNode('muzzle', this.scene);
    muzzle.parent = root;
    muzzle.position.set(0, dims.height * 0.55, dims.depth * 0.48);
    parts.muzzle = muzzle;
    parts.wheels = [];
    parts.muzzles = [];
  }

  radarParts(root, parts, faction, dims) {
    const container = this.containers.get('radar.glb');
    if (!container) return null;
    const radar = this.instantiate(container, faction, `radar_${faction}`);
    if (!radar) return null;
    radar.root.parent = root;
    const rd = this.ground(radar, 0.8);
    radar.root.position.y += dims.height * 0.82;
    parts.radar = radar.root;
    return { root: radar.root, top: radar.root.position.y + rd.height };
  }
}
