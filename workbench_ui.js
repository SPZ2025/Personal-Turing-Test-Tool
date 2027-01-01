/* The local HTTP workbench. All source material and server messages are plain text. */
'use strict';
(() => {
  const workspace = document.getElementById('workspace');
  const language = makeLanguageControl(refreshLanguage);
  const enc = encodeURIComponent;
  const drafts = new Map();
  const noteDrafts = new Map();
  const hasEdits = draft => Boolean(draft?.fieldsChanged || draft?.answer || draft?.actor || draft?.model);
  function warnBeforeLeaving(event) {
    event.preventDefault();
    event.returnValue=true;
  }
  function protectEdits() {
    if(noteDrafts.size || [...drafts.values()].some(hasEdits))window.addEventListener('beforeunload',warnBeforeLeaving);
    else window.removeEventListener('beforeunload',warnBeforeLeaving);
  }
  function markSubmitted(jobPath) {
    drafts.delete(jobPath);
    protectEdits();
    document.querySelector('.submit-receipt')?.remove();
    const receipt=notice();
    receipt.classList.add('submit-receipt');
    document.body.append(receipt);
    receipt.append(T('本组已提交。','Group submitted.'));
    setTimeout(()=>receipt.remove(),6000);
  }
  function focusAt(element) {
    if(!element.matches('button,input,textarea,select,a'))element.tabIndex=-1;
    element.focus({preventScroll:true});
    element.scrollIntoView({block:'start'});
  }
  // Only the display preference is kept in the browser. Text and answers stay in the workspace.
  const typePreference='ptt-large-prose';
  try { workspace.classList.toggle('large-prose',localStorage.getItem(typePreference)==='yes'); } catch {}
  let current;

  function localizedAttr(element, attr, zh, en) {
    element.translations ??= {};
    element.translations[attr] = {zh,en};
    element.setAttribute('data-localized','');
    element.setAttribute(attr,language.text(zh,en));
    return element;
  }
  function refreshLanguage() {
    document.querySelectorAll('input[data-model-endpoint]').forEach(el=>el.dispatchEvent(new Event('languagechange')));
    document.querySelectorAll('[data-localized]').forEach(n=>{
      for (const [attr, labels] of Object.entries(n.translations)) n.setAttribute(attr,labels[language.code]);
    });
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
  function localizedError(zh,en) {
    return Object.assign(Error(language.text(zh,en)),{labels:[zh,en]});
  }
  const errorText = error => error.labels ? T(...error.labels) : error.message;
  function report(target, error) {
    target.replaceChildren(node('p', 'error', T('操作失败。', 'Operation failed. '), errorText(error)));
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
        model_connection_changed:['接收方配置有变。本次未发送，请先核对新连接。','Connection settings changed. Nothing was sent. Check the new connection.'],
        model_job_failed:['模型未能完成本次处理，请核对连接和返回格式后重试。','The model could not finish this step. Check the connection and response format, then retry.'],
        questions_unavailable:['此项目没有独立题面文件。请返回项目核对文体和版本。','No separate prompt file is available. Check the project genre and version.'],
        body_too_large:['文件超过大小限制。请将作品分为较小的文件后导入。','This file is too large. Split it into smaller files and import again.'],
        not_pending:['该项已经处理，请刷新查看最新进度。','This item has been handled. Refresh to see the latest progress.']};
      const code=data.error?.code;
      const error=Object.hasOwn(known,code)?localizedError(...known[code]):
        typeof detail==='string'?Error(detail):localizedError('请稍后重试。','Please try again.');
      throw Object.assign(error,{code});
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
  function authorNames(value) {
    if(value==='author_demo')return ['示例作者','Example author'];
    const number=/^scholar[_-](\d+)$/i.exec(value)?.[1];
    return number?['作者 '+number,'Author '+number]:[value,value];
  }
  function sourceName(ds) {
    return ds?.name?.replace(/\.(?:jsonl|ndjson|md|txt)$/i,'')||language.text('未命名作品','Untitled work');
  }
  async function openExample(ctx,datasets) {
    const chinese=language.code==='zh', file=chinese?'studio_sample.zh.jsonl':'studio_sample.en.jsonl';
    const res=await fetch('/examples/'+file,{signal:ctx.controller.signal});
    if(!res.ok)throw localizedError('示例暂时无法读取，请重试。','The sample could not be loaded. Please try again.');
    const bytes=await res.arrayBuffer(), hash=await crypto.subtle.digest('SHA-256',bytes);
    const key=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
    let ds=datasets.find(d=>d.sha256===key);
    if(!ds)ds=await api('/datasets?'+new URLSearchParams({name:chinese?'图书馆观察手记（示例）':'The reading room (sample)'}),
      {method:'POST',headers:{'Content-Type':'application/x-ndjson'},body:bytes});
    navigate(ctx,href(['new'],{dataset:ds.id,mode:'pools'}));
  }
  const readerSteps=[
    ['导入原文','Import text'],['审核语料','Review materials'],['篇幅构题','Create tasks'],['下载成果包','Download ZIP']
  ];
  const stepArt=['import','inspect','pencil','parcel'];
  function processMap(desk) {
    const hints=[
      ['上传章节文件，或粘贴单章正文。','Upload chapters or paste a single text.'],
      ['核对入选材料。小说段落免审。','Review selections. Fiction paragraphs are automatic.'],
      ['为入选篇幅拟题，保留通过审核的题面。','Draft writing tasks and keep the approved prompts.'],
      ['完整 ZIP 包含原文和参考答案。','The full ZIP includes source texts and answers.']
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
      node('div','process-heading',node('h2','',T('正式项目的四步','Reviewed projects in four steps')),
        link(node('span','',T('使用指南','Read the guide'),pixel('arrow')),href(['guide']))),steps);
  }
  function workflowStrip(active) {
    const list=node('ol','workflow-strip');
    localizedAttr(list,'aria-label','操作流程','Workflow');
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
      ['为全部入选篇幅构题','Create tasks for the selected passages','从总览开始构题。可连接模型，或点「复制本次要求与材料」，请独立审核者返回 JSON。发给模型前，先核对执行键旁的接收方。通过审核的题面会保留与原篇幅的对应关系。','Start from the project overview. Connect a model or copy the packet for an independent reviewer to return JSON. Check the recipient before running a model. Approved tasks are indexed to their passages.'],
      ['核对并下载一个 ZIP','Check the contents and download one ZIP','在总览核对四类成果和训练留用章数，再下载成果包。完整 ZIP 含原文和答案。要请人补写小说段落，点「只看题面」再点「复制题面」，只把带 [MASK] 的正文交给写作者。','Check the four result counts and training reserve before downloading. The ZIP includes the sources and answers. For a blind paragraph test, choose Prompt only, then Copy prompt. Share just the text with [MASK].']
    ];
    const marker=i=>node('div','guide-marker',pixel(stepArt[i]),node('span','guide-number','0'+(i+1)));
    const content=stages.map(([a,b,c,d],i)=>node('article','guide-row',marker(i+1),
      node('div','',node('h2','',T(a,b)),node('p','',T(c,d)))));
    show(ctx,heading(T('使用指南','Getting started'),link(T('选择文件上传','Choose files to upload'),href(['datasets'],{method:'files'}),'button primary')),
      node('div','guide-list',node('article','guide-row',marker(0),stack(node('h2','',T('要上传什么文件？','What should I upload?')),
        node('p','',T('先试试效果，可以直接用示例做「候选预览」。想审核、构题并下载成果包，在设置页选「正式项目」。',
          'Try Candidate preview with the sample first. Choose Reviewed project in setup when you want to review, create tasks and download a ZIP.')),fileInstructions())),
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
  function authorLines(ds) {
    const names=Object.keys(ds.authors).map(authorNames);
    return [0,1].map(i=>names.map(row=>row[i]).join(' / '));
  }
  async function sourceLibrary(ctx) {
    const [datasets,runs]=await Promise.all([get(ctx,'/datasets'),get(ctx,'/runs')]);
    const works=datasets.items, query=ctx.query.get('q')||'';
    const lower=query.trim().toLocaleLowerCase();
    const matches=works.filter(w=>[sourceName(w),...authorLines(w)].join(' ').toLocaleLowerCase().includes(lower));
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
      const row=link(node('div','collection-cells',bookSpine(),node('div','row-copy',node('strong','',sourceName(w)),node('small','',T(...authorLines(w)))),
        node('span','count-cell',String(datasetCounts(w).chapters))),dest(query,w.id),'collection-item');
      if(w.id===selected?.id)row.setAttribute('aria-current','true');
      list.append(row);
    }
    if(!matches.length)list.append(node('p','empty-index',T('没有找到匹配的作品。','No matching works.')));
    if(selected){
      const counts=datasetCounts(selected);
      const projects=runs.items.filter(r=>r.config.kind==='corpus'&&r.config.dataset_id===selected.id);
      const cover=node('div','library-cover',node('h2','cover-label',sourceName(selected)),node('p','cover-author',T(...authorLines(selected))));
      details.append(cover,node('div','library-summary',String(counts.chapters),' ',T('章','chapters'),' · ',String(counts.paragraphs),' ',T('个自然段','paragraphs')),
        actions(link(T('用这份原文创建项目','Create project from this source'),href(['new'],{dataset:selected.id}),'button primary'),
          link(T('浏览章节','Read chapters'),href(['library',selected.id]),'button')));
      if(projects.length){
        details.append(node('h3','section-title',T('使用这份原文的项目','Projects using this source')));
        for(const r of projects){
          details.append(link(node('div','related-row',node('strong','',T(...authorNames(r.config.author))),node('small','',date(r.created_at)),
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
    return localizedError(zh,en);
  }
  function importProblem(error, chapters) {
    const msg = error.message;
    const n = Number(/Line (\d+)/i.exec(msg)?.[1] || 0);
    const chapter = chapters.find(row=>row.importLine===n) || chapters[n-1];
    const label = chapter?.unit_title || (n ? '第 '+n+' 行' : '');
    const englishLabel = chapter?.unit_title || (n ? 'Line '+n : '');
    if (msg.includes('no body text')) return formFailure(label+'：章内只有标题，请添加正文。',englishLabel+': The chapter has headings but no body. Add some text.');
    if (msg.includes('Duplicate unit_id')) return formFailure(label+'：章节编号重复，请检查章节文件。',englishLabel+': Two chapters have the same identifier. Check the file.');
    if (msg.includes('Inconsistent document metadata')) return formFailure(label+'：同一作品编号的作者或书名不一致。',englishLabel+': Chapters from the same work must use the same author and title.');
    if (msg.includes('HTTP 413')) return formFailure('文件超出大小限制，请分成较小的作品后再导入。','The upload is too large. Split it into smaller works and try again.');
    if (/HTTP 422|Expected a named|Invalid dataset name/.test(msg)) return formFailure(
      (label ? label+'：' : '')+'请检查原文和章节信息。使用章节数据文件时，每行都要包含完整的章节记录。',
      (label ? englishLabel+': ' : '')+'Check the chapter text and metadata. Each line of a chapter data file needs a complete record.');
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
        preview.replaceChildren(node('p','error',errorText(error)));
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

  function studioDrawing() {
    const art=node('img','studio-art');
    art.src='/pixel-studio.png';art.alt='';art.width=1536;art.height=1024;
    const drawing=node('div','drafting-board',node('i','crosshair'),node('i','crosshair'),
      node('i','crosshair'),node('i','crosshair'),node('i','dimension'),node('i','dimension vertical'),
      node('i','spark'),node('i','spark small-spark'),art);
    drawing.setAttribute('aria-hidden','true');
    return node('div','project-folio',drawing);
  }
  function sourceFolio(ctx,project) {
    const figure=node('div','project-excerpt');
    const cfg=project.config;
    // The excerpt is optional. Keep the dashboard usable while it loads.
    const query=new URLSearchParams({author:cfg.author});
    get(ctx,'/datasets/'+enc(cfg.dataset_id)+'/excerpt?'+query).then(excerpt=>{
      if(ctx!==current || !excerpt.excerpt || excerpt.scholar_id!==cfg.author)return;
      const citation=[excerpt.document_title,excerpt.unit_title].filter(Boolean).join(' · ');
      const source=node('div','folio-citation',citation);
      source.title=citation;
      const sheet=node('div','folio-sheet',node('blockquote','folio-quote',excerpt.excerpt),source);
      if(Number.isInteger(excerpt.unit_offset)&&excerpt.unit_offset>=0){
        const read=link(T('阅读此章','Read chapter'),href(['library',cfg.dataset_id],{offset:excerpt.unit_offset,project:project.id}),'folio-read');
        sheet.append(read);
      }
      figure.append(disclosure('查看原章摘录','Show excerpt',sheet));
    }).catch(()=>{/* The library link is still available. */});
    return figure;
  }

  function stagePriority(project,delivery) {
    const active=delivery?.stage==='tasks'?delivery.task_status:project.status;
    if(active==='waiting_review'||delivery?.stage==='tasks_needed')return 0;
    if(['failed','interrupted'].includes(active)||delivery?.stage==='unavailable')return 1;
    if(['running','queued'].includes(active))return 2;
    return project.config.mode==='pools'?4:3;
  }

  function projectMode(config) {
    const preview=config.mode==='pools';
    return node('span',preview?'project-mode preview':'project-mode',
      preview?T('候选预览','Candidate preview'):T('正式项目','Reviewed project'));
  }
  function projectBanner(run,name,action,next,overview) {
    const cfg=run.config;
    const heading=projectTitle(name,overview?'h1':'h2');
    const meta=node('div','project-meta',heading,projectMode(cfg),
      node('span','hero-meta',T(...authorNames(cfg.author)),' · ',term(cfg.genre)));
    const info=node('div','project-hero-copy',meta,
      node(overview?'h2':'p','hero-state',pixel(action.icon),action.title),
      overview?node('div','hero-description',action.copy):null);
    const banner=node('section','project-hero project-banner',info,
      node('div','project-controls',next,action.feedback));
    if(['running','queued'].includes(action.active.status))banner.classList.add('processing');
    return banner;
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
      const how=hasText?T('从文库里选一份原文，先看候选，或创建正式项目。','Pick a work from your library to preview candidates or start a reviewed project.'):
        T('从学术著作或小说中提取篇幅、段落和句子。\n先用示例看看候选。正式项目还可以构题和打包。','Extract passages, paragraphs and sentences from academic works or fiction. Preview a sample or start a reviewed project to create tasks and download the ZIP.');
      const intro=node('div','project-hero-copy',node('p','hero-label',T('语料工作台','Corpus studio')),
        projectTitle(hasText?T('从已有原文开始','Start with your library'):T('把原文变成实验语料','Build a corpus from your text'),'h1'),
        node('p','hero-description',how),actions(hasText?fromLibrary:importAction,hasText?importAction:null,sample),
        !hasText?node('p','file-hint',T('每章一个 TXT 或 Markdown 文件，也可导入章节 JSONL。','One TXT or Markdown file per chapter, or one chapter-based JSONL file.')):null,feedback);
      const desk=studioDrawing();
      show(ctx,node('section','project-hero welcome-hero',intro,desk),processMap(desk));
      return;
    }
    const filter=ctx.query.get('q')||'';
    const search=input('search','q');search.value=filter;
    const form=node('form','collection-search',field(T('检索作品或作者','Find a work or author'),search),button(T('查找','Find'),false,'submit'));
    form.onsubmit=e=>{e.preventDefault();navigate(ctx,href(['projects'],search.value.trim()?{q:search.value.trim()}:{}));};
    if(filter)form.append(link(T('清除筛选','Clear filter'),href(['projects'])));
    const sources=new Map(datasets.items.map(d=>[d.id,d]));
    const matches=projects.filter(r=>[sourceName(sources.get(r.config.dataset_id)),r.config.author,...authorNames(r.config.author)]
      .join(' ').toLocaleLowerCase().includes(filter.toLocaleLowerCase()));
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
      const phase=delivery?.stage;
      if(phase==='tasks'&&delivery.task_status!=='completed'){
        state=status(delivery.task_status);
        if(delivery.task_status==='waiting_review')state.replaceChildren(T('等待构题答卷','Awaiting task response'));
      }else if(delivery){
        state=status(phase==='ready'?'completed':phase==='tasks_needed'?'waiting_review':'interrupted');
        state.replaceChildren(deliveryLabel(phase));
      }
      const art=phase==='ready'?'parcel':phase==='tasks'||phase==='tasks_needed'?'pencil':
        cfg.mode==='pools'||run.status==='waiting_review'?'inspect':'import';
      list.append(link(node('article','project-entry',node('div','project-identity',pixel(art),
        node('div','',node('div','project-item-title',node('strong','',title),projectMode(cfg)),
          node('small','',T(...authorNames(cfg.author)),' · ',term(cfg.genre),' · ',date(run.created_at)))),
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
    show(ctx,pageHeading,projectBanner(run,sourceName(sources.get(cfg.dataset_id)),action,next,false),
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
    const genre = select('genre',[option('academic','学术与论述','Academic and argumentative'),option('fiction','小说与叙事','Fiction and narrative')]);
    if (ctx.query.get('genre')==='fiction') genre.value='fiction';
    const requestedLanguage=ctx.query.get('prompt_language');
    const prompt = promptSelect(['en','zh'].includes(requestedLanguage)?requestedLanguage:language.code);
    const reviewLanguage=field(T('审核语言','Review language'),prompt);
    const preview=choiceCard('mode','pools',T('候选预览','Candidate preview'),
      T('直接看篇幅、段落和句子，三类可取自同一章。无需审核，不生成成果包。',
        'Browse passages, paragraphs and sentences, even from the same chapter. No reviews or project ZIP.'));
    const reviewed=choiceCard('mode','reviewed',T('正式项目','Reviewed project'),
      T('依次取材，避免重复使用原文。审核和构题完成后，下载完整成果包。',
        'Select material in stages without reusing targets. Review selections and create tasks for a full project ZIP.'));
    const modes=node('fieldset','choice-set project-modes',node('legend','',T('项目模式','Project mode')),preview.label,reviewed.label);
    const sourceInfo=node('p','muted');
    const method=node('p','project-method');
    method.setAttribute('aria-live','polite');
    const feedback=notice();
    const submit=button('',true,'submit');
    function describe() {
      const a=datasets.find(d=>d.id===ds.value).authors[author.value];
      sourceInfo.replaceChildren(T('共 '+a.chapters+' 章，'+a.paragraphs+' 个自然段。',
        a.chapters+' chapter'+(a.chapters===1?'':'s')+' · '+a.paragraphs+' paragraph'+(a.paragraphs===1?'':'s')));
      if(!preview.control.checked&&a.chapters===1)sourceInfo.append(T(' 仅有一章，取材后没有整章可留作训练。',
        ' · Using the only chapter leaves none in reserve for training.'));
    }
    function listAuthors(preferred) {
      const authors=datasets.find(d=>d.id===ds.value).authors;
      author.replaceChildren(...Object.keys(authors).map(a=>option(a,...authorNames(a))));
      if (typeof preferred==='string' && Object.hasOwn(authors,preferred)) author.value=preferred;
      describe();
    }
    function updateMode() {
      const quick=preview.control.checked;
      reviewLanguage.hidden=prompt.disabled=quick;
      const fiction=genre.value==='fiction';
      if(quick){
        method.replaceChildren(T('预览只需本地切分模型。候选数量可能与正式项目不同。',
          'Only the local text segmentation model is needed. Reviewed counts may differ.'));
      }else{
        method.replaceChildren(fiction
          ?T('审核整章或短篇的边界，再审核句子。段落从剩余正文自动抽取，免审核。若取材的章节都入选为篇幅，段落和句子都会是 0。',
            'Review whole chapters or stories, then sentences. Paragraphs are drawn automatically from the remaining text. If every sampled chapter becomes a passage, no paragraphs or sentences remain.')
          :T('依次审核篇幅、段落和句子。审核语言决定提示词的语言，切换界面语言不会改变这项设置。',
            'Review passages, paragraphs and sentences in order. Review language controls prompts independently of the interface language.'));
      }
      submit.replaceChildren(quick?T('生成预览','Generate preview'):T('创建项目','Create project'));
      describe();
    }
    function configure() {
      if (!health.model_ready) throw formFailure('本机还未准备好切分模型。','The local text segmentation model is not ready.');
      return {kind:'corpus',dataset_id:ds.value,author:author.value,genre:genre.value,mode:preview.control.checked?'pools':'reviewed',
        prompt_language:prompt.value};
    }
    (ctx.query.get('mode')==='pools'?preview:reviewed).control.checked=true;
    listAuthors(ctx.query.get('author'));
    ds.onchange=()=>listAuthors(); author.onchange=describe;
    modes.onchange=genre.onchange=updateMode;
    updateMode();
    let requirement;
    if(!health.model_ready) {
      const guide=link(T('打开安装说明','Open installation guide'),'','setup-guide');
      localizedAttr(guide,'href','https://github.com/SPZ2025/Personal-Turing-Test-Tool#快速开始',
        'https://github.com/SPZ2025/Personal-Turing-Test-Tool/blob/main/README.en.md#quick-start');
      guide.target='_blank';guide.rel='noopener noreferrer';
      requirement=node('section','panel setup-requirement',
        node('h2','',T('请先加载本地切分模型','Load the local text segmentation model first')),
        node('p','',T('原文已保存在文库。预览和正式项目都需要 multilingual-e5-small。请用 Windows 启动器选择模型文件夹，或在终端用 --model-path 指定目录，重启工作台后从文库继续。',
          'Your work is saved in the library. Both modes need multilingual-e5-small. Restart with its folder selected in the Windows launcher or with --model-path in a terminal, then reopen the work from the library.')),guide);
      submit.disabled=true;
    }
    const scale=disclosure('取样规模与训练留量','Sampling targets and training reserve',
      node('div','stack small',
        node('p','',T('工作台按这位作者的原文总量估算目标。每 25 万 tokens 对应 20 个篇幅、30 个段落和 40 个句子。符合条件的材料不够时，总览会显示缺口。',
          'Targets scale with the author’s source text. Every 250,000 tokens correspond to 20 passages, 30 paragraphs and 40 sentences. The overview reports any shortfalls.')),
        node('p','',T('正式项目集中在部分章节取材。符合条件的未用整章可留作训练，随成果包下载。',
          'Reviewed projects sample a subset of chapters. Eligible untouched chapters are reserved for training and included in the ZIP.')),
        node('p','',T('小说按一篇短篇或一章一个文件导入。段落题从约 800 个 E5 tokens 的片段中随机抽取 100–200 tokens 的完整自然段，前后各留至少 100 tokens。',
          'For fiction, import one short story or chapter per file. A paragraph task masks a randomly chosen complete paragraph of 100–200 E5 tokens in an excerpt of about 800, leaving at least 100 tokens on each side.'))));
    const form=node('form','stack project-setup',requirement,
      node('section','panel stack setup-sheet',modes,
        node('div','fields',field(T('作品','Work'),ds),field(T('作者','Author'),author),field(T('文体','Text type'),genre),reviewLanguage),
        sourceInfo,method,actions(submit),feedback),scale);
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
  function modelRecipient(conn) {
    if(!conn.configured)return T('已断开','Disconnected');
    return node('strong','model-recipient',node('bdi','',conn.destination),' · ',node('bdi','',conn.model));
  }
  function connectionPanel(ctx,conn,buttons) {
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
    url.setAttribute('data-model-endpoint','');
    url.addEventListener('input',refreshEndpoint);url.addEventListener('change',refreshEndpoint);
    url.addEventListener('languagechange',refreshEndpoint);
    refreshEndpoint();
    const form=node('form','stack',field(T('模型服务地址','Model API address'),url),help,target,consent,
      field(T('模型名','Model name'),model),field(T('访问密钥（如服务需要）','Access key (if required)'),key),
      node('small','muted',T('本次工作台的所有标签页共用此连接。设置仅保存在内存中，保存时不会发送材料。','All tabs of this workbench share the connection. Settings stay in memory. Saving sends no material.')),actions(save),info);
    buttons.push(save);
    activate(ctx,save,info,async()=>{
      refreshEndpoint();
      if(!form.reportValidity()){info.replaceChildren();return;}
      await api('/model-connection',{method:'PUT',json:{endpoint:url.value.trim(),model:model.value.trim(),key:key.value,allow_remote_http:!allowHttp.disabled && allowHttp.checked}});
      key.value='';if(ctx===current)route();
    },form);
    const state=conn.configured?node('p','',T('已保存的连接','Saved connection'),' · ',modelRecipient(conn)):
      node('p','',T('尚未配置模型。你可以在这里填写服务信息，也可以由独立审核者回传答卷。','No model is configured. Enter a service here or import responses from an independent reviewer.'));
    const box=node('details','reader-disclosure',node('summary','',T('设置审核与构题模型','Review and writing model settings'),
      conn.configured?T('（已保存）',' (saved)'):null),state,form);
    if(conn.configured){
      const clear=button(T('断开连接','Disconnect')),msg=notice();box.append(actions(clear),msg);
      buttons.push(clear);
      activate(ctx,clear,msg,async()=>{await api('/model-connection',{method:'DELETE'});if(ctx===current)route();});
    } else {
      const refresh=button(T('重新检查连接','Check connection again'));
      refresh.onclick=()=>{if(current===ctx)route();};
      box.append(actions(refresh));
    }
    return box;
  }
  async function showChangedConnection(ctx,container,previous,completed) {
    const latest=await get(ctx,'/model-connection').catch(()=>null);
    if(current!==ctx)return;
    const reload=button(latest?.configured?T('确认新连接并重新载入','Confirm connection and reload'):
      T('重新载入模型设置','Reload model settings'),true);
    reload.onclick=()=>{if(current===ctx)route();};
    const sameLabel=latest?.destination===previous.destination && latest?.model===previous.model;
    const alert=node('div','model-change stack small',
      node('strong','',T('模型连接已更改，本环节的材料没有发出。','The connection changed. Nothing was sent for this step.')),
      completed?node('p','',T('此前已提交的环节数','Steps already submitted'),' · ',String(completed)):null,
      node('p','',T('原接收方','Previous recipient'),' · ',modelRecipient(previous)),
      node('p','',T('当前接收方','Current recipient'),' · ',latest?modelRecipient(latest):T('暂时无法读取','Unavailable')),
      sameLabel?node('p','',T('显示的地址和模型名相同，但服务路径或密钥可能有变化。','The address and model look the same, but the service path or key may have changed.')):null,
      node('p','',T('重新载入后，请核对接收方，再点执行。','After reloading, check the recipient before running the step again.')),
      actions(reload));
    alert.setAttribute('role','alert');
    alert.tabIndex=-1;
    container.replaceChildren(alert);
    alert.focus();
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
    if(Number.isInteger(r.extraction_chapters))fact('本次取材章节','Sampled chapters',r.extraction_chapters);
    fact('进入提取的 tokens','Extraction tokens',r.extraction_tokens);
    if(finished){
      fact('训练留用 tokens','Training reserve tokens',r.reserve_tokens);
      fact('训练留用整章','Reserved chapters',r.reserve_chapters);
      if(r.excluded_duplicate_tokens)fact('因重复未进留用集的 tokens','Tokens excluded from reserve for duplication',r.excluded_duplicate_tokens);
    }
    const content=[counts,table];
    if(r.mode==='pools')content.push(node('small','muted',T('实际数量为三类独立候选池的条数。','Counts refer to the three independent candidate pools.')));
    else content.push(node('p','muted',T('训练留用整章经过隔离和去重。成果包里的「剩余原文」只扣除了入选篇幅、段落和句子，可能含有题目上下文或训练留用章。',
      'Reserved chapters are isolated and deduplicated. The separate remaining text file only removes selected passages, paragraphs and sentences. It may include prompt context or reserved chapters.')));
    return panel(...content);
  }

  function samplingNote(parent,delivery,report) {
    const complete=report?.phase==='complete';
    const short=complete&&Object.values(report.shortfall||{}).some(n=>n>0);
    const {extraction_chapters:used,reserve_chapters:saved}=report||{};
    const cfg=parent.config,counts=delivery.counts;
    const noPassages=delivery.stage==='ready'&&counts.passages===0;
    if(!short&&!noPassages)return null;
    const detail=node('p','sampling-note');
    const whole=cfg.mode==='reviewed'&&cfg.genre==='fiction'&&delivery.automatic_paragraphs===true
      &&used>0&&counts.passages===used&&counts.paragraphs===0&&counts.sentences===0;
    if(whole){
      detail.append(T('本次取材的 '+used+' 章已全部入选为篇幅，没有剩余正文可再抽取段落和句子。',
        (used===1?'The only sampled chapter became a passage.':'All '+used+' sampled chapters became passages.')+
        ' No text remained for paragraphs or sentences.'));
      if(saved>0)detail.append(T('另有 '+saved+' 章留作训练。',' Another '+saved+' chapter'+(saved===1?' is':'s are')+' reserved for training.'));
      detail.append(link(T('用候选预览比较同一章的三类材料','Compare all three types in candidate preview'),
        href(['new'],{dataset:cfg.dataset_id,author:cfg.author,genre:cfg.genre,prompt_language:cfg.prompt_language,mode:'pools'})));
    }else if(complete&&used===0){
      detail.append(T('本次没有可供取材的章节。请检查导入的正文和分章。',
        'No chapters were available for sampling. Check the imported text and chapter breaks.'));
    }else if(noPassages){
      const total=delivery.boundary_candidates;
      if(total>0&&delivery.boundary_approved===0){
        detail.append(T(total+' 个候选篇幅均未通过边界审核。',
          total===1?'The only candidate passage did not pass boundary review.':'None of the '+total+' candidate passages passed boundary review.'));
      }else if(total===0){
        detail.append(T('本次取材没有找到候选篇幅。','No candidate passages were found in the sampled text.'));
      }else detail.append(T('本次没有篇幅入选。','No passages were selected.'));
    }else{
      detail.append(T('符合条件的材料少于取样目标。可以增加同一作者的章节，再创建项目。',
        'Fewer items qualified than the sampling targets. Try adding more chapters by this author in a new project.'));
    }
    if(noPassages)detail.append(T('本次跳过篇幅构题，其余材料仍可下载。',' Passage task creation was skipped. Other materials are still in the ZIP.'));
    return detail;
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
      const hasSelections=['passages','paragraphs','sentences'].some(k=>delivery.counts[k]>0);
      copy=hasSelections?T('完整 ZIP 含原文和参考答案。盲写时请只发送题面，避免泄露答案。',
        'The full ZIP includes source texts and reference answers. Share only the prompts with blind writers.'):
        T('本次没有选出材料。仍可下载含原文的完整 ZIP。','No materials were selected. You can still download the full ZIP with the source text.');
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
      copy=T('篇幅、段落和句子可取自同一章。正式项目会避开已选材料，数量可能更少。',
        'All three candidate types can come from the same chapter. Reviewed projects avoid reusing selections and may yield fewer items.');
      next.append(link(T('浏览候选','Browse candidates'),href(['runs',parentId,'results']),'button primary'),
        link(T('使用此原文创建正式项目','Create reviewed project'),href(['new'],{
        dataset:parent.config.dataset_id,author:parent.config.author,genre:parent.config.genre,prompt_language:parent.config.prompt_language
      }),'button'));
    }else{
      title=active.status==='queued'?T('已排队','Project queued'):T('正在处理','Processing');
      copy=T('本页会自动更新。离开后可从「我的项目」继续。','This page updates automatically. Reopen it from My projects whenever you return.');
    }
    const icon=ready?'parcel':stage==='tasks'||stage==='tasks_needed'?'pencil':
      preview||active.status==='waiting_review'?'inspect':'import';
    return {active,title,copy,next,feedback,icon};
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
        panel(node('h2','',T('暂时无法核对成果包','Could not verify the project ZIP')),node('p','error',errorText(error)),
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
    const report=sample.report;
    const scope=node('div','package-scope',node('h2','',preview?T('候选内容','Candidate contents'):T('成果包内容','Package contents')));
    if(Number.isInteger(report?.total_chapters)&&Number.isInteger(report.extraction_chapters)){
      const {total_chapters:all,extraction_chapters:used}=report;
      scope.append(node('span','muted',T('共 '+all+' 章 · 取材 '+used+' 章',
        used+' of '+all+' chapter'+(all===1?'':'s')+' sampled')));
    }
    const summary=node('div','section-head',scope);
    if(delivery.has_paragraph_questions===true&&delivery.counts.paragraphs>0){
      summary.append(node('div','actions',node('span','muted',T('段落补写','Paragraph completion')),
        link(T('只看题面','Prompt only'),href(['runs',parentId,'results'],{kind:'paragraphs',blind:'1'}),'button')));
    }
    const packagePanel=node('section','panel stack project-totals',summary);
    const contents=node('div','package-grid');
    for(const k of (preview?kinds.slice(0,3):kinds)){
      const n=delivery.counts[k]??(preview&&report?.phase==='complete'?report.selected?.[k]:null);
      const target=k==='tasks'?task:parent;
      const reserved=k==='training_reserve';
      const label=reserved?T('训练留用','Training reserve'):term(k);
      const count=Number.isInteger(n)?node('span','package-count',String(n),
        reserved?node('span','chapter-unit',T(' 章',n===1?' chapter':' chapters')):null):node('span','package-pending',T('待统计','Pending'));
      const missing=report?.phase==='complete'?report.shortfall?.[k]:null;
      const box=node('div','package-entry',node('span','package-label',label),
        node('div','package-value',count,missing>0?node('span','package-short',T('差 '+missing,missing+' short')):null));
      if(k!=='training_reserve'&&target?.status==='completed'&&(!Number.isInteger(n)||n>0)){
        box.querySelector('.package-label').append(pixel('arrow'));
        const review=link(box,href(['runs',target.id,'results'],{kind:k}),'package-item');
        localizedAttr(review,'title','浏览条目','Browse items');
        contents.append(review);
      }else contents.append(node('div','package-item',box));
    }
    packagePanel.append(contents);
    const note=samplingNote(parent,delivery,report);
    if(note)packagePanel.append(note);
    if(ready&&delivery.counts.passages>delivery.counts.tasks)packagePanel.append(node('p','muted',T('部分篇幅未产生通过审核的题面。任务索引列出已通过题面与篇幅的对应关系。','Some passages yielded no approved task. The task index links each approved task to its passage.')));
    const state=projectBanner(parent,sourceName(source),action,action.next,true);
    const sampling=report?disclosure('取样配额与训练留量','Sampling targets and reserve',samplingSummary(report)):null;
    show(ctx,link(T('我的项目','My projects'),href(['projects']),'back'),state,packagePanel,sampling,
      link(T('查看导入的原文','Read the imported chapters'),href(['library',source.id],{project:parentId})),sourceFolio(ctx,parent));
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
      'Check both ends for cuts, damage, headings or editorial notes. Dialogue, continuations and open endings are fine. If unsure, exclude it.');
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
    const decide=button(T('到判断区','Go to decision')),read=button(T('回到阅读处','Back to reading'));
    title.append(decide);
    decide.onclick=()=>focusAt(judgment.querySelector('select,input,textarea'));
    read.onclick=()=>focusAt(evidence);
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
          throw localizedError('请为本段选择句子，或明确选中「本段候选均不合格」。','Select one or more sentences, or explicitly choose none.');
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
    judgment.append(field(T('判断依据','Reason for this decision'),reason),actions(read));
    return {sheet,ready:()=>chosen()&&Boolean(reason.value.trim()),collect:()=>{
      if(!reason.value.trim()){
        reason.focus();
        throw localizedError('请填写判断依据。','Enter a reason for this decision.');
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
        if (![2,3].includes(task.narrative_progression.length)) throw localizedError('情节推进需填写两至三行。','Enter two or three narrative stages.');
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
        if(accept.value==='yes' && Math.min(...values)<4) throw localizedError('四项均达到 4 分才能通过。','Approval requires all four scores to reach 4.');
        return {id:item.id,scores:values,accept:accept.value==='yes',reason:reason.value.trim()};
      };
    } else {
      const text=editText('draft-'+i);text.rows=12;
      sheet.append(field(T('写作正文','Your draft'),text));
      collect=()=>({id:item.id,text:text.value.trim()});
    }
    return {sheet,collect};
  }
  function automaticTasks(ctx,id,executeJob,buttons,acquire,release) {
    const start=button(T('连续执行本次构题','Run remaining writing steps'));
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
              if(pause||current!==ctx)break;
              message.replaceChildren(T('正在执行','Running'),' · ',term(job.stage,stageTitles));
              const path=runPath(id,'/jobs/'+enc(job.id));
              await executeJob(path,completed);
              markSubmitted(path);
              completed++;lastWork=Date.now();continue;
            }
          }
          if(Date.now()-lastWork>180000)throw localizedError('后台仍在准备材料，可以稍后从处理进度继续。','Preparation is taking longer. You can resume from progress later.');
          await new Promise(done=>setTimeout(done,850));
        }
        if(current===ctx)navigate(ctx,homeRun(id));
      } finally {
        stop.hidden=true;release();
        if(current===ctx && pause)message.replaceChildren(T('已暂停','Paused'),' · ',String(completed));
      }
    });
    return node('div','stack small',
      node('p','',T('分步发送剩余材料，多次调用模型，含修订。请保持此页打开。','Send the remaining steps in separate calls, including revisions. Keep this page open.')),
      actions(start,stop),message);
  }
  // A shape guide for the editor only. Stage validation still belongs to the engine.
  function responseShape(packet,academic) {
    const {stage,input_hash,job_id}=packet, text='<text>', flag='<true | false>';
    if(packet.groups){
      const group=packet.groups[0];
      const choice=stage==='sentence'?{selected_ids:['<candidate_id>']}:{decision:'<keep | drop>'};
      return {results:[{candidate_id:group?.candidate_id,input_hash:group?.input_hash,...choice,reason:text}]};
    }
    if(academic){
      let result;
      if(stage==='analyze')result={
        eligibility:{status:'<eligible | ineligible | needs_human_review>',reason:text},
        argument_map:{central_problem:text,central_claim:'<text | null>',major_components:[
          {id:text,role:text,content:text,centrality:text,evidence_quote:text}],
          relations:[{source:text,target:text,type:text}],discourse_functions:[text],central_trajectory:text,potential_leakage:[text]}};
      else if(stage==='audit')result={
        review:{decision:'<approve | revise>',scores:{executability:'<1–5>',mainline_retention:'<1–5>',
          abstraction:'<1–5>',leakage_safety:'<1–5>',field_nonredundancy:'<1–5>'},reason:text,revision_request:'<text | null>'},
        high_risk_leakage:flag,repair_target:'<task | argument_map | null>'};
      else result={schema_version:'apt_task_v1_1',writing_goal:text,central_question:text,
        argumentative_throughline:text,conceptual_scope:[text],constraints:[text]};
      return {job_id,input_hash,result};
    }
    const fields={
      map:{eligible:flag,map:text},
      task:{task:{scene_premise:text,dramatic_pressure:text,narrative_progression:[text,text],perspective:text,writing_constraints:text}},
      audit:{scores:Array(4).fill('<1–5>'),accept:flag,reason:text},write:{text}
    };
    return {input_hash,results:[{id:packet.items?.[0]?.id,...fields[stage]}]};
  }
  function parseResponse(value,packet,shape) {
    let envelope;
    try { envelope=JSON.parse(value); }
    catch {
      throw localizedError('JSON 语法有误。请只粘贴一个 JSON 对象，去掉代码围栏，检查引号和逗号。',
        'Invalid JSON syntax. Paste one JSON object without code fences. Check quotes and commas.');
    }
    const response=!shape.result&&envelope?.response ? envelope.response : envelope;
    function checkFields(obj,example,path=''){
      if(!obj||typeof obj!=='object'||Array.isArray(obj))
        throw localizedError((path||'答卷')+' 应为 JSON 对象。',(path||'Response')+' must be an object.');
      for(const [key,sample] of Object.entries(example)){
        const field=path?path+'.'+key:key;
        if(!Object.hasOwn(obj,key))throw localizedError('缺少字段 '+field+'。','Missing field '+field+'.');
        if(key==='argument_map'&&obj[key]===null)continue;
        if(Array.isArray(sample)){
          if(!Array.isArray(obj[key]))throw localizedError(field+' 应为数组。',field+' must be an array.');
          if(key!=='results'&&typeof sample[0]==='object')obj[key].forEach((row,i)=>checkFields(row,sample[0],field+'['+i+']'));
        }else if(sample&&typeof sample==='object')checkFields(obj[key],sample,field);
      }
    }
    function match(actual,expected,path){
      if(actual!==expected)throw localizedError(path+' 与本次材料不符，请从原始材料照抄。',path+' does not match. Copy it from this packet.');
    }
    checkFields(response,shape);
    if(!packet.groups)match(response.input_hash,packet.input_hash,'input_hash');
    if(shape.result){
      match(response.job_id,packet.job_id,'job_id');
    }else{
      const id=packet.groups?'candidate_id':'id', inputs=packet.groups||packet.items;
      const remaining=new Map(inputs.map(item=>[item[id],item]));
      response.results.forEach((row,i)=>{
        const path='results['+i+']';
        checkFields(row,shape.results[0],path);
        const item=remaining.get(row[id]);
        if(!item)throw localizedError(path+'.'+id+' 重复或不属于本组。',path+'.'+id+' is repeated or not in this batch.');
        if(packet.groups)match(row.input_hash,item.input_hash,path+'.input_hash');
        remaining.delete(row[id]);
      });
      if(remaining.size){
        const missing=remaining.keys().next().value;
        throw localizedError('results 缺少 '+missing+' 的答卷。','Missing response for '+missing+' in results.');
      }
    }
    return envelope;
  }
  async function jobsPage(ctx,id) {
    const [run,jobs,conn]=await Promise.all([get(ctx,runPath(id)),get(ctx,runPath(id,'/jobs')),get(ctx,'/model-connection')]);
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
            throw localizedError('正文与当前候选不匹配。','The passage text does not match this candidate.');
          return {...g,text};
        });
      } catch (error) {
        if (ctx.controller.signal.aborted) return;
        materials=[];passageError=error;
      }
    }
    const groups=corpus ? materials.map((g,i)=>corpusReviewGroup(ctx,jobPath,stage,g,i))
      : (packet.items||[]).map((g,i)=>fictionReviewGroup(stage,g,i));
    const buttons=[];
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
        markSubmitted(jobPath);
        navigate(ctx,result.status==='waiting_review'?href(['runs',id,'jobs']):homeRun(id));
      } finally {
        release();
      }
    }
    const form=node('form','stack review-batch');
    const progress=node('span','review-progress');
    const jumpToSubmit=button(T('到提交区','Go to submission'));
    const draftStatus=node('span','draft-status',T('尚未提交，刷新会丢失。','Not submitted. Refreshing will discard edits.'));
    draftStatus.setAttribute('role','status');
    const gauge=node('progress','review-gauge');
    gauge.max=Math.max(1,groups.length);
    gauge.setAttribute('aria-hidden','true');
    const brief=corpus?node('div','review-brief',
      node('div','review-instructions',node('h2','',T('手动审核','Review by hand')),node('p','',instruction(stage,packet.groups?.[0]?.whole_unit))),
      node('div','review-counter',progress,gauge,jumpToSubmit)):null;
    function updateProgress(){
      const dirty=hasEdits(drafts.get(jobPath));
      draftStatus.hidden=!dirty;
      if(!corpus)return;
      const ready=groups.filter(g=>g.ready()).length;
      gauge.value=ready;
      progress.replaceChildren(T('已填 ','Filled '),String(ready)+' / '+groups.length,T(' · 尚未提交',' · Not submitted'));
    }
    if(brief)form.append(brief);
    else form.append(actions(jumpToSubmit));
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
    jumpToSubmit.onclick=()=>focusAt(submit);
    const submission=node('div','review-submit stack',note,actions(submit),formNotice);
    form.append(submission);buttons.push(submit);
    activate(ctx,submit,formNotice,()=>send(()=>{
      const results=groups.map(g=>g.collect());
      return api(jobPath,{method:'PUT',json:corpus?{results}:{input_hash:packet.input_hash,results}});
    }),form);
    const saved=drafts.get(jobPath)||{};
    function readFields(){
      const values={};
      for(const c of form.elements)if(c.name && c.name!=='review_item')values[c.name]=c.type==='checkbox'?c.checked:c.value;
      return values;
    }
    const initial=readFields();
    function remember(changes){
      drafts.set(jobPath,{...drafts.get(jobPath),...changes});
      protectEdits();
      updateProgress();
    }
    function storeDraft() {
      const fields=readFields();
      remember({fields,fieldsChanged:Object.keys(fields).some(key=>fields[key]!==initial[key])});
    }
    for(const c of form.elements) if(c.name && saved.fields && Object.hasOwn(saved.fields,c.name)) {
      if(c.type==='checkbox') c.checked=saved.fields[c.name];else c.value=saved.fields[c.name];
    }
    updateProgress();
    form.addEventListener('input',storeDraft);
    form.addEventListener('change',storeDraft);
    const answer=editText('response'),actor=input('text','actor'),model=input('text','model');
    const shape=responseShape(packet,academic);
    answer.rows=8;
    answer.spellcheck=false;
    answer.value=saved.answer||'';actor.value=saved.actor||'';model.value=saved.model||'';
    actor.required=model.required=academic;
    const rawNotice=notice(),rawSend=button(T('提交外部答卷','Import response'),true,'submit');buttons.push(rawSend);
    const rawForm=node('form','stack',
      academic?field(T('独立审核者标识','Independent reviewer identity'),actor):null,
      academic?field(T('实际使用的模型','Model used'),model):null,
      field(T('审核响应 JSON','Response JSON'),answer),actions(rawSend),rawNotice);
    buttons.push(picker,...form.querySelectorAll('select,input,textarea'),answer,actor,model);
    rawForm.oninput=()=>remember({answer:answer.value,actor:actor.value,model:model.value});
    activate(ctx,rawSend,rawNotice,()=>send(()=>{
      const response=parseResponse(answer.value,packet,shape);
      return api(jobPath,{method:'PUT',json:academic?{actor:actor.value.trim(),model:model.value.trim(),response}:response});
    }),rawForm);
    const academicSource=packet.payload?.source_text;
    const modelSettings=connectionPanel(ctx,conn,buttons);
    const modelPanel=node('section','stack review-method',node('h2','',T('使用模型','Use model')),modelSettings);
    if(!conn.configured){
      modelSettings.open=true;
      modelSettings.querySelector('button[type=submit]')?.classList.add('primary');
    } else if(!conn.version||!conn.destination){
      modelPanel.append(node('p','error',T('无法核对接收方。请重启工作台并重新载入。','Cannot verify the recipient. Restart the workbench and reload.')));
    } else {
      // Keep the version shown on this page for every step, including revisions.
      async function executeJob(path,completed=0) {
        try {
          return await api(path+'/execute',{method:'POST',json:{connection_version:conn.version}});
        } catch(error) {
          if(error.code==='model_connection_changed' && current===ctx)
            await showChangedConnection(ctx,modelPanel,conn,completed);
          throw error;
        }
      }
      const execute=button(T('用模型执行当前环节','Run this step with the model'),true),feedback=notice();
      buttons.push(execute,...modelSettings.querySelectorAll('input:not([type=checkbox])'));
      activate(ctx,execute,feedback,()=>send(()=>executeJob(jobPath)));
      const recipient=node('div','model-destination stack small',
        node('p','',T('将材料发送给','Send material to'),' ',modelRecipient(conn)),
        node('p','',T('模型的答卷会直接提交，无需再次确认。','Model responses are submitted immediately without another confirmation.')));
      const once=node('div','stack small',
        node('p','',corpus?T('调用 1 次，发送本组候选材料及审核要求。','One call sends this group of candidates and the review criteria.'):
          T('调用 1 次，只发送当前环节的材料及要求。','One call sends only the material and instructions for this step.')),
        actions(execute),feedback);
      const options=node('div','model-options',once,
        corpus?null:automaticTasks(ctx,id,executeJob,buttons,acquire,release));
      modelPanel.append(recipient,options);
      modelSettings.addEventListener('input',()=>{
        const discard=button(T('放弃连接更改','Discard connection edits'));
        discard.onclick=()=>{if(current===ctx)route();};
        options.replaceChildren(node('div','stack small',T('请先保存或放弃连接更改，再执行模型。','Save or discard your connection edits before running the model.'),actions(discard)));
        recipient.hidden=true;
      },{once:true});
    }
    const contract=details('返回格式示意','Expected response structure',shape,true);
    contract.classList.add('return-shape');
    contract.querySelector('summary').after(node('p','muted',
      academic?T('只粘贴含 job_id、input_hash 和 result 的对象。审核者和模型在下方另填。','Paste only the object with job_id, input_hash and result. Fill in reviewer and model separately.'):
        T('这里只展示第一项。每个编号返回一项，编号和 input_hash 请照抄。','Only the first item is shown. Return one entry per ID. Copy IDs and input_hash exactly.'),
      T(' 尖括号表示占位，布尔值、数字和 null 不加引号。',' Replace angle brackets with real values. Leave booleans, numbers and null unquoted.'),
      stage==='analyze'?T('只有 eligible 时填写 argument_map，其余情况填 null。',' Use an argument_map only for eligible inputs. Otherwise use null.'):null));
    const externalPanel=node('section','stack review-method',
      node('h2','',T('导入外部答卷','Import an external response')),
      node('p','muted',stage==='write'?T('本环节收取按题面写出的正文，按下方结构返回。','Return the blind draft in the structure below.'):
        T('材料可能含原文，请只交给本环节的独立审核者。这里接收审核或构题答卷，请勿粘贴盲写稿。',
          'The packet may contain source text. Share it only with the independent reviewer for this step. Submit a review or task response here, not a blind draft.')),
      copyControl(T('复制本次要求与材料','Copy instructions and materials'),JSON.stringify(packet,null,2),['已复制本组材料。','Packet copied.']),
      details('查看原始审核材料','Original review packet',packet),node('div','response-editor',contract,rawForm));
    const modes=[];
    if(corpus){
      let manual=form;
      if(passageError){
        const retry=button(T('重新载入正文','Reload passages'),true);
        retry.onclick=()=>navigate(ctx,href(['runs',id,'jobs'],{job:selected.id}));
        manual=panel(node('h2','',T('篇幅正文未能载入','Full passages could not be loaded')),
          node('p','error',errorText(passageError)),actions(retry));
      }
      modes.push(['manual',T('手动审核','Review by hand'),manual]);
    }
    modes.push(['model',conn.configured?T('使用模型','Use model'):T('连接模型','Connect model'),modelPanel],
      ['external',corpus?T('导入答卷','External response'):T('复制材料并导入答卷','Copy packet and import response'),externalPanel]);
    if(!corpus&&groups.length)modes.push(['fields',T('填写独立答卷','Record independent response'),form]);
    const switches=node('div','review-modes');
    switches.setAttribute('role','group');
    localizedAttr(switches,'aria-label','处理方式','Review method');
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
    chooseMode(choices.find(choice=>choice.key===saved.mode)?.key||(!corpus&&!conn.configured?'external':choices[0].key));
    show(ctx,runBack(projectId),heading(term(stage,stageTitles)),node('div','review-workspace stack',
      jobs.items.length>1?field(T('选择本次审核材料','Choose a review batch'),picker):null,
      !corpus?node('p','muted',T('各环节由独立审核者处理。','Use a separate reviewer for each stage.')):null,
      node('div','actions',switches,draftStatus),
      academicSource||packet.payload?.task?disclosure('查看本环节参考材料','View this step’s source material',
        academicSource?readingSection('原篇幅','Source passage',prose(academicSource)):null,
        packet.payload?.task?readingSection('写作题面','Writing task',taskText(packet.payload.task)):null):null,
      disclosure('查看本环节完整要求','Read the full instructions',prose(packet.prompt)),
      ...modes.map(([, ,body])=>body),
      !corpus?disclosure('查看完整构题流程','View the writing workflow',methodGuide(run.config.genre,run.config.write)):null));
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
          throw localizedError('来源坐标与本条文字不一致。可继续查看当前材料。','The source offsets do not match this item. The review material is still available.');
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
        protectEdits();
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
      protectEdits();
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
  function copyControl(label,value,success) {
    const copy=button(label,true),status=notice();
    copy.onclick=async()=>{
      copy.disabled=true;
      try {
        await navigator.clipboard.writeText(value);
        status.replaceChildren(node('span','ok',T(...success)));
      } catch {
        const text=editText('copy',false);
        text.readOnly=true;text.value=value;
        status.replaceChildren(field(T('浏览器未允许自动复制。请手动复制已选文字。','Clipboard unavailable. Copy the selected text manually.'),text));
        text.focus();text.select();
      } finally { copy.disabled=false; }
    };
    return node('div','copy-control',copy,status);
  }
  async function blindPage(ctx,id) {
    const path=offset=>href(['runs',id,'results'],{kind:'paragraphs',blind:'1',offset});
    const sample=ctx.query.get('sample_id');
    const query=new URLSearchParams(sample?{sample_id:sample}:{offset:ctx.query.get('offset')||0});
    const {total,offset,items}=await get(ctx,runPath(id,'/paragraph-questions?'+query));
    const title=heading(T('只看题面','Prompt only'));
    if(!total){
      show(ctx,runBack(id),title,panel(T('本次没有抽到可遮盖的自然段。请返回项目查看取材统计。','No paragraph was sampled for masking. See the project for extraction counts.')));
      return;
    }
    const value=items[0].masked_context;
    const [before,after]=value.split('[MASK]');
    const gap=node('mark','prompt-gap','[MASK]');
    gap.tabIndex=-1;
    const locate=button(T('定位缺段','Find gap'));
    locate.onclick=()=>{
      gap.focus({preventScroll:true});
      gap.scrollIntoView({block:'center'});
    };
    const controls=node('nav','reader-pager',
      offset?link(T('上一题','Previous'),path(offset-1),'button'):null,
      node('span','reading-count',(offset+1)+' / '+total),
      offset+1<total?link(T('下一题','Next'),path(offset+1),'button'):null);
    localizedAttr(controls,'aria-label','切换题目','Browse prompts');
    const copy=copyControl(T('复制题面','Copy prompt'),value,['已复制题面正文。','Prompt text copied.']);
    const reveal=link(T('退出并查看原段','Exit and reveal answer'),href(['runs',id,'results'],{kind:'paragraphs',offset}));
    show(ctx,runBack(id),title,node('section','panel desk-reader prompt-reader',
      node('article','reader-card stack',node('div','row-end',controls,actions(locate,copy)),
        node('p','muted',T('请补写 [MASK] 处的自然段。「复制题面」只会复制下面的正文。','Write the paragraph at [MASK]. Copy prompt copies only the text below.')),
        node('div','reading-text',before,gap,after),actions(reveal))));
  }
  async function resultsPage(ctx,id) {
    if(ctx.query.get('blind')==='1')return blindPage(ctx,id);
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
    const tabs=node('nav','reader-tabs');localizedAttr(tabs,'aria-label','材料类型','Material type');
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
      const title=rec.chapter_title||rec.unit_title||term(kind);
      const row=link(node('div','',node('div','index-meta',node('strong','',String(index+1)+'. ',title),spot),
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
    const nav=node('div','reader-pager',page.total>1?prev:null,
      node('span','reading-count',(item?offset+1:0)+' / '+page.total),page.total>1?next:null,page.total>size?jumpForm:null);
    const empty=q||decision?T('筛选条件下没有条目。','No items match these filters.'):T('此类型暂无材料。','No items of this type.');
    const saved=n=>{
      if(notesSpot.has(n.item_id))stamp(notesSpot.get(n.item_id),n);
      if(decision && n.decision!==decision && current===ctx)route();
    };
    const index=node('details','desk-index fold-index',node('summary','pane-heading',T('目录','Contents'),node('span','count-label',(item?offset+1:0)+' / '+page.total)),form,rows,pager);
    const wide=window.matchMedia('(min-width: 800px)');
    index.open=wide.matches;
    wide.addEventListener('change',event=>{index.open=event.matches;},{signal:ctx.controller.signal});
    const article=item?renderItem(ctx,id,kind,item,annotation,cfg.dataset_id,saved):panel(empty);
    const inspector=node('section','desk-reader',nav,article);
    const jumpReview=button(T('标记本条','Mark this item'));
    jumpReview.onclick=()=>article.querySelector('.review-choices button')?.focus();
    if(item&&kind==='paragraphs'&&delivery?.has_paragraph_questions){
      const question={kind,blind:'1',sample_id:item.record.sample_id};
      nav.append(link(T('只看题面','Prompt only'),href(['runs',id,'results'],question),'button'));
    }
    if(item)nav.append(jumpReview);
    show(ctx,runBack(projectId),heading(cfg.mode==='pools'?T('浏览候选','Browse candidates'):T('核对材料','Check materials')),
      tabs,node('div','desk-layout',index,inspector),node('p','muted',
        cfg.mode==='pools'?T('可从项目总览用这份原文创建正式项目。','Start a reviewed project with this source from the project overview.'):
          T('阅读标记和备注仅供个人复核，不影响成果包内容。','Personal reading marks and notes do not affect the contents of the project ZIP.')));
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
      else throw localizedError('未知页面。','Unknown page.');
    } catch (error) {
      if (ctx !== current) return;
      const retry = button(T('重试','Try again'));
      retry.onclick = route;
      show(ctx,heading(T('无法打开页面','Could not open page')),panel(node('p','error',errorText(error)),
        actions(retry,link(T('回到工作台','Back to workspace'),href(['home'])))));
    }
  }
  localizedAttr(document.querySelector('.appnav'),'aria-label','主导航','Main navigation');
  localizedAttr(document.getElementById('language'),'aria-label','界面语言','Interface language');
  document.querySelector('.skip').onclick = e => { e.preventDefault(); workspace.focus(); };
  window.addEventListener('hashchange',route);
  refreshLanguage();
  route();
})();
