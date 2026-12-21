# Draws drawings/microsensor-schematic.svg. Usage: python cad/scripts/schematic.py drawings/microsensor-schematic.svg
import sys
o=[]; a=o.append
INK="#1d2733"; DIM="#6b7785"; RED="#c62828"; BLU="#1f5fbf"
P=40  # pin pitch
def t(x,y,s,size=15,anchor="start",fill=INK,w=400,style=""):
    a(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{w}" {style}>{s}</text>')
def line(pts,c=INK,w=2.2,dash=""):
    d=" ".join(f"{x},{y}" for x,y in pts)
    a(f'<polyline points="{d}" fill="none" stroke="{c}" stroke-width="{w}" {dash}/>')
def dot(x,y): a(f'<circle cx="{x}" cy="{y}" r="4.5" fill="{INK}"/>')
def nc(x,y): a(f'<path d="M{x-7} {y-7} L{x+7} {y+7} M{x+7} {y-7} L{x-7} {y+7}" stroke="{RED}" stroke-width="2.5"/>')
def gnd(x,y):
    line([(x,y),(x,y+14)]); 
    for i,wd in enumerate((14,9,4)): line([(x-wd,y+14+i*5),(x+wd,y+14+i*5)])
def pwr(x,y,label):
    line([(x,y),(x,y-16)]); line([(x-12,y-16),(x+12,y-16)],w=2.8); t(x,y-24,label,13,"middle",RED,700)
def block(x,y,w,title,sub,left=(),right=(),fill="#eef3f9"):
    n=max(len(left),len(right)); h=(n+1)*P
    a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{INK}" stroke-width="2"/>')
    t(x+w/2,y-24,title,16,"middle",INK,700); t(x+w/2,y-7,sub,12,"middle",DIM)
    pins={}
    for i,p in enumerate(left):
        if p is None: continue
        name,num=p; py=y+P*(i+1); line([(x-26,py),(x,py)])
        t(x+8,py+5,name,14); 
        if num: t(x-6,py-6,num,11,"end",DIM)
        pins[name]=(x-26,py)
    for i,p in enumerate(right):
        if p is None: continue
        name,num=p; py=y+P*(i+1); line([(x+w,py),(x+w+26,py)])
        t(x+w-8,py+5,name,14,"end")
        if num: t(x+w+6,py-6,num,11,"start",DIM)
        pins[name]=(x+w+26,py)
    return pins
def diode_h(x1,x2,y,ref="D1"):  # anode left, cathode right, centred
    cx=(x1+x2)/2; line([(x1,y),(cx-11,y)]); line([(cx+11,y),(x2,y)])
    a(f'<path d="M{cx-11} {y-11} L{cx-11} {y+11} L{cx+11} {y} Z" fill="{INK}"/>'); line([(cx+11,y-11),(cx+11,y+11)],w=2.8)
    t(cx,y-17,ref+" 1N4148",12,"middle",DIM)
def tag(x,y,s,c=DIM): t(x,y-7,s,11,"middle",c,400,'font-style="italic"')

W,H=1600,1420
a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif">')
a(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
t(40,48,"Microsensor nodes: schematic",28,"start",INK,700)
t(40,74,"One sensor per ESP32-C3 SuperMini. Pins as in firmware/microsensor/microsensor/config.h. ESP pin numbers are row A positions, counted from the USB-C end.",14,"start",DIM)

def supply(x,y,esp_usb):
    a(f'<rect x="{x}" y="{y}" width="150" height="70" rx="6" fill="#fff6e5" stroke="{INK}" stroke-width="2"/>')
    t(x+75,y+28,"12 V → 5 V",15,"middle",INK,700); t(x+75,y+48,"USB-C buck, ≥ 1 A",12,"middle",DIM)
    t(x+75,y-8,"house battery 12 V in",12,"middle",DIM)
    line([(x+150,y+35),(esp_usb[0],y+35),(esp_usb[0],esp_usb[1])] if abs(y+35-esp_usb[1])>1 else [(x+150,y+35),esp_usb],c=INK,w=4)
    t((x+150+esp_usb[0])/2,y+28,"USB-C cable",12,"middle",DIM)

# ---------- Panel 1: presence ----------
y0=120
a(f'<rect x="20" y="{y0-20}" width="{W-40}" height="625" rx="10" fill="none" stroke="#d5dbe3"/>')
t(40,y0+8,"Node 1 · Presence: ESP32-C3 + LD2410C radar",19,"start",BLU,700)
ex,ey,ew=470,y0+80,230
U1=block(ex,ey,ew,"U1 ESP32-C3 SuperMini","chip side up",
         left=[("USB-C 5V",""),None,None,None,None,None,None,None],
         right=[("5V","1"),("GND","2"),("IO3","5"),("IO2 (TX)","6"),("IO1 (RX)","7"),("3V3","3"),("IO4","4"),("IO7","row B 3")])
supply(60,U1["USB-C 5V"][1]-35,U1["USB-C 5V"])
rx=1080
R=block(rx,ey,200,"U2 HLK-LD2410C","24 GHz radar, antenna up",left=[("VCC",""),("GND",""),("OUT",""),("RX",""),("TX","")],fill="#e8f0fd")
for a_,b_,lab,c in (("5V","VCC","short wire (pin clipped)",RED),("GND","GND","short wire (pin clipped)",INK),("IO3","OUT","header pin, soldered through",INK),("IO2 (TX)","RX","header pin · UART 3.3 V, 256000 Bd",INK),("IO1 (RX)","TX","header pin · UART 3.3 V",INK)):
    p,q=U1[a_],R[b_]; line([p,q],c=c if c==RED else INK,w=3 if c==RED else 2.2); tag((p[0]+q[0])/2,p[1],lab)
nc(*U1["3V3"]); nc(*U1["IO4"]); t(U1["3V3"][0]+14,U1["3V3"][1]+5,"not connected (radar's clipped pins sit above)",12,"start",RED)
# LED
lx,ly=rx,ey+6*P+70
L=block(lx,ly,200,"D2 WS2812B module","glued in the LED bridge",left=[("DIN",""),("VDD",""),("GND",""),("DOUT","")],fill="#f3ecfa")
# shift: route IO7 to DIN
p=U1["IO7"]; q=L["DIN"]; line([p,(900,p[1]),(900,q[1]),q]); tag(800,p[1],"wire")
vy=L["VDD"][1]; pwr(860,vy,"+5V"); diode_h(860,L["VDD"][0],vy); 
gnd(L["GND"][0]-30,L["GND"][1]); line([(L["GND"][0]-30,L["GND"][1]),L["GND"]])
nc(*L["DOUT"])
# +5V / GND flags on ESP side for the LED
t(1320,U1["5V"][1]+5,"Radar needs 5 V; its UART is 3.3 V logic,",12,"start",DIM)
t(1320,U1["5V"][1]+22,"so it connects straight to the ESP.",12,"start",DIM)
t(1320,U1["IO3"][1]+5,"OUT high = someone there",12,"start",DIM)
t(1320,U1["IO2 (TX)"][1]+5,"IO2 is a strapping pin:",12,"start",DIM)
t(1320,U1["IO2 (TX)"][1]+22,"fine as the UART TX output.",12,"start",DIM)
t(1320,vy+5,"D1 drops the LED supply to ~4.3 V",12,"start",DIM)
t(1320,vy+22,"so 3.3 V data reads as a clean high.",12,"start",DIM)
t(1320,vy+39,"Stripe (cathode) toward the LED.",12,"start",DIM)
gnd(ex+ew/2,ey+9*P); t(ex+ew/2+20,ey+9*P+30,"all GNDs common",12,"start",DIM)

# ---------- Panel 2: air quality ----------
y1=775
a(f'<rect x="20" y="{y1-20}" width="{W-40}" height="630" rx="10" fill="none" stroke="#d5dbe3"/>')
t(40,y1+8,"Node 2 · Air quality: ESP32-C3 + SCD40",19,"start","#2e7d32",700)
ey2=y1+80
U3=block(ex,ey2,ew,"U3 ESP32-C3 SuperMini","chip side up",
         left=[("USB-C 5V",""),None,None,None,None,None,None],
         right=[("5V","1"),("GND","2"),("3V3","3"),("IO4 (SCL)","4"),("IO3 (SDA)","5"),None,("IO1","7")])
supply(60,U3["USB-C 5V"][1]-35,U3["USB-C 5V"])
S=block(rx,ey2+P,200,"U4 SCD40 module","CO₂ / temp / RH, I²C 0x62",left=[("GND",""),("VCC",""),("SCL",""),("SDA","")],fill="#e9f6ea")
for a_,b_,lab in (("GND","GND","header pin"),("3V3","VCC","header pin · 3.3 V keeps I²C at 3.3 V"),("IO4 (SCL)","SCL","header pin"),("IO3 (SDA)","SDA","header pin")):
    p,q=U3[a_],S[b_]; line([p,q]); tag((p[0]+q[0])/2,p[1],lab)
p=U3["5V"]; pwr(p[0]+30,p[1],"+5V"); line([p,(p[0]+30,p[1])]); t(p[0]+50,p[1]+5,"LED supply only",12,"start",DIM)
L2=block(rx,ey2+6*P+70,200,"D4 WS2812B module","glued in the LED bridge",left=[("DIN",""),("VDD",""),("GND",""),("DOUT","")],fill="#f3ecfa")
p=U3["IO1"]; q=L2["DIN"]; line([p,(900,p[1]),(900,q[1]),q]); tag(800,p[1],"wire")
vy2=L2["VDD"][1]; pwr(860,vy2,"+5V"); diode_h(860,L2["VDD"][0],vy2,"D3");
gnd(L2["GND"][0]-30,L2["GND"][1]); line([(L2["GND"][0]-30,L2["GND"][1]),L2["GND"]]); nc(*L2["DOUT"])
t(1320,S["VCC"][1]+5,"Module has its own I²C pull-ups.",12,"start",DIM)
t(1320,S["VCC"][1]+22,"Set the temperature offset on the",12,"start",DIM)
t(1320,S["VCC"][1]+39,"setup page (default 4.0 °C).",12,"start",DIM)
gnd(ex+ew/2,ey2+8*P); t(ex+ew/2+20,ey2+8*P+30,"all GNDs common",12,"start",DIM)
a('</svg>')
open(sys.argv[1],"w").write("\n".join(o))
