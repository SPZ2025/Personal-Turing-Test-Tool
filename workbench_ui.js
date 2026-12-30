/* The local HTTP workbench. All source material and server messages are plain text. */
'use strict';
(() => {
  const workspace = document.getElementById('workspace');
  const language = makeLanguageControl(refreshLanguage);
  const enc = encodeURIComponent;
  const drafts = new Map();
  const noteDrafts = new Map();
  // Only the display preference is kept in the browser. Text and answers stay in the workspace.
  const typePreference='ptt-large-prose';
  try { workspace.classList.toggle('large-prose',localStorage.getItem(typePreference)==='yes'); } catch {}
  let current;

  function refreshLanguage() {
    document.querySelectorAll('[data-zh][data-en]').forEach(n => {
      n.textContent = n.dataset[language.code];
    });
    document.title = 'Personal Turing Test · ' + (workspace.querySelector('h1')?.textContent ||
      language.text('语料工作台', 'Corpus workbench'));
  }
  function node(tag, cls, ...children) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    n.append(...children.filter(child => child != null));
    return n;
  }
  function bilingual(n, zh, en) {
    n.dataset.zh = zh;
    n.dataset.en = en;
    n.textContent = language.text(zh, en);
    return n;
  }
  const T = (zh, en) => bilingual(node('span'), zh, en);
  function pixel(name) {
    const ns = 'http://www.w3.org/2000/svg';
    const icon = document.createElementNS(ns,'svg');
    const use = document.createElementNS(ns,'use');
    use.setAttribute('href','/workbench_pixels.svg#'+name);
    icon.setAttribute('class','pixel');
    icon.setAttribute('aria-hidden','true');
    icon.append(use);
    return icon;
  }
  const stack = (...children) => node('div', 'stack', ...children);
  const panel = (...children) => node('section', 'panel stack', ...children);
  const actions = (...children) => node('div', 'actions', ...children);
  const field = (label, control) => node('label', 'field', label, control);
  const notice = () => {
    const n = node('div', 'notice');
    n.setAttribute('role', 'status');
    return n;
  };
  function link(label, href, cls) {
    const a = node('a', cls, label);
    a.href = href;
    return a;
  }
  function button(label, primary = false, type = 'button') {
    const b = node('button', primary ? 'primary' : '', label);
    b.type = type;
    return b;
  }
  function input(type, name) {
    const n = node('input');
    n.type = type;
    n.name = name;
    return n;
  }
  function integerInput(name, initial) {
    const n = input('number', name);
    n.min = '1';
    n.max = '1000000';
    n.required = true;
    n.value = String(initial);
    return n;
  }
  function option(value, zh, en) {
    const o = node('option');
    o.value = value;
    if (en === undefined) o.textContent = zh;
    else bilingual(o, zh, en);
    return o;
  }
  function select(name, options) {
    const s = node('select', '', ...options);
    s.name = name;
    s.required = true;
    return s;
  }
  function href(parts, query = {}) {
    const q = new URLSearchParams(query).toString();
    return '#/' + parts.map(enc).join('/') + (q ? '?' + q : '');
  }
  const runPath = (id, suffix = '') => '/runs/' + enc(id) + suffix;
  const homeRun = id => href(['projects', id]);
  function heading(title, action) {
    const h = node('h1', '', title);
    h.tabIndex = -1;
    return node('div', 'topline', h, action);
  }
  function show(ctx, ...content) {
    if (ctx !== current) return;
    const children = content.filter(child => child != null);
    if (ctx.flowStep != null) children.unshift(workflowStrip(ctx.flowStep));
    workspace.replaceChildren(...children);
    const top=workspace.querySelector('.topline');
    if(top&&workspace.querySelector('.review-workspace, .desk-reader, .library-chapter')){
      const size=button(T('大字阅读','Large text'));
      size.className='type-toggle';
      const glyph=node('span','type-glyph','Aa');
      glyph.setAttribute('aria-hidden','true');
      size.prepend(glyph);
      size.setAttribute('aria-pressed',String(workspace.classList.contains('large-prose')));
      size.onclick=()=>{
        const large=workspace.classList.toggle('large-prose');
        size.setAttribute('aria-pressed',String(large));
        try {localStorage.setItem(typePreference,large?'yes':'no');} catch {}
      };
      const existing=top.lastElementChild;
      if(existing.tagName==='H1')top.append(size);
      else top.append(actions(size,existing));
    }
    refreshLanguage();
    if (ctx.focus) {
      workspace.querySelector('h1')?.focus({preventScroll:true});
      ctx.focus = false;
    }
  }
  function report(target, error) {
    target.replaceChildren(node('p', 'error', T('操作失败。', 'Operation failed. '), error.message));
  }
  async function api(path, {method = 'GET', json, headers = {}, body, signal} = {}) {
    if (json !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(json);
    }
    const res = await fetch('/api/v1' + path, {method, headers, body, signal, cache:'no-store'});
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const detail = data.error?.message || data.detail || data.message;
      const known = {model_not_configured:['请先为工作台设置本地切分模型，再开始提取。','Set up the local extraction model before starting.'],
        no_passages:['这次提取没有入选篇幅。可以换一份已选出篇幅的记录。','No passages were selected. Choose another reviewed extraction.'],
        model_service_unconfigured:['尚未连接审核模型。可以手动审阅。','No review model is connected. You can review by hand.'],
        body_too_large:['文件超过大小限制。请将作品分为较小的文件后导入。','This file is too large. Split it into smaller files and import again.'],
        not_pending:['该项已经处理，请刷新查看最新进度。','This item has been handled. Refresh to see the latest progress.']};
      if (known[data.error?.code]) throw Error(language.text(...known[data.error.code]));
      throw Error(typeof detail === 'string' ? detail : language.text('请稍后重试。','Please try again.'));
    }
    return res.json();
  }
  const get = (ctx, path) => api(path, {signal:ctx.controller.signal});
  function activate(ctx, btn, feedback, operation, form) {
    let busy = false;
    async function submit(e) {
      e.preventDefault();
      if (busy || current !== ctx) return;
      busy = true;
      btn.disabled = true;
      feedback.replaceChildren(T('处理中…', 'Working…'));
      try {
        await operation();
      } catch (error) {
        if (ctx === current) report(feedback, error);
      } finally {
        busy = false;
        btn.disabled = false;
      }
    }
    (form || btn).addEventListener(form ? 'submit' : 'click', submit);
  }
  function navigate(ctx, destination) {
    if (current !== ctx) return;
    if (location.hash === destination) route();
    else location.hash = destination;
  }
  const stateNames = {
    queued:['已排队','Queued'], running:['运行中','Running'], waiting_review:['待审核','Awaiting review'],
    completed:['已完成','Completed'], failed:['失败','Failed'], interrupted:['已中断','Interrupted']
  };
  const kindNames = {
    corpus:['语料提取','Corpus extraction'], tasks:['写作任务','Writing tasks'],
    passages:['篇幅','Passages'], paragraphs:['段落','Paragraphs'], sentences:['句子','Sentences'],
    drafts:['盲写稿','Blind drafts'], academic:['学术','Academic'], fiction:['小说','Fiction'],
    pools:['候选池','Candidate pools'], reviewed:['语义审核','Semantic review']
  };
  function term(key, dictionary = kindNames) {
    return Object.hasOwn(dictionary, key) ? T(...dictionary[key]) : String(key);
  }
  function status(s) {
    const n = node('span', 'status', term(s, stateNames));
    n.dataset.state = s;
    return n;
  }
  function date(value) {
    const parsed = new Date(value);
    return isNaN(parsed.getTime()) ? '—' : parsed.toLocaleString();
  }
  function friendlyAuthor(value) {
    if(value==='author_demo') return language.text('示例作者','Example author');
    return String(value||'').replace(/^scholar[_-](\d+)$/i,(_,n)=>language.text('作者 ','Author ')+n);
  }
  function sourceName(ds) {
    return ds?.name?.replace(/\.(?:jsonl|ndjson|md|txt)$/i,'')||language.text('未命名作品','Untitled work');
  }
  async function openExample(ctx,datasets) {
    const chinese=language.code==='zh', file=chinese?'studio_sample.zh.jsonl':'studio_sample.en.jsonl';
    const res=await fetch('/examples/'+file,{signal:ctx.controller.signal});
    if(!res.ok)throw Error(language.text('示例暂时无法读取，请重试。','The sample could not be loaded. Please try again.'));
    const bytes=await res.arrayBuffer(), hash=await crypto.subtle.digest('SHA-256',bytes);
    const key=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
    let ds=datasets.find(d=>d.sha256===key);
    if(!ds)ds=await api('/datasets?'+new URLSearchParams({name:chinese?'图书馆观察手记（示例）':'The reading room (sample)'}),
      {method:'POST',headers:{'Content-Type':'application/x-ndjson'},body:bytes});
    navigate(ctx,href(['new'],{dataset:ds.id}));
  }
  const readerSteps=[
    ['导入原文','Import text'],['审核语料','Review materials'],['篇幅构题','Create tasks'],['下载成果包','Download ZIP']
  ];
  const stepArt=['import','inspect','pencil','parcel'];
  function processMap(desk) {
    const hints=[
      ['上传章节文件，或粘贴单章正文。','Upload chapters or paste a single text.'],
      ['依次挑选篇幅、段落和句子。','Select passages, paragraphs and sentences.'],
      ['为入选的篇幅生成写作任务。','Create a writing task for each selected passage.'],
      ['一次获取成果与剩余语料。','Get all results and unused text in one ZIP.']
    ];
    const steps=node('ol','process-map');
    const hint=node('span','drawing-label');
    hint.hidden=true;
    hint.setAttribute('aria-hidden','true');
    desk.append(hint);
    readerSteps.forEach(([zh,en],i)=>{
      const title=node('span','process-title',T(zh,en),pixel('arrow'));
      const illustration=node('span','process-illustration',pixel(stepArt[i]));
      const step=link(node('div','process-card',
        node('div','process-top',illustration,node('span','process-num','0'+(i+1))),
        title,node('span','process-description',T(...hints[i]))),href(['guide'],{step:i+1}),'process-link');
      const showPart=()=>{
        hint.replaceChildren(node('b','','0'+(i+1)),T(zh,en));
        hint.dataset.part=stepArt[i];
        hint.hidden=false;
      };
      const hidePart=()=>{hint.hidden=true;};
      step.onpointerenter=e=>{if(e.pointerType==='mouse')showPart();};
      step.onpointerleave=hidePart;
      step.onfocus=showPart;
      step.onblur=hidePart;
      steps.append(node('li','',step));
    });
    return node('section','onboarding-path',
      node('div','process-heading',node('h2','',T('从原文到成果包','From source to project ZIP')),
        link(node('span','',T('使用指南','Read the guide'),pixel('arrow')),href(['guide']))),steps);
  }
  function workflowStrip(active) {
    const list=node('ol','workflow-strip');
    list.setAttribute('aria-label',language.text('操作流程','Workflow'));
    readerSteps.forEach(([zh,en],i)=>{
      const item=node('li',i<active?'completed-step':'',node('span','step-number',i<active?'✓':String(i+1)),T(zh,en),pixel(stepArt[i]));
      if(i===active)item.setAttribute('aria-current','step');
      list.append(item);
    });
    return list;
  }
  function sampleDownload(label,path,filename) {
    const a=link(label,'/examples/'+path);
    a.download=filename;
    return a;
  }
  function fileInstructions(){
    const examples=actions(sampleDownload(T('下载中文 TXT 样例','Download Chinese TXT'),'upload/chapter-01.zh.txt','01 周日的阅览室.txt'),
      sampleDownload(T('下载英文 TXT 样例','Download English TXT'),'upload/chapter-01.en.txt','01 The Sunday register.txt'));
    const advanced=disclosure('已有结构化语料？查看 JSONL 格式和样例','Already have structured chapters? See JSONL format and samples',
      node('p','',T('一次单独选择一个 UTF-8 .jsonl 或 .ndjson 文件，可以包含多部作品、多位作者。每个物理行是一个完整章节对象，六个字段都填非空字符串。','Select one UTF-8 .jsonl or .ndjson file by itself. It may contain several works and authors. Each physical line holds one chapter object with six nonempty string fields.')),
      node('p','',T('scholar_id 是作者标识，document_id 是作品标识，document_title 是书名；unit_id 是全文件唯一的章标识，unit_title 是章名，text 是正文。同一作品各章共用作品标识、书名和作者标识。','Use scholar_id for the author, document_id and document_title for the work, unit_id and unit_title for the chapter, and text for the body. Chapter IDs must be unique in the file. All chapters of a work share its work ID, title and author ID.')),
      node('pre','source',T(JSON.stringify({scholar_id:'作者甲',document_id:'book01',document_title:'观察手记',unit_id:'book01-ch01',unit_title:'第一章',text:'第一段正文。\n第二段正文。'}),
        JSON.stringify({scholar_id:'writer-a',document_id:'book01',document_title:'Field notes',unit_id:'book01-ch01',unit_title:'Chapter one',text:'First paragraph.\nSecond paragraph.'}))),
      actions(sampleDownload(T('中文 JSONL 样例','Chinese JSONL sample'),'studio_sample.zh.jsonl','studio_sample.zh.jsonl'),
        sampleDownload(T('英文 JSONL 样例','English JSONL sample'),'studio_sample.en.jsonl','studio_sample.en.jsonl')));
    return stack(
      node('p','',T('第一次使用，准备 UTF-8 编码的 .txt 文件最简单。一篇文章或书的一章存成一个文件，文件名就是导入后的章名。也接受 .md、.markdown。','For a first import, save each article or book chapter as a UTF-8 .txt file. Its filename becomes the chapter title. You can also use .md or .markdown.')),
      node('div','source',node('strong','',T('例如，导入一本书的两章','For example, to import two chapters of a book')),
        node('p','',T('同时选择「01 周日的阅览室.txt」和「02 夜间还书口.txt」，在网页填写一次书名「图书馆观察手记」和作者「编写组」。每个文件从正文第一段开始，每个自然段另起一行。','Select “01 The Sunday register.txt” and “02 The missing returns.txt” together. Enter the book title “Library field notes” and the author “Editorial team” once on the form. Start each file with its first paragraph and put each paragraph on a new line.'))),
      examples,node('p','',T('普通文本每次选同一作者、同一作品的章节；换书或换作者就分次导入。章内可保留 Markdown 小标题。只有一章时，也可以直接选「粘贴原文」。','For plain text or Markdown, select chapters of the same work by the same author in one batch. Import other works separately. You can keep Markdown section headings. For a single chapter, you may simply choose “Paste text”.')),
      node('p','muted',T('只有 Word 或 PDF 时，先按章另存或复制为 UTF-8 文本；扫描件先做文字识别。ZIP 先解压，再选里面的章节文件。工作台会从原文提取篇幅、段落和句子，上传时只需提供原文。','For Word or PDF, save or copy each chapter as UTF-8 text; run OCR first on scanned pages. Unzip archives before selecting the chapter files. Supply the original prose; the workbench extracts the passages, paragraphs and sentences.')),
      advanced);
  }
  function guidePage(ctx) {
    const stages=[
      ['审核语料','Review materials','新建小说项目只需审核篇幅边界和句子，段落自动抽取。学术项目依次审核篇幅、段落和句子。可自行判断、调用已配置的模型或导入外部答卷。','New fiction projects review passage boundaries and sentences, with automatic paragraph sampling. Academic projects review passages, paragraphs and sentences in order. Review by hand, use a connected model or import responses.'],
      ['为全部入选篇幅构题','Create tasks for the selected passages','回到项目总览开始构题。每个篇幅都进入构题流程，题面通过审核后保留，并记录它对应的篇幅。','Start task generation from the project overview. Each selected passage is considered for a writing task. Approved tasks are indexed to their source passages.'],
      ['核对并下载一个 ZIP','Check the contents and download one ZIP','在项目总览核对篇幅、段落、句子、写作任务和训练留用整章的实际数量，再下载项目成果包。包中还附有扣除三类目标后的原文余段。','Check the counts for passages, paragraphs, sentences, writing tasks and untouched training chapters on the project overview, then download the project ZIP. It also includes the text left after subtracting the three target types.']
    ];
    const marker=i=>node('div','guide-marker',pixel(stepArt[i]),node('span','guide-number','0'+(i+1)));
    const content=stages.map(([a,b,c,d],i)=>node('article','guide-row',marker(i+1),
      node('div','',node('h2','',T(a,b)),node('p','',T(c,d)))));
    show(ctx,heading(T('使用指南','Getting started'),link(T('选择文件上传','Choose files to upload'),href(['datasets'],{method:'files'}),'button primary')),
      node('div','guide-list',node('article','guide-row',marker(0),stack(node('h2','',T('要上传什么文件？','What should I upload?')),fileInstructions())),
        ...content,disclosure('接口与高级工具','API and advanced tools',link(T('打开 API 调试台','Open API explorer'),'/docs'))));
    const row=workspace.querySelectorAll('.guide-row')[Number(ctx.query.get('step'))-1];
    if(row){
      row.classList.add('highlight-step');
      row.tabIndex=-1;
      row.focus({preventScroll:true});
      row.scrollIntoView({block:'center'});
    }
  }
  function datasetCounts(ds){
    return Object.values(ds.authors).reduce((sum,row)=>({chapters:sum.chapters+row.chapters,paragraphs:sum.paragraphs+row.paragraphs}),
      {chapters:0,paragraphs:0});
  }
  function authorLine(ds) {return Object.keys(ds.authors).map(friendlyAuthor).join(' / ');}
  async function sourceLibrary(ctx) {
    const [datasets,runs]=await Promise.all([get(ctx,'/datasets'),get(ctx,'/runs')]);
    const works=datasets.items, query=ctx.query.get('q')||'';
    const lower=query.trim().toLocaleLowerCase();
    const matches=works.filter(w=>(sourceName(w)+' '+authorLine(w)).toLocaleLowerCase().includes(lower));
    const selected=matches.find(w=>w.id===ctx.query.get('work'))||matches[0];
    const dest=(q,work)=>href(['library'],{...(q?{q}:{}),...(work?{work}:{})});
    const search=input('search','q');search.value=query;
    const form=node('form','collection-search',field(T('检索书名或作者','Find title or author'),search),button(T('查找','Find'),false,'submit'));
    form.setAttribute('role','search');form.onsubmit=e=>{e.preventDefault();navigate(ctx,dest(search.value.trim()));};
    if(query)form.append(link(T('清除','Clear'),dest('')));
    const feedback=notice(), example=button(T('用示例体验','Try a sample'));
    activate(ctx,example,feedback,()=>openExample(ctx,works));
    const importLink=link(T('导入原文','Import text'),href(['datasets'],{method:'files'}),'button');
    const head=heading(T('原文库','Source library'));
    if(!works.length){
      example.classList.add('primary');
      show(ctx,head,node('div','empty-library',bookSpine(),node('h2','',T('从三章示例开始','Start with three sample chapters')),
        node('p','',T('使用随包章节体验从审核到打包的流程，也可以导入自己的书。','Try the review and packaging workflow with the bundled chapters, or import a book of your own.')),
        actions(example,importLink),feedback,workflowStrip(0)));
      return;
    }
    importLink.classList.add('primary');
    head.append(actions(example,importLink));
    const list=node('div','collection-table'), details=node('section','collection-detail');
    list.append(node('div','collection-head',node('span','',T('作品与作者','Work and author')),node('span','',T('章节','Chapters'))));
    function bookSpine(){const icon=node('span','book-icon');icon.setAttribute('aria-hidden','true');return icon;}
    for(const w of matches){
      const row=link(node('div','collection-cells',bookSpine(),node('div','row-copy',node('strong','',sourceName(w)),node('small','',authorLine(w))),
        node('span','count-cell',String(datasetCounts(w).chapters))),dest(query,w.id),'collection-item');
      if(w.id===selected?.id)row.setAttribute('aria-current','true');
      list.append(row);
    }
    if(!matches.length)list.append(node('p','empty-index',T('没有找到匹配的作品。','No matching works.')));
    if(selected){
      const counts=datasetCounts(selected);
      const projects=runs.items.filter(r=>r.config.kind==='corpus'&&r.config.dataset_id===selected.id);
      const cover=node('div','library-cover',node('h2','cover-label',sourceName(selected)),node('p','cover-author',authorLine(selected)));
      details.append(cover,node('div','library-summary',String(counts.chapters),' ',T('章','chapters'),' · ',String(counts.paragraphs),' ',T('个自然段','paragraphs')),
        actions(link(T('用这份原文创建项目','Create project from this source'),href(['new'],{dataset:selected.id}),'button primary'),
          link(T('浏览章节','Read chapters'),href(['library',selected.id]),'button')));
      if(projects.length){
        details.append(node('h3','section-title',T('使用这份原文的项目','Projects using this source')));
        for(const r of projects){
          details.append(link(node('div','related-row',node('strong','',friendlyAuthor(r.config.author)),node('small','',date(r.created_at)),
            r.config.mode==='pools'?T('候选预览','Preview'):null),homeRun(r.id),'related-link'));
        }
      }
    }
    const title=node('div','pane-heading',node('h2','',T('全部作品','All works')),node('span','count-label',String(matches.length)));
    show(ctx,head,feedback,node('div','collection-layout',node('section','collection-list',title,form,list),selected?details:null),
      link(T('查看从导入到导出的操作指南','Guide to importing, reviewing and exporting'),href(['guide']),'library-guide'));
    if(selected&&ctx.query.has('work')&&window.matchMedia('(max-width: 799px)').matches)details.scrollIntoView({block:'start'});
  }
  async function libraryPage(ctx,id) {
    if(!id){await sourceLibrary(ctx);return;}
    const q=ctx.query.get('q')||'',pos=Number(ctx.query.get('offset')),offset=Number.isSafeInteger(pos)&&pos>=0?pos:0,limit=12;
    const path='/datasets/'+enc(id),base=Math.floor(offset/limit)*limit;
    const [ds,page]=await Promise.all([get(ctx,path),get(ctx,path+'/units?'+new URLSearchParams({q,limit,offset:base}))]);
    const project=ctx.query.get('project');
    const url=(term,idx)=>href(['library',id],{q:term,offset:idx,...(project?{project}:{})});
    if(offset>=page.total && offset>0){navigate(ctx,url(q,Math.max(0,page.total-1)));return;}
    const filter=input('search','q');filter.value=q;
    const form=node('form','collection-search',field(T('查找章节','Find chapters'),filter),button(T('查找','Find'),false,'submit'));
    form.onsubmit=e=>{e.preventDefault();navigate(ctx,url(filter.value.trim(),0));};
    const list=node('div','item-index'), unit=page.items[offset-base];
    page.items.forEach((ch,i)=>{
      const a=link(node('div','',node('strong','',ch.unit_title),node('small','',ch.document_title)),url(q,base+i),'index-item');
      if(ch===unit)a.setAttribute('aria-current','true');
      list.append(a);
    });
    const pager=actions(base?link(T('上一页','Previous page'),url(q,base-limit),'button'):null,
      base+limit<page.total?link(T('下一页','Next page'),url(q,base+limit),'button'):null);
    const raw=unit?await get(ctx,path+'/units/'+enc(unit.unit_id)):null;
    const reader=raw?node('article','library-chapter',node('h2','',raw.unit_title),node('p','muted',raw.document_title),prose(raw.text)):
      panel(T('没有找到匹配的章节。','No matching chapters.'));
    show(ctx,project?runBack(project):link(T('返回原文库','Back to source library'),href(['library'],{work:id}),'back'),heading(sourceName(ds),
      project?null:link(T('用这份原文创建项目','Create project from this source'),href(['new'],{dataset:id}),'button primary')),
      node('div','desk-layout',node('section','desk-index',node('div','pane-heading',node('h2','',T('章节目录','Chapters')),String(page.total)),form,list,pager),reader));
  }
  const runBack = id => link(T('返回项目总览','Back to project'),homeRun(id),'back');
  function details(zh, en, obj, open = false) {
    const d = node('details', '', node('summary', '', T(zh,en)),
      node('pre', 'copybox source', JSON.stringify(obj,null,2)));
    d.open = open;
    return d;
  }

  function choiceCard(name, value, title, description) {
    const control = input('radio',name);
    control.value = value;
    const label = node('label','choice-card',control,
      node('span','choice-copy',node('strong','',title),node('small','',description)));
    return {control,label};
  }
  function formFailure(zh,en) {
    return Error(language.text(zh,en));
  }
  function importProblem(error, chapters) {
    const msg = error.message;
    const n = Number(/Line (\d+)/i.exec(msg)?.[1] || 0);
    const chapter = chapters.find(row=>row.importLine===n) || chapters[n-1];
    const label = chapter?.unit_title || (n ? language.text('第 '+n+' 行','Line '+n) : '');
    if (msg.includes('no body text')) return formFailure(label+'：章内只有标题，请添加正文。',label+': The chapter has headings but no body. Add some text.');
    if (msg.includes('Duplicate unit_id')) return formFailure(label+'：章节编号重复，请检查章节文件。',label+': Two chapters have the same identifier. Check the file.');
    if (msg.includes('Inconsistent document metadata')) return formFailure(label+'：同一作品编号的作者或书名不一致。',label+': Chapters from the same work must use the same author and title.');
    if (msg.includes('HTTP 413')) return formFailure('文件超出大小限制，请分成较小的作品后再导入。','The upload is too large. Split it into smaller works and try again.');
    if (/HTTP 422|Expected a named|Invalid dataset name/.test(msg)) return formFailure(
      (label ? label+'：' : '')+'请检查原文和章节信息。使用章节数据文件时，每行都要包含完整的章节记录。',
      (label ? label+': ' : '')+'Check the chapter text and metadata. Each line of a chapter data file needs a complete record.');
    return error;
  }

  async function datasetsPage(ctx) {
    const [library,health] = await Promise.all([get(ctx,'/datasets'),get(ctx,'/health')]);
    const paste = choiceCard('import_method','paste',T('粘贴原文','Paste text'),T('适合一篇文章或一个章节','For one article or chapter'));
    const upload = choiceCard('import_method','files',T('选择文件','Choose files'),T('一次导入同一作品的多个章节','Import several chapters of one work'));
    const title = input('text','title');
    title.maxLength = 180;
    const author = input('text','author_name');
    author.maxLength = 256;
    const body = node('textarea','manuscript-input');
    body.name = 'chapter_text';
    body.rows = 9;
    const file = input('file','dataset');
    file.multiple = true;
    file.accept = '.txt,.md,.markdown,.jsonl,.ndjson';
    const meta = node('div','fields',field(T('作品或文章标题','Work or article title'),title),field(T('作者','Author'),author));
    const pasteField = field(T('章节正文','Chapter text'),body);
    const fileField = field(T('选择或拖入章节文件','Choose or drop chapter files'),file);
    const fileZone = node('div','file-drop-zone',pixel('import'),fileField,
      node('small','muted',T('可以分次添加。按列表顺序导入章节。','You can add files in batches. Chapters are imported in the order listed.')));
    const fileList = node('div','stack');
    const formatHelp = node('p','muted',T('选择同一作者、同一作品的 UTF-8 .txt、.md 或 .markdown 文件，每个文件一章，文件名作为章名。已有 .jsonl 或 .ndjson 时请单独选一个。',
      'Select UTF-8 .txt, .md or .markdown chapters of one work by the same author. Each filename becomes a chapter title. For .jsonl or .ndjson, select one file on its own.'));
    const fileArea = stack(formatHelp,fileZone,fileList);
    const paragraphHelp = node('p','muted',T('每个自然段另起一行即可，也支持空行和 Markdown 小标题。若 PDF 把同段折成多行，请先接回原段。',
      'Start each paragraph on a new line. Blank lines and Markdown headings also work. Rejoin lines wrapped by a PDF before import.'));
    const preview = node('div','import-preview');
    const feedback = notice();
    const submit = button(T('保存并设置项目','Save and set up project'),true,'submit');
    const sample = button(T('使用示例原文','Use a sample text'));
    const form = node('form','panel stack import-sheet',
      node('fieldset','choice-set',node('legend','',T('如何导入？','How would you like to import?')),paste.label,upload.label),
      disclosure('准备文件与下载样例','Prepare files and download samples',fileInstructions()),
      fileArea,meta,pasteField,paragraphHelp,preview,actions(submit,sample),feedback);
    const isPasted = () => paste.control.checked;
    let selectedFiles = [];
    const isStructured = () => !isPasted() && selectedFiles.length === 1 && /\.(?:jsonl|ndjson)$/i.test(selectedFiles[0].name);
    const decoder = new TextDecoder('utf-8',{fatal:true});
    const contents = new WeakMap();
    const limit = health.max_upload_bytes;
    let fileState, readError, pending = Promise.resolve(), selection = 0, previousSuggestion = '';
    function refreshMode() {
      const structured = isStructured();
      meta.hidden = structured;
      title.required = author.required = !structured;
      title.disabled = author.disabled = structured;
      pasteField.hidden = !isPasted();
      body.required = isPasted();
      body.disabled = !isPasted();
      fileArea.hidden = isPasted();
      file.required = !isPasted() && !selectedFiles.length;
      file.disabled = isPasted();
      preview.hidden = isPasted() || !selectedFiles.length;
      paragraphHelp.hidden = structured;
      feedback.replaceChildren();
    }
    function showPreview(records) {
      const picker = select('preview_chapter',records.map((c,i)=>option(String(i),c.unit_title)));
      const excerpt = node('pre','source');
      const more = node('details','',node('summary','',T('预览原文','Preview source')),
        records.length>1 ? field(T('预览章节','Preview chapter'),picker) : null,excerpt);
      function update() {
        const row = records[Number(picker.value)||0];
        const clip = row.text.slice(0,520);
        excerpt.textContent = clip + (clip.length<row.text.length ? '…' : '');
      }
      update(); picker.onchange = update;
      preview.replaceChildren(node('p','file-preview-count',T('已读入 '+records.length+' 章','Loaded '+records.length+' chapter'+(records.length===1?'':'s'))),more);
    }
    async function readSelection() {
      const ticket = ++selection;
      const files = selectedFiles.slice();
      fileState = null; readError = null;
      preview.replaceChildren();
      refreshMode();
      if (!files.length) return;
      try {
        if (files.reduce((sum,f)=>sum+f.size,0)>limit) throw formFailure('所选文件超过 '+(limit/1048576).toFixed(1)+' MiB 上限，请移除部分文件后分批导入。','This selection exceeds the '+(limit/1048576).toFixed(1)+' MiB limit. Remove some files and import them later.');
        const unsupported=files.find(f=>!/\.(?:txt|md|markdown|jsonl|ndjson)$/i.test(f.name));
        if (unsupported) throw formFailure(unsupported.name+'：请移除此文件，另存为 UTF-8 TXT 或 Markdown 后再添加。',unsupported.name+': Remove this file and save it as UTF-8 TXT or Markdown before adding it again.');
        if (!isStructured() && files.some(f=>/\.(?:jsonl|ndjson)$/i.test(f.name))) throw formFailure('章节数据文件请单独导入，不与其他文件混选。','Import a chapter data file on its own.');
        preview.replaceChildren(node('p','muted',T('正在读取原文…','Reading source text…')));
        const rows = [];
        for (const f of files) {
          let text;
          try {
            if(!contents.has(f))contents.set(f,f.arrayBuffer().then(bytes=>decoder.decode(bytes)));
            text=await contents.get(f);
          } catch (_) {
            contents.delete(f);
            throw formFailure(f.name+'：无法以 UTF-8 读取，请确认文件可用并以 UTF-8 另存。',f.name+': Could not read this file as UTF-8. Check that it is accessible and save it as UTF-8.');
          }
          if (ticket !== selection || ctx.controller.signal.aborted) return;
          if (isStructured()) {
            for (const [index,line] of text.split('\n').entries()) {
              if (!line.trim()) continue;
              let record;
              try { record = JSON.parse(line); }
              catch (_) { throw formFailure('第 '+(index+1)+' 行读取失败。请检查章节文件，或切换到粘贴原文。',
                'Line '+(index+1)+' could not be read. Check the chapter file or paste your source text.'); }
              const missing=['scholar_id','document_id','document_title','unit_id','unit_title','text'].filter(k=>typeof record?.[k] !== 'string' || !record[k].trim());
              if (missing.length) throw formFailure('第 '+(index+1)+' 行需要填写 '+missing.join('、')+'。','Line '+(index+1)+' needs a nonempty value for '+missing.join(', ')+'.');
              rows.push({...record,importLine:index+1});
            }
          } else {
            if (!text.trim()) throw formFailure(f.name+' 没有正文。',f.name+' contains no text.');
            rows.push({unit_title:f.name.replace(/\.[^.]+$/,'') || f.name,text});
          }
        }
        if (!rows.length) throw formFailure('文件中没有章节正文。','The file contains no chapters.');
        fileState = rows;
        if (!isStructured() && (!title.value || title.value === previousSuggestion)) {
          previousSuggestion = rows.length===1 ? rows[0].unit_title : '';
          title.value = previousSuggestion;
        }
        showPreview(rows);
      } catch (error) {
        if (ticket !== selection || ctx.controller.signal.aborted) return;
        readError = error;
        preview.replaceChildren(node('p','error',error.message));
      }
    }
    function changedFiles(index=0) {
      fileList.replaceChildren();
      if (selectedFiles.length) {
        const picker=select('selected_file',selectedFiles.map((f,i)=>option(String(i),(i+1)+'. '+f.name)));
        picker.value=String(Math.min(index,selectedFiles.length-1));
        const tools=actions();
        if (selectedFiles.length>1) {
          const up=button(T('上移','Move up')),down=button(T('下移','Move down'));
          function move(step) {
            const from=Number(picker.value),to=from+step;
            if(to<0 || to>=selectedFiles.length)return;
            [selectedFiles[from],selectedFiles[to]]=[selectedFiles[to],selectedFiles[from]];
            changedFiles(to);
            fileList.querySelector('select').focus();
          }
          up.onclick=()=>move(-1);down.onclick=()=>move(1);
          function updateOrderButtons() {
            up.disabled=picker.selectedIndex===0;down.disabled=picker.selectedIndex===selectedFiles.length-1;
          }
          picker.onchange=updateOrderButtons;updateOrderButtons();
          tools.append(up,down);
        }
        const remove=button(T('移除文件','Remove file'));
        remove.onclick=()=>{
          const index=Number(picker.value);
          selectedFiles.splice(index,1);
          changedFiles(index);
          (fileList.querySelector('select')||file).focus();
        };
        tools.append(remove);fileList.append(field(T('已选文件','Selected files'),picker),tools);
      }
      pending=readSelection();
    }
    function addFiles(incoming) {
      if (!incoming.length) return;
      const names=new Set(selectedFiles.map(f=>f.name));
      let duplicate;
      for (const f of incoming) {
        if (names.has(f.name)) { duplicate=f.name; continue; }
        names.add(f.name);
        selectedFiles.push(f);
      }
      changedFiles();
      if (duplicate) feedback.replaceChildren(T('已跳过同名文件 '+duplicate+'。要替换它，请先在已选文件中移除。','Skipped a duplicate filename: '+duplicate+'. Remove the selected copy first to replace it.'));
    }
    file.onchange = () => {
      addFiles(Array.from(file.files));
      file.value='';
    };
    fileZone.ondragover=e=>{e.preventDefault();fileZone.dataset.dragging='true';};
    fileZone.ondragleave=e=>{if(!fileZone.contains(e.relatedTarget))delete fileZone.dataset.dragging;};
    fileZone.ondrop=e=>{
      e.preventDefault(); delete fileZone.dataset.dragging;
      addFiles(Array.from(e.dataTransfer.files));
    };
    paste.control.onchange = upload.control.onchange = () => {
      refreshMode();
      if (!isPasted() && selectedFiles.length) pending = readSelection();
      else selection++;
    };
    if(ctx.query.get('method')==='paste')paste.control.checked=true;else upload.control.checked=true;
    refreshMode();
    activate(ctx,sample,feedback,()=>openExample(ctx,library.items));
    activate(ctx,submit,feedback,async () => {
      if (!isPasted()) await pending;
      if (!isPasted() && (!fileState || readError)) throw readError || formFailure('请先选择文件。','Choose a file first.');
      const structured = isStructured();
      const book = title.value.trim(), authorName = author.value.trim();
      if (!structured && (!book || !authorName)) throw formFailure('请填写作品标题和作者。','Enter a title and author.');
      if (isPasted() && !body.value.trim()) throw formFailure('请先粘贴章节正文。','Paste the chapter text first.');
      const chapters = isPasted() ? [{unit_title:book,text:body.value}] : fileState;
      let source;
      if (structured) source = selectedFiles[0];
      else {
        const docID = crypto.randomUUID();
        source = new Blob(chapters.map((row,i)=>JSON.stringify({scholar_id:authorName,document_id:docID,document_title:book,
          unit_id:docID+'-'+(i+1),unit_title:row.unit_title,text:row.text})+'\n'),{type:'application/x-ndjson'});
      }
      if (source.size>limit) throw formFailure('正文超过上传限制，请分成较小的作品。','The text exceeds the upload limit. Split it into smaller works.');
      const name = structured ? selectedFiles[0].name : book.replace(/[\\/]/g,'／');
      let dataset;
      try {
        dataset = await api('/datasets?'+new URLSearchParams({name}),{method:'POST',headers:{'Content-Type':'application/x-ndjson'},body:source});
      } catch(error) { throw importProblem(error,chapters); }
      navigate(ctx,href(['new'],{dataset:dataset.id}));
    },form);
    show(ctx,heading(T('导入原文','Import a work')),form);
  }
  function projectTitle(name, level) {
    const title=node(level,'project-title',name);
    if(level==='h1')title.tabIndex=-1;
    return title;
  }

  function sourceFolio(ctx, project) {
    const art=node('img','studio-art');
    art.src='/pixel-studio.png';art.alt='';art.width=1536;art.height=1024;
    const drawing=node('div','drafting-board',node('i','crosshair'),node('i','crosshair'),
      node('i','crosshair'),node('i','crosshair'),node('i','dimension'),node('i','dimension vertical'),
      node('i','spark'),node('i','spark small-spark'),art);
    drawing.setAttribute('aria-hidden','true');
    const figure=node('div','project-folio',drawing);
    if(!project)return figure;
    const cfg=project.config;
    // The cover is optional: render the work and its actions without waiting for the first chapter.
    const query=new URLSearchParams({author:cfg.author});
    get(ctx,'/datasets/'+enc(cfg.dataset_id)+'/excerpt?'+query).then(excerpt=>{
      if(ctx!==current || !excerpt.excerpt || excerpt.scholar_id!==cfg.author)return;
      const citation=[excerpt.document_title,excerpt.unit_title].filter(Boolean).join(' · ');
      const source=node('div','folio-citation',citation);
      source.title=citation;
      const sheet=node('div','folio-sheet',node('div','folio-caption',T('原章摘录','From the manuscript')),
        node('blockquote','folio-quote',excerpt.excerpt),source);
      if(Number.isInteger(excerpt.unit_offset)&&excerpt.unit_offset>=0){
        const read=link(T('阅读此章','Read chapter'),href(['library',cfg.dataset_id],{offset:excerpt.unit_offset,project:project.id}),'folio-read');
        sheet.append(read);
      }
      const toggle=button(T('查看原章摘录','Show excerpt'));
      toggle.className='folio-toggle';
      sheet.id='source-excerpt';
      toggle.setAttribute('aria-controls',sheet.id);
      const setOpen=open=>{
        sheet.hidden=!open;
        drawing.hidden=open;
        toggle.setAttribute('aria-expanded',String(open));
        toggle.replaceChildren(pixel(open?'close':'guide'),open?T('收起摘录','Hide excerpt'):T('查看原章摘录','Show excerpt'));
      };
      toggle.onclick=()=>setOpen(sheet.hidden);
      setOpen(false);
      figure.append(toggle,sheet);
    }).catch(()=>{/* The illustration also works without an excerpt. */});
    return figure;
  }

  function stagePriority(project,delivery) {
    const active=delivery?.stage==='tasks'?delivery.task_status:project.status;
    if(active==='waiting_review'||delivery?.stage==='tasks_needed')return 0;
    if(['failed','interrupted'].includes(active)||delivery?.stage==='unavailable')return 1;
    if(['running','queued'].includes(active))return 2;
    return project.config.mode==='pools'?4:3;
  }

  async function projectsPage(ctx) {
    const [runs,datasets]=await Promise.all([get(ctx,'/runs'),get(ctx,'/datasets')]);
    const projects=runs.items.filter(r=>r.config.kind==='corpus');
    const importAction=link(T('导入原文','Import text'),href(['datasets'],{method:'files'}),'button');
    const fromLibrary=link(T('使用已有原文','Use existing text'),href(['library']),'button');
    importAction.prepend(pixel('upload'));
    fromLibrary.prepend(pixel('books'));
    if(!projects.length){
      const hasText=datasets.items.length>0;
      const sample=button(T('用示例体验','Try a sample')),feedback=notice();
      sample.prepend(pixel('play'));
      activate(ctx,sample,feedback,()=>openExample(ctx,datasets.items));
      (hasText?fromLibrary:importAction).classList.add('primary');
      const how=hasText?T('选一份已导入的原文和一位作者，创建取材项目。','Choose an imported work and an author to start your project.'):
        T('从学术著作或小说中提取篇幅、段落和句子。\n为入选篇幅生成写作任务，连同剩余语料一起打包。','Extract passages, paragraphs and sentences from academic works or fiction. Create writing tasks and download everything, including unused text, in one ZIP.');
      const intro=node('div','project-hero-copy',node('p','hero-label',T('语料工作台','Corpus studio')),
        projectTitle(hasText?T('从已有原文开始','Start with your library'):T('把原文变成实验语料','Build a corpus from your text'),'h1'),
        node('p','hero-description',how),actions(hasText?fromLibrary:importAction,hasText?importAction:null,sample),
        !hasText?node('p','file-hint',T('每章一个 TXT 或 Markdown 文件，也可导入章节 JSONL。','One TXT or Markdown file per chapter, or one chapter-based JSONL file.')):null,feedback);
      const desk=sourceFolio(ctx);
      show(ctx,node('section','project-hero welcome-hero',intro,desk),processMap(desk));
      return;
    }
    const filter=ctx.query.get('q')||'';
    const search=input('search','q');search.value=filter;
    const form=node('form','collection-search',field(T('检索作品或作者','Find a work or author'),search),button(T('查找','Find'),false,'submit'));
    form.onsubmit=e=>{e.preventDefault();navigate(ctx,href(['projects'],search.value.trim()?{q:search.value.trim()}:{}));};
    if(filter)form.append(link(T('清除筛选','Clear filter'),href(['projects'])));
    const sources=new Map(datasets.items.map(d=>[d.id,d]));
    const matches=projects.filter(r=>(sourceName(sources.get(r.config.dataset_id))+' '+r.config.author).toLocaleLowerCase().includes(filter.toLocaleLowerCase()));
    const pageSize=12, rawPage=Number(ctx.query.get('page')||1);
    const page=Math.min(Math.max(1,Number.isSafeInteger(rawPage)?rawPage:1),Math.max(1,Math.ceil(matches.length/pageSize)));
    const visible=matches.slice((page-1)*pageSize,page*pageSize);
    const list=node('div','project-list');
    const deliveries=await Promise.all(visible.map(r=>r.status==='completed'&&r.config.mode==='reviewed'
      ?get(ctx,runPath(r.id,'/delivery')).catch(()=>({stage:'unavailable'})):null));
    if(ctx!==current)return;
    for(const [index,run] of visible.entries()){
      const cfg=run.config,delivery=deliveries[index];
      const title=sourceName(sources.get(cfg.dataset_id));
      let state=status(run.status);
      if(cfg.mode==='pools'&&run.status==='completed')state=deliveryLabel('preview');
      else if(delivery)state=delivery.stage==='tasks'&&delivery.task_status!=='completed'
        ?status(delivery.task_status):deliveryLabel(delivery.stage);
      const phase=delivery?.stage;
      const art=phase==='ready'?'parcel':phase==='tasks'||phase==='tasks_needed'?'pencil':
        run.status==='waiting_review'?'inspect':'import';
      list.append(link(node('article','project-entry',node('div','project-identity',pixel(art),
        node('div','',node('strong','',title),node('small','',friendlyAuthor(cfg.author),' · ',date(run.created_at)))),
        node('span','project-phase',state),node('span','project-open',T('打开项目','Open project'),pixel('arrow'))),homeRun(run.id),'project-link'));
    }
    if(!matches.length)list.append(node('p','muted',T('没有匹配的项目。','No projects match this search.')));
    const pageLink=(n,label)=>link(label,href(['projects'],{page:n,...(filter?{q:filter}:{})}),'button');
    const pager=actions(page>1?pageLink(page-1,T('上一页','Previous page')):null,page*pageSize<matches.length?pageLink(page+1,T('下一页','Next page')):null);
    importAction.classList.add('primary');
    const pageHeading=heading(T('我的项目','My projects'),actions(importAction,fromLibrary));
    if(filter||page!==1){
      show(ctx,pageHeading,form,list,pager);
      return;
    }
    const recent=new Map(visible.map((r,i)=>[r.id,deliveries[i]]));
    // List pagination must never hide a pending review or a stopped run.
    // Only a completed corpus with an active child needs another delivery lookup.
    const openParents=new Set(runs.items.filter(r=>r.config.kind==='tasks'&&r.status!=='completed')
      .map(r=>r.config.parent_run_id));
    let run, state, priority=Infinity;
    for(const project of projects){
      let candidate=recent.get(project.id);
      if(!recent.has(project.id)&&project.status==='completed'){
        if(!openParents.has(project.id))continue;
        candidate=await get(ctx,runPath(project.id,'/delivery')).catch(()=>({stage:'unavailable'}));
        if(ctx!==current)return;
      }
      const rank=stagePriority(project,candidate);
      if(rank<priority){run=project;state=candidate;priority=rank;}
      if(rank===0)break;
    }
    const cfg=run.config,delivery=state||{stage:cfg.mode==='pools'?'preview':'corpus'};
    const task=runs.items.find(item=>item.id===delivery.task_run_id);
    const action=projectAction(ctx,run,delivery,task);
    let next=action.next;
    if(delivery.stage==='ready'||!next.childElementCount){
      const label=delivery.stage==='ready'?T('核对成果包','Check project ZIP'):T('查看项目进度','View project progress');
      next=actions(link(label,homeRun(run.id),'button primary'));
    }
    const copy=node('div','project-hero-copy',node('p','hero-label',T('继续项目','Continue a project')),
      projectTitle(sourceName(sources.get(cfg.dataset_id)),'h2'),
      node('p','hero-meta',friendlyAuthor(cfg.author),' · ',term(cfg.genre)),node('p','hero-state',action.title),
      next,action.feedback);
    show(ctx,pageHeading,node('section','project-hero',copy,sourceFolio(ctx,run)),
      node('section','project-shelf',node('div','shelf-tools',node('h2','',T('全部项目','All projects'),
        node('span','count-label',String(projects.length))),form),list,pager));
    watchProject(ctx,action.active,action.feedback,()=>!search.value&&document.activeElement!==search);
  }
  function promptSelect(code) {
    const n = select('prompt_language',[option('zh','中文'),option('en','English')]);
    n.value = code || 'zh';
    return n;
  }
  // Retrying a failed request with the same form values reuses its request key.
  function createOnSubmit(ctx, form, submit, feedback, config) {
    let body, key;
    activate(ctx,submit,feedback,async () => {
      const json = config();
      const next = JSON.stringify(json);
      if (next !== body) {
        body = next;
        key = Array.from(crypto.getRandomValues(new Uint32Array(4)),n=>n.toString(16).padStart(8,'0')).join('');
      }
      const created = await api('/runs',{method:'POST',json,headers:{'Idempotency-Key':key}});
      navigate(ctx,homeRun(created.id));
    },form);
  }
  async function createCorpusPage(ctx) {
    const [library,health] = await Promise.all([get(ctx,'/datasets'),get(ctx,'/health')]);
    const datasets = library.items;
    const title = heading(T('设置项目','Set up project'));
    if (!datasets.length) {
      const sample = button(T('使用示例原文','Use a sample text'));
      const feedback = notice();
      activate(ctx,sample,feedback,()=>openExample(ctx,datasets));
      show(ctx,title,panel(node('h2','',T('先选一份原文','Start with some source text')),
        node('p','muted',T('可以粘贴文章、导入章节文件，或先用示例熟悉操作。','Paste an article, import chapter files or try a sample first.')),
        actions(link(T('导入原文','Import a work'),href(['datasets']),'button primary'),sample),feedback));
      return;
    }
    const ds = select('dataset_id',datasets.map(d=>option(d.id,sourceName(d))));
    if (datasets.some(d=>d.id===ctx.query.get('dataset'))) ds.value=ctx.query.get('dataset');
    const author = select('author',[]);
    const sourceInfo = node('p','muted');
    function selected() { return datasets.find(d=>d.id===ds.value); }
    function describe() {
      const a = selected().authors[author.value];
      sourceInfo.replaceChildren(T('此次提取将使用该作者的 '+a.chapters+' 章原文，共 '+a.paragraphs+' 个自然段。',
        'Using '+a.chapters+' source chapter'+(a.chapters===1?'':'s')+' and '+a.paragraphs+' paragraph'+(a.paragraphs===1?'':'s')+' by this author.'));
    }
    function listAuthors(preferred) {
      author.replaceChildren(...Object.keys(selected().authors).map(a=>option(a,friendlyAuthor(a))));
      if (typeof preferred==='string' && Object.hasOwn(selected().authors,preferred)) author.value=preferred;
      describe();
    }
    listAuthors(ctx.query.get('author')); ds.onchange=()=>listAuthors(); author.onchange = describe;
    const genre = select('genre',[option('academic','学术与论述','Academic and argumentative'),option('fiction','小说与叙事','Fiction and narrative')]);
    if (ctx.query.get('genre')==='fiction') genre.value='fiction';
    const preview = input('checkbox','preview');
    preview.checked=ctx.query.get('mode')==='pools';
    const requestedLanguage=ctx.query.get('prompt_language');
    const prompt = promptSelect(['en','zh'].includes(requestedLanguage)?requestedLanguage:language.code);
    const options = node('details','',node('summary','',T('调整筛选选项','Selection options')),
      node('div','fields',field(T('审核语言','Review language'),prompt)));
    const fictionInfo = node('p','',T(
      '每个输入单元应是一篇短篇小说或一章。审核篇幅边界后，系统从剩余原文切出约 800 个 E5 tokens 的片段，随机抽取 100–200 tokens 的完整自然段，前后各留至少 100 tokens。段落免审，下一步审核句子。',
      'Use one short story or chapter per input unit. Once you review the passage boundaries, the workbench divides the remaining text into excerpts of about 800 E5 tokens. It randomly selects complete paragraphs of 100–200 tokens with at least 100 tokens on each side. You skip paragraph review and review sentences next.'));
    const reviewInfo = node('p','muted',health.model_service ?
      T('进入审核阶段后，可在审阅页使用已连接的模型。','When a review is ready, you can use the connected model in the review workspace.') :
      T('进入审核阶段后需要提交审核意见，流程才会继续。','Once a review is ready, it needs a decision before extraction can continue.'));
    const feedback = notice();
    const submit = button(T('创建项目','Create project'),true,'submit');
    function updateMode() {
      options.hidden = reviewInfo.hidden = preview.checked;
      fictionInfo.hidden = preview.checked || genre.value!=='fiction';
      prompt.disabled = preview.checked;
      submit.replaceChildren(preview.checked?T('生成预览','Generate preview'):T('创建项目','Create project'));
    }
    function configure() {
      if (!health.model_ready) throw formFailure('本机还未准备好切分模型。','The local text segmentation model is not ready.');
      return {kind:'corpus',dataset_id:ds.value,author:author.value,genre:genre.value,mode:preview.checked?'pools':'reviewed',
        prompt_language:prompt.value};
    }
    preview.onchange=genre.onchange=updateMode;
    updateMode();
    const requirement = health.model_ready ? null : panel(node('h2','',T('启动时选一下切分模型','Choose the extraction model at startup')),
      node('p','',T('作品已经保存在文库。用项目内的 multilingual-e5-small 模型文件夹重新启动工作台，然后从文库打开这部作品继续提取。','Your work is saved in the library. Restart the workbench with your multilingual-e5-small folder, then open this work in the library to continue.')),
      node('p','muted',T('Windows 启动器会提示选择模型文件夹。终端启动时使用 --model-path 指定目录。首次下载模型的命令在安装说明里。','The Windows launcher can prompt for the model folder. From a terminal, pass the directory with --model-path. The installation guide includes the first-time download command.')),
      link(T('打开安装说明','Open installation guide'),'https://github.com/SPZ2025/Personal-Turing-Test-Tool#快速开始','setup-guide'));
    if (requirement) {
      const guide=requirement.querySelector('a');
      guide.target='_blank';guide.rel='noopener noreferrer';
      guide.href=language.code==='en'?'https://github.com/SPZ2025/Personal-Turing-Test-Tool/blob/main/README.en.md#quick-start':guide.href;
    }
    submit.disabled = !health.model_ready;
    const form = node('form','stack',
      panel(node('h2','',T('选择原文','Choose the source')),
        node('div','fields',field(T('作品','Work'),ds),field(T('作者','Author'),author),field(T('文体','Text type'),genre)),sourceInfo),
      panel(node('h2','',T('语料审核','Material review')),fictionInfo,reviewInfo,options),
      panel(node('h2','',T('提取规模与训练留量','Sampling and training reserve')),
        node('p','',T('按所选作者的原文 token 数等比例计算目标，集中取样，留用整章随成果包交付。','Targets scale with the selected author’s source tokens. Untouched training chapters are included in the project ZIP.')),
        node('p','',T('25 万 tokens 对应 20 篇幅、30 段落、40 句子；50 万对应 40、60、80。','250,000 tokens target 20 passages, 30 paragraphs and 40 sentences. At 500,000 tokens the targets are 40, 60 and 80.')),
        node('small','muted',T('质量不足时记录缺口。单章作品参与提取后，无法同时预留完整章。','Shortfalls are reported when too few items qualify. Extracting from a sole chapter leaves no whole chapter in reserve.'))),
      disclosure('高级选项','Advanced options',node('label','check',preview,T('仅预览候选','Preview candidates only')),node('p','muted',T('预览产生三个未审核的候选池。需要写作任务和最终 ZIP 时，请创建正式项目。','Preview produces three unreviewed candidate pools. Create a reviewed project for writing tasks and a final ZIP.'))),requirement,actions(submit),feedback);
    createOnSubmit(ctx,form,submit,feedback,configure);
    show(ctx,title,form);
  }

  function methodGuide(genre,write) {
    const fiction=genre==='fiction';
    const rows=fiction?[
      ['分析场景','Map the scene','读原篇幅，记录人物原名或称谓、关系、行动先后和谁知道什么。','Read the passage for its cast, relationships, actions and knowledge boundaries.'],
      ['从叙事图构题','Build from the scene map','独立构题者只看叙事图和长度，写出五字段题面。','A fresh constructor receives the map and length to build a five-field task.'],
      ['对照原文审核','Audit against the original','核对可执行性、场景对应、创作空间和视角。每项至少 4/5，最多修订两轮。','Check executability, scene fidelity, creative freedom and perspective. Each score must reach 4/5, with up to two revisions.']
    ]:[
      ['分析论证','Map the argument','读原文并用证据定位问题、核心成分和关系。','Read the passage and ground its question, components and relations in textual evidence.'],
      ['从论证图构题','Build from the argument map','构题者只看论证图。保留中心问题和宏观主线，让答案保持开放。','The constructor sees only the map and preserves the central question and broad line of argument while leaving the answer open.'],
      ['检验题面','Audit the task','独立审核者对照原文打分。必要时修题或重做论证图，最多修订两轮。','A separate reviewer scores the task against the passage. Feedback can trigger task revision or a corrected map, with up to two revisions.']
    ];
    if(fiction&&write)rows.push(['盲写正文','Blind draft','独立写作者只看已批准的题面，生成可与原作对照的正文。','A fresh writer sees only the approved task and produces a draft you can compare with the original.']);
    return node('ol','method-steps',...rows.map(([a,b,c,d])=>node('li','',node('strong','',T(a,b)),node('p','muted',T(c,d)))));
  }
  function connectionPanel(ctx,conn) {
    const url=input('url','endpoint'), model=input('text','model'), key=input('password','key');
    url.required=model.required=true;key.autocomplete='off';
    const save=button(T('保存连接','Save connection'),false,'submit'), info=notice();
    const help=node('small','muted',T('可粘贴服务商提供的 /v1 基础地址，或直接填写 Chat Completions 接口。','Paste the provider’s /v1 base URL or the full Chat Completions endpoint.'));
    const target=node('p','muted');
    const allowHttp=input('checkbox','allow_remote_http');
    const consent=node('label','check',allowHttp,T('我同意向此地址使用未加密的 HTTP。执行时，访问密钥（如有）和送审材料会明文传输。',
      'I agree to use unencrypted HTTP for this address. Running a model step will send the access key (if supplied) and review material in plain text.'));
    let lastAddress;
    function refreshEndpoint(){
      const raw=url.value.trim();
      if(raw!==lastAddress){allowHttp.checked=false;lastAddress=raw;}
      let parsed;
      try { parsed=new URL(raw); } catch {}
      const valid=parsed && /^https?:\/\//i.test(raw) && !parsed.username && !parsed.password && !/[?#\\\s]/.test(raw);
      const remoteHttp=Boolean(valid && parsed.protocol==='http:' && !/^http:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:\/|$)/i.test(raw));
      allowHttp.required=remoteHttp;allowHttp.disabled=!remoteHttp;consent.hidden=!remoteHttp;
      target.hidden=!valid;
      target.replaceChildren();
      if(valid){
        const basePath=parsed.pathname.replace(/\/+$/,'');
        const endpoint=basePath.endsWith('/v1') ? raw.replace(/\/+$/,'')+'/chat/completions' : raw;
        target.append(T('执行时请求的地址','Endpoint used for execution'),' · ',node('code','',endpoint));
      }
      url.setCustomValidity(raw && !valid ? language.text('请填写 http:// 或 https:// 服务地址，并移除地址中的凭据、查询参数或片段。',
        'Enter an http:// or https:// address without embedded credentials, a query string or a fragment.') : '');
    }
    url.addEventListener('input',refreshEndpoint);url.addEventListener('change',refreshEndpoint);
    refreshEndpoint();
    const form=node('form','stack',field(T('模型服务地址','Model API address'),url),help,target,consent,
      field(T('模型名','Model name'),model),field(T('访问密钥（如服务需要）','Access key (if required)'),key),
      node('small','muted',T('设置仅保存在本次工作台服务的内存中。点击执行时才会请求模型。','Settings stay in memory for this workbench session. A request is sent when you run a model step.')),actions(save),info);
    activate(ctx,save,info,async()=>{
      refreshEndpoint();
      if(!form.reportValidity()){info.replaceChildren();return;}
      await api('/model-connection',{method:'PUT',json:{endpoint:url.value.trim(),model:model.value.trim(),key:key.value,allow_remote_http:!allowHttp.disabled && allowHttp.checked}});
      key.value='';if(ctx===current)route();
    },form);
    const state=conn.configured?node('p','',T('本次会话已保存的配置','Settings saved for this session'),' · ',conn.model,' · ',conn.service):
      node('p','',T('尚未配置模型。你可以在这里填写服务信息，也可以由独立审核者回传答卷。','No model is configured. Enter a service here or import responses from an independent reviewer.'));
    const box=node('details','reader-disclosure',node('summary','',T('设置审核与构题模型','Review and writing model settings'),
      conn.configured?T('（已保存）',' (saved)'):null),state,form);
    if(conn.configured){
      const clear=button(T('断开连接','Disconnect')),msg=notice();box.append(actions(clear),msg);
      activate(ctx,clear,msg,async()=>{await api('/model-connection',{method:'DELETE'});if(ctx===current)route();});
    }
    return box;
  }
  function deliveryLabel(stage) {
    return term(stage,{
      preview:['候选预览','Candidate preview'],corpus:['审核语料','Material review'],
      tasks_needed:['待构题','Ready to create tasks'],tasks:['篇幅构题中','Writing tasks in progress'],ready:['成果包就绪','ZIP ready'],unavailable:['需检查成果文件','Check project files']
    });
  }
  function samplingSummary(r) {
    const fmt=n=>Number(n||0).toLocaleString();
    const finished=r.phase==='complete';
    const table=node('table','budget-table');
    table.append(node('thead','',node('tr','',...[T('材料','Material'),T('目标','Target'),T('实际','Selected'),T('缺口','Shortfall')].map(h=>node('th','',h)))));
    const body=node('tbody');
    for(const kind of ['passages','paragraphs','sentences'])body.append(node('tr','',node('th','',term(kind)),
      node('td','',r.targets?.[kind]!=null?fmt(r.targets[kind]):'—'),node('td','',finished&&r.selected?.[kind]!=null?fmt(r.selected[kind]):'—'),node('td','',finished&&r.shortfall?.[kind]!=null?fmt(r.shortfall[kind]):'—')));
    table.append(body);
    const counts=node('dl','budget-facts');
    function fact(zh,en,n){counts.append(node('dt','',T(zh,en)),node('dd','',fmt(n)));}
    fact('有效原文 tokens','Source tokens',r.total_tokens);
    fact('进入提取的 tokens','Extraction tokens',r.extraction_tokens);
    if(finished){
      fact('训练留用 tokens','Training reserve tokens',r.reserve_tokens);
      fact('训练留用整章','Reserved chapters',r.reserve_chapters);
      if(r.excluded_duplicate_tokens)fact('因重复未进留用集的 tokens','Tokens excluded from reserve for duplication',r.excluded_duplicate_tokens);
    }
    const content=[node('h2','',T('取样与训练留量','Sampling and training reserve')),counts,table];
    if(r.mode==='pools')content.push(node('small','muted',T('实际数量为三类独立候选池的条数。','Counts refer to the three independent candidate pools.')));
    return panel(...content);
  }
  function projectAction(ctx,parent,delivery,task) {
    const parentId=parent.id,stage=delivery.stage,preview=parent.config.mode==='pools',ready=stage==='ready';
    const active=stage==='tasks'&&task?task:parent;
    const next=actions(),feedback=notice();
    let title,copy;
    if(stage==='unavailable' || (stage==='tasks'&&!task)){
      title=T('请核对项目状态','Check the current project status');
      copy=T('打开项目查看当前状态。','Open this project to see its latest status.');
      next.append(link(T('核对项目','Check project'),homeRun(parentId),'button primary'));
    }else if(ready){
      title=T('项目成果包已就绪','Your project ZIP is ready');
      copy=T('核对下方数量，然后下载包含语料、写作任务和剩余原文的成果包。','Check the counts below, then download your materials, writing tasks and remaining source text together.');
      const download=button(T('下载项目成果包','Download project ZIP'),true);
      next.append(download);
      activate(ctx,download,feedback,async()=>{
        feedback.replaceChildren(T('正在校验文件并打包…','Verifying files and preparing your ZIP…'));
        await api(runPath(parentId,'/delivery/prepare'),{method:'POST',json:{},signal:ctx.controller.signal});
        if(current!==ctx)return;
        const transfer=link('', '/api/v1'+runPath(parentId,'/delivery/download'));
        transfer.download='project-'+parentId+'.zip';transfer.hidden=true;next.append(transfer);
        transfer.click();transfer.remove();
        feedback.replaceChildren(T('已请求下载。可在浏览器下载记录中查看进度。','Download requested. Check your browser’s downloads for progress.'));
      });
    }else if(stage==='tasks_needed'){
      const n=delivery.counts.passages;
      title=T(n+' 篇已入选，可以构题',n===1?'1 passage is ready for a writing task':n+' passages are ready for writing tasks');
      copy=T('为本项目全部入选篇幅准备构题材料。按阶段完成构题与审核后，回到这里下载成果包。','Prepare writing tasks for every selected passage. Complete the writing and review stages, then return here for the ZIP.');
      const start=button(T('为全部篇幅构题','Create tasks for all passages'),true);next.append(start);
      activate(ctx,start,feedback,async()=>{
        const child=await api(runPath(parentId,'/delivery/tasks'),{method:'POST',json:{}});
        navigate(ctx,child.status==='waiting_review'?href(['runs',child.id,'jobs']):homeRun(parentId));
      });
    }else if(active.status==='waiting_review'){
      const corpus=active.config.kind==='corpus';
      title=corpus?T('语料等待审核','Materials are ready for review'):T('写作任务等待处理','Writing tasks need a response');
      copy=corpus?T('阅读当前组的候选和前后文，提交判断。每组答卷会保存到这个项目。','Read the current candidates in context and submit your decisions. Each response is saved to this project.'):
        T('打开当前构题环节，使用模型或提交独立完成的答卷。','Open the current writing stage to run a model or submit an independently prepared response.');
      next.append(link(corpus?T('审核语料','Review materials'):T('继续构题','Continue writing tasks'),href(['runs',active.id,'jobs']),'button primary'));
    }else if(['failed','interrupted'].includes(active.status)){
      title=T('项目等待恢复','Project needs attention');
      copy=active.error?node('p','hero-error',active.error):T('可从已保存的进度继续。','Resume from the saved checkpoint.');
      const resume=button(T('从断点继续','Resume project'),true);next.append(resume);
      activate(ctx,resume,feedback,async()=>{await api(runPath(active.id,'/resume'),{method:'POST',json:{}});navigate(ctx,homeRun(parentId));});
    }else if(preview&&parent.status==='completed'){
      title=T('候选预览已就绪','Candidate preview is ready');
      copy=T('可对照原文浏览三类候选。要生成包含写作任务的正式成果包，请从这份原文创建审核项目。','Browse the three candidate types in context. To produce a ZIP with writing tasks, start a reviewed project using this source.');
      next.append(link(T('浏览候选','Browse candidates'),href(['runs',parentId,'results']),'button primary'),
        link(T('使用此原文创建正式项目','Create reviewed project'),href(['new'],{
        dataset:parent.config.dataset_id,author:parent.config.author,genre:parent.config.genre,prompt_language:parent.config.prompt_language
      }),'button'));
    }else{
      title=active.status==='queued'?T('已排队','Project queued'):T('正在处理','Processing');
      copy=T('本页会自动更新。离开后可从「我的项目」继续。','This page updates automatically. Reopen it from My projects whenever you return.');
    }
    return {active,title,copy,next,feedback};
  }
  function watchProject(ctx,active,feedback,canRefresh=()=>true) {
    if(['running','queued','waiting_review'].includes(active.status)) {
      const poll=async()=>{
        if(ctx!==current)return;
        try{
          const snapshot=await get(ctx,runPath(active.id));
          if(canRefresh()&&(snapshot.status!==active.status || snapshot.updated_at!==active.updated_at)){
            if(ctx===current)route();return;
          }
          if(ctx===current)ctx.timer=setTimeout(poll,active.status==='waiting_review'?6000:1800);
        }catch(error){if(ctx===current)report(feedback,error);}
      };
      ctx.timer=setTimeout(poll,active.status==='waiting_review'?6000:1800);
    }
  }
  async function projectPage(ctx,id) {
    let delivery;
    try{delivery=await get(ctx,runPath(id,'/delivery'));}
    catch(error){
      if(ctx!==current)return;
      const run=await get(ctx,runPath(id));
      const projectId=run.config.parent_run_id||id;
      const parent=projectId===id?run:await get(ctx,runPath(projectId));
      const dataset=parent.config.dataset_id;
      const source=await get(ctx,'/datasets/'+enc(dataset));
      const retry=button(T('重新检查','Check again'),true);retry.onclick=route;
      show(ctx,link(T('我的项目','My projects'),href(['projects']),'back'),heading(sourceName(source)),
        panel(node('h2','',T('暂时无法核对成果包','Could not verify the project ZIP')),node('p','error',error.message),
          actions(retry,parent.status==='completed'?link(T('浏览已有材料','Browse available materials'),href(['runs',projectId,'results']),'button'):null,
            link(T('从此原文新建项目','Start a project with this source'),href(['new'],{dataset,author:parent.config.author,genre:parent.config.genre}),'button'))));
      return;
    }
    if(ctx!==current)return;
    if(location.hash!==homeRun(delivery.corpus_run_id)){
      // Keep old bookmarks and child-run URLs on the canonical project.
      history.replaceState(null,'',homeRun(delivery.corpus_run_id));
    }
    const parentId=delivery.corpus_run_id;
    const parent=await get(ctx,runPath(parentId));
    const [source,task,sample]=await Promise.all([
      get(ctx,'/datasets/'+enc(parent.config.dataset_id)),
      delivery.task_run_id?get(ctx,runPath(delivery.task_run_id)):null,
      get(ctx,runPath(parentId,'/sampling')).catch(()=>({report:null}))
    ]);
    if(ctx!==current)return;
    workspace.dataset.view='project';
    const stage=delivery.stage, preview=parent.config.mode==='pools';
    const ready=stage==='ready';
    const step=ready?3:['tasks_needed','tasks'].includes(stage)?2:1;
    ctx.flowStep=preview?null:step;
    const action=projectAction(ctx,parent,delivery,task);
    const kinds=['passages','paragraphs','sentences','tasks','training_reserve'];
    const packagePanel=node('section','panel stack',node('h2','',preview?T('候选内容','Candidate contents'):T('成果包内容','Package contents')));
    const contents=node('div','package-grid');
    for(const k of (preview?kinds.slice(0,3):kinds)){
      const n=delivery.counts[k]??(preview&&sample.report?.phase==='complete'?sample.report.selected?.[k]:null);
      const target=k==='tasks'?task:parent;
      const label=k==='training_reserve'?T('剩余语料','Remaining text'):term(k);
      const count=Number.isInteger(n)?node('span','package-count',String(n)):node('span','package-pending',T('待统计','Pending'));
      const box=node('div','package-entry',node('span','package-label',label),count,
        k==='training_reserve'?node('small','',T('训练留用整章','untouched training chapters')):null);
      if(k!=='training_reserve'&&target?.status==='completed'&&(!Number.isInteger(n)||n>0)){
        const review=link(box,href(['runs',target.id,'results'],{kind:k}),'package-item');
        review.title=language.text('浏览条目','Browse items');contents.append(review);
      }else contents.append(node('div','package-item',box));
    }
    packagePanel.append(contents);
    if(ready&&delivery.counts.passages===0)packagePanel.append(node('p','muted',T('本次没有入选篇幅，写作任务为零。其他材料和剩余语料仍可下载。','This project selected no passages, so it has no writing tasks. Other materials and remaining text are available in the ZIP.')));
    if(!preview)packagePanel.append(node('p','muted',T('剩余语料分为两份：可独立用于训练的整章，以及扣除三类目标后的原文余段。余段可能出现在题目上下文中。','Remaining text comes in two files: whole chapters reserved for training and text left after subtracting the three target types. The latter may appear in question contexts.')));
    if(ready&&delivery.counts.passages>delivery.counts.tasks)packagePanel.append(node('p','muted',T('部分篇幅未产生通过审核的题面。任务索引列出已通过题面与篇幅的对应关系。','Some passages yielded no approved task. The task index links each approved task to its passage.')));
    const meta=node('p','hero-meta',friendlyAuthor(parent.config.author),' · ',term(parent.config.genre));
    const state=node('section','project-hero project-state',
      node('div','project-hero-copy',projectTitle(sourceName(source),'h1'),meta,
        node('h2','hero-state',action.title),node('div','hero-description',action.copy),action.next,action.feedback),
      sourceFolio(ctx,parent));
    if(['running','queued'].includes(action.active.status))state.classList.add('processing');
    const sampling=sample.report?disclosure('取样配额与训练留量','Sampling targets and reserve',samplingSummary(sample.report)):null;
    show(ctx,link(T('我的项目','My projects'),href(['projects']),'back'),state,packagePanel,sampling,
      link(T('查看导入的原文','Read the imported chapters'),href(['library',source.id],{project:parentId})));
    watchProject(ctx,action.active,action.feedback);
  }

  const stageTitles = {
    boundary:['检查篇幅边界','Check passage boundaries'], paragraph:['评读候选段落','Review paragraphs'],
    sentence:['挑选有实义的句子','Select meaningful sentences'], map:['梳理叙事线索','Map the scene'],
    task:['撰写小说题面','Compose fiction tasks'], audit:['核对写作题面','Evaluate writing tasks'],
    write:['根据题面写作','Write from the task'], analyze:['梳理论证结构','Map the argument'],
    construct:['撰写学术题面','Compose academic tasks'], revise:['修订题面','Revise the task']
  };
  const taskFields = {
    scene_premise:['开场情境','Opening situation'], dramatic_pressure:['戏剧张力','Dramatic tension'],
    narrative_progression:['情节推进','Narrative progression'], perspective:['叙述视角','Perspective'],
    writing_constraints:['写作要求','Writing constraints'], writing_goal:['写作目标','Writing goal'],
    central_question:['核心问题','Central question'], argumentative_throughline:['论证主线','Line of argument'],
    conceptual_scope:['概念范围','Conceptual scope'], constraints:['写作要求','Constraints']
  };
  const decisions = {accept:['已核对','Checked'],flag:['待复核','Flag for follow-up'],reject:['有疑问','Questionable']};
  function prose(text) { return node('div','reading-text',text); }
  function readingSection(zh,en,body) {
    return node('section','reading-section',node('h3','reading-label',T(zh,en)),body);
  }
  function disclosure(zh,en,...body) {
    return node('details','reader-disclosure',node('summary','',T(zh,en)),...body);
  }
  function taskText(record) {
    const body=node('div','stack');
    for (const [key,labels] of Object.entries(taskFields)) {
      const value=record?.[key];
      if (value===undefined) continue;
      const text=Array.isArray(value)
        ? node(key==='narrative_progression'?'ol':'ul','reading-text',...value.map(s=>node('li','',s)))
        : prose(value);
      body.append(readingSection(...labels,text));
    }
    return body;
  }
  function editText(name,required=true) {
    const control=node('textarea');
    control.name=name; control.rows=3; control.required=required;
    return control;
  }
  function chooseOne(name,options) {
    return select(name,[option('','请选择','Choose'),...options.map(values=>option(...values))]);
  }
  function instruction(stage,wholeUnit) {
    if (stage==='boundary' && wholeUnit) return T(
      '这是一篇作品或一整章。只查首尾有无残损、截断或混入标题和编者说明。承接前文、对话开场和开放结局都可以保留。边界无法确认时请选择「排除」。',
      'Check the beginning and end of this story or chapter for missing text, damage, headings or editorial material. Continuations, opening dialogue and open endings are allowed. Exclude it if the boundaries are uncertain.');
    const hints={
      boundary:['通读篇幅正文，判断从这里开始、到这里结束能否独立读懂。需要时可展开前后文核对。若开头有片外指代，结尾截断句子、引语或必要条件，或边界无法确认，请选「排除」。',
        'Read the full passage and decide whether it stands on its own from beginning to end. Expand the surrounding context if needed. Exclude it if the opening depends on an outside reference, the ending cuts off a sentence, quotation or condition, or the boundary is uncertain.'],
      paragraph:['读完前后文，判断目标段落能否独立表达一段有实质内容的论述或叙述，关键指代和对象是否清楚。',
        'Read the surrounding text. Does the paragraph communicate a substantive point or event with clear referents?'],
      sentence:['结合该自然段，选出具有具体事实、观点、解释或叙事动作的候选句；纯结构提示和断句应排除。',
        'Use the surrounding paragraph to select sentences that convey a fact, idea, explanation or action. Exclude fragments and empty signposting.']
    };
    return hints[stage] ? T(...hints[stage]) : null;
  }
  function corpusReviewGroup(ctx,jobPath,stage,g,i) {
    const title=node('h3','candidate-title',node('span','',T('候选 ','Candidate '),String(i+1),g.chapter_title?' · '+g.chapter_title:''));
    const evidence=node('div','review-evidence'), judgment=node('div','review-judgment stack');
    const sheet=node('section','review-sheet candidate-sheet',title,node('div','candidate-layout',evidence,judgment));
    const reason=editText('reason-'+i);
    const binding={candidate_id:g.candidate_id,input_hash:g.input_hash};
    const locator=(candidate,test)=>sourceLocator(ctx,()=>get(ctx,jobPath+'/source?'+new URLSearchParams({candidate_id:candidate})),test);
    let collect,chosen;
    if (stage==='sentence') {
      const paragraph=node('div','reading-text reader-context');
      const options=node('div','stack review-controls');
      const choices=[];
      const targets=g.segments.filter(segment=>segment.candidate_id);
      for (const [j,s] of g.segments.entries()) {
        paragraph.append(s.candidate_id ? node('mark','reader-mark',s.text) : document.createTextNode(s.text));
        if (!s.candidate_id) continue;
        const box=input('checkbox','sentence-'+i+'-'+j);
        choices.push([s.candidate_id,box]);
        options.append(node('label','check',box,node('span','reading-text',s.text)));
        if(targets.length>1)
          options.append(locator(s.candidate_id,text=>text===s.text));
      }
      const none=input('checkbox','none-'+i);
      none.onchange=()=>{if(none.checked) for(const [,box] of choices) box.checked=false;};
      for(const [,box] of choices) box.onchange=()=>{if(box.checked) none.checked=false;};
      options.append(node('label','check',none,T('本段候选均不合格','None of these candidates qualifies')));
      evidence.append(readingSection('所在自然段','Source paragraph',paragraph));
      if(choices.length===1){
        const [candidate]=targets;
        evidence.append(locator(candidate.candidate_id,text=>text===candidate.text));
      }
      judgment.append(readingSection('可入选的句子','Sentences to keep',options));
      chosen=()=>none.checked||choices.some(([,box])=>box.checked);
      collect=()=>{
        const selected_ids=choices.filter(([,box])=>box.checked).map(([sid])=>sid);
        if (!selected_ids.length && !none.checked) {
          choices[0]?.[1].focus();
          throw Error(language.text('请为本段选择句子，或明确选中「本段候选均不合格」。','Select one or more sentences, or explicitly choose none.'));
        }
        return {...binding,selected_ids,reason:reason.value.trim()};
      };
    } else {
      const border=(zh,en,text,style)=>{
        const section=readingSection(zh,en,prose(text));
        section.classList.add(style);return section;
      };
      if (stage==='boundary') {
        evidence.append(border('篇幅正文','Full passage',g.text,'passage-body'));
        if (g.before||g.after) evidence.append(disclosure('查看前后文','Read surrounding context',
          g.before?border('前文','Preceding context',g.before,'context-excerpt'):null,
          g.after?border('后文','Following context',g.after,'context-excerpt'):null));
      } else {
        if (g.before) evidence.append(border('前文','Preceding context',g.before,'context-excerpt'));
        evidence.append(border('目标段落','Target paragraph',g.text,'target-excerpt'));
        if (g.after) evidence.append(border('后文','Following context',g.after,'context-excerpt'));
      }
      evidence.append(locator(g.candidate_id,text=>text===g.text));
      const decision=chooseOne('decision-'+i,[['keep','保留','Keep'],['drop','排除','Exclude']]);
      judgment.append(field(T('审核判断','Decision'),decision));
      chosen=()=>Boolean(decision.value);
      collect=()=>({...binding,decision:decision.value,reason:reason.value.trim()});
    }
    judgment.append(field(T('判断依据','Reason for this decision'),reason));
    return {sheet,ready:()=>chosen()&&Boolean(reason.value.trim()),collect:()=>{
      if(!reason.value.trim()){
        reason.focus();
        throw Error(language.text('请填写判断依据。','Enter a reason for this decision.'));
      }
      return collect();
    }};
  }
  function fictionReviewGroup(stage,item,i) {
    const sheet=node('section','panel stack review-sheet',node('h3','',T('篇幅 ','Passage '),String(i+1)));
    if (item.source) sheet.append(readingSection('原篇幅','Source passage',prose(item.source)));
    if (item.map) sheet.append(readingSection('叙事线索','Scene map',prose(item.map)));
    if (item.approx_length) sheet.append(node('small','',T('参考长度','Approximate length'),' · ',item.approx_length));
    if (item.previous_task) sheet.append(readingSection('待修改的题面','Previous task',taskText(item.previous_task)));
    if (item.revision_request) sheet.append(readingSection('修订意见','Requested changes',prose(item.revision_request)));
    if (item.task) sheet.append(readingSection('写作题面','Writing task',taskText(item.task)));
    let collect;
    if (stage==='map') {
      const eligible=chooseOne('eligible-'+i,[['yes','适合构题','Eligible'],['no','不适合构题','Ineligible']]);
      const map=editText('map-'+i);
      sheet.append(field(T('这篇原文适合构题吗？','Is this passage suitable for a task?'),eligible),field(T('叙事线索或排除理由','Scene map or reason for exclusion'),map));
      collect=()=>({id:item.id,eligible:eligible.value==='yes',map:map.value.trim()});
    } else if(stage==='task') {
      const entries=Object.keys(taskFields).slice(0,5).map(key=>{
        const edit=editText(key+'-'+i);
        sheet.append(field(T(...taskFields[key]),edit));
        if (key==='narrative_progression') sheet.append(node('small','muted',T('每行一个阶段，共两至三个阶段。','Enter two or three stages, one per line.')));
        return [key,edit];
      });
      collect=()=>{
        const task=Object.fromEntries(entries.map(([k,e])=>[k,e.value.trim()]));
        task.narrative_progression=task.narrative_progression.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
        if (![2,3].includes(task.narrative_progression.length)) throw Error(language.text('情节推进需填写两至三行。','Enter two or three narrative stages.'));
        return {id:item.id,task};
      };
    } else if(stage==='audit') {
      const labels=[['可执行性','Executability'],['场景对应','Scene fidelity'],['创作空间与文本边界','Creative freedom and text boundaries'],['视角与知情边界','Perspective and knowledge boundaries']];
      const scores=labels.map((label,j)=>{
        const score=chooseOne('score-'+i+'-'+j,[1,2,3,4,5].map(n=>[String(n),String(n)]));
        sheet.append(field(T(...label),score));return score;
      });
      const accept=chooseOne('accept-'+i,[['yes','通过','Approve'],['no','退回修订','Request revision']]);
      const reason=editText('reason-'+i);
      sheet.append(field(T('审核判断','Decision'),accept),field(T('依据及修订意见','Reason and requested changes'),reason));
      collect=()=>{
        const values=scores.map(s=>Number(s.value));
        if(accept.value==='yes' && Math.min(...values)<4) throw Error(language.text('四项均达到 4 分才能通过。','Approval requires all four scores to reach 4.'));
        return {id:item.id,scores:values,accept:accept.value==='yes',reason:reason.value.trim()};
      };
    } else {
      const text=editText('draft-'+i);text.rows=12;
      sheet.append(field(T('写作正文','Your draft'),text));
      collect=()=>({id:item.id,text:text.value.trim()});
    }
    return {sheet,collect};
  }
  function automaticTasks(ctx,id,connection,buttons,acquire,release) {
    const start=button(T('连续执行本次构题','Run remaining writing steps'),true);
    const stop=button(T('本环节后暂停','Pause after this step'));
    const message=notice();stop.hidden=true;buttons.push(start);
    let pause=false;
    stop.onclick=()=>{pause=true;stop.disabled=true;};
    activate(ctx,start,message,async()=>{
      if(!acquire())return;
      let completed=0,lastWork=Date.now();
      pause=false;stop.hidden=false;stop.disabled=false;
      try{
        while(current===ctx&&!pause){
          const run=await get(ctx,runPath(id));
          if(run.status==='completed'){navigate(ctx,homeRun(run.config.parent_run_id||id));return;}
          if(run.status==='interrupted'||run.status==='failed'){navigate(ctx,homeRun(id));return;}
          if(run.status==='waiting_review'){
            const jobs=await get(ctx,runPath(id,'/jobs'));
            const job=jobs.items[0];
            if(job){
              const active=await get(ctx,'/model-connection');
              if(!active.configured||active.service!==connection.service||active.model!==connection.model)
                throw Error(language.text('模型连接已更改，请刷新后确认。','The model connection changed. Refresh and confirm the new connection.'));
              if(pause||current!==ctx)break;
              message.replaceChildren(T('正在执行','Running'),' · ',term(job.stage,stageTitles),' · ',active.model);
              await api(runPath(id,'/jobs/'+enc(job.id)+'/execute'),{method:'POST',json:{}});
              completed++;lastWork=Date.now();continue;
            }
          }
          if(Date.now()-lastWork>180000)throw Error(language.text('后台仍在准备材料，可以稍后从处理进度继续。','Preparation is taking longer. You can resume from progress later.'));
          await new Promise(done=>setTimeout(done,850));
        }
        if(current===ctx)navigate(ctx,homeRun(id));
      } finally {
        stop.hidden=true;release();
        if(current===ctx && pause)message.replaceChildren(T('已暂停','Paused'),' · ',String(completed));
      }
    });
    return panel(node('strong','',T('由模型分步构题','Generate with independent model steps')),
      node('p','muted',T('保持此页打开，系统会将各阶段分开发送给','With this page open, each step is sent as a fresh request to'),' ',connection.model,' · ',connection.service,
        T('。修订也会调用模型。','; revisions also use the model.')),actions(start,stop),message);
  }
  async function jobsPage(ctx,id) {
    const [run,jobs,health,conn]=await Promise.all([get(ctx,runPath(id)),get(ctx,runPath(id,'/jobs')),get(ctx,'/health'),get(ctx,'/model-connection')]);
    const projectId=run.config.parent_run_id||id;
    ctx.flowStep=run.config.kind==='tasks'?2:1;
    if (!jobs.items.length) {
      const controls=actions(),feedback=notice();
      if(run.status==='waiting_review'){
        const resume=button(T('检查并继续','Check and continue'),true);
        activate(ctx,resume,feedback,async()=>{
          await api(runPath(id,'/resume'),{method:'POST',json:{}});
          navigate(ctx,homeRun(id));
        });
        controls.append(resume);
      }
      show(ctx,runBack(projectId),heading(T('待处理材料','Pending work')),panel(T('当前没有待处理材料。','There is nothing waiting for review.'),
        controls,feedback));return;
    }
    const selected=jobs.items.find(j=>j.id===ctx.query.get('job')) || jobs.items[0];
    const packet=selected.packet, stage=selected.stage;
    const picker=select('job',jobs.items.map((j,i)=>option(j.id,
      (stageTitles[j.stage]?.[0]||j.stage)+' · '+(i+1),(stageTitles[j.stage]?.[1]||j.stage)+' · '+(i+1))));
    picker.value=selected.id;
    picker.onchange=()=>navigate(ctx,href(['runs',id,'jobs'],{job:picker.value}));
    const jobPath=runPath(id,'/jobs/'+enc(selected.id));
    const academic=run.config.kind==='tasks' && run.config.genre==='academic';
    const corpus=Array.isArray(packet.groups);
    // Only the human reading view needs full passages. Keep the signed model packet intact.
    let materials=packet.groups, passageError;
    if (corpus && stage==='boundary') {
      try {
        const response=await get(ctx,jobPath+'/passages');
        const texts=new Map(response.items.map(item=>[item.candidate_id,item.text]));
        materials=packet.groups.map(g=>{
          const text=texts.get(g.candidate_id);
          if (typeof text!=='string'||!text.trim()||!text.startsWith(g.head)||!text.endsWith(g.tail))
            throw Error(language.text('正文与当前候选不匹配。','The passage text does not match this candidate.'));
          return {...g,text};
        });
      } catch (error) {
        if (ctx.controller.signal.aborted) return;
        materials=[];passageError=error;
      }
    }
    const groups=corpus ? materials.map((g,i)=>corpusReviewGroup(ctx,jobPath,stage,g,i))
      : (packet.items||[]).map((g,i)=>fictionReviewGroup(stage,g,i));
    const feedback=notice(),tools=actions(),buttons=[];
    let busy=false;
    function acquire(){
      if(busy)return false;
      busy=true;buttons.forEach(b=>b.disabled=true);return true;
    }
    function release(){busy=false;buttons.forEach(b=>b.disabled=false);}
    async function send(request) {
      if(!acquire())return;
      try {
        const result=await request();
        drafts.delete(jobPath);
        navigate(ctx,result.status==='waiting_review'?href(['runs',id,'jobs']):homeRun(id));
      } finally {
        release();
      }
    }
    const form=node('form','stack review-batch');
    const progress=node('span','review-progress');
    const gauge=node('progress','review-gauge');
    gauge.max=Math.max(1,groups.length);
    gauge.setAttribute('aria-hidden','true');
    const brief=corpus?node('div','review-brief',
      node('div','review-instructions',node('h2','',T('手动审核','Review by hand')),node('p','',instruction(stage,packet.groups?.[0]?.whole_unit))),
      node('div','review-counter',progress,gauge)):null;
    function updateProgress(){
      if(!corpus)return;
      const ready=groups.filter(g=>g.ready()).length;
      gauge.value=ready;
      progress.replaceChildren(T('本组已填写 ','Decisions filled in: '),String(ready)+' / '+groups.length);
    }
    if(brief)form.append(brief);
    if(groups.length>1) {
      const jump=select('review_item',groups.map((g,index)=>option(String(index),
        '第 '+(index+1)+' 条，共 '+groups.length+' 条','Item '+(index+1)+' of '+groups.length)));
      jump.id='review-item';
      const jumpLabel=node('label','field',T('跳至本组材料','Jump to item'));
      jumpLabel.htmlFor=jump.id;
      const go=button(T('定位','Locate'));
      go.onclick=()=>{
        const sheet=groups[Number(jump.value)].sheet;
        sheet.tabIndex=-1;
        sheet.focus({preventScroll:true});
        sheet.scrollIntoView({block:'start'});
      };
      (brief||form).append(node('div','review-jump',jumpLabel,jump,go));
    }
    form.append(...groups.map(g=>g.sheet));
    const note=node('small','muted',T('本组判断可在提交前修改。提交后继续处理下一组或下一阶段。','You can edit these decisions until you submit. Submission continues to the next group or stage.'));
    const submit=button(T('提交本组判断','Submit this group'),true,'submit');
    const formNotice=notice();
    form.append(node('div','review-submit stack',note,actions(submit),formNotice));buttons.push(submit);
    activate(ctx,submit,formNotice,()=>send(()=>{
      const results=groups.map(g=>g.collect());
      return api(jobPath,{method:'PUT',json:corpus?{results}:{input_hash:packet.input_hash,results}});
    }),form);
    const saved=drafts.get(jobPath)||{};
    function storeDraft() {
      const values={};for(const c of form.elements) if(c.name) values[c.name]=c.type==='checkbox'?c.checked:c.value;
      drafts.set(jobPath,{...drafts.get(jobPath),fields:values});
      updateProgress();
    }
    for(const c of form.elements) if(c.name && saved.fields && Object.hasOwn(saved.fields,c.name)) {
      if(c.type==='checkbox') c.checked=saved.fields[c.name];else c.value=saved.fields[c.name];
    }
    updateProgress();
    form.addEventListener('input',storeDraft);
    form.addEventListener('change',storeDraft);
    const answer=editText('response'),actor=input('text','actor'),model=input('text','model');
    answer.value=saved.answer||'';actor.value=saved.actor||'';model.value=saved.model||'';
    actor.required=model.required=academic;
    const rawNotice=notice(),rawSend=button(T('提交外部答卷','Import response'),true,'submit');buttons.push(rawSend);
    const rawForm=node('form','stack',
      academic?field(T('独立审核者标识','Independent reviewer identity'),actor):null,
      academic?field(T('实际使用的模型','Model used'),model):null,
      field(T('审核响应 JSON','Response JSON'),answer),actions(rawSend),rawNotice);
    rawForm.oninput=()=>drafts.set(jobPath,{...drafts.get(jobPath),answer:answer.value,actor:actor.value,model:model.value});
    activate(ctx,rawSend,rawNotice,()=>send(()=>{
      let response;
      try { response=JSON.parse(answer.value); } catch { throw Error(language.text('答卷格式有误，请检查 JSON。','Enter valid response JSON.')); }
      return api(jobPath,{method:'PUT',json:academic?{actor:actor.value.trim(),model:model.value.trim(),response}:response});
    }),rawForm);
    if(health.model_service) {
      const execute=button(T('用模型执行当前环节','Run this step with the model'),corpus);buttons.push(execute);tools.append(execute);
      activate(ctx,execute,feedback,()=>send(()=>api(jobPath+'/execute',{method:'POST',json:{}})));
    }
    const academicSource=packet.payload?.source_text;
    const modelSettings=connectionPanel(ctx,conn);
    if(!conn.configured){
      modelSettings.open=true;
      modelSettings.querySelector('button[type=submit]')?.classList.add('primary');
    }
    const modelPanel=node('section','stack review-method',node('h2','',T('使用模型','Use model')),
      corpus?node('p','muted',T('模型会收到本组候选及审核要求。执行后，其答卷将作为本组判断提交。','The model receives this group and its criteria. Running the step submits its response as the group decision.')):null,
      modelSettings,!corpus&&conn.configured?automaticTasks(ctx,id,conn,buttons,acquire,release):null,tools,feedback);
    const externalPanel=node('section','stack review-method',node('h2','',T('导入外部答卷','Import an external response')),
      details('查看原始审核材料','Original review packet',packet),rawForm);
    const modes=[];
    if(corpus){
      let manual=form;
      if(passageError){
        const retry=button(T('重新载入正文','Reload passages'),true);
        retry.onclick=()=>navigate(ctx,href(['runs',id,'jobs'],{job:selected.id}));
        manual=panel(node('h2','',T('篇幅正文未能载入','Full passages could not be loaded')),
          node('p','error',passageError.message),actions(retry));
      }
      modes.push(['manual',T('手动审核','Review by hand'),manual]);
    }
    modes.push(['model',T('使用模型','Use model'),modelPanel],['external',T('导入答卷','External response'),externalPanel]);
    if(!corpus&&groups.length)modes.push(['fields',T('填写独立答卷','Record independent response'),form]);
    const switches=node('div','review-modes');
    switches.setAttribute('role','group');
    switches.setAttribute('aria-label',language.text('处理方式','Review method'));
    const choices=modes.map(([key,label,body])=>{
      const control=button(label);
      body.id='review-mode-'+key;
      control.setAttribute('aria-controls',body.id);
      switches.append(control);buttons.push(control);
      control.onclick=()=>{chooseMode(key);drafts.set(jobPath,{...drafts.get(jobPath),mode:key});};
      return {key,control,body};
    });
    function chooseMode(key){
      for(const choice of choices){
        choice.body.hidden=choice.key!==key;
        choice.control.setAttribute('aria-pressed',String(choice.key===key));
      }
    }
    chooseMode(choices.find(choice=>choice.key===saved.mode)?.key||choices[0].key);
    show(ctx,runBack(projectId),heading(term(stage,stageTitles)),node('div','review-workspace stack',
      jobs.items.length>1?field(T('选择本次审核材料','Choose a review batch'),picker):null,
      !corpus?node('p','muted',T('各环节由独立审核者处理。','Use a separate reviewer for each stage.')):null,
      switches,
      academicSource||packet.payload?.task?disclosure('查看本环节参考材料','View this step’s source material',
        academicSource?readingSection('原篇幅','Source passage',prose(academicSource)):null,
        packet.payload?.task?readingSection('写作题面','Writing task',taskText(packet.payload.task)):null):null,
      !corpus?disclosure('查看完整构题流程','View the writing workflow',methodGuide(run.config.genre,run.config.write)):null,
      disclosure('查看本环节完整要求','Read the full instructions',prose(packet.prompt)),
      ...modes.map(([, ,body])=>body)));
  }

  function highlightSpans(text,spans) {
    const chars=typeof text==='string'?Array.from(text):text, out=node('div','reading-text reader-context');
    let pos=0;
    for (const [start,end] of spans) {
      out.append(chars.slice(pos,start).join(''),node('mark','reader-mark',chars.slice(start,end).join('')));
      pos=end;
    }
    out.append(chars.slice(pos).join(''));
    return out;
  }
  // Context text is formed by concatenating half-open Unicode code-point ranges of the chapter.
  function contextView(record,automaticParagraph) {
    const text=record.paragraph||record.context;
    if(!text) return null;
    const ranges=record.paragraph_source_spans||record.context_source_spans||[];
    const highlights=[];
    let offset=0;
    for(const [a,b] of ranges) {
      for(const [c,d] of record.source_spans||[]) {
        const start=Math.max(a,c),end=Math.min(b,d);
        if(start<end) highlights.push([offset+start-a,offset+end-a]);
      }
      offset+=b-a;
    }
    if(automaticParagraph) {
      const count=record.context_token_count?' · '+record.context_token_count+' tokens':'';
      return readingSection('段落上下文'+count,'Paragraph context'+count,highlightSpans(text,highlights));
    }
    return readingSection(record.paragraph?'所在自然段':'所在篇幅',record.paragraph?'Source paragraph':'Parent passage',highlightSpans(text,highlights));
  }
  // The chapter uses Python Unicode code-point offsets. Locate only the bound
  // ranges, even when identical text occurs elsewhere in the chapter.
  function sourceLocator(ctx,load,matchTarget) {
    const body=node('div','source-body');
    const view=disclosure('在全章中定位','Locate in full chapter',body);
    view.classList.add('source-locator');
    const summary=view.querySelector('summary');
    let loading=false,loaded=false;
    view.ontoggle=async () => {
      if (!view.open || loaded || loading) return;
      loading=true;
      body.replaceChildren(T('正在读取原章…','Loading the chapter…'));
      try {
        const chapter=await load();
        if(ctx!==current)return;
        const chars=Array.from(chapter.text),spans=chapter.source_spans;
        if(!Array.isArray(spans)||!spans.length||!spans.every((s,i)=>Array.isArray(s)&&s.length===2
          &&Number.isSafeInteger(s[0])&&Number.isSafeInteger(s[1])&&s[0]>=0&&s[0]<s[1]
          &&s[1]<=chars.length&&(i===0||s[0]>=spans[i-1][1]))
          ||!matchTarget(spans.map(([a,b])=>chars.slice(a,b).join('')).join('')))
          throw Error(language.text('来源坐标与本条文字不一致。可继续查看当前材料。','The source offsets do not match this item. The review material is still available.'));
        const extract=highlightSpans(chars,spans);
        extract.classList.add('chapter-scroll');
        extract.setAttribute('role','region');
        extract.setAttribute('aria-label',chapter.unit_title);
        extract.tabIndex=0;
        const back=button(T('返回本条','Back to this item'));
        back.onclick=()=>{view.open=false;summary.focus();};
        body.replaceChildren(node('div','chapter-toolbar',node('strong','',chapter.unit_title),back),extract);
        loaded=true;
        // Scroll within the chapter only, leaving the form, draft and page in place.
        const locate=()=>{
          if(!view.open||!view.isConnected)return;
          const target=extract.querySelector('mark');
          extract.scrollTop+=target.getBoundingClientRect().top-extract.getBoundingClientRect().top-extract.clientHeight*.25;
        };
        requestAnimationFrame(locate);
        view.ontoggle=()=>{if(view.open)requestAnimationFrame(locate);};
      } catch(error) { if(!ctx.controller.signal.aborted) report(body,error); }
      finally { loading=false; }
    };
    return view;
  }
  function chapterView(ctx,dataset,record) {
    if(!dataset||!record.unit_id||!record.source_spans?.length)return null;
    return sourceLocator(ctx,async()=>{
      const chapter=await get(ctx,'/datasets/'+enc(dataset)+'/units/'+enc(record.unit_id));
      return {...chapter,source_spans:record.source_spans};
    },text=>text===record.text);
  }
  function annotate(ctx,id,kind,item,annotation,onSaved) {
    const labels=actions();labels.classList.add('review-choices');
    const path=runPath(id,'/annotations/'+enc(kind)+'/'+enc(item.id));
    const note=editText('note',false);note.rows=2;note.maxLength=12000;
    note.value=noteDrafts.get(path)??annotation?.note??'';
    const save=button(T('保存备注','Save note'));
    const feedback=notice(), currentDecision=node('small','reading-count'), draftStatus=node('small','muted');
    const controls=new Map();
    let decision=annotation?.decision, busy=false;
    function update() {
      for(const [key,b] of controls) {
        b.setAttribute('aria-pressed',String(key===decision));
        b.disabled=busy;
      }
      note.disabled=busy;
      const dirty=note.value!==(annotation?.note||'');
      save.disabled=busy||!decision||!dirty;
      draftStatus.hidden=!dirty;
      if(dirty)draftStatus.replaceChildren(decision?T('备注尚未保存。切换条目后仍可在本标签页找回。','Unsaved note. You can return to it in this tab.'):
        T('点选一个阅读标记，即可同时保存备注。','Choose a reading mark to save it together with the note.'));
      currentDecision.replaceChildren(decision?T(...decisions[decision]):T('尚未标记','Unmarked'));
    }
    async function persist(key) {
      if(busy||!key) return;
      busy=true;update();
      try {
        annotation=await api(path,{method:'PUT',json:{decision:key,note:note.value}});
        if(noteDrafts.get(path)===annotation.note)noteDrafts.delete(path);
        decision=annotation.decision;
        onSaved(annotation);
        feedback.replaceChildren(node('span','ok',T('已保存','Saved')));
      } catch(error){report(feedback,error);} finally {busy=false;update();}
    }
    for(const [key,label] of Object.entries(decisions)) {
      const b=button(T(...label));b.onclick=()=>persist(key);
      controls.set(key,b);labels.append(b);
    }
    save.onclick=()=>persist(decision);
    note.oninput=()=>{
      if(note.value===(annotation?.note||''))noteDrafts.delete(path);
      else noteDrafts.set(path,note.value);
      feedback.replaceChildren();update();
    };
    update();
    return node('section','review-sheet stack',node('div','row-end',node('h3','reading-label',T('我的阅读标记','My reading marks')),currentDecision),
      labels,field(T('阅读备注（可选）','Reading note (optional)'),note),draftStatus,actions(save,feedback));
  }
  function renderItem(ctx,id,kind,item,annotation,dataset,onSaved) {
    const record=item.record;
    const title=record.chapter_title||record.unit_title;
    const labels={passages:['篇幅正文','Passage'],paragraphs:['目标段落','Target paragraph'],sentences:['目标句子','Target sentence'],drafts:['写作正文','Draft']};
    const automaticParagraph=kind==='paragraphs' && record.complete_natural_paragraph && record.semantic_review==='unreviewed';
    if(automaticParagraph) {
      labels.paragraphs=['完整自然段 · 自动抽取，未经语义审核','Complete paragraph · Automatically sampled without semantic review'];
    }
    const body=kind==='tasks'?taskText(record):readingSection(...labels[kind],prose(record.text));
    const titleNode=title || (kind==='tasks'?T('写作题面','Writing task'):term(kind));
    const origin=item.source?.source||item.source?.source_text;
    const copy=origin?node('div','task-comparison',body,readingSection('对应原篇幅','Original passage',prose(origin))):body;
    return node('article','panel stack reader-card',
      node('div','reader-item-heading',node('h2','',titleNode),
        record.token_count?node('small','reading-count',String(record.token_count),' tokens'):null),
      copy,contextView(record,automaticParagraph),
      chapterView(ctx,dataset,record),annotate(ctx,id,kind,item,annotation,onSaved),
      disclosure('技术信息与来源坐标','Technical details and source offsets',
        node('pre','copybox',JSON.stringify({id:item.id,record,...(item.binding?{binding:item.binding}:{})},null,2))));
  }
  async function resultsPage(ctx,id) {
    const run=await get(ctx,runPath(id));
    if(run.status!=='completed') {
      show(ctx,runBack(id),heading(T('审阅成果','Review results')),panel(T('生成完成后，材料将显示在这里。','Your materials will appear here when generation finishes.')));return;
    }
    const cfg=run.config,projectId=cfg.parent_run_id||id;
    const delivery=await get(ctx,runPath(projectId,'/delivery')).catch(()=>null);
    const kinds=cfg.kind==='tasks'?(cfg.write?['tasks','drafts']:['tasks']):['passages','paragraphs','sentences'];
    const kind=kinds.includes(ctx.query.get('kind'))?ctx.query.get('kind'):kinds[0];
    const q=ctx.query.get('q')||'', rawOffset=Number(ctx.query.get('offset')||0);
    const filter=ctx.query.get('decision')||'';
    const decision=['unmarked',...Object.keys(decisions)].includes(filter)?filter:'';
    const offset=Number.isSafeInteger(rawOffset)&&rawOffset>=0&&rawOffset<=2147483647?rawOffset:0;
    const size=12, base=Math.floor(offset/size)*size;
    const query=new URLSearchParams({offset:String(base),limit:String(size),q});
    if(decision)query.set('decision',decision);
    const [page,notes]=await Promise.all([get(ctx,runPath(id,'/results/'+enc(kind)+'?'+query)),get(ctx,runPath(id,'/annotations'))]);
    const dest=(target,needle,start,state=decision)=>href(['runs',id,'results'],{kind:target,q:needle,offset:String(start),...(state?{decision:state}:{})});
    if(offset>0&&offset>=page.total){navigate(ctx,dest(kind,q,Math.max(0,page.total-1)));return;}
    const tabs=node('nav','reader-tabs');tabs.setAttribute('aria-label',language.text('材料类型','Material type'));
    const destinations=new Map(['passages','paragraphs','sentences'].map(k=>[k,projectId]));
    if(cfg.kind==='tasks')kinds.forEach(k=>destinations.set(k,id));
    else if(delivery?.task_status==='completed')destinations.set('tasks',delivery.task_run_id);
    for(const [k,owner] of destinations){
      const tab=link(term(k),href(['runs',owner,'results'],{kind:k}),'button');
      if(k===kind) tab.setAttribute('aria-current','page');
      tabs.append(tab);
    }
    const search=input('search','q');search.value=q;
    const selector=select('decision',[option('','全部标记','All marks'),option('unmarked','未标记','Unmarked'),
      ...Object.entries(decisions).map(([key,labels])=>option(key,...labels))]);
    selector.required=false;selector.value=decision;
    const form=node('form','index-tools',field(T('检索条目','Find items'),search),field(T('阅读标记','Reading mark'),selector),button(T('筛选','Filter'),false,'submit'));
    form.setAttribute('role','search');
    const apply=()=>navigate(ctx,dest(kind,search.value.trim(),0,selector.value));
    form.onsubmit=e=>{e.preventDefault();apply();};selector.onchange=apply;
    if(q||decision)form.append(link(T('重置筛选','Reset filters'),dest(kind,'',0,'')));
    const item=page.items[offset-base];
    const byId=new Map(notes.items.filter(n=>n.kind===kind).map(n=>[n.item_id,n]));
    const annotation=item&&byId.get(item.id);
    const notesSpot=new Map(),rows=node('div','item-index');
    function stamp(el,n){
      el.replaceChildren(n?T(...decisions[n.decision]):T('未标记','Unmarked'));
      el.dataset.decision=n?.decision||'unmarked';
    }
    page.items.forEach((entry,i)=>{
      const rec=entry.record, index=base+i, spot=node('small','decision-stamp');
      stamp(spot,byId.get(entry.id));notesSpot.set(entry.id,spot);
      const excerpt=String(rec.text||rec.writing_goal||rec.scene_premise||entry.id).replace(/\s+/g,' ').trim();
      const title=rec.chapter_title||rec.unit_title||language.text(...kindNames[kind]);
      const row=link(node('div','',node('div','index-meta',node('strong','',String(index+1)+'. '+title),spot),
        node('p','index-excerpt',excerpt.slice(0,120))),dest(kind,q,index),'index-item');
      if(index===offset)row.setAttribute('aria-current','true');
      rows.append(row);
    });
    const pager=actions(base?link(T('上一页','Previous page'),dest(kind,q,base-size),'button'):null,
      base+size<page.total?link(T('下一页','Next page'),dest(kind,q,base+size),'button'):null);
    const prev=button(T('上一条','Previous item')),next=button(T('下一条','Next item'));
    prev.disabled=!offset||!page.total;next.disabled=offset+1>=page.total;
    prev.onclick=()=>navigate(ctx,dest(kind,q,offset-1));next.onclick=()=>navigate(ctx,dest(kind,q,offset+1));
    const jump=integerInput('item',item?offset+1:1);jump.max=String(page.total||1);
    const jumpForm=node('form','reader-jump',field(T('跳至','Go to'),jump),button(T('前往','Go'),false,'submit'));
    jumpForm.onsubmit=e=>{e.preventDefault();navigate(ctx,dest(kind,q,jump.valueAsNumber-1));};
    const nav=node('div','reader-pager',prev,node('span','reading-count',(item?offset+1:0)+' / '+page.total),next,page.total>size?jumpForm:null);
    const empty=q||decision?T('筛选条件下没有条目。','No items match these filters.'):T('此类型暂无材料。','No items of this type.');
    const saved=n=>{
      if(notesSpot.has(n.item_id))stamp(notesSpot.get(n.item_id),n);
      if(decision && n.decision!==decision && current===ctx)route();
    };
    const index=node('details','desk-index fold-index',node('summary','pane-heading',T('材料目录','Item list'),node('span','count-label',String(page.total))),form,rows,pager);
    index.open=window.matchMedia('(min-width: 800px)').matches;
    const article=item?renderItem(ctx,id,kind,item,annotation,cfg.dataset_id,saved):panel(empty);
    const inspector=node('section','desk-reader',nav,article);
    const jumpReview=button(T('标记本条','Mark this item'));
    jumpReview.onclick=()=>article.querySelector('.review-choices button')?.focus();
    if(item)nav.append(jumpReview);
    show(ctx,runBack(projectId),heading(cfg.mode==='pools'?T('浏览候选','Browse candidates'):T('浏览项目材料','Browse project materials')),node('p','muted',
      cfg.mode==='pools'?T('可用阅读标记和备注比较候选。在项目总览中可以用同一份原文创建正式审核项目。','Use reading marks and notes to compare candidates. Start a reviewed project with this source from the project overview.'):
        T('阅读标记和备注仅供个人复核，不影响成果包内容。','Personal reading marks and notes do not affect the contents of the project ZIP.')),
      tabs,node('div','desk-layout',index,inspector));
  }

  async function route() {
    if (current) {
      current.controller.abort();
      clearTimeout(current.timer);
    }
    const raw = (location.hash || '#/home').slice(1);
    const split = raw.indexOf('?');
    const path = split < 0 ? raw : raw.slice(0,split);
    const ctx = {controller:new AbortController(),focus:Boolean(current)&&current.route!==raw,route:raw,
      query:new URLSearchParams(split < 0 ? '' : raw.slice(split+1))};
    current = ctx;
    workspace.replaceChildren(node('p','muted',T('正在加载…','Loading…')));
    try {
      const parts = path.replace(/^\//,'').split('/').map(decodeURIComponent);
      const [name,id,view] = parts;
      const section = name==='library'?'library':['datasets','new'].includes(name)?'datasets':name==='guide'?'guide':'projects';
      const mode = view==='results'?'reader':name==='library'&&id?'chapter':section;
      workspace.dataset.view=mode;
      workspace.dataset.page=view||name;
      if(ctx.focus)window.scrollTo(0,0);
      ctx.flowStep=name==='datasets'||name==='new'?0:null;
      document.querySelectorAll('[data-section]').forEach(link => {
        if (link.dataset.section === section) link.setAttribute('aria-current','page');
        else link.removeAttribute('aria-current');
      });
      if (['','home','projects','runs'].includes(name) && parts.length===1) await projectsPage(ctx);
      else if(name==='projects'&&parts.length===2)await projectPage(ctx,id);
      else if(name==='guide'&&parts.length===1)guidePage(ctx);
      else if (name === 'library' && parts.length <= 2) await libraryPage(ctx,id);
      else if (name === 'datasets' && parts.length === 1) await datasetsPage(ctx);
      else if (name === 'new' && parts.length === 1) await createCorpusPage(ctx);
      else if (name === 'runs' && id && parts.length === 2) await projectPage(ctx,id);
      else if (name === 'runs' && id && parts.length === 3 && view === 'jobs') await jobsPage(ctx,id);
      else if (name === 'runs' && id && parts.length === 3 && view === 'results') await resultsPage(ctx,id);
      else if (name === 'runs' && id && parts.length === 3 && view === 'tasks') await projectPage(ctx,id);
      else throw Error(language.text('未知页面。','Unknown page.'));
    } catch (error) {
      if (ctx !== current) return;
      const retry = button(T('重试','Try again'));
      retry.onclick = route;
      show(ctx,heading(T('无法打开页面','Could not open page')),panel(node('p','error',error.message),
        actions(retry,link(T('回到工作台','Back to workspace'),href(['home'])))));
    }
  }
  document.querySelector('.skip').onclick = e => { e.preventDefault(); workspace.focus(); };
  window.addEventListener('hashchange',route);
  refreshLanguage();
  route();
})();
