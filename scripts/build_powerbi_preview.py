"""Render a labeled preview from real mart aggregates. This is not a Power BI render."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image,ImageDraw,ImageFont
from scripts.powerbi_parity import rows,metrics
state=[r for r in rows() if r['scope']=='state']
img=Image.new('RGB',(1280,720),'white'); d=ImageDraw.Draw(img)
try:
 title=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',34)
 font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',20)
 small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',16)
except: title=font=small=ImageFont.load_default()
d.text((40,30),'Texas Flood Insurance Exposure and Loss',fill='#12355b',font=title)
d.text((40,78),'Preview from real Snowflake mart data. Not a Power BI Desktop render.',fill='#555555',font=font)
cards=[('2017 loss ratio proxy','26.108'),('2017 excl Harvey period','0.046'),('Harvey period net paid','$9.053B'),('Claims as of','2026-11-16')]
for i,(a,b) in enumerate(cards):
 x=40+i*305; d.rounded_rectangle((x,125,x+280,235),radius=14,fill='#eaf2f8',outline='#12355b')
 d.text((x+18,145),a,fill='#333333',font=small); d.text((x+18,180),b,fill='#12355b',font=title)
# bars ex-harvey ratio by year, capped visual scale 2.2
d.text((40,275),'Loss ratio proxy excluding Harvey period claims, by loss year',fill='#12355b',font=font)
base=620; maxv=2.2
for i,r in enumerate(state):
 v=metrics(r)['loss_ratio_proxy_excl_harvey']; h=min(v,maxv)/maxv*280; x=60+i*108
 d.rectangle((x,base-h,x+62,base),fill='#2e86ab')
 d.text((x,base+8),r['calendar_year'],fill='#333333',font=small)
 d.text((x,base-h-24),f'{v:.2f}',fill='#333333',font=small)
d.text((40,665),'2024 developing paid to date. 2025 immature paid to date. County ratios suppressed below 50 earned unit years or $25,000 earned premium.',fill='#555555',font=small)
img.save('docs/assets/powerbi_preview.png')
print('docs/assets/powerbi_preview.png')
