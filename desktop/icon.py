"""Create the notebook's multi-resolution Windows icon."""
from pathlib import Path
from PIL import Image, ImageDraw

im=Image.new("RGBA",(256,256))
draw=ImageDraw.Draw(im)
draw.rounded_rectangle((7,7,248,248),radius=69,fill="#5859cf")
draw.rounded_rectangle((59,60,196,172),radius=21,fill="white")
draw.polygon(((72,154),(72,202),(137,157)),fill="white")
for width,y in ((70,103),(41,134)):
    draw.rounded_rectangle((93,y-7,93+width,y+7),radius=6,fill="#5859cf")
im.save(Path(__file__).with_name("notebook.ico"),sizes=[(i,i) for i in [16,20,24,32,40,48,64,96,128,256]])
