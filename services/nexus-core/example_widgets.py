"""
Nexus Core — Biblioteca de widgets de exemplo (few-shot para o ai_dynamic_html_create).

Exemplos CURADOS e vetados à mão, usados como âncoras de qualidade no system prompt:
em vez de o LLM inventar HTML do zero (e cair em layouts genéricos), ele ADAPTA o
exemplo mais próximo do pedido. Baseado na prática de design-systems + LLM (few-shot):
exemplo concreto eleva mais a qualidade do que regra abstrata.

Por que módulo .py e não JSON: o HTML é multilinha; em JSON viraria uma linha só com
`\\n` escapado, impossível de manter. Aqui é triple-quoted, legível e versionável —
mesma escolha do system_prompt.py para conteúdo estático.

Cada exemplo:
  id          — slug único
  name        — nome legível (entra no índice do prompt)
  when_to_use — quando o LLM deve adaptar este exemplo (entra no índice)
  intent      — 'compact' | 'standard' | 'immersive' (mínimo de size; ver widget_intent)
  size        — size sugerido do iframe
  tags        — palavras-chave p/ casar com o pedido do usuário (seleção de relevância)
  html        — HTML completo, seguindo HTML WIDGET RULES (CSS vars, Google Fonts, sem scroll)

Curadoria: edite/adicione exemplos à mão. Mantenha-os impecáveis — eles viram modelo
imitado pelo LLM; qualquer defeito se propaga.
"""
import re

EXAMPLE_WIDGETS: list[dict] = [
    {
        "id": "clock-minimal",
        "name": "Relógio Minimalista",
        "when_to_use": "relógio ANALÓGICO ou estilizado (o relógio digital nativo é clock_create)",
        "intent": "standard",
        "size": "large",
        "tags": ["relogio", "relógio", "hora", "horas", "clock", "data", "time", "calendario"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;600&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:16px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:column;
       justify-content:center;align-items:center;gap:6px;background:var(--surface-1);
       font-family:'Outfit',var(--font-sans);color:var(--text-primary)}
  #t{font-size:64px;font-weight:600;letter-spacing:-0.02em;font-variant-numeric:tabular-nums;line-height:1}
  #t small{color:var(--accent);font-weight:300}
  #d{font-size:15px;font-weight:300;color:var(--text-secondary);text-transform:capitalize}
</style>
<div id="t">--:--</div>
<div id="d"></div>
<script>
  const t=document.getElementById('t'),d=document.getElementById('d');
  function tick(){
    const n=new Date();
    const p=x=>String(x).padStart(2,'0');
    t.innerHTML=p(n.getHours())+':'+p(n.getMinutes())+'<small>:'+p(n.getSeconds())+'</small>';
    d.textContent=n.toLocaleDateString('pt-BR',{weekday:'long',day:'numeric',month:'long'});
  }
  tick();setInterval(tick,1000);
</script>""",
    },
    {
        "id": "progress-ring",
        "name": "Anel de Progresso",
        "when_to_use": "progresso/percentual de uma meta (gauge circular)",
        "intent": "standard",
        "size": "large",
        "tags": ["progresso", "progress", "meta", "percentual", "porcentagem", "anel",
                 "circular", "ring", "gauge", "objetivo"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:16px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:row;align-items:center;
       gap:24px;background:var(--surface-1);font-family:'Space Mono',var(--font-mono);color:var(--text-primary)}
  .ring{position:relative;flex:0 0 auto}
  .ring .pct{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
       font-size:34px;font-weight:700}
  .meta{display:flex;flex-direction:column;gap:6px}
  .meta h1{margin:0;font-size:18px;font-weight:700;letter-spacing:0.04em;text-transform:uppercase}
  .meta p{margin:0;font-size:13px;color:var(--text-secondary)}
</style>
<div class="ring">
  <svg width="160" height="160" viewBox="0 0 160 160">
    <circle cx="80" cy="80" r="68" fill="none" stroke="var(--surface-3)" stroke-width="14"/>
    <circle id="arc" cx="80" cy="80" r="68" fill="none" stroke="var(--accent)" stroke-width="14"
       stroke-linecap="round" transform="rotate(-90 80 80)"
       stroke-dasharray="427" stroke-dashoffset="427"/>
  </svg>
  <div class="pct" id="pct">0%</div>
</div>
<div class="meta">
  <h1>Meta diária</h1>
  <p>Progresso de hoje</p>
</div>
<script>
  const C=2*Math.PI*68, arc=document.getElementById('arc'), pct=document.getElementById('pct');
  let v=0; const target=72;
  function draw(){ arc.style.strokeDashoffset=C*(1-v/100); pct.textContent=Math.round(v)+'%'; }
  const id=setInterval(()=>{ v+=2; if(v>=target){v=target;clearInterval(id);} draw(); },20);
  draw();
</script>""",
    },
    {
        "id": "habit-tracker",
        "name": "Rastreador de Hábitos",
        "when_to_use": "checklist de hábitos/tarefas clicáveis do dia (marcar/desmarcar)",
        "intent": "standard",
        "size": "large",
        "tags": ["habito", "hábito", "habit", "tarefa", "tarefas", "checklist", "todo",
                 "marcar", "tracker", "rotina", "lista", "afazeres"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:16px 20px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:column;gap:10px;
       background:var(--surface-1);font-family:'Outfit',var(--font-sans);color:var(--text-primary)}
  h1{margin:0;font-size:16px;font-weight:700;letter-spacing:0.02em}
  .list{display:flex;flex-direction:column;gap:8px}
  .item{display:flex;align-items:center;gap:12px;padding:8px 12px;border-radius:8px;
        background:var(--surface-2);cursor:pointer;user-select:none}
  .box{width:22px;height:22px;border-radius:6px;border:2px solid var(--text-tertiary);
       flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:14px;
       color:var(--on-accent);opacity:0;transition:opacity .12s}
  .item.done .box{background:var(--success);border-color:var(--success);opacity:1}
  .item .lbl{font-size:15px;font-weight:600}
  .item.done .lbl{color:var(--text-disabled);text-decoration:line-through}
</style>
<h1>Hábitos de hoje</h1>
<div class="list" id="list"></div>
<script>
  const habits=['Beber água','Ler 20 min','Exercício','Meditar'];
  const list=document.getElementById('list');
  habits.forEach(h=>{
    const it=document.createElement('div');it.className='item';
    it.innerHTML='<div class="box">✓</div><div class="lbl">'+h+'</div>';
    it.onclick=()=>it.classList.toggle('done');
    list.appendChild(it);
  });
</script>""",
    },
    {
        "id": "todo-list",
        "name": "Lista de Tarefas",
        "when_to_use": "lista de afazeres EDITÁVEL: adicionar, marcar e EXCLUIR cada item",
        "intent": "standard",
        "size": "large",
        "tags": ["tarefa", "tarefas", "todo", "afazeres", "fazer", "lista", "checklist",
                 "remover", "excluir", "apagar", "deletar"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;700&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:14px 16px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:column;gap:10px;
       background:var(--surface-1);font-family:'Outfit',var(--font-sans);color:var(--text-primary)}
  .top{display:flex;align-items:center;gap:8px}
  .top input{flex:1;min-width:0;background:var(--surface-2);border:1px solid var(--border);
       border-radius:8px;padding:8px 10px;color:var(--text-primary);font:inherit;font-size:13px;outline:none}
  .top .add{width:34px;height:34px;border:none;border-radius:8px;background:var(--accent);
       color:var(--on-accent);font-size:20px;line-height:1;cursor:pointer;flex:0 0 auto}
  .list{display:flex;flex-direction:column;gap:6px}
  .item{display:flex;align-items:center;gap:10px;padding:7px 10px;border-radius:8px;background:var(--surface-2)}
  .item .box{width:20px;height:20px;border-radius:6px;border:2px solid var(--text-tertiary);
       flex:0 0 auto;display:flex;align-items:center;justify-content:center;font-size:13px;
       color:var(--on-accent);cursor:pointer;opacity:0;transition:opacity .12s}
  .item.done .box{background:var(--success);border-color:var(--success);opacity:1}
  .item .lbl{flex:1;font-size:14px;font-weight:500}
  .item.done .lbl{color:var(--text-disabled);text-decoration:line-through}
  .item .del{border:none;background:none;color:var(--text-tertiary);font-size:18px;line-height:1;
       cursor:pointer;flex:0 0 auto;padding:0 2px}
  .item .del:hover{color:var(--error)}
</style>
<div class="top">
  <input id="inp" type="text" placeholder="Nova tarefa...">
  <button class="add" id="add" aria-label="Adicionar">+</button>
</div>
<div class="list" id="list"></div>
<script>
  let tasks=[{t:'Comprar pão',done:false},{t:'Responder e-mail',done:true},{t:'Caminhada',done:false}];
  const list=document.getElementById('list'),inp=document.getElementById('inp');
  function render(){
    list.innerHTML='';
    tasks.forEach((task,i)=>{
      const it=document.createElement('div');it.className='item'+(task.done?' done':'');
      const box=document.createElement('div');box.className='box';box.textContent='✓';
      box.onclick=()=>{task.done=!task.done;render();};
      const lbl=document.createElement('div');lbl.className='lbl';lbl.textContent=task.t;
      const del=document.createElement('button');del.className='del';del.textContent='×';
      del.setAttribute('aria-label','Excluir');
      del.onclick=()=>{tasks.splice(i,1);render();};
      it.append(box,lbl,del);list.appendChild(it);
    });
  }
  function add(){const v=inp.value.trim();if(!v)return;tasks.push({t:v,done:false});inp.value='';render();}
  document.getElementById('add').onclick=add;
  inp.addEventListener('keydown',e=>{if(e.key==='Enter')add();});
  render();
</script>""",
    },
    {
        "id": "status-terminal",
        "name": "Painel Terminal",
        "when_to_use": "status/indicadores com estética terminal técnica (mono, verde)",
        "intent": "standard",
        "size": "large",
        "tags": ["terminal", "status", "tecnico", "técnico", "monitor", "sistema",
                 "console", "hacker", "dev", "painel"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:14px 16px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:column;gap:7px;
       background:#0a0a0a;font-family:'IBM Plex Mono',var(--font-mono);color:#33ff99}
  .hd{display:flex;justify-content:space-between;font-size:12px;color:#1f8a5a;
      border-bottom:1px solid #143a2a;padding-bottom:6px}
  .row{display:flex;gap:8px;font-size:14px}
  .row .k{color:#1f8a5a;min-width:96px}
  .row .v{color:#7dffc4}
  .cur{display:inline-block;width:8px;height:15px;background:#33ff99;animation:b 1s steps(2) infinite}
  @keyframes b{50%{opacity:0}}
</style>
<div class="hd"><span>nexus@device</span><span id="clk"></span></div>
<div class="row"><span class="k">status</span><span class="v">online</span></div>
<div class="row"><span class="k">uptime</span><span class="v">14d 06:21</span></div>
<div class="row"><span class="k">tasks</span><span class="v">3 ativas</span></div>
<div class="row"><span class="k">&gt;</span><span class="v"><span class="cur"></span></span></div>
<script>
  const c=document.getElementById('clk');
  function t(){c.textContent=new Date().toLocaleTimeString('pt-BR');}
  t();setInterval(t,1000);
</script>""",
    },
    {
        "id": "counter-bold",
        "name": "Contador",
        "when_to_use": "contador incremental com botões + e − (tally)",
        "intent": "standard",
        "size": "large",
        "tags": ["contador", "counter", "contagem", "tally", "incrementar", "botao",
                 "botão", "soma", "placar"],
        "html": """<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Outfit:wght@500&display=swap" rel="stylesheet">
<style>
  body{margin:0;padding:16px;width:var(--widget-width);height:var(--widget-height);
       overflow:hidden;box-sizing:border-box;display:flex;flex-direction:row;align-items:center;
       gap:20px;background:var(--surface-1);font-family:'Outfit',var(--font-sans);color:var(--text-primary)}
  .num{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center}
  .num b{font-family:'Bebas Neue',sans-serif;font-size:96px;line-height:0.9;color:var(--accent);
         font-variant-numeric:tabular-nums}
  .num span{font-size:13px;color:var(--text-secondary);letter-spacing:0.18em;text-transform:uppercase}
  .ctr{display:flex;flex-direction:column;gap:10px}
  button{width:64px;height:48px;border:none;border-radius:10px;background:var(--surface-3);
         color:var(--text-primary);font-size:24px;cursor:pointer;transition:transform .1s}
  button:active{transform:scale(0.94)}
</style>
<div class="num"><b id="n">0</b><span>Contador</span></div>
<div class="ctr">
  <button id="up">+</button>
  <button id="dn">−</button>
</div>
<script>
  let v=0;const n=document.getElementById('n');
  document.getElementById('up').onclick=()=>{v++;n.textContent=v;};
  document.getElementById('dn').onclick=()=>{v=Math.max(0,v-1);n.textContent=v;};
</script>""",
    },
]


def list_examples() -> list[dict]:
    """Todos os exemplos curados (com html)."""
    return EXAMPLE_WIDGETS


def get_example(example_id: str) -> dict | None:
    return next((e for e in EXAMPLE_WIDGETS if e["id"] == example_id), None)


_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall((text or "").lower()))


def select_relevant(user_prompt: str, k: int = 2) -> list[dict]:
    """
    Seleciona até `k` exemplos mais relevantes ao pedido por sobreposição de palavras
    (tags + nome + when_to_use). Sem casamento → lista vazia (não força exemplo irrelevante).
    Seleção simples por keywords; embeddings seriam overkill para o TCC.
    """
    if not user_prompt:
        return []
    ut = _tokens(user_prompt)
    if not ut:
        return []
    scored: list[tuple[int, dict]] = []
    for ex in EXAMPLE_WIDGETS:
        kw: set[str] = set()
        for tag in ex.get("tags", []):
            kw |= _tokens(tag)
        kw |= _tokens(ex.get("name", "")) | _tokens(ex.get("when_to_use", ""))
        score = len(ut & kw)
        if score > 0:
            scored.append((score, ex))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [ex for _, ex in scored[:k]]
