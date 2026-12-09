"""Small independent GTK/Cairo command-center reactor and live resource gauges."""
import math
from pathlib import Path

def sample(previous=None):
    try:
        cpu=[int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
        now=(sum(cpu),cpu[3]+cpu[4])
        busy=None if previous is None or now[0]<=previous[0] else max(0,min(100,100*(1-(now[1]-previous[1])/(now[0]-previous[0]))))
        mem={k:int(v.split()[0]) for k,v in (line.split(":",1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)}
        ram=100*(1-mem["MemAvailable"]/mem["MemTotal"])
        return now,busy,max(0,min(100,ram))
    except (OSError,ValueError,KeyError,IndexError,ZeroDivisionError):return None,None,None

def draw(cr,w,h,phase,state,cpu,ram):
    import cairo
    cr.set_source_rgb(.035,.035,.065);cr.paint()
    cx=w/2;cy=h*.37;r=min(w*.35,h*.24)
    purple=(.66,.48,.96)
    def line(a,b,width=1,alpha=.5):
        cr.set_source_rgba(*purple,alpha);cr.set_line_width(width);cr.move_to(*a);cr.line_to(*b);cr.stroke()
    cr.set_source_rgba(*purple,.20);cr.set_line_width(1)
    for k in range(1,4):
        cr.arc(cx,cy,r*k/3,0,math.tau);cr.stroke()
    glow=cairo.RadialGradient(cx,cy,0,cx,cy,r*.9);glow.add_color_stop_rgba(0,.62,.42,.95,.48);glow.add_color_stop_rgba(1,.14,.08,.35,0)
    cr.set_source(glow);cr.arc(cx,cy,r,0,math.tau);cr.fill()
    for k in range(3):
        cr.save();cr.translate(cx,cy);cr.rotate(phase*(1 if k%2==0 else -1)+k*math.pi/3);cr.scale(1,.35+k*.12)
        cr.set_source_rgba(*purple,.78-k*.16);cr.set_line_width(1.3);cr.arc(0,0,r*(.88+k*.06),0,math.tau);cr.stroke();cr.restore()
    for k in range(36):
        a=k*math.tau/36
        line((cx+math.cos(a)*r*1.10,cy+math.sin(a)*r*1.10),(cx+math.cos(a)*r*1.18,cy+math.sin(a)*r*1.18),1,.35)
    def label(text,x,y,size=11,center=False,alpha=.85):
        cr.select_font_face("Sans");cr.set_font_size(size);cr.set_source_rgba(.88,.83,1,alpha)
        if center:
            e=cr.text_extents(text);x-=e.width/2+e.x_bearing
        cr.move_to(x,y);cr.show_text(text)
    label("L U N A",cx,cy+5,16,True,1);label(state.upper(),cx,cy+r*1.48,10,True)
    for index,(name,value) in enumerate((("CPU",cpu),("RAM",ram))):
        y=h*.77+index*max(20,h*.10)
        label(name,12,y,10);label("--" if value is None else f"{value:.0f}%",w-44,y,10)
        cr.set_source_rgba(*purple,.13);cr.rectangle(12,y+5,w-24,3);cr.fill()
        if value is not None:
            cr.set_source_rgba(*purple,.8);cr.rectangle(12,y+5,(w-24)*value/100,3);cr.fill()
