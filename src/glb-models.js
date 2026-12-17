// GLB-провайдер темы: загружает модели темы, приводит их к игровым размерам,
// окрашивает под фракцию и связывает анимируемые узлы.
//
// Для старой GLB-темы (3D Valley) недостающие детали достраиваются
// процедурно по флагам спецификации (infantry, turret, radar, ...).
// Для нативных тем (native: true) все узлы уже есть в GLB: armLeft/armRight,
// legLeft/legRight, muzzle/muzzle1…, turret, barrelGroup, barrels, head,
// radar, door, flag, beacon, vortex, orb, pump, crank, flare, wheels и т.п.

import {
  B,
  MeshBuilder,
  TransformNode,
  Color3,
  Vector3,
  Quaternion,
  Mesh,
} from './babylon.js';
import { FACTIONS, UNITS } from './config.js';

function finiteBox(box) {
  return Number.isFinite(box.min.x) && Number.isFinite(box.max.y);
}

function cleanName(node) {
  return String(node?.name ?? '').replace(/^Clone of /i, '').toLowerCase();
}

export class GlbModels {
  constructor(factory, theme) {
    this.factory = factory;
    this.theme = theme;
    this.scene = factory.scene;
    this.containers = new Map();
    this.templates = new Map();
    this.decorTemplates = new Map();
    this.decorSeq = 0;
    this.ready = false;
    this.error = null;
  }

  /** Загружает все уникальные GLB темы. Повторный вызов безопасен. */
  async preload() {
    if (this.ready) return true;
    if (this.loading) return this.loading;
    const models = Object.values(this.theme.models ?? {});
    const decor = Object.values(this.theme.decor ?? {});
    const files = [...new Set([
      ...models.flatMap((spec) => [spec.file, spec.enemyFile].filter(Boolean)),
      ...decor.flatMap((spec) => spec.files ?? [spec.file].filter(Boolean)),
      ...(this.theme.extraFiles ?? []),
    ])];
    this.loading = (async () => {
      const missing = [];
      await Promise.all(files.map(async (file) => {
        try {
          const container = await B.SceneLoader.LoadAssetContainerAsync(
            this.theme.dir,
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
          console.warn(`[models] GLB ${this.theme.dir}${file} не загрузился:`, err?.message ?? err);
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
    const spec = this.theme.models?.[type];
    if (!spec?.file) return null;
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
    const dims = this.ground(body, spec.scale ?? 1, !spec.native);
    const parts = {};

    if (spec.native) {
      this.nativeParts(root, body, parts, faction, dims, type);
      this.optimizeNative(root, parts);
      return { root, parts, height: dims.height, skipOptimize: true };
    }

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

  /**
   * glTF-загрузчик хранит поворот узлов в rotationQuaternion, а игровая
   * анимация вращает узлы через Euler-свойства rotation.x/y/z. Переводим
   * узел в Euler-режим, сохранив исходную ориентацию из кватерниона.
   */
  enableEuler(node) {
    if (!node || !node.rotationQuaternion) return node;
    node.rotation.copyFrom(node.rotationQuaternion.toEulerAngles());
    node.rotationQuaternion = null;
    return node;
  }

  /**
   * Связывает узлы нативной GLB-модели с частями, которые анимирует движок.
   * Имена узлов в Blender и glTF регистронезависимы для поиска.
   */
  nativeParts(root, body, parts, faction, dims, type) {
    const nodes = body.root.getDescendants(false);
    const byName = new Map();
    for (const node of nodes) {
      const name = cleanName(node);
      if (name && !byName.has(name)) byName.set(name, node);
    }
    const node = (name) => byName.get(name.toLowerCase()) ?? null;

    const arms = [this.enableEuler(node('armLeft')), this.enableEuler(node('armRight'))];
    if (arms[0] && arms[1]) parts.arms = arms;
    const legs = [this.enableEuler(node('legLeft')), this.enableEuler(node('legRight'))];
    if (legs[0] && legs[1]) parts.hips = legs;

    const muzzle = node('muzzle');
    if (muzzle) parts.muzzle = muzzle;
    const numbered = nodes
      .map((n) => ({ n, m: /^muzzle(\d+)$/i.exec(cleanName(n)) }))
      .filter((item) => item.m)
      .sort((a, b) => Number(a.m[1]) - Number(b.m[1]))
      .map((item) => item.n);
    if (numbered.length) parts.muzzles = numbered;

    const casingPort = node('casingPort');
    if (casingPort) parts.casingPort = casingPort;

    const turret = this.enableEuler(node('turret'));
    if (turret) parts.turret = turret;
    const head = this.enableEuler(node('head'));
    if (head && type === 'turret') {
      parts.head = head;
      if (!parts.turret) parts.turret = head;
    }
    const barrelGroup = this.enableEuler(node('barrelGroup'));
    if (barrelGroup) {
      parts.barrelGroup = barrelGroup;
      parts.barrelBaseZ = barrelGroup.position.z;
    }
    const barrels = this.enableEuler(node('barrels'));
    if (barrels) {
      parts.barrels = barrels;
      parts.barrelBaseZ = barrels.position.z;
      if (parts.muzzle) parts.muzzleBaseZ = parts.muzzle.position.z;
    }

    const gun = node('gun');
    if (gun) {
      parts.gun = gun;
      parts.gunBaseZ = gun.position.z;
    }
    for (const key of ['wrench', 'medkit']) {
      const part = this.enableEuler(node(key));
      if (part) parts[key] = part;
    }
    const toolbox = node('toolbox');
    if (toolbox) parts.toolbox = toolbox;

    const radar = this.enableEuler(node('radar'));
    if (radar) parts.radar = radar;
    const door = node('door');
    if (door) {
      parts.door = door;
      parts.doorBaseY = door.position.y;
    }
    const flag = this.enableEuler(node('flag'));
    if (flag) parts.flag = flag;
    const beacon = node('beacon');
    if (beacon) parts.beacon = beacon;
    const vortex = this.enableEuler(node('vortex'));
    if (vortex) parts.vortex = vortex;
    const orb = node('orb');
    if (orb) parts.orb = orb;
    const pump = this.enableEuler(node('pump'));
    if (pump) {
      parts.pump = pump;
      parts.pumpBase = pump.rotation.z;
    }
    const crank = this.enableEuler(node('crank'));
    if (crank) parts.crank = crank;
    const flare = node('flare');
    if (flare) parts.flare = flare;

    // Колёса нативной модели лежат в локальных осях: ось цилиндра — X,
    // поэтому крутятся вокруг rotation.x, а не вокруг rotation.y. Втулки и
    // спицы — дочерние узлы колеса и вращаются вместе с ним.
    const wheels = nodes
      .filter((n) => /^wheel\d+$/i.test(cleanName(n)) && n.getTotalVertices?.() > 0)
      .map((n) => this.enableEuler(n));
    if (wheels.length) {
      parts.wheels = wheels;
      parts.wheelAxis = 'x';
    }
  }

  /**
   * Склеивает статичные меши нативной модели по материалам внутри каждой
   * жёсткой группы (корень модели и каждый анимируемый узел). Это снижает
   * число draw call'ов в несколько раз, не ломая иерархию башен, рук, колёс
   * и дверей: сами шарниры и их локальные трансформации сохраняются.
   */
  optimizeNative(root, parts) {
    const protectedNodes = new Set();
    const collect = (value) => {
      if (!value) return;
      if (Array.isArray(value)) {
        value.forEach(collect);
        return;
      }
      if (typeof value === 'object' && value.name && typeof value.getClassName === 'function') {
        protectedNodes.add(value);
      }
    };
    for (const value of Object.values(parts)) collect(value);

    root.computeWorldMatrix(true);
    const meshes = root.getChildMeshes(false)
      .filter((mesh) => mesh.getClassName?.() === 'Mesh' && mesh.getTotalVertices?.() > 0);
    const groups = new Map();
    for (const mesh of meshes) {
      if (protectedNodes.has(mesh)) continue;
      let group = root;
      let current = mesh.parent;
      while (current && current !== root) {
        if (protectedNodes.has(current)) {
          group = current;
          break;
        }
        current = current.parent;
      }
      const material = mesh.material;
      if (!material) continue;
      const key = `${group.uniqueId}:${material.uniqueId}`;
      let entry = groups.get(key);
      if (!entry) {
        entry = { group, material, meshes: [] };
        groups.set(key, entry);
      }
      entry.meshes.push(mesh);
    }

    let mergedCount = 0;
    for (const { group, material, meshes: list } of groups.values()) {
      if (list.length < 2) continue;
      group.computeWorldMatrix(true);
      const merged = Mesh.MergeMeshes(list, true, true, undefined, false, false);
      if (!merged) continue;
      merged.name = `merged_${material.name}_${mergedCount++}`;
      merged.material = material;
      merged.isPickable = false;
      merged.receiveShadows = true;
      merged.castShadow = true;
      // MergeMeshes запекает мировые трансформации в вершины. Возвращаем
      // меш в локальные координаты группы, чтобы он двигался вместе с ней.
      const inv = group.getWorldMatrix().clone().invert();
      merged.parent = group;
      merged.rotationQuaternion = new Quaternion();
      inv.decompose(merged.scaling, merged.rotationQuaternion, merged.position);
    }
  }

  /** Клон модели декора из темы (камни, кристаллы, ящики, нефть). */
  decor(kind, index = 0) {
    const spec = this.theme.decor?.[kind];
    if (!spec) return null;
    const file = spec.files?.length ? spec.files[index % spec.files.length] : spec.file;
    if (!file) return null;
    const key = `${kind}:${file}`;
    let template = this.decorTemplates.get(key);
    if (!template) {
      const container = this.containers.get(file);
      if (!container) return null;
      const body = this.instantiate(container, null, `decor_${kind}`);
      if (!body) return null;
      const dims = this.ground(body, spec.scale ?? 1);
      body.root.position.y = -500;
      template = { root: body.root, height: dims.height };
      this.decorTemplates.set(key, template);
    }
    const root = template.root.clone(`decor_${kind}_${this.decorSeq++}`, null);
    root.position.set(0, 0, 0);
    root.setEnabled(true);
    return { root, height: template.height };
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
    if (faction) this.tint(meshes, faction);
    for (const mesh of meshes) {
      mesh.castShadow = true;
      mesh.receiveShadows = true;
    }
    const box = this.bounds(meshes);
    if (!finiteBox(box)) {
      root.dispose();
      return null;
    }
    return { root, meshes, box };
  }

  /** Центрирует модель по X/Z (если нужно) и ставит основанием на y=0. */
  ground(model, scale, center = true) {
    const { root, box } = model;
    const cx = center ? (box.min.x + box.max.x) / 2 : 0;
    const cz = center ? (box.min.z + box.max.z) / 2 : 0;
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
    const strength = this.theme.tint ?? 0.48;
    const cache = new Map();
    for (const mesh of meshes) {
      const material = mesh.material;
      if (!material) continue;
      if (!cache.has(material.uniqueId)) {
        let tinted = material;
        try {
          tinted = material.clone(`${material.name}_${faction}`) ?? material;
          if (tinted.albedoColor) {
            tinted.albedoColor = Color3.Lerp(tinted.albedoColor, color, strength);
          } else if (tinted.diffuseColor) {
            tinted.diffuseColor = Color3.Lerp(tinted.diffuseColor, color, strength);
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
    const armL = this.enableEuler(this.findNode(body.root, 'armLeft'));
    const armR = this.enableEuler(this.findNode(body.root, 'armRight'));
    const legL = this.enableEuler(this.findNode(body.root, 'legLeft'));
    const legR = this.enableEuler(this.findNode(body.root, 'legRight'));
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
    const top = this.enableEuler(this.findNode(body.root, 'Turret_Cannon_Top'));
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
    const head = this.enableEuler(this.findNode(body.root, 'turret'));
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
