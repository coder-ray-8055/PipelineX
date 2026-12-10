import { useState } from 'react'
import { Link } from 'react-router-dom'
import { motion, useReducedMotion } from 'motion/react'
import { ArrowRight, ArrowDown, Table2, ScanSearch, WandSparkles, GitBranch, Layers3, ChartNoAxesCombined, SlidersHorizontal, ScanEye, Download, Check, Upload, Target } from 'lucide-react'

const flow = [
  ['Your data', Table2, 'Start with a spreadsheet and a question.'],
  ['Understand', ScanSearch, 'See what your data contains and where it needs attention.'],
  ['Improve', WandSparkles, 'Review suggested fixes before applying them.'],
  ['Predict', GitBranch, 'Choose a number or category you want to predict.'],
  ['Results', Layers3, 'Explore what the model found and download your work.'],
]
const features = [
  ['Understand your data', 'Get a clear picture of what is in your spreadsheet and what might need attention.', Table2, 'table'],
  ['Fix data problems', 'Review missing values, duplicate rows, and unusual values before making changes.', WandSparkles, 'fix'],
  ['Discover hidden patterns', 'See how values are spread out and which columns might be related.', ChartNoAxesCombined, 'bars'],
  ['Build predictive models', 'Choose a number or category to predict and compare approaches for your data.', GitBranch, 'branch'],
  ['Improve your results', 'Try different settings and check whether they improve the model.', SlidersHorizontal, 'sliders'],
  ['Understand every prediction', 'See which details had the most influence on an individual prediction.', ScanEye, 'impact'],
  ['Download your work', 'Save your data, model, code, notebook, or report so you can use it elsewhere.', Download, 'files'],
]
export const journey = [
  ['Upload your data', 'Start with a CSV or Excel spreadsheet.', Upload],
  ['Understand and improve it', 'Check data quality and review suggested fixes.', ScanSearch],
  ['Choose what you want to predict', 'Pick a column and decide whether you need a number or category.', Target],
  ['Build and improve your model', 'Compare approaches and check how well they work.', SlidersHorizontal],
  ['Explore and download your results', 'Understand predictions and take your work with you.', Download],
]
const audiences = [
  ['Students', 'Learn how a prediction is made, one step at a time.'],
  ['Researchers', 'Keep track of how you prepared and analyzed your data.'],
  ['Business professionals', 'Explore questions about sales, costs, and customer behavior.'],
  ['Data analysts', 'Spend less time repeating routine spreadsheet checks.'],
  ['Developers', 'Inspect the steps and reuse your work in code.'],
]
export const controls = ['Keep your original file unchanged', 'Review suggested changes first', 'Choose which steps to perform', 'Inspect results and settings', 'Download completed work']

function PipelinePreview() {
  const [selected, setSelected] = useState(0)
  return <div className="pipeline">
    <div className="pipeline-header"><span><span className="signal" /> Pipeline preview</span><span>Illustration</span></div>
    <div className="flow">{flow.map(([name, Icon], index) => <button key={name} type="button" aria-pressed={selected === index} onClick={() => setSelected(index)}><span className="flow-icon"><Icon size={23}/></span><span>{name}</span></button>)}</div>
    <p className="flow-description" aria-live="polite">{flow[selected][2]}</p>
  </div>
}

function FeatureVisual({ type }) {
  if (type === 'files') return <div className="visual files" aria-hidden="true">{['CSV', 'Model', 'Python', 'Notebook', 'Report'].map(file => <span key={file}><Download size={14}/>{file}</span>)}</div>
  return <div className={'visual illustration ' + type} aria-hidden="true">{Array.from({ length: 12 }, (_, i) => <i key={i} style={{ '--i': i }} />)}</div>
}

export default function Home() {
  const reduced = useReducedMotion()
  return <>
    <section className="hero">
      <div className="shell">
        <motion.div initial={reduced ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45 }}>
          <h1>Turn your data into <em>intelligence.</em></h1>
          <p>Understand your data, discover meaningful insights, and build predictive models — without writing a single line of code.</p>
          <div className="actions"><Link className="button primary" to="/workspace">Get started <ArrowRight size={17}/></Link><Link className="button" to="/#how-it-works">See how it works <ArrowDown size={16}/></Link></div>
        </motion.div>
        <PipelinePreview />
      </div>
    </section>
    <section className="shell section intro"><h2>Start with a spreadsheet.<br/>Find something useful.</h2><p>A spreadsheet can hold clues about what happened and what might happen next. PipelineX is designed to help you find those clues, check your data, and make predictions without writing code.</p></section>
    <section className="shell section" id="features" tabIndex={-1}><p className="eyebrow">Features in development</p><h2>From first look to final results.</h2><p className="section-lead">Explore what PipelineX is being built to do. The visuals below illustrate the planned tools.</p>
      <div className="bento">{features.map(([name, description, Icon, type]) => <article key={name}><FeatureVisual type={type}/><h3><Icon size={18}/>{name}</h3><p>{description}</p></article>)}</div>
    </section>
    <section className="shell section split" id="how-it-works" tabIndex={-1}><div><p className="eyebrow">How it works</p><h2>One step at a time.</h2><p className="section-lead">Start with a question. Follow the steps you need, from a first look at your spreadsheet to results you can share.</p></div>
      <ol className="journey">{journey.map(([name, description, Icon]) => <motion.li key={name} initial={reduced ? false : { opacity: 0.65, y: 8 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}><Icon size={21}/><div><h3>{name}</h3><p>{description}</p></div></motion.li>)}</ol>
    </section>
    <section className="shell section"><h2>Who is it for?</h2><dl className="audiences">{audiences.map(([title, text]) => <div key={title}><dt>{title}</dt><dd>{text}</dd></div>)}</dl></section>
    <section className="shell section split control"><div><p className="eyebrow">Planned controls</p><h2>Stay in charge of your data.</h2></div><ul>{controls.map(item => <li key={item}><Check size={18}/>{item}</li>)}</ul></section>
    <section className="shell section final-cta"><h2>What would you like to find out?</h2><p>Explore the workspace preview and choose how you want to work.</p><Link className="button primary" to="/workspace">Explore the workspace <ArrowRight size={17}/></Link></section>
  </>
}

