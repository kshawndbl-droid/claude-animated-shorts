# Render a library set plate: a lit Blender still + the cam.json the 2D cast is drawn through (+ optional layers).
# usage:
#   .venv-bpy/bin/python tools/kz-set.py -- --set village --period 1800s --light golden --cam wide [--heading 0]
#        [--stage x,y] [--seed 1] [--quality preview|final|push] [--out out/sets/<name>/] [--layers depth,fg,flicker]
#        [--lit 1] [--season summer|autumn|winter] [--kind ...] [--dist m --height m --lens mm --side m --aim m]
# Writes <out>/plate.png, cam.json, set.json (+ depth.png, fg.png, plate_hi.png / plate_lo.png for fire/lamp flicker).
# Same arguments = same image (seeded), so tools/kz.py can cache plates by a hash of the arguments + library code.
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "library", "blender"))
from kaizen import core, lighting, sets  # noqa: E402

a = core.arg
t0 = time.time()
sc = core.reset()
name = a("--set", "village")
kw = {}
for k in ("period", "season", "kind", "detail"):
    if a("--" + k):
        kw[k] = int(a("--" + k)) if k == "detail" else a("--" + k)
if a("--seed"):
    kw["seed"] = int(a("--seed"))
light = a("--light", "golden")
night = light in ("night_moon", "dusk", "candle", "storm")
if name in ("village", "street"):
    kw["lit"] = bool(int(a("--lit", "1" if night else "0")))
marks = sets.RECIPES[name](sc, **kw)
lt = lighting.apply(sc, light, azimuth=float(a("--sun", "nan")) if a("--sun") else None,
                    exposure=float(a("--exposure")) if a("--exposure") else None)
q = core.render_settings(sc, a("--quality", "preview"), exposure=sc.view_settings.exposure)
stage = tuple(float(v) for v in a("--stage").split(",")) + (0.0,) if a("--stage") else marks["stage"]
stage = stage[:3]
f = lambda k: float(a(k)) if a(k) else None  # noqa: E731
loc, look, lens = core.preset_camera(stage, a("--cam", "wide"), float(a("--heading", str(marks.get("heading", 0.0)))),
                                     side=f("--side"), dist=f("--dist"), height=f("--height"), lens=f("--lens"), aim=f("--aim"))
cam = core.camera(sc, loc, look, lens, fstop=f("--fstop") or core.preset_fstop(a("--cam", "wide")), focus=(stage[0], stage[1], stage[2] + 1.0))
out = a("--out", f"out/sets/{name}/")
os.makedirs(out, exist_ok=True)
core.write_cam(cam, os.path.join(out, "cam.json"))
layers = (a("--layers") or "").split(",")
if "sky" in layers:
    # the sky is drawn in 2D (gradient, sun glow, moving clouds): the plate keeps alpha where the sky is
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
if "wind" in layers:
    # living vegetation: back.png = the set with plants invisible to the camera (they still cast shadows and show in
    # reflections), veg.png = only the plants. Remotion sways veg over back; plate.png is their still composite.
    core.render_hidden(sc, os.path.join(out, "back.png"))
    core.render_only(sc, os.path.join(out, "veg.png"))
    import subprocess
    subprocess.run(["python3", "-c", "import sys;from PIL import Image;b=Image.open(sys.argv[1]).convert('RGBA');"
                    "b.alpha_composite(Image.open(sys.argv[2]).convert('RGBA'));b.save(sys.argv[3])",
                    *(os.path.join(out, f) for f in ("back.png", "veg.png", "plate.png"))], check=True)
else:
    core.render_to(sc, os.path.join(out, "plate.png"))
sc.render.film_transparent = False
sc.render.image_settings.color_mode = "RGB"
flick = [l for l in marks.get("lights", []) if l.energy > 0]
if "flicker" in layers and flick:
    core.render_variant(sc, os.path.join(out, "plate_hi.png"), flick, 1.35)
    core.render_variant(sc, os.path.join(out, "plate_lo.png"), flick, 0.7)
if "veg" in layers and "wind" not in layers:
    core.render_only(sc, os.path.join(out, "veg.png"))
if "depth" in layers:
    core.render_depth(sc, os.path.join(out, "depth.png"))
if "fg" in layers:
    core.render_foreground(sc, os.path.join(out, "fg.png"), cam, float(a("--near", "4")))
P = lighting.PRESETS[light]
sun_dir = None
if P["sun"]:
    import math as _m
    el, az = P["sun"][0], float(a("--sun")) if a("--sun") else P["sun"][1]
    # direction TOWARD the sun (opposite to the light's travel)
    sun_dir = [-_m.sin(_m.radians(az)) * _m.cos(_m.radians(el)), -_m.cos(_m.radians(az)) * _m.cos(_m.radians(el)), _m.sin(_m.radians(el))]
sky = dict(zenith=list(P["sky"][0]), horizon=list(P["sky"][1]), exposure=sc.view_settings.exposure, sun=sun_dir,
           sun_col=list(P["sun"][3]) if P["sun"] else None, stars=bool(P.get("stars")))
info = dict(set=name, args=core.ARGS, light=light, quality=q, sky=sky, stage=list(stage), cam=dict(loc=list(loc), look=list(look), lens=lens),
            marks={k: (list(v) if isinstance(v, tuple) else v) for k, v in marks.items() if k in ("stage", "door", "fire", "jetty", "path", "heading", "chimneys")},
            seconds=round(time.time() - t0, 1))
json.dump(info, open(os.path.join(out, "set.json"), "w"), indent=1)
print("done", out, info["seconds"], "s")
