import {test, expect} from './runtime.js'
import {readdir, readFile, writeFile} from 'node:fs/promises'
import {join} from 'node:path'
import {gzipSync} from 'node:zlib'
import {randomUUID} from 'node:crypto'
import AxeBuilder from '@axe-core/playwright'

const widths = [320, 390, 768, 1024, 1440]

test('production frontend measurement and responsive navigation', async ({page, runtime, diagnostics}, testInfo) => {
  test.skip(!runtime.production, 'Run with PIPELINEX_E2E_PRODUCTION=1 for cold production measurements')
  diagnostics.allow(event => event.status === 401 && event.url.endsWith('/api/auth/me'))
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Network.enable')
  await cdp.send('Network.setCacheDisabled', {cacheDisabled:true})
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.addInitScript(() => {
    window.measurements = {lcp:null, cls:0, blocking:0}
    for (const [type, field] of [['largest-contentful-paint','lcp'], ['layout-shift','cls'], ['longtask','blocking']]) {
      if (!PerformanceObserver.supportedEntryTypes.includes(type)) continue
      new PerformanceObserver(list => {
        for (const entry of list.getEntries()) {
          if (field === 'lcp') window.measurements.lcp = entry.startTime
          else if (field === 'cls' && !entry.hadRecentInput) window.measurements.cls += entry.value
          else if (field === 'blocking') window.measurements.blocking += Math.max(0, entry.duration - 50)
        }
      }).observe({type, buffered:true})
    }
  })
  const chunks = []
  for (const file of await readdir(join(runtime.build,'assets'))) {
    const content = await readFile(join(runtime.build,'assets',file))
    chunks.push({file, bytes:content.length, gzip:gzipSync(content).length})
  }
  const samples = []
  for (const route of ['/', '/docs', '/login']) {
    for (let repetition=0; repetition<3; repetition++) {
      const start = Date.now()
      await page.goto(runtime.web+route)
      await expect(page.locator('main h1')).toBeVisible()
      const ready = Date.now()-start
      await page.waitForLoadState('networkidle')
      const metrics = await page.evaluate(() => ({
        ...window.measurements,
        fcp:performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null,
        resources:performance.getEntriesByType('resource').map(({name,initiatorType,transferSize,encodedBodySize,decodedBodySize})=>({name:new URL(name).pathname,initiatorType,transferSize,encodedBodySize,decodedBodySize})),
      }))
      samples.push({route,repetition,ready,...metrics})
    }
  }
  const layouts = []
  const accessibility=[]
  const verify=process.env.PIPELINEX_E2E_VERIFY==='1'
  async function inspect(route) {
    for (const width of widths) {
      await page.setViewportSize({width,height:900})
      await page.locator('main h1').waitFor()
      layouts.push(await page.evaluate(({route,width}) => ({
        route,width,scrollWidth:document.documentElement.scrollWidth,
        unnamedControls:[...document.querySelectorAll('button, input:not([type=hidden]), select, textarea')].filter(el=>el.getClientRects().length && !el.textContent.trim() && !el.labels?.length && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby') && !el.title && !el.value).map(el=>el.outerHTML.slice(0,200)),
      }),{route,width}))
      if(verify&&route==='/'&&[320,1440].includes(width))await page.screenshot({path:testInfo.outputPath(`home-${width}.png`)})
    }
    if(verify)for(const width of [390,1440]){
      await page.setViewportSize({width,height:900})
      const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']).analyze()
      accessibility.push({route,width,passes:result.passes.length,incomplete:result.incomplete.map(issue=>issue.id),violations:result.violations.map(({id,impact,nodes})=>({id,impact,nodes:nodes.map(node=>({target:node.target,summary:node.failureSummary}))}))})
    }
    await page.setViewportSize({width:1440,height:900})
  }
  await page.goto(runtime.web+'/')
  await inspect('/')
  if(verify){
    await page.reload()
    await page.keyboard.press('Tab')
    await expect(page.getByRole('link',{name:'Skip to content'})).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(page.locator('#main')).toBeFocused()
    await page.setViewportSize({width:390,height:844})
    await page.locator('.mobile-nav summary').focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('navigation',{name:'Mobile navigation'})).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.locator('.mobile-nav summary')).toBeFocused()
    await expect(page.getByRole('navigation',{name:'Mobile navigation'})).not.toBeVisible()
    const icon=await page.request.get(runtime.web+'/favicon.svg')
    expect(icon.ok()).toBe(true)
    expect(icon.headers()['content-type']).toContain('image/svg+xml')
    await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href','/favicon.svg')
  }
  await page.goto(runtime.web+'/docs')
  await inspect('/docs')
  await page.goto(runtime.web+'/register')
  await inspect('/register')
  await page.getByLabel('Your name').fill('Performance fixture')
  await page.getByLabel('Email').fill(randomUUID()+'@example.test')
  await page.getByLabel('Password').fill('PipelineX synthetic performance!')
  await page.getByRole('button',{name:'Create account'}).click()
  await expect(page.getByRole('heading',{name:'My projects'})).toBeVisible()
  await expect(page.getByText('No saved projects yet.')).toBeVisible()
  await inspect('/projects')
  const polls = []
  const capture = request => {
    if (new URL(request.url()).pathname === '/api/jobs' && request.method()==='GET') polls.push(Date.now())
  }
  await page.goto(runtime.web+'/activity')
  await expect(page.getByText('No background jobs yet.')).toBeVisible()
  await inspect('/activity')
  page.on('request',capture)
  const pollStart=Date.now()
  // Measure a fixed observation window to compare idle polling rates.
  await new Promise(resolve => setTimeout(resolve, 10_000))
  page.off('request',capture)
  await writeFile(testInfo.outputPath('frontend-performance.json'),JSON.stringify({
    chunks,samples,layouts,accessibility,polling:{duration:Date.now()-pollStart,count:polls.length,offsets:polls.map(t=>t-pollStart)},
  },null,2))
  if(verify){
    expect(layouts.filter(item=>item.scrollWidth>item.width)).toEqual([])
    expect(layouts.flatMap(item=>item.unnamedControls)).toEqual([])
    expect(accessibility.flatMap(item=>item.violations),'WCAG-tagged automated accessibility findings').toEqual([])
    expect(polls.length,'single idle Activity stream').toBeLessThanOrEqual(2)
    await page.getByRole('button',{name:'Refresh activity'}).click()
    await expect(page.getByText('No background jobs yet.')).toBeVisible()
    await page.goto(runtime.web+'/account')
    await expect(page.getByRole('heading',{name:'Your account'})).toBeVisible()
    await page.goBack()
    await expect(page.getByText('No background jobs yet.')).toBeVisible()
    await page.goForward()
    await expect(page.getByRole('heading',{name:'Your account'})).toBeVisible()
    await page.getByRole('button',{name:'Sign out'}).click()
    await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible()
    await page.goto(runtime.web+'/activity')
    await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible()
    await expect(page.getByText('No background jobs yet.')).not.toBeVisible()
  }
  await cdp.detach()
})
