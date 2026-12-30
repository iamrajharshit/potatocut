# scenes built from original CSS only
import textwrap
S=[];n=[0]
LOGO='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="PotatoCut"> <defs> <path id="p" d="M256 66C352 58 440 128 446 232C452 336 398 440 286 448C172 456 70 396 64 282C58 172 146 76 256 66Z"/> <clipPath id="l"><path d="M0 0H322L182 512H0Z"/></clipPath> <clipPath id="r"><path d="M322 0H512V512H182Z"/></clipPath> </defs> <g clip-path="url(#l)" transform="translate(-14 16)"><use href="#p" fill="#E3A93B"/><circle cx="142" cy="226" r="13" fill="#3B2417"/><circle cx="176" cy="342" r="10" fill="#3B2417"/><circle cx="214" cy="140" r="9" fill="#3B2417"/></g> <g clip-path="url(#r)" transform="translate(16 -14)"><use href="#p" fill="#F3C766"/><path d="M296 208L378 258L296 308Z" fill="#E5402B" stroke="#E5402B" stroke-width="14" stroke-linejoin="round"/></g> </svg>'
def clip(cls,s,d,tr,html="",style="",tag="div"):
    n[0]+=1
    S.append(f'<{tag} id="e{n[0]}" class="clip {cls}" data-start="{s}" data-duration="{d}" data-track-index="{tr}"'+(f' style="{style}"' if style else '')+f'>{html}</{tag}>')
# 1 captions in three languages 0-12 over video
def cap(txt,at,lang):
    clip("cap",at,4,10,"".join(f'<span lang="{lang}" style="--d:{.2+i*.33:.2f}s">{w}</span>' for i,w in enumerate(txt.split())))
cap("Just say it and the video gets edited",0,"en")
cap("बस बोलो और वीडियो एडिट हो जाएगा",4,"hi")
cap("Bas bolo aur video edit ho jayega",8,"hi-Latn")
clip("lower",.8,3,11,"<b>English</b><i>Captions</i>")
clip("lower",4.8,3,11,"<b>हिन्दी</b><i>Hindi captions</i>")
clip("lower",8.8,3,11,"<b>Hinglish</b><i>Roman captions</i>")
# 2 bar chart 5-10 entering by clock wipe
bars=[("Mon",35),("Tue",52),("Wed",48),("Thu",74),("Fri",96)]
clip("scene chart clock",12,5.9,2,"<h2>Views this week</h2><div class=bars>"+"".join(f'<div class=bar><em style="--h:{h}%;--d:{.7+i*.15:.2f}s"></em><small>{l}</small></div>' for i,(l,h) in enumerate(bars))+"</div>")
# 3 kinetic type 10-15 iris
clip("scene kin iris",17,5.9,3,"".join(f'<p style="--d:{.6+i*.35:.2f}s"><span>{w}</span></p>' for i,w in enumerate(["Cut","the","boring","parts"])))
# 4 code typing 15-20 slide
code=["editor.open('raw.mp4')","  .removeSilence()","  .addCaptions('hi')","  .render('reel.mp4')"]
clip("scene code slide",22,5.9,4,"<div class=win>"+"".join(f'<pre style="--n:{len(c)};--d:{.8+i*.9:.2f}s">{c}</pre>' for i,c in enumerate(code))+"</div>")
# 5 audiogram 20-25 zoom blur
import math
clip("scene audio zoom",27,5.9,5,"<h2>Episode 1</h2><div class=wave>"+"".join(f'<i style="--h:{25+70*abs(math.sin(i*1.7)*math.cos(i*.6)):.0f}%;--s:{.5+.4*abs(math.sin(i*2.3)):.2f}s"></i>' for i in range(28))+"</div><div class=prog><b></b></div>")
# 6 before/after split 25-30 stripes
clip("scene ba stripes",32,5.9,6,"<div class=before><u>Before</u></div><div class=after><u>After</u></div><div class=handle></div>")
clip("scene outro iris",37,3,7,LOGO+"<h1>PotatoCut</h1><h3>Runs even on your potato PC</h3>")
css=textwrap.dedent('''
@font-face{font-family:"Poppins Local";src:url(fonts/Poppins-ExtraBold.ttf);font-weight:700 900}
@font-face{font-family:"Poppins Local";src:url(fonts/Poppins-Medium.ttf);font-weight:100 600}
.scene.outro{background:#3b2417;color:#fff6e3;text-align:center;padding-top:480px}.outro svg{width:560px}.outro h1{font-size:150px;margin:30px 0 0}.outro h3{font-size:52px;font-weight:500;margin:10px 0;color:#f3c766}
*{box-sizing:border-box}html,body{margin:0;background:#000}
#stage{position:relative;width:1080px;height:1920px;overflow:hidden;font-family:"Poppins Local",Arial,sans-serif;--ink:#3b2417;--paper:#fff6e3;--hot:#e5402b;--cool:#e3a93b}
video,.scene{position:absolute;inset:0;width:100%;height:100%}video{object-fit:cover}
.scene{background:var(--paper);color:var(--ink);padding:260px 90px}
h2{font-size:96px;margin:0 0 80px;line-height:1.1}
.cap{position:absolute;left:80px;right:80px;top:820px;text-align:center;font-weight:800;font-size:112px;line-height:1.2;color:#fff;text-shadow:0 6px 24px #000a}
.cap span{display:inline-block;margin:0 14px;animation:word .35s cubic-bezier(.2,1.5,.4,1) var(--d) both}
.lower{position:absolute;left:80px;bottom:300px;padding:24px 40px;background:#fff;color:#3b2417;border-left:14px solid var(--hot);animation:lower .6s cubic-bezier(.2,.8,.2,1) both}
.lower b,.lower i{display:block;font-size:52px;font-style:normal}.lower i{font-size:36px;opacity:.7}
.bars{display:flex;gap:34px;align-items:flex-end;height:1050px}.bar{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;text-align:center}
.bar em{display:block;height:var(--h);background:var(--cool);border-radius:16px 16px 0 0;transform-origin:bottom;animation:grow .8s cubic-bezier(.2,1.2,.4,1) var(--d) both}.bar:last-child em{background:var(--hot)}.bar small{font-size:40px;padding-top:20px}
.kin{background:var(--hot);color:#fff}.kin p{margin:0;overflow:hidden;font-size:220px;font-weight:800;line-height:1.35}.kin span{display:block;animation:rise .7s cubic-bezier(.2,.8,.2,1) var(--d) both}
.code{background:#3b2417}.win{margin-top:380px;padding:70px 50px;border-radius:28px;background:#24150c;color:#f3c766}.win pre{font:46px/1.9 "DejaVu Sans Mono",Consolas,monospace;margin:0;width:calc(var(--n)*1ch);overflow:hidden;white-space:pre;animation:type .8s steps(24,end) var(--d) both}
.wave{display:flex;align-items:center;gap:12px;height:700px}.wave i{flex:1;height:var(--h);background:var(--cool);border-radius:20px;animation:beat var(--s) ease-in-out infinite alternate}
.prog{height:18px;background:#0002;border-radius:9px;margin-top:80px;overflow:hidden}.prog b{display:block;height:100%;background:var(--hot);transform-origin:left;animation:fillx 5s linear both}
.ba{padding:0}.before,.after{position:absolute;inset:0;background:linear-gradient(160deg,#6b7280,#374151)}.after{background:linear-gradient(160deg,#ffb703,#fb5607);animation:reveal 2.4s ease-in-out .9s both}
.ba u{position:absolute;top:200px;left:80px;font-size:90px;font-weight:800;text-decoration:none;color:#fff}.after u{left:auto;right:80px}.handle{position:absolute;top:0;bottom:0;width:12px;margin-left:-6px;background:#fff;animation:handle 2.4s ease-in-out .9s both}
/* transitions */
@property --a{syntax:"<angle>";inherits:false;initial-value:0deg}
.clock{-webkit-mask:conic-gradient(#000 var(--a),#0000 0);mask:conic-gradient(#000 var(--a),#0000 0);animation:clock .8s ease-in-out both}
.iris{animation:iris .7s cubic-bezier(.6,0,.2,1) both}.slide{animation:slide .6s cubic-bezier(.6,0,.2,1) both}.zoom{animation:zoom .5s cubic-bezier(.2,.8,.2,1) both}
@property --p{syntax:"<percentage>";inherits:false;initial-value:0%}
.stripes{-webkit-mask:repeating-linear-gradient(90deg,#000 0 calc(var(--p)*1.081),#0000 0 108px);animation:stripes .7s ease-in-out both}
@keyframes word{from{opacity:0;transform:translateY(40px) scale(.7)}}@keyframes lower{from{opacity:0;transform:translateX(-120%)}}
@keyframes grow{from{transform:scaleY(0)}}@keyframes rise{from{transform:translateY(110%)}}@keyframes type{from{width:0}}@keyframes beat{from{transform:scaleY(.35)}}@keyframes fillx{from{transform:scaleX(0)}}
@keyframes reveal{from{clip-path:inset(0 0 0 100%)}to{clip-path:inset(0 0 0 45%)}}@keyframes handle{from{left:100%}to{left:45%}}
@keyframes clock{from{--a:0deg}to{--a:360deg}}@keyframes iris{from{clip-path:circle(0 at 50% 50%)}to{clip-path:circle(75% at 50% 50%)}}@keyframes slide{from{transform:translateX(100%)}}@keyframes zoom{from{opacity:0;transform:scale(1.8);filter:blur(30px)}}
@keyframes stripes{from{--p:0px}to{--p:100px}}
''').replace('@property --p{syntax:"<percentage>";inherits:false;initial-value:0%}','@property --p{syntax:"<length>";inherits:false;initial-value:0px}')
open('index.html','w',encoding='utf-8').write(f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>PotatoCut starter templates</title><style>{css}</style></head><body>
<div id="stage" data-composition-id="starter" data-start="0" data-duration="40" data-width="1080" data-height="1920" data-no-timeline>
<video id="v" class="clip" data-start="0" data-duration="12.8" data-track-index="0" src="bg.mp4" muted playsinline></video>
'''+"\n".join(S)+"\n</div></body></html>\n")
