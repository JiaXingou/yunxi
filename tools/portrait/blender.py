"""Build editable 月白 projects. Use bpy 4.5 LTS with the glTF importer.
    python blender.py <controls directory> <output directory> [--preview]
    blender -b -t 6 -P blender.py -- <controls directory> <output directory>
"""
import argparse
import base64
import json
import math
from pathlib import Path
import struct
import sys

import bpy
import addon_utils
from mathutils import Vector
import numpy as np


def read_glb(path):
    raw = path.read_bytes()
    size = struct.unpack_from('<I', raw, 12)[0]
    doc = json.loads(raw[20:20+size])
    def floats(i):
        acc = doc['accessors'][i]
        view = doc['bufferViews'][acc['bufferView']]
        assert acc['componentType'] == 5126 and 'byteStride' not in view
        n = acc['count'] * (3 if acc['type'] == 'VEC3' else 1)
        off = 28+size+view.get('byteOffset', 0)+acc.get('byteOffset', 0)
        return np.frombuffer(raw, '<f4', n, off)
    track = doc['animations'][0]['samplers'][0]
    blink = list(zip(floats(track['input']), floats(track['output'])))
    meshes = {m['name']: floats(m['primitives'][0]['attributes']['POSITION']).reshape(-1,3)
              for m in doc['meshes']}
    return meshes, blink


def driven(block, controller, props, expr, path='value'):
    drv = block.driver_add(path).driver
    drv.type = 'SCRIPTED'
    for var, name in props.items():
        item = drv.variables.new()
        item.name = var
        item.type = 'SINGLE_PROP'
        item.targets[0].id = controller
        item.targets[0].data_path = '["'+name+'"]'
    # Simple expressions work without enabling Python auto-execution.
    drv.expression = expr


def facial_rig(data, glb, title, controller=None):
    scene = bpy.context.scene
    mesh_positions, blink = read_glb(glb)
    root = controller or bpy.data.objects['Jinyi.Hua.Skin'].parent
    root.name = '照形 · '+title
    root.empty_display_type = 'CIRCLE'
    root.empty_display_size = .34
    root.show_in_front = True
    for name in ['sex', 'outfit']:
        if name in root:
            del root[name]
    for name in data['props'].values():
        root[name] = 0.0
        root.id_properties_ui(name).update(min=-1., max=1., default=0., precision=3,
                                           description='游戏照形的'+name+'，1 对应 +100')
    root['眨眼'] = 0.0
    root.id_properties_ui('眨眼').update(min=0., max=1., default=0., precision=3,
                                     description='同时驱动眼睑、泪线与睫毛，1 为完全闭眼')
    bases = {}
    for name,p in mesh_positions.items():
        obj = bpy.data.objects[name]
        xyz = np.empty(3*len(obj.data.vertices),dtype=np.float32)
        obj.data.vertices.foreach_get('co',xyz)
        bases[name] = xyz.reshape(-1,3)
        # Fail if a future importer reorders, merges or transforms vertices.
        np.testing.assert_allclose(bases[name], p[:,[0,2,1]]*[1,-1,1],rtol=0,atol=1.e-6)
        keys = obj.data.shape_keys
        if keys:
            keys.animation_data_clear()
            driven(keys.key_blocks['Blink'],root,{'b':'眨眼'},'b')
    for row in data['rows']:
        obj = bpy.data.objects[row['name']]
        assert len(obj.data.vertices) == row['count']
        if not obj.data.shape_keys:
            obj.shape_key_add(name='Basis',from_mix=False)
        label = data['props'][row['key']]
        channels = {'v':label}
        expr = 'v'
        if row['formula']=='temple':
            expr='max(0.0, 0.66*w+0.34*c)'
            channels={'w':data['props']['width'], 'c':data['props']['cheek']}
            label='鬓角 · 避让'
        elif row['formula']=='minus':
            label+=' −'
            expr='max(0.0,-v)'
        elif row['formula']=='plus':
            label+=' +'
            expr='max(0.0,v)'
        if row['kind']=='blink':
            expr='b*('+expr+')'
            channels['b']='眨眼'
            label+=' · 闭眼'
        block = obj.shape_key_add(name=label,from_mix=False)
        block.slider_min = -1.
        rows = np.frombuffer(base64.b64decode(row['rows']),'<f4').reshape(-1,4)
        xyz = bases[obj.name].copy()
        xyz[rows[:,0].astype(int)] += rows[:,[1,3,2]]*[1,-1,1]
        block.data.foreach_set('co',xyz.ravel())
        driven(block,root,channels,expr)
    if controller is not None:
        return root
    scene.frame_start=0
    scene.render.fps=24
    scene.frame_end=round(blink[-1][0]*scene.render.fps)-1
    for t,value in blink:
        root['眨眼']=float(value)
        root.keyframe_insert(data_path='["眨眼"]',frame=float(t)*scene.render.fps)
    action=root.animation_data.action
    action.name=title+' · 眨眼'
    for fcurve in action.fcurves:
        for p in fcurve.keyframe_points:
            p.interpolation='LINEAR'
    scene.frame_set(0)
    bpy.context.view_layer.update()
    return root


def standing_poses(build, controls, title, root):
    """Keep the two sleeve cuts, UVs, vertex colors and normals intact.

    Share the face controls, animation, materials and identical meshes.
    Interpolating the pose would pull the hands through the dress.
    """
    folded = {obj.name:obj for obj in root.children if obj.type=='MESH'}
    for name, obj in folded.items():
        obj.name = name+' · 合手'
    alt = build/'f-drape.glb'
    result = bpy.ops.import_scene.gltf(filepath=str(alt),merge_vertices=False,import_shading='NORMALS')
    assert 'FINISHED' in result
    temp = bpy.data.objects['Jinyi.Hua.Skin'].parent
    assert set(folded)=={obj.name for obj in temp.children if obj.type=='MESH'}
    facial_rig(controls,alt,title,controller=root)
    root['垂袖'] = False
    root.id_properties_ui('垂袖').update(default=False,description='开启垂袖，关闭合手。可在任意机位切换。')
    # Only the color stream differs for the hair and belt stones.
    for name, main in folded.items():
        other = bpy.data.objects[name]
        if name in ('Jinyi.Hua.Eye','Jinyi.Hua.Lash','Jinyi.Hua.Rim',
                    'Jinyi.Finesse','Jinyi.Yin.metal','Jinyi.silk'):
            bpy.data.objects.remove(other,do_unlink=True)
        else:
            other.parent = root
            other.name = name+' · 垂袖'
            assert len(other.data.materials)==len(main.data.materials)==1
            other.data.materials[0] = main.data.materials[0]
            for channel in ('hide_viewport','hide_render'):
                driven(main,root,{'v':'垂袖'},'v',channel)
                driven(other,root,{'v':'垂袖'},'1-v',channel)
        main.name = name
    bpy.data.objects.remove(temp,do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)
    root.update_tag()
    bpy.context.view_layer.update()


def materials():
    # Blender's principled materials use a different light response from
    # the live game. Preserve the packed color maps and the ambient colors.
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        p = mat.node_tree.nodes.get('Principled BSDF')
        if p is None:
            continue
        def put(name, value):
            p.inputs[name].default_value=value
        if mat.name.endswith(('.Hua.Skin','.skin')):
            put('Subsurface Weight',.089)
            put('Subsurface Radius',(1.,.46,.32))
            put('Subsurface Scale',.00175)
            put('Specular IOR Level',.22)
            put('Roughness',.56)
            # Mild skin chroma compensation for the AgX shoulder.
            color=p.inputs['Base Color']
            if color.is_linked:
                source=color.links[0].from_socket
                tint=mat.node_tree.nodes.new('ShaderNodeHueSaturation')
                tint.inputs['Saturation'].default_value=1.165
                tint.location=(p.location.x-220.,p.location.y+165.)
                mat.node_tree.links.new(source,tint.inputs['Color'])
                mat.node_tree.links.new(tint.outputs['Color'],color)
        elif mat.name.endswith('.Eye'):
            put('Roughness',.218)
            put('Coat Weight',.44)
            put('Coat Roughness',.14)
        elif mat.name.endswith(('.hair','.Finesse')):
            put('Anisotropic',.35)
            put('Roughness',.52)
            put('Specular IOR Level',.149)
            put('Sheen Weight',.016)
            strand=mat.node_tree.nodes.new('ShaderNodeTangent')
            strand.direction_type='UV_MAP'
            strand.uv_map='UVMap'
            strand.location=(-230,-470)
            mat.node_tree.links.new(strand.outputs[0],p.inputs['Tangent'])
        elif not mat.name.startswith('Jinyi.Hua.') and p.inputs['Metallic'].default_value<.15:
            put('Sheen Weight',.078)
            put('Sheen Roughness',.51)


def studio(title):
    scene=bpy.context.scene
    scene.name='云息 · '+title
    scene.unit_settings.system='METRIC'
    scene.render.engine='CYCLES'
    scene.cycles.samples=48
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=5
    scene.cycles.transparent_max_bounces=20
    scene.cycles.sample_clamp_indirect=3.0
    scene.render.resolution_x=1440
    scene.render.resolution_y=1920
    scene.render.resolution_percentage=100
    scene.render.filepath='//'+title+'-预览.png'
    scene.render.image_settings.file_format='PNG'
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=-1.16
    scene.world=bpy.data.worlds.new('素绫')
    scene.world.use_nodes=True
    sky=scene.world.node_tree.nodes.get('Background')
    sky.inputs[0].default_value=(.774,.804,.91,1.)
    sky.inputs[1].default_value=.259
    stage=bpy.data.collections.new('照形 · 摄影棚')
    scene.collection.children.link(stage)
    def aim(name,data,at,target):
        obj=bpy.data.objects.new(name,data)
        stage.objects.link(obj)
        obj.location=at
        obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
        return obj
    def camera(name,angle,h,span,dy=0.,pitch=0.):
        cam=bpy.data.cameras.new(name)
        cam.type='ORTHO'
        cam.ortho_scale=span
        cam.clip_start=.1
        cam.clip_end=30.
        cam.passepartout_alpha=1.
        cam.display_size=.17
        a=math.radians(angle)
        b=math.radians(pitch)
        at=(4.6*math.sin(a)*math.cos(b),dy-4.6*math.cos(a)*math.cos(b),h+4.6*math.sin(b))
        return aim(name,cam,at,(0,dy,h))
    scene.camera=camera('01 · 全身',0,.904,2.02,0.,3.1)
    camera('02 · 正面',0,1.593,.49)
    camera('03 · 侧面',90,1.598,.49,.035)
    camera('04 · 背面',180,.904,2.02,0.,3.1)
    camera('05 · 斜侧',35,1.593,.49,.007,-3.)
    camera('06 · 衣饰',22,1.065,.994)
    def lamp(name,power,size,at,color):
        data=bpy.data.lights.new(name,'AREA')
        data.energy=power
        data.shape='DISK'
        data.size=size
        data.color=color
        aim(name,data,at,(0,0,1.24))
    lamp('主光',134.,1.95,(-1.64,-2.12,2.7),(1.,.91,.847))
    lamp('柔光',52.,2.05,(1.92,-1.86,1.77),(.784,.865,1.))
    lamp('轮廓右',158.,1.74,(1.8,1.68,2.92),(.84,.906,1.))
    lamp('轮廓左',98.,1.64,(-1.71,1.65,2.55),(1.,.881,.814))
    mesh=bpy.data.meshes.new('无缝地台')
    y=[(-14,-.00001),(.85,-.00001)]
    for i in range(1,22):
        a=i/21*math.pi/2
        y.append((.85+1.6*math.sin(a),1.59999-1.6*math.cos(a)))
    y.append((2.45,12.))
    pts=[(x,b,c) for b,c in y for x in (-10,10)]
    mesh.from_pydata(pts,[],[(i,i+1,i+3,i+2) for i in range(0,len(pts)-2,2)])
    for p in mesh.polygons:
        p.use_smooth=True
    ground=bpy.data.objects.new('素绫',mesh)
    stage.objects.link(ground)
    paper=bpy.data.materials.new('素绫')
    paper.use_nodes=True
    white=paper.node_tree.nodes.get('Principled BSDF')
    white.inputs['Base Color'].default_value=(.632,.619,.672,1.)
    white.inputs['Roughness'].default_value=.92
    white.inputs['Emission Color'].default_value=(.61,.628,.699,1.)
    # The white cyc is a photographic backdrop. Make the brighter
    # background visible to the camera only, preserving contact shadows.
    rays=paper.node_tree.nodes.new('ShaderNodeLightPath')
    rays.location=(-600,-240)
    power=paper.node_tree.nodes.new('ShaderNodeMath')
    power.operation='MULTIPLY'
    power.inputs[1].default_value=.51
    power.location=(-315,-263)
    paper.node_tree.links.new(rays.outputs['Is Camera Ray'],power.inputs[0])
    paper.node_tree.links.new(power.outputs[0],white.inputs['Emission Strength'])
    ground.data.materials.append(paper)
    # Omit the cyclorama from the modelling viewport only.
    ground.hide_set(True)
    ground.hide_select=True
    for ob in stage.objects:
        if ob.type=='LIGHT':
            ob.hide_select=True
    return scene


def save_project(build,out,sex,preview):
    title='青白男修' if sex=='m' else '月华清'
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    addon_utils.enable('io_scene_gltf2')
    glb=build/(sex+'.glb')
    result=bpy.ops.import_scene.gltf(filepath=str(glb),merge_vertices=False,import_shading='NORMALS')
    assert 'FINISHED' in result
    controls=json.loads((build/(sex+'.controls.json')).read_text(encoding='utf8'))
    assert controls['sex']==sex
    root=facial_rig(controls,glb,title)
    if sex=='f':
        standing_poses(build,controls,title,root)
    materials()
    scene=studio(title)
    bpy.ops.object.select_all(action='DESELECT')
    root.select_set(True)
    bpy.context.view_layer.objects.active=root
    for screen in bpy.data.screens:
        if screen.name!='Layout':
            continue
        for area in screen.areas:
            if area.type=='VIEW_3D':
                s=area.spaces.active
                s.overlay.show_overlays=False
                s.region_3d.view_perspective='CAMERA'
                s.region_3d.view_camera_zoom=2.
                s.region_3d.view_distance=2.8
                s.region_3d.view_location=(0.,0.,.95)
                s.shading.type='MATERIAL'
                s.shading.studio_light='studio.exr'
            if area.type=='PROPERTIES':
                area.spaces.active.context='OBJECT'
    notes=bpy.data.texts.new('使用说明')
    notes.write('云息 · '+title+'「月白」\n\n'
                '在大纲里选择“照形 · '+title+'”。打开对象属性下的自定义属性，编辑十项五官。'
                '数值范围为 −1 到 1，乘 100 即为游戏滑杆值。\n'
                '第 0 帧为中性造型。播放时间轴可看眨眼。眼睑、睫毛与泪线由同一条曲线驱动。\n'
                '摄影棚内有六台相机。选相机后按 Ctrl + 数字键盘 0 切换。F12 使用 Cycles 渲染。'
                '材质预览、Cycles 与游戏的光照有差异。\n'
                '衣装和配饰按材质分组。角色为站姿，未绑定全身骨骼，未模拟游戏中的风和呼吸。\n')
    if sex=='f':
        notes.write('自定义属性中的“垂袖”可在合手和垂袖之间切换。两种站姿共享五官滑杆和眨眼。'
                    '手工修改躯干或衣袖网格时，请分别检查两套站姿。\n')
    bpy.ops.file.pack_all()
    assert all(i.packed_file for i in bpy.data.images if i.type=='IMAGE')
    target=out/(title+'-月白.blend')
    bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
    print('Saved',target)
    if preview:
        scene.render.resolution_percentage=50
        scene.cycles.samples=8
        for key in ['01','05']:
            scene.camera=next(o for o in scene.objects if o.type=='CAMERA' and o.name.startswith(key))
            scene.render.filepath=str(out/(sex+'-'+key+'.png'))
            bpy.ops.render.render(write_still=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('build',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--preview',action='store_true')
    ap.add_argument('--sex',choices=['m','f','both'],default='both')
    args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
    args.out.mkdir(exist_ok=True,parents=True)
    for actor in ('mf' if args.sex=='both' else args.sex):
        save_project(args.build.resolve(),args.out.resolve(),actor,args.preview)
