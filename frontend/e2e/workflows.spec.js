import { test, expect } from './runtime.js'
import { randomUUID, createHash } from 'node:crypto'
import { join } from 'node:path'
import { readFile,writeFile,unlink,access,readdir } from 'node:fs/promises'
import AxeBuilder from '@axe-core/playwright'

const id = () => randomUUID().replaceAll('-', '')
const hash = data => createHash('sha256').update(data).digest('hex')
const mean = values => values.reduce((sum,n)=>sum+n,0)/values.length

async function api(page,runtime,path,method='GET',data,expected=200,timeout) {
  const headers={Origin:runtime.web}
  if(method!=='GET'){
    const auth=await page.request.get(runtime.api+'/api/auth/me')
    if(auth.ok())headers['X-CSRF-Token']=(await auth.json()).csrf
  }
  const response=await page.request.fetch(runtime.api+path,{method,headers,...(timeout===undefined?{}:{timeout}),...(data===undefined?{}:{data})})
  expect(response.status(),`${method} ${path}: ${await response.text()}`).toBe(expected)
  return response
}
const get=async(page,runtime,path)=>(await api(page,runtime,path)).json()
async function post(page, runtime, path, data, expected=200){return (await api(page,runtime,path,'POST',data,expected)).json()}

async function capture(page,path,action,method='POST',status=200){
  const response=page.waitForResponse(r=>new URL(r.url()).pathname===path&&r.request().method()===method)
  await action();const value=await response
  expect(value.status(),`${method} ${path}: ${await value.text()}`).toBe(status)
  return value.json()
}

async function account(page,runtime,tag){
  const email=`${tag}-${id().slice(0,10)}@example.test`, password='PipelineX synthetic 15B!'
  await page.goto(runtime.web+'/register')
  await page.getByLabel('Your name').fill(tag)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button',{name:'Create account'}).click()
  await expect(page.getByRole('heading',{name:'My projects'})).toBeVisible()
  await expect(page.getByText('No saved projects yet.')).toBeVisible()
  const user=(await get(page,runtime,'/api/auth/me')).user
  await page.getByLabel('Project name').fill(tag+' project')
  const project=await capture(page,'/api/projects',()=>page.getByRole('button',{name:'Create project'}).click(),'POST',201)
  await expect(page.getByRole('heading',{name:tag+' project'})).toBeVisible()
  return {user,project:project.id,email,password}
}

async function upload(page,runtime,project,filename,task,inspect=async()=>{}){
  await page.getByRole('link',{name:'Start with a spreadsheet'}).click()
  const progress = page.getByRole('progressbar',{name:'Workspace setup progress'})
  await expect(progress).toHaveAttribute('aria-valuemin','1')
  await expect(progress).toHaveAttribute('aria-valuemax','3')
  await expect(progress).toHaveAttribute('aria-valuenow','1')
  await expect(progress).toHaveAttribute('aria-valuetext','Step 1 of 3')
  await inspect('Workspace setup')
  const goal=page.getByRole('radio',{name:task==='regression'?/Predict a number/:/Predict a category/})
  await goal.focus()
  await page.keyboard.press('Space')
  await expect(goal).toBeChecked()
  await page.getByRole('button',{name:'Continue'}).click()
  await expect(progress).toHaveAttribute('aria-valuenow','2')
  await expect(progress).toHaveAttribute('aria-valuetext','Step 2 of 3')
  await page.getByRole('radio',{name:/My data needs cleaning/}).check()
  await page.getByRole('button',{name:'Continue'}).click()
  await expect(progress).toHaveAttribute('aria-valuenow','3')
  await expect(progress).toHaveAttribute('aria-valuetext','Step 3 of 3')
  await page.getByRole('radio',{name:/Guide me automatically/}).check()
  await page.getByRole('button',{name:'Review choices'}).click()
  await expect(progress).toHaveAttribute('aria-valuenow','3')
  await expect(progress).toHaveAttribute('aria-valuetext','Setup complete')
  await page.getByRole('link',{name:'Upload your data'}).click()
  await inspect('Dataset upload')
  await page.getByLabel('Choose spreadsheet').setInputFiles(join(runtime.fixtureFolder,filename))
  const dataset=await capture(page,'/api/datasets',()=>page.getByRole('button',{name:'Upload and analyze'}).click(),'POST',201)
  await expect(page.getByRole('heading',{name:"Here's what we found."})).toBeVisible()
  const profile=await get(page,runtime,`/api/datasets/${dataset.id}/profile`)
  expect(profile.rows).toBe(64);expect(profile.column_count).toBe(4);expect(profile.missing_percent).toBe(0)
  expect(hash(await readFile(join(runtime.storage,dataset.id,'original')))).toBe(hash(await readFile(join(runtime.fixtureFolder,filename))))
  return dataset.id
}

async function realWorkflow(page,runtime,task,diagnostics,testInfo){
  diagnostics.allow(e=>e.status===401&&e.url.endsWith('/api/auth/me'))
  const classification=task==='classification'
  if(classification)await page.setViewportSize({width:390,height:844})
  const owner=await account(page,runtime,task)
  const layouts=[],accessibility=[]
  async function inspect(name){
    if(process.env.PIPELINEX_E2E_VERIFY!=='1')return
    const original=page.viewportSize()
    for(const width of [320,390,768,1024,1440]){
      await page.setViewportSize({width,height:900})
      const result=await page.evaluate(async()=>{
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
        const width=document.documentElement.clientWidth,scrollWidth=document.documentElement.scrollWidth
        const overflow=scrollWidth>width?[...document.querySelectorAll('main *')].filter(element=>{
          const rect=element.getBoundingClientRect()
          return rect.width&&rect.right>width&&!element.closest('.data-table,.eda-heat,.pipeline-flow')
        }).slice(0,12).map(element=>({tag:element.tagName,className:element.getAttribute('class'),right:element.getBoundingClientRect().right})):undefined
        return {width,scrollWidth,overflow}
      })
      layouts.push({name,...result})
    }
    await page.setViewportSize(original)
    if(['Data overview','Evaluation','Prediction results'].includes(name))await page.screenshot({path:testInfo.outputPath(name.toLowerCase().replaceAll(' ','-')+'.png')})
    const audit=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']).analyze()
    accessibility.push({name,width:original.width,passes:audit.passes.length,incomplete:audit.incomplete.map(issue=>issue.id),violations:audit.violations.map(({id,impact,nodes})=>({id,impact,nodes:nodes.map(node=>({target:node.target,summary:node.failureSummary}))}))})
  }
  await inspect('Project dashboard')
  const dataset=await upload(page,runtime,owner.project,task+'.csv',task,inspect)
  await inspect('Data overview')
  const root=`/api/datasets/${dataset}`, workspace=`/workspace/data/${dataset}`
  const original=(await get(page,runtime,root+'/versions')).active
  let version=original
  if(!classification){
    await page.getByRole('link',{name:'Improve your data'}).click()
    await page.getByLabel('Add a custom improvement').selectOption('rename')
    await inspect('Cleaning controls')
    await page.locator('.clean-operation select').nth(1).selectOption('segment')
    await page.getByLabel('New column name').fill('segment_label')
    await page.getByRole('button',{name:'Preview changes'}).click()
    await page.getByRole('checkbox',{name:'I approve this preview.'}).check()
    const changed=await capture(page,root+'/cleaning/apply',()=>page.getByRole('button',{name:'Apply approved changes'}).click(),'POST',201)
    expect(changed.parent).toBe(original); version=changed.id;expect(version).not.toBe(original)
    await expect(page.getByRole('heading',{name:'Your data has been improved.'})).toBeVisible()
    const versions=await get(page,runtime,root+'/versions');expect(versions.active).toBe(version)
    await page.getByRole('link',{name:'Explore improved data'}).click()
  }else await page.getByRole('link',{name:'Explore your data'}).click()
  await expect(page.getByRole('heading',{name:'What stands out'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Recommended charts'})).toBeVisible()
  await inspect('Exploration charts')
  await page.getByRole('link',{name:'Prepare for predictions'}).click()
  await page.getByLabel('What do you want to predict?').selectOption('answer')
  await page.getByLabel('What kind of answer do you expect?').selectOption(task)
  await page.getByRole('checkbox',{name:'I confirm the answer column and prediction type.'}).check()
  if(version!==original)await page.getByLabel('Preparation mode').selectOption('custom')
  await page.getByRole('checkbox',{name:'x',exact:true}).check()
  await page.getByRole('checkbox',{name:'z',exact:true}).check()
  await page.getByRole('checkbox',{name:classification?'region':'segment_label',exact:true}).uncheck()
  if(classification)await page.getByLabel('Keep answer proportions similar').selectOption('yes')
  const scope=root+'/versions/'+version
  const prep=await capture(page,scope+'/preprocessing',()=>page.getByRole('button',{name:'Create preparation preview'}).click(),'POST',201)
  expect(prep.split.train_rows+prep.split.test_rows).toBe(64)
  await expect(page.getByRole('heading',{name:'Your preparation preview'})).toBeVisible()
  await inspect('Preparation preview')
  await page.getByRole('link',{name:'Engineer inputs'}).click()
  await page.getByRole('button',{name:'Add transformation'}).click()
  const transformation=page.locator('.clean-operation')
  await transformation.locator('select').nth(0).selectOption('log')
  await transformation.locator('select').nth(1).selectOption('z')
  await page.getByRole('checkbox',{name:'I approve this plan for the preview.'}).check()
  const feature=await capture(page,scope+'/features',()=>page.getByRole('button',{name:'Create feature preview'}).click(),'POST',201)
  expect(feature.final_count).toBeGreaterThanOrEqual(2)
  expect(feature.split.train_rows).toBe(prep.split.train_rows)
  await inspect('Feature preview')
  await page.getByRole('link',{name:'Build a model'}).click()
  await page.getByRole('button',{name:'Train and compare models'}).click()
  await expect(page.getByRole('heading',{name:'Model comparison',exact:true})).toBeVisible({timeout:60_000})
  await inspect('Model comparison')
  const models=await get(page,runtime,scope+'/automl');expect(models).toHaveLength(1)
  const baseline=await get(page,runtime,scope+'/automl/'+models[0].id)
  expect(baseline.artifact_ready).toBe(true)
  for(const item of baseline.candidates.filter(c=>c.status==='complete')){
    expect(item.mean).toBeCloseTo(mean(item.fold_scores),9)
  }
  await page.getByRole('link',{name:'Optimize model'}).click()
  await page.getByLabel('Candidate model').selectOption('linear')
  await page.getByRole('button',{name:'Run optimization'}).click()
  await expect(page.getByRole('heading',{name:'Optimization results'})).toBeVisible({timeout:140_000})
  await inspect('Optimization')
  const optimizationPath=scope+'/automl/'+baseline.id+'/optimization'
  const optimizedList=await get(page,runtime,optimizationPath);expect(optimizedList).toHaveLength(1)
  const optimized=await get(page,runtime,optimizationPath+'/'+optimizedList[0].id)
  expect(optimized.artifact_ready).toBe(true)
  expect(optimized.folds).toEqual(baseline.folds)
  await page.getByRole('link',{name:'Evaluate model'}).click()
  await expect(page.getByRole('button',{name:'Evaluate held-out records'})).toBeDisabled()
  if(classification)await page.getByLabel('Positive class').selectOption({label:'high'})
  await page.getByRole('checkbox',{name:'I confirm this is my final model for this evaluation.'}).check()
  await page.getByRole('button',{name:'Evaluate held-out records'}).click()
  await expect(page.getByRole('heading',{name:'Held-out results'})).toBeVisible({timeout:60_000})
  await inspect('Evaluation')
  const evaluations=await get(page,runtime,scope+'/evaluations');expect(evaluations).toHaveLength(1)
  const evaluation=await get(page,runtime,scope+'/evaluations/'+evaluations[0].id)
  expect(evaluation.exploratory).toBe(false)
  const held=(await get(page,runtime,scope+'/evaluations/'+evaluation.id+'/predictions?limit=100')).rows
  expect(held).toHaveLength(prep.split.test_rows)
  if(classification){
    const classes=[...new Set(held.map(r=>r.actual))];expect(classes).toHaveLength(2)
    expect(evaluation.metrics.balanced_accuracy).toBeCloseTo(mean(classes.map(c=>mean(held.filter(r=>r.actual===c).map(r=>Number(r.predicted===c))))),9)
  }else expect(evaluation.metrics.mae).toBeCloseTo(mean(held.map(r=>Math.abs(r.actual-r.predicted))),9)
  await page.getByRole('link',{name:'Understand this model using training records'}).click()
  if(classification)await page.getByLabel('Answer category').selectOption({label:'high'})
  await page.getByRole('button',{name:'Generate explanation'}).click()
  await expect(page.getByRole('heading',{name:'Average contribution size'})).toBeVisible({timeout:60_000})
  await inspect('SHAP')
  let explanations=await get(page,runtime,scope+'/explanations')
  const global=await get(page,runtime,scope+'/explanations/'+explanations[0].id)
  expect(global.selection.reference_records.every(record=>!held.some(row=>row.record===record))).toBe(true)
  expect(global.max_additivity_error).toBeLessThan(1e-5)
  await page.getByLabel('Explanation type').selectOption('local')
  await page.getByLabel('Original training record').selectOption(String(global.selection.reference_records[0]))
  await page.getByRole('button',{name:'Generate explanation'}).click()
  await expect.poll(async()=> (await get(page,runtime,scope+'/explanations')).length,{timeout:60_000}).toBe(2)
  explanations=await get(page,runtime,scope+'/explanations')
  const local=await get(page,runtime,scope+'/explanations/'+explanations.find(r=>r.scope==='local').id)
  expect(local.reconstructed).toBeCloseTo(local.model_output,6)
  const selection={auto_id:baseline.id,optimization_id:optimized.id}
  const query=new URLSearchParams({auto:baseline.id,opt:optimized.id})
  await page.goto(runtime.web+workspace+'/versions/'+version+'/predictions?'+query)
  await page.getByLabel(/^x(?: \(optional\))?$/).fill('50')
  await page.getByLabel(/^z(?: \(optional\))?$/).fill('2')
  await page.getByRole('button',{name:'Make prediction'}).click()
  await expect(page.getByRole('heading',{name:'Prediction results'})).toBeVisible({timeout:60_000})
  await inspect('Prediction results')
  const singleList=await get(page,runtime,scope+'/predictions');expect(singleList).toHaveLength(1)
  const singleRows=(await get(page,runtime,scope+'/predictions/'+singleList[0].id+'/preview')).rows
  const single=singleRows[0]
  if(classification){expect(single.prediction).toBe('high');expect(single.probabilities.reduce((a,b)=>a+b,0)).toBeCloseTo(1,8)}
  else expect(single.prediction).toBeCloseTo(159, -1)
  await page.getByRole('button',{name:'Multiple records'}).click()
  await page.getByLabel('Choose prediction CSV').setInputFiles({name:'batch.csv',mimeType:'text/csv',buffer:Buffer.from('x,z\n50,2\n10,1\n')})
  await page.getByRole('button',{name:'Preview batch'}).click()
  await page.getByRole('checkbox',{name:'Approve these exact inputs'}).check()
  await page.getByRole('button',{name:'Run batch prediction'}).click()
  await expect.poll(async()=> (await get(page,runtime,scope+'/predictions')).length,{timeout:60_000}).toBe(2)
  const batch=(await get(page,runtime,scope+'/predictions')).find(r=>r.id!==singleList[0].id)
  const batchRows=(await get(page,runtime,scope+'/predictions/'+batch.id+'/preview')).rows
  expect(batchRows).toHaveLength(2);expect(batchRows[0].prediction).toEqual(single.prediction)
  if(classification)expect(batchRows.map(row=>row.prediction)).toEqual(['high','low'])
  const csv=await api(page,runtime,scope+'/predictions/'+batch.id+'/download');expect((await csv.text())).toContain('Prediction')
  await page.goto(runtime.web+workspace+'/versions/'+version+'/exports?'+query)
  await page.getByRole('checkbox',{name:'Export this exact fitted model'}).check()
  await page.getByRole('button',{name:'Generate model export'}).click()
  await expect(page.getByRole('heading',{name:'Your export is ready'})).toBeVisible({timeout:60_000})
  await inspect('Export')
  const exports=await get(page,runtime,scope+'/exports');expect(exports).toHaveLength(1)
  const exported=await get(page,runtime,scope+'/exports/'+exports[0].id);expect(exported.reload_verified).toBe(true)
  expect(exported.selection.artifact).toBe(evaluation.selected.artifact)
  const zip=await api(page,runtime,scope+'/exports/'+exported.id+'/download');expect((await zip.body()).length).toBeGreaterThan(0)
  const reference=await runtime.pythonRun(`import sys,json,zipfile,joblib,io,pandas as pd,hashlib\nfrom pathlib import Path\nroot=Path(sys.argv[1]); archive=root/'exports'/(sys.argv[2]+'.zip')\nwith zipfile.ZipFile(archive) as z: payload=z.read('model.joblib'); schema=json.loads(z.read('input-schema.json')); manifest=json.loads(z.read('manifest.json'))\nmodel=joblib.load(io.BytesIO(payload)); frame=pd.DataFrame({'x':[50,10],'z':[2,1]}); out={'checksum':hashlib.sha256(payload).hexdigest(),'prediction':model.predict(frame).tolist(),'schema_classes':schema['classes'],'manifest_classes':manifest['classes']}\nif hasattr(model,'predict_proba'): out['probabilities']=model.predict_proba(frame).tolist(); out['classes']=model.classes_.tolist()\nprint(json.dumps(out))`,[join(runtime.storage,dataset),exported.id])
  const expected=JSON.parse(reference.stdout);expect(expected.checksum).toBe(exported.selection.artifact)
  for(const [i,row] of batchRows.entries()){
    if(classification){
      // The fitted estimator returns typed category keys; the API also provides a readable label.
      expect(expected.classes).toEqual(expected.schema_classes.map(value=>value.key))
      expect(expected.classes).toEqual(expected.manifest_classes)
      expect(batch.classes).toEqual(expected.schema_classes)
      expect(row.class_key).toBe(expected.prediction[i])
      const [kind,label]=JSON.parse(expected.prediction[i])
      expect(kind).toBe('str');expect(row.prediction).toBe(label)
      expect(row.prediction).toBe(expected.schema_classes.find(value=>value.key===row.class_key).label)
      for(const [j,p] of row.probabilities.entries())expect(p).toBeCloseTo(expected.probabilities[i][j],8)
    }
    else expect(row.prediction).toBeCloseTo(expected.prediction[i],8)
  }
  await page.goto(runtime.web+'/projects/'+owner.project+'/experiments')
  await expect(page.getByRole('heading',{name:'Experiment history'})).toBeVisible()
  const experiments=await get(page,runtime,`/api/projects/${owner.project}/experiments`)
  expect(experiments.some(item=>item.artifact_id===exported.id)).toBe(true)
  await page.getByRole('link',{name:'Model comparison',exact:true}).first().click()
  await expect(page.getByRole('heading',{name:'Experiment details'})).toBeVisible()
  await page.goto(runtime.web+'/projects/'+owner.project+'/assistant?dataset='+dataset+'&version='+version)
  await page.getByRole('button',{name:'New conversation'}).click()
  await page.getByRole('button',{name:'Which model led the comparison?'}).click()
  await expect(page.getByText('Local evidence guidance',{exact:true})).toBeVisible()
  await inspect('Assistant evidence')
  const conversations=await get(page,runtime,`/api/projects/${owner.project}/assistant/conversations`)
  const thread=await get(page,runtime,`/api/assistant/conversations/${conversations[0].id}`)
  expect(thread.messages).toHaveLength(1)
  const evidence=thread.messages[0].answer.evidence
  expect(evidence.some(fact=>fact.value===baseline.candidates.find(c=>c.id===baseline.leader).mean)).toBe(true)
  await page.reload();await page.getByText('Conversation history',{exact:true}).click()
  await page.getByRole('button',{name:new RegExp(task+'\\.csv ·')}).click()
  await expect(page.getByText('Local evidence guidance',{exact:true})).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true)
  expect(hash(await readFile(join(runtime.storage,dataset,'original')))).toBe(hash(await readFile(join(runtime.fixtureFolder,task+'.csv'))))
  await testInfo.attach('verified-numerical-results',{body:JSON.stringify({task,split:prep.split,baseline:baseline.candidates,optimized:optimized.optimized_score,evaluation:evaluation.metrics,shap:[global.max_additivity_error,local.max_additivity_error],predictions:batchRows,artifact:expected.checksum},null,2),contentType:'application/json'})
  if(layouts.length){
    await writeFile(testInfo.outputPath('responsive-layouts.json'),JSON.stringify(layouts,null,2))
    await writeFile(testInfo.outputPath('accessibility-audits.json'),JSON.stringify(accessibility,null,2))
    await testInfo.attach('responsive-layouts',{body:JSON.stringify(layouts,null,2),contentType:'application/json'})
    await testInfo.attach('accessibility-audits',{body:JSON.stringify(accessibility,null,2),contentType:'application/json'})
    expect(layouts.filter(row=>row.scrollWidth>row.width),'unintended workflow page overflow').toEqual([])
    expect(accessibility.flatMap(row=>row.violations),'WCAG-tagged workflow accessibility findings').toEqual([])
  }
  await page.goto(runtime.web+'/account');await page.getByRole('button',{name:'Sign out'}).click()
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible()
  await page.getByLabel('Email').fill(owner.email);await page.getByLabel('Password').fill(owner.password);await page.getByRole('button',{name:'Sign in'}).click()
  await expect(page.getByRole('heading',{name:'My projects'})).toBeVisible()
  return {owner,dataset,version,baseline,optimized,evaluation,exported,conversation:conversations[0].id}
}

test('regression workflow on desktop and independent account denial',async({page,browser,runtime,diagnostics},testInfo)=>{
  const saved=await realWorkflow(page,runtime,'regression',diagnostics,testInfo)
  const other=await browser.newContext()
  try {
    const rival=await other.newPage();await account(rival,runtime,'separate-account')
    const scope=`/api/datasets/${saved.dataset}/versions/${saved.version}`
    const jobs=await get(page,runtime,'/api/projects/'+saved.owner.project+'/jobs')
    const experiments=await get(page,runtime,'/api/projects/'+saved.owner.project+'/experiments')
    for(const path of [`/api/projects/${saved.owner.project}`,`/api/datasets/${saved.dataset}`,scope+'/automl/'+saved.baseline.id,
      scope+'/evaluations/'+saved.evaluation.id,scope+'/exports/'+saved.exported.id+'/download',
      `/api/projects/${saved.owner.project}/experiments/${experiments[0].id}`,'/api/jobs/'+jobs[0].id,'/api/jobs/'+jobs[0].id+'/result',
      '/api/assistant/conversations/'+saved.conversation])await api(rival,runtime,path,'GET',undefined,404)
    await api(rival,runtime,'/api/jobs/'+jobs[0].id+'/cancel','POST',undefined,404)
    await api(rival,runtime,'/api/projects/'+saved.owner.project,'DELETE',{confirmed:true},404)
    const noCsrf=await rival.request.post(runtime.api+'/api/projects',{data:{name:'Forbidden'},headers:{Origin:runtime.web}});expect(noCsrf.status()).toBe(403)
    const anonymous=await browser.newContext();try{expect((await anonymous.request.get(runtime.api+'/api/projects')).status()).toBe(401)}finally{await anonymous.close()}
  }finally{await other.close()}
})

test('classification workflow on mobile',async({page,runtime,diagnostics},testInfo)=>{
  await realWorkflow(page,runtime,'classification',diagnostics,testInfo)
})

async function uploadAPI(page,runtime,project,filename,expected=201){
  const auth=(await get(page,runtime,'/api/auth/me')).csrf
  const response=await page.request.post(runtime.api+'/api/datasets?project_id='+project,{headers:{Origin:runtime.web,'X-CSRF-Token':auth},multipart:{file:{name:filename,mimeType:'application/octet-stream',buffer:await readFile(join(runtime.fixtureFolder,filename))}}})
  expect(response.status(),`${filename}: ${await response.text()}`).toBe(expected)
  if(response.ok())return response.json()
}

test('real dataset edge cases and grouped partition boundaries',async({page,runtime,diagnostics},testInfo)=>{
  diagnostics.allow(e=>e.status===401&&e.url.endsWith('/api/auth/me'))
  const {project}=await account(page,runtime,'edge-cases')
  for(const [filename,status] of [['empty.csv',422],['ragged.csv',422],['malformed.xlsx',422],['unsupported.txt',415],['too-wide.csv',413]])await uploadAPI(page,runtime,project,filename,status)
  const datasets={}
  for(const [filename,rows,columns] of [['mixed-problems.csv',8,7],['duplicates-groups.csv',64,4],['missing-target.csv',16,2],['high-cardinality.csv',120,3],['wide.csv',120,150],['large-profile.csv',100000,10],['large-model.csv',10000,50],['leakage-proxies.csv',64,4]]){
    const item=await uploadAPI(page,runtime,project,filename);datasets[filename]=item.id
    expect(item.rows).toBe(rows);expect(item.column_count).toBe(columns)
    const profile=await (await api(page,runtime,`/api/datasets/${item.id}/profile`,'POST',{goal:'understand'},200,rows>=10000?45000:undefined)).json()
    expect(profile.rows).toBe(rows)
    if(filename==='mixed-problems.csv'){expect(profile.repeated_rows).toBe(2);expect(profile.missing_percent).toBeCloseTo(12/56*100,2)}
    expect(hash(await readFile(join(runtime.storage,item.id,'original')))).toBe(hash(await readFile(join(runtime.fixtureFolder,filename))))
  }
  const workbook=await uploadAPI(page,runtime,project,'multi-sheet.xlsx');expect(workbook.sheets).toEqual(['Numbers','Labels'])
  for(const sheet of workbook.sheets){const profile=await post(page,runtime,`/api/datasets/${workbook.id}/profile`,{sheet,goal:'understand'});expect(profile.rows).toBe(16);expect(profile.dataset.sheet).toBe(sheet)}
  const groups=datasets['duplicates-groups.csv'], version=(await get(page,runtime,`/api/datasets/${groups}/versions`)).active
  const scope=`/api/datasets/${groups}/versions/${version}`
  const preparation=await post(page,runtime,scope+'/preprocessing',{task:'regression',target:'answer',confirmed:true,group_column:'group',features:[{column:'x'},{column:'z'}]},201)
  const partition=JSON.parse(await readFile(join(runtime.storage,groups,'preprocessing',preparation.id,'partition.json'),'utf8'))
  const group=(index)=>Math.floor(index/2)
  expect(partition.train_indices.every(i=>!partition.test_indices.some(j=>group(i)===group(j)))).toBe(true)
  const missing=datasets['missing-target.csv'], missingVersion=(await get(page,runtime,`/api/datasets/${missing}/versions`)).active
  await api(page,runtime,`/api/datasets/${missing}/versions/${missingVersion}/preprocessing`,'POST',{task:'regression',target:'answer',confirmed:true,features:[{column:'x'}]},422)
  await api(page,runtime,scope+'/features','POST',{preparation_id:preparation.id,approved:true,selection:{method:'f',count:2000}},422)
  const proxy=datasets['leakage-proxies.csv'], proxyVersion=(await get(page,runtime,`/api/datasets/${proxy}/versions`)).active
  const proxyScope=`/api/datasets/${proxy}/versions/${proxyVersion}`
  const proxyPrep=await post(page,runtime,proxyScope+'/preprocessing',{task:'regression',target:'answer',confirmed:true,features:[{column:'quantity'},{column:'unit_price'}]},201)
  const rejected=await api(page,runtime,proxyScope+'/features','POST',{preparation_id:proxyPrep.id,approved:true,transformations:[{method:'multiply',column:'quantity',other:'unit_price'}]},422)
  expect(await rejected.text()).toContain('matches the answer')
  await testInfo.attach('fixture-dataset-identities',{body:JSON.stringify(datasets),contentType:'application/json'})
})

test('live job cancellation, retry, transport interruption and restart',async({page,runtime,diagnostics},testInfo)=>{
  test.setTimeout(240_000)
  diagnostics.allow(e=>e.status===401&&e.url.endsWith('/api/auth/me'))
  const {project}=await account(page,runtime,'runtime-recovery')
  const item=await uploadAPI(page,runtime,project,'regression.csv'),dataset=item.id
  const root='/api/datasets/'+dataset, version=(await get(page,runtime,root+'/versions')).active,scope=root+'/versions/'+version
  const prep=await post(page,runtime,scope+'/preprocessing',{target:'answer',task:'regression',confirmed:true,features:[{column:'x',scaling:'standard'},{column:'z'}]},201)
  const request=(settings)=>({dataset_id:dataset,version_id:version,approved:true,request_id:id(),operation:{kind:'automl',settings:{preparation_id:prep.id,folds:3,...settings}}})
  const jobPath='/api/jobs', state=async key=>(await get(page,runtime,jobPath+'/'+key)).status
  const marker=name=>join(runtime.control,name)
  const waitEntered=()=>expect.poll(async()=>{try{await access(marker('fit-entered'));return true}catch{return false}},{timeout:20_000}).toBe(true)
  const hold=async()=>{await unlink(marker('fit-entered')).catch(()=>{});await writeFile(marker('hold-fit'),'hold')}
  const release=()=>unlink(marker('hold-fit'))
  const jobBody=request({candidates:['linear']})
  await hold()
  const running=await post(page,runtime,jobPath,jobBody,202);await waitEntered()
  const repeated=await post(page,runtime,jobPath,jobBody,202);expect(repeated.id).toBe(running.id)
  const queued=await post(page,runtime,jobPath,request({candidates:['dummy']}),202)
  expect(queued.status).toBe('queued')
  await page.goto(runtime.web+'/projects/'+project+'/activity')
  await expect(page.getByText('In progress',{exact:true})).toBeVisible()
  expect((await post(page,runtime,jobPath+'/'+queued.id+'/cancel',{})).status).toBe('cancelled')
  expect((await post(page,runtime,jobPath+'/'+running.id+'/cancel',{})).status).toBe('cancel_requested')
  await page.reload();await expect(page.getByText('Stopping when safe',{exact:true})).toBeVisible()
  await release();await expect.poll(()=>state(running.id),{timeout:30_000}).toBe('succeeded')
  expect((await get(page,runtime,scope+'/automl')).length).toBe(1)
  await writeFile(marker('fail-before'),'fail')
  const failed=await post(page,runtime,jobPath,request({candidates:['forest']}),202)
  await expect.poll(()=>state(failed.id)).toBe('failed')
  expect((await get(page,runtime,jobPath+'/'+failed.id)).retryable).toBe(true)
  await post(page,runtime,jobPath+'/'+failed.id+'/retry',{approved:true})
  await expect.poll(()=>state(failed.id),{timeout:45_000}).toBe('succeeded')
  const pausedDefinition=await post(page,runtime,root+'/pipelines',{name:'Paused synthetic workflow',version_id:version,nodes:[{id:'source',stage:'source'},{id:'profile',stage:'profile'}],edges:[{source:'source',target:'profile'}]},201)
  const preview=await post(page,runtime,root+'/pipelines/'+pausedDefinition.id+'/validate',{revision:1})
  const workflow=await post(page,runtime,root+'/pipelines/'+pausedDefinition.id+'/runs',{revision:1,preview_identity:preview.identity,authorize_fitting:false,request_id:id()},201)
  const paused=await post(page,runtime,jobPath,{dataset_id:dataset,version_id:version,approved:true,request_id:id(),operation:{kind:'workflow',pipeline_id:pausedDefinition.id,run_id:workflow.id,pause_after_stage:true}},202)
  await expect.poll(()=>state(paused.id)).toBe('awaiting_approval');expect((await post(page,runtime,jobPath+'/'+paused.id+'/cancel',{})).status).toBe('cancelled')
  if(process.env.PIPELINEX_E2E_VERIFY==='1'){
    await page.goto(runtime.web+`/workspace/data/${dataset}/pipelines?pipeline=${pausedDefinition.id}&result=${workflow.id}`)
    await expect(page.getByRole('heading',{name:'Build your workflow.'})).toBeVisible()
    await expect(page.getByRole('region',{name:'Visual workflow'})).toBeVisible()
    const original=page.viewportSize(),layouts=[]
    for(const width of [320,390,768,1024,1440]){
      await page.setViewportSize({width,height:900})
      layouts.push(await page.evaluate(()=>({width:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth})))
    }
    await page.setViewportSize(original)
    await writeFile(testInfo.outputPath('workflow-canvas-layouts.json'),JSON.stringify(layouts,null,2))
    await testInfo.attach('workflow-canvas-layouts',{body:JSON.stringify(layouts,null,2),contentType:'application/json'})
    expect(layouts.filter(row=>row.scrollWidth>row.width)).toEqual([])
  }

  // Lose actual HTTP responses after the server has accepted/completed real work.
  await page.goto(runtime.web+`/workspace/data/${dataset}/versions/${version}/automl?preparation=${prep.id}`)
  const submitURL=runtime.api+jobPath
  diagnostics.allow(e=>e.kind==='network'&&e.url.startsWith(submitURL)&&e.error==='net::ERR_FAILED')
  diagnostics.allow(e=>e.kind==='console'&&e.message.includes('net::ERR_FAILED'))
  let accepted
  const loseSubmission=async route=>{if(route.request().method()!=='POST')return route.continue();const response=await route.fetch();accepted=(await response.json()).id;await route.abort('failed')}
  await page.route(submitURL,loseSubmission)
  await page.getByRole('button',{name:'Train and compare models'}).click()
  await expect(page.getByRole('alert')).toContainText('workspace could not be reached',{timeout:15_000})
  await page.unroute(submitURL,loseSubmission)
  expect(accepted).toBeTruthy();await expect.poll(()=>state(accepted),{timeout:60_000}).toBe('succeeded')
  const resultURL=runtime.api+jobPath+'/'+accepted+'/result'
  const loseResult=async route=>{const response=await route.fetch();expect(response.ok()).toBe(true);await route.abort('failed')}
  await page.route(resultURL,loseResult)
  await page.getByRole('button',{name:'Train and compare models'}).click()
  await expect(page.getByRole('alert')).toContainText('workspace could not be reached',{timeout:15_000})
  await page.unroute(resultURL,loseResult)
  await page.getByRole('button',{name:'Train and compare models'}).click()
  await expect(page.getByRole('heading',{name:'Model comparison',exact:true})).toBeVisible({timeout:60_000})
  const afterRetry=await get(page,runtime,scope+'/automl');expect(afterRetry).toHaveLength(3)
  expect((await get(page,runtime,jobPath+'/'+accepted)).attempt_count).toBe(1)
  const originalArtifacts=await readdir(join(runtime.storage,dataset,'automl'))
  await hold()
  const interrupted=await post(page,runtime,jobPath,request({candidates:['linear'],folds:4}),202);await waitEntered()
  const restartStart=diagnostics.events.length
  await runtime.restart();await release()
  const restartEvents=diagnostics.events.slice(restartStart)
  diagnostics.allow(e=>restartEvents.includes(e)&&((e.kind==='network'&&e.method==='GET'&&e.url===submitURL&&e.error==='net::ERR_CONNECTION_REFUSED')||(e.kind==='console'&&e.message.includes('net::ERR_CONNECTION_REFUSED'))))
  await expect.poll(()=>state(interrupted.id),{timeout:20_000}).toBe('interrupted')
  await api(page,runtime,jobPath+'/'+interrupted.id+'/retry','POST',{approved:true},409)
  expect((await readdir(join(runtime.storage,dataset,'automl'))).sort()).toEqual(originalArtifacts.sort())
  expect((await get(page,runtime,jobPath+'/'+accepted+'/result')).artifact_ready).toBe(true)
  await testInfo.attach('job-recovery-evidence',{body:JSON.stringify({running:await get(page,runtime,jobPath+'/'+running.id),queued:await get(page,runtime,jobPath+'/'+queued.id),failed:await get(page,runtime,jobPath+'/'+failed.id),paused:await get(page,runtime,jobPath+'/'+paused.id),accepted:await get(page,runtime,jobPath+'/'+accepted),interrupted:await get(page,runtime,jobPath+'/'+interrupted.id),models:afterRetry.length},null,2),contentType:'application/json'})
})
