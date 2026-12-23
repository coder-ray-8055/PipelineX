import {readFile} from 'node:fs/promises'

const [beforeFile,afterFile]=process.argv.slice(2)
if(!beforeFile||!afterFile)throw new Error('Usage: node scripts/compare_phase15e_results.mjs <before.json> <after.json>')
const [before,after]=await Promise.all([beforeFile,afterFile].map(async file=>JSON.parse(await readFile(file,'utf8'))))
const sum=(rows,key)=>rows.reduce((total,row)=>total+row[key],0)
const median=values=>{
  const sorted=values.filter(Number.isFinite).sort((a,b)=>a-b)
  if(!sorted.length)return null
  const middle=Math.floor(sorted.length/2)
  return sorted.length%2?sorted[middle]:(sorted[middle-1]+sorted[middle])/2
}
const size=(report,extension)=>report.chunks.filter(chunk=>chunk.file.endsWith(extension))
const initial=(report,extension)=>size(report,extension).filter(chunk=>/^(index-|rolldown-runtime)/.test(chunk.file))
const summarize=report=>({
  'Total JS bytes':sum(size(report,'.js'),'bytes'),
  'Total JS gzip bytes':sum(size(report,'.js'),'gzip'),
  'Initial JS bytes':sum(initial(report,'.js'),'bytes'),
  'Initial JS gzip bytes':sum(initial(report,'.js'),'gzip'),
  'Largest JS chunk bytes':Math.max(...size(report,'.js').map(chunk=>chunk.bytes)),
  'Initial CSS bytes':sum(initial(report,'.css'),'bytes'),
  'Initial CSS gzip bytes':sum(initial(report,'.css'),'gzip'),
  'Total CSS bytes':sum(size(report,'.css'),'bytes'),
  'Idle requests per 10 seconds':report.polling.count*10000/report.polling.duration,
  ...Object.fromEntries([...new Set(report.samples.map(sample=>sample.route))].flatMap(route=>{
    const samples=report.samples.filter(sample=>sample.route===route)
    return ['ready','fcp','lcp','cls','blocking','requests','transfer'].map(metric=>[
      `${route} median ${metric}`,
      median(samples.map(sample=>metric==='requests'?sample.resources.length:metric==='transfer'?sum(sample.resources,'transferSize'):sample[metric])),
    ])
  })),
})
const a=summarize(before),b=summarize(after)
const round=value=>Number(value.toFixed(3))
const comparison=Object.entries(a).map(([metric,baseline])=>{
  const optimized=b[metric]
  return {metric,baseline,optimized,difference:baseline==null||optimized==null?null:round(optimized-baseline),
    percent:baseline==null||optimized==null||baseline===0?null:round((optimized-baseline)/baseline*100)}
})
console.table(comparison)
