"""Independent surface-navigation presentation using the existing compass art."""
import json
from race_guidance_template import CSS,MARKUP,SCRIPT

LABEL="Surface coordinate navigation preview"
KEY="surfaceNavigation"

def surface_html(root,*,preview=False):
    html=(root/"experiments/overlay-renderer/navigation.html").read_text(encoding="utf-8")
    # Contextual race face, same window and layout identity. No target writes.
    html=html.replace("</style>",CSS+"\n</style>",1)
    html=html.replace('</div></section><div class="preview">','</div>'+MARKUP+'</section><div class="preview">',1)
    if html.count('id="raceFace"')!=1:raise ValueError("race face template marker missing")
    # Keep one shared, versioned compass implementation and no second asset.
    # The standalone instrument never renders a galaxy route, even at startup.
    marker="/* MONGREL_NAVIGATION_FIXTURE */"
    start=html.index(marker)
    end=html.index("</script>",start)
    frame={"schema":1,"connected":False}
    if preview:
        frame={"schema":1,"connected":True,"currentSystem":"Example system",
               "coordinateNavigation":{"id":"0"*32,"system":"Example system","body":"Example system A 1",
                "name":"Canyon entrance","state":"active","distance":3490,"bearing":90,"relative":42}}
    html=html[:start]+SCRIPT+"\nrenderSurfaceOrRace("+json.dumps(frame,ensure_ascii=True,allow_nan=False)+");\n"+html[end:]
    html=html.replace('aria-label="Navigation overlay preview"',f'aria-label="{LABEL}"',1)
    html=html.replace('<div class="kicker">FLIGHT</div>','<div class="kicker">PLANETARY</div>',1)
    if not preview:
        html=html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC PREVIEW · NO LIVE CONTROLS</div>',"")
    return html
