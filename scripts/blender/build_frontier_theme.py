"""Сборка GLB-моделей темы «Рубеж» (Frontier) в Blender.

Запуск (Blender 5.3):
    blender -b --factory-startup -P scripts/blender/build_frontier_theme.py

Скрипт создаёт все модели темы в assets/themes/frontier/: юнитов, постройки
и декор. Модели низкополигональные, с flat shading, ориентированы вперёд по
оси +Z Babylon (в Blender это -Y), основанием на y = 0. Анимируемые узлы
называются так, как их ждёт игра: armLeft/armRight, legLeft/legRight,
turret, barrelGroup, barrels, head, muzzle/muzzle1…, radar, door, flag,
beacon, vortex, orb, pump, crank, flare, wheels и casingPort.
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT, 'assets', 'themes', 'frontier')


# ------------------------------------------------------------------ материалы

def _srgb_to_linear(value):
    value /= 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _hex_rgb(value):
    value = value.lstrip('#')
    return tuple(_srgb_to_linear(int(value[i:i + 2], 16)) for i in (0, 2, 4))


def make_mat(name, color, metallic=0.2, roughness=0.6, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    r, g, b = _hex_rgb(color)
    bsdf.inputs['Base Color'].default_value = (r, g, b, 1.0)
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if emission:
        er, eg, eb = _hex_rgb(emission)
        bsdf.inputs['Emission Color'].default_value = (er, eg, eb, 1.0)
        bsdf.inputs['Emission Strength'].default_value = emission_strength or 1.0
    return mat


def make_materials():
    return {
        'hull': make_mat('hull', '#7f8b82', metallic=0.25, roughness=0.55),
        'hull2': make_mat('hull2', '#a3ad9f', metallic=0.15, roughness=0.6),
        'panel': make_mat('panel', '#4c5855', metallic=0.3, roughness=0.5),
        'dark': make_mat('dark', '#1b2224', metallic=0.35, roughness=0.45),
        'steel': make_mat('steel', '#6f7a80', metallic=0.65, roughness=0.35),
        'rust': make_mat('rust', '#94562f', metallic=0.1, roughness=0.85),
        'rubber': make_mat('rubber', '#111517', metallic=0.0, roughness=0.9),
        'glass': make_mat('glass', '#2c6f80', metallic=0.2, roughness=0.15,
                          emission='#45d2ef', emission_strength=0.7),
        'glow': make_mat('glow', '#ffd27a', metallic=0.0, roughness=0.3,
                         emission='#ffb64a', emission_strength=1.6),
        'warn': make_mat('warn', '#e08a2e', metallic=0.1, roughness=0.5,
                         emission='#c46a18', emission_strength=0.5),
        'concrete': make_mat('concrete', '#6d675c', metallic=0.0, roughness=0.9),
        'white': make_mat('white', '#d9d5c6', metallic=0.05, roughness=0.6),
        'cross': make_mat('cross', '#d14532', metallic=0.0, roughness=0.5,
                          emission='#8a1f12', emission_strength=0.4),
        'crystal': make_mat('crystal', '#2f8fb0', metallic=0.1, roughness=0.15,
                            emission='#4fd8ff', emission_strength=1.4),
        'oil': make_mat('oil', '#080706', metallic=0.0, roughness=0.2),
        'rock': make_mat('rock', '#5d5346', metallic=0.0, roughness=0.95),
        'rock2': make_mat('rock2', '#4a4238', metallic=0.0, roughness=0.95),
    }


# ------------------------------------------------------------------ геометрия

def P(x=0.0, f=0.0, u=0.0):
    """Координаты в игровых осях (X вправо, F вперёд, U вверх) -> Blender."""
    return (x, -f, u)


def _link(obj, parent, loc, rot):
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    if parent is not None:
        obj.parent = parent
    return obj


def empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.15
    return _link(obj, parent, loc, rot)


def _mesh_obj(name, verts, faces, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    _link(obj, parent, loc, rot)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def box(name, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, parent=None):
    sx, sy, sz = (v / 2.0 for v in size)
    verts = [
        (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    return _mesh_obj(name, verts, faces, mat, parent, loc, rot)


def _orient(verts, axis):
    if axis == 'z':
        return verts
    if axis == 'x':
        return [(z, x, y) for (x, y, z) in verts]
    if axis == 'y':
        return [(y, z, x) for (x, y, z) in verts]
    raise ValueError(axis)


def cyl(name, r1, r2, height, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, parent=None,
        axis='z', segs=10):
    """Цилиндр/конус/усечённый конус вдоль локальной оси."""
    verts = []
    faces = []
    h = height / 2.0
    r1 = max(0.0, r1)
    r2 = max(0.0, r2)
    if r1 <= 1e-6 and r2 <= 1e-6:
        raise ValueError('cylinder with zero radii')
    if r1 <= 1e-6:
        apex = 0
        verts.append((0.0, 0.0, -h))
        top = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            top.append(len(verts))
            verts.append((r2 * math.cos(a), r2 * math.sin(a), h))
        for i in range(segs):
            faces.append((apex, top[(i + 1) % segs], top[i]))
        faces.append(tuple(top))
    elif r2 <= 1e-6:
        bottom = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            bottom.append(len(verts))
            verts.append((r1 * math.cos(a), r1 * math.sin(a), -h))
        apex = len(verts)
        verts.append((0.0, 0.0, h))
        for i in range(segs):
            faces.append((bottom[i], bottom[(i + 1) % segs], apex))
        faces.append(tuple(reversed(bottom)))
    else:
        bottom = []
        top = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            bottom.append(len(verts))
            verts.append((r1 * ca, r1 * sa, -h))
            top.append(len(verts))
            verts.append((r2 * ca, r2 * sa, h))
        for i in range(segs):
            faces.append((bottom[i], bottom[(i + 1) % segs], top[(i + 1) % segs], top[i]))
        faces.append(tuple(reversed(bottom)))
        faces.append(tuple(top))
    return _mesh_obj(name, _orient(verts, axis), faces, mat, parent, loc, rot)


def lathe(name, profile, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, parent=None, segs=8):
    """Тело вращения вокруг вертикальной оси; profile — [(радиус, высота), ...]."""
    verts = []
    rings = []
    for radius, z in profile:
        if radius <= 1e-6:
            rings.append([len(verts)])
            verts.append((0.0, 0.0, z))
        else:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ring.append(len(verts))
                verts.append((radius * math.cos(a), radius * math.sin(a), z))
            rings.append(ring)
    faces = []
    for k in range(len(rings) - 1):
        a = rings[k]
        b = rings[k + 1]
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            apex = a[0]
            for i in range(segs):
                faces.append((apex, b[i], b[(i + 1) % segs]))
        elif len(b) == 1:
            apex = b[0]
            for i in range(segs):
                faces.append((a[i], a[(i + 1) % segs], apex))
        else:
            for i in range(segs):
                faces.append((a[i], a[(i + 1) % segs], b[(i + 1) % segs], b[i]))
    if len(rings[0]) > 1:
        faces.append(tuple(reversed(rings[0])))
    if len(rings[-1]) > 1:
        faces.append(tuple(rings[-1]))
    return _mesh_obj(name, verts, faces, mat, parent, loc, rot)


def torus(name, major, minor, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, parent=None,
          segs_major=16, segs_minor=6):
    verts = []
    faces = []
    for i in range(segs_major):
        th = 2.0 * math.pi * i / segs_major
        ct, st = math.cos(th), math.sin(th)
        for j in range(segs_minor):
            ph = 2.0 * math.pi * j / segs_minor
            rr = major + minor * math.cos(ph)
            verts.append((rr * ct, rr * st, minor * math.sin(ph)))
    for i in range(segs_major):
        for j in range(segs_minor):
            a = i * segs_minor + j
            b = ((i + 1) % segs_major) * segs_minor + j
            c = ((i + 1) % segs_major) * segs_minor + (j + 1) % segs_minor
            d = i * segs_minor + (j + 1) % segs_minor
            faces.append((a, b, c, d))
    return _mesh_obj(name, verts, faces, mat, parent, loc, rot)


def ico(name, radius, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), mat=None,
        parent=None, subdiv=1):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    for v in bm.verts:
        v.co.x *= scale[0]
        v.co.y *= scale[1]
        v.co.z *= scale[2]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    _link(obj, parent, loc, rot)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def wheel(name, loc, radius, width, mats):
    w = cyl(name, radius, radius, width, loc, mat=mats['rubber'], axis='x', segs=10)
    cyl(f'{name}_hub', radius * 0.42, radius * 0.42, width * 1.08, (0, 0, 0),
        mat=mats['steel'], parent=w, axis='x', segs=8)
    box(f'{name}_spoke', (width * 1.04, radius * 0.16, radius * 1.25), (0, 0, 0),
        mat=mats['dark'], parent=w)
    return w


# ------------------------------------------------------------------ юниты

def build_infantry(mats, kind):
    hull = mats['hull2'] if kind == 'medic' else mats['hull']
    armor = mats['white'] if kind == 'medic' else mats['panel']

    # Ноги: отдельные узлы-шарниры с началом в бедре.
    for side, name in ((-1, 'legLeft'), (1, 'legRight')):
        leg = empty(name, loc=P(0.24 * side, 0.0, 0.92))
        box(f'{name}_thigh', (0.27, 0.31, 0.46), (0, 0, -0.23), mat=armor, parent=leg)
        box(f'{name}_plate', (0.29, 0.08, 0.28), (0, -0.16, -0.24), mat=hull, parent=leg)
        box(f'{name}_knee', (0.31, 0.35, 0.17), (0, -0.02, -0.48), mat=mats['dark'], parent=leg)
        box(f'{name}_shin', (0.23, 0.27, 0.36), (0, 0.0, -0.68), mat=armor, parent=leg)
        box(f'{name}_boot', (0.34, 0.54, 0.22), (0, -0.08, -0.86), mat=mats['rubber'], parent=leg)
        box(f'{name}_toecap', (0.35, 0.16, 0.14), (0, -0.3, -0.85), mat=mats['steel'], parent=leg)

    # Торс.
    box('torso', (0.92, 0.56, 0.78), P(0, 0, 1.36), mat=hull)
    box('abdomen', (0.58, 0.44, 0.24), P(0, 0, 0.95), mat=mats['dark'])
    box('belt', (0.96, 0.60, 0.14), P(0, 0, 1.0), mat=mats['dark'])
    box('chestplate', (0.76, 0.16, 0.44), P(0, 0.30, 1.45), mat=mats['white'] if kind == 'medic' else mats['hull2'])
    box('cheststripe', (0.58, 0.05, 0.09), P(0, 0.39, 1.3), mat=mats['cross'] if kind == 'medic' else mats['warn'])

    if kind == 'medic':
        box('crossV', (0.13, 0.06, 0.34), P(0, 0.39, 1.47), mat=mats['cross'])
        box('crossH', (0.34, 0.06, 0.13), P(0, 0.39, 1.47), mat=mats['cross'])
    elif kind == 'engineer':
        box('vest', (0.84, 0.1, 0.5), P(0, 0.32, 1.4), mat=mats['warn'])
        box('vestband', (0.86, 0.06, 0.09), P(0, 0.38, 1.56), mat=mats['dark'])
    else:
        box('chestplate2', (0.52, 0.08, 0.2), P(0, 0.39, 1.58), mat=mats['dark'])

    # Рюкзак и канистры.
    box('pack', (0.62, 0.32, 0.56), P(0, -0.42, 1.42), mat=mats['panel'])
    for side in (-1, 1):
        cyl(f'canister_{side}', 0.11, 0.11, 0.46, P(0.2 * side, -0.52, 1.56),
            mat=mats['steel'] if kind == 'medic' else mats['warn'], segs=8)
        box(f'packstrap_{side}', (0.1, 0.4, 0.1), P(0.26 * side, -0.05, 1.66),
            mat=mats['dark'])

    # Голова и шлем.
    ico('head', 0.25, P(0, 0.0, 1.94), scale=(1.0, 0.96, 0.96), mat=mats['steel'])
    ico('helmet', 0.29, P(0, 0.0, 2.0), scale=(1.0, 1.0, 0.82),
        mat=mats['white'] if kind == 'medic' else mats['hull2'])
    box('visor', (0.36, 0.12, 0.14), P(0, 0.23, 1.95), mat=mats['glass'])
    box('brow', (0.46, 0.08, 0.08), P(0, 0.2, 2.1), mat=mats['dark'])
    if kind == 'engineer':
        cyl('hatbrim', 0.34, 0.34, 0.06, P(0, 0.04, 2.08), mat=mats['warn'], segs=10)
        cyl('hatcrown', 0.22, 0.19, 0.2, P(0, 0.02, 2.18), mat=mats['warn'], segs=10)
    elif kind == 'medic':
        box('helmstripe', (0.1, 0.5, 0.08), P(0, 0.0, 2.16), mat=mats['cross'])
    else:
        box('crest', (0.1, 0.44, 0.1), P(0, 0.0, 2.18), mat=mats['warn'])
        cyl('antenna', 0.025, 0.025, 0.5, P(0.2, -0.18, 2.25), mat=mats['dark'], segs=5)

    # Руки.
    for side, name in ((-1, 'armLeft'), (1, 'armRight')):
        arm = empty(name, loc=P(0.58 * side, 0.0, 1.62))
        box(f'{name}_pad', (0.38, 0.46, 0.26), (0, 0, 0.03), mat=mats['hull2'], parent=arm)
        box(f'{name}_upper', (0.23, 0.27, 0.44), (0, 0, -0.23), mat=armor, parent=arm)
        box(f'{name}_fore', (0.21, 0.25, 0.36), (0, -0.02, -0.5), mat=hull, parent=arm)
        box(f'{name}_hand', (0.23, 0.25, 0.2), (0, -0.03, -0.7), mat=mats['dark'], parent=arm)
        box(f'{name}_trim', (0.08, 0.05, 0.3), (0.13 * side, -0.14, -0.24), mat=mats['warn'], parent=arm)

    arm_right = bpy.data.objects['armRight']
    arm_left = bpy.data.objects['armLeft']

    if kind == 'marine':
        # Винтовка — отдельный узел, чтобы откат двигал её целиком.
        gun = empty('gun', parent=arm_right, loc=(0, -0.3, -0.58))
        box('gun_body', (0.16, 1.0, 0.22), (0, 0, 0), mat=mats['dark'], parent=gun)
        box('gun_stock', (0.18, 0.34, 0.3), (0, 0.38, 0), mat=mats['panel'], parent=gun)
        cyl('gun_barrel', 0.06, 0.06, 0.55, (0, -0.72, 0), mat=mats['steel'],
            parent=gun, axis='y', segs=8)
        box('gun_scope', (0.1, 0.3, 0.1), (0, -0.1, 0.14), mat=mats['steel'], parent=gun)
        box('gun_mag', (0.12, 0.16, 0.3), (0, 0.0, -0.22), mat=mats['warn'], parent=gun)
        empty('muzzle', parent=arm_right, loc=P(0, 1.32, -0.58))
    elif kind == 'engineer':
        wrench = empty('wrench', parent=arm_right, loc=(0, -0.15, -0.68))
        box('wrench_shaft', (0.09, 0.62, 0.09), (0, -0.3, 0), mat=mats['steel'], parent=wrench)
        box('wrench_head', (0.26, 0.14, 0.14), (0, -0.62, 0), mat=mats['steel'], parent=wrench)
        box('toolbox', (0.34, 0.54, 0.3), (0, -0.12, -0.68), mat=mats['warn'], parent=arm_left)
        box('toolboxband', (0.36, 0.06, 0.32), (0, -0.12, -0.68), mat=mats['dark'], parent=arm_left)
        empty('muzzle', parent=arm_right, loc=P(0, 0.72, -0.66))
    else:
        medkit = empty('medkit', parent=arm_left, loc=(0, -0.12, -0.68))
        box('medkit_case', (0.34, 0.22, 0.3), (0, 0, 0), mat=mats['white'], parent=medkit)
        box('medkit_crossV', (0.08, 0.24, 0.2), (0, 0, 0), mat=mats['cross'], parent=medkit)
        box('medkit_crossH', (0.2, 0.24, 0.08), (0, 0, 0), mat=mats['cross'], parent=medkit)


def build_scout(mats):
    # Колёса — отдельные узлы с осью вдоль локального X.
    for i, (x, f) in enumerate(((-0.92, 0.82), (0.92, 0.82), (-0.92, -0.82), (0.92, -0.82))):
        wheel(f'wheel{i}', P(x, f, 0.43), 0.43, 0.36, mats)

    box('chassis', (1.7, 2.5, 0.32), P(0, 0, 0.58), mat=mats['hull'])
    box('nose', (1.5, 0.9, 0.28), P(0, 1.42, 0.64), rot=(-0.25, 0, 0), mat=mats['panel'])
    box('sidestripe', (1.76, 1.1, 0.08), P(0, 0, 0.62), mat=mats['warn'])
    box('skid', (1.5, 0.3, 0.2), P(0, 1.85, 0.5), mat=mats['steel'])

    # Каркас безопасности и водитель.
    for side in (-1, 1):
        box(f'cagebar_{side}', (0.09, 0.09, 1.15), P(0.52 * side, -0.45, 1.15),
            rot=(0.2, 0, 0), mat=mats['dark'])
    box('cagetop', (1.12, 0.1, 0.09), P(0, -0.55, 1.72), mat=mats['dark'])
    box('seat', (0.6, 0.7, 0.3), P(0, -0.15, 0.92), mat=mats['dark'])
    box('rider', (0.5, 0.4, 0.62), P(0, -0.05, 1.3), mat=mats['panel'])
    ico('riderhead', 0.22, P(0, 0.02, 1.78), scale=(1, 1, 0.95), mat=mats['hull2'])
    box('ridervisor', (0.34, 0.12, 0.12), P(0, 0.19, 1.79), mat=mats['glass'])
    box('ridercrest', (0.08, 0.34, 0.08), P(0, 0.0, 1.96), mat=mats['warn'])

    # Двигатель и выхлоп.
    box('engine', (1.1, 0.75, 0.5), P(0, -1.2, 0.88), mat=mats['dark'])
    for side in (-1, 1):
        cyl(f'exhaust_{side}', 0.08, 0.08, 0.6, P(0.38 * side, -1.55, 1.18),
            rot=(-0.35, 0, 0), mat=mats['steel'], segs=6)

    # Спаренные бластеры.
    for i, side in enumerate((-1, 1), start=1):
        box(f'gunmount_{i}', (0.18, 0.5, 0.22), P(0.4 * side, 1.5, 0.92), mat=mats['panel'])
        cyl(f'scoutgun_{i}', 0.07, 0.07, 1.1, P(0.4 * side, 1.62, 0.92),
            mat=mats['steel'], axis='y', segs=8)
        cyl(f'scouttip_{i}', 0.1, 0.1, 0.18, P(0.4 * side, 2.16, 0.92),
            mat=mats['warn'], axis='y', segs=8)
        empty(f'muzzle{i}', loc=P(0.4 * side, 2.32, 0.92))

    ico('headlight', 0.11, P(0, 1.96, 0.74), mat=mats['glow'])
    box('spoiler', (1.5, 0.12, 0.12), P(0, -1.3, 1.3), mat=mats['hull2'])
    box('plow', (1.2, 0.16, 0.3), P(0, 1.92, 0.34), mat=mats['warn'])


def build_tank(mats):
    # Гусеницы.
    for side in (-1, 1):
        box(f'track_{side}', (0.72, 2.95, 0.72), P(1.45 * side, 0, 0.48), mat=mats['rubber'])
        box(f'fender_{side}', (0.86, 3.1, 0.14), P(1.45 * side, 0, 0.9), mat=mats['panel'])
        for i in range(4):
            cyl(f'roadwheel_{side}_{i}', 0.27, 0.27, 0.78, P(1.45 * side, -1.05 + i * 0.7, 0.42),
                mat=mats['dark'], axis='x', segs=8)
        box(f'trackstripe_{side}', (0.06, 1.5, 0.18), P(1.54 * side, 0.1, 0.98), mat=mats['warn'])
        for i in range(3):
            box(f'tread_{side}_{i}', (0.8, 0.18, 0.1), P(1.45 * side, -1.1 + i * 1.1, 0.84),
                mat=mats['steel'])

    # Корпус.
    box('hull', (2.7, 2.9, 0.72), P(0, 0, 0.88), mat=mats['hull'])
    box('glacis', (2.6, 1.0, 0.5), P(0, 1.28, 1.02), rot=(-0.38, 0, 0), mat=mats['panel'])
    box('rear', (2.5, 0.5, 0.55), P(0, -1.3, 0.9), mat=mats['dark'])
    box('enginegrille', (1.7, 0.9, 0.12), P(0, -0.95, 1.27), mat=mats['dark'])
    for side in (-1, 1):
        box(f'sidearmor_{side}', (0.12, 2.0, 0.5), P(1.32 * side, 0.1, 1.1), mat=mats['hull2'])
        cyl(f'exhaust_{side}', 0.1, 0.1, 0.9, P(0.75 * side, -1.5, 1.25),
            rot=(-0.3, 0, 0), mat=mats['rust'], segs=6)
    ico('headlightL', 0.1, P(-0.85, 1.68, 1.12), mat=mats['glow'])
    ico('headlightR', 0.1, P(0.85, 1.68, 1.12), mat=mats['glow'])

    # Башня.
    turret = empty('turret', loc=P(0, 0, 1.28))
    cyl('turretring', 1.05, 1.05, 0.3, P(0, 0, 0.15), mat=mats['dark'], parent=turret, segs=12)
    box('turretbody', (1.85, 1.95, 0.62), P(0, -0.06, 0.6), mat=mats['hull'], parent=turret)
    box('turretfront', (1.7, 0.55, 0.5), P(0, 1.05, 0.6), rot=(-0.3, 0, 0), mat=mats['panel'], parent=turret)
    box('turretstripe', (1.87, 0.12, 0.07), P(0, -0.62, 0.88), mat=mats['warn'], parent=turret)
    cyl('hatch', 0.34, 0.34, 0.14, P(-0.42, -0.35, 0.98), mat=mats['steel'], parent=turret, segs=10)
    cyl('cupola', 0.24, 0.24, 0.26, P(0.45, -0.25, 1.04), mat=mats['panel'], parent=turret, segs=8)
    cyl('antenna', 0.02, 0.02, 1.25, P(0.66, -0.55, 1.55), mat=mats['dark'], parent=turret, segs=4)
    for side in (-1, 1):
        box(f'reactive_{side}', (0.16, 1.0, 0.34), P(0.96 * side, 0.0, 0.62), mat=mats['hull2'], parent=turret)
        for i in range(2):
            cyl(f'smoke_{side}_{i}', 0.07, 0.07, 0.34, P(0.88 * side, 0.65, 0.85 + i * 0.16),
                rot=(-0.9, 0, 0), mat=mats['dark'], parent=turret, segs=6)

    barrel = empty('barrelGroup', parent=turret, loc=P(0, 0.6, 0.62))
    cyl('tankbarrel', 0.11, 0.11, 2.3, P(0, 1.15, 0), mat=mats['steel'], parent=barrel, axis='y', segs=10)
    box('mantlet', (0.52, 0.5, 0.46), P(0, 0.15, 0), mat=mats['dark'], parent=barrel)
    cyl('muzzlebrake', 0.17, 0.17, 0.36, P(0, 2.18, 0), mat=mats['dark'], parent=barrel, axis='y', segs=8)
    empty('muzzle', parent=barrel, loc=P(0, 2.44, 0))


def build_artillery(mats):
    # Шасси.
    box('chassis', (2.45, 4.5, 0.52), P(0, 0, 0.98), mat=mats['hull'])
    box('underbody', (2.2, 3.9, 0.32), P(0, 0, 0.6), mat=mats['dark'])
    box('cab', (2.35, 1.25, 0.95), P(0, 1.55, 1.68), mat=mats['panel'])
    box('windshield', (1.9, 0.08, 0.48), P(0, 2.2, 1.88), rot=(-0.12, 0, 0), mat=mats['glass'])
    box('bumper', (2.5, 0.3, 0.3), P(0, 2.32, 0.78), mat=mats['steel'])
    for side in (-1, 1):
        ico(f'artlight_{side}', 0.11, P(0.78 * side, 2.28, 1.36), mat=mats['glow'])
    box('bed', (2.2, 2.5, 0.18), P(0, -0.85, 1.3), mat=mats['dark'])

    # Шесть колёс.
    for i, (side, f) in enumerate(((-1, -1.45), (1, -1.45), (-1, 0), (1, 0), (-1, 1.45), (1, 1.45))):
        wheel(f'wheel{i}', P(1.3 * side, f, 0.5), 0.46, 0.58, mats)
        box(f'jack_{side}_{i}', (0.22, 0.22, 0.9), P(1.02 * side, f - 0.35, 0.55),
            rot=(-0.25, 0, 0), mat=mats['steel'])

    for side in (-1, 1):
        box(f'artstripe_{side}', (0.06, 2.7, 0.16), P(1.24 * side, -0.35, 1.08), mat=mats['warn'])

    # Пусковая установка.
    launcher = empty('turret', loc=P(0, -0.75, 1.45))
    cyl('artbase', 1.05, 1.05, 0.26, P(0, 0, 0.13), mat=mats['dark'], parent=launcher, segs=12)
    rack = empty('barrelGroup', parent=launcher, loc=P(0, 0, 0.28), rot=(-0.34, 0, 0))
    box('rackbody', (2.05, 2.3, 0.3), P(0, 0.1, 0), mat=mats['panel'], parent=rack)
    box('backplate', (2.0, 0.16, 0.85), P(0, -1.04, 0.32), mat=mats['hull'], parent=rack)
    box('rackstripe', (1.98, 0.1, 0.06), P(0, 0.9, 0.47), mat=mats['warn'], parent=rack)

    idx = 1
    for row in range(2):
        for x in (-0.62, 0.0, 0.62):
            u = 0.34 + row * 0.4
            cyl(f'arttube_{idx}', 0.12, 0.12, 2.15, P(x, 0.28, u), mat=mats['steel'],
                parent=rack, axis='y', segs=8)
            cyl(f'artband_{idx}', 0.145, 0.145, 0.1, P(x, 1.28, u), mat=mats['warn'],
                parent=rack, axis='y', segs=8)
            empty(f'muzzle{idx}', parent=rack, loc=P(x, 1.52, u))
            idx += 1
    empty('casingPort', parent=rack, loc=P(0, -1.28, 0.08))


# ------------------------------------------------------------------ постройки

def build_hq(mats):
    cyl('pad', 5.4, 5.4, 0.35, P(0, 0, 0.17), mat=mats['concrete'], segs=18)
    cyl('padring', 5.15, 5.15, 0.08, P(0, 0, 0.38), mat=mats['warn'], segs=18)
    box('base', (8.4, 8.4, 0.7), P(0, 0, 0.6), mat=mats['dark'])
    box('tier1', (7.2, 7.2, 1.5), P(0, 0, 1.7), mat=mats['panel'])
    box('tier2', (6.1, 6.1, 1.6), P(0, 0, 3.2), mat=mats['hull'])
    box('tier3', (4.7, 4.7, 1.25), P(0, 0, 4.6), mat=mats['panel'])

    for sx in (-1, 1):
        for sf in (-1, 1):
            box(f'pylon_{sx}_{sf}', (0.5, 0.5, 3.2), P(3.55 * sx, 3.55 * sf, 2.7), mat=mats['dark'])
            ico(f'pylonlight_{sx}_{sf}', 0.11, P(3.55 * sx, 3.55 * sf, 4.35), mat=mats['glow'])
    for side in (-1, 1):
        box(f'stripF_{side}', (3.8, 0.08, 0.12), P(0, 3.07 * side, 2.65), mat=mats['warn'])
        box(f'stripX_{side}', (0.08, 3.8, 0.12), P(3.07 * side, 0, 2.65), mat=mats['warn'])
        for i in (-1, 0, 1):
            box(f'winF_{side}_{i}', (0.62, 0.08, 0.3), P(i * 1.45, 3.06 * side, 3.35), mat=mats['glass'])
            box(f'winX_{side}_{i}', (0.08, 0.62, 0.3), P(3.06 * side, i * 1.45, 3.35), mat=mats['glass'])

    cyl('drum', 1.7, 1.7, 2.4, P(0, 0, 6.0), mat=mats['hull'], segs=14)
    cyl('glass', 1.78, 1.78, 0.55, P(0, 0, 6.3), mat=mats['glass'], segs=14)
    cyl('roof', 2.0, 2.0, 0.35, P(0, 0, 7.4), mat=mats['dark'], segs=14)
    torus('roofring', 1.75, 0.07, P(0, 0, 7.58), mat=mats['warn'], segs_major=20, segs_minor=4)

    # Боковые модули и антенны.
    for side in (-1, 1):
        box(f'annex_{side}', (2.2, 3.2, 2.0), P(4.2 * side, -1.2, 1.35), mat=mats['hull'])
        box(f'annexroof_{side}', (2.4, 3.4, 0.2), P(4.2 * side, -1.2, 2.45), mat=mats['dark'])
        box(f'annexwin_{side}', (0.08, 1.4, 0.4), P(5.32 * side, -1.2, 1.6), mat=mats['glass'])
        cyl(f'antenna_{side}', 0.04, 0.03, 2.2, P(2.1 * side, -2.4, 8.4), mat=mats['dark'], segs=5)
        ico(f'antennatip_{side}', 0.1, P(2.1 * side, -2.4, 9.55), mat=mats['glow'])

    box('sidepad', (3.4, 4.2, 0.25), P(5.2, 3.0, 0.3), mat=mats['concrete'])
    box('crate1', (1.2, 1.2, 1.1), P(5.4, 3.4, 1.0), rot=(0, 0, 0.3), mat=mats['rust'])
    box('crate2', (0.8, 1.0, 0.7), P(4.4, 2.2, 0.8), rot=(0, 0, -0.2), mat=mats['hull2'])
    for i in range(2):
        cyl(f'fueltank_{i}', 0.65, 0.65, 2.1, P(-4.9, 2.8 + i * 1.5, 1.15), mat=mats['rust'], segs=10)

    box('hqdoor', (2.2, 0.14, 1.7), P(0, 4.22, 1.65), mat=mats['dark'])
    box('hqdoorglow', (2.4, 0.08, 0.08), P(0, 4.24, 2.55), mat=mats['warn'])

    # Радар вращается вокруг мачты.
    radar = empty('radar', loc=P(0, 0, 7.55))
    cyl('mast', 0.07, 0.07, 1.9, P(0, 0, 0.95), mat=mats['steel'], parent=radar, segs=6)
    box('disharm', (0.1, 0.8, 0.1), P(0, 0.2, 1.7), rot=(0.45, 0, 0), mat=mats['dark'], parent=radar)
    cyl('dish', 0.85, 0.85, 0.1, P(0, 0.38, 1.85), rot=(0.85, 0, 0), mat=mats['panel'], parent=radar, segs=14)
    torus('dishrim', 0.86, 0.04, P(0, 0.38, 1.85), rot=(0.85, 0, 0), mat=mats['warn'], parent=radar,
          segs_major=16, segs_minor=4)
    ico('feed', 0.12, P(0, 0.72, 2.08), mat=mats['glow'], parent=radar)

    # Флаг: полотнище тянется вдоль локальной +X от древка.
    cyl('flagpole', 0.04, 0.04, 2.8, P(-2.4, 2.4, 8.7), mat=mats['steel'], segs=5)
    flag = empty('flag', loc=P(-2.4, 2.4, 9.6))
    box('flagcloth', (1.5, 0.05, 0.8), (0.75, 0, 0), mat=mats['warn'], parent=flag)
    box('flagstripe', (1.5, 0.06, 0.16), (0.75, 0, 0.12), mat=mats['hull2'], parent=flag)


def build_power(mats):
    cyl('pad', 4.8, 4.8, 0.3, P(0, 0, 0.15), mat=mats['concrete'], segs=16)
    torus('padring', 4.55, 0.06, P(0, 0, 0.34), mat=mats['warn'], segs_major=24, segs_minor=4)
    cyl('base', 2.45, 2.45, 0.9, P(0, 0, 0.75), mat=mats['dark'], segs=14)
    cyl('core', 0.8, 0.8, 2.5, P(0, 0, 2.3), mat=mats['glow'], segs=10)
    cyl('coreshell', 1.2, 1.2, 2.7, P(0, 0, 2.35), mat=mats['glass'], segs=10)
    for i in range(4):
        a = math.pi * 0.25 + i * math.pi * 0.5
        box(f'strut_{i}', (0.18, 0.18, 2.8), P(math.cos(a) * 1.55, math.sin(a) * 1.55, 2.35),
            mat=mats['steel'])
    cyl('collar', 1.7, 1.7, 0.35, P(0, 0, 3.9), mat=mats['panel'], segs=14)

    vortex = empty('vortex', loc=P(0, 0, 4.28))
    torus('vring', 1.6, 0.09, (0, 0, 0), mat=mats['warn'], parent=vortex, segs_major=20, segs_minor=5)
    torus('vring2', 0.95, 0.05, (0, 0, 0), mat=mats['glow'], parent=vortex, segs_major=14, segs_minor=4)
    for i in range(4):
        a = i * math.pi / 2
        box(f'vspoke_{i}', (1.4, 0.1, 0.1), (math.cos(a) * 0.8, math.sin(a) * 0.8, 0.05),
            rot=(0, 0, -a), mat=mats['glow'], parent=vortex)

    cyl('cap', 1.85, 1.85, 0.35, P(0, 0, 4.55), mat=mats['dark'], segs=14)
    for side in (-1, 1):
        cyl(f'tower_{side}', 1.6, 1.15, 3.9, P(3.35 * side, -1.15, 2.25), mat=mats['concrete'], segs=12)
        torus(f'rim_{side}', 1.18, 0.07, P(3.35 * side, -1.15, 4.2), mat=mats['warn'],
              segs_major=16, segs_minor=4)
        cyl(f'throat_{side}', 1.02, 1.02, 0.12, P(3.35 * side, -1.15, 4.12), mat=mats['dark'], segs=12)
        cyl(f'pipe_{side}', 0.16, 0.16, 2.1, P(1.55 * side, -1.15, 1.15), mat=mats['steel'],
            axis='x', segs=8)
        cyl(f'band_{side}', 1.5, 1.5, 0.18, P(3.35 * side, -1.15, 1.0), mat=mats['warn'], segs=12)

    box('transformer', (2.0, 1.4, 1.1), P(0, 3.55, 0.85), mat=mats['steel'])
    for i in range(3):
        cyl(f'insulator_{i}', 0.09, 0.09, 0.55, P(-0.55 + i * 0.55, 3.55, 1.65), mat=mats['dark'], segs=6)
        ico(f'spark_{i}', 0.07, P(-0.55 + i * 0.55, 3.55, 1.98), mat=mats['glow'])
    cyl('cable', 0.05, 0.05, 2.1, P(0.9, 4.4, 0.7), rot=(0, 0.5, 0), mat=mats['dark'], segs=5)


def build_barracks(mats):
    box('pad', (8.8, 7.4, 0.22), P(0, 0, 0.11), mat=mats['concrete'])
    box('padstripe', (8.5, 0.18, 0.06), P(0, 3.55, 0.24), mat=mats['warn'])
    box('hall', (7.0, 5.0, 2.5), P(0, -0.35, 1.45), mat=mats['panel'])
    box('band', (7.05, 5.05, 0.28), P(0, -0.35, 2.15), mat=mats['dark'])
    box('roof', (7.6, 5.6, 0.28), P(0, -0.35, 2.85), mat=mats['dark'])
    box('roofslope', (7.5, 1.8, 0.22), P(0, 2.1, 3.0), rot=(-0.38, 0, 0), mat=mats['panel'])
    for side in (-1, 1):
        box(f'rooftrimF_{side}', (7.7, 0.12, 0.06), P(0, -0.35 + 2.75 * side, 3.01), mat=mats['warn'])
        box(f'rooftrimX_{side}', (0.12, 5.5, 0.06), P(3.75 * side, -0.35, 3.01), mat=mats['warn'])
        box(f'buttress_{side}', (0.7, 3.0, 2.2), P(3.9 * side, -0.3, 1.35), mat=mats['hull'])
    box('skylight', (2.0, 0.55, 0.08), P(0.3, -1.15, 3.02), mat=mats['glass'])
    box('skylightglow', (1.8, 0.1, 0.04), P(0.3, -1.15, 3.07), mat=mats['glow'])

    box('doorframe', (3.3, 0.24, 2.6), P(0, 2.3, 1.35), mat=mats['dark'])
    box('doorglowL', (0.12, 0.1, 2.3), P(-1.55, 2.44, 1.35), mat=mats['warn'])
    box('doorglowR', (0.12, 0.1, 2.3), P(1.55, 2.44, 1.35), mat=mats['warn'])
    door = box('door', (2.7, 0.16, 2.25), P(0, 2.46, 1.35), mat=mats['steel'])
    for i in range(3):
        box(f'doorslat_{i}', (2.66, 0.06, 0.12), P(0, -0.08, -0.7 + i * 0.7), mat=mats['dark'], parent=door)

    box('header', (3.6, 0.24, 0.26), P(0, 2.38, 2.85), mat=mats['warn'])
    box('roofdeck', (3.0, 2.0, 0.18), P(0, -0.6, 3.0), mat=mats['dark'])
    cyl('mast', 0.06, 0.05, 2.4, P(-0.8, -0.6, 4.2), mat=mats['steel'], segs=5)
    ico('beaconlight', 0.12, P(-0.8, -0.6, 5.45), mat=mats['glow'])
    cyl('dishbase', 0.15, 0.15, 0.8, P(1.0, -1.5, 3.3), mat=mats['dark'], segs=6)
    cyl('dish', 0.65, 0.15, 0.28, P(1.0, -1.5, 3.75), rot=(0.7, 0, 0), mat=mats['panel'], segs=10)

    for i in range(3):
        box(f'crate_{i}', (0.7, 0.7, 0.7), P(-3.2 + i * 0.8, -2.2, 0.5), rot=(0, 0, i * 0.2),
            mat=mats['rust'] if i == 1 else mats['dark'])
    for i in range(3):
        box(f'sandbag_{i}', (1.0, 0.65, 0.44), P(-1.5 + i * 1.3, 3.5, 0.25), mat=mats['hull2'])

    cyl('flagpole', 0.04, 0.04, 2.6, P(-2.2, 2.0, 4.1), mat=mats['steel'], segs=5)
    flag = empty('flag', loc=P(-2.2, 2.0, 5.25))
    box('flagcloth', (1.2, 0.05, 0.65), (0.6, 0, 0), mat=mats['warn'], parent=flag)


def build_factory(mats):
    box('pad', (10.4, 8.8, 0.22), P(0, 0, 0.11), mat=mats['concrete'])
    for side in (-1, 1):
        box(f'padstripe_{side}', (0.18, 8.2, 0.06), P(4.4 * side, 0, 0.24), mat=mats['warn'])
    box('hall', (8.2, 6.2, 3.1), P(0, -0.4, 1.75), mat=mats['panel'])
    box('band', (8.26, 6.26, 0.34), P(0, -0.4, 2.4), mat=mats['dark'])
    box('roof', (8.7, 6.7, 0.3), P(0, -0.4, 3.45), mat=mats['dark'])
    box('rooftrim', (8.76, 0.14, 0.06), P(0, 2.92, 3.6), mat=mats['warn'])

    box('doorframe', (5.4, 0.24, 2.9), P(0, 2.78, 1.5), mat=mats['dark'])
    door = box('door', (4.9, 0.18, 2.55), P(0, 2.9, 1.32), mat=mats['steel'])
    for i in range(4):
        box(f'doorslat_{i}', (4.86, 0.08, 0.1), P(0, -0.1, -0.97 + i * 0.62), mat=mats['dark'], parent=door)
    for side in (-1, 1):
        box(f'doorglow_{side}', (0.12, 0.12, 2.45), P(2.55 * side, 3.02, 1.35), mat=mats['warn'])
    box('header', (5.2, 0.26, 0.24), P(0, 2.92, 3.16), mat=mats['warn'])

    box('annex', (3.0, 3.4, 2.5), P(-5.3, -1.2, 1.35), mat=mats['hull'])
    cyl('chimney', 0.45, 0.4, 2.6, P(-5.9, -1.9, 3.9), mat=mats['rust'], segs=10)
    cyl('chimneyband', 0.48, 0.48, 0.16, P(-5.9, -1.9, 4.6), mat=mats['warn'], segs=10)

    crane = empty('crane', loc=P(0, 0, 0))
    for side in (-1, 1):
        box(f'cranerail_{side}', (0.18, 6.4, 0.18), P(3.6 * side, -0.4, 3.7), mat=mats['steel'], parent=crane)
        box(f'cranepost_{side}', (0.16, 0.16, 1.6), P(3.6 * side, 2.4, 4.4), mat=mats['steel'], parent=crane)
    box('cranebridge', (7.4, 0.22, 0.2), P(0, -0.4, 4.9), mat=mats['warn'], parent=crane)
    box('trolley', (0.7, 0.55, 0.32), P(1.1, -0.4, 4.72), mat=mats['dark'], parent=crane)
    cyl('hook', 0.03, 0.03, 2.2, P(1.1, -0.4, 3.6), mat=mats['dark'], parent=crane, segs=4)

    for i in range(2):
        box(f'vent_{i}', (1.1, 1.1, 0.3), P(2.2 - i * 2.4, -2.3, 3.72), mat=mats['dark'])
    for i in range(3):
        box(f'factorywin_{i}', (0.95, 0.1, 0.55), P(-2.1 + i * 2.1, 2.72, 2.85), mat=mats['glass'])
    for side in (-1, 1):
        box(f'factoryside_{side}', (0.08, 1.6, 0.5), P(4.12 * side, -0.9, 2.2), mat=mats['glass'])
        box(f'factorystripe_{side}', (0.08, 3.6, 0.22), P(4.12 * side, -0.6, 1.5), mat=mats['warn'])
    box('factoryemblem', (2.0, 0.08, 0.46), P(0, -2.4, 3.85), mat=mats['glow'])
    for i in range(3):
        box(f'factorycrate_{i}', (0.9, 0.9, 0.85), P(4.1 + i * 0.2, 2.6 - i * 1.1, 0.62),
            rot=(0, 0, i * 0.5), mat=mats['rust'] if i == 1 else mats['dark'])


def build_derrick(mats):
    box('base', (4.6, 4.6, 0.28), P(0, 0, 0.14), mat=mats['concrete'])
    for sx in (-1, 1):
        for sf in (-1, 1):
            box(f'leg_{sx}_{sf}', (0.18, 0.18, 5.2), P(1.55 * sx, 1.55 * sf, 2.6),
                rot=(0.17 * sf, -0.17 * sx, 0), mat=mats['steel'])
    for i in range(2):
        u = 1.5 + i * 1.7
        w = 2.9 - i * 0.55
        for sf in (-1, 1):
            box(f'bracef_{i}_{sf}', (w, 0.1, 0.1), P(0, 1.55 * sf, u), mat=mats['dark'])
        for sx in (-1, 1):
            box(f'bracex_{i}_{sx}', (0.1, w, 0.1), P(1.55 * sx, 0, u), mat=mats['dark'])
    box('platform', (3.7, 3.7, 0.26), P(0, 0, 5.05), mat=mats['dark'])
    box('railing', (3.7, 0.06, 0.5), P(0, 1.85, 5.4), mat=mats['warn'])
    for side in (-1, 1):
        box(f'aframe_{side}', (0.18, 0.18, 3.0), P(0.95 * side, 0, 6.6),
            rot=(0, -0.32 * side, 0), mat=mats['steel'])

    # Качалка: начало в центре, вращается вокруг оси Y Blender (Z Babylon).
    pump = empty('pump', loc=P(0, 0, 7.35))
    box('beam', (5.2, 0.5, 0.36), (0, 0, 0), mat=mats['rust'], parent=pump)
    box('horsehead', (0.45, 0.55, 1.1), (-2.45, 0, -0.55), mat=mats['hull'], parent=pump)
    cyl('cable', 0.035, 0.035, 4.0, (-2.45, 0, -3.1), mat=mats['dark'], parent=pump, segs=4)
    box('counterweight', (1.0, 0.7, 0.9), (2.3, 0, -0.35), mat=mats['dark'], parent=pump)

    # Маховик: горизонтальное колесо, крутится вокруг вертикальной оси.
    crank = cyl('crank', 0.4, 0.4, 0.22, P(1.1, 0.85, 6.1), mat=mats['rust'], segs=12)
    box('crankspokeA', (0.85, 0.16, 0.16), (0, 0, 0), mat=mats['steel'], parent=crank)
    box('crankspokeB', (0.16, 0.85, 0.16), (0, 0, 0), mat=mats['steel'], parent=crank)

    box('motor', (1.5, 1.1, 1.0), P(-1.8, -1.9, 0.8), mat=mats['dark'])
    box('motorstripe', (1.52, 0.12, 0.1), P(-1.8, -1.34, 1.1), mat=mats['warn'])
    cyl('storage', 1.2, 1.2, 2.6, P(-2.7, 1.7, 1.5), mat=mats['steel'], segs=12)
    cyl('storageband', 1.22, 1.22, 0.18, P(-2.7, 1.7, 2.1), mat=mats['warn'], segs=12)
    cyl('storagetop', 1.1, 1.1, 0.18, P(-2.7, 1.7, 2.85), mat=mats['dark'], segs=12)

    cyl('flarepipe', 0.08, 0.08, 3.2, P(1.9, -1.9, 1.7), mat=mats['dark'], segs=6)
    lathe('flare', [(0.25, -0.55), (0.02, 0.55)], P(1.9, -1.9, 3.85), mat=mats['warn'], segs=8)
    ico('lamp', 0.13, P(0, 1.6, 7.6), mat=mats['glow'])


def build_turret(mats):
    cyl('pad', 3.1, 3.1, 0.34, P(0, 0, 0.17), mat=mats['concrete'], segs=14)
    torus('padring', 2.9, 0.06, P(0, 0, 0.36), mat=mats['warn'], segs_major=20, segs_minor=4)
    cyl('base', 1.75, 1.75, 1.6, P(0, 0, 1.1), mat=mats['dark'], segs=12)
    for i in range(3):
        a = i * math.pi * 2 / 3
        box(f'leg_{i}', (0.5, 1.6, 1.2), P(math.cos(a) * 1.8, math.sin(a) * 1.8, 0.75),
            rot=(0, 0, -a), mat=mats['steel'])
    cyl('collar', 1.5, 1.5, 0.4, P(0, 0, 2.0), mat=mats['steel'], segs=12)

    head = empty('head', loc=P(0, 0, 2.75))
    box('headshell', (1.9, 2.2, 1.15), P(0, -0.15, 0), mat=mats['panel'], parent=head)
    box('headface', (1.55, 0.5, 0.85), P(0, 0.95, 0.05), mat=mats['hull'], parent=head)
    box('eye', (1.1, 0.12, 0.16), P(0, 1.22, 0.2), mat=mats['glow'], parent=head)
    box('sight', (0.35, 0.4, 0.3), P(0, -0.2, 0.72), mat=mats['hull2'], parent=head)
    cyl('antenna', 0.03, 0.03, 1.5, P(-0.8, -0.55, 0.95), mat=mats['steel'], parent=head, segs=4)
    ico('antennatip', 0.08, P(-0.8, -0.55, 1.72), mat=mats['glow'], parent=head)
    for side in (-1, 1):
        box(f'headplate_{side}', (0.14, 1.6, 0.8), P(0.98 * side, -0.1, 0), mat=mats['hull2'], parent=head)

    barrels = empty('barrels', parent=head, loc=P(0, 0.8, -0.08))
    for side in (-1, 1):
        cyl(f'barrel_{side}', 0.08, 0.12, 2.4, P(0.38 * side, 1.2, 0), mat=mats['steel'],
            parent=barrels, axis='y', segs=8)
        cyl(f'shroud_{side}', 0.21, 0.21, 0.55, P(0.38 * side, 0.7, 0), mat=mats['dark'],
            parent=barrels, axis='y', segs=8)
        cyl(f'barreltip_{side}', 0.15, 0.15, 0.22, P(0.38 * side, 2.3, 0), mat=mats['warn'],
            parent=barrels, axis='y', segs=8)
    empty('muzzle', parent=barrels, loc=P(0, 2.45, 0))

    for i in range(5):
        a = -0.8 + i * 0.36
        box(f'sandbag_{i}', (1.15, 0.8, 0.55), P(math.cos(a) * 2.75, math.sin(a) * 2.75, 0.35),
            rot=(0, 0, -a), mat=mats['hull2'])
    box('crate', (0.8, 0.8, 0.7), P(-2.2, 1.6, 0.45), rot=(0, 0, 0.4), mat=mats['rust'])


def build_wall(mats):
    box('base', (5.2, 2.6, 0.34), P(0, 0, 0.17), mat=mats['concrete'])
    box('body', (4.8, 1.35, 2.2), P(0, 0, 1.35), mat=mats['panel'])
    box('cap', (5.0, 1.6, 0.22), P(0, 0, 2.56), mat=mats['dark'])
    box('topplate', (4.6, 1.1, 0.12), P(0, 0, 2.72), mat=mats['steel'])
    for side in (-1, 1):
        box(f'buttress_{side}', (1.2, 2.05, 1.9), P(2.15 * side, 0, 0.95), mat=mats['concrete'])
        box(f'plate_{side}', (0.16, 1.5, 1.7), P(2.4 * side, 0, 1.3), mat=mats['hull'])
        box(f'lamp_{side}', (0.14, 0.5, 0.18), P(2.3 * side, 0.72, 2.25), mat=mats['glow'])
    for i in range(3):
        box(f'stripe_{i}', (1.2, 0.08, 0.2), P(-1.4 + i * 1.4, 0.69, 1.05 + (i % 2) * 0.55),
            mat=mats['warn'])
    for i in range(3):
        box(f'sandbag_{i}', (1.0, 0.65, 0.44), P(-1.4 + i * 1.4, 1.55, 0.22), mat=mats['hull2'])
    box('rail', (3.8, 0.1, 0.1), P(0, -0.7, 2.35), mat=mats['steel'])


def build_depot(mats):
    cyl('pad', 4.4, 4.4, 0.28, P(0, 0, 0.14), mat=mats['concrete'], segs=14)
    torus('padring', 4.1, 0.06, P(0, 0, 0.3), mat=mats['warn'], segs_major=22, segs_minor=4)
    for side in (-1, 1):
        cyl(f'pod_{side}', 2.0, 2.0, 4.0, P(1.9 * side, 0.4, 2.3), mat=mats['hull'], segs=12)
        cyl(f'podcap_{side}', 2.1, 1.7, 1.3, P(1.9 * side, 0.4, 4.9), mat=mats['panel'], segs=12)
        cyl(f'podband_{side}', 2.04, 2.04, 0.22, P(1.9 * side, 0.4, 3.5), mat=mats['warn'], segs=12)
        for i in range(3):
            box(f'podwin_{side}_{i}', (0.1, 0.9, 0.5), P(1.9 * side + 1.96 * side, -0.6 + i * 1.0, 2.4),
                mat=mats['glass'])
        box(f'podlight_{side}', (0.8, 0.16, 0.08), P(1.9 * side, 2.32, 1.25), mat=mats['glow'])

    box('corridor', (2.6, 2.4, 2.1), P(0, -0.6, 1.15), mat=mats['hull'])
    box('corridorband', (2.7, 2.5, 0.12), P(0, -0.6, 2.2), mat=mats['dark'])
    box('entry', (2.0, 0.18, 1.7), P(0, 1.62, 0.95), mat=mats['dark'])
    box('entryglow', (1.7, 0.1, 0.1), P(0, 1.72, 1.62), mat=mats['warn'])
    box('roofdeck', (3.0, 2.0, 0.18), P(0, -0.6, 2.42), mat=mats['dark'])

    cyl('mast', 0.06, 0.05, 2.2, P(-0.8, -0.6, 3.6), mat=mats['steel'], segs=5)
    ico('beacon', 0.18, P(-0.8, -0.6, 4.75), mat=mats['glow'])
    cyl('dish', 0.65, 0.15, 0.28, P(1.0, -1.5, 2.7), rot=(0.7, 0, 0), mat=mats['panel'], segs=10)
    for i in range(3):
        box(f'crate_{i}', (0.7, 0.7, 0.7), P(-3.2 + i * 0.8, -2.2, 0.5), mat=mats['dark'])
    for i in range(2):
        box(f'solar_{i}', (2.4, 1.4, 0.08), P(-3.6, 1.4 + i * 1.7, 1.0), rot=(0.35, 0, 0),
            mat=mats['glass'])


def build_lab(mats):
    box('pad', (9.4, 8.0, 0.22), P(0, 0, 0.11), mat=mats['concrete'])
    box('padstripe', (8.8, 0.16, 0.06), P(0, 3.85, 0.24), mat=mats['warn'])
    box('bunker', (7.2, 5.4, 2.2), P(0, -0.3, 1.32), mat=mats['panel'])
    box('lip', (7.8, 6.0, 0.3), P(0, -0.3, 2.42), mat=mats['dark'])
    box('roof', (7.9, 6.1, 0.22), P(0, -0.3, 2.68), mat=mats['hull'])
    box('tower', (2.6, 2.3, 1.9), P(0, -0.4, 3.55), mat=mats['hull2'])
    box('towerwindow', (2.1, 0.1, 0.5), P(0, 0.78, 3.55), mat=mats['glass'])
    box('rooftrim', (7.7, 0.12, 0.06), P(0, 2.72, 2.82), mat=mats['warn'])
    for side in (-1, 1):
        box(f'labwing_{side}', (2.2, 4.2, 2.6), P(3.9 * side, -0.6, 1.5), mat=mats['hull'])
        box(f'labwingwin_{side}', (0.08, 2.0, 0.5), P(5.02 * side, -0.6, 1.9), mat=mats['glass'])

    radar = empty('radar', loc=P(1.0, -1.5, 3.1))
    cyl('dishbase', 0.15, 0.15, 1.0, P(0, 0, 0.5), mat=mats['dark'], parent=radar, segs=6)
    cyl('dish', 0.75, 0.2, 0.28, P(0, 0, 1.15), rot=(0.7, 0, 0), mat=mats['panel'], parent=radar, segs=12)
    ico('feed', 0.09, P(0, 0.35, 1.35), mat=mats['glow'], parent=radar)

    orb = ico('orb', 0.42, P(0, 0.8, 4.75), mat=mats['glow'], subdiv=1)
    torus('orbring', 0.62, 0.05, P(0, 0.8, 4.75), mat=mats['warn'], segs_major=14, segs_minor=4)

    cyl('mast', 0.05, 0.04, 2.4, P(-1.0, -2.0, 4.4), mat=mats['steel'], segs=5)
    ico('mastlight', 0.1, P(-1.0, -2.0, 5.65), mat=mats['glow'])
    for i in range(2):
        box(f'container_{i}', (2.4, 1.6, 1.1), P(-3.6, 2.4 + i * 1.8, 0.66), mat=mats['hull'])
        box(f'contstripe_{i}', (2.44, 1.64, 0.12), P(-3.6, 2.4 + i * 1.8, 1.05), mat=mats['warn'])
    box('ramp', (2.8, 1.3, 0.14), P(0, 3.3, 0.5), rot=(-0.35, 0, 0), mat=mats['steel'])


def build_engineering(mats):
    box('pad', (9.4, 8.0, 0.22), P(0, 0, 0.11), mat=mats['concrete'])
    box('padstripe', (8.8, 0.16, 0.06), P(0, 3.85, 0.24), mat=mats['warn'])
    box('hall', (7.6, 5.6, 2.8), P(0, -0.4, 1.65), mat=mats['panel'])
    box('band', (7.66, 5.66, 0.3), P(0, -0.4, 2.35), mat=mats['dark'])
    box('roof', (8.1, 6.1, 0.26), P(0, -0.4, 3.2), mat=mats['dark'])
    box('rooftrim', (8.0, 0.12, 0.06), P(0, 2.66, 3.35), mat=mats['warn'])
    for side in (-1, 1):
        box(f'wing_{side}', (2.0, 4.0, 2.3), P(4.0 * side, -0.6, 1.35), mat=mats['hull'])
        box(f'wingwin_{side}', (0.08, 1.8, 0.45), P(5.0 * side, -0.6, 1.7), mat=mats['glass'])

    box('doorframe', (4.2, 0.22, 2.5), P(0, 2.32, 1.35), mat=mats['dark'])
    door = box('door', (3.7, 0.16, 2.15), P(0, 2.44, 1.2), mat=mats['steel'])
    for i in range(3):
        box(f'doorslat_{i}', (3.66, 0.06, 0.12), P(0, -0.09, -0.65 + i * 0.65), mat=mats['dark'], parent=door)
    box('header', (4.4, 0.24, 0.24), P(0, 2.4, 2.85), mat=mats['warn'])
    cyl('hoist', 0.03, 0.03, 1.5, P(0, 2.6, 3.5), mat=mats['dark'], segs=4)

    # Шестерня на крыше.
    cyl('gear', 1.0, 1.0, 0.18, P(0, -1.2, 3.55), mat=mats['warn'], segs=16)
    cyl('gearhub', 0.35, 0.35, 0.24, P(0, -1.2, 3.55), mat=mats['steel'], segs=10)
    for i in range(8):
        a = i * math.pi / 4
        box(f'geartooth_{i}', (0.5, 0.24, 0.2), P(math.cos(a) * 1.1, -1.2 + math.sin(a) * 1.1, 3.55),
            rot=(0, 0, -a), mat=mats['warn'])

    for i in range(2):
        cyl(f'pipe_{i}', 0.21, 0.21, 1.2, P(-2.4 + i * 1.2, -2.4, 3.4), mat=mats['rust'], segs=8)
    cyl('mast', 0.05, 0.04, 2.4, P(-2.9, -2.0, 4.4), mat=mats['steel'], segs=5)
    ico('mastlight', 0.1, P(-2.9, -2.0, 5.65), mat=mats['glow'])
    for i in range(2):
        box(f'crate_{i}', (0.9, 0.9, 0.8), P(4.0 + i * 0.2, 2.4 - i * 1.2, 0.55), rot=(0, 0, i * 0.6),
            mat=mats['rust'] if i == 0 else mats['dark'])
    box('emblem', (1.8, 0.08, 0.42), P(0, -2.66, 2.9), mat=mats['glow'])


def build_rear(mats):
    box('pad', (9.4, 8.0, 0.22), P(0, 0, 0.11), mat=mats['concrete'])
    box('padstripe', (8.8, 0.16, 0.06), P(0, 3.85, 0.24), mat=mats['warn'])
    box('bunker', (7.2, 5.4, 2.2), P(0, -0.3, 1.32), mat=mats['panel'])
    box('lip', (7.8, 6.0, 0.3), P(0, -0.3, 2.42), mat=mats['dark'])
    box('roof', (7.9, 6.1, 0.22), P(0, -0.3, 2.68), mat=mats['hull'])
    box('tower', (2.6, 2.3, 1.9), P(0, -0.4, 3.55), mat=mats['hull2'])
    box('towerwindow', (2.1, 0.1, 0.5), P(0, 0.78, 3.55), mat=mats['glass'])
    for side in (-1, 1):
        box(f'wing_{side}', (2.0, 4.2, 2.2), P(3.9 * side, -0.6, 1.3), mat=mats['hull'])
        box(f'wingwin_{side}', (0.08, 1.8, 0.45), P(4.92 * side, -0.6, 1.6), mat=mats['glass'])

    box('doorframe', (2.6, 0.2, 1.9), P(0, 2.42, 1.25), mat=mats['dark'])
    door = box('door', (2.1, 0.14, 1.6), P(0, 2.52, 1.25), mat=mats['steel'])
    for i in range(2):
        box(f'doorslat_{i}', (2.06, 0.06, 0.1), P(0, -0.08, -0.35 + i * 0.6), mat=mats['dark'], parent=door)
    box('header', (2.8, 0.22, 0.22), P(0, 2.46, 2.3), mat=mats['warn'])

    for i in range(3):
        box(f'container_{i}', (2.4, 1.6, 1.1), P(-3.4 + i * 0.5, 2.6 - i * 1.2, 0.66),
            rot=(0, 0, i * 0.15), mat=mats['hull'] if i != 1 else mats['rust'])
        box(f'contstripe_{i}', (2.44, 1.64, 0.12), P(-3.4 + i * 0.5, 2.6 - i * 1.2, 1.05),
            rot=(0, 0, i * 0.15), mat=mats['warn'])
    for i in range(2):
        box(f'solar_{i}', (2.4, 1.4, 0.08), P(3.5, 1.4 + i * 1.7, 1.2), rot=(0.35, 0, 0), mat=mats['glass'])
    cyl('mast', 0.05, 0.04, 2.6, P(0, -2.4, 4.4), mat=mats['steel'], segs=5)
    ico('mastlight', 0.1, P(0, -2.4, 5.75), mat=mats['glow'])
    box('emblem', (2.2, 0.08, 0.5), P(0, -2.66, 2.95), mat=mats['glow'])
    box('ramp', (2.8, 1.3, 0.14), P(0, 3.3, 0.5), rot=(-0.35, 0, 0), mat=mats['steel'])


# ------------------------------------------------------------------ декор

def build_rock(mats, variant):
    # Низкополигональные валуны: несколько икосаэдров разного размера.
    if variant == 1:
        parts = [(0.0, 0.0, 0.55, 1.0, (1.2, 1.0, 0.8), mats['rock']),
                 (0.85, 0.5, 0.25, 0.45, (1.1, 0.9, 0.8), mats['rock2'])]
    elif variant == 2:
        parts = [(-0.45, 0.15, 0.45, 0.8, (1.0, 1.15, 0.8), mats['rock']),
                 (0.55, -0.25, 0.35, 0.6, (1.15, 0.95, 0.8), mats['rock2']),
                 (0.1, 0.6, 0.2, 0.35, (1.0, 1.0, 0.8), mats['rock'])]
    else:
        parts = [(0.0, 0.0, 0.75, 0.9, (0.85, 0.85, 1.15), mats['rock2']),
                 (-0.6, 0.35, 0.35, 0.55, (1.2, 1.0, 0.75), mats['rock']),
                 (0.65, -0.2, 0.3, 0.5, (1.0, 1.2, 0.75), mats['rock2'])]
    for i, (x, f, u, radius, scale, mat) in enumerate(parts):
        ico(f'rockpart_{i}', radius, P(x, f, u), scale=scale,
            rot=(0.2 * i, 0.35 * i, 0.15 * i), mat=mat)


def build_crystal(mats):
    lathe('crystal', [(0.14, 0.0), (0.26, 0.28), (0.18, 0.62), (0.0, 1.0)],
          mat=mats['crystal'], segs=5)


def build_crate(mats):
    box('crate', (1.1, 1.1, 1.0), P(0, 0, 0.5), mat=mats['hull'])
    box('cratestripe', (1.12, 1.12, 0.14), P(0, 0, 0.68), mat=mats['warn'])
    box('cratelid', (1.16, 1.16, 0.1), P(0, 0, 1.03), mat=mats['dark'])
    for sx in (-1, 1):
        for sf in (-1, 1):
            box(f'cratebrace_{sx}_{sf}', (0.1, 0.1, 1.0), P(0.51 * sx, 0.51 * sf, 0.5), mat=mats['steel'])
    box('cratemark', (0.3, 0.05, 0.18), P(0, 0.56, 0.5), mat=mats['glow'])


def build_oil(mats):
    cyl('pool', 3.1, 3.0, 0.12, P(0, 0, 0.06), mat=mats['oil'], segs=16)
    torus('oilring', 3.9, 0.07, P(0, 0, 0.07), mat=mats['rust'], segs_major=24, segs_minor=4)
    for i in range(5):
        a = i * 1.257
        r = 0.6 + (i % 3) * 0.7
        ico(f'bubble_{i}', 0.3 + (i % 2) * 0.16, P(math.cos(a) * r, math.sin(a) * r, 0.1),
            scale=(1.0, 1.0, 0.35), mat=mats['oil'])
    for i in range(3):
        a = i * math.pi * 2 / 3 + 0.6
        x, f = math.cos(a) * 4.0, math.sin(a) * 4.0
        cyl(f'marker_{i}', 0.07, 0.07, 1.2, P(x, f, 0.6), mat=mats['steel'], segs=5)
        ico(f'oilcap_{i}', 0.11, P(x, f, 1.22), mat=mats['glow'])


# ------------------------------------------------------------------ экспорт

MODELS = [
    ('engineer.glb', lambda m: build_infantry(m, 'engineer')),
    ('marine.glb', lambda m: build_infantry(m, 'marine')),
    ('medic.glb', lambda m: build_infantry(m, 'medic')),
    ('scout.glb', build_scout),
    ('tank.glb', build_tank),
    ('artillery.glb', build_artillery),

    ('hq.glb', build_hq),
    ('power.glb', build_power),
    ('barracks.glb', build_barracks),
    ('factory.glb', build_factory),
    ('derrick.glb', build_derrick),
    ('turret.glb', build_turret),
    ('wall.glb', build_wall),
    ('depot.glb', build_depot),
    ('lab.glb', build_lab),
    ('engineering.glb', build_engineering),
    ('rear.glb', build_rear),

    ('rock1.glb', lambda m: build_rock(m, 1)),
    ('rock2.glb', lambda m: build_rock(m, 2)),
    ('rock3.glb', lambda m: build_rock(m, 3)),
    ('crystal.glb', build_crystal),
    ('crate.glb', build_crate),
    ('oil.glb', build_oil),
]


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export_model(filename):
    path = os.path.join(OUT_DIR, filename)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        export_yup=True,
        export_apply=False,
        export_animations=False,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
        export_extras=False,
        use_selection=False,
    )
    return path


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    only = set(sys.argv[sys.argv.index('--') + 1:]) if '--' in sys.argv else set()
    for filename, builder in MODELS:
        if only and filename not in only:
            continue
        reset_scene()
        mats = make_materials()
        builder(mats)
        path = export_model(filename)
        objects = len(bpy.data.objects)
        tris = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == 'MESH'
                   for p in o.data.polygons)
        print(f'[frontier] {filename}: objects={objects} tris={tris} -> {path}')


if __name__ == '__main__':
    main()
