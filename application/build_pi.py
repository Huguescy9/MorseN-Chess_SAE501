"""
MorseN'Chess - fabrique la version pour la Raspberry Pi (Chromium 56, Raspbian Jessie).

Chromium 56 ne connaît pas : CSS Grid, `gap` en flexbox, `inset`, `?.`, `??`,
`{...objet}`, `.at()`, `Object.fromEntries`. Ce script part de index.html et produit
dist_pi/index.html compatible, sans toucher au fichier de travail.

Usage :  python build_pi.py
"""
import pathlib, re, shutil, subprocess

ICI = pathlib.Path(__file__).parent
DIST = ICI / "dist_pi"

POLYFILLS = r"""
// --- Compatibilité Chromium 56 (Raspberry Pi) ---
(function(){
  function at(i){ i = Math.trunc(i) || 0; if (i < 0) i += this.length; return i < 0 || i >= this.length ? undefined : this[i]; }
  if (!Array.prototype.at) Object.defineProperty(Array.prototype, 'at', {value: at, writable: true, configurable: true});
  if (!String.prototype.at) Object.defineProperty(String.prototype, 'at', {value: at, writable: true, configurable: true});
  if (!Object.fromEntries) Object.fromEntries = function(it){ var o = {}; Array.from(it).forEach(function(kv){ o[kv[0]] = kv[1]; }); return o; };
})();
"""

COMPAT_CSS = """
  /* --- Compatibilité Chromium 56 : pas de CSS Grid ni de gap en flexbox --- */
  #stage{display:block}
  html,body,button{font-family:Roboto,"Droid Sans","DejaVu Sans",sans-serif}
  #stage>header{position:absolute;left:0;top:0;width:800px;height:62px}
  #stage>aside{position:absolute;left:0;top:62px;width:346px;height:418px}
  #treeBox{position:absolute;left:346px;top:62px;width:454px;height:318px}
  #tap{position:absolute;left:362px;top:380px;width:422px;height:84px;margin:0}
  .prog i+i{margin-left:4px} .prog .step{margin-left:14px}
  .hr>*+*{margin-left:10px} .slots>*+*{margin-left:6px} .btns>*+*{margin-left:8px}
  aside>*+*{margin-top:6px} .ov>*+*{margin-left:2px} .end-row>*+*{margin-left:10px}
"""


def main():
    src = (ICI / "index.html").read_text(encoding="utf-8")

    # CSS : `inset` -> top/right/bottom/left, puis règles de mise en page compatibles
    src = re.sub(r"inset:0(?=[;}])", "top:0;right:0;bottom:0;left:0", src)
    src = src.replace("</style>", COMPAT_CSS + "</style>", 1)

    # La page de réglages du bras (reglages/) s'utilise sur un PC : son navigateur doit être récent
    src = src.replace('<button id="btnReglages" class="quit">Réglages du bras</button>', "", 1)

    # JavaScript : conversion par esbuild pour Chromium 56
    a = src.index("<script>") + len("<script>")
    b = src.rindex("</script>")
    tmp = ICI / "_build_tmp.js"
    tmp.write_text(src[a:b], encoding="utf-8")
    js = subprocess.run(
        ["npx", "--yes", "esbuild@0.24.0", str(tmp), "--target=chrome56", "--charset=utf8"],
        capture_output=True, text=True, encoding="utf-8", shell=True, check=True,
    ).stdout
    tmp.unlink()
    src = src[:a] + POLYFILLS + js + src[b:]

    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True)
    (DIST / "index.html").write_text(src, encoding="utf-8")
    for f in (ICI / "assets").iterdir():
        shutil.copy(f, DIST / "assets" / f.name)
    print("Version Raspberry Pi prête dans", DIST)


if __name__ == "__main__":
    main()
