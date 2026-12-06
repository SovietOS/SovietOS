"""Calculator + graphing page rendered inside the VIEWER iframe (CRT / phosphor style).

Everything runs client-side with its own small expression parser (no eval).
Opened by the terminal commands `calc` (no arguments) and `graph [f(x); g(x)]`.
"""
import html
import json

CALC_CSS = """
.tabs{display:flex;gap:0;background:var(--sos-panel);border-bottom:1px solid var(--sos-line);flex:none}
.tab{flex:1;padding:7px 4px;text-align:center;cursor:pointer;font-size:12px;letter-spacing:1px;color:var(--sos-dim);
  border:0;border-right:1px solid var(--sos-line);background:var(--sos-panel);font-family:inherit}
.tab.active{background:var(--sos-fg);color:var(--sos-bg);font-weight:bold}
.pane{flex:1;min-height:0;display:none;flex-direction:column}
.pane.active{display:flex}
#calc{padding:8px;gap:6px;overflow:auto}
.disp{background:var(--sos-bg);border:1px solid var(--sos-line);padding:6px 8px}
#expr{width:100%;background:transparent;border:0;outline:0;color:var(--sos-fg);font:inherit;font-size:18px}
#res{text-align:right;font-size:26px;min-height:34px;color:var(--sos-soft);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#res.err{color:var(--sos-red);font-size:14px;white-space:normal}
.keys{display:grid;grid-template-columns:repeat(5,1fr);gap:4px}
.keys .btn{padding:9px 0;font-size:14px}
.keys .op{background:var(--sos-panel)}
.keys .eq{grid-column:span 3;background:var(--sos-fg);color:var(--sos-bg);font-weight:bold}
#hist{flex:1;min-height:40px;overflow:auto;border:1px solid var(--sos-line);padding:4px 6px;font-size:12px;color:var(--sos-dim)}
#hist div{cursor:pointer;padding:1px 0}#hist div:hover{color:var(--sos-soft)}
#graph{padding:0}
.gbar{padding:6px 8px;display:flex;flex-direction:column;gap:4px;background:var(--sos-panel);border-bottom:1px solid var(--sos-line);flex:none}
.frow{display:flex;align-items:center;gap:6px}
.frow label{width:34px;font-size:12px}
.frow input{flex:1;min-width:0;background:var(--sos-bg);border:1px solid var(--sos-line);color:var(--sos-fg);font:inherit;font-size:13px;padding:3px 6px;outline:0}
.frow input.bad{border-color:var(--sos-red)}
.sw{width:10px;height:10px;display:inline-block;flex:none}
.gbtns{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.cv{flex:1;position:relative;min-height:0;background:var(--sos-bg)}
#cv{position:absolute;inset:0;width:100%;height:100%;touch-action:none;cursor:crosshair}
#info{font-size:11px;color:var(--sos-dim);padding:3px 8px;background:var(--sos-panel);border-top:1px solid var(--sos-line);flex:none;min-height:20px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
"""

CALC_JS = r"""
(function(){
var CFG=window.__CFG||{};
var angle='RAD';
function toRad(v){return angle==='DEG'?v*Math.PI/180:v}
function fromRad(v){return angle==='DEG'?v*180/Math.PI:v}
var FUNCS={sin:function(a){return Math.sin(toRad(a))},cos:function(a){return Math.cos(toRad(a))},
 tan:function(a){return Math.tan(toRad(a))},asin:function(a){return fromRad(Math.asin(a))},
 acos:function(a){return fromRad(Math.acos(a))},atan:function(a){return fromRad(Math.atan(a))},
 sqrt:Math.sqrt,cbrt:Math.cbrt,abs:Math.abs,ln:Math.log,log:Math.log10,lg:Math.log10,exp:Math.exp,
 floor:Math.floor,ceil:Math.ceil,round:Math.round,sign:Math.sign,
 sinh:Math.sinh,cosh:Math.cosh,tanh:Math.tanh};
var CONSTS={pi:Math.PI,e:Math.E};
var NAMES=Object.keys(FUNCS).concat(Object.keys(CONSTS),['x','ans']).sort(function(a,b){return b.length-a.length});
var ans=0;

function norm(s){
  return String(s).toLowerCase().replace(/×/g,'*').replace(/÷/g,'/').replace(/[−–—]/g,'-').replace(/π/g,'pi')
    .replace(/√/g,'sqrt').replace(/,/g,'.').replace(/\s+/g,'');
}
function tokenize(s){
  var t=[],i=0,m;
  while(i<s.length){
    var c=s[i];
    if(/[0-9.]/.test(c)){
      m=/^(\d+\.?\d*|\.\d+)(e[+-]?\d+)?/.exec(s.slice(i));
      if(!m)throw new Error('число: '+c);
      // "2e" before a name like "2exp(" must not eat the e: only accept exponent when digits follow
      t.push({k:'n',v:parseFloat(m[0])});i+=m[0].length;continue;
    }
    if('+-*/^%()!'.indexOf(c)>=0){t.push({k:c});i++;continue}
    var hit=null;
    for(var j=0;j<NAMES.length;j++){if(s.substr(i,NAMES[j].length)===NAMES[j]){hit=NAMES[j];break}}
    if(!hit)throw new Error('неизвестно: '+c);
    t.push({k:'id',v:hit});i+=hit.length;
  }
  return t;
}
// Parser -> closure f(x). Implicit multiplication: 2x, 2(x+1), (a)(b), x sin(x), 3pi.
function compile(src){
  var s=norm(src);
  if(!s)throw new Error('пусто');
  if(s.length>200)throw new Error('слишком длинно');
  var t=tokenize(s),p=0;
  function peek(){return t[p]}
  function eat(k){if(t[p]&&t[p].k===k){return t[p++]}return null}
  function expect(k){if(!eat(k))throw new Error("ожидалось '"+k+"'")}
  function startsOperand(tok){return tok&&(tok.k==='n'||tok.k==='id'||tok.k==='(')}
  function expr(){
    var l=term();
    for(;;){
      if(eat('+')){var a=l,b=term();l=(function(a,b){return function(x){return a(x)+b(x)}})(a,b)}
      else if(eat('-')){var a2=l,b2=term();l=(function(a,b){return function(x){return a(x)-b(x)}})(a2,b2)}
      else return l;
    }
  }
  function term(){
    var l=unary();
    for(;;){
      var k=peek()&&peek().k,r;
      if(k==='*'){p++;r=unary();l=(function(a,b){return function(x){return a(x)*b(x)}})(l,r)}
      else if(k==='/'){p++;r=unary();l=(function(a,b){return function(x){return a(x)/b(x)}})(l,r)}
      else if(k==='%'){p++;r=unary();l=(function(a,b){return function(x){return a(x)%b(x)}})(l,r)}
      else if(startsOperand(peek())){r=unary();l=(function(a,b){return function(x){return a(x)*b(x)}})(l,r)}
      else return l;
    }
  }
  function unary(){
    if(eat('-')){var u=unary();return function(x){return -u(x)}}
    if(eat('+'))return unary();
    return power();
  }
  function power(){
    var b=postfix();
    if(eat('^')){var e=unary();return function(x){return Math.pow(b(x),e(x))}}
    return b;
  }
  function postfix(){
    var v=primary();
    while(eat('!')){var a=v;v=(function(a){return function(x){
      var n=a(x);if(n<0||n!==Math.floor(n)||n>170)return NaN;var r=1;for(var i=2;i<=n;i++)r*=i;return r}})(a)}
    return v;
  }
  function primary(){
    var tok=peek();
    if(!tok)throw new Error('неполное выражение');
    if(tok.k==='n'){p++;var n=tok.v;return function(){return n}}
    if(tok.k==='('){p++;var e=expr();expect(')');return e}
    if(tok.k==='id'){
      p++;var name=tok.v;
      if(FUNCS[name]){
        if(!peek()||peek().k!=='(')throw new Error(name+': нужны скобки');
        p++;var arg=expr();expect(')');var fn=FUNCS[name];
        return function(x){return fn(arg(x))};
      }
      if(name==='x')return function(x){return x};
      if(name==='ans')return function(){return ans};
      var c=CONSTS[name];return function(){return c};
    }
    throw new Error("неожиданно: '"+tok.k+"'");
  }
  var f=expr();
  if(p<t.length)throw new Error("лишнее: '"+(t[p].v!==undefined?t[p].v:t[p].k)+"'");
  return f;
}
function fmt(v){
  if(typeof v!=='number'||isNaN(v))return 'не число';
  if(!isFinite(v))return v>0?'∞':'−∞';
  if(v===0)return '0';
  var a=Math.abs(v);
  if(a>=1e12||a<1e-9)return v.toExponential(8).replace(/\.?0+e/,'e');
  return String(parseFloat(v.toPrecision(12)));
}

// ---------------------------------------------------------------- tabs
var tabs=[].slice.call(document.querySelectorAll('.tab')),panes={calc:document.getElementById('calc'),graph:document.getElementById('graph')};
function setMode(m){
  tabs.forEach(function(b){b.classList.toggle('active',b.dataset.m===m)});
  for(var k in panes)panes[k].classList.toggle('active',k===m);
  if(m==='graph'){resize();draw()}else{expr.focus()}
}
tabs.forEach(function(b){b.onclick=function(){setMode(b.dataset.m)}});

// ---------------------------------------------------------------- calculator
var expr=document.getElementById('expr'),res=document.getElementById('res'),hist=document.getElementById('hist');
function evaluate(){
  var s=expr.value.trim();if(!s)return;
  try{
    var v=compile(s)(0);
    res.classList.remove('err');res.textContent=fmt(v);
    if(typeof v==='number'&&isFinite(v)){ans=v}
    var d=document.createElement('div');d.textContent=s+' = '+fmt(v);
    d.onclick=function(){expr.value=s;expr.focus()};
    hist.insertBefore(d,hist.firstChild);
    while(hist.children.length>40)hist.removeChild(hist.lastChild);
  }catch(e){res.classList.add('err');res.textContent='ОШИБКА: '+e.message}
}
function live(){
  var s=expr.value.trim();if(!s){res.textContent='';res.classList.remove('err');return}
  try{var v=compile(s)(0);if(typeof v==='number'){res.classList.remove('err');res.textContent=fmt(v)}}
  catch(e){res.classList.remove('err');res.textContent=''}
}
function insert(txt){
  var a=expr.selectionStart,b=expr.selectionEnd,v=expr.value;
  expr.value=v.slice(0,a)+txt+v.slice(b);
  var pos=a+txt.length;expr.setSelectionRange(pos,pos);expr.focus();live();
}
document.querySelectorAll('.keys .btn').forEach(function(b){
  b.onclick=function(){
    var a=b.dataset.a;
    if(a==='eq')evaluate();
    else if(a==='clear'){expr.value='';res.textContent='';res.classList.remove('err');expr.focus()}
    else if(a==='back'){
      var s=expr.selectionStart,e=expr.selectionEnd,v=expr.value;
      if(s!==e){expr.value=v.slice(0,s)+v.slice(e);expr.setSelectionRange(s,s)}
      else if(s>0){expr.value=v.slice(0,s-1)+v.slice(s);expr.setSelectionRange(s-1,s-1)}
      expr.focus();live();
    }
    else if(a==='angle'){angle=angle==='RAD'?'DEG':'RAD';[].forEach.call(document.querySelectorAll('.angle'),function(x){x.textContent=angle});live();draw()}
    else insert(b.dataset.i);
  };
});
expr.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();evaluate()}});
expr.addEventListener('input',live);

// ---------------------------------------------------------------- graph
var COLORS=['#4af666','#ffb000','#66ccff'];
var cv=document.getElementById('cv'),ctx=cv.getContext('2d'),info=document.getElementById('info');
var fin=[].slice.call(document.querySelectorAll('.fin'));
var view={cx:0,cy:0,ppu:40};   // centre (graph units) and pixels per unit
var W=0,H=0,dpr=1,funcs=[null,null,null],mouse=null;
function resize(){
  var r=cv.getBoundingClientRect();dpr=window.devicePixelRatio||1;
  W=Math.max(1,Math.floor(r.width));H=Math.max(1,Math.floor(r.height));
  cv.width=Math.floor(W*dpr);cv.height=Math.floor(H*dpr);
}
function sx(x){return W/2+(x-view.cx)*view.ppu}
function sy(y){return H/2-(y-view.cy)*view.ppu}
function ux(px){return view.cx+(px-W/2)/view.ppu}
function uy(py){return view.cy-(py-H/2)/view.ppu}
function niceStep(){
  var raw=60/view.ppu,pow=Math.pow(10,Math.floor(Math.log10(raw))),m=raw/pow;
  return (m<=1?1:m<=2?2:m<=5?5:10)*pow;
}
function compileInputs(){
  fin.forEach(function(inp,i){
    var s=inp.value.trim().replace(/^y\d?\s*=\s*/i,'').replace(/^f\s*\(x\)\s*=\s*/i,'');
    inp.classList.remove('bad');funcs[i]=null;
    if(!s)return;
    try{funcs[i]=compile(s)}catch(e){inp.classList.add('bad');inp.title=e.message}
  });
}
function draw(){
  if(!W)return;
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle='#000';ctx.fillRect(0,0,W,H);
  var step=niceStep(),x0=ux(0),x1=ux(W),y1=uy(0),y0=uy(H);
  ctx.lineWidth=1;ctx.font='10px Courier New';
  // grid
  var gx=Math.ceil(x0/step)*step,i;
  ctx.strokeStyle='#0d2a13';ctx.beginPath();
  for(i=gx;i<=x1;i+=step){var px=Math.round(sx(i))+.5;ctx.moveTo(px,0);ctx.lineTo(px,H)}
  var gy=Math.ceil(y0/step)*step;
  for(i=gy;i<=y1;i+=step){var py=Math.round(sy(i))+.5;ctx.moveTo(0,py);ctx.lineTo(W,py)}
  ctx.stroke();
  // axes
  var ax=Math.min(Math.max(sy(0),0),H),ay=Math.min(Math.max(sx(0),0),W);
  ctx.strokeStyle='#2fa045';ctx.beginPath();
  ctx.moveTo(0,Math.round(ax)+.5);ctx.lineTo(W,Math.round(ax)+.5);
  ctx.moveTo(Math.round(ay)+.5,0);ctx.lineTo(Math.round(ay)+.5,H);ctx.stroke();
  // labels
  ctx.fillStyle='#2fa045';
  var dec=Math.max(0,-Math.floor(Math.log10(step)));
  for(i=gx;i<=x1;i+=step){if(Math.abs(i)<step/2)continue;
    ctx.fillText(i.toFixed(dec),sx(i)+2,Math.min(Math.max(ax+11,11),H-2))}
  for(i=gy;i<=y1;i+=step){if(Math.abs(i)<step/2)continue;
    ctx.fillText(i.toFixed(dec),Math.min(Math.max(ay+3,2),W-30),sy(i)-2)}
  // functions
  funcs.forEach(function(f,k){
    if(!f)return;
    ctx.strokeStyle=COLORS[k];ctx.lineWidth=1.8;ctx.beginPath();
    var prev=null,started=false;
    for(var px=0;px<=W;px+=.5){
      var y;try{y=f(ux(px))}catch(e){y=NaN}
      if(typeof y!=='number'||!isFinite(y)){prev=null;started=false;continue}
      var py=sy(y);
      if(py<-1e5||py>1e5){prev=null;started=false;continue}
      if(started&&prev!==null&&Math.abs(py-prev)>H*1.5){started=false}
      if(!started){ctx.moveTo(px,py);started=true}else ctx.lineTo(px,py);
      prev=py;
    }
    ctx.stroke();
  });
  // trace
  if(mouse){
    var mx=ux(mouse.x),txt='x='+fmt(parseFloat(mx.toPrecision(6)));
    funcs.forEach(function(f,k){
      if(!f)return;var y;try{y=f(mx)}catch(e){y=NaN}
      if(typeof y==='number'&&isFinite(y)){
        txt+='   y'+(k+1)+'='+fmt(parseFloat(y.toPrecision(6)));
        ctx.fillStyle=COLORS[k];ctx.beginPath();ctx.arc(mouse.x,sy(y),3.5,0,6.283);ctx.fill();
      }
    });
    info.textContent=txt+'   ['+angle+']';
  }else{
    info.textContent='Тяните — сдвиг · Колесо / +− — масштаб · ['+angle+']';
  }
}
function plot(){compileInputs();draw()}
document.getElementById('plot').onclick=plot;
fin.forEach(function(i){i.addEventListener('keydown',function(e){if(e.key==='Enter')plot()})});
function zoom(f,px,py){
  if(px===undefined){px=W/2;py=H/2}
  var ox=ux(px),oy=uy(py);
  view.ppu=Math.min(1e6,Math.max(0.001,view.ppu*f));
  view.cx=ox-(px-W/2)/view.ppu;view.cy=oy+(py-H/2)/view.ppu;draw();
}
document.getElementById('zin').onclick=function(){zoom(1.4)};
document.getElementById('zout').onclick=function(){zoom(1/1.4)};
document.getElementById('reset').onclick=function(){view={cx:0,cy:0,ppu:40};draw()};
var drag=null;
cv.addEventListener('pointerdown',function(e){
  cv.setPointerCapture(e.pointerId);var r=cv.getBoundingClientRect();
  drag={x:e.clientX,y:e.clientY,cx:view.cx,cy:view.cy};
});
cv.addEventListener('pointermove',function(e){
  var r=cv.getBoundingClientRect();mouse={x:e.clientX-r.left,y:e.clientY-r.top};
  if(drag){view.cx=drag.cx-(e.clientX-drag.x)/view.ppu;view.cy=drag.cy+(e.clientY-drag.y)/view.ppu}
  draw();
});
cv.addEventListener('pointerup',function(){drag=null});
cv.addEventListener('pointerleave',function(){mouse=null;draw()});
cv.addEventListener('wheel',function(e){
  e.preventDefault();var r=cv.getBoundingClientRect();
  zoom(e.deltaY<0?1.2:1/1.2,e.clientX-r.left,e.clientY-r.top);
},{passive:false});
window.addEventListener('resize',function(){resize();draw()});
if(window.ResizeObserver)new ResizeObserver(function(){resize();draw()}).observe(cv);

// ---------------------------------------------------------------- start
(CFG.f||[]).slice(0,3).forEach(function(s,i){fin[i].value=s});
if(!(CFG.f||[]).length)fin[0].value='sin(x)';
if(CFG.e){expr.value=CFG.e;}
setMode(CFG.mode==='graph'?'graph':'calc');
resize();plot();live();
})();
"""


def _angle_btn(cls):
    return '<button class="btn %s angle" data-a="angle" title="Градусы / радианы">RAD</button>' % cls


def render_calculator(mode="calc", funcs=None, expr=""):
    """Return the full HTML page. `funcs` is a list of up to 3 function strings."""
    cfg = {
        "mode": "graph" if mode == "graph" else "calc",
        "f": [str(f)[:200] for f in (funcs or [])][:3],
        "e": str(expr or "")[:200],
    }
    cfg_js = "window.__CFG=" + json.dumps(cfg, ensure_ascii=False).replace("<", "\\u003c") + ";"

    def key(label, ins=None, cls="", action=None):
        attrs = ' class="btn %s"' % cls
        if action:
            attrs += ' data-a="%s"' % action
        if ins is not None:
            attrs += ' data-i="%s"' % html.escape(ins, quote=True)
        return "<button%s>%s</button>" % (attrs, html.escape(label))

    rows = [
        [key("sin", "sin(", "op"), key("cos", "cos(", "op"), key("tan", "tan(", "op"), key("ln", "ln(", "op"), key("log", "log(", "op")],
        [key("√", "sqrt(", "op"), key("x²", "^2", "op"), key("^", "^", "op"), key("π", "pi", "op"), key("e", "e", "op")],
        [key("(", "("), key(")", ")"), key("%", "%"), key("ANS", "ans", "op"), key("⌫", action="back")],
        [key("7", "7"), key("8", "8"), key("9", "9"), key("÷", "/", "op"), key("C", action="clear")],
        [key("4", "4"), key("5", "5"), key("6", "6"), key("×", "*", "op"), _angle_btn("op")],
        [key("1", "1"), key("2", "2"), key("3", "3"), key("−", "-", "op"), key("+", "+", "op")],
        [key("0", "0"), key(".", "."), key("=", action="eq", cls="eq")],
    ]
    keys = "".join("".join(r) for r in rows)

    inputs = "".join(
        '<div class="frow"><span class="sw" style="background:%s"></span><label>y%d =</label>'
        '<input class="fin" type="text" autocomplete="off" spellcheck="false" placeholder="%s"></div>'
        % (c, i + 1, ph)
        for i, (c, ph) in enumerate(zip(("#4af666", "#ffb000", "#66ccff"), ("sin(x)", "x^2 / 4", "")))
    )

    body = (
        '<div class="bar"><span class="title">★ ВЫЧИСЛИТЕЛЬ // CALC · GRAPH</span></div>'
        '<div class="tabs"><button class="tab active" data-m="calc">КАЛЬКУЛЯТОР</button>'
        '<button class="tab" data-m="graph">ГРАФИК</button></div>'
        '<div class="pane active" id="calc">'
        '<div class="disp"><input id="expr" type="text" autocomplete="off" spellcheck="false" '
        'placeholder="2+2*(3-1)" aria-label="Выражение"><div id="res"></div></div>'
        '<div class="keys">' + keys + "</div>"
        '<div id="hist" title="История — нажмите, чтобы вернуть"></div></div>'
        '<div class="pane" id="graph"><div class="gbar">' + inputs +
        '<div class="gbtns"><button class="btn" id="plot">ПОСТРОИТЬ</button>'
        '<button class="btn" id="zin">＋</button><button class="btn" id="zout">－</button>'
        '<button class="btn" id="reset">СБРОС</button>' + _angle_btn("") + "</div></div>"
        '<div class="cv"><canvas id="cv"></canvas></div><div id="info"></div></div>'
    )
    import players
    return (
        '<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Вычислитель</title><style>" + _base_css() + CALC_CSS + "</style></head><body>"
        + body + "<script>" + players._THEME_JS + cfg_js + CALC_JS + "</script></body></html>"
    )


def _base_css():
    import players
    return players.BASE_CSS
