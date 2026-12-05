from PIL import Image, ImageDraw
W,H=40,48
P=dict(
 K=(38,40,28),   # outline
 cap=(104,118,66), capL=(132,146,84), capD=(74,84,46), visor=(52,58,34),
 hair=(120,78,66), hairD=(86,54,48), pink=(190,84,92), pinkD=(150,62,72),
 skin=(244,232,208), skinS=(220,204,176), blush=(240,150,150),
 eye=(62,170,150), eyeD=(24,56,52), white=(255,255,255),
 mouth=(196,84,84),
 tie=(200,56,56), collar=(160,190,206),
 u=(96,110,60), uL=(122,138,78), uD=(66,76,42),
 gold=(222,200,112), belt=(196,186,146), beltD=(140,130,100),
 skirt=(70,80,46),
)
def new(): 
    im=Image.new('RGBA',(W,H),(0,0,0,0)); return im,ImageDraw.Draw(im)
def poly(d,pts,c): d.polygon(pts,fill=P[c])
def rect(d,x0,y0,x1,y1,c): d.rectangle([x0,y0,x1,y1],fill=P[c])
def px(d,x,y,c): d.point((x,y),fill=P[c])

def body(blink=False, mouth_open=False, flustered=False):
    im,d=new()
    # back hair
    poly(d,[(9,12),(30,12),(32,22),(30,31),(26,30),(13,30),(9,31),(8,22)],'hair')
    rect(d,8,18,10,30,'hairD'); rect(d,29,18,31,30,'hairD')
    # torso (jacket)
    poly(d,[(11,27),(29,27),(33,31),(33,40),(8,40),(8,31)],'u')
    rect(d,8,31,11,40,'uD')            # shadow side
    rect(d,29,28,34,41,'uL')           # right (viewer) arm hanging, lighter
    rect(d,33,30,34,41,'uD')
    rect(d,31,27,34,28,'gold')         # epaulette
    # collar + neck + tie
    rect(d,18,25,21,28,'skinS')
    poly(d,[(15,27),(19,27),(19,31),(17,30)],'collar')
    poly(d,[(24,27),(20,27),(20,31),(22,30)],'collar')
    rect(d,19,29,20,33,'tie'); px(d,19,34,'tie')
    # buttons + placket
    for y in (33,36,39): rect(d,19,y,20,y,'gold')
    rect(d,13,32,17,35,'uD'); rect(d,23,32,27,35,'uD')   # pockets
    px(d,15,32,'gold'); px(d,25,32,'gold')
    # belt
    rect(d,9,40,31,42,'belt'); rect(d,9,42,31,42,'beltD'); rect(d,19,40,21,42,'gold')
    # skirt
    poly(d,[(9,43),(31,43),(33,47),(7,47)],'skirt')
    # face
    poly(d,[(13,13),(26,13),(27,20),(25,26),(20,28),(15,26),(12,20)],'skin')
    rect(d,13,25,26,26,'skin')
    # bangs: brown with a pink streak
    poly(d,[(11,11),(29,11),(28,16),(24,14),(21,17),(18,14),(14,16),(12,18)],'hair')
    poly(d,[(13,12),(19,12),(18,15),(14,16)],'pink')
    poly(d,[(24,12),(28,12),(28,16),(25,15)],'pink')
    rect(d,10,16,12,26,'hair'); rect(d,27,16,29,26,'hair')
    px(d,11,22,'pink'); px(d,28,23,'pink')
    # cap
    poly(d,[(10,10),(30,10),(30,6),(26,2),(14,2),(10,6)],'cap')
    rect(d,12,3,28,4,'capL')
    rect(d,10,8,30,10,'capD')                              # band
    rect(d,12,11,28,11,'visor')                            # visor
    px(d,20,6,'gold'); px(d,19,7,'gold'); px(d,21,7,'gold'); px(d,20,8,'gold')  # star badge
    # eyes
    if blink or flustered:
        for x0 in (15,23):
            rect(d,x0,19,x0+3,19,'K'); px(d,x0,18,'K'); px(d,x0+3,18,'K') if flustered else None
    else:
        for x0 in (15,23):
            rect(d,x0,17,x0+3,17,'eyeD')
            rect(d,x0,18,x0+3,21,'eye')
            rect(d,x0+1,19,x0+2,21,'eyeD')
            px(d,x0+1,18,'white')
    # blush
    b=(14,24) if flustered else (14,24)
    for x0 in (14,24):
        rect(d,x0,22,x0+2,22,'blush')
        if flustered: rect(d,x0,23,x0+2,23,'blush')
    # mouth
    if mouth_open:
        rect(d,19,24,20,25,'mouth')
    else:
        rect(d,19,24,20,24,'mouth')
    # nose hint
    px(d,20,22,'skinS')
    return im

def arm():
    im,d=new()
    # upper arm: shoulder -> elbow (out to the left)
    poly(d,[(12,28),(10,36),(5,30),(1,22),(2,17),(6,16),(8,23)],'u')
    rect(d,3,23,6,29,'uD')
    # forearm: elbow -> hand at the cap brim
    poly(d,[(0,18),(3,14),(7,9),(10,10),(8,15),(5,20),(2,21)],'u')
    poly(d,[(3,14),(7,9),(8,10),(5,15)],'uL')
    rect(d,1,16,3,17,'pinkD')              # elbow patch
    # cuff + hand (fingertips on the brim)
    poly(d,[(6,8),(9,7),(11,9),(8,11)],'uD')
    poly(d,[(8,5),(11,4),(13,7),(11,10),(9,8)],'skin')
    px(d,12,8,'skinS'); px(d,12,9,'skinS')
    return im

def sheet(frames):
    s=Image.new('RGBA',(W*len(frames),H),(0,0,0,0))
    for i,f in enumerate(frames): s.paste(f,(i*W,0))
    return s
if __name__=='__main__':
    import os
    out='static/'
    normal=[body(),body(blink=True),body(mouth_open=True)]
    flus=[body(flustered=True),body(flustered=True,blink=True),body(flustered=True,mouth_open=True)]
    sheet(normal).save(out+'er_body.png'); sheet(flus).save(out+'er_body_blush.png')
    arm().save(out+'er_arm.png')
    # preview
    comp=body(); comp.alpha_composite(arm())
    big=Image.new('RGBA',(W*8*2,H*8),(145,180,174,255))
    big.alpha_composite(comp.resize((W*8,H*8),Image.NEAREST),(0,0))
    c2=body(flustered=True); c2.alpha_composite(arm())
    big.alpha_composite(c2.resize((W*8,H*8),Image.NEAREST),(W*8,0))
    big.save('/tmp/prev.png')
