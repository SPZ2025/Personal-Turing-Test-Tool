"""OpenAPI contract for the dependency-free local workbench."""
from functools import lru_cache


def obj(properties=None, required=(), *, strict=False):
    schema = {'type':'object', 'properties':properties or {}}
    if required:
        schema['required'] = list(required)
    if strict:
        schema['additionalProperties'] = False
    return schema


def ref(name):
    return {'$ref':'#/components/schemas/'+name}


def array(item):
    return {'type':'array','items':item}


def enum(*values):
    return {'type':'string','enum':list(values)}


def listing(name):
    return obj({'items':array(ref(name))},('items',))


STRING={'type':'string'}
INTEGER={'type':'integer'}
BOOL={'type':'boolean'}
LANG=enum('zh','en')
GENRE=enum('academic','fiction')
DECISION=enum('accept','reject','flag')
DELIVERY_KINDS=('passages','paragraphs','sentences','tasks','training_reserve')
CORPUS = obj({'kind':enum('corpus'),'dataset_id':STRING,'author':STRING,'genre':GENRE,
              'mode':enum('pools','reviewed'),'prompt_language':LANG,
              'sentence_target':dict(type='integer',minimum=1,maximum=1000000)},
             ('kind','dataset_id','author'),strict=True)
TASKS = obj({'kind':enum('tasks'),'parent_run_id':STRING,'prompt_language':LANG,
             'write':BOOL,'limit':dict(type='integer',minimum=1,maximum=1000000)},
            ('kind','parent_run_id'),strict=True)
SCHEMAS = {
    'CorpusRequest':CORPUS, 'TaskRequest':TASKS,
    'RunRequest':{'oneOf':[ref('CorpusRequest'),ref('TaskRequest')]},
    'Health':obj({'version':STRING,'model_ready':BOOL,'model_service':BOOL,'max_upload_bytes':INTEGER}),
    'Dataset':obj({'id':STRING,'name':STRING,'authors':{'type':'object','additionalProperties':
        obj({'chapters':INTEGER,'sections':INTEGER,'paragraphs':INTEGER})}},('id','name','authors')),
    'Run':obj({'id':STRING,'status':enum('queued','running','waiting_review','completed','failed','interrupted'),
               'config':{'type':'object'},'error':{'type':['string','null']},'created_at':STRING,'updated_at':STRING},('id','status','config')),
    'Delivery':obj({'corpus_run_id':STRING,'task_run_id':{'type':['string','null']},
                    'automatic_paragraphs':{'type':'boolean'},'has_paragraph_questions':{'type':'boolean'},
                    'boundary_candidates':INTEGER,'boundary_approved':INTEGER,
                    'stage':enum('preview','corpus','tasks_needed','tasks','ready'),
                    'counts':obj({k:{'type':['integer','null'],'minimum':0} for k in DELIVERY_KINDS},DELIVERY_KINDS)},
                   ('corpus_run_id','task_run_id','stage','counts')),
    'Job':obj({'id':STRING,'stage':STRING,'packet':{'type':'object'}},('id','stage','packet')),
    'Claim':obj({'owner':STRING,'ttl_seconds':dict(type='integer',minimum=30,maximum=3600,default=300)},('owner',),strict=True),
    'Lease':obj({'owner':STRING,'expires_at':INTEGER,'token':STRING}),
    'ReviewEnvelope':{'type':'object','description':'Native response following the packet contract. Academic tasks require the wrapper {actor, model, response}. Corpus and fiction also accept their bare response.'},
    'Result':obj({'id':STRING,'record':{'type':'object'}},('id','record')),
    'NoteInput':obj({'decision':DECISION,'note':dict(type='string',maxLength=12000)},('decision',),strict=True),
    'Annotation':obj({'kind':STRING,'item_id':STRING,'decision':DECISION,'note':STRING,'updated_at':STRING}),
    'Error':obj({'error':obj({'code':STRING,'message':STRING},('code','message'))},('error',)),
}
EMPTY=obj(strict=True)
def param(name,where,schema,required=False):
    return dict(name=name,**{'in':where},schema=schema,required=required)


@lru_cache()
def specification():
    paths={}
    def add(method,path,summary,schema,*,body=None,code=200,params=(),media='application/json',produces='application/json',example=None,
            body_required=True):
        path='/api/v1'+path
        parameters=[param(part[1:-1],'path',STRING,True) for part in path.split('/') if part.startswith('{')]
        operation={'operationId':method+'_'+path.replace('/api/v1/','').replace('/','_').replace('{','').replace('}',''),
                   'summary':summary,'parameters':parameters+list(params),
                   'responses':{str(code):{'description':'Success','content':{produces:{'schema':schema}}},
                                'default':{'description':'Request or processing error','content':{'application/json':{'schema':ref('Error')}}}}}
        if body is not None:
            content={'schema':body}
            if example is not None:
                content['example']=example
            operation['requestBody']={'required':body_required and body!=EMPTY,'content':{media:content}}
        paths.setdefault(path,{})[method]=operation
    add('get','/health','服务状态 / Service configuration',ref('Health'))
    connection=obj({'configured':BOOL,'service':{'type':['string','null']},'model':{'type':['string','null']},
                    'destination':{'type':['string','null'],'description':'Service origin, excluding paths and credentials.'},
                    'version':dict(type='string',description='Opaque snapshot ID. Changes on save, disconnect or restart.')},
                   ('configured','service','model','destination','version'))
    add('get','/model-connection','本次会话的模型连接 / Current model connection',connection)
    add('put','/model-connection','设置本次会话的模型 / Set session model',connection,
        body=obj({'endpoint':{'type':'string','description':'Chat Completions URL or /v1 base URL'},
                  'model':STRING,'key':{'type':'string','writeOnly':True},
                  'allow_remote_http':{'type':'boolean','default':False,
                                       'description':'Explicitly allow unencrypted HTTP for this remote endpoint.'}},
                 ('endpoint','model'),strict=True))
    add('delete','/model-connection','断开本次会话的模型 / Disconnect model',connection)
    add('get','/datasets','语料目录 / List datasets',listing('Dataset'))
    add('post','/datasets','上传并校验 UTF-8 JSONL / Upload chapters',ref('Dataset'),code=201,
        params=[param('name','query',STRING)],body=STRING,media='application/x-ndjson')
    add('get','/datasets/{dataset_id}','语料详情 / Dataset metadata',ref('Dataset'))
    add('get','/datasets/{dataset_id}/excerpt','所选作者首章的正文摘录 / Opening excerpt for the selected author',
        obj(dict(scholar_id=STRING,document_title=STRING,unit_id=STRING,unit_title=STRING,
                 unit_offset=dict(type='integer',minimum=0),excerpt={'type':'string','maxLength':220},truncated=BOOL),
            ('scholar_id','document_title','unit_id','unit_title','unit_offset','excerpt','truncated')),
        params=[param('author','query',STRING,True)])
    add('get','/datasets/{dataset_id}/units','查找原章 / Find source chapters',obj({'total':INTEGER,'items':array(obj())}),
        params=[param('q','query',STRING),param('offset','query',dict(type='integer',minimum=0)),param('limit','query',dict(type='integer',minimum=1,maximum=100))])
    add('get','/datasets/{dataset_id}/units/{unit_id}','回取章级原文 / Retrieve an original chapter',obj({'unit_id':STRING,'text':STRING}))
    add('get','/runs','运行目录 / List runs',listing('Run'))
    add('post','/runs','启动切分或构题 / Queue a corpus or task run',ref('Run'),code=202,body=ref('RunRequest'),
        params=[param('Idempotency-Key','header',STRING)],example={'kind':'corpus','dataset_id':'','author':'','genre':'fiction','mode':'pools','prompt_language':'zh'})
    add('get','/runs/{run_id}','进度与错误 / Poll a run',ref('Run'))
    add('get','/runs/{run_id}/delivery','项目阶段与最终成果数量 / Project stage and delivery counts',ref('Delivery'))
    add('post','/runs/{run_id}/delivery/tasks','为全部入选篇幅开始或继续构题 / Start or find writing tasks for all selected passages',
        ref('Run'),code=202,body=EMPTY)
    add('post','/runs/{run_id}/delivery/prepare','核对成果文件并准备下载 / Verify and prepare the project ZIP',
        obj({'ready':BOOL},('ready',)),body=EMPTY)
    add('get','/runs/{run_id}/delivery/download','下载项目最终成果包 / Download the complete project',
        {'type':'string','format':'binary'},produces='application/zip')
    add('get','/runs/{run_id}/sampling','取样配额和预留统计 / Sampling budget and reserve',obj({'report':{'type':['object','null']}}))
    add('post','/runs/{run_id}/resume','恢复失败或中断的运行 / Resume a run',ref('Run'),code=202,body=EMPTY)
    add('get','/runs/{run_id}/jobs','待处理派单 / Pending review or writing jobs',listing('Job'))
    add('get','/runs/{run_id}/jobs/{job_id}','获取某条待审派单 / Retrieve one pending job',ref('Job'))
    add('get','/runs/{run_id}/jobs/{job_id}/passages','按送审顺序阅读候选篇幅全文 / Read full passages for a pending boundary review',
        obj({'items':array(obj(dict(candidate_id=STRING,text=STRING),('candidate_id','text')))},('items',)))
    add('get','/runs/{run_id}/jobs/{job_id}/source','在原章定位当前审核候选 / Locate an assigned corpus candidate in its chapter',
        obj(dict(unit_id=STRING,unit_title=STRING,text=STRING,source_spans=array(array(INTEGER))),
            ('unit_id','unit_title','text','source_spans')),params=[param('candidate_id','query',STRING,True)])
    add('post','/runs/{run_id}/jobs/{job_id}/claim','领取限时派单 / Claim a review lease',ref('Lease'),body=ref('Claim'),example={'owner':'reviewer','ttl_seconds':300})
    add('put','/runs/{run_id}/jobs/{job_id}','提交派单结果 / Submit a bound response',ref('Run'),body=ref('ReviewEnvelope'),params=[param('X-Review-Token','header',STRING)])
    add('post','/runs/{run_id}/jobs/{job_id}/execute','发送给已配置模型 / Execute one job at the configured endpoint',ref('Run'),
        body=obj({'connection_version':dict(type='string',description=(
            'Pass version from GET /model-connection to pin the recipient. A mismatch returns 409 model_connection_changed '
            'without sending the job. Omitting it uses the current connection.'))},strict=True),body_required=False)
    add('get','/runs/{run_id}/paragraph-questions','只读小说遮盖题面 / Read one masked fiction question',
        obj({'offset':INTEGER,'total':INTEGER,'items':array(obj({'masked_context':STRING},('masked_context',)))}),
        params=[param('sample_id','query',STRING),param('offset','query',dict(type='integer',minimum=0))])
    add('get','/runs/{run_id}/results/{kind}','分页检索产物 / Browse output',obj({'total':INTEGER,'items':array(ref('Result'))}),
        params=[param('q','query',STRING),param('decision','query',enum('unmarked','accept','flag','reject')),param('offset','query',dict(type='integer',minimum=0)),param('limit','query',dict(type='integer',minimum=1,maximum=100))])
    add('get','/runs/{run_id}/results/{kind}/{item_id}','单条产物与来源 / Inspect a result',ref('Result'))
    add('get','/runs/{run_id}/annotations','人工审阅记录 / List annotations',listing('Annotation'))
    add('put','/runs/{run_id}/annotations/{kind}/{item_id}','保存人工结论 / Save a human annotation',ref('Annotation'),body=ref('NoteInput'),example={'decision':'flag','note':''})
    add('get','/runs/{run_id}/download','下载全部成果或已保留材料 / Download all results or kept materials',{'type':'string','format':'binary'},
        produces='application/zip',params=[param('selection','query',dict(enum('all','accepted','training'),default='all'))])
    return {'openapi':'3.1.0','info':{'title':'APT-Bench Local Workbench','version':'1.0.0',
             'description':'Local single-user service. Run IDs are opaque. Results: passages, paragraphs, sentences, tasks, drafts. Review packets contain the authoritative per-stage response contract.'},
            'paths':paths,'components':{'schemas':SCHEMAS}}

