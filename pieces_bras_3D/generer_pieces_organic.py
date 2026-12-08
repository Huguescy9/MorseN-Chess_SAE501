"""
Adapte l'« Organic Chess Set » de NTX9 (Thingiverse 3547967, licence CC BY-NC-SA 4.0) au bras Dobot.

Principe : la tête de chaque pièce (cheval, couronne, mitre, boule) garde ses proportions ;
seul le pied en spirale est tassé en hauteur. Base ramenée à 17 mm, tige Ø 8 ajoutée au sommet,
ancrée jusqu'à 4 mm du bas. Le haut de toutes les tiges est à la même hauteur (HAUT).

Lancer :  blender -b -P generer_pieces_organic.py
"""
import bpy, bmesh, os, math
from mathutils import Vector

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modeles_origine")   # modèles NTX9 d'origine
ICI = os.path.dirname(os.path.abspath(__file__))
BASE_D, TIGE_R, ZONE_PRISE = 17.0, 4.0, 10.5
#            fichier,                      début de la tête (fraction de hauteur), écrasement tête, hauteur visée du corps
PIECES = {
    "pion":     ("Pawn_Big_Head_r2.stl",       0.62, 1.00, 26),
    "tour":     ("Rook_Mod_2017-1.stl",        0.80, 1.00, 27),
    "cavalier": ("KNIGHT_360_BL-SW_Fix5c.stl", 0.55, 1.00, 31),   # base réduite à 15,5 mm pour que la tête tienne dans la case
    "fou":      ("Bishop_2018.stl",            0.60, 0.80, 32),
    "dame":     ("Q2019.stl",                  0.80, 1.40, 33),
    "roi":      ("KING-Scaled.stl",            0.78, 1.00, 35),
}
# agrandissement horizontal de la tête (au-dessus d'une fraction de hauteur), pour qu'elle reste plus large que la tige
TETE_XY = {"dame": [(0.845, 1.6, 0.02), (0.962, 2.0, 0.008)]}   # (fraction, facteur, demi-largeur de transition)
# Variante compacte (VARIANTE=compact) : corps 19 à 23 mm, tiges à 33 mm, base 16 mm, spirales plus tassées
VARIANTE = os.environ.get("VARIANTE", "")
if VARIANTE == "compact":
    BASE_D = 16.0
    PIECES = {
        "pion":     ("Pawn_Big_Head_r2.stl",       0.70, 0.95, 19),
        "tour":     ("Rook_Mod_2017-1.stl",        0.80, 1.00, 20),
        "cavalier": ("KNIGHT_360_BL-SW_Fix5c.stl", 0.55, 0.80, 22),
        "fou":      ("Bishop_2018.stl",            0.60, 0.65, 22),
        "dame":     ("Q2019.stl",                  0.80, 1.10, 22),
        "roi":      ("KING-Scaled.stl",            0.78, 0.90, 23),
    }
SUFFIXE = "_" + VARIANTE if VARIANTE else ""
HAUT = max(p[3] for p in PIECES.values()) + 10     # haut commun des tiges

bpy.ops.wm.read_factory_settings(use_empty=True)
DOSSIER_STL = os.path.join(ICI, "stl" + SUFFIXE); os.makedirs(DOSSIER_STL, exist_ok=True)

def tourner(nom, pts, seg=96):
    bm = bmesh.new(); anneaux = []
    for r, z in pts:
        anneaux.append([bm.verts.new((0, 0, z))] if r < 1e-6 else
                       [bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)])
    for a, b in zip(anneaux, anneaux[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg
            if len(a) == 1: bm.faces.new((a[0], b[k2], b[k]))
            elif len(b) == 1: bm.faces.new((a[k], a[k2], b[0]))
            else: bm.faces.new((a[k], a[k2], b[k2], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nom); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(nom, me); bpy.context.collection.objects.link(o); return o

def tige(z_contact):
    """broche Ø5 cachée dans la pièce (ancrage dès 4 mm), puis tige Ø8 posée sur le sommet :
    col, bague, zone de prise droite, bord arrondi"""
    R = TIGE_R; z_prise = HAUT - ZONE_PRISE
    pts = [(0, 4.0), (2.5, 4.0), (2.5, z_contact - 1.2), (R, z_contact - 1.2), (R, z_contact)]
    b = max(z_contact + 0.5, z_prise - 1.4)
    if b - z_contact > 2.5:
        for i in range(1, 11):
            u = i / 10; pts.append((R - 0.5 * math.sin(math.pi * u), z_contact + (b - z_contact) * u))
    else:
        pts.append((R, b))
    pts += [(R + 0.5, b + 0.15), (R + 0.8, b + 0.45), (R + 0.8, b + 0.95), (R + 0.5, b + 1.25), (R, b + 1.4)]
    rb = 1.6; pts.append((R, HAUT - rb))
    for i in range(1, 9):
        t = math.pi / 2 * i / 8; pts.append((R - rb + rb * math.cos(t), HAUT - rb + rb * math.sin(t)))
    pts.append((0, HAUT))
    return tourner("tige", pts)

objets = []
for i, (nom, (fichier, f_tete, k_tete, H_vise)) in enumerate(PIECES.items()):
    bpy.ops.wm.stl_import(filepath=os.path.join(SOURCE, fichier))
    o = bpy.context.selected_objects[0]; o.name = nom
    V = [v.co for v in o.data.vertices]
    z0 = min(v.z for v in V); H = max(v.z for v in V) - z0
    bas = [v for v in V if v.z < z0 + 1.5]
    cx = (min(v.x for v in bas) + max(v.x for v in bas)) / 2; cy = (min(v.y for v in bas) + max(v.y for v in bas)) / 2
    diam = max(max(v.x for v in bas) - min(v.x for v in bas), max(v.y for v in bas) - min(v.y for v in bas))
    s = (BASE_D - 1.5 if nom == 'cavalier' else BASE_D) / diam
    zh = f_tete * H                                    # début de la tête (hauteur d'origine)
    tete = (H - zh) * s * k_tete                       # hauteur de la tête une fois réduite
    k_pied = (H_vise - tete) / (zh * s)                # tassement du pied pour atteindre la hauteur visée
    for v in o.data.vertices:
        z = v.co.z - z0
        z2 = z * s * k_pied if z < zh else zh * s * k_pied + (z - zh) * s * k_tete
        kxy = 1.0
        if nom in TETE_XY:
            k_prec = 1.0
            for f, k, d in TETE_XY[nom]:
                a, b = (f - d) * H, (f + d) * H
                u = min(1.0, max(0.0, (z - a) / (b - a))); kxy += (k - k_prec) * u * u * (3 - 2 * u); k_prec = k
        v.co = Vector(((v.co.x - cx) * s * kxy, (v.co.y - cy) * s * kxy, z2))
    o.data.update()
    # la tige sort du sommet de la pièce, au-dessus de l'axe
    r_sommet = 4.6 if nom in ("dame", "roi") else 2.0   # dame, roi : la tige part au-dessus des pointes de la couronne
    pres = [v.co.z for v in o.data.vertices if v.co.x ** 2 + v.co.y ** 2 < r_sommet ** 2]
    z_contact = max(pres) - (0.3 if nom in ("dame", "roi") else 0.8)
    t = tige(z_contact)
    original = o.data.copy()
    for solveur in ('EXACT', 'MANIFOLD', 'FLOAT'):       # repli si un solveur échoue sur ce maillage
        o.data = original.copy()
        m = o.modifiers.new("u", 'BOOLEAN'); m.operation = 'UNION'; m.object = t; m.solver = solveur
        bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier="u")
        W = [v.co for v in o.data.vertices]
        if W and max(v.z for v in W) > HAUT - 0.5 and min(v.z for v in W) < 0.5:
            break
        print(f"   {nom} : union {solveur} ratée, essai suivant")
    bpy.data.objects.remove(t)
    def ouvertes(me):
        b = bmesh.new(); b.from_mesh(me); n = sum(1 for e in b.edges if not e.is_manifold); b.free(); return n
    essai = o.data.copy()                                          # nettoyage, gardé seulement s'il améliore
    bm = bmesh.new(); bm.from_mesh(essai)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.005); bmesh.ops.holes_fill(bm, edges=bm.edges, sides=12)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(essai); bm.free()
    if ouvertes(essai) < ouvertes(o.data): o.data = essai
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
    bpy.ops.wm.stl_export(filepath=os.path.join(DOSSIER_STL, nom + ".stl"), export_selected_objects=True)
    bm = bmesh.new(); bm.from_mesh(o.data); ouv = sum(1 for e in bm.edges if not e.is_manifold); bm.free()
    W = [v.co for v in o.data.vertices]
    print(f"PIECE {nom:9s} corps {H_vise} mm (pied tassé ×{k_pied:.2f}, tête ×{k_tete:.2f})  "
          f"encombrement Ø{2 * max(math.hypot(v.x, v.y) for v in W):.1f}  haut {max(v.z for v in W):.1f}  arêtes ouvertes {ouv}")
    o.location.x = i * 26; objets.append(o)
    if nom == 'cavalier': o.rotation_euler.z = math.radians(90)   # aperçu : cheval de profil

scn = bpy.context.scene
blanc = bpy.data.materials.new("blanc"); blanc.diffuse_color = (.92, .88, .80, 1)
for o in objets: o.data.materials.append(blanc)
bpy.ops.mesh.primitive_plane_add(size=800, location=(65, 0, 0))
scn.render.engine = 'BLENDER_WORKBENCH'
scn.display.shading.light = 'STUDIO'; scn.display.shading.color_type = 'MATERIAL'
scn.display.shading.show_shadows = True; scn.display.shading.show_cavity = True
scn.render.resolution_x, scn.render.resolution_y = 1800, 800
bpy.ops.object.camera_add(); cam = bpy.context.object; scn.camera = cam; cam.data.lens = 70
pos, cible = Vector((65, -330, 50)), Vector((65, 0, 22))
if VARIANTE == 'compact': pos, cible = Vector((65, -330, 50)), Vector((65, 0, 22))
cam.location = pos; cam.rotation_euler = (cible - pos).to_track_quat('-Z', 'Y').to_euler()
scn.render.filepath = os.path.join(ICI, "apercu_organic" + SUFFIXE + ".png"); bpy.ops.render.render(write_still=True)
scn.unit_settings.system = 'METRIC'; scn.unit_settings.scale_length = 0.001; scn.unit_settings.length_unit = 'MILLIMETERS'
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ICI, "pieces_bras_organic" + SUFFIXE + ".blend"))
