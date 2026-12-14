import bpy,sys,os,math,random
from mathutils import Vector
from math import pi
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=int(os.getenv('SAMPLES','6'))
s.cycles.max_bounces=5
s.cycles.use_denoising=True
s.render.resolution_x=int(os.getenv('SIZE','760'))
s.render.resolution_y=s.render.resolution_x
s.render.film_transparent=True
s.world=bpy.data.worlds.new('studio')
s.world.use_nodes=True
s.world.node_tree.nodes['Background'].inputs[0].default_value=(.72,.78,.86,1)
s.world.node_tree.nodes['Background'].inputs[1].default_value=.46
s.view_settings.view_transform="AgX"
s.view_settings.look="AgX - Medium High Contrast"
s.render.image_settings.file_format='PNG'
def material(name,c,m=0,r=.4,emission=0):
    mat=bpy.data.materials.new(name);mat.use_nodes=True
    p=mat.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*c,1)
    p.inputs['Metallic'].default_value=m
    p.inputs['Roughness'].default_value=r
    if emission:
        p.inputs['Emission Color'].default_value=(*c,1)
        p.inputs['Emission Strength'].default_value=emission
    return mat
al=material('frost',(.63,.665,.70),.64,.33)
edge=material('pearl',(.84,.88,.93),.55,.25)
mid=material('gunmetal',(.19,.21,.24),.8,.36)
dark=material('plate',(.033,.04,.048),.53,.34)
deep=material('hole',(.003,.005,.009),.18,.6)
rubber=material('rubber',(.016,.024,.031),0,.67)
orange=material('tangerine',(1,.065,.001),.23,.32,.11)
warm=material('amber',(1,.13,.002),.24,.22,1.5)
led=material('led',(.16,1,.45),.18,.3,3.1)
paint=material('paint',(.13,.14,.16),.22,.51)
def finish(o,mat,b=0,segments=5):
    o.data.materials.append(mat)
    if b:
        m=o.modifiers.new('Bevel','BEVEL');m.width=b;m.segments=segments;m.harden_normals=True
        w=o.modifiers.new('Normal','WEIGHTED_NORMAL');w.keep_sharp=True
    return o
def box(x,y,z,a,b,c,mat,bev=0,angle=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z))
    o=bpy.context.object;o.dimensions=(a,b,c)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.rotation_euler.z=angle
    return finish(o,mat,bev)
def panel(x,y,z,w,l,h,r,mat,b=.02):
    pts=[]
    for i,(cx,cy) in enumerate([(w/2-r,l/2-r),(-w/2+r,l/2-r),(-w/2+r,-l/2+r),(w/2-r,-l/2+r)]):
        for j in range(13):
            a=(i+j/12)*pi/2
            pts.append((cx+r*math.cos(a),cy+r*math.sin(a)))
    n=len(pts)
    vertices=[(vx,vy,vz) for vz in (-h/2,h/2) for vx,vy in pts]
    faces=[list(reversed(range(n))), list(range(n,n*2))]+[(j,(j+1)%n,(j+1)%n+n,j+n) for j in range(n)]
    mesh=bpy.data.meshes.new('shell');mesh.from_pydata(vertices,[],faces)
    o=bpy.data.objects.new('shell',mesh);s.collection.objects.link(o);o.location=(x,y,z)
    for poly in mesh.polygons[2:]:poly.use_smooth=True
    return finish(o,mat,b)
def circle(x,y,z,r,h,mat,axis='z',b=.004):
    bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=h,vertices=40,location=(x,y,z))
    o=bpy.context.object
    if axis=='y':o.rotation_euler.x=pi/2
    if axis=='x':o.rotation_euler.y=pi/2
    return finish(o,mat,b)
def label(x,y,z,text,size,mat,axis='z'):
    bpy.ops.object.text_add(location=(x,y,z))
    o=bpy.context.object;o.data.body=text;o.data.size=size;o.data.space_character=1.18
    if axis=='y':o.rotation_euler.x=pi/2
    o.data.materials.append(mat)
def light(pos,energy,size,color=(1,1,1),width=None):
    bpy.ops.object.light_add(type='AREA',location=pos)
    o=bpy.context.object;o.data.energy=energy;o.data.color=color;o.data.size=size
    if width:o.data.shape='RECTANGLE';o.data.size_y=width
    o.rotation_euler=(Vector((0,0,1))-o.location).to_track_quat('-Z','Y').to_euler()
light((-4,-6,8),920,6.2,(1,.96,.91))
light((-1,7,6),700,5,(.84,.91,1),2.6)
light((5,-2,6),400,5,(1,1,1),1)
light((1,-4,.1),62,4,(.9,.94,1),1)
large=int(os.getenv('EXPLODE','1'))
gap=.54*large+.085*(1-large)
# precision isolated feet
for x in [-1.52,1.52]:
    for y in [-1.4,1.4]:
        circle(x,y,.095,.225,.18,rubber,b=.032)
panel(0,0,.2,3.89,3.59,.15,.34,dark,.035)
for i in range(3):
    z=.57+i*(.745+gap)
    panel(0,0,z,4.25,3.95,.628,.34,al,.06)
    panel(0,0,z-.221,4.257,3.957,.018,.34,edge,.005)
    if i<2:
        panel(0,0,z+.324,4.04,3.74,.06,.31,dark,.02)
        panel(0,0,z+.372,3.96,3.66,.078,.3,orange if i==1 else dark,.018)
        panel(0,0,z+.41,3.78,3.51,.032,.27,mid,.008)
        if large:
            panel(0,0,z+.44,3.53,3.25,.04,.28,dark,.008)
            for a in range(29):
                box((a-14)*.108,0,z+.489,.043,2.96,.091,mid,.007)
            panel(0,0,z+.746+gap-.33,3.95,3.67,.065,.31,rubber,.017)
    # ventilation
    for j in range(34):
        box(2.118,-1.418+j*.086,z+.014,.03,.043,.35,paint,.014)
        box(2.127,-1.418+j*.086,z+.015,.022,.031,.32,deep,.009)
    if i!=2:
        box(-.31,-1.965,z+.013,2.84,.062,.35,mid,.03)
        box(-.31,-1.99,z+.013,2.795,.031,.307,deep,.014)
        box(-.31,-2.013,z+.013,2.68,.048,.25,dark,.023)
        for a in range(20):
            box(-1.523+a*.071,-2.037,z+.013,.033,.019,.14,deep,.008)
        box(.73,-2.04,z+.014,.246,.02,.095,orange,.009)
        for a in range(3): circle(1.32+a*.138,-1.982,z+.018,.033,.033,led if a==0 else mid,'y')
    else:
        label(-1.61,-1.982,z-.046,'S T A T B E A M',.140,paint,'y')
        for a in range(2):
            box(.525+a*.359,-1.974,z+.019,.263,.036,.097,mid,.017)
            box(.525+a*.359,-1.988,z+.019,.216,.032,.067,deep,.015)
        circle(1.481,-1.972,z+.014,.175,.034,mid,'y',.011)
        circle(1.481,-1.992,z+.014,.143,.035,orange,'y',.019)
        circle(1.481,-2.01,z+.014,.045,.007,warm,'y',.002)
top=z+.315
panel(0,0,top,4.05,3.75,.01,.27,mid,.002)
panel(0,0,top+.005,4.023,3.721,.018,.26,al,.006)
for a in range(3):
    box((a-1)*.332,0,top+.016,.211,.535+.35*(a==1),.008,orange,.003,-.361)
for x in [-1.75,1.75]:
    for y in [-1.61,1.61]:
        circle(x,y,top+.013,.061,.006,mid,b=.002)
        circle(x,y,top+.019,.047,.008,al,b=.003)
        box(x,y,top+.024,.065,.013,.004,mid,.001,pi/4)
for j in range(19):
    box(1.01+.031*j,-1.608,top+.015,.008+.011*(j%3==0),.135,.005,mid)
label(-1.52,-1.66,top+.015,'01   /   SYSTEM MONITOR',.078,paint)
bpy.ops.object.camera_add()
cam=bpy.context.object;s.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=6.75
target=Vector((0,0,top*.50))
cam.location=target+Vector((6.6,-9.2,5.8 if large else 6.9))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
s.render.filepath=os.getcwd()+('/stack.png' if large else '/unit.png')
bpy.ops.render.render(write_still=True)
