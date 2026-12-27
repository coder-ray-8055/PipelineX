import { test as base, expect } from '@playwright/test'
import { spawn, execFile } from 'node:child_process'
import { createServer, connect } from 'node:net'
import { once } from 'node:events'
import { promisify } from 'node:util'
import { createWriteStream } from 'node:fs'
import { mkdir, mkdtemp, rm, realpath, writeFile } from 'node:fs/promises'
import { resolve, join, relative, isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createHash } from 'node:crypto'

const root = fileURLToPath(new URL('../../', import.meta.url))
const python = process.env.PIPELINEX_E2E_PYTHON || join(root, 'backend', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const mongod = process.env.PIPELINEX_E2E_MONGOD || (process.platform === 'win32' ? 'C:/Program Files/MongoDB/Server/8.2/bin/mongod.exe' : 'mongod')
const run = promisify(execFile)

async function port() {
  const socket = createServer(); socket.listen(0, '127.0.0.1'); await once(socket, 'listening')
  const number = socket.address().port; await new Promise(resolve => socket.close(resolve)); return number
}

function tcpReady(number) {
  return new Promise(resolve => {
    const socket = connect({host:'127.0.0.1',port:number}); socket.setTimeout(500)
    socket.once('connect', () => { socket.destroy(); resolve(true) })
    socket.once('error', () => { socket.destroy(); resolve(false) })
    socket.once('timeout', () => { socket.destroy(); resolve(false) })
  })
}

async function stop(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return
  const done = once(child, 'exit'); child.kill(); await done
}

async function readiness(url) {
  try { return (await fetch(url, {signal:AbortSignal.timeout(1000)})).ok } catch { return false }
}

export const test = base.extend({
  runtime: [async ({}, use) => {
    const parent = join(root,'storage','datasets','phase15a-baseline')
    await mkdir(parent,{recursive:true})
    const folder = await mkdtemp(join(parent,'e2e-'))
    const fixtureFolder = join(folder,'fixtures'), dbPath = join(folder,'mongo'), storage = join(folder,'private'), control=join(folder,'control')
    await mkdir(dbPath); await mkdir(storage); await mkdir(control)
    const [mongoPort,apiPort,webPort] = [await port(),await port(),await port()]
    const api = `http://127.0.0.1:${apiPort}`, web = `http://127.0.0.1:${webPort}`
    const database = 'pipelinex_15b_'+apiPort
    const environment={...process.env,PIPELINEX_MONGO_URI:`mongodb://127.0.0.1:${mongoPort}/?replicaSet=pipelinex15b`,PIPELINEX_DATABASE:database,
      DATASET_STORAGE:storage,BACKEND_CORS_ORIGINS:web,PIPELINEX_LOCAL_HTTP:'1',ASSISTANT_EXTERNAL_ENABLED:'false',ASSISTANT_API_KEY:'',VITE_API_BASE_URL:api,PIPELINEX_E2E_CONTROL:control}
    const children=[], outputs=[]
    function start(command,args,cwd,label) {
      const output=createWriteStream(join(folder,label+'.log'),{flags:'a'});outputs.push(output)
      const child=spawn(command,args,{cwd,env:environment,windowsHide:true,stdio:['ignore','pipe','pipe']});children.push(child)
      child.stdout.pipe(output,{end:false});child.stderr.pipe(output,{end:false});child.on('error',error=>output.write(String(error)))
      return child
    }
    let backend
    async function startApi(){
      backend=start(python,['-m','uvicorn','scripts.e2e_test_runtime:app','--host','127.0.0.1','--port',String(apiPort)],root,'api')
      await expect.poll(()=>readiness(api+'/api/health'),{timeout:process.env.PIPELINEX_E2E_PRODUCTION==='1'?90_000:45_000,message:'real API readiness'}).toBe(true)
      await expect.poll(()=>readiness(api+'/readyz'),{timeout:10_000,message:'dispatcher, database and private storage readiness'}).toBe(true)
    }
    try {
      await run(python,[join(root,'scripts','generate_verification_fixtures.py'),fixtureFolder],{cwd:root,env:environment})
      start(mongod,['--dbpath',dbPath,'--replSet','pipelinex15b','--bind_ip','127.0.0.1','--port',String(mongoPort)],root,'mongo')
      await expect.poll(()=>tcpReady(mongoPort),{timeout:30_000}).toBe(true)
      await run(python,['-c',`from pymongo import MongoClient; c=MongoClient('mongodb://127.0.0.1:${mongoPort}/?directConnection=true',serverSelectionTimeoutMS=8000); c.admin.command('replSetInitiate',{'_id':'pipelinex15b','members':[{'_id':0,'host':'127.0.0.1:${mongoPort}'}]})`],{cwd:root,env:environment})
      await expect.poll(async()=>{try{await run(python,['-c',`from pymongo import MongoClient; assert MongoClient('${environment.PIPELINEX_MONGO_URI}',serverSelectionTimeoutMS=1500).admin.command('hello')['isWritablePrimary']`],{cwd:root,env:environment});return true}catch{return false}},{timeout:30_000}).toBe(true)
      await startApi()
      const frontend=join(root,'frontend')
      const vite=join(frontend,'node_modules','vite','bin','vite.js')
      const production=process.env.PIPELINEX_E2E_PRODUCTION==='1'
      const build=join(folder,'production')
      if(production)await run(process.execPath,[vite,'build','--outDir',build],{cwd:frontend,env:environment})
      // Each harness owns a unique port and build directory; it may coexist with another test preview.
      start(process.execPath,[vite,...(production?['preview','--outDir',build,'--bypass-lock']:[]),'--host','127.0.0.1','--port',String(webPort),'--strictPort'],frontend,'vite')
      await expect.poll(()=>readiness(web),{timeout:30_000}).toBe(true)
      await use({api,web,folder,fixtureFolder,storage,control,environment,python,production,build,
        restart:async()=>{await stop(backend);await startApi()},
        pythonRun:(code,args=[])=>run(python,['-c',code,...args],{cwd:root,env:environment})})
    } finally {
      for(const child of children.reverse())await stop(child)
      for(const stream of outputs)stream.end()
      // Only delete the two newly created isolated runtime directories. Retain logs and fixtures for evidence.
      const basePath=await realpath(folder)
      for(const target of [dbPath,storage]){
        const actual=await realpath(target);const rel=relative(basePath,actual)
        if(!rel||rel.startsWith('..')||isAbsolute(rel))throw new Error('Refusing cleanup outside audit run directory')
        await rm(actual,{recursive:true,force:true,maxRetries:3,retryDelay:200})
      }
    }
  },{scope:'worker',timeout:150_000}],
  diagnostics: [async ({page,runtime},use,testInfo)=>{
    const events=[]
    const errors=[]
    const cdp=await page.context().newCDPSession(page)
    await page.coverage.startJSCoverage({resetOnNavigation:false})
    page.on('pageerror',error=>errors.push(error.message))
    page.on('console',message=>{if(message.type()==='error'||message.type()==='warning')events.push({kind:'console',level:message.type(),message:message.text(),location:message.location()})})
    page.on('response',response=>{if(response.status()>=400)events.push({kind:'http',method:response.request().method(),status:response.status(),url:response.url()})})
    page.on('requestfailed',request=>events.push({kind:'network',method:request.method(),url:request.url(),error:request.failure()?.errorText}))
    const allowed=[]
    await use({allow:(predicate)=>allowed.push(predicate),events})
    const coverage=await page.coverage.stopJSCoverage();await cdp.detach()
    const applicationCoverage=coverage.filter(entry=>entry.url.startsWith(runtime.web+(runtime.production?'/assets/':'/src/'))&&entry.source).map(({url,functions,source})=>{
      const sourceMap=source.lastIndexOf('\n//# sourceMappingURL=')
      const text=sourceMap<0?source:source.slice(0,sourceMap)
      return {url,functions,length:text.length,identity:createHash('sha256').update(text).digest('hex')}
    })
    expect(applicationCoverage.length,'V8 application coverage entries').toBeGreaterThan(0)
    await writeFile(testInfo.outputPath('browser-coverage.json'),JSON.stringify(applicationCoverage))
    await writeFile(testInfo.outputPath('browser-events.json'),JSON.stringify({events,errors},null,2))
    expect(errors,'uncaught browser JavaScript errors').toEqual([])
    const unexpected=events.filter(e=>e.kind!=='console'&&!allowed.some(f=>f(e))&&!(e.kind==='network'&&e.error==='net::ERR_ABORTED'))
    expect(unexpected,'unexpected browser HTTP or transport failures').toEqual([])
    const unexplained=events.filter(e=>e.kind==='console'&&e.level==='error'&&!allowed.some(f=>f(e))&&!/Failed to load resource.*(?:401|403|404|409|422)/i.test(e.message))
    expect(unexplained,'unexpected browser console errors').toEqual([])
  },{auto:true}],
})
export {expect}
